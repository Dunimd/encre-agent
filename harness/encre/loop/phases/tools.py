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

__doc__ = """Tools phase: preparation, gating, and intra-turn secondary tools.

Extracted verbatim from the original monolithic ``_run_impl``.  Contains:

* ``_phase_prepare_tools`` -- spec approval gate, tool-call preparation
  (args parsing / registry resolution / semantics tagging), stage inference,
  sequential permission & hook gating (deny / ask / spec gate /
  question tool), pre-executed (streaming) tool result delivery.
* ``_phase_secondary_tools`` -- intra-turn split: merges post-tool content
  (``_extra_*`` buffers streamed after the first tool block) into the
  existing assistant message, then prepares, gates and executes the
  secondary tool calls sequentially.
"""

from encre.logging_config import get_logger
from encre.loop.phase_api import LoopPhase, PhaseContext, PhaseResult


logger = get_logger(__name__)

# --- Permission gating ------------------------------------------------------
#
# Every authorization layer -- structured ``permissions.rules``, immune paths,
# the dangerous-command blacklist, learned policies and the tool danger table
# -- lives in the Rust permission engine.  The loop calls
# ``safety.check_tool_permission`` once per tool and reports the outcome; it
# performs no matching of its own, so a pre-check can never allow a call the
# engine would refuse.


from encre.loop.phases.tools_prepare import (  # noqa: F401
    PrepareToolsMixin,
    _session_has_tool_work,
)
from encre.loop.phases.tools_secondary import SecondaryToolsMixin

class PhaseToolsMixin(PrepareToolsMixin, SecondaryToolsMixin):
    """Tool preparation, gating and secondary intra-turn execution."""


class PrepareToolsPhase(LoopPhase):
    """Turn-scoped phase: prepare + gate the primary tool calls.

    Wraps :meth:`PhaseToolsMixin._phase_prepare_tools` -- the exact code the
    runner used to call fourth inside every turn iteration.  This is the
    phase that owns the historical ``t.do_break`` checkpoint after tool
    gating (spec review approval flow): when it completes with that flag set,
    the pipeline skips the remaining phases and leaves the turn loop --
    expressed here as :attr:`PhaseAction.END_RUN`.
    """

    name = "prepare_tools"

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        t = ctx.turn
        await self._stream_through(ctx, self._loop._phase_prepare_tools(t))
        if t.do_break:
            t.do_break = False
            return PhaseResult.end_run("tool gating ended the turn")
        return PhaseResult.continue_()


class SecondaryToolsPhase(LoopPhase):
    """Turn-scoped phase: secondary tool calls requested by executed tools.

    Wraps :meth:`PhaseToolsMixin._phase_secondary_tools` -- the exact code
    the runner used to call sixth inside every turn iteration.
    """

    name = "secondary_tools"

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        await self._stream_through(ctx, self._loop._phase_secondary_tools(ctx.turn))
        return PhaseResult.continue_()
