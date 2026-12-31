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

__doc__ = """Control surface mixin: modes, permissions, commands, reviews.

Holds the external control API of :class:`~encre.loop.runner.EncreLoop` --
everything the desktop UI / protocol handlers drive: mode transitions,
permission & question resolution, active slash commands, tool-set
selection, and spec review persistence.
"""

import asyncio
import os
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.loop.stability import BACKGROUND_PRIORITY, INTERACTIVE_PRIORITY
from encre.utils.loop_helpers import tool_call_name
from encre.loop.state import LoopState as LoopRunState
from encre.utils.types import GoalModeChanged, create_review_data

logger = get_logger(__name__)


def _resolve_loop_permission(
    loop: Any,
    decision: bool | None = None,
    remember: bool = False,
    *,
    rule: str = "",
    approve: bool | None = None,
) -> None:
    """Validate and forward a permission decision to *loop*'s single resolver.

    Shared by ``EncreAgent.resolve_permission`` and
    ``EncreSDK.resolve_permission`` so both callers adapt to the canonical
    ``EncreLoop.resolve_permission(..., rule=...)`` contract instead of the
    loop carrying compatibility branches for older entry-point shapes.
    """
    if decision is None and approve is None:
        raise TypeError("resolve_permission requires a decision (or approve=)")
    effective = approve if decision is None else decision
    if not isinstance(effective, bool) or not isinstance(remember, bool):
        raise TypeError("resolve_permission requires boolean decision and remember values")
    loop.resolve_permission(effective, remember, rule=rule)


def _plugin_hosts_for(reg: Any) -> list:
    """Plugin hosts to consult: the agent host first, then the shared one."""
    hosts: list = []
    agent_host = getattr(reg, "agent_host", None)
    if agent_host is not None:
        hosts.append(agent_host)
    shared_host = getattr(reg, "host", None)
    if shared_host is not None and shared_host not in hosts:
        hosts.append(shared_host)
    return hosts


