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

__doc__ = """Loader for the product-owned Firmiana prompt fragments.

The fragments live beside this module in ``prompts/<name>.prompt`` (frontmatter
header optional, ``{{key}}`` placeholders substituted from call context).
"""

from functools import lru_cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


@lru_cache(maxsize=None)
def _read(name: str) -> str:
    """Read one fragment, stripping the ``---`` frontmatter header."""
    raw = (_PROMPTS_DIR / f"{name}.prompt").read_text(encoding="utf-8").strip()
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            raw = raw[end + 4 :].strip()
    return raw


def load(fragment: str, **context: object) -> str:
    """Load one prompt fragment and substitute ``{{key}}`` placeholders.

    The first parameter is ``fragment`` (not ``name``) so a prompt fragment may
    use ``{{name}}`` as a placeholder without colliding with the loader input.
    """
    body = _read(fragment)
    for key, value in context.items():
        body = body.replace(f"{{{{{key}}}}}", str(value))
    return body


def clear_cache() -> None:
    """Drop the fragment cache (hot reload / tests)."""
    _read.cache_clear()


__all__ = ["clear_cache", "load"]
