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

__doc__ = """Process and runtime-status helpers for the gateway.

Two utilities live here:

- Scoped identity locking so two platform adapters (IRC nick, LINE token, ...)
  cannot claim the same identity inside one process.
- Runtime status parsing backing the /api/status and /v1/ready endpoints.
"""


import threading
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger

logger = get_logger(__name__)

# ----------------------------------------------------------------------
# Scoped identity locks (per-platform, per-identity)
# ----------------------------------------------------------------------

# Process-wide lock table: platform -> {lock_key -> threading.Event}.
# Prevents two adapter instances from claiming the same identity (e.g. IRC
# nickname, LINE channel access token) within one process.
_lock_table: dict[str, dict[str, threading.Event]] = {}
_table_lock = threading.Lock()


def _get_lock(platform: str, lock_key: str) -> threading.Event:
    """Return the per-identity event for *lock_key*, creating it on first use.

    Args:
        platform: Platform tag grouping the identity (e.g. ``"irc"``).
        lock_key: Identity string within that platform.
    """
    with _table_lock:
        if platform not in _lock_table:
            _lock_table[platform] = {}
        if lock_key not in _lock_table[platform]:
            _lock_table[platform][lock_key] = threading.Event()
        return _lock_table[platform][lock_key]


def acquire_scoped_lock(platform: str, lock_key: str, timeout: float = 10) -> bool:
    """Try to acquire an exclusive identity lock.

    Two adapter instances sharing the same identity (e.g. IRC nick on one
    network, LINE token) must not run concurrently -- the server will reject
    or flap the duplicate connection.  This lock is process-wide because the
    competing instances are always on the same host.

    Args:
        platform: Platform tag (e.g. ``"irc"``, ``"line"``).
        lock_key: Identity string (e.g. ``"server:9000:nick"``, token hash).
        timeout: Seconds to wait before giving up.

    Returns:
        ``True`` if the lock was acquired, ``False`` if another instance holds
        it.
    """
    ev = _get_lock(platform, lock_key)
    if ev.is_set():
        return False
    acquired = ev.wait(timeout=timeout)
    if not acquired:
        # The wait timed out; report acquired only if the event is still clear.
        return ev.is_set() is False
    # Re-check: a competing thread may have set the event after our earlier check.
    if not ev.is_set():
        ev.set()
        return True
    return False


def release_scoped_lock(platform: str, lock_key: str) -> None:
    """Release an acquired identity lock.

    Args:
        platform: Platform tag of the lock.
        lock_key: Identity string of the lock.
    """
    ev = _get_lock(platform, lock_key)
    ev.clear()


# ----------------------------------------------------------------------
# Runtime status parsed from the gateway loop's shared runtime.json
# ----------------------------------------------------------------------


def read_runtime_status(runtime_path: str | Path | None = None) -> dict[str, Any] | None:
    """Read the gateway runtime status JSON from disk.

    The gateway loop writes this file on every state transition so external
    tools (and the /v1/ready endpoint) can inspect gateway state without
    calling into the process.

    Args:
        runtime_path: Path to the runtime JSON file.  Defaults to
            ``<data_dir>/runtime.json``.

    Returns:
        The parsed dict, or ``None`` if the file is missing or corrupt.
    """
    if runtime_path is None:
        from encre_agent.paths import get_data_dir

        runtime_path = get_data_dir("gateway") / "runtime.json"
    path = Path(runtime_path)
    try:
        text = path.read_text(encoding="utf-8")
        import json

        return json.loads(text)
    except (OSError, ValueError, ImportError):
        return None


def parse_active_agents(value: Any) -> int:
    """Coerce a runtime ``active_agents`` value to a non-negative int.

    Args:
        value: The raw value, typically an int or numeric string.

    Returns:
        The count clamped at zero; ``0`` for unparseable input.
    """
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, str):
        try:
            return max(0, int(value))
        except (ValueError, TypeError):
            return 0
    return 0


def derive_gateway_busy(
    gateway_running: bool,
    gateway_state: str | None,
    active_agents: int,
) -> bool:
    """Return whether the gateway is actively processing work.

    A gateway is "busy" when it is running, not draining, and has at least one
    active agent turn in flight.

    Args:
        gateway_running: Whether the gateway process is up.
        gateway_state: The current gateway lifecycle state string.
        active_agents: Number of agent turns currently in flight.

    Returns:
        ``True`` when the gateway is accepting and executing agent work.
    """
    if not gateway_running:
        return False
    if gateway_state in ("draining", "stopping", "exited", "crashed"):
        return False
    return active_agents > 0


def derive_gateway_drainable(
    gateway_running: bool,
    gateway_state: str | None,
) -> bool:
    """Return whether the gateway will accept new connections.

    Used by /v1/ready to signal whether the gateway accepts new work.  It is
    drainable when running and not in a draining/stopping state.

    Args:
        gateway_running: Whether the gateway process is up.
        gateway_state: The current gateway lifecycle state string.

    Returns:
        ``True`` when new work will be accepted.
    """
    if not gateway_running:
        return False
    return gateway_state not in ("draining", "stopping")
