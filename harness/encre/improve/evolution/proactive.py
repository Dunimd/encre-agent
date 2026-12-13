#!/usr/bin/env python3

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

"""The proactive governor: diurnal-autonomy decisions as pure math.

The governor answers exactly one question -- "is now the moment for the
agent to quietly do something on its own, and if so, what?" -- and nothing
else.  It never executes: the Ember governor consumes the plan and drives the
bounded self-run through the delegation engine in ``AgentMode.IDLE``, so user-
initiated turns share none of this path and none of its failure modes.

Everything here is pure arithmetic over timestamps, budgets and graph
entries; there is no I/O, no asyncio and no model call:

* **Idle gate** -- the user must be away long enough *and* no turn may be
  in flight.  A user turn always wins; the governor yields.
* **Budget gate** -- a rolling window caps how many autonomous runs may
  happen per day; quiet hours (the dream's time) are excluded entirely.
* **Usefulness gate (EWMA)** -- the one genuinely learned quantity.  Every
  finished run is scored by whether the user engaged with its result
  (continued / referenced the work within the engagement horizon).  An
  EWMA of those scores drives the admission threshold both ways: runs the
  user ignores raise the bar, runs the user builds on lower it.  This is
  the deliberate counter-thesis to slider-style proactivity: the
  *threshold itself* is what evolves.
* **Duty selection** -- due commitments first (the pure schedule math in
  :func:`encre.memdir.layers.iter_due_commitments`), then measurable memory
  maintenance deficits (buffer pressure, duplicate nodes, stale unconfirmed
  nodes, orphan nodes, or arbitration backlog). Nothing else qualifies: an
  autonomous run without a concrete, machine-checkable duty is noise.

Config: all knobs are hot-read from the shared evolution config
(:func:`encre.memdir.consolidation.load_evolution_config`) with conservative
defaults; ``autonomy_enabled: false`` switches the whole subsystem off.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "AutonomyPlan",
    "Ewma",
    "ProactiveGovernor",
    "RollingBudget",
]

# ---------------------------------------------------------------------------
# Tunables (defaults; hot-read overrides come from the evolution config)
# ---------------------------------------------------------------------------

#: Master switch (config key).  Default on: the duty gates are strict enough
#: that "on" is quiet by construction.
_AUTONOMY_ENABLED_KEY = "autonomy_enabled"
_AUTONOMY_ENABLED_DEFAULT = True

#: Seconds the user must have been inactive before a run may start.
_AUTONOMY_IDLE_AFTER_KEY = "autonomy_idle_after"
_AUTONOMY_IDLE_AFTER_DEFAULT = 1800.0

#: Seconds between heartbeat plan attempts.
_AUTONOMY_TICK_KEY = "autonomy_tick"
_AUTONOMY_TICK_DEFAULT = 600.0

#: Max model turns per autonomous self-run (bounded, always).
_AUTONOMY_MAX_TURNS_KEY = "autonomy_max_turns"
_AUTONOMY_MAX_TURNS_DEFAULT = 8

#: Rolling-window run budget: at most this many autonomous runs per day.
_AUTONOMY_DAILY_BUDGET_KEY = "autonomy_daily_budget"
_AUTONOMY_DAILY_BUDGET_DEFAULT = 6

#: Quiet hours (local clock): the dream consolidates at night; the governor
#: stays silent so the two self-states never compete for the user's attention.
_AUTONOMY_QUIET_START_KEY = "autonomy_quiet_start"
_AUTONOMY_QUIET_START_DEFAULT = 0
_AUTONOMY_QUIET_END_KEY = "autonomy_quiet_end"
_AUTONOMY_QUIET_END_DEFAULT = 7

#: Hours after an autonomous run within which user engagement is credited.
_ENGAGEMENT_HORIZON_SECONDS = 6 * 3600.0

#: Minimum EWMA usefulness score a duty needs before a run is admitted.
_EWMA_FLOOR = 0.05
_EWMA_CEILING = 0.95
_EWMA_ALPHA = 0.3
_EWMA_ADMISSION_MIN = 0.35


# ---------------------------------------------------------------------------
# Math components
# ---------------------------------------------------------------------------


class Ewma:
    """Exponentially weighted moving average with clamped bounds.

    The governor's learned quantity: "how often did the user actually want
    what the autonomy produced?"  Pure state, no I/O.
    """

    __slots__ = ("_alpha", "_ceiling", "_floor", "_seeded", "value")

    def __init__(
        self,
        alpha: float = _EWMA_ALPHA,
        floor: float = _EWMA_FLOOR,
        ceiling: float = _EWMA_CEILING,
    ) -> None:
        self.value = 0.5
        self._alpha = min(1.0, max(0.01, float(alpha)))
        self._floor = float(floor)
        self._ceiling = float(ceiling)
        self._seeded = False

    def update(self, sample: float) -> float:
        """Fold one observation in [0, 1]; returns the new value."""
        sample = min(1.0, max(0.0, float(sample)))
        if not self._seeded:
            self.value = sample
            self._seeded = True
        else:
            self.value = self._alpha * sample + (1.0 - self._alpha) * self.value
        self.value = min(self._ceiling, max(self._floor, self.value))
        return self.value

    def restore(self, value: float) -> None:
        """Seed the average from a persisted value (cross-restart memory)."""
        self.value = min(self._ceiling, max(self._floor, float(value)))
        self._seeded = True

    @property
    def admission(self) -> float:
        """The usefulness score a duty must clear to be admitted."""
        return _EWMA_ADMISSION_MIN


class RollingBudget:
    """Sliding-window count budget (deque of run timestamps, no I/O)."""

    __slots__ = ("_cap", "_stamps", "_window")

    def __init__(self, window_seconds: float, cap: int) -> None:
        self._window = max(1.0, float(window_seconds))
        self._cap = max(0, int(cap))
        self._stamps: deque[float] = deque()

    def _sweep(self, now: float) -> None:
        horizon = now - self._window
        while self._stamps and self._stamps[0] < horizon:
            self._stamps.popleft()

    def allows(self, now: float) -> bool:
        """True when one more run fits inside the window cap."""
        if self._cap <= 0:
            return False
        self._sweep(now)
        return len(self._stamps) < self._cap

    def record(self, now: float) -> None:
        """Charge one run against the budget."""
        self._stamps.append(float(now))

    def spent(self, now: float) -> int:
        """Runs charged inside the current window."""
        self._sweep(now)
        return len(self._stamps)


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AutonomyPlan:
    """One concrete, machine-checkable duty for a bounded self-run.

    Attributes:
        kind: ``"commitment"`` (a due promise to the user) or
            ``"memory_groom"`` (measurable graph-maintenance deficits).
        prompt: The instruction the IDLE self-run receives.
        max_turns: Hard turn ceiling for the run.
        reason: Human-readable justification (audit / snapshot surface).
        key: Dedup key (commitment node id or ``"memory-groom"``) so the same
            duty is not re-planned while already handled.
    """

    kind: str
    prompt: str
    max_turns: int
    reason: str
    key: str
    created_at: float = field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Governor
# ---------------------------------------------------------------------------


def _hot_config() -> dict[str, Any]:
    """Hot-read the shared evolution config (missing -> empty dict)."""
    try:
        from encre.memdir.consolidation import load_evolution_config

        cfg = load_evolution_config()
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        return {}


def _in_quiet_hours(now: float, quiet_start: int, quiet_end: int) -> bool:
    """Local-clock quiet-hours test; equal bounds mean "no quiet hours"."""
    if quiet_start == quiet_end:
        return False
    hour = time.localtime(now).tm_hour
    if quiet_start < quiet_end:
        return quiet_start <= hour < quiet_end
    # Wraps midnight (e.g. 23 -> 7).
    return hour >= quiet_start or hour < quiet_end


class ProactiveGovernor:
    """Decides *whether* and *what* to self-run; never runs anything itself.

    One instance per process, owned by the shared
    :class:`~encre.improve.evolution.engine.SelfEvolutionEngine` -- budgets,
    idle tracking and the usefulness EWMA are process-wide state, shared by
    every loop's heartbeat so two sessions can never double-run.
    """

    def __init__(self) -> None:
        self._last_activity = time.time()
        self._in_flight = False
        self._last_plan_key: str = ""
        self._last_plan_at = 0.0
        self._usefulness = Ewma()
        self._budget = RollingBudget(
            window_seconds=86400.0,
            cap=_AUTONOMY_DAILY_BUDGET_DEFAULT,
        )
        #: (run_key, finished_at) pairs awaiting the engagement verdict.
        self._pending_outcomes: deque[tuple[str, float]] = deque()
        self._load_state()

    # -- state persistence (the learned threshold survives restarts) -------

    @staticmethod
    def _state_path() -> Any:
        """Path of the governor's persisted state (ciphertext at rest)."""
        from encre.paths import get_data_dir

        return get_data_dir() / "memory" / "evolution" / "proactive_state.json"

    def _load_state(self) -> None:
        """Restore the learned usefulness score from the last process."""
        try:
            from encre.storage.io import read_json

            state = read_json(self._state_path(), default=None)
            if isinstance(state, dict):
                value = float(state.get("usefulness", 0.5))
                self._usefulness.restore(value)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    def _save_state(self) -> None:
        """Persist the learned usefulness score (best-effort, never raises)."""
        try:
            from encre.storage.io import write_json

            write_json(
                self._state_path(),
                {
                    "usefulness": round(self._usefulness.value, 6),
                    "ts": time.time(),
                },
            )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    # -- activity feed (loop-side, additive, never blocking) ---------------

    def note_activity(self, now: float | None = None) -> None:
        """Record user-side activity (a turn ended); resets the idle clock."""
        self._last_activity = float(now if now is not None else time.time())
        # A user turn is also the engagement signal: any autonomous result the
        # user came back to within the horizon counts as useful.
        self._settle_outcomes(self._last_activity, engaged=True)

    def user_idle(self, now: float | None = None) -> bool:
        """True when the user has been inactive past the idle threshold.

        The same idle clock and the same ``autonomy_idle_after`` config the
        planner uses -- one definition of "the user is away", never two.
        This is the idle signal the nightly consolidator's idle-drive trigger
        consumes: the dream may run whenever the machine is genuinely free,
        not only at its nightly hour.
        """
        ts = float(now if now is not None else time.time())
        try:
            idle_after = max(
                60.0,
                float(_hot_config().get(_AUTONOMY_IDLE_AFTER_KEY, _AUTONOMY_IDLE_AFTER_DEFAULT)),
            )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            idle_after = float(_AUTONOMY_IDLE_AFTER_DEFAULT)
        return (ts - self._last_activity) >= idle_after

    # -- planning -----------------------------------------------------------

    def plan(
        self,
        entries: list[Any],
        *,
        turn_in_flight: bool = False,
        memory_groom: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> AutonomyPlan | None:
        """Return the next duty to self-run, or ``None``.

        Args:
            entries: Candidate memory entries (fed to
                :func:`~encre.memdir.layers.iter_due_commitments`).
            turn_in_flight: True while a user turn is running -- always
                yields.
            memory_groom: Precomputed, explainable graph-maintenance deficits.
            now: Override timestamp (tests/snapshots); defaults to clock.

        Returns:
            An :class:`AutonomyPlan` or ``None``.
        """
        ts = float(now if now is not None else time.time())
        cfg = _hot_config()
        if not bool(cfg.get(_AUTONOMY_ENABLED_KEY, _AUTONOMY_ENABLED_DEFAULT)):
            return None
        if turn_in_flight or self._in_flight:
            return None
        idle_after = max(
            60.0,
            float(cfg.get(_AUTONOMY_IDLE_AFTER_KEY, _AUTONOMY_IDLE_AFTER_DEFAULT)),
        )
        if ts - self._last_activity < idle_after:
            return None
        quiet_start = int(cfg.get(_AUTONOMY_QUIET_START_KEY, _AUTONOMY_QUIET_START_DEFAULT))
        quiet_end = int(cfg.get(_AUTONOMY_QUIET_END_KEY, _AUTONOMY_QUIET_END_DEFAULT))
        if _in_quiet_hours(ts, quiet_start, quiet_end):
            return None
        # Budget cap is hot-read too (same-window semantics, new cap only).
        self._budget._cap = max(
            0,
            int(cfg.get(_AUTONOMY_DAILY_BUDGET_KEY, _AUTONOMY_DAILY_BUDGET_DEFAULT)),
        )
        if not self._budget.allows(ts):
            return None
        # Same duty twice in a row within the cooldown is a bug, not zeal.
        if self._last_plan_key and ts - self._last_plan_at < idle_after:
            return None

        plan = self._select_duty(cfg, entries, ts, memory_groom)
        if plan is None:
            return None
        self._in_flight = True
        self._budget.record(ts)
        self._last_plan_key = plan.key
        self._last_plan_at = ts
        return plan

    def _select_duty(
        self,
        cfg: dict[str, Any],
        entries: list[Any],
        ts: float,
        memory_groom: dict[str, Any] | None = None,
    ) -> AutonomyPlan | None:
        """Pick the highest-priority qualifying duty (pure selection).

        Admission rules: a due *commitment* is owed work and bypasses the
        usefulness gate; discretionary *memory grooming* must clear the
        learned usefulness threshold.
        """
        # 1) Due commitments -- promises to the user outrank everything.
        try:
            from encre.memdir.layers import iter_due_commitments

            due, _expired = iter_due_commitments(entries, ts)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            due = []
        for entry, _stage in due:
            plan = self._commitment_plan(cfg, entry)
            if plan is not None:
                return plan
        # 2) Measurable memory deficits -- one maintenance duty, not a second
        #    scheduler or a parallel curation path.
        groom = memory_groom or {}
        if not bool(groom.get("qualifies")):
            return None
        if self._usefulness.value < self._usefulness.admission:
            logger.debug(
                "[proactive] memory groom withheld: usefulness %.3f < %.3f",
                self._usefulness.value,
                self._usefulness.admission,
            )
            return None
        reasons = [str(reason) for reason in groom.get("reasons", []) if str(reason)]
        reason = "; ".join(reasons) or "memory maintenance deficit"
        deficits = ", ".join(
            f"{key}={int(groom.get(key, 0) or 0)}"
            for key in (
                "buffer",
                "duplicates",
                "stale_unconfirmed",
                "orphans",
                "conflicts",
                "arbitration_pending",
            )
        )
        return AutonomyPlan(
            kind="memory_groom",
            prompt=(
                "Idle-time memory maintenance. Measured deficits: "
                f"{deficits}. Review the affected memory nodes and report only "
                "verified findings. Do not create, rewrite, promote, link, or "
                "delete memories yourself; the shared maintenance and arbitration "
                "paths apply changes without raising confidence."
            ),
            max_turns=self._run_turns(cfg),
            reason=reason,
            key="memory-groom",
        )

    def _commitment_plan(self, cfg: dict[str, Any], entry: Any) -> AutonomyPlan | None:
        """Build the self-run for one due commitment (content-shaped)."""
        content = " ".join(str(getattr(entry, "content", "") or "").split())
        if not content:
            return None
        meta = getattr(entry, "metadata", {}) or {}
        parts = [
            "Idle-time commitment duty: while the user is away, quietly work "
            "on the standing commitment below. Keep the run short, leave a "
            "durable written result, and do not send anything to the user.",
            f"Commitment: {content[:400]}",
        ]
        deadline = meta.get("deadline_ts")
        if deadline:
            parts.append(f"Deadline (epoch): {deadline}")
        return AutonomyPlan(
            kind="commitment",
            prompt="\n".join(parts),
            max_turns=self._run_turns(cfg),
            reason=f"commitment due: {getattr(entry, 'id', '?')}",
            key=str(getattr(entry, "id", "") or content[:64]),
        )

    def _run_turns(self, cfg: dict[str, Any]) -> int:
        """Turn ceiling per run from config (bounded below by 1)."""
        return max(1, int(cfg.get(_AUTONOMY_MAX_TURNS_KEY, _AUTONOMY_MAX_TURNS_DEFAULT)))

    # -- outcomes -----------------------------------------------------------

    def begin_run(self) -> None:
        """Mark a run as started (idempotent; :meth:`plan` sets it too)."""
        self._in_flight = True

    def finish_run(self, plan: AutonomyPlan | None) -> None:
        """Close a run and open the engagement window for its verdict.

        Args:
            plan: The plan that was executed (``None`` cleans up a stray
                in-flight flag without opening a verdict window).
        """
        self._in_flight = False
        if plan is None:
            return
        self._pending_outcomes.append((plan.key, time.time()))
        # Cap the verdict queue: old unscored runs decay to "ignored".
        while len(self._pending_outcomes) > 32:
            stale_key, _at = self._pending_outcomes.popleft()
            self._usefulness.update(0.0)
            self._save_state()
            logger.debug("[proactive] stale verdict decayed: %s", stale_key)

    def _settle_outcomes(self, now: float, *, engaged: bool) -> None:
        """Score finished runs against the engagement horizon.

        A user turn arriving within the horizon credits every still-open
        verdict as *engaged* (the user came back to the work); verdicts that
        age past the horizon are scored as ignored.
        """
        remaining: deque[tuple[str, float]] = deque()
        changed = False
        while self._pending_outcomes:
            _key, finished_at = self._pending_outcomes.popleft()
            if engaged or now - finished_at >= _ENGAGEMENT_HORIZON_SECONDS:
                self._usefulness.update(1.0 if engaged else 0.0)
                changed = True
            else:
                remaining.append((_key, finished_at))
        self._pending_outcomes = remaining
        if changed:
            self._save_state()

    def heartbeat_maintenance(self) -> None:
        """Expire verdicts whose horizon passed with no user turn (ignored)."""
        self._settle_outcomes(time.time(), engaged=False)

    # -- surface ------------------------------------------------------------

    @property
    def tick_seconds(self) -> float:
        """Heartbeat cadence (hot-read)."""
        cfg = _hot_config()
        return min(
            3600.0,
            max(30.0, float(cfg.get(_AUTONOMY_TICK_KEY, _AUTONOMY_TICK_DEFAULT))),
        )

    def snapshot(self) -> dict[str, Any]:
        """Diagnostics surface (desktop settings / admin)."""
        ts = time.time()
        cfg = _hot_config()
        return {
            "enabled": bool(cfg.get(_AUTONOMY_ENABLED_KEY, _AUTONOMY_ENABLED_DEFAULT)),
            "idle_for": max(0.0, ts - self._last_activity),
            "in_flight": self._in_flight,
            "budget_spent_today": self._budget.spent(ts),
            "budget_cap": max(
                0,
                int(cfg.get(_AUTONOMY_DAILY_BUDGET_KEY, _AUTONOMY_DAILY_BUDGET_DEFAULT)),
            ),
            "usefulness": round(self._usefulness.value, 4),
            "pending_verdicts": len(self._pending_outcomes),
        }
