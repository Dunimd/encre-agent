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

__doc__ = """Install the Firmiana domain onto the harness host-hook contract.

The harness owns the generic capabilities (including the self-evolution
autonomy governor and skill verification, which are harness-internal and need
no hook).  Every Firmiana answer that depends on the product layer -- the
session prompt brief, the session tool policy, the unattended self-run brief,
the control-surface session, the goal/session watch duty and the manage-tool
host actions -- is registered here when the product layer loads this package.
Installation is idempotent and runs once per process.
"""

import threading
from typing import Any

from encre.contracts.host_hooks import register_host_hook

from encre_agent.firmiana import authority as _authority  # noqa: F401 - registers the path policy
from encre_agent.firmiana import oversight
from encre_agent.firmiana import persona
from encre_agent.firmiana import sessions as _sessions

__all__ = ["install_host_hooks"]

_INSTALLED = False
_INSTALL_LOCK = threading.Lock()


def _control_surface_session() -> str:
    """Hook ``evolution.control_surface_session``: the Firmiana thread id."""
    from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID

    return FIRMIANA_SESSION_ID


def install_host_hooks() -> None:
    """Register every Firmiana host hook once (idempotent)."""
    global _INSTALLED
    with _INSTALL_LOCK:
        if _INSTALLED:
            return
        _INSTALLED = True
    register_host_hook("session.prompt_brief", persona.session_brief)
    register_host_hook("session.tool_policy", _authority.session_tool_policy)
    register_host_hook("session.storage_root", _sessions.session_storage_root)
    register_host_hook("session.storage_roots", _sessions.session_storage_roots)
    register_host_hook("evolution.self_run_brief", persona.self_run_brief)
    register_host_hook("evolution.control_surface_session", _control_surface_session)
    register_host_hook("evolution.watch_due", oversight.watch_due)
    register_host_hook("manage.host_actions", _manage_host_actions)


def _manage_host_actions() -> dict[str, Any]:
    """Hook ``manage.host_actions``: Firmiana's verbs on the base manage tool."""
    from encre_agent.firmiana.actions import manage_host_actions

    return manage_host_actions()
