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

from __future__ import annotations

__doc__ = """The proactive governor: diurnal-autonomy decisions as pure math.

The governor answers exactly one question -- "is now the moment for the
agent to quietly do something on its own, and if so, what?" -- and nothing
else.  It never executes: the background driver consumes the plan and drives the
bounded self-run through the delegation engine in ``AgentMode.IDLE``, so user-
initiated turns share none of this path and none of its failure modes.

Everything here is pure arithmetic over timestamps, budgets and graph
entries; there is no I/O, no asyncio and no model call:

* **Always-on work gate** -- a self-run is work, not a notification: it is
  bounded by its own in-flight flag, the duty cadence and (for duties other
  than the read-only goal/session watch) the daily budget, and is deliberately
  NOT blocked by user conversation activity.  The user's presence clock
  (``_last_activity`` / :meth:`user_idle`) answers a different question --
  whether idle-only maintenance may run -- and never gates planning or speech.
* **Budget gate** -- a rolling window caps how many discretionary/heavy
  autonomous runs may happen per day; the read-only goal/session watch is
  paced by its own interval instead.  Quiet hours are not a work gate either;
  unrequested speech is silenced by the Firmiana report gate instead.
* **Usefulness gate (EWMA)** -- the one genuinely learned quantity.  Every
  finished run is scored by whether the user engaged with its result
  (continued / referenced the work within the engagement horizon).  An
  EWMA of those scores drives the admission threshold both ways: runs the
  user ignores raise the bar, runs the user builds on lower it.  This is
  the deliberate counter-thesis to slider-style proactivity: the
  *threshold itself* is what evolves.
* **Duty selection** -- due commitments first (the pure schedule math in
  :func:`encre.memdir.layers.iter_due_commitments`), then a host-supplied
  goal/session watch duty when work is active, then a model-driven memory
  review prompted by measured signals, then a rate-limited self-directed
  window.  Owed duties bypass the usefulness threshold.
* **Goal watch** -- a host registers ``evolution.watch_due`` on the host-hook
  contract; when it reports active goals or running work, a bounded watch
  plan is selected on its own interval (``autonomy_watch_interval``) without
  waiting for the user to stop working.

Config: all knobs are hot-read from the shared evolution config
(:func:`encre.memdir.consolidation.load_evolution_config`) with conservative
defaults; ``autonomy_enabled: false`` switches the whole subsystem off.
"""


import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger
from encre.time_format import local_hour, resolve_timezone, to_configured_datetime

logger = get_logger(__name__)

__all__ = [
    "AutonomyPlan",
    "Ewma",
    "ProactiveGovernor",
    "RollingBudget",
]


def _self_run_brief() -> str:
    """Host-supplied brief prepended to an unattended self-run plan.

    The base names no persona: the host layer registers an
    ``evolution.self_run_brief`` provider on ``encre.contracts.host_hooks``.
    No provider -> an empty brief (the plan prompt is unchanged).
    """
    from encre.contracts.host_hooks import call_host_hook

    return str(call_host_hook("evolution.self_run_brief", default="") or "")


# ---------------------------------------------------------------------------
# Tunables (defaults; hot-read overrides come from the evolution config)
# ---------------------------------------------------------------------------

#: Master switch (config key).  Default on: the duty gates are strict enough
#: that "on" is quiet by construction.
_AUTONOMY_ENABLED_KEY = "autonomy_enabled"
_AUTONOMY_ENABLED_DEFAULT = True

#: Presence idle threshold (used by proactive speech/consolidation and the
#: same-duty cooldown); background work itself no longer waits for user idleness.
_AUTONOMY_IDLE_AFTER_KEY = "autonomy_idle_after"
_AUTONOMY_IDLE_AFTER_DEFAULT = 1800.0

#: Minimum seconds between two goal-watch duties.
_AUTONOMY_WATCH_INTERVAL_KEY = "autonomy_watch_interval"
_AUTONOMY_WATCH_INTERVAL_DEFAULT = 1800.0

#: Seconds between heartbeat plan attempts.
_AUTONOMY_TICK_KEY = "autonomy_tick"
_AUTONOMY_TICK_DEFAULT = 600.0

