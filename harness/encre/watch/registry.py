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

__doc__ = """Registry of watch providers (builtin kinds and plugin contributions).

Kinds are unique across owners. A plugin cannot replace a builtin or another
plugin's provider; re-registering the same kind from the same owner replaces
that owner's provider and returns an undo that restores the previous one.
"""

import threading
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger
from encre.watch.provider import WatchProvider, WatchTemplate

logger = get_logger(__name__)

__all__ = [
    "WatchProviderRegistry",
    "get_watch_provider_registry",
    "reset_watch_provider_registry",
]


class WatchProviderRegistry:
    """Thread-safe provider table keyed by ``provider.kind``."""

    def __init__(self) -> None:
        self._providers: dict[str, WatchProvider] = {}
        self._owners: dict[str, str] = {}
        self._builtin: set[str] = set()
        self._lock = threading.RLock()

    @staticmethod
    def _kind_of(provider: Any) -> str:
        kind = str(getattr(provider, "kind", "") or "").strip().lower()
        if not kind:
            raise ValueError("watch provider must declare a non-empty kind")
        if not callable(getattr(provider, "poll", None)):
            raise ValueError(f"watch provider {kind!r} must implement poll()")
        return kind

    def register(
        self,
        provider: WatchProvider,
        *,
        source: str = "",
        builtin: bool = False,
    ) -> Callable[[], None]:
        """Register *provider* and return an undo restoring the previous table."""
        kind = self._kind_of(provider)
        owner = str(source or ("builtin" if builtin else "unknown"))
        with self._lock:
            existing = self._providers.get(kind)
            existing_owner = self._owners.get(kind, "")
            if existing is not None and existing is not provider and existing_owner != owner:
                raise ValueError(f"watch kind {kind!r} is already registered by {existing_owner!r}")
            previous = existing
            previous_builtin = kind in self._builtin
            self._providers[kind] = provider
            self._owners[kind] = owner
            if builtin:
                self._builtin.add(kind)

        def _undo() -> None:
            with self._lock:
                if self._providers.get(kind) is not provider:
                    return
                if previous is None:
                    self._providers.pop(kind, None)
                    self._owners.pop(kind, None)
                    self._builtin.discard(kind)
                else:
                    self._providers[kind] = previous
                    self._owners[kind] = existing_owner
                    if previous_builtin:
                        self._builtin.add(kind)
                    else:
                        self._builtin.discard(kind)

        return _undo

    def get(self, kind: str) -> WatchProvider | None:
        """Return the provider registered for *kind*, or ``None``."""
        with self._lock:
            return self._providers.get(str(kind or "").strip().lower())

    def kinds(self) -> list[str]:
        """Return every registered watch kind, sorted."""
        with self._lock:
            return sorted(self._providers)

    def source_of(self, kind: str) -> str:
        """Return the owner label that registered *kind* ('' when unknown)."""
        with self._lock:
            return self._owners.get(str(kind or "").strip().lower(), "")

    @staticmethod
    def _template_rows(provider: WatchProvider, kind: str) -> list[dict[str, Any]]:
        raw = getattr(provider, "templates", None) or ()
        default_target_label = str(getattr(provider, "target_label", "target") or "target")
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for entry in raw if isinstance(raw, (list, tuple)) else ():
            if isinstance(entry, WatchTemplate):
                try:
                    data = entry.to_dict()
                except Exception:
                    continue
            elif isinstance(entry, dict):
                data = dict(entry)
            else:
                continue
            template_id = str(data.get("id") or "").strip().lower()
            if not template_id or template_id in seen:
                continue
            seen.add(template_id)
            params = data.get("params")
            try:
                interval = max(30.0, float(data.get("interval") or 300.0))
            except (TypeError, ValueError):
                interval = 300.0
            rows.append(
                {
                    "id": template_id,
                    "kind": kind,
                    "label": str(data.get("label") or template_id),
                    "description": str(data.get("description") or ""),
                    "category": str(data.get("category") or "general"),
                    "target": str(data.get("target") or ""),
                    "target_label": str(data.get("target_label") or default_target_label),
                    "params": dict(params) if isinstance(params, dict) else {},
                    "interval": interval,
                    "notify_policy": str(data.get("notify_policy") or "on_change"),
                    "tags": [str(tag) for tag in (data.get("tags") or []) if str(tag).strip()],
                }
            )
        return rows

    def templates(self) -> list[dict[str, Any]]:
        """Return JSON-safe subscription templates from every provider.

        Template ids are globally unique across kinds; the first registered
        kind wins when two providers declare the same template id.
        """
        with self._lock:
            providers = [(kind, self._providers[kind]) for kind in sorted(self._providers)]
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for kind, provider in providers:
            for row in self._template_rows(provider, kind):
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                rows.append(row)
        rows.sort(key=lambda row: (row["category"], row["id"]))
        return rows

    def template(self, template_id: str) -> dict[str, Any] | None:
        """Return one template descriptor by id, or ``None``."""
        wanted = str(template_id or "").strip().lower()
        if not wanted:
            return None
        for row in self.templates():
            if row["id"] == wanted:
                return row
        return None

    def specs(self) -> list[dict[str, Any]]:
        """Return JSON-safe metadata for every registered provider."""
        with self._lock:
            rows = []
            for kind in sorted(self._providers):
                provider = self._providers[kind]
                params_schema = getattr(provider, "params_schema", None)
                rows.append(
                    {
                        "kind": kind,
                        "label": str(getattr(provider, "label", "") or kind),
                        "description": str(getattr(provider, "description", "") or ""),
                        "target_label": str(
                            getattr(provider, "target_label", "target") or "target"
                        ),
                        "params_schema": dict(params_schema)
                        if isinstance(params_schema, dict)
                        else {},
                        "source": self._owners.get(kind, ""),
                        "builtin": kind in self._builtin,
                    }
                )
            return rows


_REGISTRY: WatchProviderRegistry | None = None
_REGISTRY_LOCK = threading.Lock()


def get_watch_provider_registry() -> WatchProviderRegistry:
    """Return the process-wide watch provider registry."""
    global _REGISTRY
    with _REGISTRY_LOCK:
        if _REGISTRY is None:
            _REGISTRY = WatchProviderRegistry()
        return _REGISTRY


def reset_watch_provider_registry() -> None:
    """Replace the process-wide registry (test isolation)."""
    global _REGISTRY
    with _REGISTRY_LOCK:
        _REGISTRY = WatchProviderRegistry()
