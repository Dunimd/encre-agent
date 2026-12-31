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

__doc__ = """Unified state pipeline for the agent main loop.

Centralises all mutable loop state that was previously scattered across
``session.metadata`` key-value access.  Provides typed getters/setters,
automatic change tracking (snapshot diffs), a full change log for audit/replay,
and a ``snapshot()`` method that produces the ``AgentStateSnapshot`` dict
the frontend consumes.

Usage::

    from encre.loop.turn_state.manager import StateManager

    mgr = StateManager(session, hook_system=hook_system)
    mgr.task_stage = "plan"
    print(mgr.working_set)
    state = mgr.snapshot()          # AgentStateSnapshot dict
    history = mgr.change_log()      # list of changes
"""

import copy
import time
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger
from encre.modes.goal import GOAL_META_KEY
from encre.session.turn_meta import (
    META_ACTIVE_COMMAND as META_ACTIVE_COMMAND,
    META_CHANNEL as META_CHANNEL,
    META_DELEGATE_HISTORY as META_DELEGATE_HISTORY,
    META_GOAL_MODE_ACTIVE as META_GOAL_MODE_ACTIVE,
    META_MODE_RUN_PAUSED as META_MODE_RUN_PAUSED,
    META_SLASH_COMMAND_DRIVE as META_SLASH_COMMAND_DRIVE,
    META_SLASH_COMMAND_MODE as META_SLASH_COMMAND_MODE,
    META_STUCK_EVENTS as META_STUCK_EVENTS,
    META_TASK_STAGE as META_TASK_STAGE,
    META_TASK_STAGE_HISTORY as META_TASK_STAGE_HISTORY,
    META_TOOL_SEMANTICS as META_TOOL_SEMANTICS,
    META_TURN_SUMMARIES as META_TURN_SUMMARIES,
    META_USER_REQ_SUMMARY as META_USER_REQ_SUMMARY,
    META_WORKING_SET as META_WORKING_SET,
    META_WORKSPACE as META_WORKSPACE,
)

logger = get_logger(__name__)

# -- Metadata key constants to avoid string drift ----------------------------

#: Run state of the goal/spec drive machine.  Persisted with the mode so a
#: session switch restores "paused" instead of silently resuming the drive.
#: The standing goal is owned by :mod:`encre.modes.goal`; its metadata key is
#: defined once there and reused here so the two cannot drift apart.
META_ACTIVE_GOAL = GOAL_META_KEY

# Sentinel for change detection
_UNSET: dict[str, Any] = {}

# Change-log snapshots cap.  Accumulator values such as ``turn_summaries``
# grow on every turn, so snapshotting them in full per change would make
# the change log (and its ``state_changed`` mirror on the event backbone)
# retain O(n^2) state over a long run.  Oversized containers are recorded
# as a bounded tail instead, which keeps the audit trail usable.
_SNAPSHOT_MAX_ITEMS = 32


def _snapshot(value: Any) -> Any:
    """Return a deepcopied snapshot of *value*, bounded for large containers.

    Args:
        value: The value to snapshot for the change log.

    Returns:
        A deep copy for small values; for oversized lists a bounded tail
        summary, and for oversized dicts a size-only summary.
    """
    if isinstance(value, list):
        if len(value) > _SNAPSHOT_MAX_ITEMS:
            return {
                "_snapshot": "list_tail",
                "len": len(value),
                "tail": copy.deepcopy(value[-_SNAPSHOT_MAX_ITEMS:]),
            }
        return copy.deepcopy(value)
    if isinstance(value, dict) and len(value) > _SNAPSHOT_MAX_ITEMS:
        return {"_snapshot": "dict", "len": len(value)}
    return copy.deepcopy(value)


