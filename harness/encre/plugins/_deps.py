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

__doc__ = """Shared dependency-constraint helpers for the plugin registry.

A pure leaf (stdlib only) used by BOTH the discovery and activation
collaborators, so it lives apart from either to keep the dependency
arrows one-way.  Owns version-string parsing (``_version_tuple``),
dependency-spec parsing (``_parse_dependency``), constraint evaluation
(``_dependency_satisfied``) and engine-requirement checking
(``_engine_satisfied``).
"""


from typing import Any

from encre.plugins.types import PluginSource


def _version_tuple(version: str) -> tuple[int, ...]:
    """Parse a version string into a comparable int tuple ("0.5.0" -> (0, 4, 3))."""
    parts: list[int] = []
    for chunk in version.strip().split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    return tuple(parts) if parts else (0,)


def _parse_dependency(spec: Any) -> tuple[str, str, str] | None:
    """Parse ``name`` or ``name>=1.2`` into ``(name, op, version)``.

    A bare name means "installed and activated", no version constraint.
    Malformed constraints are rejected by the caller (fail-closed).
    """
    text = str(spec or "").strip()
    if not text:
        return None
    for op in (">=", "<=", "==", "!=", ">", "<", "~=", "^"):
        if op in text:
            name, _, version = text.partition(op)
            name, version = name.strip(), version.strip()
            if not name or not version:
                return None
            return name, op, version
    return text, "", ""


def _dependency_satisfied(op: str, wanted: str, actual: str) -> bool:
    a, w = _version_tuple(actual), _version_tuple(wanted)
    if not op:
        return True
    if op == ">=":
        return a >= w
    if op == "<=":
        return a <= w
    if op == "==":
        return a == w
    if op == "!=":
        return a != w
    if op == ">":
        return a > w
    if op == "<":
        return a < w
    if op == "~=":
        # Compatible release: same leading component, at least wanted.
        return a >= w and a[: max(1, len(w) - 1)] == w[: max(1, len(w) - 1)]
    if op == "^":
        return a >= w and a[0] == w[0]
    return False


def _engine_satisfied(spec: str, current: str) -> bool:
    """Check a manifest engine spec (``>=0.4``, ``0.5.0``, ``>0.3``...) against *current*.

    Supported operators: ``>=`` (default when omitted), ``>``, ``==``.
    Malformed specs are treated as satisfied (fail-open) so a typo in a
    manifest cannot brick an otherwise working plugin.
    """
    spec = (spec or "").strip()
    if not spec:
        return True
    try:
        if spec.startswith(">="):
            return _version_tuple(current) >= _version_tuple(spec[2:])
        if spec.startswith(">"):
            return _version_tuple(current) > _version_tuple(spec[1:])
        if spec.startswith("=="):
            return _version_tuple(current) == _version_tuple(spec[2:])
        return _version_tuple(current) >= _version_tuple(spec)
    except Exception:
        return True


def _tier_to_source(tier: str) -> PluginSource:
    """Map an EA package tier (from ``[tool.ea]`` metadata) to a plugin source.

    * ``mandatory``      -> MANDATORY  (bundled auto-activation tier; grants
      no extra privileges — a plugin declaring it can still be disabled,
      deactivated, and uninstalled like any other)
    * ``system-default`` -> BUNDLED    (ships with app, can be uninstalled)
    * anything else      -> INSTALLED  (user / third-party, pip-managed)
    """
    if tier == "mandatory":
        return PluginSource.MANDATORY
    if tier == "system-default":
        return PluginSource.BUNDLED
    return PluginSource.INSTALLED
