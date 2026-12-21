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

"""Memory facade for plugins.

Lazy delegation over the unified memory graph (``encre.memdir.*``) and the
config entry so memory tool plugins stop importing those internals directly.
Attribute resolution is lazy: nothing is imported until a plugin actually
requests a symbol.

The user profile persists encrypted data and belongs to the product layer, so
it is exposed through :func:`build_profile_system`, which asks the kernel for
the host-registered profile provider.
"""

from __future__ import annotations

from typing import Any

from encre.pluginapi._resolver import delegate_dir, resolve_from_sources

_SOURCES: tuple[str, ...] = (
    "encre.memdir.layers",
    "encre.memdir.recall",
    "encre.memdir.judgment",
    "encre.memdir.system",
    "encre.memdir.age",
    "encre.memdir._memdir_models",
    "encre.improve.evolution.engine",
    "encre.config",
    "encre.paths",
)

_cache: dict = {}


def build_profile_system(memory_dir: str) -> Any:
    """Build the host user-profile system through the kernel provider.

    Raises:
        RuntimeError: When the embedding application registered no provider
            (bare harness).
    """
    from encre.kernel.services import create_profile

    return create_profile(memory_dir)


def __getattr__(name: str):
    return resolve_from_sources(name, _SOURCES, _cache)


def __dir__() -> list[str]:
    return delegate_dir(_SOURCES, _cache)