class LoopControlMixin:
    """Mode, permission, command, and review control surface for the agent loop.

    This mixin exposes the external API that the desktop UI and protocol
    handlers drive.  It bridges to three internal managers:

    - :attr:`_mode_mgr` -- owns the mode state machine (normal / goal /
      spec), the standing goal, and permission/question waits.
    - :attr:`_cmd_mgr` -- tracks the active slash command and its prompt.
    - :attr:`spec_engine` -- parses specification outputs and persists
      spec review artifacts to disk.

    Mode transitions are atomic through :meth:`set_mode`: changing mode
    recalculates the active tool set so the model always sees the right
    tools for the current workflow.  Review submissions yield
    ``AgentEvent`` streams (``__review__`` / ``__spec_data__``) that
    the renderer displays as review cards.
    """

    # ── Public control-surface accessors ───────────────────────
    # Product and protocol layers use these instead of reaching into the
    # loop's private ``_state_mgr`` / ``_mode_mgr`` / prompt cache fields.

    @property
    def state_manager(self) -> Any:
        """Return the loop's turn-state manager."""
        return self._state_mgr

    @property
    def mode_manager(self) -> Any:
        """Return the loop's mode manager."""
        return self._mode_mgr

    def clear_prompt_cache(self) -> None:
        """Drop the cached system prompt so the next turn rebuilds it."""
        self._sys_prompt_cache = None
        self._sys_prompt_cache_key = None

    # ── ModeManager bridge properties ──────────────────────────
    # External code (executor.py, _run_impl inline sites) accesses
    # these attributes directly on EncreLoop.  The properties forward to
    # ModeManager so the old access patterns still work.

    # --- Pending user messages (single queue) --------------------------------

    #: Source tags classified as interactive steering; everything else
    #: (automation backlogs, queued prompts) is treated as background and
    #: drains after interactive messages (priority first, then FIFO).
    _INTERACTIVE_SOURCES = frozenset({"steering"})

    def enqueue_user_message(
        self,
        text: str,
        source: str = "steering",
        priority: int | None = None,
    ) -> bool:
        """Queue a mid-run user message -- the single pending-message path.

        Bridges into the steer queue
        (:class:`encre.loop.stability.SteerQueue`, owned by the wiring
        mixin), which drains before every model call with interactive
        messages ordered ahead of background backlogs (priority, then
        FIFO).  Interactive sources default to ``INTERACTIVE_PRIORITY``;
        everything else to ``BACKGROUND_PRIORITY``, unless an explicit
        *priority* is supplied.  Every enqueue is recorded on the session
        state ledger (``inbox_enqueue``).

        Args:
            text: The user message text.
            source: Free-form origin tag (e.g. ``"steering"``, ``"queued"``).
            priority: Optional explicit drain priority (lower = earlier).

        Returns:
            ``True`` when queued; ``False`` for empty text.
        """
        if not text or not text.strip():
            return False
        tag = source or "steering"
        if priority is None:
            priority = (
                INTERACTIVE_PRIORITY if tag in self._INTERACTIVE_SOURCES else BACKGROUND_PRIORITY
            )
        self._steer_queue.push(text, priority=priority)
        self._state_mgr.record("inbox_enqueue", {"source": tag, "preview": text[:200]})
        logger.info(
            "queued message from %s (priority=%d): %s",
            tag,
            priority,
            text[:80],
        )
        return True

    def _transition_loop(self, new_state: LoopRunState, payload: Any = None) -> None:
        """Move the loop runtime state machine through the state write entry.

        The state machine (:class:`~encre.loop.state.LoopStateMachine`) is
        created by the wiring mixin and bound to StateManager; bookkeeping must
        never crash the agent loop, so a rejected transition is logged and
        dropped there instead of being propagated to the caller.

        Args:
            new_state: Target runtime state (idle/running/waiting_*/...).
            payload: Optional JSON-serialisable context for the event.

        Returns:
            None.
        """
        self._state_mgr.transition(new_state, payload)

    # --- Tool stop ----------------------------------------------------------

    def request_tool_stop(self) -> bool:
        """Abort the currently running tool without killing the whole turn.

        Driven by the desktop UI's per-tool stop button (ws ``tool_stop``).
        Returns ``True`` when the stop signal has been raised; the running
        tool-execution site observes it and converts the abort into a tool
        error result.  Always ``True`` here: the event is cleared by the
        execution sites before each new tool starts.
        """
        self._tool_stop_event.set()
        # A running terminal command is a detached subprocess that only
        # watches its session abort event, so the stop must reach it directly.
        # Only this loop's own event: a detached background sub-agent keeps
        # running when the user stops the current tool.
        self._signal_running_tool_abort(include_children=False)
        return True

    @property
    def _permission_event(self) -> asyncio.Event | None:
        """Expose the permission event (read accessor)."""
        return self._mode_mgr._permission_event

    @_permission_event.setter
    def _permission_event(self, value: asyncio.Event | None) -> None:
        """Expose the permission event (write accessor)."""
        self._mode_mgr._permission_event = value

    @property
    def _permission_decision(self) -> bool:
        """Expose the permission decision (read accessor)."""
        return self._mode_mgr._permission_decision

    @_permission_decision.setter
    def _permission_decision(self, value: bool) -> None:
        """Expose the permission decision (write accessor)."""
        self._mode_mgr._permission_decision = value

    @property
    def _pending_tool_name(self) -> str:
        """Expose the tool name awaiting approval (read accessor)."""
        return self._mode_mgr._pending_tool_name

    @_pending_tool_name.setter
    def _pending_tool_name(self, value: str) -> None:
        """Expose the tool name awaiting approval (write accessor)."""
        self._mode_mgr._pending_tool_name = value

    @property
    def mode_gate_released(self) -> bool:
        """True while an approved goal authorises writes without a spec gate.
        Lives on the shared state manager because both the loop and the
        protocol layer read it."""
        return bool(getattr(self._state_mgr, "mode_gate_released", False))

    @mode_gate_released.setter
    def mode_gate_released(self, value: bool) -> None:
        self._state_mgr.mode_gate_released = bool(value)

    @property
    def _question_event(self) -> asyncio.Event | None:
        """Expose the question/answer await event (read accessor)."""
        return self._mode_mgr._question_event

    @_question_event.setter
    def _question_event(self, value: asyncio.Event | None) -> None:
        """Expose the question/answer await event (write accessor)."""
        self._mode_mgr._question_event = value

    @property
    def _question_answers(self) -> str | list[str]:
        """Expose the accumulated question answers text (read accessor)."""
        return self._mode_mgr._question_answers

    @_question_answers.setter
    def _question_answers(self, value: str | list[str]) -> None:
        """Expose the accumulated question answers text (write accessor)."""
        self._mode_mgr._question_answers = value

    async def _wait_for_permission_decision(self, tool_name: str) -> bool:
        """Forward a permission wait to the mode manager.

        The loop runtime state moves to ``waiting_permission`` for the
        duration of the wait and back to ``running`` once the decision (or a
        cancel) resolves it.

        Args:
            tool_name: The tool whose execution is awaiting approval.

        Returns:
            ``True`` if the user approved, ``False`` if denied.
        """
        self._transition_loop(LoopRunState.WAITING_PERMISSION, {"tool": tool_name})
        try:
            return await self._mode_mgr.wait_for_permission_decision(tool_name)
        finally:
            self._transition_loop(LoopRunState.RUNNING, {"tool": tool_name})

    async def _request_permission(
        self,
        tool_name: str,
        *,
        args: dict[str, Any] | None = None,
        tool_call_id: str = "",
        reason: str = "",
        rule: str = "",
        batch: list[dict[str, Any]] | None = None,
    ) -> bool:
        """Run the full permission request cycle with state tracking.

        This is the entry point the tool phases call (it wraps
        ``ModeManager.request_permission``: setup, wait, teardown).  The
        state machine records the ``waiting_permission`` window (including
        tool_call_id and reason) so a crash mid-wait is visible in the
        persisted event stream and can be recovered on restart.

        Args:
            tool_name: The tool requesting approval.
            args: Full tool arguments for audit / HITL RunState / rule scope.
            tool_call_id: Tool call id awaiting approval.
            reason: Human-readable reason why approval is requested.
            rule: Scoped permission rule (e.g. ``Bash(npm test:*)``).

        Returns:
            ``True`` when the user allows the tool.
        """
        payload: dict[str, Any] = {
            "tool": tool_name,
            "tool_call_id": str(tool_call_id or ""),
            "reason": str(reason or ""),
        }
        self._transition_loop(LoopRunState.WAITING_PERMISSION, payload)
        rs = None
        run_state_saved = False
        settled = False
        allowed = False
        try:
            # Plugin permission policies vote before the interactive flow:
            # any ``deny`` verdict blocks the tool outright (fail-closed);
            # an ``allow`` only short-circuits when no policy denied it.
            verdict = await self._plugin_permission_verdict(tool_name)
            if verdict == "deny":
                return False
            if verdict == "allow":
                return True

            from encre.session.run_state import clear_run_state, save_run_state

            rs = self._build_approval_run_state(
                tool_name,
                args=args or {},
                tool_call_id=tool_call_id,
                reason=reason,
                batch=batch,
            )
            try:
                await asyncio.to_thread(save_run_state, rs)
            except Exception as exc:
                # Never suspend on an approval that a restarted process cannot
                # see: tombstone every pending call in the batch, skip the batch
                # records and abort the turn so no side effect can execute.
                logger.exception(
                    "persist RunState before prompt failed; refusing batch "
                    "(session=%s, tool_call_id=%s)",
                    rs.session_id,
                    tool_call_id,
                )
                err_msg = (
                    "Permission approval could not be suspended because RunState "
                    f"persistence failed ({type(exc).__name__}); tool execution refused."
                )
                answered = {
                    str(m["tool_call_id"])
                    for m in getattr(self.session, "messages", [])
                    if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id")
                }
                candidates = list(rs.pending_tool_calls)
                if tool_call_id and all(str(c.get("id")) != tool_call_id for c in candidates):
                    candidates.insert(0, {"id": tool_call_id, "name": tool_name})
                for call in candidates:
                    iid = str(call.get("id") or "")
                    if iid and iid not in answered:
                        self.session.add_tool_result(iid, err_msg, is_error=True)
                        answered.add(iid)
                for item in batch or []:
                    if isinstance(item, dict):
                        item["skip"] = True
                        item["error"] = err_msg
                raise RuntimeError(
                    "Cannot suspend for permission: RunState persistence failed"
                ) from exc
            run_state_saved = True
            self._emit_pending_approval_event(rs)

            prompt_id = (
                str(rs.pending_tool_calls[0]["id"])
                if rs.pending_tool_calls
                else str(tool_call_id or "")
            )
            allowed = await self._mode_mgr.request_permission(
                tool_name,
                args=args,
                tool_call_id=prompt_id,
                reason=reason,
                rule=rule,
            )
            settled = True
            return allowed
        finally:
            self._transition_loop(LoopRunState.RUNNING, {"tool": tool_name})
            if rs is not None and run_state_saved:
                try:
                    if settled:
                        await asyncio.to_thread(clear_run_state, rs.session_id)
                    else:
                        rs.status = "interrupted"
                        await asyncio.to_thread(save_run_state, rs)
                except Exception as exc:
                    logger.exception(
                        "post-permission RunState update failed (session=%s, settled=%s)",
                        rs.session_id,
                        settled,
                    )
                    if settled and allowed:
                        raise RuntimeError(
                            "Permission granted but RunState clear failed; refusing execution"
                        ) from exc

    def _emit_pending_approval_event(self, rs: Any) -> None:
        """Publish ``pending_approval`` on the unified event stream (non-fatal)."""
        emit = getattr(self, "_emit_event", None)
        if callable(emit):
            emit("pending_approval", {
                "session_id": rs.session_id,
                "run_id": rs.run_id,
                "status": rs.status,
                "pending_tool_calls": rs.pending_tool_calls,
            })
            return
        bus = getattr(self, "events", None)
        if bus is not None and hasattr(bus, "publish"):
            try:
                from encre.contracts.events import new_envelope

                bus.publish(new_envelope("pending_approval", payload={
                    "session_id": rs.session_id,
                    "run_id": rs.run_id,
                    "status": rs.status,
                    "pending_tool_calls": rs.pending_tool_calls,
                }))
            except Exception as exc:
                logger.debug("publish pending_approval failed: %s", exc)

    def _build_approval_run_state(
        self,
        tool_name: str,
        *,
        args: dict[str, Any],
        tool_call_id: str,
        reason: str,
        batch: list[dict[str, Any]] | None,
    ) -> Any:
        """Construct a JSON-safe ``RunState`` from the current loop/session."""
        import time
        import uuid

        from encre.session.run_state import RunState

        session_messages = list(getattr(self.session, "messages", None) or [])
        done_ids = {
            str(m.get("tool_call_id"))
            for m in session_messages
            if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id")
        }
        completed: list[dict[str, Any]] = []
        seen_completed: set[str] = set()
        for m in session_messages:
            if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id"):
                tid = str(m["tool_call_id"])
                if tid not in seen_completed:
                    seen_completed.add(tid)
                    completed.append({
                        "tool_call_id": tid,
                        "name": str(m.get("name") or ""),
                        "content": str(m.get("content") or "")[:8000],
                        "is_error": bool(m.get("is_error", False)),
                    })

        pending: list[dict[str, Any]] = []
        seen_pending: set[str] = set()
        cur_id = str(tool_call_id or f"hitl_{uuid.uuid4().hex[:12]}")
        ordered_items: list[dict[str, Any]] = [
            it for it in (batch or []) if isinstance(it, dict)
        ]
        if not any(str(it.get("id") or "") == cur_id for it in ordered_items):
            ordered_items.insert(0, {"id": cur_id, "name": tool_name, "args": dict(args)})
        ordered_items.sort(key=lambda it: 0 if str(it.get("id") or "") == cur_id else 1)
        for item in ordered_items:
            iid = str(item.get("id") or "") or f"hitl_{uuid.uuid4().hex[:12]}"
            if iid in seen_pending:
                continue
            if iid in done_ids or isinstance(item.get("result"), str):
                res_text = item.get("result")
                if isinstance(res_text, str) and iid not in seen_completed and iid not in done_ids:
                    seen_completed.add(iid)
                    completed.append({
                        "tool_call_id": iid,
                        "name": str(item.get("name") or ""),
                        "content": res_text[:8000],
                        "is_error": bool(item.get("is_error", False)),
                    })
                continue
            seen_pending.add(iid)
            item_reason = reason if iid == cur_id else str(item.get("reason") or reason)
            pending.append({
                "id": iid,
                "name": str(item.get("name") or tool_name),
                "args": dict(item.get("args") or {}) if isinstance(item.get("args"), dict) else {},
                "reason": item_reason,
                "policy_decision": {"behavior": "ask", "reason": item_reason},
            })

        run_mode_wire = ""
        try:
            rm = getattr(self, "run_mode", None)
            run_mode_wire = str(getattr(rm, "wire", rm) or "")
        except Exception as exc:
            logger.debug("read run_mode failed: %s", exc)
        budget_state: dict[str, Any] = {}
        bs = getattr(self, "_budget_state", None)
        if bs is not None:
            for attr in ("used_tokens", "max_tokens", "used_calls", "max_calls", "grace_enabled"):
                if hasattr(bs, attr):
                    budget_state[attr] = getattr(bs, attr)
        return RunState(
            run_id=f"{getattr(self.session, 'id', 'run')}:{int(time.time() * 1000)}",
            session_id=str(getattr(self.session, "id", "") or "default"),
            active_branch_id=str(getattr(self.session, "active_branch_id", "") or ""),
            status="waiting_permission",
            pending_tool_calls=pending,
            completed_tool_results=completed,
            messages_snapshot=session_messages,
            mode=run_mode_wire,
            budget_state=budget_state,
            permission_mode=str(getattr(getattr(self, "config", None), "permission_mode", "") or ""),
            workspace=os.getcwd(),
        )

    async def resume_approval(
        self,
        run_state_or_session_id: Any = None,
        decisions: dict[str, bool] | None = None,
        *,
        approve: bool | None = None,
        remember: bool = False,
    ) -> Any:
        """Resume a suspended approval in-process OR from persisted RunState.

        Explicit decisions are mandatory: ``decisions is None and approve is None``
        raises ``ValueError`` on iteration.  ``approve`` and every value in
        ``decisions`` must be a real ``bool`` (non-boolean values such as the string
        ``"false"`` raise ``ValueError`` instead of coercing to truthy).  A pending
        call is user-approved only when ``decisions[call_id]`` is ``True`` (else
        falling back to ``approve`` when given); a ``decisions`` key that does not
        match any pending call raises ``ValueError`` (never silently ignored), and
        unlisted pending calls default to **denied**, never approved by default.

        * In-process: clears the persisted ``RunState`` first (fail-closed on
          store errors) and resolves the live permission future, yielding nothing.
        * Cross-process: persists ``status="resuming"`` before any side effect
          (fail-closed on store errors), rechecks policy through ``PolicyPort``
          for each user-approved pending call, and routes it through
          ``gate_tool_call(pre_decided=...)`` (hooks, plugin veto, retry guard)
          then ``_run_capability`` (admission, fence, idempotency).  Policy
          recheck exceptions, ``ask`` rechecks (no live prompt coroutine exists
          cross-process) and ``deny`` rechecks all fail closed with paired
          ``is_error=True`` tool results.  Completed calls are never re-run.
        """
        import copy
        import inspect
        import json

        from encre.contracts.decisions import (
            DecisionKind,
            PermissionAllow,
            PermissionDeny,
            PolicyDecision,
        )
        from encre.loop.tool_execution import (
            gate_tool_call,
            normalize_policy_decision,
            normalize_tool_result,
            policy_port_for,
        )
        from encre.session.run_state import (
            RunState,
            clear_run_state,
            load_run_state,
            save_run_state,
        )
        from encre.utils.types import create_tool_call_end, create_tool_result

        if decisions is None and approve is None:
            raise ValueError(
                "resume_approval requires explicit decisions=... or approve=; "
                "implicit approve-all is not permitted"
            )
        if approve is not None and not isinstance(approve, bool):
            raise ValueError(
                f"resume_approval approve= must be a bool or None, got {type(approve).__name__}"
            )
        if not isinstance(remember, bool):
            raise ValueError(
                f"resume_approval remember= must be a bool, got {type(remember).__name__}"
            )
        if decisions is not None:
            if not isinstance(decisions, dict):
                raise ValueError(
                    f"resume_approval decisions= must be a dict[str, bool], got {type(decisions).__name__}"
                )
            for key, val in decisions.items():
                if not isinstance(key, str) or not isinstance(val, bool):
                    raise ValueError(
                        "resume_approval decisions= must map str call_id to bool "
                        f"(got value type {type(val).__name__} for key {key!r})"
                    )

        pending_info = self._mode_mgr.pending_permission
        if pending_info:
            tcid = str(pending_info.get("tool_call_id") or "")
            if decisions is not None:
                unknown = sorted(set(decisions) - ({tcid} if tcid else set()))
                if unknown:
                    raise ValueError(
                        "resume_approval decisions contain unknown call_id(s): "
                        + ", ".join(repr(k) for k in unknown)
                    )
            if decisions is not None and tcid in decisions:
                decision = decisions[tcid]
            elif approve is not None:
                decision = approve
            else:
                decision = False
            try:
                await asyncio.to_thread(clear_run_state, self.session.id)
            except Exception as exc:
                logger.exception(
                    "clear RunState before in-process resume failed (session=%s)",
                    self.session.id,
                )
                raise RuntimeError(
                    "Cannot resolve in-process approval: failed to clear RunState"
                ) from exc
            self.resolve_permission(decision, remember=remember)
            return

        if isinstance(run_state_or_session_id, RunState):
            rs = run_state_or_session_id
        else:
            sid = (
                str(run_state_or_session_id)
                if run_state_or_session_id is not None
                else str(getattr(self.session, "id", ""))
            )
            rs = await asyncio.to_thread(load_run_state, sid)
            if rs is None:
                raise FileNotFoundError(f"No persisted RunState found for {sid!r}")

        if decisions is not None:
            pending_ids = {
                str(call.get("id") or "")
                for call in rs.pending_tool_calls
                if isinstance(call, dict) and call.get("id")
            }
            unknown = sorted(set(decisions) - pending_ids)
            if unknown:
                raise ValueError(
                    "resume_approval decisions contain unknown call_id(s): "
                    + ", ".join(repr(k) for k in unknown)
                )

        cur_sid = str(getattr(self.session, "id", ""))
        cur_messages = getattr(self.session, "messages", [])
        if cur_sid != rs.session_id and cur_messages:
            raise ValueError(
                f"Loop session {cur_sid!r} does not match RunState session {rs.session_id!r}; "
                "resume on a fresh loop/session for that session id"
            )
        if cur_sid != rs.session_id:
            self.session.id = rs.session_id
        if rs.active_branch_id and hasattr(self.session, "active_branch_id"):
            self.session.active_branch_id = rs.active_branch_id

        snapshot = copy.deepcopy(rs.messages_snapshot)
        cur_ids = {m.get("id") for m in cur_messages if isinstance(m, dict) and m.get("id")}
        if len(cur_messages) < len(snapshot) or (
            snapshot and all(m.get("id") not in cur_ids for m in snapshot[-min(2, len(snapshot)):])
        ):
            self.session.messages[:] = snapshot
            if hasattr(self.session, "allow_history_shrink"):
                self.session.allow_history_shrink()
            self._rebuild_session_branch_cursors()

        assistant_tc_ids: set[str] = set()
        tool_done_ids: set[str] = set()
        for m in self.session.messages:
            if not isinstance(m, dict):
                continue
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    if isinstance(tc, dict) and tc.get("id"):
                        assistant_tc_ids.add(str(tc["id"]))
            elif m.get("role") == "tool" and m.get("tool_call_id"):
                tool_done_ids.add(str(m["tool_call_id"]))

        missing_tc_msgs = []
        for call in rs.pending_tool_calls:
            cid = str(call.get("id") or "")
            if cid and cid not in assistant_tc_ids:
                missing_tc_msgs.append({
                    "id": cid,
                    "type": "function",
                    "function": {
                        "name": str(call.get("name") or ""),
                        "arguments": json.dumps(call.get("args") or {}, ensure_ascii=False),
                    },
                })
        if missing_tc_msgs:
            self.session.add_message("assistant", "", tool_calls=missing_tc_msgs)
            assistant_tc_ids.update(str(x["id"]) for x in missing_tc_msgs)

        for rec in rs.completed_tool_results:
            rid = str(rec.get("tool_call_id") or "")
            if rid and rid not in tool_done_ids:
                rcontent = str(rec.get("content") or "")
                rerr = bool(rec.get("is_error", False))
                self.session.add_tool_result(rid, rcontent, is_error=rerr)
                tool_done_ids.add(rid)

        rs.status = "resuming"
        try:
            await asyncio.to_thread(save_run_state, rs)
        except Exception as exc:
            logger.exception(
                "persist resuming RunState failed before side effects (session=%s)",
                rs.session_id,
            )
            raise RuntimeError(
                "Cannot resume approval: failed to persist resuming RunState"
            ) from exc

        for call in list(rs.pending_tool_calls):
            cid = str(call.get("id") or "")
            cname = str(call.get("name") or "")
            cargs = dict(call["args"]) if isinstance(call.get("args"), dict) else {}
            if not cid or cid in tool_done_ids:
                continue

            user_allowed = (
                decisions[cid]
                if decisions is not None and cid in decisions
                else (approve if approve is not None else False)
            )
            pre_decided: PolicyDecision = PermissionDeny(
                reason="Permission denied by user on HITL resume.",
                policy_id="permission.user.resume",
            )
            if user_allowed:
                policy_port = policy_port_for(self)
                try:
                    raw_pol = policy_port.check_tool_permission(cname, dict(cargs))
                    pol = await raw_pol if inspect.isawaitable(raw_pol) else raw_pol
                    pol = normalize_policy_decision(pol)
                except Exception as exc:
                    logger.warning(
                        "policy recheck failed for resumed tool %s: %s",
                        cname,
                        exc,
                        exc_info=True,
                    )
                    pre_decided = PermissionDeny(
                        reason=(
                            f"Policy recheck failed on resume ({type(exc).__name__}); "
                            "execution refused fail-closed."
                        ),
                        policy_id="permission.resume.policy_recheck_failed",
                    )
                else:
                    if pol.decision is DecisionKind.ALLOW:
                        pre_decided = PermissionAllow(
                            reason="HITL cross-process approval granted by user",
                            policy_id="permission.user.resume",
                            rule=pol.rule,
                            metadata={"engine_policy_id": pol.policy_id},
                        )
                    elif pol.decision is DecisionKind.ASK:
                        # Cross-process resume owns no live prompt coroutine for a
                        # fresh ASK recheck; refuse with a paired result instead of
                        # executing or starting an untracked prompt.
                        pre_decided = PermissionDeny(
                            reason=(
                                "Policy still requires confirmation on resume; "
                                f"execution refused: {pol.reason}"
                            ),
                            policy_id="permission.resume.recheck_ask",
                            rule=pol.rule,
                        )
                    else:
                        pre_decided = PermissionDeny(
                            reason=f"Permission denied by policy on resume: {pol.reason or 'deny rule'}",
                            policy_id=pol.policy_id or "permission.resume.policy_deny",
                            rule=pol.rule,
                        )

            tool_obj = (
                self.tool_registry.get(cname)
                if hasattr(self, "tool_registry") and self.tool_registry is not None
                else None
            )
            client_id = str(call.get("client_id") or cid)
            p = {
                "id": cid,
                "client_id": client_id,
                "name": cname,
                "args": cargs,
                "tool": tool_obj,
                "skip": False,
            }
            gate_recorded = False
            if pre_decided.decision is DecisionKind.ALLOW and tool_obj is None:
                is_error = True
                content = f"Tool {cname!r} is not registered; cannot execute resumed call."
            else:
                gate = await gate_tool_call(
                    self, p, t=None, interactive=True, pre_decided=pre_decided
                )
                if not gate.ok:
                    is_error = True
                    content = gate.error or f"Resumed tool {cname} was blocked before execution."
                    # _emit_block already paired the session result and built events.
                    gate_recorded = True
                    for ev in gate.events:
                        yield ev
                else:
                    turn_key = f"{rs.session_id}:{getattr(self.session, 'turn_count', 0)}"
                    try:
                        execution = await self._run_capability(p, turn_key=turn_key)
                        norm_state = execution.state if hasattr(execution, "state") else execution
                        latency_ms = float(getattr(execution, "latency_ms", 0.0) or 0.0)

                        outcome = await normalize_tool_result(
                            self,
                            p,
                            norm_state,
                            latency_ms=latency_ms,
                            apply_handoff=False,
                        )
                        content = outcome.result
                        is_error = outcome.is_error
                    except Exception as exc:
                        logger.warning("resumed tool %s failed: %s", cname, exc)
                        is_error = True
                        content = f"Resumed tool {cname} failed: {type(exc).__name__}: {exc}"

            if not gate_recorded:
                self.session.add_tool_result(cid, content, is_error=is_error, client_id=client_id)
                yield create_tool_result(id=client_id, content=content, is_error=is_error)
                yield create_tool_call_end(id=client_id)
            tool_done_ids.add(cid)
            rs.completed_tool_results.append({
                "tool_call_id": cid,
                "name": cname,
                "content": content[:8000],
                "is_error": is_error,
            })
            rs.messages_snapshot = copy.deepcopy(list(self.session.messages))
            try:
                await asyncio.to_thread(save_run_state, rs)
            except Exception as exc:
                logger.exception(
                    "checkpoint RunState after resumed tool result failed (session=%s)",
                    rs.session_id,
                )
                raise RuntimeError(
                    "Cannot continue HITL resume: failed to persist RunState checkpoint"
                ) from exc

        # Fail-closed pairing guarantee: no assistant tool_call may ever be sent to
        # a provider without a paired tool result.  Any unscheduled orphan tool_call
        # in the restored snapshot gets an explicit is_error result (never executed).
        assistant_tc_all: dict[str, str] = {}
        answered_now: set[str] = set()
        for m in self.session.messages:
            if not isinstance(m, dict):
                continue
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    if isinstance(tc, dict) and tc.get("id"):
                        assistant_tc_all[str(tc["id"])] = tool_call_name(tc)
            elif m.get("role") == "tool" and m.get("tool_call_id"):
                answered_now.add(str(m["tool_call_id"]))
        for oid, oname in assistant_tc_all.items():
            if oid in answered_now:
                continue
            ocontent = "Tool call was interrupted before execution completed and was not re-run."
            self.session.add_tool_result(oid, ocontent, is_error=True)
            rs.completed_tool_results.append({
                "tool_call_id": oid,
                "name": oname,
                "content": ocontent,
                "is_error": True,
            })
            yield create_tool_result(id=oid, content=ocontent, is_error=True)
            yield create_tool_call_end(id=oid)

        rs.pending_tool_calls = []
        rs.messages_snapshot = copy.deepcopy(list(self.session.messages))
        try:
            await asyncio.to_thread(save_run_state, rs)
        except Exception as exc:
            logger.exception(
                "persist pre-continuation RunState failed (session=%s)",
                rs.session_id,
            )
            raise RuntimeError(
                "Cannot continue HITL resume: failed to persist pre-continuation RunState"
            ) from exc

        finished_cleanly = False
        try:
            mode_wire = str(getattr(self.run_mode, "wire", "") or "")
            async for ev in self.run(
                "The pending tool calls above have now been settled (approved results or "
                "explicit refusals are in the conversation). Continue from these results "
                "and finish the task.",
                slash_command_mode=mode_wire,
            ):
                yield ev
            finished_cleanly = True
        finally:
            if finished_cleanly:
                try:
                    await asyncio.to_thread(clear_run_state, rs.session_id)
                except Exception as exc:
                    logger.warning("clear RunState after resume completion failed: %s", exc)

    def _rebuild_session_branch_cursors(self) -> None:
        """Rebuild branch seq/parent cursors after restoring transcript messages."""
        if not hasattr(self.session, "_branch_last_seq") or not hasattr(self.session, "_branch_last_message_id"):
            return
        seqs: dict[str, int] = {}
        last_ids: dict[str, str | None] = {}
        default_branch = str(getattr(self.session, "active_branch_id", "") or "br_0001")
        for m in self.session.messages:
            if not isinstance(m, dict):
                continue
            b = str(m.get("branch_id") or default_branch)
            try:
                s = int(m.get("seq_in_branch", 0) or 0)
            except (TypeError, ValueError):
                s = 0
            if s > seqs.get(b, -1):
                seqs[b] = s
                last_ids[b] = m.get("id")
        self.session._branch_last_seq = seqs
        self.session._branch_last_message_id = last_ids

    async def _plugin_permission_verdict(self, tool_name: str) -> str:
        """Ask plugin permission policies for a verdict on *tool_name*.

        Policies are declarative rules arbitrated inside the Rust permission
        engine.  Returns ``"deny"`` when any policy voted False, ``"allow"``
        when at least one voted True and none denied, ``"abstain"`` when
        there are no policies or all of them passed.  Never raises.
        """
        try:
            from encre.kernel.services import (
                shared_plugin_registry_raw as _get_shared_plugin_registry_raw,
            )

            reg = _get_shared_plugin_registry_raw()
        except Exception:
            return "abstain"
        if reg is None:
            return "abstain"
        votes: list[bool] = []
        for host in _plugin_hosts_for(reg):
            try:
                votes.extend(await host.collect_permission_votes(tool_name))
            except Exception:
                logger.debug("plugin policy vote failed", exc_info=True)
        if any(v is False for v in votes):
            return "deny"
        if any(v is True for v in votes):
            return "allow"
        return "abstain"

    def resolve_permission(
        self,
        decision: bool | None = None,
        remember: bool = False,
        *,
        rule: str = "",
        approve: bool | None = None,
    ) -> None:
        """Resolve a pending permission request with the given decision.

        Args:
            decision: ``True`` to approve the pending tool, ``False`` to deny.
            remember: When True, persist an approval into the session policy
                table (scoped by ``rule`` when given).
            rule: Optional scoped rule (e.g. ``Bash(npm test:*)``).
            approve: Keyword alias for ``decision`` (``resolve_permission(approve=True)``).
        """
        if decision is None:
            if approve is None:
                raise TypeError("resolve_permission requires a decision (or approve=)")
            decision = approve
        if not isinstance(decision, bool) or not isinstance(remember, bool):
            raise TypeError("resolve_permission requires boolean decision and remember values")
        self._mode_mgr.resolve_permission(decision, remember, rule=rule)

    def resolve_question(self, answers: str | list[str]) -> None:
        """Submit answers to a pending question/answer request.

        Args:
            answers: The user's answer text -- a single string, or a list with
                one entry per question when the tool asked several at once.

        Returns:
            None.
        """
        self._mode_mgr.resolve_question(answers)

    # --- Mode API -----------------------------------------------------------
    #
    # The three modes -- ``""`` (normal), ``"goal"``, ``"spec"`` -- are all
    # funnelled through :meth:`set_mode`, the single transition entry point,
    # so ``config.slash_command_mode`` (read-only derived view), the
    # ``session.metadata`` mirror, and ``goal_mode_active`` never disagree.
    # ``goal_mode_active`` is ``True`` only for ``"goal"``; ``"spec"`` is a
    # separate strict mode that gates write tools via ``self.spec_engine``.

    @property
    def goal_mode_active(self) -> bool:
        """Report whether the loop is currently in goal mode (read accessor)."""
        return self._mode_mgr.goal_mode_active

    @property
    def permission_pending(self) -> bool:
        """Report whether a tool-permission request is awaiting a decision."""
        return self._mode_mgr.permission_pending

    def set_mode(self, mode: str) -> None:
        """Transition the loop's run-mode axis atomically.

        Args:
            mode: ``""`` / ``"normal"``, ``"goal"``, ``"spec"`` or ``"automation"``.

        Returns:
            None.
        """
        self._mode_mgr.set_run_mode(mode)
        wire = self._mode_mgr.slash_command_mode
        # A new mode starts with a clean drive fingerprint.
        self._auto_drive_sig = None
        self._auto_drive_sigs = None
        # Lazy plugins may listen for mode switches (``mode_changed:goal``).
        self._emit_plugin_event(f"mode_changed:{wire or 'normal'}")

    @property
    def run_mode(self) -> Any:
        """Canonical :class:`~encre.modes.run_mode.RunMode` of this loop."""
        return self._mode_mgr.run_mode

    def set_run_mode(self, mode: Any) -> None:
        """Set the run-mode axis (delegates to :meth:`set_mode`)."""
        self.set_mode(mode)

    def set_permission_mode(self, mode: str) -> None:
        """Set the approval axis, forwarding legacy ``goal``/``spec`` to RunMode."""
        self._mode_mgr.set_permission_mode(mode)

    def set_sandbox_posture(self, posture: str) -> str:
        """Set this session's sandbox posture and record it in the session log.

        The append-only ``events.jsonl`` record (``sandbox.posture``) is the
        durable source: :meth:`_replay_sandbox_posture` re-applies the latest
        recorded value when the session resumes after a restart.  Unknown
        values raise ``ValueError``.

        Args:
            posture: ``read-only``, ``workspace-write`` or ``danger-full-access``.

        Returns:
            The normalized posture string applied to ``config.sandbox_posture``.
        """
        from encre.capabilities.process.sandbox import parse_sandbox_posture
        from encre.loop.trajectory import EVENT_SANDBOX_POSTURE

        value = parse_sandbox_posture(posture)
        self.config.sandbox_posture = value.value
        recorder = self._ensure_trajectory_recorder()
        if recorder is not None:
            recorder.record(EVENT_SANDBOX_POSTURE, posture=value.value)
        return value.value

    def enter_goal_mode(self, reason: str = "") -> GoalModeChanged:
        """Enter goal mode, returning a ``GoalModeChanged`` event.

        Args:
            reason: Optional human-readable reason for entering goal mode.

        Returns:
            The emitted :class:`~encre.utils.types.GoalModeChanged` event.
        """
        return self._mode_mgr.enter_goal_mode(reason)

    def exit_goal_mode(self, reason: str = "") -> GoalModeChanged:
        """Exit goal mode, returning a ``GoalModeChanged`` event.

        Args:
            reason: Optional human-readable reason for exiting goal mode.

        Returns:
            The emitted :class:`~encre.utils.types.GoalModeChanged` event.
        """
        return self._mode_mgr.exit_goal_mode(reason)

    # --- Active command API --------------------------------------------------
    # Delegates to :class:`CommandManager`.

    def set_command(self, name: str, prompt: str, icon: str = "", title: str = "") -> None:
        """Register or replace the active slash command for this loop.

        Args:
            name: Command name.
            prompt: The prompt body associated with the command.
            icon: Optional icon hint for the UI.
            title: Optional display title.

        Returns:
            None.
        """
        self._cmd_mgr.set_command(name, prompt, icon=icon, title=title)

    def clear_command(self) -> None:
        """Clear the active slash command.

        Returns:
            None.
        """
        self._cmd_mgr.clear_command()

    @property
    def active_command_name(self) -> str:
        """Expose the name of the currently active slash command."""
        return self._cmd_mgr.active_command_name

    def _get_review_dir(self, mode: str, review_id: str) -> str:
        """Resolve the directory for a spec review's 3 output files.

        Workspace mode: ``{workspace}/.encre/{mode}/{review_id}/``
        Normal mode: ``<data_root>/sessions/{session_id}/reviews/{mode}/{review_id}/``

        Inside the directory: plan.md, steps.md, checklist.md
        """
        _workspace = self.session.metadata.get("workspace", "")
        _channel = self.session.metadata.get("channel", "")
        if _workspace and _channel == "workspace":
            return os.path.join(_workspace, ".encre", mode, review_id)
        from encre.storage.keys import storage_key

        return storage_key("sessions", self.session.id or "default", "reviews", mode, review_id)

    # ── Review submission (submit_review tool) ──────────────────────────

    def _build_review_from_args(self, args: dict, mode: str, call_id: str = ""):
        """Validate ``submit_review`` args into a persisted ReviewData.

        Artifact paths are chosen by the model; only files that exist on
        disk make it onto the card.  The record is appended to
        ``session.metadata["reviews"]`` so resuming the session rebuilds
        the review card.  ``call_id`` is the renderer-side id of this
        ``submit_review`` call -- the card anchors on it so it renders in
        the turn that asked for the decision.  In spec mode the artifacts
        are also registered with the spec engine (status REVIEW) so the
        write gate opens on approval.  Returns ``None`` when no readable
        file was provided.
        """
        import os
        import uuid as _uuid

        files_raw = args.get("files") or []
        if isinstance(files_raw, str):
            import json as _json

            try:
                files_raw = _json.loads(files_raw)
            except Exception:
                files_raw = []
        workspace = self.session.metadata.get("workspace", "") or ""
        resolved: list[dict[str, str]] = []
        for entry in files_raw if isinstance(files_raw, list) else []:
            path = (
                str(entry.get("path", "")).strip()
                if isinstance(entry, dict)
                else str(entry).strip()
            )
            if not path:
                continue
            if not os.path.isabs(path) and workspace:
                path = os.path.join(workspace, path)
            abspath = os.path.normpath(path)
            if not os.path.isfile(abspath):
                continue
            # The card titles each artifact with its real file name. A
            # model-supplied label is decoration ("(one page)" and friends), so
            # the schema no longer asks for one and the record ignores it.
            resolved.append({"path": abspath, "label": os.path.basename(abspath)})
        if not resolved:
            return None

        summary = str(args.get("summary", "")).strip()
        review_id = _uuid.uuid4().hex[:12]
        dir_path = self._get_review_dir(mode, review_id)
        review = create_review_data(
            review_id=review_id,
            content=summary,
            file_path=resolved[0]["path"],
            dir_path=dir_path,
            mode=mode,
            status="review",
            files=resolved,
            call_id=call_id,
        )
        reviews = list(self.session.metadata.get("reviews") or [])
        reviews.append(review.__dict__)
        self.session.metadata["reviews"] = reviews[-20:]
        self._current_review = review

        if mode == "spec" and self.spec_engine is not None:
            # A spec is a five-file package already on disk.  Register each
            # submitted file into the engine by its relative name so approval
            # gates on the real artifacts, and mark the package in review.
            try:
                from encre.modes.spec.engine import SPEC_FILES as _SPEC_FILES

                root = self._spec_root()
                pkg = self.spec_engine.begin(summary[:80] or "Specification", root=root)
                for rel in _SPEC_FILES:
                    abs_path = str(Path(root) / pkg.dir_name / rel) if root else ""
                    if abs_path and Path(abs_path).is_file():
                        self.spec_engine.set_file(rel, Path(abs_path).read_text(encoding="utf-8"))
                self.spec_engine.submit_for_review()
            except Exception as e:
                logger.warning("spec engine registration failed: %s", e)
        return review

    def live_pending_review(self) -> dict | None:
        """The review this loop is ACTUALLY blocked on right now, else None.

        A ``reviews`` record left at ``status="review"`` by a killed or
        cancelled run is not a pending decision -- nobody is waiting on it.
        Every surface that decides whether to show (or accept) a review card
        has to ask this instead of reading the last record off disk, which is
        how a stale card ended up rendered in a fresh turn whose model had
        not written anything yet.
        """
        if getattr(self, "_review_event", None) is None:
            return None
        review = getattr(self, "_current_review", None)
        if review is None or getattr(review, "status", "") not in ("review", "draft"):
            return None
        return dict(review.__dict__)

    # ── Background sub-agent control ───────────────────────────

    def is_turn_active(self) -> bool:
        """Return whether this loop is currently inside a parent turn."""
        return bool(getattr(self, "_turn_active", False))

    def set_background_completion_handler(self, handler: Any) -> None:
        """Install the product-layer callback that wakes an idle parent."""
        self._background_completion_handler = handler
        manager = getattr(self, "_bg_sub_agents", None)
        if manager is not None:
            manager.set_completion_handler(handler)

    def spawn_background_sub_agent(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        tool_policy: str = "all",
        agent_name: str = "",
        session_id: str | None = None,
        resume_session_id: str | None = None,
        cache_context: Any = None,
        isolated: bool = False,
        timeout_seconds: float | None = None,
        permission_mode: str = "",
        model_index: int | None = None,
        origin_metadata: dict[str, Any] | None = None,
    ) -> Any:
        """Start one sub-agent in the background and return its status record."""
        return self._bg_sub_agents.spawn(
            prompt,
            system_prompt=system_prompt,
            tool_policy=tool_policy,
            agent_name=agent_name,
            session_id=session_id,
            resume_session_id=resume_session_id,
            cache_context=cache_context,
            isolated=isolated,
            timeout_seconds=timeout_seconds,
            permission_mode=permission_mode,
            model_index=model_index,
            origin_metadata=origin_metadata,
        )

    def drain_background_notices(self) -> list[str]:
        """Take completion notices due for the parent model's next request."""
        manager = getattr(self, "_bg_sub_agents", None)
        return manager.drain_notices() if manager is not None else []

    def enqueue_background_notice(self, notice: str) -> None:
        """Return a completion notice to the pending queue for the next model call."""
        manager = getattr(self, "_bg_sub_agents", None)
        if manager is not None and notice:
            manager._pending_notices.append(notice)

    def background_sub_agents(self) -> list[Any]:
        """Return a snapshot of every background sub-agent record."""
        manager = getattr(self, "_bg_sub_agents", None)
        return manager.list_records() if manager is not None else []

    def _activate_goal_from_review(self, mode: str, record: dict[str, Any] | None) -> None:
        """Install an approved review as the session's standing goal.

        The checklist prefers the live todo list -- the model's own task list,
        session-persisted and already shown on the plan card -- and falls back
        to the reviewed artifacts when the model kept none.  A failure here
        must never cost the user the approval itself, so it is logged and
        swallowed.
        """
        try:
            record = record or {}
            files = [
                str(f.get("path", ""))
                for f in (record.get("files") or [])
                if isinstance(f, dict) and f.get("path")
            ]
            content = str(record.get("content") or "").strip()
            title = content.splitlines()[0] if content else ""
            # The live todo list is the model's own task tracker; a spec
            # package additionally carries a tasks.md checklist we can derive
            # items from when the todo list is empty.
            live_items = getattr(self.session, "plan_items", None)
            spec_items = None
            if mode == "spec":
                current = getattr(self.spec_engine, "current_spec", None)
                if current is not None:
                    spec_items = current.to_plan_items()
            self._mode_mgr.activate_goal(
                kind=mode,
                title=title or f"{mode} goal",
                files=files,
                plan_items=live_items,
                spec_sections=spec_items,
            )
        except Exception:
            logger.warning("activation from review failed", exc_info=True)

    def resolve_review(self, review_id: str, approved: bool, feedback: str = "") -> bool:
        """Apply a review decision made by the user.

        Updates the persisted review record, opens the spec gate / releases
        the plan write gate on approval, installs the reviewed artifacts as
        the session's standing goal (both modes), and wakes a blocked
        ``submit_review`` call.  Returns ``True`` when a waiting tool call was
        woken; otherwise the decision is only recorded (the turn had already
        ended on timeout).
        """
        mode = ""
        record: dict[str, Any] | None = None
        reviews = self.session.metadata.get("reviews") or []
        for entry in reversed(reviews):
            if isinstance(entry, dict) and entry.get("review_id") == review_id:
                entry["status"] = "approved" if approved else "rejected"
                entry["feedback"] = feedback
                mode = str(entry.get("mode", ""))
                record = entry
                break
        current = getattr(self, "_current_review", None)
        if current is not None and current.review_id == review_id:
            current.status = "approved" if approved else "rejected"
            current.feedback = feedback
            mode = mode or current.mode
            if record is None:
                record = dict(current.__dict__)

        if approved:
            if mode == "spec" and self.spec_engine is not None:
                try:
                    self.spec_engine.approve()
                except Exception:
                    logger.debug("spec approve failed", exc_info=True)
            elif mode == "goal":
                # A goal needs no review, but if one is recorded (agent-initiated
                # goal confirmed by the user) approval releases the per-write
                # gate while keeping the session IN goal mode so the user still
                # sees a half-finished task indicator.  The mode outlives the
                # run; it is left when the standing goal closes or the user
                # exits the mode.
                self.mode_gate_released = True
            # An approval is a commitment, not a one-off decision.  The
            # reviewed artifacts become the session's standing goal, and the
            # stop gate keeps driving the run until every checklist item is
            # done -- dropping the mode only when the goal closes or the user
            # leaves the mode by hand.
            if mode in ("goal", "spec"):
                self._activate_goal_from_review(mode, record)
        else:
            if mode == "spec" and self.spec_engine is not None:
                try:
                    self.spec_engine.reject(feedback=feedback)
                except Exception:
                    logger.debug("spec reject failed", exc_info=True)

        event = getattr(self, "_review_event", None)
        if event is not None:
            self._review_decision = (approved, feedback)
            event.set()
            return True
        return False
