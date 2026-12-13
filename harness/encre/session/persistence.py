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

"""Persistence collaborator for :class:`~encre.session.runtime.EncreSession`.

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

from __future__ import annotations

import hashlib
import json
import logging
import pathlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from encre.kernel.services import get_store

if TYPE_CHECKING:
    from encre.config import EncreConfig
    from encre.session.runtime import EncreSession

logger = logging.getLogger("encre.session")


def _read_text(key: str) -> str | None:
    """Read one stored document, or ``None`` when the key is absent."""
    data = get_store().read(key)
    return None if data is None else data.decode("utf-8")


def _write_text(key: str, payload: str) -> None:
    """Store one UTF-8 document through the active store."""
    get_store().write(key, payload.encode("utf-8"))


def _payload_digest(payload: bytes) -> bytes:
    """Return a stable 16-byte digest used to detect an unchanged write.

    Saves used to re-encrypt and rewrite every ``turn_NNNN.json`` on each dirty
    flush, so the cost of saving a session grew with its whole history even
    though only the tail turns can change.  Comparing payload digests keeps the
    write set proportional to what actually changed.
    """
    return hashlib.blake2b(payload, digest_size=16).digest()


def _turn_keys(dirpath: str) -> list[str]:
    """Return the session's ``turn_NNNN.json`` keys in order."""
    return sorted(
        entry.key
        for entry in get_store().list(dirpath)
        if not entry.is_dir
        and entry.name.startswith("turn_")
        and entry.name.endswith(".json")
    )


def _extract_file_paths_from_messages(
    messages: list[dict[str, Any]],
    session: Any = None,
) -> set[str]:
    """On-disk paths touched by write tool_calls in *messages*.

    Resolved through the file tools' own path guard (``session`` supplies the
    workspace root / session id) so the keys match the ones
    :meth:`EncreSession.capture_file_snapshot` stored under.  Raw model
    arguments (``notes.txt``, ``/workspace/x``, ``~/x``) used to be the keys,
    which is why a rollback after a reload restored nothing.
    """
    from encre.tools.path_guard import resolve_write_target
    from encre.utils.loop_helpers import extract_write_paths

    paths: set[str] = set()
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        for tc in msg.get("tool_calls", []) or []:
            if not isinstance(tc, dict):
                continue
            func = tc.get("function", {})
            if not isinstance(func, dict):
                continue
            name = func.get("name", "")
            raw_args = func.get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                continue
            if not isinstance(args, dict):
                continue
            for raw in extract_write_paths(name, args):
                resolved = resolve_write_target(raw, session)
                if resolved:
                    paths.add(resolved)
    return paths