class StateManager:
    """Unified typed state manager for EncreLoop.

    Wraps ``session.metadata`` with typed getters/setters, records every
    change in a sequenced change log (``_changes``), and can produce a
    frontend-facing snapshot via ``snapshot()``.

    Thread-compatible: all operations are synchronous and isolated to the
    asyncio loop that owns the session.
    """

    def __init__(
        self,
        session: Any,
        on_change: Callable[[str, Any, Any], None] | None = None,
    ) -> None:
        self._session = session
        self._on_change = on_change
        # Change log: a bounded in-memory projection of the `state_changed`
        # events on the session's append-only event ledger.  The ledger is the
        # authoritative audit trail; this list is kept so synchronous callers
        # (diagnostics, tests) can read recent changes without re-reading disk.
        self._changes: list[dict[str, Any]] = []
        self._change_seq: int = 0
        # Run-scoped: set when the user approves a plan, cleared when the mode
        # changes or a new run starts. Never persisted.
        self._mode_gate_released: bool = False
        # The loop runtime state machine bound after wiring (see
        # `bind_loop_state`).  It is the phase-transition layer of the session
        # state tree; writes flow back through `record` so there is one writer.
        self._loop_state: Any = None
        self._set_defaults()

    # ── Event ledger (single state write entry) ───────────────────────

    def record(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        refs: list[str] | None = None,
    ) -> Any:
        """Append one state event to the session's append-only ledger.

        This is the single write entry for session state: metadata changes,
        loop phase transitions, checkpoint/rollback markers and journalled
        events all pass through here, so replay, crash recovery and rollback
        read one ledger instead of a second state file.

        Args:
            kind: Event kind (e.g. ``"state"``, ``"state_changed"``).
            payload: JSON-serialisable event load.
            refs: Related references (tool call ids, checkpoints, ...).

        Returns:
            The created ledger event, or ``None`` when the session has no
            event backbone attached (lightweight embeddings, unit tests).
        """
        bus = getattr(self._session, "event_bus", None)
        if bus is None:
            return None
        try:
            return bus.publish(
                kind,
                session_id=getattr(self._session, "id", "") or "",
                payload=dict(payload or {}),
                refs=refs,
            )
        except Exception:
            logger.warning(
                "StateManager failed to record ledger event kind=%s", kind,
                exc_info=True,
            )
            return None

    def ledger_events(self) -> list[Any]:
        """Return this session's state events in ``seq`` order.

        Reads the persisted ledger first (authoritative across restarts) and
        falls back to the bus's in-memory window when nothing is persisted
        (a bus without a ledger path).
        """
        bus = getattr(self._session, "event_bus", None)
        if bus is None:
            return []
        session_id = getattr(self._session, "id", "") or ""
        try:
            events = bus.replay(session_id)
        except Exception:
            logger.warning("StateManager failed to replay the ledger", exc_info=True)
            events = []
        if events:
            return events
        try:
            return bus.window(session_id)
        except Exception:
            return []

    def bind_loop_state(self, loop_state: Any) -> None:
        """Bind the loop runtime state machine (the phase-transition layer)."""
        self._loop_state = loop_state

    @property
    def loop_state(self) -> Any:
        """The bound :class:`~encre.loop.state.LoopStateMachine`, or ``None``."""
        return self._loop_state

    def transition(self, new_state: Any, payload: Any = None) -> Any:
        """Transition the bound loop state machine, logging illegal moves.

        Bookkeeping must never crash the agent loop, so a rejected transition
        is logged and dropped here instead of being propagated to the caller.
        """
        state_machine = self._loop_state
        if state_machine is None:
            return None
        from encre.loop.state import LoopTransitionError

        try:
            return state_machine.transition(new_state, payload)
        except LoopTransitionError as exc:
            logger.warning("%s", exc)
            return None

    # ── Internal helpers ──────────────────────────────────────────────

    def _set_defaults(self) -> None:
        meta = self._session.metadata
        meta.setdefault(META_TASK_STAGE, "discover")
        meta.setdefault(META_TASK_STAGE_HISTORY, [])
        meta.setdefault(META_WORKING_SET, {})
        meta.setdefault(META_TURN_SUMMARIES, [])
        meta.setdefault(META_TOOL_SEMANTICS, {})
        meta.setdefault(META_STUCK_EVENTS, [])
        meta.setdefault(META_DELEGATE_HISTORY, [])

    def _get(self, key: str, default: Any = None) -> Any:
        return self._session.metadata.get(key, default)

    def _set(self, key: str, value: Any) -> None:
        old = self._session.metadata.get(key, _UNSET)
        if old is _UNSET or old != value:
            self._session.metadata[key] = value
            self._record_change(key, old if old is not _UNSET else None, value)

    def _record_change(self, key: str, old: Any, new: Any) -> None:
        self._change_seq += 1
        rec = {
            "key": key,
            "old": _snapshot(old),
            "new": _snapshot(new),
            "timestamp": time.time(),
            "seq": self._change_seq,
        }
        self._changes.append(rec)
        if len(self._changes) > 10000:
            self._changes.pop(0)
        self._publish_change(rec)
        if self._on_change:
            try:
                self._on_change(key, old, new)
            except Exception:
                logger.exception("StateManager.on_change callback failed for key=%s", key)

    def _publish_change(self, rec: dict[str, Any]) -> None:
        """Mirror a recorded change onto the session ledger.

        The state ledger is the authoritative audit trail; the bounded local
        change log is only a synchronous read cache.  When the session has no
        backbone attached (lightweight embeddings, unit tests) :meth:`record`
        degrades to a no-op instead of raising.
        """
        self.record(
            "state_changed",
            {
                "key": rec["key"],
                "old": rec["old"],
                "new": rec["new"],
                "seq": rec["seq"],
            },
        )

    # ── Typed accessors ───────────────────────────────────────────────

    @property
    def task_stage(self) -> str:
        return self._get(META_TASK_STAGE, "discover")

    @task_stage.setter
    def task_stage(self, value: str) -> None:
        self._set(META_TASK_STAGE, value)

    @property
    def task_stage_history(self) -> list[dict[str, Any]]:
        return self._get(META_TASK_STAGE_HISTORY, [])

    @task_stage_history.setter
    def task_stage_history(self, value: list[dict[str, Any]]) -> None:
        self._set(META_TASK_STAGE_HISTORY, value)

    @property
    def working_set(self) -> dict[str, Any]:
        return self._get(META_WORKING_SET, {})

    @working_set.setter
    def working_set(self, value: dict[str, Any]) -> None:
        self._set(META_WORKING_SET, value)

    @property
    def turn_summaries(self) -> list[dict[str, Any]]:
        return self._get(META_TURN_SUMMARIES, [])

    @turn_summaries.setter
    def turn_summaries(self, value: list[dict[str, Any]]) -> None:
        self._set(META_TURN_SUMMARIES, value)

    @property
    def tool_semantics(self) -> dict[str, Any]:
        return self._get(META_TOOL_SEMANTICS, {})

    @tool_semantics.setter
    def tool_semantics(self, value: dict[str, Any]) -> None:
        self._set(META_TOOL_SEMANTICS, value)

    @property
    def stuck_events(self) -> list[dict[str, Any]]:
        return self._get(META_STUCK_EVENTS, [])

    @stuck_events.setter
    def stuck_events(self, value: list[dict[str, Any]]) -> None:
        self._set(META_STUCK_EVENTS, value)

    @property
    def delegate_history(self) -> list[dict[str, Any]]:
        return self._get(META_DELEGATE_HISTORY, [])

    @delegate_history.setter
    def delegate_history(self, value: list[dict[str, Any]]) -> None:
        self._set(META_DELEGATE_HISTORY, value)

    @property
    def user_requirements_summary(self) -> str:
        return self._get(META_USER_REQ_SUMMARY, "")

    @user_requirements_summary.setter
    def user_requirements_summary(self, value: str) -> None:
        self._set(META_USER_REQ_SUMMARY, value)

    def bind_run_mode_source(self, source: Any) -> None:
        """Bind the canonical ``ModeManager`` owning the run-mode axis."""
        self._run_mode_source = source

    @property
    def slash_command_mode(self) -> str:
        """Read-only wire view of the bound canonical ``RunMode``.

        Only an unbound standalone ``StateManager`` (not attached to a
        ``ModeManager``) falls back to the persisted metadata projection.
        """
        source = getattr(self, "_run_mode_source", None)
        if source is not None:
            return source.run_mode.wire
        return str(self._get(META_SLASH_COMMAND_MODE, "") or "")

    @property
    def slash_command_drive(self) -> dict[str, Any] | None:
        """The mode's drive configuration, or ``None``.

        Persisted in ``session.metadata`` — the drive outlives the run just
        like the mode it belongs to.  Shape:
        ``{"kind": "file" | "auto", "prompt": str, "max_rounds": int,
        "rounds": int}``.
        """
        raw = self._get(META_SLASH_COMMAND_DRIVE, None)
        return raw if isinstance(raw, dict) and raw else None

    @slash_command_drive.setter
    def slash_command_drive(self, value: dict[str, Any] | None) -> None:
        self._set(META_SLASH_COMMAND_DRIVE, value or None)

    @property
    def mode_run_paused(self) -> bool:
        """True while the goal/spec mode's automatic drive is paused.

        Pausing never aborts the turn that is already running — the loop reads
        this at the NEXT automatic-push decision and stops there.  Persisted
        in ``session.metadata`` so the state survives a session switch, a
        reload, and a restart just like the mode and its drive config.
        """
        return bool(self._get(META_MODE_RUN_PAUSED, False))

    @mode_run_paused.setter
    def mode_run_paused(self, value: bool) -> None:
        self._set(META_MODE_RUN_PAUSED, bool(value))

    @property
    def goal_mode_active(self) -> bool:
        return self._get(META_GOAL_MODE_ACTIVE, False)

    @goal_mode_active.setter
    def goal_mode_active(self, value: bool) -> None:
        self._set(META_GOAL_MODE_ACTIVE, value)

    @property
    def mode_gate_released(self) -> bool:
        """True while an approved plan authorises writes without a per-write
        proposal, for the run that was approved.

        Deliberately an instance attribute and not ``session.metadata``: a
        run-scoped gate must not survive into a reloaded session, where it
        would leave writes ungated with nothing ever approved them.  A
        standing goal (``active_goal``) is what makes the gate survive a run:
        it is persisted, and every run start re-derives the gate from it.
        """
        return self._mode_gate_released

    @mode_gate_released.setter
    def mode_gate_released(self, value: bool) -> None:
        self._mode_gate_released = bool(value)

    @property
    def active_goal(self) -> dict[str, Any] | None:
        """The standing goal/spec objective, or ``None``.

        Persisted in ``session.metadata`` -- an approved plan is a commitment
        that outlives the run, so unlike the write gate it must survive a
        reload.  Read through :class:`~encre.modes.goal.ActiveGoal.from_dict`
        for the typed view.
        """
        raw = self._get(META_ACTIVE_GOAL, None)
        return raw if isinstance(raw, dict) and raw else None

    @active_goal.setter
    def active_goal(self, value: dict[str, Any] | None) -> None:
        self._set(META_ACTIVE_GOAL, value or None)

    @property
    def active_command(self) -> dict[str, Any] | None:
        return self._get(META_ACTIVE_COMMAND, None)

    @active_command.setter
    def active_command(self, value: dict[str, Any] | None) -> None:
        self._set(META_ACTIVE_COMMAND, value)

    # ── Dict-style access for existing code that reads raw metadata ──

    def get(self, key: str, default: Any = None) -> Any:
        return self._session.metadata.get(key, default)

    def setdefault(self, key: str, default: Any) -> Any:
        if key not in self._session.metadata:
            self._set(key, default)
            return default
        return self._session.metadata[key]

    # ── Bulk operations ───────────────────────────────────────────────

    def update(self, **kwargs: Any) -> None:
        """Set multiple fields at once, recording a single change entry."""
        for key, value in kwargs.items():
            self._set(key, value)

    def clear(self) -> None:
        """Clear all tracked state (for test teardown / session reset)."""
        meta = self._session.metadata
        for key in (
            META_TASK_STAGE, META_TASK_STAGE_HISTORY, META_WORKING_SET,
            META_TURN_SUMMARIES, META_TOOL_SEMANTICS, META_STUCK_EVENTS,
            META_DELEGATE_HISTORY, META_USER_REQ_SUMMARY,
            META_SLASH_COMMAND_MODE, META_GOAL_MODE_ACTIVE,
            META_ACTIVE_COMMAND,
        ):
            meta.pop(key, None)
        self._changes.clear()
        self._set_defaults()

    # ── Snapshot (frontend-facing AgentStateSnapshot) ─────────────────

    def snapshot(self) -> dict[str, Any]:
        """Produce a dict matching the frontend ``AgentStateSnapshot``."""
        meta = self._session.metadata
        return {
            "task_stage": meta.get(META_TASK_STAGE, "discover"),
            "task_stage_history": meta.get(META_TASK_STAGE_HISTORY, []),
            "working_set": meta.get(META_WORKING_SET, {}),
            "turn_summaries": meta.get(META_TURN_SUMMARIES, []),
            "delegate_history": meta.get(META_DELEGATE_HISTORY, []),
            "stuck_events": meta.get(META_STUCK_EVENTS, []),
            "tool_semantics": meta.get(META_TOOL_SEMANTICS, {}),
        }

    # ── Change log (audit view) ──────────────────────────────────────

    def change_log(self) -> list[dict[str, Any]]:
        """Return the recent sequenced changes.

        A bounded in-memory projection of the ``state_changed`` events on the
        session ledger; the ledger itself remains the durable audit trail.
        """
        return list(self._changes)
