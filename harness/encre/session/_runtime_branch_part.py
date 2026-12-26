import contextlib
import logging
import time
from typing import Any
from encre.session.persistence import BranchMeta
from encre.utils.msg_shape import is_synthetic_user_message as _is_synthetic_user_message

logger = logging.getLogger('encre.session')


class _EncreSessionBranchMixin:
    def _get_next_seq(self, branch_id: str) -> int:
        return self._branch_last_seq.get(branch_id, -1) + 1

    def get_branch_messages(
        self,
        branch_id: str,
        *,
        sanitize_for_model: bool = True,
    ) -> list[dict[str, Any]]:
        lineage: list[str] = []
        current = self.branches.get(branch_id)
        while current:
            lineage.insert(0, current.id)
            current = self.branches.get(current.parent_branch_id) if current.parent_branch_id else None

        if not lineage and branch_id == f"br_{1:04d}":
            lineage = [branch_id]

        result: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        seen_system = False
        for i, bid in enumerate(lineage):
            branch_meta = self.branches.get(bid) if i > 0 else None
            msgs = sorted(
                [m for m in self.messages if m.get("branch_id") == bid],
                key=lambda m: m.get("seq_in_branch", 0),
            )
            if i < len(lineage) - 1:
                next_meta = self.branches.get(lineage[i + 1])
                if next_meta and next_meta.fork_point_message_id:
                    truncated: list[dict[str, Any]] = []
                    for m in msgs:
                        truncated.append(m)
                        if m.get("id", "") == next_meta.fork_point_message_id:
                            break
                    msgs = truncated
            if branch_meta and branch_meta.fork_point_message_id:
                first_id = msgs[0].get("id", "") if msgs else ""
                if first_id == branch_meta.fork_point_message_id:
                    msgs = msgs[1:]
            for m in msgs:
                mid = m.get("id", "")
                if m.get("role") == "system":
                    # Each branch carries its own system message (different
                    # ``id``) so id-dedup misses them; keep only the FIRST
                    # (current branch's) system message when merging lineage,
                    # otherwise the context accumulates stale system prompts
                    # from every fork point.
                    if seen_system:
                        continue
                    seen_system = True
                if mid and mid in seen_ids:
                    continue
                if mid:
                    seen_ids.add(mid)
                result.append(m)

        if branch_id == f"br_{1:04d}":
            # The comprehension below already yields messages in
            # ``self.messages`` order; the old sorted(key=list.index) was an
            # O(n^2) no-op and is removed.
            legacy = [m for m in self.messages if m.get("branch_id") is None]
            for m in legacy:
                mid = m.get("id", "")
                if mid and mid in seen_ids:
                    continue
                if mid:
                    seen_ids.add(mid)
                result.append(m)

        if not sanitize_for_model:
            return result

        # Sanitize: drop renderer-only annotations before the messages
        # reach the LLM.  These are the ``_client_id`` keys attached by
        # ``add_message`` (assistant tool_calls) and ``add_tool_result``
        # (tool role messages) for renderer correlation.  OpenAI-compatible
        # backends reject unknown fields, so they have to be stripped on
        # the way out.  We deep-copy the touched fields to avoid mutating
        # the persisted session state.
        sanitized: list[dict[str, Any]] = []
        for m in result:
            touched = False
            tcs = m.get("tool_calls")
            new_tcs: list[dict[str, Any]] | None = None
            if tcs:
                new_tcs = [
                    {k: v for k, v in tc.items() if k != "_client_id"}
                    for tc in tcs if isinstance(tc, dict)
                ]
                touched = True
            has_client_id_msg = m.get("_client_id") is not None
            if not touched and not has_client_id_msg:
                sanitized.append(m)
                continue
            mm = dict(m)
            if new_tcs is not None:
                mm["tool_calls"] = new_tcs
            if has_client_id_msg:
                mm.pop("_client_id", None)
            sanitized.append(mm)
        return sanitized

    def get_renderer_messages(self) -> list[dict[str, Any]]:
        """Return active-branch messages with renderer correlation metadata."""
        messages = self.get_branch_messages(
            self.active_branch_id,
            sanitize_for_model=False,
        )
        return [dict(message) for message in messages]

    def create_branch(self, from_branch_id: str, fork_point_message_id: str) -> BranchMeta:
        self._branch_counter += 1
        new_id = f"br_{self._branch_counter:04d}"
        meta = BranchMeta(
            id=new_id,
            parent_branch_id=from_branch_id,
            fork_point_message_id=fork_point_message_id,
            created_at=time.time(),
        )
        self.branches[new_id] = meta
        return meta

    def retry_at_user_index(self, user_index: int) -> tuple[str, BranchMeta]:
        """Fork at the N-th user message (0-based, within the active branch context).

        Finds the user message by its index across messages visible in the
        current branch context (not all messages in the session), creates a
        new branch forking from that message, and switches to the new branch.
        Returns (user_message_text, new_branch).

        Using the active branch context ensures the index matches what the
        frontend computes from displayed messages.  Counting across ALL
        messages would include user messages from unrelated branches and
        shift the index, causing the fork point to point to the wrong message.

        Compaction-generated synthetic user messages (summary block, active
        archive, archive hint, workspace context) are excluded to match the
        renderer projection: the frontend sees them as a ``compact_marker``
        divider (or nothing at all), not as user turns.  Counting them here
        shifted every index after a compaction, making the fork point land on
        the WRONG message -- the user-visible "rollback deleted my message"
        bug.
        """
        branch_msgs = self.get_branch_messages(self.active_branch_id)
        user_msgs = [
            m for m in branch_msgs
            if m.get("role") == "user" and not _is_synthetic_user_message(m)
        ]
        if user_index < 0 or user_index >= len(user_msgs):
            raise ValueError(
                f"User message index {user_index} out of range "
                f"(total user messages in active branch: {len(user_msgs)})"
            )
        target = user_msgs[user_index]
        # Find the actual session message by matching content+role (ID may differ
        # across branches for the same logical message).  Fall back to ID match.
        msg_id = target.get("id", "")
        if msg_id:
            # Verify the target message exists in the session (it should).
            session_match = next((m for m in self.messages if m.get("id") == msg_id), None)
            if not session_match:
                raise ValueError(f"User message {msg_id} not found in session")
        else:
            raise ValueError(f"User message at index {user_index} has no ID")

        original_branch = target.get("branch_id", self.active_branch_id)
        branch = self.create_branch(original_branch, msg_id)
        self.switch_branch(branch.id)

        content = target.get("content", "")
        if isinstance(content, list):
            texts = [
                b.get("text", "")
                for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            ]
            content = " ".join(texts)
        return str(content), branch

    def retry_assistant(self, message_id: str) -> tuple[str, BranchMeta]:
        target = None
        for m in self.messages:
            if m.get("id", "").endswith(f":M:{message_id}") or m.get("id") == message_id:
                target = m
                break
        if not target:
            raise ValueError(f"Message {message_id} not found")

        parent_id = target.get("parent_id")
        if not parent_id:
            raise ValueError("Cannot retry: no parent message")
        parent = None
        for m in self.messages:
            if m.get("id") == parent_id:
                parent = m
                break
        if not parent:
            raise ValueError("Parent message not found")

        original_branch = target.get("branch_id", self.active_branch_id)
        branch = self.create_branch(original_branch, parent_id)
        self.switch_branch(branch.id)
        return parent_id, branch

    def switch_branch(self, branch_id: str) -> None:
        if branch_id in self.branches:
            self.active_branch_id = branch_id

    def is_expired(self) -> bool:
        age = time.time() - self.created_at
        max_age_seconds = self.config.session_max_age_hours * 3600
        return age > max_age_seconds

    def is_max_turns_reached(self) -> bool:
        if self.config.max_turns <= 0:
            return False
        if self.turn_count >= self.config.max_turns:
            logger.warning(
                "[is_max_turns_reached] turn=%d max=%d",
                self.turn_count, self.config.max_turns,
            )
            return True
        return False

    def get_context_messages(self) -> list[dict[str, Any]]:
        cached = self._context_cache.get(self.active_branch_id)
        if cached is not None:
            return cached
        msgs = self.get_branch_messages(self.active_branch_id)
        # Overlay the compacted-context view: compressed prefix + every
        # message appended after the watermark.  The persisted branch itself
        # is never touched by compaction, so a stale overlay is only possible
        # when the branch shrank below the watermark (rollback / restore) --
        # in that case the overlay is discarded and the raw branch is used.
        view = self.compacted_view
        if view and view.get("branch_id") == self.active_branch_id:
            upto = view.get("upto", -1)
            if isinstance(upto, int) and upto >= 0 and self._branch_last_seq.get(self.active_branch_id, -1) >= upto:
                tail = [
                    m for m in msgs
                    if isinstance(m.get("seq_in_branch"), int) and m["seq_in_branch"] > upto
                ]
                msgs = list(view.get("messages") or []) + tail
            else:
                self.compacted_view = None
        self._context_cache[self.active_branch_id] = msgs
        return msgs

    def apply_compacted_view(
        self,
        branch_id: str,
        view_messages: list[dict[str, Any]],
        upto_seq: int,
        *,
        reason: str = "unknown",
        source_count: int = 0,
    ) -> None:
        """Install a compaction result as the model-context overlay.

        This is the ONLY way compaction output reaches the model context:
        the persisted branch messages are left untouched (append-only), so
        no turn file ever loses content.  ``upto_seq`` is the highest
        ``seq_in_branch`` of the branch the compaction consumed; messages
        with a higher seq are appended verbatim after the view on every
        request.  Any history rewrite elsewhere invalidates the overlay.
        """
        boundary = {
            "boundary_id": f"cmp_{branch_id}_{int(upto_seq)}_{len(view_messages)}",
            "branch_id": branch_id,
            "upto": int(upto_seq),
            "reason": reason or "unknown",
            "view_count": len(view_messages),
            "source_count": int(source_count or 0),
            "created_at": time.time(),
        }
        self.compacted_view = {
            "branch_id": branch_id,
            "upto": int(upto_seq),
            "messages": list(view_messages),
            "boundary": boundary,
        }
        self.mark_messages_dirty()
        # Record the overlay so the trajectory stays a faithful replay
        # source.  Unlike the old ``history.replaced`` nothing was destroyed
        # -- the persisted history is intact; only the model's view changed.
        _sink = getattr(self, "trajectory_sink", None)
        if callable(_sink):
            with contextlib.suppress(Exception):
                _sink("context.compacted", {
                    "branch_id": branch_id,
                    "upto": int(upto_seq),
                    "view_count": len(view_messages),
                    "source_count": int(source_count or 0),
                    "reason": boundary["reason"],
                    "boundary_id": boundary["boundary_id"],
                    "branch_count": self._branch_last_seq.get(branch_id, -1) + 1,
                })

    def compaction_boundary(self) -> dict[str, Any]:
        """Structured metadata for the active compacted view, or ``{}``.

        Oldly persisted overlays without the explicit ``boundary`` record are
        normalized on read so callers never have to branch on schema age.
        """
        view = self.compacted_view
        if not isinstance(view, dict):
            return {}
        raw = view.get("boundary")
        if isinstance(raw, dict):
            return dict(raw)
        messages = view.get("messages") or []
        return {
            "boundary_id": f"cmp_{view.get('branch_id', '')}_{view.get('upto', -1)}_{len(messages)}",
            "branch_id": str(view.get("branch_id", "")),
            "upto": int(view.get("upto", -1) or -1),
            "reason": "unknown",
            "view_count": len(messages),
            "source_count": 0,
            "created_at": 0.0,
        }

    def _switch_round_watermark(self, branch_id: str) -> tuple[int, int]:
        """Burst identity for model-switch coalescing.

        ``(seq of the last REAL user message in the branch, completed turn
        count)``.  Two switches that share it happened inside the same
        round with no new user input between them: tombstones, streaming
        output and compaction blocks never move it, so a whole fallback
        burst (and any number of idle manual switches) collapses into a
        single notice.
        """
        user_seq = -1
        for m in self.messages:
            if m.get("branch_id") != branch_id or m.get("role") != "user":
                continue
            if _is_synthetic_user_message(m):
                continue
            s = m.get("seq_in_branch")
            if isinstance(s, int) and s > user_seq:
                user_seq = s
        return user_seq, int(self.turn_count)

    def _last_real_user_ts(self, branch_id: str) -> float:
        """Timestamp of the last REAL user message in the branch.

        A seq/turn watermark silently breaks when a session is rebuilt and
        its messages are renumbered (a burst of switches then looks like
        two separate rounds and produces two lines).  Message timestamps
        are stable across rebuilds, so this is the coalescing key that
        survives a restart.
        """
        ts = 0.0
        for m in self.messages:
            if m.get("branch_id") != branch_id or m.get("role") != "user":
                continue
            if _is_synthetic_user_message(m):
                continue
            ts = max(ts, float(m.get("created_at") or m.get("timestamp") or 0))
        return ts

    def record_ui_notice(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        notice_id: str = "",
        anchor_id: str = "",
        branch_id: str = "",
    ) -> dict[str, Any]:
        """Append a UI notice (``"compact"`` / ``"model_switch"``).

        Args:
            kind: Notice kind -- ``"compact"`` or ``"model_switch"``.
            payload: Kind-specific fields (token/message counts for a
                compaction; from/to model ids for a switch).
            notice_id: Stable id shared with the live event so the client
                can dedupe; generated when empty.
            anchor_id: Server id of the message the notice belongs AFTER
                (the compaction watermark message, or the last message
                that existed when a manual switch happened).
            branch_id: Branch the anchor belongs to; defaults to the
                active branch.

        Returns:
            The stored notice dict (including its generated id).  For a
            coalesced model switch this is the PREVIOUS notice with its
            ``to_model``/``reason``/``source`` refreshed and its original
            ``from_model`` (the chain start) kept, so callers emit the net
            change under the original id.  A burst that switches away and
            back (net no change) removes the notice entirely; the returned
            dict then carries ``from_model == to_model`` as the removal
            signal for live clients.
        """
        bid = branch_id or self.active_branch_id
        now = int(time.time() * 1000)
        seq = self._branch_last_seq.get(bid, -1)
        notices = self.metadata.get(self.META_UI_NOTICES)
        if not isinstance(notices, list):
            notices = []
        self.metadata[self.META_UI_NOTICES] = notices

        # Model switches COALESCE within one round: every switch made
        # before the next real user message fires is one burst and must end
        # up as a single line showing the net change -- intermediate models
        # that never produced visible output are noise, not history.
        if kind == "model_switch":
            prev = None
            for n in reversed(notices):
                if not isinstance(n, dict) or n.get("branch_id", bid) != bid:
                    continue
                if n.get("kind") == "model_switch":
                    prev = n
                    break
            if (
                prev is not None
                and (
                    (
                        prev.get("user_ts") is not None
                        and prev.get("user_ts") == self._last_real_user_ts(bid)
                    )
                    or (
                        prev.get("user_ts") is None
                        and (prev.get("user_seq"), prev.get("turn"))
                        == self._switch_round_watermark(bid)
                    )
                )
            ):
                prev["to_model"] = str(payload.get("to_model", "") or prev.get("to_model", ""))
                prev["reason"] = str(payload.get("reason", "") or "")
                prev["source"] = str(payload.get("source", "") or prev.get("source", "manual"))
                prev["ts"] = now
                if prev.get("from_model") and prev.get("from_model") == prev.get("to_model"):
                    notices.remove(prev)
                self.updated_at = time.time()
                return prev

        notice = {
            "id": notice_id or f"ui-{kind}-{now}-{len(self.messages)}",
            "kind": kind,
            "seq": int(seq),
            "branch_id": bid,
            "anchor_id": anchor_id or (self._branch_last_message_id.get(bid) or ""),
            "ts": now,
            **payload,
        }
        if kind == "model_switch":
            notice["user_seq"], notice["turn"] = self._switch_round_watermark(bid)
            notice["user_ts"] = self._last_real_user_ts(bid)
        notices.append(notice)
        if len(notices) > self._UI_NOTICES_MAX:
            del notices[: len(notices) - self._UI_NOTICES_MAX]
        self.updated_at = time.time()
        return notice

    def get_ui_notices(self, branch_id: str = "") -> list[dict[str, Any]]:
        """Return persisted UI notices for *branch_id* (active by default)."""
        bid = branch_id or self.active_branch_id
        notices = self.metadata.get(self.META_UI_NOTICES)
        if not isinstance(notices, list):
            return []
        return [n for n in notices if isinstance(n, dict) and n.get("branch_id", bid) == bid]

    def get_summary(self) -> tuple[int, str]:
        if self._summary_cache is not None and self._summary_cache[0] == self._messages_version:
            return self._summary_cache[1], self._summary_cache[2]

        msg_count = 0
        preview = ""
        for m in self.messages:
            if m.get("role") != "user":
                continue
            msg_count += 1
            if preview:
                continue
            c = m.get("content", "")
            if isinstance(c, str) and c.strip():
                preview = c.strip()[:80]
                continue
            if isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "text" and b.get("text", "").strip():
                        preview = b["text"].strip()[:80]
                        break

        self._summary_cache = (self._messages_version, msg_count, preview)
        return msg_count, preview

    def replace_branch_messages(self, branch_id: str, new_messages: list[dict[str, Any]]) -> None:
        other = [m for m in self.messages if m.get("branch_id") != branch_id]
        # Stamp every replacement message with the owning branch and a
        # contiguous seq_in_branch.  Compaction output (``_build_compacted``)
        # creates brand-new dicts for the summary/archive/hint blocks that
        # carry NO branch_id or seq -- without stamping, ``get_branch_messages``
        # filters them out (empty model context on any non-root branch and
        # scrambled legacy-fallback ordering on reload) and ``rollback_to``
        # mis-deletes them (missing seq defaults to 0).  The incoming list is
        # the full replacement for the branch, so renumbering 0..N-1 in list
        # order is the correct, branch-consistent sequence.
        for seq, m in enumerate(new_messages):
            m["branch_id"] = branch_id
            m["seq_in_branch"] = seq
        self.messages = other + new_messages
        # A wholesale branch replacement no longer happens during compaction
        # (compaction uses the view overlay), so reaching this point means a
        # deliberate history rewrite (rollback / checkpoint restore) -- any
        # compacted-context overlay is stale and must go.
        self.compacted_view = None
        last_seq = len(new_messages) - 1 if new_messages else -1
        last_id: str | None = None
        for m in new_messages:
            s = m.get("seq_in_branch", -1)
            if isinstance(s, int) and s >= last_seq:
                last_seq = s
                last_id = m.get("id")
        self._branch_last_seq[branch_id] = last_seq
        self._branch_last_message_id[branch_id] = last_id
        self.mark_messages_dirty()
        # Record the wholesale replacement (compaction / rollback) so the
        # trajectory stays a faithful replay source.
        _sink = getattr(self, "trajectory_sink", None)
        if callable(_sink):
            with contextlib.suppress(Exception):
                _sink("history.replaced", {
                    "branch_id": branch_id,
                    "count": len(new_messages),
                })

    def rebuild_runtime_caches(self) -> None:
        self._branch_last_seq = {}
        self._branch_last_message_id = {}
        self.mark_messages_dirty()
        for branch_id in self.branches:
            self._branch_last_seq.setdefault(branch_id, -1)
            self._branch_last_message_id.setdefault(branch_id, None)
        for m in self.messages:
            branch_id = m.get("branch_id", self.active_branch_id)
            seq = m.get("seq_in_branch", -1)
            if branch_id not in self._branch_last_seq or (isinstance(seq, int) and seq >= self._branch_last_seq[branch_id]):
                self._branch_last_seq[branch_id] = seq if isinstance(seq, int) else self._branch_last_seq.get(branch_id, -1)
                self._branch_last_message_id[branch_id] = m.get("id")
        self._branch_last_seq.setdefault(self.active_branch_id, -1)
        self._branch_last_message_id.setdefault(self.active_branch_id, None)

    def prune_derived_state(self, min_turn: int, *, inclusive: bool = False) -> None:
        """Drop metadata state derived from turns at/after ``min_turn``.

        Editing, deleting and rolling back messages truncates ``messages``,
        but the summary-like state in ``metadata`` (turn summaries, milestone
        summaries, working set, ...) was derived from the OLD conversation.
        None of it is part of the branch message lists, so plain message
        truncation never touches it -- and it keeps leaking removed content
        back into the system prompt ("Prior Turns" / "Current Task" blocks)
        on every later model request.

        Args:
            min_turn: First affected turn number.
            inclusive: Also drop the entry whose ``turn`` equals ``min_turn``.
                Edit / checkout pass True: the redone turn's own summary still
                holds the pre-edit prompt text, so it must go.

        Returns:
            None.
        """
        # Shared metadata keys live in the session layer (no loop import).
        from encre.session.turn_meta import (
            META_DELEGATE_HISTORY,
            META_STUCK_EVENTS,
            META_TASK_STAGE_HISTORY,
            META_TURN_SUMMARIES,
            META_WORKING_SET,
        )
        for key in (META_TURN_SUMMARIES,):
            entries = self.metadata.get(key)
            if not isinstance(entries, list) or not entries:
                continue
            kept: list[dict[str, Any]] = []
            for entry in entries:
                turn = entry.get("turn") if isinstance(entry, dict) else None
                # Entries without a usable turn number cannot be attributed
                # to a surviving turn; drop them instead of leaking
                # unattributable content into the prompt.
                if not isinstance(turn, int):
                    continue
                drop = turn >= min_turn if inclusive else turn > min_turn
                if drop:
                    continue
                kept.append(entry)
            self.metadata[key] = kept
        # Working set / task-stage history / delegation history / stuck
        # events carry no turn numbers and describe work done inside the
        # discarded turns; they cannot be filtered precisely, so reset them
        # and let the following turns rebuild them.
        self.metadata[META_WORKING_SET] = {}
        self.metadata[META_TASK_STAGE_HISTORY] = []
        self.metadata[META_DELEGATE_HISTORY] = []
        self.metadata[META_STUCK_EVENTS] = []

    def clear_history(self) -> None:
        self.messages.clear()
        self.compacted_view = None
        self.metadata.pop(self.META_UI_NOTICES, None)
        self.tool_call_count = 0
        self.turn_count = 0
        self.active_branch_id = f"br_{1:04d}"
        self._branch_counter = 1
        self.branches = {self.active_branch_id: BranchMeta(id=self.active_branch_id, created_at=time.time())}
        self._branch_last_seq = {self.active_branch_id: -1}
        self._branch_last_message_id = {self.active_branch_id: None}
        self.mark_messages_dirty()
        self.updated_at = time.time()
