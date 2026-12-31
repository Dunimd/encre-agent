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

__doc__ = """Checkpoint / rollback collaborator for :class:`EncreSession`.

A pure leaf: it imports nothing from :mod:`encre.session.runtime`, so the
dependency arrow stays one-way.  It works with the :class:`SessionCheckpoint`
value object (defined in persistence) and the :class:`SessionCheckpoints` mixin that carries
``checkpoint``/``rollback``/``rollback_to``/``list_checkpoints`` -- the
snapshot-and-time-travel half of a session.

``SessionCheckpoint`` is re-exported through
:mod:`encre.session.persistence` (which imports it from here) so existing
``from encre.session.runtime import SessionCheckpoint`` callers keep
working unchanged.
"""


import copy
import time
import uuid
from typing import Any

from encre.session.persistence import (
    BranchMeta,
    SessionCheckpoint,
    _extract_file_paths_from_messages,
)
from encre.utils.msg_shape import is_synthetic_user_message
from encre.logging_config import get_logger

logger = get_logger("encre.session")


class SessionCheckpoints:
    """Mixin: checkpoint snapshots and time-travel for a session.

    Duck-typed against the host session (``messages``, ``branches``,
    ``_checkpoints``, ``_max_checkpoints``, the file-snapshot helpers, ...).
    """

    def _record_state(self, kind: str, payload: dict[str, Any]) -> None:
        """Append a checkpoint/rollback marker to the session state ledger.

        Rollback is a state change that replay and audit must be able to see,
        so it goes through the single state write entry (``StateManager``)
        along with loop transitions and metadata changes.  A session used
        without a wired loop simply has no ledger and skips the marker.
        """
        state_mgr = getattr(self, "state_manager", None)
        if state_mgr is not None:
            state_mgr.record(kind, payload)

    def rollback_to(
        self,
        branch_id: str,
        message_id: str,
        include_target: bool = False,
    ) -> tuple[list[str], str, bool]:
        """Cross-branch hard rollback.

        Finds the target message across ALL branches (not just ``branch_id``),
        removes all messages after it in that branch -- and, with
        ``include_target``, the target message itself (the rollback-edit
        semantic: the client re-enters the text in its composer) -- wipes
        every descendant branch entirely, restores file snapshots, rebuilds
        artifacts, filters references to the rollback point, and switches to
        the target branch.

        Removing the target in THIS pass (instead of a second filter in the
        protocol handler) keeps one authoritative boundary: the old handler
        re-filter used a different branch condition and diverged from the
        truncation, which left the branch tree and the transcript disagreeing.

        Returns ``(removed_message_ids, actual_target_branch_id, target_found)``.
        ``target_found`` is True only when the target message actually exists in
        the session; a missing target is NOT the same as a target that is the
        last message in its branch (which yields an empty ``removed`` list but
        is still a valid rollback point).
        """
        target_msg = None
        target_branch_id = None
        for m in self.messages:
            mid = m.get("id", "")
            if mid.endswith(f":M:{message_id}") or mid == message_id:
                target_msg = m
                # Legacy rows carry no ``branch_id``; the caller names the
                # branch it is displaying, which for such a session is the
                # root branch those rows belong to.
                target_branch_id = m.get("branch_id") or branch_id or ""
                break
        if target_msg is None:
            return [], branch_id, False

        # Collect all descendant branch IDs of the target branch
        descendant_ids: set[str] = {target_branch_id}
        changed = True
        while changed:
            changed = False
            for bid, bmeta in list(self.branches.items()):
                if bmeta.parent_branch_id in descendant_ids and bid not in descendant_ids:
                    descendant_ids.add(bid)
                    changed = True

        # Remove:
        #   - every message positioned after the target inside the target
        #     branch (ordered by ``seq_in_branch``, list order as tie-break)
        #   - ALL messages in descendant branches (they are wiped entirely)
        #
        # Truncation used to compare ``seq_in_branch`` numerically, which left
        # real turns behind whenever a seq was missing (legacy messages) or
        # duplicated (a stale ``_branch_last_seq`` after a reload). Those
        # survivors are the user-visible "rolled back, but the reply is still
        # there" ghost: the renderer keeps re-rendering a turn the user already
        # discarded. Ordering the branch and cutting at the target's position
        # makes the truncation independent of seq hygiene.
        #
        # Messages without a ``branch_id`` are pre-branch legacy rows: they are
        # only ever surfaced as part of the root branch lineage
        # (``get_branch_messages``), so they belong to ``br_0001`` here too.
        _root_branch_id = f"br_{1:04d}"

        def _owned_branch(m: dict[str, Any]) -> str:
            branch = m.get("branch_id")
            if branch:
                return branch
            return _root_branch_id if target_branch_id == _root_branch_id else ""

        ordered = sorted(
            enumerate(self.messages),
            key=lambda pair: (
                pair[1].get("seq_in_branch")
                if isinstance(pair[1].get("seq_in_branch"), int)
                else 0,
                pair[0],
            ),
        )
        cut_position = next(
            (
                pos
                for pos, (_idx, m) in enumerate(ordered)
                if m is target_msg
            ),
            -1,
        )
        position_of = {list_idx: pos for pos, (list_idx, _m) in enumerate(ordered)}

        # Collect the removed message dicts BEFORE truncation: the file
        # restore below needs their tool_calls, and extracting them from
        # ``self.messages`` after the reassignment always yielded an empty
        # set, which silently disabled file rollback on this path.
        removed: list[str] = []
        removed_msgs: list[dict[str, Any]] = []
        remaining: list[dict[str, Any]] = []
        for idx, m in enumerate(self.messages):
            mbranch = _owned_branch(m)
            remove = False
            if mbranch == target_branch_id and cut_position >= 0:
                if position_of.get(idx, -1) > cut_position:
                    remove = True
            elif mbranch in descendant_ids:
                remove = True
            # Identity match on purpose: the target itself is never past the
            # cut position, so ``include_target`` is the only rule that can
            # remove it.
            if include_target and m is target_msg:
                remove = True
            if remove:
                removed.append(m.get("id", ""))
                removed_msgs.append(m)
            else:
                remaining.append(m)

        # Evolution signal: the assistant output this rollback removed is the
        # user rejecting an answer.  Capture it together with the user request
        # it replied to; the turn-end hook pairs it with the answer that
        # survives, which is the "rejected vs accepted" lesson.
        self._record_answer_rejection(removed_msgs)
        self.messages = remaining
        # History shrank: any compacted-context overlay is stale.
        self.compacted_view = None
        self._allow_history_shrink = True

        # Purge descendant branches from the tree
        for bid in descendant_ids:
            if bid != target_branch_id:
                self.branches.pop(bid, None)
                self._branch_last_seq.pop(bid, None)
                self._branch_last_message_id.pop(bid, None)

        # Switch to the target branch and update its metadata
        if target_branch_id in self.branches:
            self.active_branch_id = target_branch_id
            meta = self.branches[target_branch_id]
            meta.messages_count = sum(1 for m in self.messages if m.get("branch_id") == target_branch_id)
            branch_msgs = [m for m in self.messages if m.get("branch_id") == target_branch_id]
            total = self.count_messages_tokens(branch_msgs)
            meta.tokens = {"input": total, "output": 0, "total": total}
            meta.artifacts = []
            meta.references = []
            meta.compactions = []

        # Recalculate counters from remaining messages
        branch_msgs = [m for m in self.messages if m.get("branch_id") == target_branch_id]
        self.turn_count = sum(1 for m in branch_msgs if m.get("role") == "assistant")
        self.tool_call_count = sum(
            1 for m in branch_msgs
            if m.get("role") == "assistant" and m.get("tool_calls")
        )
        # The removed turns still live on in metadata-derived prompt blocks
        # (turn summaries, milestones, working set, ...); prune everything at
        # or after the rollback point so the model cannot see them anymore.
        self.prune_derived_state(self.turn_count, inclusive=False)
        # Manage-tool lifecycle ops (installs/uninstalls recorded by the
        # manage builtin) performed after the rollback point are undone, so a
        # rolled-back conversation does not keep their effects.
        self.revert_manage_ops_after_turn(self.turn_count)
        # Memory nodes judged out of the removed turns must stop being
        # recalled, otherwise the model keeps "remembering" rolled-back
        # content (memory is not part of the session snapshot).  The
        # rollback point's wall-clock time is the fallback cutoff for nodes
        # written before turn tagging existed: without it an untagged node
        # from a discarded turn was never matched, let alone retired.
        _rollback_ts = target_msg.get("created_at", 0) / 1000.0 or None
        self.purge_memory_after_turn(
            self.turn_count, created_after=_rollback_ts,
        )

        # Hard-rollback: revert only file operations performed by the removed
        # messages. Files touched by kept messages must stay as-is so that
        # work done before the rollback point is not accidentally reverted.
        #
        # The pre-write snapshot in ``file_snapshots`` is the FIRST write of the
        # session for a path, so for anything written in more than one turn it
        # predates the rollback point.  The authoritative "what did this file
        # look like at the rollback point" answer is therefore the commit-time
        # file state, which must win over the pre-write snapshot for every
        # path it covers.  Paths with no commit state (the file was never
        # committed, or the commit chain is missing) fall back to the
        # pre-write snapshot, which is exactly right for those.
        removed_files = _extract_file_paths_from_messages(removed_msgs, self)
        kept_files = _extract_file_paths_from_messages(self.messages, self)
        files_to_restore = removed_files - kept_files
        restored = 0
        commit_states: dict[str, str] = {}
        if removed_files:
            try:
                from encre.rollback import EncreRollbackGit
                # Wall-clock as-of, not a turn-count filter: turn_count is
                # recounted per branch after a rollback, so it disagrees with
                # the branch the historical commits were taken on.
                # File-state as-of boundary: the FIRST REMOVED message's
                # wall-clock time, not the target's.  The target turn's own
                # commit lands microseconds AFTER the target message (the
                # loop commits at end of turn), so a target-timestamp filter
                # excluded it and left shared files at their newest content
                # instead of the rollback point's commit state.  Every
                # commit strictly before the first removed message belongs
                # to kept history by construction.
                _removed_created = [
                    m.get("created_at", 0) for m in removed_msgs
                    if m.get("created_at", 0)
                ]
                _file_state_ts = (
                    min(_removed_created) / 1000.0 if _removed_created else _rollback_ts
                )
                commit_states = EncreRollbackGit().file_states_asof(
                    self.id,
                    _file_state_ts,
                    excluded_message_ids={
                        m.get("id") for m in removed_msgs
                        if isinstance(m.get("id"), str) and m.get("id")
                    },
                )
            except Exception as exc:
                logger.warning(
                    "commit file-state lookup failed: %s", exc)
                commit_states = {}
        for file_path in files_to_restore:
            if file_path in commit_states:
                if self.apply_file_snapshot(file_path, commit_states[file_path]):
                    restored += 1
                continue
            restored += self.restore_file_snapshots_for_paths({file_path})
        # Files written by BOTH kept and removed turns: only commit-time state
        # can restore them without also reverting the kept turns' work.
        for file_path in removed_files & kept_files:
            if file_path in commit_states and self.apply_file_snapshot(
                    file_path, commit_states[file_path]):
                restored += 1
        if restored:
            logger.info("restored %d file(s) from snapshots", restored)
        self.rebuild_artifacts_from_messages()
        target_created_at = target_msg.get("created_at", 0) / 1000.0
        self.references = [
            r for r in self.references
            if r.get("branch_id", "") not in descendant_ids
            and not (r.get("branch_id") == target_branch_id and r.get("timestamp", 0) > target_created_at)
        ]
        # Rebuild runtime caches against the SHRUNK list: the stale
        # last-seq / last-message-id values pointed at removed messages,
        # so a new message would chain onto a parent that no longer
        # exists.  rebuild_runtime_caches also clears the context cache.
        self.rebuild_runtime_caches()
        self.updated_at = time.time()
        # Recalculate last_message_at from the newest remaining message
        timestamps = [m.get("created_at", 0) for m in self.messages]
        self.last_message_at = max(timestamps) / 1000.0 if timestamps else time.time()
        self._record_state(
            "rollback_to",
            {
                "target_message_id": message_id,
                "branch_id": target_branch_id,
                "removed": len(removed),
            },
        )
        return removed, target_branch_id, True

    def checkpoint(self, label: str = "") -> str:
        if self._max_checkpoints <= 0:
            return ""
        cid = str(uuid.uuid4())[:12]
        meta = copy.deepcopy(self.metadata)
        meta["_branch_state"] = {
            "active_branch_id": self.active_branch_id,
            "_branch_counter": self._branch_counter,
            "branches": {k: v.__dict__ for k, v in self.branches.items()},
        }
        cp = SessionCheckpoint(
            checkpoint_id=cid,
            label=label,
            messages=copy.deepcopy(self.messages),
            tool_call_count=self.tool_call_count,
            turn_count=self.turn_count,
            metadata=meta,
            plan_items=copy.deepcopy(self.plan_items),
            artifacts=copy.deepcopy(self.artifacts),
            references=copy.deepcopy(self.references),
            file_snapshots=dict(self.file_snapshots),
            created_at=time.time(),
        )
        self._checkpoints[cid] = cp
        while len(self._checkpoints) > self._max_checkpoints:
            self._checkpoints.popitem(last=False)
        return cid

    def _record_answer_rejection(self, removed_msgs: list[dict[str, Any]]) -> None:
        """Feed the removed assistant output to the answer-lesson store.

        Best effort: evolution capture must never be able to fail a rollback.

        Args:
            removed_msgs: The message dicts the rollback is about to remove.
        """
        try:
            rejected = [
                str(m.get("content") or "")
                for m in removed_msgs
                if m.get("role") == "assistant" and (m.get("content") or "").strip()
            ]
            if not rejected:
                return
            from encre.improve.evolution.answer_lessons import get_shared_lesson_store

            # The request the removed exchange answered: the nearest user
            # message at or before the removed range.
            request_text = ""
            for m in removed_msgs:
                if m.get("role") == "user" and not is_synthetic_user_message(m):
                    request_text = str(m.get("content") or "")
                    break
            if not request_text:
                for m in reversed(self.messages):
                    if m.get("role") == "user" and not is_synthetic_user_message(m):
                        request_text = str(m.get("content") or "")
                        break
            get_shared_lesson_store().record_rejection(
                request_text, "\n\n".join(rejected), source="rollback"
            )
        except Exception:
            logger.debug("answer-rejection capture failed", exc_info=True)


    def rollback(self, checkpoint_id: str) -> bool:
        cp = self._checkpoints.get(checkpoint_id)
        if cp is None:
            return False
        # Restore file snapshots FIRST so files are reverted before message
        # history is reloaded (the frontend may trigger a render immediately).
        restored = self.restore_file_snapshots()
        if restored:
            logger.info("restored %d file(s) from snapshots", restored)
        self.messages = copy.deepcopy(cp.messages)
        # Checkpoint restore rewrites history: the compacted-context overlay
        # no longer matches and must be discarded.
        self.compacted_view = None
        self._allow_history_shrink = True
        self.tool_call_count = cp.tool_call_count
        self.turn_count = cp.turn_count
        self.metadata = copy.deepcopy(cp.metadata)
        self.plan_items = copy.deepcopy(cp.plan_items)
        self.artifacts = copy.deepcopy(cp.artifacts)
        self.references = copy.deepcopy(cp.references)
        # Also restore the file snapshots that existed at checkpoint time
        # so subsequent rollbacks within the same session can still revert.
        self.file_snapshots = dict(cp.file_snapshots)
        branch_state = cp.metadata.get("_branch_state", {})
        if branch_state:
            self.active_branch_id = branch_state.get("active_branch_id", self.active_branch_id)
            self._branch_counter = branch_state.get("_branch_counter", self._branch_counter)
            branches_data = branch_state.get("branches", {})
            if branches_data:
                self.branches = {}
                for k, v in branches_data.items():
                    self.branches[k] = BranchMeta(**v)
        self.rebuild_runtime_caches()
        self.updated_at = time.time()
        self._record_state(
            "checkpoint_rolled_back",
            {"checkpoint_id": checkpoint_id, "turn": self.turn_count},
        )
        return True

    def list_checkpoints(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for cp in self._checkpoints.values():
            result.append({
                "checkpoint_id": cp.checkpoint_id,
                "label": cp.label,
                "message_count": len(cp.messages),
                "tool_call_count": cp.tool_call_count,
                "turn_count": cp.turn_count,
                "plan_items_count": len(cp.plan_items),
                "artifacts_count": len(cp.artifacts),
                "created_at": cp.created_at,
            })
        return result

    def clear_checkpoints(self) -> None:
        self._checkpoints.clear()
