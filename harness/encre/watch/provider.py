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

__doc__ = """Generic watch-source extension contract shared by the harness.

A watch provider turns one external source (a URL, an RSS/Atom feed, a
plugin-owned API such as a GitHub repository) into a comparable observation:
an opaque fingerprint plus an optional human summary and provider state.
The content-watch engine owns scheduling, persistence and change detection;
providers own only "how to observe one source".
"""

from dataclasses import dataclass, field
from typing import Any

__all__ = ["WatchObservation", "WatchProvider", "WatchTemplate"]


@dataclass(frozen=True)
class WatchTemplate:
    """A reusable, one-call subscription preset contributed by a provider.

    Templates let a personal agent subscribe to a well-known source (a public
    feed, a category preset, or a repository scope) without knowing provider
    params.  ``target`` may be empty for presets that still need the user's
    own target (for example ``owner/repo``); otherwise ``add(template_id=...)``
    can run with no arguments beyond the template id.
    """

    id: str
    label: str
    description: str = ""
    category: str = "general"
    target: str = ""
    target_label: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    interval: float = 300.0
    notify_policy: str = "on_change"
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe descriptor (kind is injected by the registry)."""
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "category": self.category,
            "target": self.target,
            "target_label": self.target_label,
            "params": dict(self.params),
            "interval": float(self.interval),
            "notify_policy": self.notify_policy,
            "tags": list(self.tags),
        }


@dataclass
class WatchObservation:
    """One observation of a watched target returned by a provider."""

    fingerprint: str
    summary: str = ""
    state: dict[str, Any] = field(default_factory=dict)


class WatchProvider:
    """Base contract for a watch source contributed by a plugin or builtin.

    Subclasses declare identity metadata as class attributes and implement
    :meth:`poll`. The engine calls ``poll`` with the previous provider
    ``state`` and stores the new ``state`` returned in the observation.
    """

    kind: str = ""
    label: str = ""
    description: str = ""
    target_label: str = "target"
    params_schema: dict[str, Any] = {}
    templates: tuple[WatchTemplate, ...] = ()

    def validate(self, target: str, params: dict[str, Any]) -> None:
        """Validate target and params before a watcher is stored.

        The default checks a non-empty target and the ``required`` list of
        ``params_schema``. Providers may override for tighter validation.
        """
        if not str(target or "").strip():
            raise ValueError(f"target is required for watch kind {self.kind!r}")
        if not isinstance(params, dict):
            raise ValueError("params must be an object")
        required = (
            self.params_schema.get("required") if isinstance(self.params_schema, dict) else None
        )
        if isinstance(required, list):
            for key in required:
                value = params.get(key)
                if key not in params or value is None or value == "":
                    raise ValueError(f"parameter {key!r} is required for watch kind {self.kind!r}")

    async def poll(
        self,
        *,
        target: str,
        params: dict[str, Any],
        state: dict[str, Any],
    ) -> WatchObservation:
        """Observe *target* once and return its current fingerprint/summary."""
        raise NotImplementedError
