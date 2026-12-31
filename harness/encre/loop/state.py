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

__doc__ = """Loop runtime state machine on the unified session state ledger.

This module answers a single question: *what is the loop currently waiting
on?*  It is deliberately orthogonal to the per-run ephemeral
:class:`encre.loop.turn_state.state.LoopTurnState` dataclass (turn counters,
transition history, ...) and to the ModeManager's *mode configuration*
(goal/spec are user settings, not runtime states).  The runtime states here
are:

* ``idle``                 -- no run in flight.
* ``running``              -- a turn is driving the model/tools pipeline.
* ``waiting_permission``   -- a tool is blocked on a user permission decision.
* ``waiting_question``     -- the question tool is blocked on user answers.
* ``waiting_review``       -- a review card is awaiting the user's decision.
* ``compacting``           -- a context compaction is running synchronously.
* ``stopped``              -- the session was terminated (terminal).

All events are written through :class:`~encre.loop.turn_state.manager.StateManager`,
the single write entry for session state, which appends them to the session's
:class:`~encre.events.EventSourcedBus` ledger.  Replay, checkpoints, rollback
and crash recovery therefore share one append-only ledger instead of a second
state file.

On restart the last state event is replayed to detect a crash mid-wait
(e.g. stuck in ``waiting_permission`` when the process died) so the loop can
log the recovery and resume cleanly.  Reads tolerate a damaged crash tail:
the bus replays only healthy, decrypted records.
"""


import threading
from enum import Enum
from typing import Any

from encre.logging_config import get_logger
from encre.policy_version import policy_versions_stamped

logger = get_logger(__name__)

#: Policy version stamp carried in every state-ledger payload so an audit
#: reader can tell which policy revision produced the transition.  Computed
#: once per process.
_POLICY_VERSIONS_STAMP = policy_versions_stamped()

__all__ = [
    "LoopState",
    "LoopStateMachine",
    "LoopTransitionError",
]


class LoopState(str, Enum):
    """Runtime states of the agent loop ("what is the loop waiting on?")."""

    IDLE = "idle"
    RUNNING = "running"
    WAITING_PERMISSION = "waiting_permission"
    WAITING_QUESTION = "waiting_question"
    WAITING_REVIEW = "waiting_review"
    COMPACTING = "compacting"
    STOPPED = "stopped"

    def __str__(self) -> str:  # serialise as the plain value everywhere
        return self.value


# Allowed transitions.  ``* -> STOPPED`` is handled separately (always
# forced).  The table mirrors the real control flow of the loop:
#
# * idle -> running                 a run()/turn starts.
# * running -> waiting_*            a tool hits a permission/question/review gate.
# * running -> compacting           a synchronous compaction starts.
# * waiting_* / compacting -> running
#                                   the gate resolved / compact finished.
# * waiting_* / compacting / running -> idle
#                                   the run ended (normally, cancelled, or
#                                   abnormally torn down); abnormal exits may
#                                   land here from a waiting state.
# * stopped -> running              a terminated session loop object being
#                                   explicitly revived by a brand-new run.
_ALLOWED_TRANSITIONS: dict[LoopState, frozenset[LoopState]] = {
    LoopState.IDLE: frozenset({LoopState.RUNNING}),
    LoopState.RUNNING: frozenset(
        {
            LoopState.WAITING_PERMISSION,
            LoopState.WAITING_QUESTION,
            LoopState.WAITING_REVIEW,
            LoopState.COMPACTING,
            LoopState.IDLE,
        }
    ),
    LoopState.WAITING_PERMISSION: frozenset({LoopState.RUNNING, LoopState.IDLE}),
    LoopState.WAITING_QUESTION: frozenset({LoopState.RUNNING, LoopState.IDLE}),
    LoopState.WAITING_REVIEW: frozenset({LoopState.RUNNING, LoopState.IDLE}),
    LoopState.COMPACTING: frozenset({LoopState.RUNNING, LoopState.IDLE}),
    LoopState.STOPPED: frozenset({LoopState.RUNNING}),
}

#: Event kind used for ordinary state transitions.
STATE_EVENT_TYPE = "state"
#: Event kind written when a stale post-crash state is recovered.
STATE_RECOVERED_EVENT_TYPE = "state_recovered"
#: Event kinds that carry loop-runtime state semantics (used by rebuild).
_STATE_EVENT_TYPES = frozenset({STATE_EVENT_TYPE, STATE_RECOVERED_EVENT_TYPE})

