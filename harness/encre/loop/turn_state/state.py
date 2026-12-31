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

__doc__ = """Unified per-run loop state for the agent main loop.

The turn layer of the session state tree (Session ⊃ TurnState ⊃
LoopStateMachine): it carries the counters that belong to one run and the
embedded ``TransitionHistory``.  Retry/recovery accounting has a single owner
(:class:`encre.recovery.engine.RecoveryEngine`) and durable state has a single
owner (:class:`encre.loop.turn_state.manager.StateManager`), so this dataclass
does not shadow either.

Usage::

    from encre.loop.turn_state.state import LoopTurnState

    # At the top of `_run_impl()`:
    state = LoopTurnState.create(turn_count=self.session.turn_count)

    # After each transition:
    state.transitions.record(TurnTransition.NEXT_TURN, turn=state.turn_count)
"""


from dataclasses import dataclass, field
from typing import Any

from encre.loop.turn_state.transition import TransitionHistory


@dataclass
class LoopTurnState:
    """Ephemeral per-run state of one ``_run_impl()`` invocation.

    Part of the session state tree (Session ⊃ TurnState ⊃ LoopStateMachine):
    this layer carries the turn counters that belong to the current run and
    the embedded :class:`TransitionHistory`.

    It deliberately holds **no** retry/recovery counters and **no** slot or
    usage shadows.  Retry accounting has a single owner
    (:class:`encre.recovery.engine.RecoveryEngine`), and durable state lives
    on the session ledger through
    :class:`~encre.loop.turn_state.manager.StateManager`.

    Usage::

        from encre.loop.turn_state.state import LoopTurnState

        state = LoopTurnState.create(turn_count=self.session.turn_count)
        state.transitions.record(TurnTransition.NEXT_TURN, turn=state.turn_count)
    """

    # ── Turn tracking ───────────────────────────────────────────────
    turn_count: int = 0
    """Current turn number within this run (mirrors session.turn_count)."""

    chain_id: str = ""
    """Stable identifier for the chain of continuations within a single user
    query (mirrors Claude Code's ``chainId`` in ``QueryChainTracking``)."""

    chain_depth: int = 0
    """Number of continuations within this chain (incremented on each
    ``NEXT_TURN`` transition)."""

    # ── Transition history ──────────────────────────────────────────
    transitions: TransitionHistory = field(default_factory=TransitionHistory)
    """Ordered log of every turn transition, used for post-mortem
    diagnostics and telemetry."""

    @classmethod
    def create(
        cls,
        turn_count: int = 0,
        chain_id: str = "",
        *,
        event_bus: Any = None,
        session_id: str = "",
    ) -> LoopTurnState:
        """Create a fresh LoopTurnState for a new ``_run_impl()`` invocation.

        ``event_bus`` (the session's event backbone) and ``session_id`` are
        forwarded to the embedded :class:`TransitionHistory` so recorded
        transitions are mirrored onto the same ledger the loop state machine
        writes to.
        """
        state = cls(
            turn_count=turn_count,
            chain_id=chain_id,
        )
        state.transitions.event_bus = event_bus
        state.transitions.session_id = session_id
        return state
