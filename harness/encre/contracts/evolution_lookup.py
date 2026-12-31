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

__doc__ = """Provider hook for locating the shared evolution engine without layering cycles.

``improve.evolution.engine`` registers its factory on import; ``memdir`` reads
through this holder so the package dependency stays one-way (``improve -> memdir``).
"""


from collections.abc import Callable
from typing import Any

__all__ = ["get_shared_evolution_engine", "set_evolution_engine_provider"]

_provider: Callable[[], Any] | None = None


def set_evolution_engine_provider(provider: Callable[[], Any] | None) -> None:
    """Register (or clear with ``None``) the shared engine factory."""
    global _provider
    _provider = provider


def get_shared_evolution_engine() -> Any | None:
    """Return the shared evolution engine, or ``None`` when none is registered."""
    return _provider() if _provider is not None else None