#: Phase journal: one event per pipeline phase that ran to completion
#: within a turn (payload: ``{"turn": int, "phase": str}``).
PHASE_COMPLETED_EVENT_TYPE = "phase_completed"
#: Phase journal: closes a turn whose whole pipeline unwound
#: (payload: ``{"turn": int}``).
TURN_COMPLETED_EVENT_TYPE = "turn_completed"
#: Phase journal: written on restart when the previous process left a
#: turn open (see :meth:`LoopStateMachine.last_incomplete_turn`).
TURN_INTERRUPTED_EVENT_TYPE = "turn_interrupted"

#: Maximum characters kept of a non-dict payload detail.
_DETAIL_LIMIT = 2000


class LoopTransitionError(RuntimeError):
    """Raised when a state transition is not in the allowed table."""


def _state_value(state: Any) -> str:
    """Normalise a state-like value to its string form."""
    if state is None:
        return ""
    return str(getattr(state, "value", state))


def _detail(value: Any) -> str:
    """Bound a non-dict payload to a small audit-friendly string."""
    text = value if isinstance(value, str) else str(value)
    if len(text) <= _DETAIL_LIMIT:
        return text
    return text[:_DETAIL_LIMIT] + "...[truncated]"


class LoopStateMachine:
    """Validated transition machine over :class:`LoopState`.

    The machine is the single authority for the loop's runtime state.  Every
    accepted transition and every journalled event is written through the
    injected :class:`~encre.loop.turn_state.manager.StateManager` (the single
    state write entry), which appends it to the session's event ledger.  The
    machine rebuilds its initial state by reading that same ledger, so a
    restart resumes the pre-crash state until :meth:`recover_from_crash`
    reconciles it.

    Illegal transitions raise :class:`LoopTransitionError` (callers that must
    never crash the agent loop wrap this via the loop's ``_transition_loop``
    helper, which logs instead of propagating).  ``* -> STOPPED`` is always
    forced.
    """

    def __init__(self, ledger: Any) -> None:
        """Create a machine bound to ``ledger`` (a StateManager).

        Args:
            ledger: The state write entry.  It must expose
                ``record(kind, payload)`` and ``ledger_events()``.
        """
        self._ledger = ledger
        # Start from the persisted state so a restart sees the pre-crash
        # state until :meth:`recover_from_crash` reconciles it.
        self._state: LoopState = self.rebuild_state()
        self._lock = threading.Lock()

    @property
    def state(self) -> LoopState:
        """The current runtime state."""
        return self._state

    def transition(self, new_state: LoopState, payload: Any = None) -> LoopState:
        """Transition to ``new_state``, validating against the table.

        Same-state transitions are idempotent no-ops (no event).  Illegal
        transitions raise :class:`LoopTransitionError` after being logged.

        Args:
            new_state: The target runtime state.
            payload: Optional JSON-serialisable context for the event.

        Returns:
            The (possibly unchanged) current state.

        Raises:
            LoopTransitionError: If the transition is not allowed.
        """
        with self._lock:
            current = self._state
            if new_state is current:
                return current
            if new_state not in _ALLOWED_TRANSITIONS.get(current, frozenset()):
                exc = LoopTransitionError(f"illegal loop transition {current.value} -> {new_state.value}")
                logger.warning("%s", exc)
                raise exc
            self._state = new_state
        # Append outside the lock: ledger observers must never re-enter (or
        # deadlock on) the state machine.  The loop is single-threaded, so the
        # event still lands in transition order.
        self._append(STATE_EVENT_TYPE, current, new_state, payload)
        return new_state

    def mark_stopped(self, payload: Any = None) -> LoopState:
        """Force the terminal ``stopped`` state (``* -> stopped`` always legal).

        Only for real session termination; ordinary run endings go back to
        ``idle`` via :meth:`transition`.

        Args:
            payload: Optional context for the event.

        Returns:
            The terminal state.
        """
        with self._lock:
            current = self._state
            if current is LoopState.STOPPED:
                return current
            self._state = LoopState.STOPPED
        self._append(STATE_EVENT_TYPE, current, LoopState.STOPPED, payload)
        return LoopState.STOPPED

    def recover_from_crash(self) -> dict[str, Any] | None:
        """Reconcile a stale pre-crash state; returns recovery info or ``None``.

        If the rebuilt state is a *waiting* state or ``compacting``, the
        previous process died mid-gate: log it, persist a
        ``state_recovered`` event, and resume at ``running``.  Recovery does
        NOT skip any approval gate -- the live permission/question/review flow
        naturally re-asks on the next tool execution.  ``compacting`` is
        idempotent and simply re-runs on the next trigger.
        """
        with self._lock:
            stale = self._state
            if stale not in (
                LoopState.WAITING_PERMISSION,
                LoopState.WAITING_QUESTION,
                LoopState.WAITING_REVIEW,
                LoopState.COMPACTING,
            ):
                return None
            self._state = LoopState.RUNNING
        self._append(
            STATE_RECOVERED_EVENT_TYPE,
            stale,
            LoopState.RUNNING,
            {"reason": "stale state from a previous process"},
        )
        logger.warning(
            "recovered stale state '%s' after restart -> running",
            stale.value,
        )
        return {"from": stale.value, "to": LoopState.RUNNING.value}

    def record(self, event_type: str, payload: Any = None) -> None:
        """Append a non-transition event (e.g. ``inbox_enqueue``/``undo_executed``).

        The event carries the current state as both ``from`` and ``to`` so
        replay can correlate it with the surrounding transitions.

        Args:
            event_type: Namespaced event type string.
            payload: Optional JSON-serialisable context.
        """
        with self._lock:
            current = self._state
        self._append(event_type, current, current, payload)

    # -- Ledger access -------------------------------------------------------

    def last_state_event(self) -> Any:
        """Return the most recent state/recovered ledger event, or ``None``."""
        last = None
        for event in self._ledger.ledger_events():
            if getattr(event, "kind", "") in _STATE_EVENT_TYPES:
                last = event
        return last

    def rebuild_state(self) -> LoopState:
        """Derive the current :class:`LoopState` from the persisted ledger.

        Defaults to :attr:`LoopState.IDLE` when no state event exists or the
        stored value is not a known state.
        """
        last = self.last_state_event()
        if last is None:
            return LoopState.IDLE
        payload = getattr(last, "payload", None)
        target = payload.get("to") if isinstance(payload, dict) else None
        try:
            return LoopState(str(target or ""))
        except ValueError:
            return LoopState.IDLE

    def last_incomplete_turn(self) -> dict[str, Any] | None:
        """Detect a turn the previous process never finished.

        Compares the last ``phase_completed`` journal event (P) with the
        last ``turn_completed`` event (C): when P exists and its turn
        number is greater than C's (or C is absent entirely), the previous
        process completed at least one phase of a turn without the
        pipeline ever unwinding -- i.e. it died mid-turn.

        Returns:
            ``{"turn", "last_phase", "phases_completed"}`` describing the
            interrupted turn, or ``None`` when every journalled turn is
            properly closed.
        """
        last_phase: dict[str, Any] | None = None
        last_phase_turn = -1
        completed_this_turn = 0
        last_closed_turn = -1
        for event in self._ledger.ledger_events():
            etype = getattr(event, "kind", "")
            payload = getattr(event, "payload", None)
            if not isinstance(payload, dict):
                continue
            turn = payload.get("turn")
            if not isinstance(turn, int):
                continue
            if etype == PHASE_COMPLETED_EVENT_TYPE:
                if turn > last_phase_turn:
                    last_phase_turn = turn
                    completed_this_turn = 1
                elif turn == last_phase_turn:
                    completed_this_turn += 1
                last_phase = payload
            elif etype == TURN_COMPLETED_EVENT_TYPE and turn > last_closed_turn:
                last_closed_turn = turn
        if last_phase is None or last_closed_turn >= last_phase_turn:
            return None
        return {
            "turn": last_phase_turn,
            "last_phase": last_phase.get("phase"),
            "phases_completed": completed_this_turn,
        }

    # -- Internals -----------------------------------------------------------

    def _append(self, kind: str, from_state: Any, to_state: Any, payload: Any) -> None:
        """Write one state-ledger event through the single state write entry."""
        body: dict[str, Any] = {
            "from": _state_value(from_state),
            "to": _state_value(to_state),
        }
        if isinstance(payload, dict):
            body.update(payload)
        elif payload is not None:
            body["detail"] = _detail(payload)
        body["policy_versions"] = _POLICY_VERSIONS_STAMP
        self._ledger.record(kind, body)
