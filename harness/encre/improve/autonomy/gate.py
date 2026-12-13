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

"""The Ember restraint gate: "may this proactive message go out *now*?"

Ember is the agent's own voice on the ``ember-main`` surface -- it speaks when a
background/self-run task reaches a milestone worth reporting, not on a timer
and not to fill silence.  This gate is the single restraint point every Ember
message passes before it is pushed, so "the agent felt like talking" can
never degenerate into noise.

It is deliberately **separate** from
:class:`~encre.improve.evolution.proactive.ProactiveGovernor`: the governor
answers "should the agent *self-run* right now, and on what duty?", while
this gate answers "may one already-produced *report* be spoken?".  The two
never share mutable planning state -- the autonomy self-run depends on the
governor's plan/budget and must not be perturbed by Ember.  What Ember *does*
reuse is the governor's **primitives** and the same shared evolution config,
so the restraint math stays one vocabulary:

* ``RollingBudget`` -- the sliding daily-cap counter (reused unchanged).
* ``_in_quiet_hours`` -- the local-clock quiet-hours test (reused unchanged).
* :func:`encre.memdir.consolidation.load_evolution_config` -- the shared
  config every ``proactive_report_*`` knob is hot-read from.

Config (hot-read, conservative defaults; all optional)::

    proactive_report_enabled: true            # master switch
    proactive_report_quiet_start: 22          # local hour Ember goes silent (exclusive start)
    proactive_report_quiet_end: 8             # local hour Ember may speak again
    proactive_report_daily_budget: 12         # max Ember messages per rolling day
    proactive_report_min_gap_seconds: 900     # min seconds between two Ember messages

The quiet window (22-8) is Ember's own and is deliberately **offset** from the
dream's 0-7 window so a late-night consolidation and an Ember report never
compete for the user's attention in the same hour.

Class-dependent restraint -- the one place this gate is *not* uniform:

* **A-class (``task_progress``)** -- the kind a background self-run used to
  announce when it finished.  It **skips the idle gate** entirely and only
  passes ``enabled`` + ``quiet`` + ``budget`` + ``min_gap``.  The channel is
  retired from the Ember voice (a finished autonomous task is work the user
  asked for, so the bus no longer raises it), but the exemption stays: the
  gate is kind-agnostic and a completion result, when some surface does speak
  it, must never be swallowed by the idle gate.
* **B/C-class (memory / environment)** -- these are *unrequested*
  observations (``uncertainty_check``, ``memory_followup``), so they
  additionally pass a ``user_idle`` gate (the governor's idle clock) before
  speaking: the ``kind`` branch in :meth:`ProactiveReportGate.allow`.
"""

from __future__ import annotations

import time
from typing import Any

from encre.improve.evolution.proactive import RollingBudget, _in_quiet_hours
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["ProactiveReportGate"]

# ---------------------------------------------------------------------------
# Tunables (defaults; hot-read overrides come from the shared evolution config)
# ---------------------------------------------------------------------------

#: Master switch (config key).  Default on: the gate below is quiet by
#: construction (quiet hours + budget + min-gap), so "on" is restrained.
_REPORT_ENABLED_KEY = "proactive_report_enabled"
_REPORT_ENABLED_DEFAULT = True

#: Ember's own quiet window (local clock).  Offset from the dream's 0-7 window.
_REPORT_QUIET_START_KEY = "proactive_report_quiet_start"
_REPORT_QUIET_START_DEFAULT = 22
_REPORT_QUIET_END_KEY = "proactive_report_quiet_end"
_REPORT_QUIET_END_DEFAULT = 8

#: Rolling-window message budget: at most this many Ember messages per day.
_REPORT_DAILY_BUDGET_KEY = "proactive_report_daily_budget"
_REPORT_DAILY_BUDGET_DEFAULT = 12

#: Minimum seconds between two Ember messages (any class).
_REPORT_MIN_GAP_KEY = "proactive_report_min_gap_seconds"
_REPORT_MIN_GAP_DEFAULT = 900.0

#: The A-class message kind that skips the idle gate (see module docstring).
#: Every other kind is idle-gated.
_IDLE_EXEMPT_KINDS = frozenset({"task_progress"})


def _hot_config() -> dict[str, Any]:
    """Hot-read the shared evolution config (missing -> empty dict)."""
    try:
        from encre.memdir.consolidation import load_evolution_config

        cfg = load_evolution_config()
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        return {}


class ProactiveReportGate:
    """Decides whether one Ember message may be spoken now; never speaks itself.

    Pure restraint math over timestamps and the shared config -- no I/O, no
    asyncio, no model call.  One instance per process (owned by the Ember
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
            return max(
                0.0,
                float(_hot_config().get(_REPORT_MIN_GAP_KEY, _REPORT_MIN_GAP_DEFAULT)),
            )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return float(_REPORT_MIN_GAP_DEFAULT)

    # -- restraint ----------------------------------------------------------

    def allow(self, kind: str, *, now: float | None = None) -> bool:
        """True when one ``kind`` message may be spoken at ``now``.

        Order matters and is cheap-first: master switch, then quiet hours,
        then the daily budget, then the min-gap floor, then (for non-exempt
        kinds) the idle gate.  Every step is best-effort -- an unreadable
        config degrades to the conservative default, never to "always on".
        """
        ts = float(now if now is not None else time.time())
        if not self._enabled():
            return False
        quiet_start, quiet_end = self._quiet_bounds()
        if _in_quiet_hours(ts, quiet_start, quiet_end):
            return False
        if not self._current_budget().allows(ts):
            return False
        if (ts - self._last_emit_at) < self._min_gap_seconds():
            return False
        # Class-dependent restraint: A-class (task_progress) is a result the
        # user may be waiting on, so it skips the idle gate.  Unrequested
        # B/C-class reports require the user to be idle.
        if str(kind or "") not in _IDLE_EXEMPT_KINDS:
            if not self._user_idle():
                return False
        return True

    def record(self, *, now: float | None = None) -> None:
        """Charge one emitted message against the budget and the min-gap clock."""
        ts = float(now if now is not None else time.time())
        self._current_budget().record(ts)
        self._last_emit_at = ts

    def _user_idle(self) -> bool:
        """Reuse the governor's idle clock (shared definition of "user away").

        Only consulted for non-exempt kinds.  Reading the shared governor's
        ``user_idle()`` keeps one definition of idleness across autonomy and
        Ember; if the governor is unavailable we stay silent (conservative).
        """
        try:
            from encre.improve.evolution.engine import get_shared_evolution_engine

            engine = get_shared_evolution_engine()
            governor = getattr(engine, "proactive", None) if engine is not None else None
            if governor is None:
                return False
            return bool(governor.user_idle())
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return False
