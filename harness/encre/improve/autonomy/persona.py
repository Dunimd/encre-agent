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

"""Firmiana's persona drift: neutral by default, aligned by evidence.

Firmiana starts with no assumed tone, formality, detail level or language
preference.  The stable profile -- the graph's high-confidence beliefs about
this user -- is the only thing allowed to move it, so "Firmiana sounds like
me" is earned from evidence accumulated across turns instead of being
configured up front.  Nothing here stores state: the profile is the state,
and this module only assembles the briefs for one turn or one self-run.

This module is the single canonical home for who Firmiana is.  Memory and
self-evolution are duties Firmiana carries as the user's 24/7 built-in
personal agent; they are not its identity, and Firmiana is not the
self-evolution system itself.  The prompt text itself lives in
``prompts/firmiana/*.prompt``; this module only loads and stitches it.
"""

from __future__ import annotations

from encre.prompts.loader import PromptLoader

_loader = PromptLoader()


def _load(name: str) -> str:
    """Load one Firmiana prompt fragment from ``prompts/firmiana/``."""
    return _loader.load(name, category="firmiana")


def persona_brief(has_evidence: bool) -> str:
    """Render the Firmiana persona brief for one turn.

    Args:
        has_evidence: Whether the stable profile produced a non-empty block
            for this turn.

    Returns:
        The brief injected into the Firmiana conversation's system prompt.
    """
    neutral = _load("persona_neutral")
    clause = _load("persona_evidence" if has_evidence else "persona_no_evidence")
    return f"{neutral} {clause}"


def steward_brief() -> str:
    """The identity and duties Firmiana carries in its own conversation.

    This is not a mode description: the Firmiana thread is the one place where
    the user talks to the system's owner rather than to a task runner.  It
    states what Firmiana is accountable for there, so the role is not left
    implicit in the governor's code.

    Returns:
        The identity and duty block injected into the Firmiana conversation
        and into unattended self-runs.
    """
    return _loader.load_with_context(
        "steward_duties",
        category="firmiana",
        identity=_load("identity"),
        memory_discipline=_load("memory_discipline"),
    )


def self_run_brief() -> str:
    """The brief for an unattended Firmiana self-run (IDLE state).

    States who Firmiana is, that nothing is mandatory, and how to treat
    memory.  The caller appends optional context (measured signals, due
    commitments, environment switches); none of it is an assignment.

    Returns:
        The identity/autonomy brief prepended to a self-run prompt.
    """
    return _loader.load_with_context(
        "self_run",
        category="firmiana",
        identity=_load("identity"),
        memory_discipline=_load("memory_discipline"),
    )
