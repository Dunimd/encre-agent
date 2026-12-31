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

__doc__ = """Standing-goal progression check for goal/spec modes.

The goal gate used to be inlined in the post-stream recovery phase.  It is
extracted here so goal progression has exactly one owner:
:class:`~encre.modes.mode_manager.ModeManager` owns the mode and the standing
goal, and this phase-mixin applies its checklist to the current turn.

Three outcomes, all mirroring the former inline block verbatim:

* the checklist is finished -- close the goal, pause the drive, stop the turn;
* items remain and the push budget allows another round -- inject the next-item
  nudge and continue the turn loop;
* items remain but the drive has stalled -- surface ``goal_incomplete`` as a
  blocked finish.

The nudge is delivered as a SYNTHETIC USER turn, never a mid-conversation
``system`` message: the Anthropic and Google adapters hoist every ``system``
entry into the top-level system prompt, so a system nudge never reaches the
model as a new turn -- the transcript ends on the assistant's own "done"
reply and the next call merely regenerates it verbatim (the repeated-content
spin).  Auto-drive already uses a user turn for the same reason.

A stalled round is detected BEFORE pushing again: an identical *action*
fingerprint (the same tool call) across consecutive rounds means the model is
repeating itself, so the gate stops with ``goal_incomplete`` instead of
looping forever.  Repeated prose alone is left to the push budget -- restating
a finished answer once is normal, and a stale reply is what a hoisted system
nudge used to cause (fixed above).

An empty checklist is *not* "done": there is nothing to gate on, so the check
returns the goal unhandled and lets the normal turn tail run.
"""


from collections import deque
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger
from encre.loop.stability import drive_signature, normalize_drive_signature
from encre.loop.turn_ctx import TurnContext, TurnExit
from encre.loop.turn_state.transition import TurnTransition
from encre.utils.types import create_finish

logger = get_logger(__name__)


class PhaseGoalCheckMixin:
    """Standing goal gate shared by the recovery phase."""

    async def _phase_goal_check(
        self,
        t: TurnContext,
        pm: Any,
        emit: Callable[[Any], None],
    ) -> tuple[Any, bool]:
        """Apply the standing goal to a clean text-only finish.

        Args:
            t: The current turn context.
            pm: The loop's :class:`~encre.modes.mode_manager.ModeManager`.
            emit: Sink for the terminal finish event (the caller forwards it
                to the streaming consumer).

        Returns:
            ``(active_goal, handled)``.  ``handled`` is ``True`` when the
            check pushed the next turn (the caller returns); terminal paths
            raise :class:`~encre.loop.turn_ctx.TurnExit` instead.

        Raises:
            TurnExit: When the goal completed or the drive stalled, after the
                terminal finish event has been emitted.
        """
        if pm is None or not pm.goal_implementing:
            return None, False
        pm.sync_goal_plan_items(getattr(self.session, "plan_items", None))
        goal = pm.active_goal
        pending = pm.pending_goal_items()
        total = goal.total if goal is not None else 0
        done = goal.done_count() if goal is not None else 0

        # An EMPTY checklist means there is nothing to gate on -- it is NOT
        # "everything is done".  Treating the two alike completed the goal and
        # force-paused the drive right after the user started it.
        if total > 0 and not pending:
            self._materialize_assistant(t)
            self.session.add_message(
                "user", pm.goal_complete_message(), is_synthetic=True,
            )
            pm.complete_goal()
            # A fresh goal must not inherit the previous run's fingerprints.
            self._goal_drive_done = -1
            _old_sigs = getattr(self, "_goal_drive_sigs", None)
            if _old_sigs is not None:
                _old_sigs.clear()
            # The mode is user-owned and persistent: finishing the checklist
            # stops the drive, it does not hide the bar.  The user resumes
            # with play or exits the mode.
            pm.set_run_state(True)
            if self._state is not None:
                self._state.transitions.record(
                    TurnTransition.TEXT_ONLY,
                    turn=self.session.turn_count,
                    detail="goal_complete",
                )
            logger.info(
                "complete (%d/%d) -- mode kept, drive paused turn=%d",
                done, total, self.session.turn_count,
            )
            emit(create_finish("stop", usage=t.backend_usage, context_usage=t.context_usage))
            raise TurnExit()

        if total > 0:
            self._materialize_assistant(t)
            # No-progress fuse.  Only repeated ACTIONS are fused: a round that
            # re-sends the same tool call and still shows no checklist progress
            # is the "spins without doing the work" failure.  A text-only round
            # is bounded by the push budget instead -- restating the same answer
            # once is normal, and the nudge above now reaches the model as a
            # real user turn, so it is no longer fed its own reply back.
            _sig = drive_signature(self.session.messages)
            _actions = bool(_sig) and not (len(_sig) == 1 and _sig[0][0] == "text")
            _norm = normalize_drive_signature(_sig) if _actions else None
            _sigs: deque = getattr(self, "_goal_drive_sigs", None)
            if _sigs is None:
                _sigs = deque(maxlen=3)
                self._goal_drive_sigs = _sigs
            _stalled = (
                _norm is not None
                and done <= getattr(self, "_goal_drive_done", -1)
                and _norm in _sigs
            )

            if not _stalled and pm.note_goal_push():
                self._goal_drive_done = done
                if _norm is not None:
                    _sigs.append(_norm)
                # Synthetic USER turn (see the module docstring): a system
                # message here never reaches the model as a new turn.
                self.session.add_message(
                    "user", pm.goal_continue_message(), is_synthetic=True,
                )
                if self._state is not None:
                    self._state.transitions.record(
                        TurnTransition.AUTO_CONTINUE,
                        turn=self.session.turn_count,
                        detail="goal_push",
                    )
                logger.info(
                    "push (%d/%d done, %d outstanding) turn=%d",
                    done, total, len(pending), self.session.turn_count,
                )
                t.do_continue = True
                return goal, True

            if _stalled:
                # Pause the drive too: leaving it armed would re-enter the same
                # spin on the next round.  The user resumes with play.
                pm.set_run_state(True)
                logger.error(
                    "no progress across rounds with %d item(s) outstanding"
                    " -- drive paused turn=%d",
                    len(pending), self.session.turn_count,
                )

            if self._state is not None:
                self._state.transitions.record(
                    TurnTransition.TEXT_ONLY,
                    turn=self.session.turn_count,
                    detail="goal_incomplete",
                )
            logger.error(
                "stalled with %d item(s) outstanding -- blocked finish turn=%d",
                len(pending), self.session.turn_count,
            )
            emit(create_finish(
                "stop", usage=t.backend_usage, context_usage=t.context_usage,
                error=pm.goal_incomplete_message(),
                error_code="goal_incomplete",
                error_category="goal",
            ))
            raise TurnExit()

        return goal, False
