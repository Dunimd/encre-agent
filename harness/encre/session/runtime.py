# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

import contextlib


import json as json




import os as os


import pathlib as pathlib


import re as re


import time


import uuid


from collections import OrderedDict


from datetime import UTC  # noqa: F401
from datetime import datetime  # noqa: F401


from typing import Any


from encre.config import EncreConfig


from encre.session.checkpoints import SessionCheckpoints


from encre.session.persistence import BranchMeta, SessionCheckpoint, SessionPersistence


from encre.utils.idgen import BranchIDGenerator


from encre.utils.msg_shape import is_synthetic_user_message as _is_synthetic_user_message


from encre.utils.tokens import count_message_tokens, estimate_tokens


from ._runtime_helpers_part import _DIFF_BLOCK_RE as _DIFF_BLOCK_RE  # noqa: F401
from ._runtime_helpers_part import compact_notice_anchor as compact_notice_anchor  # noqa: F401
from ._runtime_helpers_part import compact_notice_position as compact_notice_position  # noqa: F401
from ._runtime_helpers_part import _MEMORY_FILE_REF_PREFIXES as _MEMORY_FILE_REF_PREFIXES  # noqa: F401
from ._runtime_helpers_part import _memory_ref_key as _memory_ref_key  # noqa: F401
from ._runtime_helpers_part import _tool_to_icon as _tool_to_icon  # noqa: F401

from ._runtime_artifacts_part import _EncreSessionArtifactsMixin as _EncreSessionArtifactsMixin

from ._runtime_branch_part import _EncreSessionBranchMixin as _EncreSessionBranchMixin
from encre.logging_config import get_logger


logger = get_logger("encre.session")


