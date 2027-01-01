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

__doc__ = """Firmiana session namespace: storage routing for Firmiana-owned sessions.

Firmiana keeps its own session trees under ``<data>/firmiana/`` instead of
the global ``<data>/sessions/`` pool, while still using the one canonical
session manager and on-disk session format:

``<data>/firmiana/firmiana-main/``
    The resident personal-agent conversation.
``<data>/firmiana/autonomy-*``
    Unattended self-run records produced through the same session format.
``<data>/firmiana/firmiana-task-*``
    Firmiana-origin scheduled-task runs, routed here by the generic scheduler
    metadata contract so they keep Firmiana's storage and authority scope.

The directory also holds Firmiana's small JSON/JSONL state files
(``profile.json``, ``goals.json``, ``activity.jsonl``, ``grants.json``,
``audit.jsonl``); session consumers skip non-session entries.  Routing is
published to the harness through the generic ``session.storage_root`` /
``session.storage_roots`` host hooks -- the harness never hardcodes Firmiana.
"""

from pathlib import Path

from encre_agent.firmiana.constants import (
    AUTONOMY_SESSION_PREFIX,
    FIRMIANA_SESSION_ID,
    FIRMIANA_STORE_NAME,
    FIRMIANA_TASK_SESSION_PREFIX,
)
from encre_agent.paths import get_data_dir

__all__ = [
    "firmiana_sessions_dir",
    "is_firmiana_session",
    "session_storage_root",
    "session_storage_roots",
]


def is_firmiana_session(session_id: str) -> bool:
    """Return ``True`` when *session_id* belongs in the Firmiana namespace.

    Covers the resident ``firmiana-main`` thread, every ``autonomy-*``
    self-run record and every ``firmiana-task-*`` scheduled-task run.
    """
    sid = str(session_id or "")
    return sid == FIRMIANA_SESSION_ID or sid.startswith(
        (AUTONOMY_SESSION_PREFIX, FIRMIANA_TASK_SESSION_PREFIX)
    )


def firmiana_sessions_dir(*, ensure: bool = True) -> Path:
    """Return ``<data>/firmiana`` -- Firmiana's dedicated session root."""
    return get_data_dir(FIRMIANA_STORE_NAME, ensure=ensure)


def session_storage_root(session_id: str) -> str:
    """Hook ``session.storage_root``: route Firmiana sessions to ``firmiana``."""
    return FIRMIANA_STORE_NAME if is_firmiana_session(session_id) else ""


def session_storage_roots() -> list[str]:
    """Hook ``session.storage_roots``: extra namespace holding sessions."""
    return [FIRMIANA_STORE_NAME]
