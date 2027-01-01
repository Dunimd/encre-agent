#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Persistence collaborator for :class:`~encre.session.runtime.EncreSession`.

This module is a pure leaf: it imports nothing from
:mod:`encre.session.runtime`, so the dependency arrow is one-way
(``runtime -> persistence``) with no import cycle.  It owns every
persistence-facing concern -- the checkpoint/branch dataclasses, the
atomic-write primitive, and the :class:`SessionPersistence` mixin that
carries ``to_dict``/``from_dict``, the encrypted turn-file directory I/O,
the meta/summary-db helpers, and the turn partitioner.

:class:`~encre.session.runtime.EncreSession` inherits the mixin, so its
public API is byte-for-byte unchanged; callers keep importing everything
from ``encre.session.runtime`` (re-exported there for backwards
compatibility).
"""


import json
import pathlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from encre.kernel.services import get_store
from encre.logging_config import get_logger
from encre.utils.msg_shape import is_synthetic_user_message

if TYPE_CHECKING:
    from encre.config import EncreConfig
    from encre.session.runtime import EncreSession

logger = get_logger("encre.session")

from encre.session.persistence_export import SessionExportMixin



from encre.session.persistence_helpers import (  # noqa: F401  (re-exported API)
    _extract_file_paths_from_messages,
    _inject_orphan_tool_tombstones,
    _is_persisted_tombstone,
    _payload_digest,
    _turn_keys,
    load_transcript_messages,
    load_transcript_with_digests,
    summarize_transcript as _summarize_transcript,
)
from encre.storage.io import read_text, write_text






@dataclass
class SessionCheckpoint:
    checkpoint_id: str
    label: str = ""
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_call_count: int = 0
    turn_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    plan_items: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    references: list[dict[str, Any]] = field(default_factory=list)
    file_snapshots: dict[str, str] = field(default_factory=dict)  # path -> base64-encoded before-content
    created_at: float = 0.0

@dataclass
class BranchMeta:
    id: str
    parent_branch_id: str | None = None
    fork_point_message_id: str | None = None
    created_at: float = 0.0
    messages_count: int = 0
    tokens: dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0, "total": 0})
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    references: list[dict[str, Any]] = field(default_factory=list)
    compactions: list[dict[str, Any]] = field(default_factory=list)


class SessionPersistence(SessionExportMixin):
    """Mixin: persistence, serialisation, and turn-file I/O for a session.

    Duck-typed against the host session: every ``self.*`` attribute read
    here (``messages``, ``branches``, ``file_snapshots``, ``_branch_counter``,
    ``_messages_version``, ...) is defined by
    :class:`~encre.session.runtime.EncreSession.__init__`.
    """

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "messages": self.messages,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_message_at": self.last_message_at,
            "tool_call_count": self.tool_call_count,
            "turn_count": self.turn_count,
            "metadata": self.metadata,
            "plan_items": self.plan_items,
            "compact_archive": self.compact_archive,
            "artifacts": self.artifacts,
            "references": self.references,
            "file_snapshots": self.file_snapshots,
            "active_branch_id": self.active_branch_id,
            "_branch_counter": self._branch_counter,
            "branches": {k: v.__dict__ for k, v in self.branches.items()},
        }

    def to_meta_dict(self) -> dict[str, Any]:
        """Session metadata only -- lightweight, no messages."""
        return {
            "id": self.id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_message_at": self.last_message_at,
            "tool_call_count": self.tool_call_count,
            "turn_count": self.turn_count,
            "message_count": self.get_summary()[0],
            "metadata": self.metadata,
            "plan_items": self.plan_items,
            "artifacts": self.artifacts,
            "references": self.references,
            "active_branch_id": self.active_branch_id,
            "_branch_counter": self._branch_counter,
            "branches": {k: v.__dict__ for k, v in self.branches.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], config: EncreConfig) -> EncreSession:
        session = cls(config)
        session.id = data.get("id", session.id)
        session.messages = data.get("messages", [])
        session.created_at = data.get("created_at", session.created_at)
        session.updated_at = data.get("updated_at", session.updated_at)
        session.tool_call_count = data.get("tool_call_count", 0)
        session.turn_count = data.get("turn_count", 0)
        session.metadata = data.get("metadata", {})
        session.plan_items = data.get("plan_items", [])
        session.compact_archive = data.get("compact_archive")
        session.artifacts = data.get("artifacts", [])
        session.references = data.get("references", [])
        session.file_snapshots = dict(data.get("file_snapshots", {}))
        session.active_branch_id = data.get("active_branch_id", session.active_branch_id)
        session._branch_counter = data.get("_branch_counter", session._branch_counter)
        branches_raw = data.get("branches", {})
        session.branches = {}
        for k, v in branches_raw.items():
            if isinstance(v, BranchMeta):
                session.branches[k] = v
            elif isinstance(v, dict):
                session.branches[k] = BranchMeta(**v)
        if not session.branches:
            session.branches[session.active_branch_id] = BranchMeta(id=session.active_branch_id, created_at=session.created_at)
        session.rebuild_artifacts_from_messages()
        session.rebuild_runtime_caches()
        return session

    # ── directory‑based I/O (one turn = one file) ──────────────────────

    def allow_history_shrink(self) -> None:
        """Authorize the next save to persist an explicit history rewrite.

        Only user-initiated history mutations (edit, delete, rollback,
        checkout, checkpoint restore, branch replacement) may set this;
        ordinary saves must never delete persisted history merely because a
        stale or partially-loaded in-memory session looks shorter.
        """
        self._allow_history_shrink = True

    def save_to_dir(self, dirpath: str) -> None:
        """Write the full session into '{dirpath}/turn_NNNN.json' files.

        Messages are partitioned by turn: turn 0 = system + first user,
        turnout N = assistant + tool_calls + tool_results + guidance.

        The pre-compaction snapshot (``compact_archive``) is persisted into a
        separate encrypted ``archive.json`` so the old turns survive on disk
        across process restarts and session switches; it is removed when no
        archive is set.

        Safety: if the in-memory session has NO saveable messages while the
        directory already contains turn files, the turn rewrite is skipped
        with a logged warning.  That combination is always a corruption
        signature (a blank/stale session object about to clobber real
        history), never a legitimate user action -- clearing history goes
        through ``_delete_session_from_disk`` or leaves an archive behind.
        A shorter non-empty transcript is refused the same way unless the
        mutation was explicitly authorized via :meth:`allow_history_shrink`.
        """
        from encre.backends.multimodal import dehydrate_image_paths

        d = pathlib.PurePosixPath(str(dirpath).replace("\\", "/"))
        store = get_store()
        self.store_key = str(d)

        # Synthetic tombstones are a model-context recovery shim only; they
        # must never reach disk (see ``_inject_orphan_tool_tombstones``).
        saveable = [m for m in self.messages if not _is_persisted_tombstone(m)]

        # Group messages by turn
        existing_turn_files = _turn_keys(dirpath)
        allow_shrink = bool(getattr(self, "_allow_history_shrink", False))
        existing_floor = getattr(self, "_persisted_message_count", None)
        if existing_floor is None and existing_turn_files:
            existing_floor = len(load_transcript_messages(dirpath))

        # The refusal must actually SKIP the turn rewrite, including the
        # stale-file cleanup below: with turns == [] the cleanup's
        # "idx >= len(turns)" condition is true for every existing file
        # and would unlink the entire history -- data loss exactly in the
        # corruption scenario this guard exists to prevent.
        overwrite_refused = not saveable and bool(existing_turn_files)
        if overwrite_refused:
            logger.warning(
                "%s: refusing to overwrite %d turn file(s) "
                "with an empty message list",
                dirpath, len(existing_turn_files),
            )
            turns: list[list[dict[str, Any]]] = []
        elif (
            not allow_shrink
            and existing_floor is not None
            and len(saveable) < existing_floor
        ):
            logger.error(
                "%s: refusing destructive history shrink "
                "(%d message(s) < %d persisted); turn files and view kept",
                dirpath, len(saveable), existing_floor,
            )
            return
        else:
            # Keep base64 bodies out of the transcript: images persist as
            # ``file://`` references and are re-expanded before each request.
            turns = self._partition_messages_into_turns(
                dehydrate_image_paths(saveable)
            )

        if not overwrite_refused:
            for idx, msgs in enumerate(turns):
                fpath = str(d / f"turn_{idx:04d}.json")
                payload = json.dumps(msgs, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                digest = _payload_digest(payload)
                if (
                    self._turn_digests.get(fpath) == digest
                    and store.exists(fpath)
                ):
                    # Older turns are immutable once written; re-encrypting and
                    # rewriting every one of them on each dirty save made a long
                    # session's save cost grow with its whole history.
                    continue
                # Fail closed: the store encrypts before touching disk.
                store.write(fpath, payload)
                self._turn_digests[fpath] = digest

            keep = {str(d / f"turn_{idx:04d}.json") for idx in range(len(turns))}
            for key in existing_turn_files:
                if key not in keep:
                    store.delete(key)
                    self._turn_digests.pop(key, None)

        # Persist / clear the pre-compaction archive.  Old turns physically
        # leave the turn files after a compaction (the summary replaces them
        # in the branch); the archive is the only copy, so it MUST hit disk.
        archive_path = d / "archive.json"
        try:
            if self.compact_archive:
                archive_messages = dehydrate_image_paths(
                    [m for m in self.compact_archive if not m.get("synthetic_tombstone")]
                )
                payload = json.dumps(
                    archive_messages,
                    ensure_ascii=False, separators=(",", ":"),
                )
                # Fail closed: the archive is the only pre-compaction copy.
                store.write(str(archive_path), payload.encode("utf-8"))
            elif store.exists(str(archive_path)) and allow_shrink:
                store.delete(str(archive_path))
        except Exception:
            logger.exception("failed to persist compact archive in %s", dirpath)

        # Persist / clear the compacted-context view.  Compaction no longer
        # rewrites turn files (history is append-only), so the overlay is the
        # only place the reduced context lives -- it must survive restarts.
        view_path = d / "view.json"
        try:
            if self.compacted_view:
                view = self.compacted_view
                if isinstance(view, dict) and isinstance(view.get("messages"), list):
                    view = {
                        **view,
                        "messages": dehydrate_image_paths(view["messages"]),
                    }
                elif isinstance(view, list):
                    view = dehydrate_image_paths(view)
                payload = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
                # Fail closed: the store encrypts before touching disk.
                store.write(str(view_path), payload.encode("utf-8"))
            elif store.exists(str(view_path)) and allow_shrink:
                # The view is the only full copy in partial-turn sessions;
                # never drop it on an ordinary save that merely lost the
                # in-memory overlay.  Explicit rewrites (rollback/edit/delete)
                # set allow_shrink and clear the stale overlay.
                store.delete(str(view_path))
        except Exception:
            logger.exception("failed to persist compacted view in %s", dirpath)

        # Persist / clear the turn-resume checkpoint.  It reaches disk in the
        # same save batch as the tool results it journals, so "checkpoint says
        # completed" always implies "result is in the transcript".
        resume_path = d / "turn_resume.json"
        try:
            if self.turn_resume:
                payload = json.dumps(self.turn_resume, ensure_ascii=False, separators=(",", ":"))
                store.write(str(resume_path), payload.encode("utf-8"))
            elif store.exists(str(resume_path)):
                store.delete(str(resume_path))
        except Exception:
            logger.exception("failed to persist turn resume checkpoint in %s", dirpath)

        # Persist the pre-write file snapshots.  They are the only record of
        # what a file looked like before the model touched it, and the
        # directory store is what the server reloads sessions from -- without
        # this the first session switch or restart left every rollback with an
        # empty snapshot table, so a "Rollback file" action restored nothing.
        snap_path = d / "snapshots.json"
        try:
            if self.file_snapshots and self._snapshots_written != self.file_snapshots:
                payload = json.dumps(self.file_snapshots, ensure_ascii=False, separators=(",", ":"))
                store.write(str(snap_path), payload.encode("utf-8"))
                self._snapshots_written = dict(self.file_snapshots)
            elif not self.file_snapshots and store.exists(str(snap_path)):
                store.delete(str(snap_path))
                self._snapshots_written = None
        except Exception:
            logger.exception("failed to persist file snapshots in %s", dirpath)

        # Write meta
        self._save_meta_file(d)

        # Persist summary-panel data plus the encrypted transcript recovery
        # mirror into the per-session SQLite store.  A refused empty overwrite
        # never touches the DB transcript mirror; an early shrink refusal
        # already returned above, leaving both turn files and the DB mirror
        # intact.
        mirrored = None if overwrite_refused else [m for turn in turns for m in turn]
        self._save_summary_db(d, messages=mirrored)
        if not overwrite_refused:
            self._persisted_message_count = len(saveable)
            self._allow_history_shrink = False

    @classmethod
    def load_from_dir(cls, dirpath: str, config: EncreConfig) -> EncreSession:
        """Load a session from a directory of turn files."""
        d = pathlib.PurePosixPath(str(dirpath).replace("\\", "/"))
        store = get_store()
        if not store.is_dir(dirpath):
            raise ValueError(f"Session directory not found: {dirpath}")

        # Read meta first
        meta_path = d / "meta.json"
        session = cls(config)
        session.store_key = str(d)
        raw = read_text(str(meta_path), default=None)
        if raw is not None:
            raw = raw.strip()
            try:
                meta = json.loads(raw)
                session.id = meta.get("id", session.id)
                session.created_at = meta.get("created_at", session.created_at)
                session.updated_at = meta.get("updated_at", session.updated_at)
                # `last_message_at` is the source of truth for sidebar ordering.
                # Fall back to updated_at (NOT the constructor's NOW) when the
                # meta was written by an older build that didn't persist this
                # field -- otherwise reloading would reset the displayed time
                # to "now" on every click.
                stored_last_msg = meta.get("last_message_at")
                if isinstance(stored_last_msg, int | float):
                    session.last_message_at = float(stored_last_msg)
                else:
                    session.last_message_at = meta.get("updated_at", session.created_at)
                session.tool_call_count = meta.get("tool_call_count", 0)
                session.turn_count = meta.get("turn_count", 0)
                session.metadata = meta.get("metadata", {})
                session.plan_items = meta.get("plan_items", [])
                session.artifacts = meta.get("artifacts", [])
                session.references = meta.get("references", [])
                session.active_branch_id = meta.get("active_branch_id", session.active_branch_id)
                session._branch_counter = meta.get("_branch_counter", session._branch_counter)
                branches_raw = meta.get("branches", {})
                session.branches = {}
                for k, v in branches_raw.items():
                    if isinstance(v, BranchMeta):
                        session.branches[k] = v
                    elif isinstance(v, dict):
                        session.branches[k] = BranchMeta(**v)
                if not session.branches:
                    session.branches[session.active_branch_id] = BranchMeta(id=session.active_branch_id, created_at=session.created_at)
            except json.JSONDecodeError:
                logger.debug("exception suppressed", exc_info=True)

        # Read the canonical transcript: turn files and view.json are merged
        # by message id so a partial turn set can never hide the fuller view
        # history (and vice versa).  Trajectory events fill a missing head
        # when they actually carry older messages.  One shared loader keeps
        # cold-load, sidebar summaries, search and export in agreement.
        messages, turn_digests = load_transcript_with_digests(dirpath)
        session.messages = _inject_orphan_tool_tombstones(messages)
        session._turn_digests = turn_digests
        # Floor counts persisted (non-tombstone) messages only: in-memory
        # orphan tombstones are regenerated on load and never written, so
        # counting them here would make the next ordinary save look like a
        # destructive history shrink and refuse to write.
        session._persisted_message_count = sum(
            1 for m in session.messages if not _is_persisted_tombstone(m)
        )
        # Restore the compacted-context view overlay.  Compaction never
        # rewrites turn files, so the view (reduced model context) lives only
        # here; the full history above is intact and always reloaded.
        view_path = d / "view.json"
        raw = read_text(str(view_path), default=None)
        if raw is not None:
            try:
                view = json.loads(raw.strip())
                if (isinstance(view, dict) and isinstance(view.get("messages"), list)
                        and isinstance(view.get("branch_id"), str)
                        and isinstance(view.get("upto"), int)):
                    session.compacted_view = view
            except json.JSONDecodeError:
                logger.warning("corrupt view.json in %s -- ignored", dirpath)
        # Restore the pre-write file snapshots so a rollback after a reload
        # still has the content to put back.
        snap_path = d / "snapshots.json"
        raw = read_text(str(snap_path), default=None)
        if raw is not None:
            try:
                snaps = json.loads(raw.strip())
                if isinstance(snaps, dict):
                    session.file_snapshots = {
                        str(k): str(v) for k, v in snaps.items() if isinstance(v, str)
                    }
                    session._snapshots_written = dict(session.file_snapshots)
            except json.JSONDecodeError:
                logger.warning("corrupt snapshots.json in %s -- ignored", dirpath)
        # Restore the turn-resume checkpoint: a surviving marker means the
        # previous process died mid-turn; the loop's turn start consumes it.
        resume_path = d / "turn_resume.json"
        raw = read_text(str(resume_path), default=None)
        if raw is not None:
            try:
                resume = json.loads(raw.strip())
                if isinstance(resume, dict) and isinstance(resume.get("steps"), list):
                    session.turn_resume = resume
            except json.JSONDecodeError:
                logger.warning("corrupt turn_resume.json in %s -- ignored", dirpath)
        # Restore the legacy pre-compaction archive (older sessions whose
        # compactions still physically replaced branch messages).
        archive_path = d / "archive.json"
        raw = read_text(str(archive_path), default=None)
        if raw is not None:
            try:
                archived = json.loads(raw.strip())
                if isinstance(archived, list):
                    session.compact_archive = archived
            except json.JSONDecodeError:
                logger.warning("corrupt archive.json in %s -- ignored", dirpath)
        # Prefer the per-session SQLite store for summary-panel data: it is
        # written on every save and never derived from (compacted) messages.
        # Older sessions fall back to the values persisted in the meta file,
        # and only legacy sessions with no persisted artifacts fall through to
        # message reconstruction.
        try:
            db_plan, db_arts, db_refs = session._load_summary_db(d)
            if db_plan or db_arts or db_refs:
                session.plan_items = db_plan or session.plan_items
                session.artifacts = db_arts or session.artifacts
                session.references = db_refs or session.references
        except Exception:
            logger.debug("no summary db for %s, using meta values", dirpath)
        session.prune_phantom_references()
        # Rebuild artifacts from authoritative message data rather than
        # relying on potentially-buggy streaming artifact creation -- only
        # when nothing was persisted (legacy sessions).
        session.ensure_artifacts_from_messages()
        session.rebuild_runtime_caches()
        return session

    @staticmethod
    def summarize_transcript(dirpath: str) -> tuple[str, int]:
        """Return ``(preview, real_user_message_count)`` from the canonical transcript."""
        return _summarize_transcript(dirpath)

    @staticmethod
    def has_transcript(dirpath: str) -> bool:
        """Return whether a recoverable transcript exists (turn files or view)."""
        return bool(load_transcript_messages(dirpath))

    @staticmethod
    def load_preview(dirpath: str) -> str | None:
        """Read only the first real user message for preview (fast)."""
        preview, _ = _summarize_transcript(dirpath)
        return preview or None

    @staticmethod
    def read_meta_last_active(dirpath: str, fallback: float = 0.0) -> float:
        """Read the canonical last-message timestamp from a session's meta.json.

        Used by sidebar listings to keep the displayed time stable across
        reloads and across different list-collection paths.  Prefers
        ``last_message_at`` (the source of truth), falls back to
        ``updated_at`` for older builds that did not persist
        ``last_message_at``, and finally to ``fallback`` for malformed or
        missing meta files.  Never returns the current clock.
        """
        import json as _json
        try:
            meta_path = dirpath / "meta.json" if isinstance(dirpath, pathlib.PurePosixPath) else pathlib.PurePosixPath(str(dirpath).replace("\\", "/")) / "meta.json"
            raw = read_text(str(meta_path), default=None)
            if raw is None:
                return fallback
            raw = raw.strip()
            if not raw:
                return fallback
            meta = _json.loads(raw)
            if not isinstance(meta, dict):
                return fallback
            value = meta.get("last_message_at")
            if isinstance(value, int | float):
                return float(value)
            value = meta.get("updated_at")
            if isinstance(value, int | float):
                return float(value)
            return fallback
        except Exception:
            return fallback

    @staticmethod
    def count_user_messages(dirpath: str) -> int:
        """Count real user-role messages in the canonical transcript."""
        _, count = _summarize_transcript(dirpath)
        return count


    @staticmethod
    def read_meta(dirpath: str) -> dict[str, Any] | None:
        """Read session meta from a turn directory."""
        mp = pathlib.PurePosixPath(str(dirpath).replace("\\", "/")) / "meta.json"
        raw = read_text(str(mp), default=None)
        if raw is None:
            return None
        try:
            return json.loads(raw.strip())
        except json.JSONDecodeError:
            return None

    def _save_meta_file(self, dirpath: pathlib.PurePath) -> None:
        payload = json.dumps(self.to_meta_dict(), ensure_ascii=False, separators=(",", ":"))
        # Fail closed: the store encrypts before persisting metadata.
        write_text(str(dirpath / "meta.json"), payload)

    def _save_summary_db(self, dirpath: pathlib.PurePath, *, messages: list[dict[str, Any]] | None = None) -> None:
        """Write summary-panel data and the encrypted transcript mirror into ``session.db``.

        The sidecar is local-only: it needs a real filesystem directory, so it
        is skipped whenever the active store is not a local file store (the
        base memory default writes nothing to disk).
        """
        root = get_store().local_path(str(dirpath))
        if root is None:
            return
        from encre.kernel.services import create_summary_db

        db = create_summary_db(root)
        if db is None:
            return
        try:
            try:
                db.save(self.plan_items, self.artifacts, self.references, messages=messages)
            finally:
                db.close()
        except Exception:
            logger.exception("failed to write summary db in %s", dirpath)

    def _load_summary_db(self, dirpath: pathlib.PurePath) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Read summary-panel data from the per-session SQLite sidecar.

        Returns ``(plan_items, artifacts, references)`` or raises
        ``FileNotFoundError``/any sqlite error so the caller can fall back to
        the meta file (older sessions predate the summary DB).  A non-local
        store has no sidecar, so this returns empty lists.
        """
        root = get_store().local_path(str(dirpath))
        if root is None:
            return ([], [], [])
        from encre.kernel.services import create_summary_db

        db = create_summary_db(root)
        if db is None:
            return ([], [], [])
        try:
            return db.load()
        finally:
            db.close()

    def _partition_messages_into_turns(
        self, messages: list[dict[str, Any]] | None = None,
    ) -> list[list[dict[str, Any]]]:
        """Split messages into per‑turn chunks.

        Turn 0: system + first user message.
        Turn N: assistant + tool_results + user guidance messages.

        When *messages* is omitted the live ``self.messages`` list is used and
        the result is cached by ``_messages_version``; a caller-supplied list
        (e.g. the tombstone-filtered copy in ``save_to_dir``) bypasses the
        cache entirely.
        """
        if messages is None:
            if self._turn_partition_cache is not None and self._turn_partition_cache[0] == self._messages_version:
                return self._turn_partition_cache[1]
            messages = self.messages
        if not messages:
            return []

        turns: list[list[dict[str, Any]]] = []
        current: list[dict[str, Any]] = []
        saw_user = False

        for msg in messages:
            role = msg.get("role", "")
            if role == "system" and not saw_user:
                current.append(msg)
                continue
            if role == "user" and not saw_user:
                if is_synthetic_user_message(msg):
                    current.append(msg)
                    continue
                current.append(msg)
                saw_user = True
                continue
            if role == "assistant" and current and saw_user:
                turns.append(current)
                current = []
            current.append(msg)

        if current:
            turns.append(current)

        if messages is self.messages:
            self._turn_partition_cache = (self._messages_version, turns)
        return turns

    def set_compact_archive(self, messages: list[dict[str, Any]]) -> None:
        self.compact_archive = list(messages)

    def get_compact_archive(self) -> list[dict[str, Any]] | None:
        return self.compact_archive

    def has_compact_archive(self) -> bool:
        return self.compact_archive is not None and len(self.compact_archive) > 0
