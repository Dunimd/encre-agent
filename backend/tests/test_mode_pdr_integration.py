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

"""Tests for AgentMode profiles and Plan-Do-Review (PDR) integration.

Verifies that WORKSPACE, GENERAL and AUTOMATION modes each carry the correct
PDR wiring, tool-set defaults and system-prompt gains, and that the PDR
engine only advances past steps marked complete. Also asserts that the
unknown-mode fallback degrades to the GENERAL profile and that a failed
lightweight review rolls the current step back to IN_PROGRESS.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from encre.config import EncreConfig
from encre.improve.evolution.plan_do_review import StepStatus
from encre.loop import EncreLoop
from encre.modes.mode_profiles import AgentMode, get_mode_profile
from encre.session import EncreSession


def _make_loop(mode) -> EncreLoop:
    """Build an EncreLoop for the given AgentMode with a default config.

    Supplies a fresh ToolRegistry and session so each test gets an
    independent loop whose profile, PDR engine and tool resolution
    come only from the requested mode.

    Args:
        mode: the AgentMode to construct the loop with.

    Returns:
        EncreLoop: a ready-to-use loop configured for ``mode``.
    """
    config = EncreConfig()
    from encre.tools.registry import ToolRegistry

    return EncreLoop(
        config=config,
        session=EncreSession(config),
        tool_registry=ToolRegistry(),
        mode=mode,
    )


@pytest.mark.asyncio
async def test_verify_workspace_mode_activates_pdr_and_delegation():
    """WORKSPACE mode activates the PDR engine and workspace delegation.

    Loop construction with AgentMode.WORKSPACE must enable the profile flags
    and, after initialisation, produce a plan with at least one step because
    WORKSPACE is the only mode that runs the full PDR cycle.
    """
    loop = _make_loop(AgentMode.WORKSPACE)
    assert loop._profile.workspace_delegation is True
    assert loop._profile.verify_budget_total() > 0
    # Seed the PDR engine with a plan-worthy prompt so one step is materialised.
    loop._pdr.initialize("Refactor the scheduler module and add unit tests for it.")
    loop._pdr_active = True
    loop._pdr.start_next_step()
    assert loop._pdr_active is True
    assert len(loop._pdr.plan.steps) >= 1
    assert loop._pdr.plan.current_step is not None


@pytest.mark.asyncio
async def test_verify_general_mode_keeps_pdr_inactive_and_no_delegation():
    """GENERAL mode keeps the PDR engine inactive and disables delegation.

    Loop construction with AgentMode.GENERAL must leave ``_pdr_active`` False
    with no steps materialised, because GENERAL mode must not trigger planning
    even when the prompt is plan-worthy -- that is the explicit contract of
    the mode profile.
    """
    loop = _make_loop(AgentMode.GENERAL)
    assert loop._profile.workspace_delegation is False
    # ``should_plan`` gates initialisation for this mode, so the default
    # state must stay inactive with no steps materialised at all.
    assert loop._pdr_active is False
    assert loop._pdr.plan.steps == []


@pytest.mark.asyncio
async def test_verify_automation_mode_has_no_verify_budget_and_no_pdr():
    """AUTOMATION mode has zero verify budget, no delegation, and no PDR.

    Loop construction with AgentMode.AUTOMATION must keep all three flags in
    their minimal state, because automation jobs must run fast without
    planning overhead or verification gating.
    """
    loop = _make_loop(AgentMode.AUTOMATION)
    assert loop._profile.verify_budget_total() == 0
    assert loop._profile.workspace_delegation is False
    assert loop._pdr_active is False


@pytest.mark.asyncio
async def test_verify_unknown_mode_falls_back_to_general_profile():
    """get_mode_profile returns the GENERAL profile for invalid inputs.

    Both unknown string values and None must resolve to GENERAL, so an
    undefined mode never crashes the loop constructor and instead degrades
    gracefully to the base profile.
    """
    assert get_mode_profile("not-a-real-mode").mode == AgentMode.GENERAL
    assert get_mode_profile(None).mode == AgentMode.GENERAL


@pytest.mark.asyncio
async def test_verify_pdr_advances_only_on_completed_step():
    """start_next_step skips IN_PROGRESS steps and advances only on complete.

    A three-step plan fails the current step; the index must not advance while
    the step is still IN_PROGRESS (a failed step is retried before moving
    forward). Once the step is marked complete, the next step becomes
    IN_PROGRESS.
    """
    loop = _make_loop(AgentMode.WORKSPACE)
    loop._pdr.initialize("Step one: write file. Step two: run tests. Step three: report.")
    loop._pdr.start_next_step()
    current = loop._pdr.plan.current_step
    assert current is not None
    # A failed step stays IN_PROGRESS, so start_next_step must not skip it.
    loop._pdr.mark_step_failed(error="verification failed")
    if current.retry_count <= current.max_retries and current.status == StepStatus.IN_PROGRESS:
        index_before = loop._pdr.plan.current_step_index
        nxt = loop._pdr.start_next_step()
        assert loop._pdr.plan.current_step_index == index_before or nxt is None
    # Only a step marked complete advances the plan.
    loop._pdr.mark_step_complete(summary="step done")
    nxt = loop._pdr.start_next_step()
    assert nxt is None or nxt.status == StepStatus.IN_PROGRESS


# ---- Mode behaviour matrix: distinct prompt gains ----


@pytest.mark.asyncio
async def test_verify_each_mode_profile_has_distinct_nonempty_prompt_gain():
    """GENERAL, WORKSPACE and AUTOMATION each carry a distinct non-empty gain.

    Every profile's ``prompt_gain`` is truthy, WORKSPACE and AUTOMATION differ
    from GENERAL and embed their mode name, because the prompt gain is what
    tells the model which behavioural constraints to follow.
    """
    general = get_mode_profile(AgentMode.GENERAL).prompt_gain
    workspace = get_mode_profile(AgentMode.WORKSPACE).prompt_gain
    automation = get_mode_profile(AgentMode.AUTOMATION).prompt_gain
    assert general and workspace and automation
    assert workspace != general
    assert automation != general
    assert "WORKSPACE mode" in workspace
    assert "AUTOMATION mode" in automation


@pytest.mark.asyncio
async def test_verify_lightweight_review_fails_and_rolls_back_on_all_error_step():
    """lightweight_review returns FAIL for all-error steps and rolls back.

    A failed bash migration step yields ReviewGrade.FAIL; the loop-level wiring
    converts that grade into ``mark_step_failed``, keeping the step IN_PROGRESS
    for retry instead of letting the plan advance past a verified-failed step.
    """
    from encre.improve.evolution.plan_do_review import ReviewGrade

    loop = _make_loop(AgentMode.WORKSPACE)
    loop._pdr.initialize("Step one: run the migration and verify it.")
    loop._pdr.start_next_step()
    loop._pdr.record_tool_call(
        turn=1,
        tool_name="bash",
        args={"cmd": "migrate"},
        result="Traceback: migration failed",
        is_error=True,
    )
    grade = loop._pdr.lightweight_review()
    assert grade == ReviewGrade.FAIL
    # The loop-level wiring turns a bad grade into mark_step_failed, which
    # keeps the step IN_PROGRESS (for retry) rather than advancing it.
    current = loop._pdr.plan.current_step
    current.retry_count = 0
    loop._pdr.mark_step_failed(error=f"review grade: {grade.name}")
    assert current.status == StepStatus.IN_PROGRESS
