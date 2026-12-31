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

__doc__ = """Persistent snapshot of installed-plugin lifecycle states.

The market's installed tab and the settings plugin panel need this list as soon
as the window opens. Building it requires plugin discovery (hundreds of module
imports in the worst case), so the last authoritative snapshot is persisted here
and replayed on connect; the live snapshot replaces it once warmup finishes.
This is the plugin analogue of the session index: a fast read of known state
instead of a rescan.
"""

import json
from typing import Any

from encre.logging_config import get_logger
from encre_agent.paths import get_data_dir
from encre.capabilities.fs import write_text

logger = get_logger(__name__)

_CACHE_NAME = "cache.json"


def _path():
    """Return the path of the persisted snapshot under the data tree."""
    return get_data_dir("plugins", "state", _CACHE_NAME, ensure=False)


def read_plugin_states() -> list[dict[str, Any]] | None:
    """Return the last persisted plugin snapshot, or ``None`` when absent.

    Returns:
        The list of plugin state dicts from the cached document, or ``None``
        when the cache is missing, unreadable, or not a list.
    """
    try:
        raw = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    plugins = raw.get("plugins") if isinstance(raw, dict) else None
    return plugins if isinstance(plugins, list) else None


def _has_visible_plugin(plugins: list[dict[str, Any]]) -> bool:
    """True when at least one state is a user-visible (non-hidden) plugin."""
    return any(not entry.get("hidden") for entry in plugins if isinstance(entry, dict))


def write_plugin_states(plugins: list[dict[str, Any]]) -> None:
    """Persist an authoritative snapshot atomically.

    An empty list is ignored: the first post-warmup broadcast can be empty in a
    broken registry, and overwriting a good cache with it would make the next
    launch's market start empty.  A snapshot that contains only hidden
    mandatory built-ins is rejected the same way once the cache already holds a
    non-hidden plugin: that shape means discovery/warmup degraded, not that the
    user's installed plugins vanished, and replaying it on connect would blank
    the market.

    Writes to a temporary sibling file and renames it into place so a crash
    mid-write cannot leave a truncated cache behind. Failures are logged and
    swallowed — a stale snapshot only degrades to a rescan on next launch.

    Args:
        plugins: The list of plugin state dicts to persist.
    """
    if not plugins:
        return
    if not _has_visible_plugin(plugins):
        logger.debug(
            "plugin_state_cache: ignoring hidden-only snapshot of %d plugin(s)",
            len(plugins),
        )
        return
    try:
        write_text(
            _path(),
            json.dumps({"version": 1, "plugins": plugins}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as exc:
        logger.debug("plugin_state_cache: write failed: %s", exc)
