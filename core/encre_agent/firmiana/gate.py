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

__doc__ = """The Firmiana restraint gate: "may this proactive message go out *now*?"

Firmiana is the agent's own voice on the ``firmiana-main`` surface -- it speaks when a
background/self-run task reaches a milestone worth reporting, not on a timer
and not to fill silence.  This gate is the single restraint point every Firmiana
message passes before it is pushed, so "the agent felt like talking" can
never degenerate into noise.

It is deliberately **separate** from
:class:`~encre.improve.evolution.proactive.ProactiveGovernor`: the governor
answers "should the agent *self-run* right now, and on what duty?", while
this gate answers "may one already-produced *report* be spoken?".  The two
never share mutable planning state -- the autonomy self-run depends on the
governor's plan/budget and must not be perturbed by Firmiana.  What Firmiana *does*
reuse is the governor's **primitives** and the same shared evolution config,
so the restraint math stays one vocabulary:

* ``RollingBudget`` -- the sliding daily-cap counter (reused unchanged).
* ``_in_quiet_hours`` -- the local-clock quiet-hours test (reused unchanged).
* :func:`encre.memdir.consolidation.load_evolution_config` -- the shared
  config the gate hot-reads; reports follow the same autonomy switch and
  daily budget as the rest of Firmiana's background work, with the quiet
  window applied to speech only (background work is always-on).

Config (hot-read, conservative defaults; all optional)::

    autonomy_enabled: true          # shared master switch
    autonomy_quiet_start: 0         # local hour Firmiana goes silent (exclusive start)
    autonomy_quiet_end: 7           # local hour Firmiana may speak again
    autonomy_daily_budget: 6        # shared daily cap (autonomy runs and messages)

The minimum gap between two Firmiana messages is an internal restraint
constant (15 minutes); it is not a user-facing knob.

Class-dependent restraint is gone: every report this gate protects is an
*unrequested* observation (``uncertainty_check``, ``memory_followup``), so all
of them pass the same restraint checks.  There is deliberately no "user must
be idle" gate: Firmiana is a 24/7 personal agent, and a user who keeps working
or chatting for hours must not silence it forever.  Continuous use is
absorbed by the min-gap floor, the daily budget and quiet hours; a result the
user is actively waiting on is still a normal conversation reply, not a
proactive report.
"""


import time

from encre.improve.evolution.proactive import (
    RollingBudget,
    _hot_config,
    _in_quiet_hours,
)
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["ProactiveReportGate"]

# ---------------------------------------------------------------------------
# Tunables (defaults; hot-read overrides come from the shared evolution config)
# ---------------------------------------------------------------------------

#: Shared master switch (config key).  Default on: the gate below is quiet by
#: construction (quiet hours + budget + min-gap), so "on" is restrained.
_REPORT_ENABLED_KEY = "autonomy_enabled"
_REPORT_ENABLED_DEFAULT = True

#: Shared quiet window (local clock) with autonomy runs and consolidation consolidation.
_REPORT_QUIET_START_KEY = "autonomy_quiet_start"
_REPORT_QUIET_START_DEFAULT = 0
_REPORT_QUIET_END_KEY = "autonomy_quiet_end"
_REPORT_QUIET_END_DEFAULT = 7

#: Shared daily budget setting: reports cap at the same daily value as runs.
_REPORT_DAILY_BUDGET_KEY = "autonomy_daily_budget"
_REPORT_DAILY_BUDGET_DEFAULT = 6

#: Minimum seconds between two Firmiana messages (internal restraint).
_REPORT_MIN_GAP_DEFAULT = 900.0

#: User-facing proactivity dial from the Firmiana profile: quiet spaces
#: unrequested reports further apart, active allows them sooner.  The daily
#: budget still applies on top of the gap.
_PROACTIVITY_MIN_GAP: dict[str, float] = {
    "quiet": 3600.0,
    "balanced": _REPORT_MIN_GAP_DEFAULT,
    "active": 300.0,
}


