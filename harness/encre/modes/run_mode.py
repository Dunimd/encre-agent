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

__doc__ = """Canonical run-mode axis (orthogonal to permission approval mode).

Three independent axes exist and never share values:

* ``RunMode`` (this module): *how a turn is driven* -- ``normal`` (wire ``""``),
  ``goal``, ``spec``, ``automation``.  Owned at runtime by ``ModeManager``.
* ``PermissionMode`` (``encre.utils.types``): *how tool calls are approved* --
  ``default``, ``accept_edits``, ``bypass``, ``dont_ask``, ``auto``, ``blacklist``,
  ``custom``.  Stored in ``config.permission_mode``.
* ``AgentMode`` (``encre.modes.mode_profiles``): *capability profile / product
  persona* -- ``general``, ``workspace``, ``automation``, ``idle``.  Selects the
  ``ModeProfile`` tuning knobs; independent of both axes above.

``RunMode.wire`` maps ``RunMode.NORMAL`` to ``""`` for wire/backward compatibility
with ``slash_command_mode`` callers, while ``RunMode.parse`` accepts both ``""``
and ``"normal"``.
"""


from enum import Enum

__all__ = ["RunMode"]


class RunMode(str, Enum):  # noqa: UP042
    """Turn-driving mode (goal / spec / normal / automation)."""

    NORMAL = "normal"
    GOAL = "goal"
    SPEC = "spec"
    AUTOMATION = "automation"

    @property
    def wire(self) -> str:
        """Legacy ``slash_command_mode`` string (``""`` for normal)."""
        return "" if self is RunMode.NORMAL else self.value

    @classmethod
    def parse(cls, value: RunMode | str | None) -> RunMode:
        """Normalize any incoming mode string to a valid ``RunMode``.

        Accepts ``RunMode``, ``""``/``"normal"``, ``"goal"``, ``"spec"``,
        ``"automation"``; unknown values fall back to ``RunMode.NORMAL``.
        """
        if isinstance(value, RunMode):
            return value
        text = str(value or "").strip().lower()
        if text in ("", "normal"):
            return cls.NORMAL
        try:
            return cls(text)
        except ValueError:
            return cls.NORMAL
