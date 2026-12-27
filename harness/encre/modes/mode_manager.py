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

import asyncio
import inspect
import time
from typing import Any

from encre.logging_config import get_logger
from encre.modes.run_mode import RunMode
from encre.modes.goal import (
    ActiveGoal,
    GoalItem,
    build_complete_message,
    build_continue_message,
    build_incomplete_message,
    extract_items,
)
from encre.utils.types import GoalModeChanged, create_goal_mode_changed

logger = get_logger(__name__)


#: Approval modes that belong to the ``PermissionMode`` axis (never ``RunMode``).
PERMISSION_AXIS_MODES: tuple[str, ...] = (
    "default",
    "accept_edits",
    "bypass",
    "dont_ask",
    "auto",
    "blacklist",
    "custom",
)


class ModeManager:
    """Run-mode axis, permission prompt state, and question state for EncreLoop.

    Single source of truth for :class:`~encre.modes.run_mode.RunMode` is
    ``_run_mode``, mutated exclusively by :meth:`set_run_mode`.
    ``slash_command_mode`` on this manager, ``StateManager`` and ``config``
    is a read-only derived view of ``run_mode.wire``.  Only
    ``session.metadata["slash_command_mode"]`` is a one-way persistence
    projection for UI reload, never read back as runtime mode truth by the loop.  Approval policy (``config.permission_mode``) is a
    separate axis and is never mutated by ``set_run_mode``.
    """

    _VALID_MODES: tuple[str, ...] = ("", "goal", "spec")

    def __init__(
        self,
        config: Any,
        state_mgr: Any,
        safety: Any,
        cancel_event: asyncio.Event,
    ) -> None:
        self._config = config
        self._state_mgr = state_mgr
        self._safety = safety
        self._cancel_event = cancel_event
        self._run_mode: RunMode = RunMode.parse(
            getattr(config, "slash_command_mode", "")
        )
        bind_cfg_source = getattr(config, "_bind_run_mode_source", None)
        if callable(bind_cfg_source):
            bind_cfg_source(self)
        bind_mode_source = getattr(self._state_mgr, "bind_run_mode_source", None)
        if callable(bind_mode_source):
            bind_mode_source(self)

        # ── Permission state ───────────────────────────────────────
        self._permission_event: asyncio.Event | None = None
        self._permission_decision: bool = False
        self._pending_tool_name: str = ""
        self._pending_permission_context: dict[str, Any] = {}

        # ── Question state ─────────────────────────────────────────
        self._question_event: asyncio.Event | None = None
        self._question_answers: str | list[str] = ""

        # ── Standing goal state ────────────────────────────────────
        # Run-scoped flag: the goal was satisfied during this run, so the
        # protocol layer has to tell the UI that the mode went off.
        self._goal_completed: bool = False

    def rebind_cancel_event(self, cancel_event: asyncio.Event) -> None:
        """Point the mode driver at the cancellation event of the active run."""
        self._cancel_event = cancel_event

    # ── Permission API ────────────────────────────────────────────────

    async def request_permission(
        self,
        tool_name: str,
        *,
        args: dict[str, Any] | None = None,
        tool_call_id: str = "",
        reason: str = "",
        rule: str = "",
    ) -> bool:
        """Encapsulated setup + wait + teardown for a permission request.

        Stores full request context (args / tool_call_id / reason / rule) for
        RunState persistence and UI inspection, always cleaning up the pending
        event in ``finally`` (even on cancellation so ``permission_pending``
        never sticks True).
        """
        self._pending_tool_name = tool_name
        self._pending_permission_context = {
            "tool_name": tool_name,
            "tool_call_id": str(tool_call_id or ""),
            "args": dict(args or {}),
            "reason": str(reason or ""),
            "rule": str(rule or ""),
            "requested_at": time.time(),
        }
        self._permission_event = asyncio.Event()
        self._permission_decision = False
        try:
            return await self.wait_for_permission_decision(tool_name)
        finally:
            self._permission_event = None
            self._pending_tool_name = ""
            self._pending_permission_context = {}

    @property
    def pending_permission(self) -> dict[str, Any] | None:
        """Snapshot of the currently pending permission request (or ``None``)."""
        if self._permission_event is None:
            return None
        return dict(self._pending_permission_context)

    async def wait_for_permission_decision(self, tool_name: str) -> bool:
        """Wait for a permission decision or cancel signal.

        Returns ``True`` only when the user explicitly allows the request.
        Cancellation is treated as denial.  Never times out.
        """
        if self._permission_event is None:
            return False

        permission_waiter = asyncio.create_task(self._permission_event.wait())
        cancel_waiter = asyncio.create_task(self._cancel_event.wait())

        async def _drain(tasks: list[asyncio.Task[Any]]) -> None:
            for task in tasks:
                if task.done():
                    continue
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    logger.debug("exception suppressed", exc_info=True)
                except Exception:
                    logger.debug("exception suppressed", exc_info=True)
        try:
            done, pending = await asyncio.wait(
                [permission_waiter, cancel_waiter],
                return_when=asyncio.FIRST_COMPLETED,
            )
            await _drain(pending)

            if cancel_waiter in done:
                logger.info(
                    "Permission request cancelled for tool '%s'", tool_name,
                )
                return False
            return self._permission_decision
        except asyncio.CancelledError:
            await _drain([permission_waiter, cancel_waiter])
            raise

    def resolve_permission(
        self,
        decision: bool,
        remember: bool = False,
        *,
        rule: str = "",
    ) -> None:
        """Called by the agent owner to approve or deny a pending permission request.

        ``remember=True`` persists the verdict using the scoped rule (e.g.
        ``Bash(npm test:*)``) when supplied, else a rule matching this pending
        request, else the bare tool name.  One-off decisions are not recorded.
        """
        if not isinstance(decision, bool) or not isinstance(remember, bool):
            raise TypeError("resolve_permission requires boolean decision and remember values")
        pending_rule = (
            rule
            or str(self._pending_permission_context.get("rule") or "")
            or (self._pending_tool_name if self._pending_tool_name else "")
        )
        pending_args = self._pending_permission_context.get("args")
        self._permission_decision = decision
        if remember and self._pending_tool_name and self._safety is not None:
            try:
                record = self._safety.record_permission_decision
                params = inspect.signature(record).parameters
                if "rule" in params or any(
                    p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
                ):
                    kwargs: dict[str, Any] = {
                        "rule": pending_rule,
                        "args": pending_args if isinstance(pending_args, dict) else None,
                    }
                    if "session_id" in params:
                        kwargs["session_id"] = str(
                            getattr(
                                getattr(self._state_mgr, "_session", None), "id", ""
                            )
                            or ""
                        )
                    record(self._pending_tool_name, decision, **kwargs)
                else:
                    record(self._pending_tool_name, decision)
            except Exception as exc:
                logger.debug("record_permission_decision failed: %s", exc)
        if self._permission_event is not None:
            self._permission_event.set()

    def resolve_question(self, answers: str | list[str]) -> None:
        """Called when the user answers a pending question.

        ``answers`` is a single string for a one-question ask, or a list with
        one entry per question (in ask order) for a batched ask.
        """
        self._question_answers = answers
        if self._question_event is not None:
            self._question_event.set()

    # ── Mode API ─────────────────────────────────────────────────────

    @property
    def run_mode(self) -> RunMode:
        """Canonical run mode (single source of truth)."""
        return self._run_mode

    @property
    def slash_command_mode(self) -> str:
        """Read-only compatibility view of ``run_mode`` (``""`` for normal)."""
        return self._run_mode.wire

    @property
    def goal_mode_active(self) -> bool:
        return self._run_mode is RunMode.GOAL

    @property
    def permission_pending(self) -> bool:
        """True while a permission request blocks the turn awaiting a decision."""
        return self._permission_event is not None

    def set_mode(self, mode: str) -> None:
        """Compatibility alias for :meth:`set_run_mode` (single transition path)."""
        self.set_run_mode(mode)

    def set_run_mode(self, mode: RunMode | str) -> None:
        """Transition the run-mode axis and sync compatibility projections.

        Never touches ``config.permission_mode`` (approval axis is orthogonal).
        ``_run_mode`` is the only mutable runtime state; ``config.slash_command_mode``
        derives live from it and ``session.metadata`` is a persistence mirror.
        """
        rm = RunMode.parse(mode)
        wire = rm.wire
        prev = self._run_mode.wire
        self._run_mode = rm
        if wire != prev:
            goal = self.active_goal
            if goal is not None and (wire == "" or goal.kind != wire):
                self.abandon_goal(reason=f"mode -> {wire or 'normal'}")
            self._state_mgr.slash_command_drive = None
            self._state_mgr.mode_run_paused = False
        updater = getattr(self._state_mgr, "update", None)
        if callable(updater):
            updater(slash_command_mode=wire)
        else:
            session = getattr(self._state_mgr, "_session", None)
            metadata = getattr(session, "metadata", None)
            if isinstance(metadata, dict):
                metadata["slash_command_mode"] = wire
        self._state_mgr.goal_mode_active = (rm is RunMode.GOAL)
        self._state_mgr.mode_gate_released = False

    def set_permission_mode(self, mode: str) -> None:
        """Single-dispatch setter keeping permission and run axes orthogonal.

        ``goal`` / ``spec`` / ``normal`` / ``automation`` are run-axis values and
        are forwarded to :meth:`set_run_mode`; approval-axis strings update
        ``config.permission_mode``.  Raises ``ValueError`` for unknown values.
        """
        raw = str(mode or "").strip().lower()
        if raw in ("goal", "spec", "normal", "automation"):
            self.set_run_mode(raw)
            return
        if raw not in PERMISSION_AXIS_MODES:
            raise ValueError(f"unknown permission mode: {mode!r}")
        self._config.permission_mode = raw

    def enter_goal_mode(self, reason: str = "") -> GoalModeChanged:
        self.set_mode("goal")
        return create_goal_mode_changed(True, reason=reason)

    def exit_goal_mode(self, reason: str = "") -> GoalModeChanged:
        self.set_mode("")
        return create_goal_mode_changed(False, reason=reason)

    # ── Standing goal API ───────────────────────────────────────────
    #
    # An approved spec is the session's objective, not a one-shot
    # approval.  The goal below is what the stop path reads to keep the run
    # driving towards the items that are still outstanding; it is dropped
    # only when every item is done, or when the user leaves the mode.

    @property
    def active_goal(self) -> ActiveGoal | None:
        """The typed standing goal, or ``None`` when nothing is approved."""
        return ActiveGoal.from_dict(getattr(self._state_mgr, "active_goal", None))

    def _store_goal(self, goal: ActiveGoal | None) -> None:
        self._state_mgr.active_goal = goal.to_dict() if goal is not None else None

    @property
    def goal_implementing(self) -> bool:
        """True while an approved goal still has work outstanding."""
        goal = self.active_goal
        return bool(goal is not None and goal.drives)

    @property
    def goal_completed(self) -> bool:
        """Set for the run in which the goal was satisfied (UI notification)."""
        return bool(self._goal_completed)

    @goal_completed.setter
    def goal_completed(self, value: bool) -> None:
        self._goal_completed = bool(value)

    def activate_goal(
        self,
        kind: str,
        title: str = "",
        files: Any = None,
        plan_items: Any = None,
        spec_sections: Any = None,
    ) -> ActiveGoal:
        """Install the approved artifacts as the session's standing goal.

        The checklist comes from the live todo list when the model keeps one,
        otherwise from the artifacts themselves (checkbox list, spec sections,
        headings).  A goal with no items is stored but never drives -- there is
        nothing to gate on.
        """
        files = [str(f) for f in (files or [])]
        items = extract_items(files=files, plan_items=plan_items, spec_sections=spec_sections)
        goal = ActiveGoal(
            kind=kind,
            title=str(title or "")[:200],
            items=items,
            files=files,
        )
        self._store_goal(goal)
        logger.info(
            "[goal] activated kind=%s items=%d files=%d",
            kind, len(items), len(files),
        )
        return goal

    def abandon_goal(self, reason: str = "") -> None:
        """Drop the standing goal without completing it (user exit / switch)."""
        goal = self.active_goal
        if goal is None:
            return
        self._store_goal(None)
        logger.info(
            "[goal] abandoned (%s) kind=%s items=%d",
            reason or "-", goal.kind, goal.total,
        )

    def complete_goal(self) -> None:
        """Close the goal and mark this run as the one that satisfied it."""
        goal = self.active_goal
        if goal is None:
            return
        self._store_goal(None)
        self._goal_completed = True
        logger.info("[goal] completed kind=%s items=%d", goal.kind, goal.total)

    def complete_goal_mode(self) -> None:
        """Stop the one-sentence goal drive but KEEP the mode active.

        Goal mode is a persistent, user-owned mode: the dock bar must not
        vanish on its own when the drive finishes.  Completion pauses the
        state machine (no further automatic rounds); the user resumes with
        the play glyph or exits with ×.
        """
        self._state_mgr.mode_run_paused = True
        self._goal_completed = True
        logger.info("[goal] drive completed -- mode kept, run paused")

    def sync_goal_plan_items(self, plan_items: Any) -> bool:
        """Merge the live todo list into the goal (statuses follow the tool)."""
        goal = self.active_goal
        if goal is None or not goal.drives:
            return False
        if goal.sync_items(plan_items):
            self._store_goal(goal)
            return True
        return False

    def pending_goal_items(self) -> list[GoalItem]:
        """Checklist entries that are not done yet (empty when no goal)."""
        goal = self.active_goal
        return goal.pending_items() if goal is not None else []

    def note_goal_push(self) -> bool:
        """Record one push; ``False`` once the drive has stalled (no progress)."""
        goal = self.active_goal
        if goal is None:
            return False
        within_budget = goal.note_push()
        self._store_goal(goal)
        return within_budget

    def goal_continue_message(self) -> str:
        goal = self.active_goal
        return build_continue_message(goal) if goal is not None else ""

    def goal_complete_message(self) -> str:
        goal = self.active_goal
        return build_complete_message(goal) if goal is not None else ""

    def goal_incomplete_message(self) -> str:
        goal = self.active_goal
        return build_incomplete_message(goal) if goal is not None else ""

    def verify_ladder_allowed(self, slash_mode: str) -> bool:
        """Whether the verify-on-stop ladder applies to this turn.

        Goal/spec mode suspends the ladder while the artifacts are still being
        drafted -- there is nothing to verify yet, and the deliverable is a
        document.  The implementation pass that follows an approval is exactly
        where the ladder matters most, so an approved goal re-enables it.
        """
        if slash_mode not in ("goal", "spec"):
            return True
        return self.goal_implementing

    # ── Drive configuration ─────────────────────────────────────────
    #
    # Two ways a goal/spec mode can be driven:
    #   "file" (default) — the approved goal/spec checklist drives; the mode
    #     may end when the goal closes or the user exits it.
    #   "auto" — every clean turn end re-sends the user's drive sentence as a
    #     forced round; the loop NEVER stops on its own, only the user's
    #     round cap ends it.  The user explicitly opted out of per-write
    #     review for this drive, so the gate is released while it runs.

    @property
    def mode_paused(self) -> bool:
        """True while the automatic drive is paused (persisted per session).

        Pausing is checked ONLY at the next automatic-push decision, so the
        turn that is already running always finishes normally and its round
        count is unchanged — nothing is cancelled, aborted or rolled back.
        """
        return bool(getattr(self._state_mgr, "mode_run_paused", False))

    def set_run_state(self, paused: bool) -> bool:
        """Pause/resume the automatic drive; returns the applied state."""
        self._state_mgr.mode_run_paused = bool(paused)
        logger.info("[drive] run state -> %s", "paused" if paused else "running")
        return bool(paused)

    @property
    def drive(self) -> dict[str, Any] | None:
        """The drive configuration dict, or ``None`` (file-driven default)."""
        cfg = getattr(self._state_mgr, "slash_command_drive", None)
        return cfg if isinstance(cfg, dict) and cfg else None

    @property
    def auto_drive(self) -> dict[str, Any] | None:
        """The drive config when the forced drive is active, else ``None``."""
        cfg = self.drive
        if cfg is None or str(cfg.get("kind") or "") != "auto":
            return None
        return cfg

    def set_drive(self, cfg: dict[str, Any] | None) -> dict[str, Any] | None:
        """Install or clear the drive configuration (persisted to metadata).

        Returns the normalised config that was stored.
        """
        if cfg is None:
            self._state_mgr.slash_command_drive = None
            return None
        kind = str(cfg.get("kind") or "file")
        if kind not in ("file", "auto"):
            kind = "file"
        try:
            max_rounds = int(cfg.get("max_rounds") or 10)
        except (TypeError, ValueError):
            max_rounds = 10
        out = {
            "kind": kind,
            "prompt": str(cfg.get("prompt") or "")[:500],
            "max_rounds": max(1, min(max_rounds, 1000)),
            "rounds": 0,
        }
        self._state_mgr.slash_command_drive = out
        if kind == "auto":
            # Forced drive: the user opted out of per-write review — writes
            # flow without proposals for as long as the drive runs.
            self._state_mgr.mode_gate_released = True
        logger.info(
            "[drive] set kind=%s max=%d prompt=%r",
            kind, out["max_rounds"], out["prompt"][:60],
        )
        return dict(out)

    def set_drive_prompt(self, prompt: str) -> dict[str, Any] | None:
        """Replace the auto-drive sentence without resetting its round count."""
        cfg = self.auto_drive
        if cfg is None:
            return None
        cfg["prompt"] = str(prompt or "")[:500]
        self._state_mgr.slash_command_drive = cfg
        return dict(cfg)

    def note_auto_drive(self) -> tuple[bool, dict[str, Any]]:
        """Count one forced round; ``(within_cap, cfg)``.

        The cap is inclusive: exactly ``max_rounds`` forced rounds run, and
        the first turn that ends after the cap stops the drive.
        """
        cfg = self.auto_drive
        if cfg is None:
            return False, {}
        try:
            cfg["rounds"] = int(cfg.get("rounds") or 0) + 1
        except (TypeError, ValueError):
            cfg["rounds"] = 1
        self._state_mgr.slash_command_drive = cfg
        within = cfg["rounds"] <= int(cfg.get("max_rounds") or 1)
        return within, cfg

    def spec_write_allowed(self, spec_engine: Any) -> bool:
        """Whether write tools may run in spec mode.

        The spec engine's status is in-memory and is lost on reload, so an
        approved spec goal counts as approval too -- otherwise a resumed
        objective would be blocked by its own gate.  A forced drive is an
        explicit opt-out of the review flow: the user told the loop to keep
        running, so writes flow.
        """
        if self.auto_drive is not None:
            return True
        goal = self.active_goal
        if goal is not None and goal.kind == "spec" and goal.drives:
            return True
        current = getattr(spec_engine, "current_spec", None) if spec_engine is not None else None
        status = getattr(current, "status", None)
        return str(getattr(status, "value", "") or "") == "approved"
