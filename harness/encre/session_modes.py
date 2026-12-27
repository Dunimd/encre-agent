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

"""Session mode definitions and slash-input triggers.

Goal and Spec are session modes, not slash commands. They are defined here,
separate from :mod:`encre.slash_commands`, and exposed to every endpoint via
the ``session_modes`` snapshot. Their names remain reserved in the command
registry so no user/project/plugin command can impersonate a mode trigger.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SessionModeName = Literal["goal", "spec"]


@dataclass(frozen=True)
class SessionModeDef:
    """Immutable definition of one persistent session mode.

    Attributes:
        name: Mode identifier (``"goal"`` or ``"spec"``).
        title: Display title.
        description: Short user-facing summary.
        icon: UI glyph identifier.
        slash: Slash input trigger that activates the mode (``"goal"`` / ``"spec"``).
    """

    name: SessionModeName
    title: str
    description: str
    icon: str
    slash: str

    def to_dict(self) -> dict:
        """Serialise for the unified config snapshot and renderer mode strip."""
        return {
            "name": self.name,
            "slash": self.slash,
            "title": self.title,
            "description": self.description,
            "icon": self.icon,
        }


SESSION_MODES: tuple[SessionModeDef, ...] = (
    SessionModeDef(
        name="goal",
        title="Goal Mode",
        description="Set a one-line goal and drive it to done, no approval",
        icon="mode-goal",
        slash="goal",
    ),
    SessionModeDef(
        name="spec",
        title="Spec Mode",
        description="Write a five-file spec package, approve, then implement",
        icon="mode-plan",
        slash="spec",
    ),
)

SESSION_MODE_BY_SLASH: dict[str, SessionModeDef] = {
    mode.slash: mode for mode in SESSION_MODES
}
SESSION_MODE_NAMES: frozenset[str] = frozenset(mode.slash for mode in SESSION_MODES)


def get_session_mode_defs() -> list[dict]:
    """Return every session mode definition as plain dicts."""
    return [mode.to_dict() for mode in SESSION_MODES]


def find_session_mode_slash(name: str) -> SessionModeDef | None:
    """Resolve a slash trigger (case-insensitive, leading slash optional)."""
    return SESSION_MODE_BY_SLASH.get(name.strip().lower().lstrip("/"))


def parse_session_mode_slash(prompt: str) -> tuple[SessionModeDef, str] | None:
    """Parse ``/goal ...`` / ``/spec ...`` into the mode and its trailing args.

    This is the mode-layer trigger parser; slash commands are parsed by
    :func:`encre.slash_commands.parse_terminal_slash_command` and the command
    registry, never here.
    """
    text = prompt.strip()
    if not text.startswith("/"):
        return None
    body = text[1:]
    token, _, rest = body.partition(" ")
    mode = find_session_mode_slash(token)
    if mode is None:
        return None
    return mode, rest.strip()