class EncreSession(_EncreSessionArtifactsMixin, _EncreSessionBranchMixin, SessionPersistence, SessionCheckpoints):
    SYSTEM_BUDGET_RATIO = 0.15

    HISTORY_BUDGET_RATIO = 0.50

    RESPONSE_BUDGET_RATIO = 0.35

    def __init__(self, config: EncreConfig) -> None:
        self.id: str = str(uuid.uuid4())
        # Opaque StorePort key for this session's directory.  It is set by
        # save_to_dir/load_from_dir; a fresh unsaved session has no durable
        # sidecar location yet.
        self.store_key: str = ""
        self.config: EncreConfig = config
        self.messages: list[dict[str, Any]] = []
        self.created_at: float = time.time()
        self.updated_at: float = time.time()
        self.last_message_at: float = time.time()  # ONLY updated on add_message, NOT on touch()
        self.tool_call_count: int = 0
        self.turn_count: int = 0
        self.metadata: dict[str, Any] = {}
        # Turn-resume checkpoint ("turn checkpoint" resilience): journal of
        # tool steps completed in the currently open turn.  Written after each
        # tool result lands in history, persisted next to the transcript
        # (``turn_resume.json``), cleared when the turn ends cleanly.  A
        # marker surviving a process restart means the last turn died
        # mid-flight; the next turn start reads it and tells the model to
        # continue from the recorded steps instead of redoing them.
        self.turn_resume: dict[str, Any] | None = None
        self.parent_session_id: str = ""
        self._checkpoints: OrderedDict[str, SessionCheckpoint] = OrderedDict()
        self._max_checkpoints: int = config.checkpoint_max_count
        self.artifacts: list[dict[str, Any]] = []
        self.references: list[dict[str, Any]] = []
        self.plan_items: list[dict[str, Any]] = []
        self.compact_archive: list[dict[str, Any]] | None = None
        # Compacted-context overlay (the VIEW layer).  Context compression
        # NEVER rewrites or deletes the persisted branch messages: the full
        # history stays append-only in ``messages`` / turn files.  Instead a
        # compaction stores its reduced output here together with the branch
        # watermark (``upto`` = the highest ``seq_in_branch`` it covers).
        # ``get_context_messages`` composes ``view + tail`` so the model sees
        # the compressed prefix plus every message appended after it.  The
        # overlay is invalidated by any history rewrite (rollback, checkpoint
        # restore, replace) and persisted to ``view.json`` across restarts.
        self.compacted_view: dict[str, Any] | None = None
        self.file_snapshots: dict[str, str] = {}  # path -> base64 content before last write
        # Last ``file_snapshots`` payload written to ``snapshots.json``.  Only
        # used to skip a redundant re-encrypt+rewrite of a multi-megabyte
        # blob on sessions that save after every message.
        self._snapshots_written: dict[str, str] | None = None
        # Digests of the ``turn_NNNN.json`` payloads this process last wrote,
        # keyed by store path.  A dirty save rewrites only the turns that
        # actually changed instead of re-encrypting the whole history.
        self._turn_digests: dict[str, bytes] = {}
        # Canonical persisted transcript size at last load/save.  ``save_to_dir``
        # refuses to write a shorter non-empty transcript unless an explicit
        # history mutation armed ``_allow_history_shrink``; this prevents a
        # stale/partial session object from deleting real history on disk.
        self._persisted_message_count: int | None = 0
        self._allow_history_shrink: bool = False
        # Paths touched by write tools since the last rollback commit.  The
        # commit stores their POST-turn content (commit-time file states) so
        # a checkout can restore files that were written by both kept and
        # removed turns, where the pre-write snapshot is too old.
        self.files_touched_since_commit: set[str] = set()
        # LIFO undo stack for write-tool side effects (lazily created by
        # ``ensure_undo_stack``; records persist under the session dir).
        self._undo_stack: Any = None
        self.active_branch_id: str = f"br_{1:04d}"
        self._branch_counter: int = 1
        self.branches: dict[str, BranchMeta] = {}
        self.branches[self.active_branch_id] = BranchMeta(id=self.active_branch_id, created_at=time.time())
        self._branch_last_seq: dict[str, int] = {self.active_branch_id: -1}
        self._branch_last_message_id: dict[str, str | None] = {self.active_branch_id: None}
        self._context_cache: dict[str, list[dict[str, Any]]] = {}
        self._messages_version: int = 0
        self._turn_partition_cache: tuple[int, list[list[dict[str, Any]]]] | None = None
        self._summary_cache: tuple[int, int, str] | None = None

    def mark_messages_dirty(self) -> None:
        self._messages_version += 1
        self._context_cache.clear()
        self._turn_partition_cache = None
        self._summary_cache = None

    @property
    def active_turn(self) -> int:
        """1-based index of the turn currently running.

        ``turn_count`` only advances at the end of an iteration, so records
        journalled *during* a turn have to be tagged ``turn_count + 1`` to sit
        in the same numbering as the end-of-turn records (memory nodes from the
        significance judge, turn summaries).  Rollback compares tags against
        the restored ``turn_count``: entries written in the raw 0-based space
        landed one turn early and survived the purge, which is why a
        rolled-back turn kept its memory and its plugin installs.
        """
        return self.turn_count + 1

    def _current_user_turn(self) -> int:
        """Index of the real user turn the next message belongs to.

        Auto-driven rounds (goal/spec state machine) inject their prompt as
        ``is_synthetic``, so they are NOT new user turns: they belong to the
        same turn as the last real user message.  Stamping the index here is
        what makes the session file group a whole state-machine run as one
        round, while the drive's own counters live in the mode metadata.
        """
        count = 0
        for m in self.messages:
            if m.get("branch_id") != self.active_branch_id or m.get("role") != "user":
                continue
            if _is_synthetic_user_message(m):
                continue
            count += 1
        return count

    def add_message(self, role: str, content: str | list[dict[str, Any]], **kwargs: Any) -> None:
        message: dict[str, Any] = {"role": role, "content": content, "created_at": int(time.time() * 1000)}
        message["branch_id"] = self.active_branch_id
        seq = self._get_next_seq(self.active_branch_id)
        message["seq_in_branch"] = seq
        message["id"] = BranchIDGenerator.message_id(self.id, self.active_branch_id, seq)
        message["parent_id"] = self._branch_last_message_id.get(self.active_branch_id)
        message.update(kwargs)
        _tool_calls = message.get("tool_calls")
        if _tool_calls:
            _sanitized, _tool_redactions = self._sanitize_tool_calls(_tool_calls)
            if _tool_redactions:
                message["tool_calls"] = _sanitized
                self._record_redactions(_tool_redactions)
        # Turn stamping, computed AFTER kwargs so a synthetic flag is visible:
        #   * a REAL user message OPENS a turn (becomes turn N+1);
        #   * every other message CONTINUES the current real user turn, so an
        #     auto-driven round (goal/spec state machine) stays inside it.
        if "user_turn" not in message:
            _opens = role == "user" and not _is_synthetic_user_message(message)
            message["user_turn"] = self._current_user_turn() + (1 if _opens else 0)
        self.messages.append(message)
        self._branch_last_seq[self.active_branch_id] = seq
        self._branch_last_message_id[self.active_branch_id] = message["id"]
        self.mark_messages_dirty()
        self.updated_at = time.time()
        self.last_message_at = time.time()
        # Append-only trajectory recording: the sink is attached lazily by
        # the loop (TrajectoryRecorder) and must never break message flow.
        _sink = getattr(self, "trajectory_sink", None)
        if callable(_sink):
            with contextlib.suppress(Exception):
                _sink("message.appended", message)

    def _record_redactions(self, count: int) -> None:
        """Funnel replacement counts into the telemetry channel when present."""
        if not count:
            return
        telemetry = getattr(self, "telemetry", None)
        if telemetry is not None:
            telemetry.add_redaction_count(count)

    @staticmethod
    def _sanitize_tool_calls(tool_calls: Any) -> tuple[Any, int]:
        """Redact credential-shaped values from tool-call arguments for history.

        Returns the sanitized list (or the original object when nothing
        changed) plus the number of replacements.  Best effort: redaction
        failures never block history writes.
        """
        if not isinstance(tool_calls, list):
            return tool_calls, 0
        try:
            from encre.safety import redact_text
        except Exception:
            return tool_calls, 0
        redactions = 0
        sanitized: list[Any] = []
        changed = False
        for item in tool_calls:
            if not isinstance(item, dict):
                sanitized.append(item)
                continue
            function = item.get("function")
            if not isinstance(function, dict):
                sanitized.append(item)
                continue
            arguments = function.get("arguments")
            if not isinstance(arguments, str):
                sanitized.append(item)
                continue
            try:
                redacted, count = redact_text(arguments)
            except Exception:
                redacted, count = arguments, 0
            if not count:
                sanitized.append(item)
                continue
            changed = True
            redactions += count
            new_item = dict(item)
            new_function = dict(function)
            new_function["arguments"] = redacted
            new_item["function"] = new_function
            sanitized.append(new_item)
        return (sanitized if changed else tool_calls), redactions

    def add_message_content(self, role: str, blocks: list[dict[str, Any]]) -> None:
        """Add a message with raw content blocks (for advanced multimodal use)."""
        self.add_message(role, blocks)

    def record_tool_resume_step(self, name: str, key: str, summary: str = "") -> None:
        """Journal one completed tool step into the turn-resume checkpoint.

        Called by the tool-execute phase right after the step's result entered
        the history, so the journal and the transcript are always consistent
        (both reach disk through the same save).  Failures count as completed
        steps too: the step is settled either way and must not be redone
        blindly after a crash.

        Args:
            name: Tool name.
            key: Idempotency key (canonical tool signature).
            summary: Short human-readable call summary for the resume hint.
        """
        entry = self.turn_resume or {"steps": [], "started_at": time.time()}
        steps = entry.setdefault("steps", [])
        steps.append({"name": name, "key": key, "summary": (summary or "")[:200]})
        entry["updated_at"] = time.time()
        self.turn_resume = entry

    def record_llm_attempt(self, model: str, status: str, error: str = "") -> None:
        """Journal one model-call attempt into the turn-resume checkpoint.

        Complements the idempotency ledger (which only covers tool calls):
        the *model* call itself is otherwise invisible after a crash, so a
        process death mid-stream leaves no trace that an attempt was in
        flight or how many retries the previous run already burned.
        ``status`` is ``"in_flight"`` (call issued, outcome unknown) |
        ``"ok"`` (finish event received) | ``"failed"`` (backend error).

        The journal and the transcript reach disk through the same session
        save, so the checkpoint never claims an attempt the transcript
        contradicts.  Cleared with the rest of the checkpoint on a clean
        turn end.
        """
        entry = self.turn_resume or {"steps": [], "started_at": time.time()}
        llm = entry.get("llm") if isinstance(entry.get("llm"), dict) else {}
        if status == "in_flight":
            # Consecutive in-flight marks (retry / fallback re-entries within
            # one turn) accumulate; a settled status resets the counter.
            if llm.get("status") == "in_flight":
                llm["attempts"] = int(llm.get("attempts", 0)) + 1
            else:
                llm["attempts"] = 1
        llm.update({
            "model": (model or "")[:120],
            "status": status,
            "error": (error or "")[:200],
            "updated_at": time.time(),
        })
        entry["llm"] = llm
        entry["updated_at"] = time.time()
        self.turn_resume = entry

    def clear_tool_resume(self) -> None:
        """Drop the turn-resume checkpoint (clean turn end)."""
        self.turn_resume = None

    def add_tool_result(
        self,
        tool_call_id: str,
        content: str,
        is_error: bool = False,
        sub_agent_messages: list[dict[str, Any]] | None = None,
        sub_agent_session_id: str | None = None,
        client_id: str | None = None,
        images: list[dict[str, str]] | None = None,
    ) -> None:
        # Secret redaction: strip credential-looking material before the
        # tool result enters the session history (which is persisted with
        # the session context).  Best effort -- never block history writes.
        try:
            from encre.safety import redact_text
            content, _redactions = redact_text(content)
        except Exception:
            _redactions = 0
        # Funnel the replacement count into the telemetry
        # ``total_redactions`` channel (the loop wiring exposes its
        # telemetry on the session; absent when no loop is attached).
        self._record_redactions(_redactions)
        seq = self._get_next_seq(self.active_branch_id)
        msg: dict[str, Any] = {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": content,
            "branch_id": self.active_branch_id,
            "seq_in_branch": seq,
            "id": BranchIDGenerator.message_id(self.id, self.active_branch_id, seq),
        }
        # Renderer-side correlation: store the synthetic client_id under
        # ``_client_id`` so the renderer's restore path can find the
        # matching tc when its id was overridden to client_id during
        # restore.  The protocol-mandated ``tool_call_id`` is the
        # backend id and must stay unchanged for LLM roundtrips.
        if client_id is not None and client_id != tool_call_id:
            msg["_client_id"] = client_id
        # Screenshot payloads produced by the tool (e.g. the unified
        # ``computer`` tool).  Stored as a side key -- ``content`` stays a
        # plain string so the renderer, restore and compaction paths are
        # untouched; the model-context projection expands these into image
        # content blocks at request-build time (see backends/adaptive.py).
        if images:
            msg["images"] = [
                {"media_type": str(i.get("media_type", "image/png")), "data": str(i.get("data", ""))}
                for i in images
                if isinstance(i, dict) and i.get("data")
            ]
            if not msg["images"]:
                del msg["images"]
        # Persist the error flag so rebuild_artifacts_from_messages can tell
        # failed tool calls apart from successful ones on session reload.
        if is_error:
            msg["is_error"] = True
        if sub_agent_messages is not None:
            msg["sub_agent_messages"] = sub_agent_messages
        if sub_agent_session_id is not None:
            msg["sub_agent_session_id"] = sub_agent_session_id
        msg["parent_id"] = self._branch_last_message_id.get(self.active_branch_id)
        self.messages.append(msg)
        self._branch_last_seq[self.active_branch_id] = seq
        self._branch_last_message_id[self.active_branch_id] = msg["id"]
        self.mark_messages_dirty()
        self.tool_call_count += 1
        self.updated_at = time.time()

    def add_artifact(self, file_path: str, tool_name: str = "file_write", diff_text: str = "") -> dict[str, Any]:
        # A failed write must never become a change artifact: if the tool
        # reported success but the file is not on disk, drop the entry.
        if not os.path.isfile(file_path):
            return {}
        name = os.path.basename(file_path)
        ext = os.path.splitext(file_path)[1].lower().lstrip(".")
        try:
            size = os.path.getsize(file_path)
        except OSError:
            size = 0
        entry: dict[str, Any] = {
            "path": file_path,
            "name": name,
            "ext": ext,
            "size": size,
            "tool": tool_name,
            "created_at": time.time(),
            "diff_text": diff_text,
            "branch_id": self.active_branch_id,
        }
        existing = {a["path"] for a in self.artifacts}
        if file_path not in existing:
            self.artifacts.append(entry)
            if self.active_branch_id in self.branches:
                self.branches[self.active_branch_id].artifacts.append(entry)
        return entry

    META_UI_NOTICES = "ui_notices"

    _UI_NOTICES_MAX = 500

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return estimate_tokens(text)

    @staticmethod
    def count_messages_tokens(messages: list[dict[str, Any]]) -> int:
        return count_message_tokens(messages)

    def truncate_messages(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int,
    ) -> list[dict[str, Any]]:
        system_budget = int(max_tokens * self.SYSTEM_BUDGET_RATIO)
        history_budget = int(max_tokens * self.HISTORY_BUDGET_RATIO)

        system_msgs: list[dict[str, Any]] = []
        history_msgs: list[dict[str, Any]] = []

        for msg in messages:
            if msg.get("role") == "system":
                system_msgs.append(msg)
            else:
                history_msgs.append(msg)

        system_truncated = self._truncate_to_budget(system_msgs, system_budget)
        history_truncated = self._smart_truncate_history(history_msgs, history_budget)

        return system_truncated + history_truncated

    def _truncate_to_budget(
        self,
        messages: list[dict[str, Any]],
        budget: int,
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        used = 0
        for msg in messages:
            tokens = self.count_messages_tokens([msg])
            if used + tokens > budget:
                content = msg.get("content", "")
                if isinstance(content, str) and len(content) > 200:
                    truncated = content[:200] + "\n...[truncated]"
                    truncated_msg = dict(msg)
                    truncated_msg["content"] = truncated
                    result.append(truncated_msg)
                break
            result.append(msg)
            used += tokens
        return result

    def _smart_truncate_history(
        self,
        messages: list[dict[str, Any]],
        budget: int,
    ) -> list[dict[str, Any]]:
        total = self.count_messages_tokens(messages)
        if total <= budget:
            return messages

        preserved_pairs: list[int] = []
        for i in range(len(messages) - 1, -1, -1):
            if messages[i].get("role") == "tool":
                found_pair = False
                for j in range(i - 1, -1, -1):
                    msg = messages[j]
                    role = msg.get("role")
                    content = msg.get("content", "")
                    if (role == "assistant" and isinstance(content, str) and content) or (role == "assistant" and msg.get("tool_calls")):
                        preserved_pairs.extend([j, i])
                        found_pair = True
                        break
                if found_pair:
                    continue

        preserved = 0
        for i in preserved_pairs:
            if i < len(messages):
                preserved += self.count_messages_tokens([messages[i]])

        preserved_indices: set[int] = set(preserved_pairs)
        compressed: list[dict[str, Any]] = []
        compressed.append({
            "role": "user",
            "content": "[Previous conversation context has been compressed to save tokens]",
        })

        used = self.count_messages_tokens(compressed)
        for i in range(len(messages) - 1, -1, -1):
            if i in preserved_indices:
                compressed.append(messages[i])
                used += self.count_messages_tokens([messages[i]])
                continue
            tokens = self.count_messages_tokens([messages[i]])
            if used + tokens <= budget:
                compressed.append(messages[i])
                used += tokens
            else:
                break

        compressed.reverse()
        return compressed
