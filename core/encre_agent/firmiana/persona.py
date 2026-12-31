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

__doc__ = """Firmiana's persona drift: neutral by default, aligned by evidence.

Firmiana starts with no assumed tone, formality, detail level or language
preference.  The stable profile -- the memory graph's high-confidence beliefs
about this user -- is the only thing allowed to move it, so "Firmiana sounds
like me" is earned from evidence accumulated across turns instead of being
configured up front.  Nothing here stores state: the profile is the state,
and this module only assembles the briefs for one turn or one self-run.

This module is the single canonical home for who Firmiana is (product layer).
The prompt text lives in ``encre_agent/firmiana/prompts/*.prompt``; this module
only loads and stitches it.
"""

from encre_agent.firmiana import prompts
from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID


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
    """The identity and duties Firmiana carries in its own conversation.

    Returns:
        The identity and duty block injected into the Firmiana conversation
        and into unattended self-runs.
    """
    return prompts.load(
        "steward_duties",
        identity=prompts.load("identity"),
        memory_discipline=prompts.load("memory_discipline"),
    )


def self_run_brief() -> str:
    """The brief for an unattended Firmiana self-run.

    Returns:
        The identity/autonomy brief prepended to a self-run prompt.
    """
    return prompts.load(
        "self_run",
        identity=prompts.load("identity"),
        memory_discipline=prompts.load("memory_discipline"),
    )


def session_brief(
    session_id: str,
    *,
    agent_mode: str = "",
    has_stable_profile: bool = False,
) -> str:
    """The ``session.prompt_brief`` host hook: brief for one turn.

    On the Firmiana thread the persona (drifted by the stable profile) and the
    steward duties are both supplied; on an unattended self-run (``idle``
    agent mode) only the steward duties join the harness's generic memory
    blocks.  Every other session gets no host brief.
    """
    on_firmiana = str(session_id or "") == FIRMIANA_SESSION_ID
    parts: list[str] = []
    if on_firmiana:
        parts.append(persona_brief(has_stable_profile))
        parts.append(steward_brief())
    elif str(agent_mode or "").lower() == "idle":
        parts.append(steward_brief())
    return "\n\n".join(part for part in parts if part)


__all__ = [
    "persona_brief",
    "self_run_brief",
    "session_brief",
    "steward_brief",
]
