#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Firmiana's persona: explicit profile defaults refined by memory evidence.

The user's explicit profile (style, proactivity) sets the baseline; the
stable profile -- the memory graph's high-confidence beliefs about this user --
refines it, so Firmiana sounds like the user's own agent without pretending to
know more than the evidence supports.  This module is the single canonical home
for who Firmiana is (product layer) and stitches the prompt fragments together.
"""

from encre_agent.firmiana import prompts
from encre_agent.firmiana.briefing import briefing_brief
from encre_agent.firmiana.constants import (
    FIRMIANA_SESSION_ID,
    FIRMIANA_TASK_SESSION_PREFIX,
)
from encre_agent.firmiana.goals import goals_brief
from encre_agent.firmiana.profile import FIRMIANA_DISPLAY_NAME, profile_brief


def _agent_name() -> str:
    return FIRMIANA_DISPLAY_NAME


def persona_brief(has_evidence: bool) -> str:
    """Render the Firmiana persona brief for one turn.

    Args:
        has_evidence: Whether the stable profile produced a non-empty block
            for this turn.

    Returns:
        The brief injected into the Firmiana conversation's system prompt.
    """
    neutral = prompts.load("persona_neutral")
    clause = prompts.load("persona_evidence" if has_evidence else "persona_no_evidence")
    return f"{neutral} {clause}"


def steward_brief() -> str:
    """The identity and duties Firmiana carries in its own conversation."""
    return prompts.load(
        "steward_duties",
        identity=prompts.load("identity", name=_agent_name()),
        memory_discipline=prompts.load("memory_discipline"),
    )


def self_run_brief() -> str:
    """The brief for an unattended Firmiana self-run."""
    body = prompts.load(
        "self_run",
        identity=prompts.load("identity", name=_agent_name()),
        memory_discipline=prompts.load("memory_discipline"),
    )
    parts = [body, profile_brief(), goals_brief(), briefing_brief(limit=6)]
    return "\n\n".join(part for part in parts if part)


def session_brief(
    session_id: str,
    *,
    agent_mode: str = "",
    has_stable_profile: bool = False,
) -> str:
    """The ``session.prompt_brief`` host hook: brief for one turn.

    On the Firmiana thread and its scheduled-task runs the persona (profile
    defaults refined by the stable profile), steward duties, active goals and
    briefing are supplied; on an unattended self-run (``idle`` agent mode) only
    the steward duties join the harness's generic memory blocks (the self-run
    brief carries the profile and goals). Every other session gets no host
    brief.
    """
    sid = str(session_id or "")
    on_firmiana = sid == FIRMIANA_SESSION_ID
    on_task_run = sid.startswith(FIRMIANA_TASK_SESSION_PREFIX)
    parts: list[str] = []
    if on_firmiana or on_task_run:
        parts.append(persona_brief(has_stable_profile))
        parts.append(profile_brief())
        parts.append(steward_brief())
        parts.append(goals_brief())
        parts.append(briefing_brief(limit=5))
    elif str(agent_mode or "").lower() == "idle":
        parts.append(steward_brief())
    return "\n\n".join(part for part in parts if part)


__all__ = [
    "persona_brief",
    "self_run_brief",
    "session_brief",
    "steward_brief",
]
