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

__doc__ = """Device context provider framework.

A :class:`DeviceProvider` abstracts a single device-information source
(platform, hardware, GPU, display, network, location, sensor, battery).
Providers are pure read-only collectors that return a small JSON-safe
``dict`` describing one facet of the machine.  They run at agent startup
(or from cache) and their results feed the L1 catalog injected into the
system prompt, plus the L2 ``device_*`` tools that fetch details on demand.

Every provider must be defensive: catch its own exceptions and return
``None`` (or ``{}``) on failure so a missing platform API never breaks
agent startup.
"""

import asyncio
import functools
import inspect
from abc import ABC, abstractmethod
from typing import Any


class DeviceProvider(ABC):
    """Base class for a single device-information collector.

    Subclasses set ``name`` (unique across the registry), ``sensitive``
    (whether the data requires explicit user consent / ``ask`` permission),
    and implement :meth:`collect` to return a JSON-safe ``dict`` describing
    the facet.  ``ready()`` reports whether the platform backend is usable.

    Every subclass's :meth:`collect` and :meth:`collect_async` are wrapped
    with the app-wide device permission check, so a disabled category can
    never leak data even when a plugin or tool instantiates a provider
    directly instead of going through :class:`DeviceContextManager`.
    """

    name: str = ""
    sensitive: bool = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        for method_name in ("collect", "collect_async"):
            method = cls.__dict__.get(method_name)
            if method is None or getattr(method, "_encre_device_guarded", False):
                continue
            if inspect.iscoroutinefunction(method):

                @functools.wraps(method)
                async def _guarded_async(
                    self: Any, *args: Any, __method: Any = method, **kw: Any
                ) -> Any:
                    if not self.permission_allowed():
                        return None
                    return await __method(self, *args, **kw)

                _guarded_async._encre_device_guarded = True  # type: ignore[attr-defined]
                setattr(cls, method_name, _guarded_async)
            else:

                @functools.wraps(method)
                def _guarded_sync(self: Any, *args: Any, __method: Any = method, **kw: Any) -> Any:
                    if not self.permission_allowed():
                        return None
                    return __method(self, *args, **kw)

                _guarded_sync._encre_device_guarded = True  # type: ignore[attr-defined]
                setattr(cls, method_name, _guarded_sync)

    def permission_allowed(self) -> bool:
        """Return whether this provider's category is enabled app-wide."""
        try:
            from encre.device.permissions import is_device_provider_allowed

            return is_device_provider_allowed(self.name)
        except Exception:
            return False

    @abstractmethod
    def collect(self) -> dict[str, Any] | None:
        """Collect this facet of device information.

        Returns:
            A JSON-safe dict, or ``None`` if the source is unavailable.
        """

    async def collect_async(self) -> dict[str, Any] | None:
        """Async variant of :meth:`collect`.

        The default implementation offloads the synchronous :meth:`collect`
        to a thread-pool executor so it never blocks the event loop.  Providers
        that have a native async API (e.g. WinRT) override this to ``await``
        it directly.
        """
        return await asyncio.to_thread(self.collect)

    def ready(self) -> bool:
        """Return True if the provider's backend is available on this host."""
        return True