#: Max model turns per autonomous self-run (bounded, always).
_AUTONOMY_MAX_TURNS_KEY = "autonomy_max_turns"
_AUTONOMY_MAX_TURNS_DEFAULT = 8

#: Rolling-window run budget: at most this many autonomous runs per day.
_AUTONOMY_DAILY_BUDGET_KEY = "autonomy_daily_budget"
_AUTONOMY_DAILY_BUDGET_DEFAULT = 6

#: Quiet hours (local clock): the consolidation consolidates at night; the governor
#: stays silent so the two self-states never compete for the user's attention.
_AUTONOMY_QUIET_START_KEY = "autonomy_quiet_start"
_AUTONOMY_QUIET_START_DEFAULT = 0
_AUTONOMY_QUIET_END_KEY = "autonomy_quiet_end"
_AUTONOMY_QUIET_END_DEFAULT = 7

#: Self-directed duty (the agent's own initiative): switch, and the minimum
#: seconds between two self-directed runs so the agent can act on its own
#: without turning into a compulsion.
_AUTONOMY_SELF_DIRECTED_KEY = "autonomy_self_directed"
_AUTONOMY_SELF_DIRECTED_DEFAULT = True
_AUTONOMY_SELF_DIRECTED_INTERVAL_KEY = "autonomy_self_directed_interval"
_AUTONOMY_SELF_DIRECTED_INTERVAL_DEFAULT = 6 * 3600.0

#: Hours after an autonomous run within which user engagement is credited.
_ENGAGEMENT_HORIZON_SECONDS = 6 * 3600.0

#: Minimum EWMA usefulness score a duty needs before a run is admitted.
_EWMA_FLOOR = 0.05
_EWMA_CEILING = 0.95
_EWMA_ALPHA = 0.3
_EWMA_ADMISSION_MIN = 0.35
#: Neutral prior the usefulness score starts from and drifts back to.
_EWMA_PRIOR = 0.5
#: Half-life of evidence: without fresh verdicts the score relaxes toward the
#: prior, so one ignored run can never lock discretionary autonomy forever.
_EWMA_MEMORY_HALF_LIFE_SECONDS = 24 * 3600.0


# ---------------------------------------------------------------------------
# Math components
# ---------------------------------------------------------------------------


class Ewma:
    """Exponentially weighted moving average with clamped bounds.

    The governor's learned quantity: "how often did the user actually want
    what the autonomy produced?"  Pure state, no I/O.  The average starts from
    the neutral prior (0.5) and blends every sample with weight ``alpha``; a
    single verdict moves it by at most ``alpha * 0.5`` instead of snapping to
    the raw sample.
    """

    __slots__ = ("_alpha", "_ceiling", "_floor", "value")

    def __init__(
        self,
        alpha: float = _EWMA_ALPHA,
        floor: float = _EWMA_FLOOR,
        ceiling: float = _EWMA_CEILING,
        prior: float = _EWMA_PRIOR,
    ) -> None:
        self._alpha = min(1.0, max(0.01, float(alpha)))
        self._floor = float(floor)
        self._ceiling = float(ceiling)
        self.value = min(self._ceiling, max(self._floor, float(prior)))

    def update(self, sample: float) -> float:
        """Fold one observation in [0, 1]; returns the new value."""
        sample = min(1.0, max(0.0, float(sample)))
        self.value = self._alpha * sample + (1.0 - self._alpha) * self.value
        self.value = min(self._ceiling, max(self._floor, self.value))
        return self.value

    def restore(self, value: float) -> None:
        """Seed the average from a persisted value (cross-restart memory)."""
        self.value = min(self._ceiling, max(self._floor, float(value)))

    def relax(self, toward: float, factor: float) -> float:
        """Pull the average toward *toward* by *factor* in [0, 1] (evidence decay)."""
        factor = min(1.0, max(0.0, float(factor)))
        self.value = self.value + (float(toward) - self.value) * (1.0 - factor)
        self.value = min(self._ceiling, max(self._floor, self.value))
        return self.value

    @property
    def admission(self) -> float:
        """The usefulness score a duty must clear to be admitted."""
        return _EWMA_ADMISSION_MIN


