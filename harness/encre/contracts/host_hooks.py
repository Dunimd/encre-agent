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

__doc__ = """Host hook registry: generic extension points a host layer fills.

The base package never names a host-layer concept.  Where a generic
capability needs a host-provided answer -- a per-session prompt brief, a
session tool policy, a self-run brief, a control-surface session, host
actions on the manage tool -- the base calls :func:`call_host_hook`; the
host layer (for example ``core/encre_agent``) registers its provider at load
time through :func:`register_host_hook`.  Dependency direction stays one-way::

    product layer -> base contracts

Self-evolution scheduling and skill verification are harness-internal (the
autonomy governor and the learning engine) and therefore need no hook.

Hook names are capability-level.  The contract vocabulary:

``session.prompt_brief``
    ``(session_id: str, *, agent_mode: str, has_stable_profile: bool) -> str``
    Extra background brief for one conversation's system prompt.
``session.tool_policy``
    ``(session_id: str, tool_name: str) -> str``
    Denial reason for one tool call in a session (``""`` allows).
``session.storage_root``
    ``(session_id: str) -> str``
    Logical storage namespace for one session's tree (default ``sessions``).
``session.storage_roots``
    ``() -> list[str]``
    Extra logical namespaces that may hold session trees besides ``sessions``.
``evolution.self_run_brief``
    ``() -> str``
    Brief prepended to an unattended self-run plan's prompt.
``evolution.control_surface_session``
    ``() -> str``
    Session id that receives evolution control-request surface notices.
``manage.host_actions``
    ``() -> dict[str, dict]``
    Extra manage-tool actions contributed by the host layer. Each handler takes
    ``(loop, kwargs)`` and returns a string, or an awaitable resolving to one;

Every provider is optional: with no host loaded (a harness-only run) each
lookup returns its default and the base behaves as a generic framework.
"""

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "call_host_hook",
    "host_hook",
    "register_host_hook",
    "unregister_host_hook",
]

_HOOKS: dict[str, Callable[..., Any]] = {}
_LOCK = threading.Lock()


def register_host_hook(name: str, provider: Callable[..., Any]) -> None:
    """Register the host provider for one capability hook.

    A later registration replaces the previous provider, so the hook always
    resolves to exactly one canonical implementation (no chained wrappers).

    Args:
        name: Capability-level hook name (see module docstring).
        provider: Callable invoked by :func:`call_host_hook`.
    """
    key = str(name or "").strip()
    if not key or not callable(provider):
        return
    with _LOCK:
        _HOOKS[key] = provider


def unregister_host_hook(
    name: str, provider: Callable[..., Any] | None = None
) -> None:
    """Remove one hook registration (only when it still points at *provider*)."""
    key = str(name or "").strip()
    with _LOCK:
        current = _HOOKS.get(key)
        if current is None:
            return
        if provider is not None and current is not provider:
            return
        _HOOKS.pop(key, None)


def host_hook(name: str) -> Callable[..., Any] | None:
    """Return the registered provider for *name*, or ``None`` when unset."""
    with _LOCK:
        return _HOOKS.get(str(name or "").strip())


def call_host_hook(
    name: str,
    *args: Any,
    default: Any = None,
    **kwargs: Any,
) -> Any:
    """Invoke the host provider registered for *name* and return its value.

    A missing provider or a provider exception degrades to *default*: a host
    fault never breaks the base turn, policy check or engine start.
    """
    provider = host_hook(name)
    if provider is None:
        return default
    try:
        return provider(*args, **kwargs)
    except Exception:
        logger.debug("provider failed: %s", name, exc_info=True)
        return default
