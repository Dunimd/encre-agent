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

"""Lazy attribute delegation shared by the SDK facade submodules.

Facade submodules list their backing source modules and resolve unknown
attributes by searching those sources in order, caching the first hit.
This keeps every facade a single re-export implementation (no duplicated
wrappers) and defers heavy imports until an attribute is actually
requested.
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any


_REGISTERED_SOURCES: dict[str, tuple[str, ...]] = {}


def register_sources(key: str, sources: tuple[str, ...]) -> None:
    """Register host-provided backing modules for a facade key.

    The harness facade stays free of product imports: the product entry point
    registers the modules that implement its side of the frozen plugin API.
    """
    _REGISTERED_SOURCES[key] = tuple(sources)


def resolve_registered(key: str, name: str, cache: dict[str, Any]) -> Any:
    """Resolve *name* from the sources registered for *key*."""
    return resolve_from_sources(name, _REGISTERED_SOURCES.get(key, ()), cache)


def registered_dir(key: str, cache: dict[str, Any]) -> list[str]:
    """Return public names exposed by the sources registered for *key*."""
    return delegate_dir(_REGISTERED_SOURCES.get(key, ()), cache)


def resolve_from_sources(
    name: str,
    sources: tuple[str, ...],
    cache: dict[str, Any],
) -> Any:
    """Resolve *name* against *sources*, returning the first match.

    Results are memoized in *cache*.  Raises ``AttributeError`` when no
    source module exposes the attribute.
    """
    if name in cache:
        return cache[name]
    for path in sources:
        module = importlib.import_module(path)
        try:
            value = getattr(module, name)
        except AttributeError:
            continue
        cache[name] = value
        return value
    raise AttributeError(f"module has no attribute {name!r}")


def delegate_dir(sources: tuple[str, ...], cache: dict[str, Any]) -> list[str]:
    """Return the union of public attribute names across *sources*."""
    names: set[str] = set(cache)
    for path in sources:
        module: ModuleType = importlib.import_module(path)
        names.update(n for n in vars(module) if not n.startswith("_"))
    return sorted(names)
