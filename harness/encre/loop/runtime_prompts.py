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

"""Runtime prompt loaders for loop-injected messages.

The copy itself lives in ``prompts/runtime/`` -- never hardcoded in Python.
Split out of :mod:`encre.loop.stability` so both the stability helpers and
the budget helpers read the same cached loader.
"""

from typing import Any

from encre.logging_config import get_logger
from encre.prompts.loader import PromptLoader

logger = get_logger(__name__)

# Prompt copy for runtime-injected messages (grace calls, auto-continue,
# delegation guidance, steer injections, thinking prefills, standing-orders
# reminders) lives in prompts/runtime/ -- never hardcoded in Python.  Runtime
# texts are static per process; the loader already caches them, so callers
# may invoke the loaders freely on every turn.

_RUNTIME_LOADER: PromptLoader | None = None


def _get_runtime_loader() -> PromptLoader:
    global _RUNTIME_LOADER
    if _RUNTIME_LOADER is None:
        _RUNTIME_LOADER = PromptLoader()
    return _RUNTIME_LOADER


def _load_runtime_text(name: str, **ctx: Any) -> str:
    """Load a runtime prompt body (stripping frontmatter) from ``runtime/``.

    Falls back to an empty string when the file is missing so callers can
    degrade gracefully instead of raising mid-loop.
    """
    try:
        if ctx:
            return _get_runtime_loader().load_with_context(name, category="runtime", **ctx)
        return _get_runtime_loader().load(name, category="runtime")
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("[runtime_prompt] load '%s' failed: %s", name, exc)
        return ""


def _load_runtime_meta(name: str) -> dict[str, Any]:
    """Load a runtime prompt's frontmatter metadata from ``runtime/``.

    Returns an empty dict when the file is missing or has no frontmatter so
    the checkpoint gate can degrade to safe defaults.
    """
    try:
        meta, _body = _get_runtime_loader().load_full(name, category="runtime")
        return meta
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("[runtime_prompt] meta '%s' failed: %s", name, exc)
        return {}