def _inject_orphan_tool_tombstones(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Insert synthetic ``tool_result`` blocks for tool calls whose result was never persisted.

    If the process crashed after an assistant emitted ``tool_use`` but before
    the tool result reached disk, the reloaded conversation ends with an
    orphan ``tool_use`` and the next API call rejects it. We insert an error
    tombstone for each orphan so the loop can resume cleanly. Each tombstone
    is placed immediately after the last real ``tool_result`` that follows
    the emitting assistant message (or right after the assistant message
    when no real results follow).
    """
    satisfied = {
        m.get("tool_call_id")
        for m in messages
        if m.get("role") == "tool" and m.get("tool_call_id")
    }

    tombstones_by_id: dict[str, dict[str, Any]] = {}
    for m in messages:
        if m.get("role") != "assistant":
            continue
        calls = m.get("tool_calls")
        if not isinstance(calls, list):
            continue
        for call in calls:
            if not isinstance(call, dict):
                continue
            cid = call.get("id")
            if not cid or cid in satisfied or cid in tombstones_by_id:
                continue
            name = ""
            fn = call.get("function")
            if isinstance(fn, dict):
                name = fn.get("name", "") or ""
            tombstones_by_id[cid] = {
                "role": "tool",
                "tool_call_id": cid,
                "name": name,
                "content": (
                    "[Tool execution was interrupted by a crash; "
                    "result was not persisted. The tool did not complete.]"
                ),
                "is_error": True,
                # Synthetic recovery shim: needed for model context but must
                # never be persisted -- persisting them snowballs (each reload
                # reinjects duplicates once the emitting assistant message is
                # compacted/rolled-back away) and pollutes the branch filters.
                "synthetic_tombstone": True,
            }

    if not tombstones_by_id:
        return messages

    logger.warning(
        "[session] recovered %d orphan tool_use block(s) with tombstones",
        len(tombstones_by_id),
    )

    out: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role != "tool" and pending:
            out.extend(pending)
            pending = []
        out.append(m)
        if role == "assistant":
            calls = m.get("tool_calls")
            if isinstance(calls, list):
                for call in calls:
                    if isinstance(call, dict):
                        cid = call.get("id")
                        if cid and cid in tombstones_by_id:
                            pending.append(tombstones_by_id[cid])
    out.extend(pending)
    return out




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


class SessionPersistence:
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

    # ── legacy single-file I/O (backwards compat) ──────────────────────

    def save_to_json(self, filepath: str) -> None:
        from encre.backends.multimodal import dehydrate_image_paths

        data = self.to_dict()
        data["messages"] = dehydrate_image_paths(data.get("messages") or [])
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        # Fail closed: the store encrypts before touching disk, so an
        # encryption failure never leaves the transcript in plaintext.
        _write_text(filepath, payload)

    @classmethod
    def load_from_json(cls, filepath: str, config: EncreConfig) -> EncreSession:
        raw = _read_text(filepath)
        if raw is None:
            raise FileNotFoundError(filepath)
        raw = raw.strip()
        if not raw:
            raise ValueError("Empty session file")
        data = json.loads(raw)
        return cls.from_dict(data, config)

    # ── directory‑based I/O (one turn = one file) ──────────────────────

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
        through ``delete_session_from_disk`` or leaves an archive behind.
        """
        from encre.backends.multimodal import dehydrate_image_paths

        d = pathlib.Path(dirpath)
        store = get_store()
        self.store_key = str(d)

        # Synthetic tombstones are a model-context recovery shim only; they
        # must never reach disk (see ``_inject_orphan_tool_tombstones``).
        saveable = [m for m in self.messages if not m.get("synthetic_tombstone")]

        # Group messages by turn
        existing_turn_files = _turn_keys(dirpath)

        # The refusal must actually SKIP the turn rewrite, including the
        # stale-file cleanup below: with turns == [] the cleanup's
        # "idx >= len(turns)" condition is true for every existing file
        # and would unlink the entire history -- data loss exactly in the
        # corruption scenario this guard exists to prevent.
        overwrite_refused = not saveable and bool(existing_turn_files)
        if overwrite_refused:
            logger.warning(
                "[save_to_dir] %s: refusing to overwrite %d turn file(s) "
                "with an empty message list",
                dirpath, len(existing_turn_files),
            )
            turns: list[list[dict[str, Any]]] = []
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
            elif store.exists(str(archive_path)):
                store.delete(str(archive_path))
        except Exception:
            logger.exception("[session] failed to persist compact archive in %s", dirpath)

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
            elif store.exists(str(view_path)):
                store.delete(str(view_path))
        except Exception:
            logger.exception("[session] failed to persist compacted view in %s", dirpath)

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
            logger.exception("[session] failed to persist turn resume checkpoint in %s", dirpath)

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
            logger.exception("[session] failed to persist file snapshots in %s", dirpath)

        # Write meta
        self._save_meta_file(d)

        # Persist summary-panel data (plan/artifacts/references) into the
        # per-session SQLite store.  These tables are never rebuilt from
        # (compacted) messages, so they survive context compaction.
        self._save_summary_db(d)

    @classmethod
    def load_from_dir(cls, dirpath: str, config: EncreConfig) -> EncreSession:
        """Load a session from a directory of turn files."""
        d = pathlib.Path(dirpath)
        store = get_store()
        if not store.is_dir(dirpath):
            raise ValueError(f"Session directory not found: {dirpath}")

        # Read meta first
        meta_path = d / "meta.json"
        session = cls(config)
        session.store_key = str(d)
        raw = _read_text(str(meta_path))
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

        # Read turn files in order
        messages: list[dict[str, Any]] = []
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                turn_msgs = json.loads(raw)
                if isinstance(turn_msgs, list):
                    messages.extend(turn_msgs)
            except json.JSONDecodeError:
                continue

        session.messages = _inject_orphan_tool_tombstones(messages)
        # Restore the compacted-context view overlay.  Compaction never
        # rewrites turn files, so the view (reduced model context) lives only
        # here; the full history above is intact and always reloaded.
        view_path = d / "view.json"
        raw = _read_text(str(view_path))
        if raw is not None:
            try:
                view = json.loads(raw.strip())
                if (isinstance(view, dict) and isinstance(view.get("messages"), list)
                        and isinstance(view.get("branch_id"), str)
                        and isinstance(view.get("upto"), int)):
                    session.compacted_view = view
            except json.JSONDecodeError:
                logger.warning("[session] corrupt view.json in %s -- ignored", dirpath)
        # Restore the pre-write file snapshots so a rollback after a reload
        # still has the content to put back.
        snap_path = d / "snapshots.json"
        raw = _read_text(str(snap_path))
        if raw is not None:
            try:
                snaps = json.loads(raw.strip())
                if isinstance(snaps, dict):
                    session.file_snapshots = {
                        str(k): str(v) for k, v in snaps.items() if isinstance(v, str)
                    }
                    session._snapshots_written = dict(session.file_snapshots)
            except json.JSONDecodeError:
                logger.warning("[session] corrupt snapshots.json in %s -- ignored", dirpath)
        # Restore the turn-resume checkpoint: a surviving marker means the
        # previous process died mid-turn; the loop's turn start consumes it.
        resume_path = d / "turn_resume.json"
        raw = _read_text(str(resume_path))
        if raw is not None:
            try:
                resume = json.loads(raw.strip())
                if isinstance(resume, dict) and isinstance(resume.get("steps"), list):
                    session.turn_resume = resume
            except json.JSONDecodeError:
                logger.warning("[session] corrupt turn_resume.json in %s -- ignored", dirpath)
        # Restore the legacy pre-compaction archive (older sessions whose
        # compactions still physically replaced branch messages).
        archive_path = d / "archive.json"
        raw = _read_text(str(archive_path))
        if raw is not None:
            try:
                archived = json.loads(raw.strip())
                if isinstance(archived, list):
                    session.compact_archive = archived
            except json.JSONDecodeError:
                logger.warning("[session] corrupt archive.json in %s -- ignored", dirpath)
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
            logger.debug("[session] no summary db for %s, using meta values", dirpath)
        session.prune_phantom_references()
        # Rebuild artifacts from authoritative message data rather than
        # relying on potentially-buggy streaming artifact creation -- only
        # when nothing was persisted (legacy sessions).
        session.ensure_artifacts_from_messages()
        session.rebuild_runtime_caches()
        return session

    @staticmethod
    def load_preview(dirpath: str) -> str | None:
        """Read only the first user message for preview (fast)."""
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                msgs = json.loads(raw)
                if isinstance(msgs, list):
                    for m in msgs:
                        if m.get("role") == "user":
                            c = m.get("content", "")
                            if isinstance(c, str) and c.strip():
                                return c.strip()[:80]
                            elif isinstance(c, list):
                                for b in c:
                                    if isinstance(b, dict) and b.get("type") == "text" and b.get("text", "").strip():
                                        return b["text"].strip()[:80]
            except json.JSONDecodeError:
                continue
        return None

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
            meta_path = pathlib.Path(dirpath) / "meta.json"
            raw = _read_text(str(meta_path))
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
        """Count user-role messages across all turn files (for index repair)."""
        count = 0
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                msgs = json.loads(raw)
                if isinstance(msgs, list):
                    count += sum(1 for m in msgs if m.get("role") == "user")
            except json.JSONDecodeError:
                continue
        return count

    @staticmethod
    def search_turns(dirpath: str, query_lower: str) -> list[dict[str, Any]]:
        """Search all turn files in a session directory for a query string."""
        results: list[dict[str, Any]] = []
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                msgs = json.loads(raw)
                if isinstance(msgs, list):
                    for m in msgs:
                        role = m.get("role", "")
                        if role not in ("user", "assistant"):
                            continue
                        content = m.get("content", "")
                        text = ""
                        if isinstance(content, str):
                            text = content
                        elif isinstance(content, list):
                            text = " ".join(
                                b.get("text", "") for b in content
                                if isinstance(b, dict) and b.get("type") == "text"
                            )
                        if query_lower in text.lower():
                            idx = text.lower().index(query_lower)
                            start = max(0, idx - 40)
                            end = min(len(text), idx + len(query_lower) + 80)
                            results.append({
                                "role": role,
                                "snippet": text[start:end].strip()[:120],
                            })
                            break
            except json.JSONDecodeError:
                continue
        return results

    @staticmethod
    def export_to_markdown(dirpath: str, session_name: str | None = None) -> str:
        """Export a session directory as a clean Markdown conversation transcript.

        Only the human-visible dialogue is exported, grouped into conversation
        rounds: one user message plus everything the assistant says and does until
        the user speaks again. The backend persists each assistant work-step as its
        own ``turn_NNNN.json`` file (usually with no user message at all), so those
        files are flattened back into message order and re-grouped on the user's
        turns rather than treated as one round each. System prompts, reasoning/
        thinking content, tool calls and tool results are intentionally omitted so
        the file reads as a natural conversation.

        *session_name* (when provided by the caller, which resolves it from the
        session index) becomes the document title with the session id shown as a
        small subtitle; otherwise the session id is used as the title.
        """
        d = pathlib.Path(dirpath)
        if not get_store().is_dir(dirpath):
            raise ValueError(f"Session directory not found: {dirpath}")

        title = (session_name or "").strip() or d.name
        lines: list[str] = []
        lines.append(f"# {title}\n")
        if title != d.name:
            lines.append(f"\n<sub>Session ID: `{d.name}`</sub>\n")

        # Flatten every turn file's messages in their original order, then regroup
        # them into human "rounds": one user message plus everything the assistant
        # says/does until the user speaks again. The backend's persisted turn files
        # are work units (one assistant step + its tool results) and usually carry
        # no user message at all, so they must not be treated as one round each.
        flat_msgs: list[dict[str, Any]] = []
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                turn_msgs = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(turn_msgs, list):
                flat_msgs.extend(turn_msgs)

        def _visible_text(m: dict[str, Any]) -> str:
            """Visible text of one message; empty for blank/placeholder content."""
            text = SessionPersistence._extract_text(m.get("content", "")).strip()
            return "" if text in ("", "None") else text

        pending_user: str | None = None   # most recent user text, emitted with the round
        answer_parts: list[str] = []      # assistant fragments accumulated this round
        wrote_round = False

        def _flush_round() -> None:
            nonlocal pending_user, answer_parts, wrote_round
            if pending_user is None and not answer_parts:
                return
            if wrote_round:
                # `***` is an unambiguous thematic break (a bare `---` directly
                # under text can be read as a setext heading).
                lines.append("\n***\n")
            wrote_round = True
            if pending_user is not None:
                quoted = "\n".join(f"> {ln}" if ln else ">" for ln in pending_user.splitlines())
                lines.append(f"\n{quoted}\n")
            if answer_parts:
                lines.append("\n" + "\n\n".join(answer_parts) + "\n")
            pending_user = None
            answer_parts = []

        for m in flat_msgs:
            role = m.get("role", "")
            if role == "user":
                text = _visible_text(m)
                if not text:
                    continue
                # A new user message closes the previous round, but only open a new
                # one once the assistant actually answers (a user turn with no reply
                # produces no output).
                if answer_parts:
                    _flush_round()
                pending_user = text
            elif role == "assistant":
                # Only the visible ``content`` is exported; ``reasoning_content``
                # (thinking) and ``tool_calls`` are hidden on purpose.
                text = _visible_text(m)
                if not text:
                    continue
                if pending_user is None and not answer_parts:
                    pending_user = ""   # assistant-first round (no user prompt)
                answer_parts.append(text)
            # ``system`` / ``tool`` roles are omitted entirely.

        _flush_round()

        return "".join(lines)

    @staticmethod
    def _extract_text(content: str | list[dict[str, Any]]) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for b in content:
                if isinstance(b, dict):
                    if b.get("type") == "text":
                        parts.append(b.get("text", ""))
                    elif b.get("type") == "image_url":
                        parts.append("[Image]")
            return "".join(parts)
        return str(content)

    @staticmethod
    def read_meta(dirpath: str) -> dict[str, Any] | None:
        """Read session meta from a turn directory."""
        mp = pathlib.Path(dirpath) / "meta.json"
        raw = _read_text(str(mp))
        if raw is None:
            return None
        try:
            return json.loads(raw.strip())
        except json.JSONDecodeError:
            return None

    def _save_meta_file(self, dirpath: pathlib.Path) -> None:
        payload = json.dumps(self.to_meta_dict(), ensure_ascii=False, separators=(",", ":"))
        # Fail closed: the store encrypts before persisting metadata.
        _write_text(str(dirpath / "meta.json"), payload)

    def _save_summary_db(self, dirpath: pathlib.Path) -> None:
        """Write summary-panel data into the per-session SQLite sidecar.

        The sidecar is local-only: it needs a real filesystem directory, so it
        is skipped whenever the active store is not a local file store (the
        base memory default writes nothing to disk).
        """
        root = get_store().local_root(str(dirpath))
        if root is None:
            return
        from encre.kernel.services import create_summary_db

        db = create_summary_db(root)
        if db is None:
            return
        try:
            try:
                db.save(self.plan_items, self.artifacts, self.references)
            finally:
                db.close()
        except Exception:
            logger.exception("[session] failed to write summary db in %s", dirpath)

    def _load_summary_db(self, dirpath: pathlib.Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Read summary-panel data from the per-session SQLite sidecar.

        Returns ``(plan_items, artifacts, references)`` or raises
        ``FileNotFoundError``/any sqlite error so the caller can fall back to
        the meta file (older sessions predate the summary DB).  A non-local
        store has no sidecar, so this returns empty lists.
        """
        root = get_store().local_root(str(dirpath))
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
