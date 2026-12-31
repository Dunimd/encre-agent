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

__doc__ = """Capability seams for the agent loop.

A *seam* is a named capability with one interface, one built-in provider and
any number of consumers.  The registry owns the provider table; consumers hold
a :class:`ServiceRef` instead of a concrete object, so swapping a provider
takes effect immediately on every consumer without re-wiring the loop.

The built-in providers registered by ``encre.loop.wiring`` keep the historical
behaviour byte-for-byte -- this module only changes *how* the loop obtains its
collaborators, not what they do.

Seam names are stable, dotted identifiers (``"compact.engine"``,
``"compact.pipeline"``, ``"context.compiler"``, ``"prompt.builder"``,
``"rollback.git"``).  Replacement is last-writer-wins and reversible through
the returned undo callable.
"""


from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)


class ServiceRegistry:
    """Holds the loop's swappable providers keyed by a dotted seam name."""

    def __init__(self) -> None:
        self._providers: dict[str, Any] = {}
        self._builtin: set[str] = set()
        self._listeners: list[Callable[[str, Any], None]] = []

    def register(
        self, name: str, provider: Any, *, builtin: bool = False,
    ) -> Any:
        """Register ``provider`` under ``name`` and return it.

        Re-registering a name replaces the previous provider.  ``builtin``
        marks the historical default so a diagnostic can tell a stock
        installation from a customised one.
        """
        key = self._normalise(name)
        previous = self._providers.get(key)
        self._providers[key] = provider
        if builtin:
            self._builtin.add(key)
        if previous is not None and previous is not provider:
            logger.info("replaced provider %r", key)
            for listener in tuple(self._listeners):
                try:
                    listener(key, provider)
                except Exception:
                    logger.debug("listener for %r failed", key, exc_info=True)
        return provider

    def resolve(self, name: str, default: Any = None) -> Any:
        """Return the provider registered under ``name`` (``default`` if absent)."""
        return self._providers.get(self._normalise(name), default)

    def require(self, name: str) -> Any:
        """Return the provider under ``name`` or raise ``KeyError``."""
        key = self._normalise(name)
        try:
            return self._providers[key]
        except KeyError:
            raise KeyError(f"service {key!r} is not registered") from None

    def has(self, name: str) -> bool:
        """Return whether ``name`` has a provider."""
        return self._normalise(name) in self._providers

    def names(self) -> list[str]:
        """Return every registered seam name, sorted."""
        return sorted(self._providers)

    def builtin_names(self) -> list[str]:
        """Return the seam names still served by their built-in provider."""
        return sorted(
            key for key in self._builtin
            if key in self._providers
        )

    def snapshot(self) -> dict[str, Any]:
        """Return a shallow copy of the provider table."""
        return dict(self._providers)

    def ref(self, name: str) -> ServiceRef:
        """Return a live reference that always resolves to the current provider."""
        return ServiceRef(self, self._normalise(name))

    def replace(self, name: str, provider: Any) -> Callable[[], None]:
        """Replace a provider and return an undo callable restoring the previous one.

        Replacing an unregistered seam registers it and the undo removes it.
        """
        key = self._normalise(name)
        previous = self._providers.get(key)
        self.register(key, provider)

        def _undo() -> None:
            if previous is None:
                self._providers.pop(key, None)
            else:
                self.register(key, previous)

        return _undo

    def subscribe(self, listener: Callable[[str, Any], None]) -> Callable[[], None]:
        """Observe provider replacements; returns an unsubscribe callable."""
        self._listeners.append(listener)

        def _unsubscribe() -> None:
            try:
                self._listeners.remove(listener)
            except ValueError:
                logger.debug("service registry listener was already removed")

        return _unsubscribe

    @staticmethod
    def _normalise(name: str) -> str:
        key = str(name or "").strip()
        if not key:
            raise ValueError("service name must be a non-empty string")
        return key


class ServiceRef:
    """A live, read-through reference to one registered provider.

    Consumers (the loop phases) keep their existing attribute names; reading a
    member of a ref delegates to whatever provider is registered right now.
    This is what makes a mid-session provider swap take effect without
    re-wiring, and why the loop never needs to rebind its collaborators.
    """

    __slots__ = ("_name", "_registry")

    def __init__(self, registry: ServiceRegistry, name: str) -> None:
        object.__setattr__(self, "_registry", registry)
        object.__setattr__(self, "_name", name)

    @property
    def service_name(self) -> str:
        """The seam name this reference resolves."""
        return self._name

    def target(self) -> Any:
        """Return the provider object currently serving the seam."""
        return self._registry.require(self._name)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._registry.require(self._name), item)

    def __setattr__(self, key: str, value: Any) -> None:
        setattr(self._registry.require(self._name), key, value)

    def __repr__(self) -> str:
        provider = self._registry.resolve(self._name)
        return f"ServiceRef({self._name!r} -> {type(provider).__name__})"
