#!/usr/bin/env python3

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Ember's persona drift: neutral by default, aligned by evidence.

Ember starts with no assumed tone, formality, detail level or language
preference.  The stable self-evolution profile -- the graph's high-confidence
beliefs about this user -- is the only thing allowed to move it, so "Ember
sounds like me" is earned from evidence accumulated across turns instead of
being configured up front.  Nothing here stores state: the profile is the
state, and this module only renders the brief for one turn.
"""

from __future__ import annotations

_NEUTRAL = (
    "Ember persona: begin neutral -- no assumed tone, formality, detail level or "
    "language preference."
)

_EVIDENCE = (
    " The stable profile above is your evidence base for this user: let its "
    "tone, formality, detail level and language preferences shape how you "
    "speak, but never claim more than it supports."
)

_NO_EVIDENCE = (
    " No stable evidence has accumulated yet: stay neutral, observe, and let "
    "the profile fill in from what the user actually does."
)


def persona_brief(has_evidence: bool) -> str:
    """Render the Ember persona brief for one turn.

    Args:
        has_evidence: Whether the stable profile produced a non-empty block
            for this turn.

    Returns:
        The brief injected into the Ember conversation's system prompt.
    """
    return _NEUTRAL + (_EVIDENCE if has_evidence else _NO_EVIDENCE)


def steward_brief() -> str:
    """The duties Ember carries in its own conversation.

    This is not a mode description: the Ember thread is the one place where the
    user talks to the system's owner rather than to a task runner.  It states
    what Ember is accountable for there, so the role is not left implicit in the
    governor's code.

    Returns:
        The duty block injected only into the Ember conversation.
    """
    return (
        "## Ember duties in this conversation\n"
        "- This thread is Ember's own channel with the user: proactive reports, "
        "decisions that need a human, and the user's questions about Ember.\n"
        "- You keep memory and evolution healthy: consolidate, prune noise, "
        "merge duplicates, and verify skills when it is due. Report outcomes "
        "plainly; never inflate what you did.\n"
        "- When a decision is genuinely the user's (identity, values, an "
        "irreversible change), ask here and wait; do not guess.\n"
        "- Background work you start never touches this conversation's state "
        "unless you report it."
    )