class ProactiveReportGate:
    """Decides whether one Firmiana message may be spoken now; never speaks itself.

    Pure restraint math over timestamps and the shared config -- no I/O, no
    asyncio, no model call.  One instance per process (owned by the Firmiana
    trigger bus), so the daily budget and the min-gap clock are process-wide
    and two sessions can never double-speak.

    ``allow`` is a pure predicate; the caller charges the gate with ``record``
    only after a message was actually emitted, so a gate that says "yes" but
    whose emission fails does not consume budget.
    """

    def __init__(self) -> None:
        self._budget_cap = _REPORT_DAILY_BUDGET_DEFAULT
        self._budget = RollingBudget(
            window_seconds=86400.0,
            cap=self._budget_cap,
        )
        self._last_emit_at = 0.0

    # -- config readers (hot, defensive) -----------------------------------

    @staticmethod
    def _enabled() -> bool:
        try:
            return bool(_hot_config().get(_REPORT_ENABLED_KEY, _REPORT_ENABLED_DEFAULT))
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return bool(_REPORT_ENABLED_DEFAULT)

    @staticmethod
    def _quiet_bounds() -> tuple[int, int]:
        cfg = _hot_config()
        try:
            start = int(cfg.get(_REPORT_QUIET_START_KEY, _REPORT_QUIET_START_DEFAULT))
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            start = int(_REPORT_QUIET_START_DEFAULT)
        try:
            end = int(cfg.get(_REPORT_QUIET_END_KEY, _REPORT_QUIET_END_DEFAULT))
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            end = int(_REPORT_QUIET_END_DEFAULT)
        return start, end

    def _current_budget(self) -> RollingBudget:
        """The daily-cap budget, rebuilt if the configured cap changed."""
        try:
            cap = int(_hot_config().get(_REPORT_DAILY_BUDGET_KEY, _REPORT_DAILY_BUDGET_DEFAULT))
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            cap = int(_REPORT_DAILY_BUDGET_DEFAULT)
        if cap != self._budget_cap:
            # A config change rebuilds the window; the spent stamps are not
            # carried over (a rare, operator-driven reset, not a steady state).
            self._budget_cap = cap
            self._budget = RollingBudget(window_seconds=86400.0, cap=cap)
        return self._budget

    @staticmethod
    def _min_gap_seconds() -> float:
        try:
            from encre_agent.firmiana.profile import get_firmiana_profile_store

            level = str(get_firmiana_profile_store().get().get("proactivity") or "")
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            level = ""
        return float(_PROACTIVITY_MIN_GAP.get(level, _REPORT_MIN_GAP_DEFAULT))

    # -- restraint ----------------------------------------------------------

    def allow(self, kind: str, *, now: float | None = None) -> bool:
        """True when one ``kind`` message may be spoken at ``now``.

        Order matters and is cheap-first: master switch, proactive grant,
        quiet hours, daily budget, then the min-gap floor.
        Every step is best-effort -- an unreadable config degrades to the
        conservative default, never to "always on".  ``kind`` is kept for
        audit/diagnostics; every report kind is restrained the same way.
        User activity does not block speech: a continuously active user must
        still be reachable by their 24/7 personal agent.
        """
        ts = float(now if now is not None else time.time())
        _ = kind  # kept for callers/audit; every kind is restrained identically
        if not self._enabled():
            return False
        try:
            from encre_agent.firmiana.authority import get_firmiana_authority

            if not get_firmiana_authority().is_granted("proactive"):
                return False
        except Exception:
            logger.debug("proactive grant check failed", exc_info=True)
        quiet_start, quiet_end = self._quiet_bounds()
        if _in_quiet_hours(ts, quiet_start, quiet_end):
            return False
        if not self._current_budget().allows(ts):
            return False
        if (ts - self._last_emit_at) < self._min_gap_seconds():
            return False
        return True

    def record(self, *, now: float | None = None) -> None:
        """Charge one emitted message against the budget and the min-gap clock."""
        ts = float(now if now is not None else time.time())
        self._current_budget().record(ts)
        self._last_emit_at = ts
