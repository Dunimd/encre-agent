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

__doc__ = """Host extension registry shared by the host layer and plugin SDK.

The host layer (product composition code) registers optional backing module
candidates and owned namespaces here through the base contract instead of
importing the plugin SDK.  The SDK resolver reads this registry lazily when a
plugin accesses an optional facade export, so dependency direction stays
one-way:

    product layer -> base contracts <- plugin SDK -> plugins

Neither the base package nor the product layer imports ``encre.pluginapi``.
"""

__all__ = [
    "host_owns_namespace",
    "register_host_namespaces",
    "register_host_sources",
    "registered_host_sources",
]

_REGISTERED_SOURCES: dict[str, tuple[str, ...]] = {}
_OWNED_NAMESPACES: set[str] = {"encre"}


def register_host_sources(key: str, sources: tuple[str, ...]) -> None:
    """Record host-layer module candidates for an optional SDK group.

    Args:
        key: Logical source group name (for example ``"gateway"``).
        sources: Absolute dotted module names searched in order.
    """
    merged = list(_REGISTERED_SOURCES.get(key, ()))
    for src in sources:
        if src not in merged:
            merged.append(src)
    if merged:
        _REGISTERED_SOURCES[key] = tuple(merged)


def registered_host_sources(key: str) -> tuple[str, ...]:
    """Return the registered module candidates for source group *key*."""
    return _REGISTERED_SOURCES.get(str(key), ())


def register_host_namespaces(namespaces: tuple[str, ...]) -> None:
    """Register host-owned top-level module namespaces for facade sealing."""
    for namespace in namespaces:
        root = namespace.strip().split(".", 1)[0]
        if root and root.isidentifier():
            _OWNED_NAMESPACES.add(root)


def host_owns_namespace(module: str) -> bool:
    """Return whether *module* belongs to a host-owned namespace."""
    return any(
        module == root or module.startswith(root + ".")
        for root in _OWNED_NAMESPACES
    )