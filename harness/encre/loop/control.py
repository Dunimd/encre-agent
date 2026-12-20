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

"""Control surface mixin: modes, permissions, commands, reviews.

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
from encre.loop.state import LoopState as LoopRunState
from encre.utils.types import GoalModeChanged, create_review_data

logger = get_logger(__name__)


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
            "[inbox] queued message from %s (priority=%d): %s",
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

    async def _request_permission(self, tool_name: str) -> bool:
        """Run the full permission request cycle with state tracking.

        This is the entry point the tool phases call (it wraps
        ``ModeManager.request_permission``: setup, wait, teardown).  The
        state machine records the ``waiting_permission`` window so a crash
        mid-wait is visible in the persisted event stream and can be
        recovered on restart.

        Args:
            tool_name: The tool requesting approval.

        Returns:
            ``True`` when the user allows the tool.
        """
        self._transition_loop(LoopRunState.WAITING_PERMISSION, {"tool": tool_name})
        try:
            # Plugin permission policies vote before the interactive flow:
            # any ``deny`` verdict blocks the tool outright (fail-closed);
            # an ``allow`` only short-circuits when no policy denied it.
            # Policies are declarative rules evaluated inside the Rust
            # permission engine (deny beats allow, wildcards included).
            verdict = await self._plugin_permission_verdict(tool_name)
            if verdict == "deny":
                return False
            if verdict == "allow":
                return True
            return await self._mode_mgr.request_permission(tool_name)
        finally:
            self._transition_loop(LoopRunState.RUNNING, {"tool": tool_name})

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
                logger.debug("[permission] plugin policy vote failed", exc_info=True)
        if any(v is False for v in votes):
            return "deny"
        if any(v is True for v in votes):
            return "allow"
        return "abstain"

    def resolve_permission(self, decision: bool, remember: bool = False) -> None:
        """Resolve a pending permission request with the given decision.

        Args:
            decision: ``True`` to approve the pending tool, ``False`` to deny.
            remember: When True, persist an approval into the session policy
                table so the same tool is not asked again this session.

        Returns:
            None.
        """
        self._mode_mgr.resolve_permission(decision, remember)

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
    # so ``config.slash_command_mode`` (string), the ``session.metadata``
    # mirror, and the derived ``goal_mode_active`` flag can never disagree.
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
        """Transition the loop to a new command mode atomically.

        Args:
            mode: One of ``""`` (normal), ``"goal"`` or ``"spec"``.

        Returns:
            None.
        """
        self._mode_mgr.set_mode(mode)
        # A new mode starts with a clean drive fingerprint.
        self._auto_drive_sig = None
        self._auto_drive_sigs = None
        # Lazy plugins may listen for mode switches (``mode_changed:goal``).
        self._emit_plugin_event(f"mode_changed:{mode or 'normal'}")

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
        from encre.paths import get_data_dir

        return str(get_data_dir("sessions", self.session.id or "default", "reviews", mode, review_id))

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
                logger.warning("[review] spec engine registration failed: %s", e)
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
            logger.warning("[goal] activation from review failed", exc_info=True)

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
                    logger.debug("[review] spec approve failed", exc_info=True)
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
                    logger.debug("[review] spec reject failed", exc_info=True)

        event = getattr(self, "_review_event", None)
        if event is not None:
            self._review_decision = (approved, feedback)
            event.set()
            return True
        return False
