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

import json
import os
import time
from datetime import UTC, datetime
from typing import Any
from ._runtime_helpers import (
    _DIFF_BLOCK_RE,
    _memory_ref_key,
    _tool_to_icon,
)
from encre.utils.loop_helpers import tool_call_name
from encre.logging_config import get_logger

logger = get_logger('encre.session')


class _EncreSessionArtifactsMixin:
    def capture_file_snapshot(self, file_path: str) -> None:
        """Capture a file's current content BEFORE a write tool modifies it.
        The snapshot is stored base64-encoded in ``file_snapshots`` and used
        by ``restore_file_snapshots()`` during rollback.

        The key is the resolved on-disk path (see
        :func:`encre.tools.path_guard.resolve_write_target`): the tools write
        there, and rollback looks the file up by the same rule.  A path the
        guard would refuse is a path no tool can write, so nothing is
        recorded for it.
        """
        import base64

        from encre.tools.path_guard import resolve_write_target
        target = resolve_write_target(file_path, self)
        if not target:
            return
        # Track the path for the next rollback commit's file states even when
        # a pre-write snapshot already exists (file written in an earlier
        # turn): the commit must still record this turn's post-write content.
        self.files_touched_since_commit.add(target)
        # Only capture the first (oldest) snapshot per file path.
        if target in self.file_snapshots:
            return
        try:
            with open(target, "rb") as fh:
                raw = fh.read(8 * 1024 * 1024)  # cap at 8 MiB
            self.file_snapshots[target] = base64.b64encode(raw).decode("ascii")
        except (FileNotFoundError, IsADirectoryError):
            # File doesn't exist yet — snapshot as empty (deletion on rollback)
            self.file_snapshots[target] = ""
        except (OSError, PermissionError) as exc:
            logger.warning("failed to capture %s: %s", target, exc)

    @staticmethod
    def apply_file_snapshot(file_path: str, b64_content: str) -> bool:
        """Write a base64-encoded snapshot back to *file_path*.

        An empty ``b64_content`` means the file did not exist when the
        snapshot was taken, so an existing file is deleted.  Returns ``True``
        when the file was written (or removed) successfully.
        """
        import base64
        from encre.capabilities.fs import atomic_write, exists, remove
        try:
            if b64_content:
                raw = base64.b64decode(b64_content)
                atomic_write(file_path, raw)
            elif exists(file_path):
                remove(file_path)
            return True
        except (OSError, ValueError) as exc:
            logger.warning("failed to apply %s: %s", file_path, exc)
            return False

    def restore_file_snapshots_for_paths(self, paths: set[str]) -> int:
        """Write captured snapshots for *paths* back to disk and drop them.

        Only files that were touched by the removed/rolled-back turns are
        restored. Paths that are still referenced by kept messages are left
        untouched so earlier user work is not accidentally reverted.
        """
        count = 0
        for file_path in list(paths):
            b64_content = self.file_snapshots.get(file_path)
            if b64_content is None:
                continue
            if self.apply_file_snapshot(file_path, b64_content):
                count += 1
            self.file_snapshots.pop(file_path, None)
        return count

    def restore_file_snapshots(self) -> int:
        """Write all captured file snapshots back to disk.
        Returns the number of files restored.
        """
        return self.restore_file_snapshots_for_paths(set(self.file_snapshots.keys()))

    def revert_manage_ops(self, keep: int) -> int:
        """Undo manage-tool lifecycle ops recorded after the first *keep* entries.

        The journal (``metadata["manage_ops"]``) is append-only; every
        rollback path keeps a prefix of it and inverts the dropped suffix in
        reverse order (last install/uninstall is undone first).  Returns the
        number of ops successfully reverted.
        """
        ops = self.metadata.get("manage_ops") if isinstance(self.metadata, dict) else None
        if not isinstance(ops, list) or keep < 0 or len(ops) <= keep:
            return 0
        reverted = 0
        for op in reversed(ops[keep:]):
            if not isinstance(op, dict):
                continue
            try:
                from encre.builtin_plugins.manage.tool import revert_manage_op
                if revert_manage_op(op):
                    reverted += 1
            except Exception as exc:
                logger.warning(
                    "failed to revert %s: %s",
                    op.get("action"), exc,
                )
        self.metadata["manage_ops"] = ops[:keep]
        return reverted

    def revert_manage_ops_after_turn(self, turn: int) -> int:
        """Revert every manage-tool op recorded in turns after *turn*."""
        ops = self.metadata.get("manage_ops") if isinstance(self.metadata, dict) else None
        if not isinstance(ops, list):
            return 0
        keep = -1
        for i, op in enumerate(ops):
            if isinstance(op, dict) and isinstance(op.get("turn"), int) and op["turn"] > turn:
                keep = i
                break
        if keep < 0:
            return 0
        return self.revert_manage_ops(keep)

    def purge_memory_after_turn(
        self,
        min_turn: int,
        *,
        inclusive: bool = False,
        created_after: float | None = None,
    ) -> int:
        """Retire memory nodes produced by turns after *min_turn*.

        The memdir store is NOT part of the session snapshot, so without
        this the model keeps recalling content from rolled-back turns
        (the "memory did not roll back" symptom).  Nodes are archived in
        the append-only long-term log and dropped from the short-term
        buffer; entries without turn provenance are only touched when
        ``created_after`` is given (legacy-node timestamp fallback).

        Args:
            min_turn: Turn boundary; turns after it are purged.
            inclusive: Also purge entries tagged exactly *min_turn*.
            created_after: Ingestion-time cutoff for untagged legacy nodes
                (the rollback target commit's timestamp).

        Returns:
            Number of memory entries retired.
        """
        store = getattr(self, "memory_layers", None)
        if store is None:
            return 0
        try:
            return store.purge_session_entries(
                self.id, min_turn, inclusive=inclusive, created_after=created_after)
        except Exception as exc:
            logger.warning("failed: %s", exc)
            return 0

    def ensure_undo_stack(self) -> Any:
        """Return this session's LIFO undo stack, creating it lazily.

        The stack persists under ``data/sessions/<id>/undo/`` (the same
        session-dir convention the loop state machine uses for
        ``events.jsonl``) so undo records survive process restarts.  The
        implementation lives in :mod:`encre.session.undo` (no loop import).
        """
        stack = self._undo_stack
        if stack is None:
            from encre.session.undo import UndoStack

            if self.store_key:
                root = self.store_key
            else:
                from encre.storage.session_store import session_storage_key

                root = session_storage_key(self.id or "unknown")
                self.store_key = root
            stack = UndoStack(root)
            self._undo_stack = stack
        return stack

    async def undo(self) -> dict[str, Any]:
        """Undo the most recent write-tool file change (LIFO).

        Pops the top record from the session undo stack and reverts the
        filesystem: ``created`` -> delete the created file; ``modified`` /
        ``deleted`` -> restore the backed-up prior content.  The operation is
        appended to ``<session_dir>/undo/undo.jsonl`` (audit trail for a
        future redo) and, when the state write entry is attached
        (``state_manager`` attribute set by the loop wiring), recorded on the
        session state ledger as ``undo_executed`` / ``undo_empty``.

        Returns:
            ``{"undone": bool, "tool": str, "path": str}`` -- or
            ``{"undone": False}`` when the stack is empty.
        """
        stack = self.ensure_undo_stack()
        state_mgr = getattr(self, "state_manager", None)
        record = stack.pop()
        if record is None:
            stack.log_operation({"ts": datetime.now(UTC).isoformat(), "event": "undo_empty"})
            if state_mgr is not None:
                state_mgr.record("undo_empty")
            return {"undone": False}
        tool = str(record.get("tool", ""))
        path = str(record.get("path", ""))
        restored = stack.restore(record)
        if not restored and record.get("content_available"):
            # Transient I/O failure with a usable backup: push the record
            # back so a retry can succeed.
            stack.push_back(record)
        stack.log_operation({
            "ts": datetime.now(UTC).isoformat(),
            "event": "undo_executed",
            "tool": tool,
            "path": path,
            "action": record.get("action", ""),
            "undone": restored,
            "undo_seq": record.get("undo_seq", 0),
        })
        if state_mgr is not None:
            state_mgr.record("undo_executed", {
                "tool": tool,
                "path": path,
                "action": record.get("action", ""),
                "undone": restored,
            })
        return {"undone": restored, "tool": tool, "path": path}

    def add_reference(self, tool_name: str, summary: str, icon: str = "") -> dict[str, Any]:
        """Record a non-file tool reference (memory, MCP, web, agent, etc.).

        Memory-file references (create/read/update/delete on the same file)
        are merged into one entry so the summary panel shows a single row per
        memory file.  Returns the reference entry dict.
        """
        if not icon:
            icon = _tool_to_icon(tool_name)
        key = _memory_ref_key(tool_name, summary)
        if key:
            for existing in self.references:
                if _memory_ref_key(
                    str(existing.get("tool", "")), str(existing.get("summary", ""))
                ) == key:
                    # Merge: refresh the existing entry instead of appending.
                    existing["tool"] = tool_name
                    existing["summary"] = summary
                    existing["icon"] = icon
                    existing["timestamp"] = time.time()
                    existing["branch_id"] = self.active_branch_id
                    return existing
        entry: dict[str, Any] = {
            "tool": tool_name,
            "summary": summary,
            "icon": icon,
            "timestamp": time.time(),
            "branch_id": self.active_branch_id,
        }
        self.references.append(entry)
        if self.active_branch_id in self.branches:
            self.branches[self.active_branch_id].references.append(entry)
        return entry

    def rebuild_artifacts_from_messages(self) -> None:
        """Scan self.messages and rebuild artifacts from tool call data.

        Parses file paths from tool call arguments (reliable JSON), extracts
        diffs from corresponding tool results, and sets self.artifacts and
        per-branch artifacts.  Called after loading session from disk so that
        artifacts are always authoritative regardless of streaming bugs.
        """
        _file_tool_names = {"file_write", "file_edit", "write_file", "writeFile", "apply_patch"}

        # Result content prefixes that mark a failed execution.  Older
        # sessions do not persist the ``is_error`` flag on tool result
        # messages, so fall back to these markers for legacy data.
        _error_prefixes = (
            "error:",
            "permission denied",
            "tool execution crashed",
            "tool execution was cancelled",
        )

        def _result_is_error(content: str) -> bool:
            head = content.strip().lower()
            return any(head.startswith(p) for p in _error_prefixes)

        # Build tool_call_id -> result lookup
        tool_results: dict[str, str] = {}
        tool_error_ids: set[str] = set()
        for msg in self.messages:
            if msg.get("role") == "tool":
                tcid = msg.get("tool_call_id", "")
                if tcid:
                    tool_results[tcid] = str(msg.get("content", ""))
                    if msg.get("is_error"):
                        tool_error_ids.add(tcid)

        new_artifacts: list[dict[str, Any]] = []
        branch_artifacts: dict[str, list[dict[str, Any]]] = {}
        global_seen: set[str] = set()

        for msg in self.messages:
            if msg.get("role") != "assistant":
                continue
            branch_id = msg.get("branch_id", self.active_branch_id)
            tool_calls = msg.get("tool_calls", [])
            if not tool_calls:
                continue

            for tc in tool_calls:
                func = tc.get("function", {})
                func = func if isinstance(func, dict) else {}
                name = tool_call_name(tc)
                if name not in _file_tool_names:
                    continue

                # Parse arguments to get file_path
                raw_args = func.get("arguments", tc.get("arguments", "{}"))
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        continue
                elif isinstance(raw_args, dict):
                    args = raw_args
                else:
                    continue

                file_path = ""
                if name == "apply_patch":
                    patches = args.get("patches", [])
                    if patches and isinstance(patches, list):
                        file_path = patches[0].get("new_path") or patches[0].get("old_path", "")
                else:
                    file_path = args.get("file_path", "") or args.get("path", "")

                if not file_path:
                    continue

                # Deduplicate globally
                if file_path in global_seen:
                    continue
                global_seen.add(file_path)

                # Get diff text from corresponding tool result
                tc_id = tc.get("id", "")
                result = tool_results.get(tc_id, "")
                # Failed or never-completed calls must not become artifacts.
                if tc_id in tool_error_ids or not result or _result_is_error(result):
                    continue
                diff_text = ""
                if result:
                    m = _DIFF_BLOCK_RE.search(result)
                    if m:
                        diff_text = m.group(1).strip()

                # The write must actually exist on disk; a tool that claimed
                # success without producing the file leaves no artifact.
                if not os.path.isfile(file_path):
                    continue

                name_from_path = os.path.basename(file_path)
                ext = os.path.splitext(file_path)[1].lower().lstrip(".")
                try:
                    size = os.path.getsize(file_path)
                except OSError:
                    size = 0

                entry: dict[str, Any] = {
                    "path": file_path,
                    "name": name_from_path,
                    "ext": ext,
                    "size": size,
                    "tool": name,
                    "created_at": time.time(),
                    "diff_text": diff_text,
                    "branch_id": branch_id,
                }

                new_artifacts.append(entry)
                branch_artifacts.setdefault(branch_id, []).append(entry)

        self.artifacts = new_artifacts
        for bid, arts in branch_artifacts.items():
            if bid in self.branches:
                self.branches[bid].artifacts = arts

    def ensure_artifacts_from_messages(self) -> None:
        """Rebuild artifacts only when none were persisted.

        Artifacts loaded from the summary DB / meta file are authoritative;
        rebuilding from (potentially compacted) messages would drop the file
        operations that were compacted away.  This fallback exists purely for
        legacy sessions that never persisted artifacts.
        """
        if not self.artifacts:
            self.rebuild_artifacts_from_messages()

    def prune_phantom_references(self) -> None:
        """Drop references whose memory file no longer exists on disk.

        Old sessions can contain references created against a memory file
        that was later deleted, or that never existed because the model passed
        a name that did not match the on-disk (sanitized) filename.  Those
        phantom entries pollute the summary panel, so filter them out after
        loading.  Only memory file references are checked; web/MCP/summary
        references have no on-disk counterpart.
        """
        if not self.references:
            return
        from encre.storage.io import key_exists
        from encre.storage.keys import storage_key

        keep: list[dict[str, Any]] = []
        for ref in self.references:
            tool = str(ref.get("tool", "")).lower()
            if tool.startswith("memory_") and tool not in (
                "memory_search",
                "memory_profile",
            ):
                fn = str(ref.get("summary", ""))
                for prefix in ("Memory: ", "Read memory: ", "Deleted memory: "):
                    if fn.startswith(prefix):
                        fn = fn[len(prefix):]
                        break
                if not fn.endswith(".md"):
                    fn += ".md"
                try:
                    exists = key_exists(storage_key("memory", fn))
                except ValueError:
                    exists = False
                if not exists:
                    continue
            keep.append(ref)
        if len(keep) != len(self.references):
            self.references = keep