class RollingBudget:
    """Sliding-window count budget (deque of run timestamps, no I/O).

    By default the window is a rolling ``window_seconds``; pass
    ``calendar_day=True`` to reset at local midnight instead, so a "today"
    counter always matches the local calendar day.
    """

    __slots__ = ("_calendar_day", "_cap", "_stamps", "_window")

    def __init__(
        self,
        window_seconds: float,
        cap: int,
        *,
        calendar_day: bool = False,
    ) -> None:
        self._window = max(1.0, float(window_seconds))
        self._cap = max(0, int(cap))
        self._calendar_day = bool(calendar_day)
        self._stamps: deque[float] = deque()

    def _horizon(self, now: float) -> float:
        if self._calendar_day:
            zone = resolve_timezone()
            lt = to_configured_datetime(now, zone)
            return lt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        return now - self._window

    def _sweep(self, now: float) -> None:
        horizon = self._horizon(now)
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

    def stamps(self) -> list[float]:
        """Snapshot of the charged run timestamps (for persistence)."""
        return list(self._stamps)

    def restore(self, stamps: Any) -> None:
        """Restore persisted timestamps (invalid items are ignored)."""
        values: list[float] = []
        if isinstance(stamps, (list, tuple)):
            for item in stamps:
                if isinstance(item, (int, float)):
                    values.append(float(item))
        self._stamps = deque(sorted(values))


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AutonomyPlan:
    """One concrete, machine-checkable duty for a bounded self-run.

    Attributes:
        kind: ``"commitment"`` (a due promise to the user),
            ``"memory_groom"`` (a model-driven memory review prompted by
            measured signals), or ``"self_directed"`` (the agent's own
            initiative when no owed duty is due).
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
    hour = local_hour(now)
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
        #: Clock reading of the last usefulness update (evidence decay anchor).
        self._usefulness_at = time.time()
        self._budget = RollingBudget(
            window_seconds=86400.0,
            cap=_AUTONOMY_DAILY_BUDGET_DEFAULT,
            calendar_day=True,
        )
        #: (run_key, finished_at) pairs awaiting the engagement verdict.
        self._pending_outcomes: deque[tuple[str, float]] = deque()
        #: Timestamp of the last self-directed plan (cooldown between runs).
        self._last_self_directed_at = 0.0
        #: Timestamp of the last goal/session watch plan (cooldown between checks).
        self._last_watch_at = 0.0
        #: Sequence number of the newest host watch event already consumed by a watch plan.
        self._last_watch_event_seq = 0
        self._load_state()

    # -- state persistence (the learned threshold survives restarts) -------

    @staticmethod
    def _state_path() -> Any:
        """Logical key of the governor's persisted state (ciphertext at rest)."""
        from encre.storage.keys import storage_key

        return storage_key("memory", "evolution", "proactive_state.json")

    def _load_state(self) -> None:
        """Restore the learned usefulness score from the last process."""
        try:
            from encre.storage.io import read_json

            state = read_json(self._state_path(), default=None)
            if isinstance(state, dict):
                value = float(state.get("usefulness", _EWMA_PRIOR))
                self._usefulness.restore(value)
                self._usefulness_at = float(
                    state.get("usefulness_at", self._usefulness_at) or self._usefulness_at
                )
                self._budget.restore(state.get("budget_stamps", []))
                self._last_self_directed_at = float(state.get("last_self_directed_at", 0.0) or 0.0)
                self._last_watch_at = float(state.get("last_watch_at", 0.0) or 0.0)
                self._last_watch_event_seq = max(0, int(state.get("last_watch_event_seq", 0) or 0))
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
                    "usefulness_at": self._usefulness_at,
                    "budget_stamps": [round(stamp, 3) for stamp in self._budget.stamps()],
                    "last_self_directed_at": self._last_self_directed_at,
                    "last_watch_at": self._last_watch_at,
                    "last_watch_event_seq": self._last_watch_event_seq,
                    "ts": time.time(),
                },
            )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    def _relax_usefulness(self, ts: float) -> None:
        """Decay stale verdicts toward the neutral prior (bounded recovery).

        The admission gate blocks both discretionary duties while the score
        is low, which would otherwise starve the governor of any new verdict
        forever (permanent lockout after one ignored run).  Evidence
        therefore has a half-life: with no fresh verdicts the score relaxes
        back toward the prior, which re-opens exactly one probe run.
        """
        dt = ts - self._usefulness_at
        if dt <= 0:
            return
        factor = 0.5 ** (dt / _EWMA_MEMORY_HALF_LIFE_SECONDS)
        before = self._usefulness.value
        self._usefulness.relax(_EWMA_PRIOR, factor)
        self._usefulness_at = ts
        if abs(self._usefulness.value - before) > 1e-9:
            self._save_state()

    # -- activity feed (loop-side, additive, never blocking) ---------------

    def note_activity(self, now: float | None = None) -> None:
        """Record user-side activity (a turn ended); resets the idle clock."""
        self._last_activity = float(now if now is not None else time.time())
        # A user turn is also the engagement signal: any autonomous result the
        # user came back to within the horizon counts as useful.
        self._settle_outcomes(self._last_activity, engaged=True)

    def user_idle(self, now: float | None = None) -> bool:
        """True when the user has been inactive past the idle threshold.

        Presence signal only: the consolidator's idle-drive trigger consumes
        it, and callers may use it for presence-aware decisions.  Background
        self-runs and proactive reports do NOT wait on this clock -- a
        continuously active user must never starve the 24/7 agent.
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
        memory_groom: dict[str, Any] | None = None,
        watch_due: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> AutonomyPlan | None:
        """Return the next duty to self-run, or ``None``.

        Args:
            entries: Candidate memory entries (fed to
                :func:`~encre.memdir.layers.iter_due_commitments`).
            memory_groom: Precomputed, explainable graph-maintenance deficits.
            watch_due: Host-supplied answer to ``evolution.watch_due`` when
                active goals or running agent work need a read-only progress
                check.
            now: Override timestamp (tests/snapshots); defaults to clock.

        Returns:
            An :class:`AutonomyPlan` or ``None``.

        Background work is independent of user conversation activity: the
        self-run yields only to its own in-flight flag and the shared autonomy
        switch.  The shared daily budget caps discretionary/heavy duties; the
        read-only goal/session watch is owed observation paced by its own
        ``autonomy_watch_interval`` and does not consume that budget.  Whether
        an unrequested message may be spoken is a separate decision owned by
        the proactive report gate.
        """
        ts = float(now if now is not None else time.time())
        self._relax_usefulness(ts)
        cfg = _hot_config()
        if not bool(cfg.get(_AUTONOMY_ENABLED_KEY, _AUTONOMY_ENABLED_DEFAULT)):
            return None
        if self._in_flight:
            return None
        # Budget cap is hot-read too (same-window semantics, new cap only).
        self._budget._cap = max(
            0,
            int(cfg.get(_AUTONOMY_DAILY_BUDGET_KEY, _AUTONOMY_DAILY_BUDGET_DEFAULT)),
        )
        if self._budget._cap <= 0:
            # An explicit zero cap is the operator's kill switch for ALL
            # autonomous work, including the read-only watch duty.
            return None

        plan = self._select_duty(cfg, entries, ts, memory_groom, watch_due=watch_due)
        if plan is None:
            return None
        watch_duty = plan.kind == "goal_watch"
        if not watch_duty and not self._budget.allows(ts):
            return None
        idle_after = max(
            60.0,
            float(cfg.get(_AUTONOMY_IDLE_AFTER_KEY, _AUTONOMY_IDLE_AFTER_DEFAULT)),
        )
        # The same duty twice inside the cooldown is a bug, not zeal; a
        # different duty (e.g. a newly due commitment) is not throttled by it.
        # The watch duty has its own interval check in ``_select_duty``.
        if (
            not watch_duty
            and plan.key == self._last_plan_key
            and ts - self._last_plan_at < idle_after
        ):
            return None
        self._in_flight = True
        if not watch_duty:
            self._budget.record(ts)
        self._last_plan_key = plan.key
        self._last_plan_at = ts
        if plan.kind == "self_directed":
            self._last_self_directed_at = ts
        elif plan.kind == "goal_watch":
            self._last_watch_at = ts
            try:
                watch_seq = max(
                    0,
                    int((watch_due or {}).get("event_seq") or 0)
                    if isinstance(watch_due, dict)
                    else 0,
                )
            except (TypeError, ValueError):
                watch_seq = 0
            if watch_seq > self._last_watch_event_seq:
                self._last_watch_event_seq = watch_seq
        self._save_state()
        return plan

    def _select_duty(
        self,
        cfg: dict[str, Any],
        entries: list[Any],
        ts: float,
        memory_groom: dict[str, Any] | None = None,
        *,
        watch_due: dict[str, Any] | None = None,
    ) -> AutonomyPlan | None:
        """Pick the highest-priority qualifying duty (pure selection).

        Admission rules: a due *commitment* is owed work and bypasses the
        usefulness gate; a host-reported watch duty is owed work on its own
        cadence; discretionary *memory grooming* and *self-directed* work must
        clear the learned usefulness threshold.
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
        # 2) Goal/session watch -- the host reports active goals or running
        #    agent work; check them read-only on the watch cadence, or at once
        #    when the host reports a fresh session event sequence.
        if isinstance(watch_due, dict) and bool(watch_due.get("due")):
            try:
                watch_interval = max(
                    60.0,
                    float(
                        cfg.get(
                            _AUTONOMY_WATCH_INTERVAL_KEY,
                            _AUTONOMY_WATCH_INTERVAL_DEFAULT,
                        )
                    ),
                )
            except (TypeError, ValueError):
                watch_interval = float(_AUTONOMY_WATCH_INTERVAL_DEFAULT)
            try:
                event_seq = max(0, int(watch_due.get("event_seq") or 0))
            except (TypeError, ValueError):
                event_seq = 0
            urgent = event_seq > self._last_watch_event_seq
            if urgent or ts - self._last_watch_at >= watch_interval:
                return self.watch_plan(cfg, watch_due)
        # 3) Measured memory signals -- a hint for one model-driven review.
        groom = memory_groom or {}
        if bool(groom.get("qualifies")):
            if self._usefulness.value < self._usefulness.admission:
                logger.debug(
                    "memory review withheld: usefulness %.3f < %.3f",
                    self._usefulness.value,
                    self._usefulness.admission,
                )
            else:
                return self.memory_review_plan(cfg, groom)
        # 3) Self-directed work -- the agent's own initiative.  Only when
        #    no owed duty is pending, inside its own cooldown, and only for an
        #    agent whose past self-runs the user actually engaged with.
        if not bool(cfg.get(_AUTONOMY_SELF_DIRECTED_KEY, _AUTONOMY_SELF_DIRECTED_DEFAULT)):
            return None
        if self._usefulness.value < self._usefulness.admission:
            return None
        try:
            interval = max(
                60.0,
                float(
                    cfg.get(
                        _AUTONOMY_SELF_DIRECTED_INTERVAL_KEY,
                        _AUTONOMY_SELF_DIRECTED_INTERVAL_DEFAULT,
                    )
                ),
            )
        except (TypeError, ValueError):
            interval = float(_AUTONOMY_SELF_DIRECTED_INTERVAL_DEFAULT)
        if ts - self._last_self_directed_at < interval:
            return None
        return self.self_directed_plan(cfg)

    def watch_plan(
        self,
        cfg: dict[str, Any],
        watch_due: dict[str, Any] | None = None,
        *,
        reason: str = "",
        key: str = "goal-watch",
    ) -> AutonomyPlan:
        """Build one read-only goal/session watch plan.

        The host reports through ``evolution.watch_due`` that active goals or
        running agent work exist; the model then inspects the brief it is
        given and decides what, if anything, is worth noting.  Observation is
        read-only with respect to other sessions; any user-facing message
        still passes the proactive report gate.
        """
        from encre.prompts.loader import PromptLoader

        body = PromptLoader().load("self_run_watch", category="evolution")
        info = watch_due if isinstance(watch_due, dict) else {}
        plan_reason = reason or str(info.get("reason") or "") or "active goal progress check"
        return AutonomyPlan(
            kind="goal_watch",
            prompt=f"{_self_run_brief()}\n{body}",
            max_turns=self._run_turns(cfg),
            reason=plan_reason,
            key=key,
        )

    def self_directed_plan(
        self,
        cfg: dict[str, Any],
        *,
        reason: str = "",
        key: str = "self-directed",
    ) -> AutonomyPlan:
        """Build one open-ended self-directed plan (the agent's own initiative).

        Nothing is owed and no deficit fired: the window belongs to the agent.
        It decides whether and what is useful -- study authorized context, tidy
        notes or memory, sharpen a skill, prepare something the user is likely
        to need, or initiate one concise conversation -- within its grants and
        turn budget.  The prompt makes "do nothing" an explicit, acceptable
        outcome so the agent never invents work to fill the window.
        """
        from encre.prompts.loader import PromptLoader

        body = PromptLoader().load("self_run_explore", category="evolution")
        return AutonomyPlan(
            kind="self_directed",
            prompt=f"{_self_run_brief()}\n{body}",
            max_turns=self._run_turns(cfg),
            reason=reason or "self-directed work window",
            key=key,
        )

    def memory_review_plan(
        self,
        cfg: dict[str, Any],
        memory_groom: dict[str, Any] | None = None,
        *,
        reason: str = "",
        key: str = "memory-groom",
    ) -> AutonomyPlan:
        """Build one model-driven memory review plan (never a fixed pipeline).

        The measured deficits are handed to the model as optional signals.
        Whether anything needs doing, and what to do, is the model's call
        through the ``memory_*`` tools; the store still applies its own
        write-time math (confidence, decay, dedup, arbitration).
        """
        from encre.prompts.loader import PromptLoader

        groom = memory_groom or {}
        reasons = [str(item) for item in groom.get("reasons", []) if str(item)]
        plan_reason = reason or "; ".join(reasons) or "memory review requested"
        deficits = ", ".join(
            f"{field}={int(groom.get(field, 0) or 0)}"
            for field in (
                "buffer",
                "duplicates",
                "stale_unconfirmed",
                "orphans",
                "conflicts",
                "arbitration_pending",
                "fade_candidates",
            )
        )
        fade_lines: list[str] = []
        for item in list(groom.get("fade_details") or [])[:10]:
            if not isinstance(item, dict):
                continue
            fade_lines.append(
                f"- {item.get('id', '?')} [{item.get('type', '?')}] "
                f"score={item.get('decay_score', 0)} age={item.get('age_days', 0)}d "
                f"half_life={item.get('half_life_days', 0)}d "
                f"importance={item.get('importance', 0)} "
                f"durable={bool(item.get('durable'))} "
                f"protected={bool(item.get('protected'))} :: "
                f"{str(item.get('content') or '')[:80]}"
            )
        fade_hint = "\n".join(fade_lines) or "none"
        body = PromptLoader().load_with_context(
            "self_run_memory",
            category="evolution",
            deficits=deficits,
            fade_candidates=fade_hint,
        )
        return AutonomyPlan(
            kind="memory_groom",
            prompt=f"{_self_run_brief()}\n{body}",
            max_turns=self._run_turns(cfg),
            reason=plan_reason,
            key=key,
        )

    def _commitment_plan(self, cfg: dict[str, Any], entry: Any) -> AutonomyPlan | None:
        """Build the self-run for one due commitment (content-shaped)."""
        content = " ".join(str(getattr(entry, "content", "") or "").split())
        if not content:
            return None
        from encre.prompts.loader import PromptLoader

        meta = getattr(entry, "metadata", {}) or {}
        deadline = meta.get("deadline_ts")
        deadline_line = f"\nDeadline (epoch): {deadline}" if deadline else ""
        body = PromptLoader().load_with_context(
            "self_run_commitment",
            category="evolution",
            content=content[:400],
            deadline_line=deadline_line,
        )
        return AutonomyPlan(
            kind="commitment",
            prompt=f"{_self_run_brief()}\n{body}",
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
            self._usefulness_at = time.time()
            self._save_state()
            logger.debug("stale verdict decayed: %s", stale_key)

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
            self._usefulness_at = now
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
            "last_self_directed_at": self._last_self_directed_at,
            "last_watch_at": self._last_watch_at,
            "last_watch_event_seq": self._last_watch_event_seq,
        }
