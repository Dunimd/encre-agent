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

__doc__ = """Self-evolution contracts: signals, claims, budgets and reports.

Self-evolution and memory are one system.  The loop observes *signals* while
it works (a tool succeeded, a tool failed, the user corrected the agent, a
turn ended), and the evolution machinery turns those signals into durable
claims about how to work.  A claim moves through one lifecycle no matter
what it describes -- a memory node, a lesson, a skill or a preference:

``observed -> candidate -> probation -> committed -> superseded / archived``

``probation`` is the promise-keeping window: a candidate may act before its
value is proven, but only for a bounded number of comparable runs, and only
while the user-facing effort metrics do not regress.

Everything here is dependency-free so the kernel can import these types
without importing the memory graph or any evolution implementation.
"""


from dataclasses import dataclass, field
from enum import Enum
from typing import Any

__all__ = [
    "EvolutionClaimState",
    "EvolutionReport",
    "EvolutionScope",
    "EvolutionSignal",
    "EvolutionSignalKind",
    "SleepBudget",
]


class EvolutionScope(str, Enum):  # noqa: UP042
    """Where a claim applies: this user, this project, this agent, globally."""

    USER = "user"
    PROJECT = "project"
    AGENT = "agent"
    GLOBAL = "global"


class EvolutionSignalKind(str, Enum):  # noqa: UP042
    """The evidence kinds the loop emits while it works."""

    TOOL_SUCCESS = "tool_success"
    TOOL_ERROR = "tool_error"
    CORRECTION = "correction"
    TURN_END = "turn_end"


class EvolutionClaimState(str, Enum):  # noqa: UP042
    """The single lifecycle every learned claim shares."""

    OBSERVED = "observed"
    CANDIDATE = "candidate"
    PROBATION = "probation"
    COMMITTED = "committed"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


@dataclass(slots=True)
class EvolutionSignal:
    """One piece of evidence produced by a working turn.

    Args:
        kind: What happened.
        tool_name: Tool involved (empty for turn-level signals).
        intent: The user prompt or intent signature that drove the action.
        params: Serialisable tool parameters.
        outcome: Result text (bounded by the producer).
        error_type: Classification for failures.
        context: Short description of the failing call, used to match a
            later correction to the error it fixed.
        correction: The fix that worked.  For ``TOOL_SUCCESS`` this is a
            recovery correction inferred inside the turn; for ``CORRECTION``
            it is the user's own instruction.
        latency_ms: Wall-clock duration of the action.
        task_class: Task-class bucket the turn belongs to, when known.
        scope: Where the evidence may be applied.
        session_id: Session the signal belongs to.
        turn: Turn number inside the session (0 when unknown).
        tools: Tool names executed this turn (``TURN_END`` only).
    """

    kind: EvolutionSignalKind
    tool_name: str = ""
    intent: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    outcome: str = ""
    error_type: str = ""
    context: str = ""
    correction: str = ""
    latency_ms: float = 0.0
    task_class: str = ""
    scope: EvolutionScope = EvolutionScope.AGENT
    session_id: str = ""
    turn: int = 0
    tools: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SleepBudget:
    """Resource envelope for one reflection pass.

    Args:
        max_seconds: Wall-clock ceiling for the pass.
        max_tokens: Optional token ceiling (``0`` means implementation
            default).
        max_candidates: How many candidates may be minted in one pass.
        enabled: Master switch; a disabled budget skips the pass entirely.
    """

    max_seconds: float = 90.0
    max_tokens: int = 0
    max_candidates: int = 20
    enabled: bool = True


@dataclass(slots=True)
class EvolutionReport:
    """The audit record of one reflection pass (or one strategy's share).

    Args:
        strategies: Names of the strategies that ran.
        observed: Signals applied during the pass.
        candidates: Candidates minted during the pass.
        snapshot_id: Snapshot taken before the pass (empty when none).
        rolled_back: Whether the pass was rolled back after review.
        metrics: User-facing effort metrics measured around the pass.
        probation: Claims currently in their promise-keeping window.
        notes: Human-readable remarks (failures, skipped strategies, ...).
    """

    strategies: list[str] = field(default_factory=list)
    observed: int = 0
    candidates: int = 0
    snapshot_id: str = ""
    rolled_back: bool = False
    metrics: dict[str, float] = field(default_factory=dict)
    probation: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
