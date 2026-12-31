#!/usr/bin/env python3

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

__doc__ = """Shared active/parent loop binding context (lower layer than ``tools``).

Owned under ``capabilities`` so process/shell capabilities can resolve the active
loop without importing ``encre.tools``. ``encre.tools.runtime`` re-exports the
public helpers for backward compatibility.
"""


import contextvars
from typing import Any

# ---------------------------------------------------------------------------
# Active loop (manage, agent, ...)
# ---------------------------------------------------------------------------

_current_loop: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "encre_current_loop",
    default=None,
)
_parent_loop: Any = None


def set_parent_loop(loop: Any) -> None:
    """Set the fallback parent loop reference for tool resolution."""
    global _parent_loop
    _parent_loop = loop


def _clear_parent_loop(loop: Any) -> None:
    """Clear the fallback parent only when it still points at *loop*."""
    global _parent_loop
    if _parent_loop is loop:
        _parent_loop = None


def set_active_loop(loop: Any) -> contextvars.Token:
    """Bind *loop* as the active loop for this turn; returns a reset token."""
    return _current_loop.set(loop)


def reset_active_loop(token: contextvars.Token) -> None:
    """Restore the active loop to its previous value using *token*."""
    _current_loop.reset(token)


def _resolve_loop() -> Any:
    """Resolve the loop, preferring the per-turn active loop over the parent."""
    ctx_loop = _current_loop.get()
    if ctx_loop is not None:
        return ctx_loop
    return _parent_loop


def resolve_loop() -> Any:
    """Public SDK alias for loop resolution used by plugin tool modules."""
    return _resolve_loop()
