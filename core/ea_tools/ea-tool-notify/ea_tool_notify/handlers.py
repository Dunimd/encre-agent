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

__doc__ = """Async execution dispatch for the ``notify`` tool."""


import asyncio
from collections.abc import Callable
from typing import Any

from ea_tool_notify.backends import (
    send_connector,
    send_desktop,
    send_webhook,
)
from ea_tool_notify.constants import SUPPORTED_ACTIONS

_SYNC_BACKENDS: dict[str, Callable[[dict[str, Any]], str]] = {
    "webhook": send_webhook,
    "desktop": send_desktop,
}


async def execute_notify(**kwargs: Any) -> str:
    """Dispatch a notification to the backend selected by ``action``."""
    action = str(kwargs.get("action", "") or "").strip()
    if action == "connector":
        return await send_connector(kwargs)
    backend = _SYNC_BACKENDS.get(action)
    if backend is None:
        return f"Unknown action: {action}. Supported: {', '.join(SUPPORTED_ACTIONS)}"
    return await asyncio.to_thread(backend, kwargs)
