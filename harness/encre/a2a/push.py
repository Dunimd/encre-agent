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

__doc__ = """Push-notification delivery for A2A task state transitions."""


from collections.abc import Awaitable, Callable
from typing import Any

from encre.capabilities import net as _net
from encre.logging_config import get_logger

from .models import PushNotificationConfig

logger = get_logger(__name__)

PushSender = Callable[[PushNotificationConfig, dict[str, Any]], Awaitable[None]]


async def send_push_notification(
    config: PushNotificationConfig,
    payload: dict[str, Any],
    *,
    http_client: Any = None,
    timeout: float = 10.0,
) -> None:
    """POST a task payload to one push target.

    A configured ``token`` is sent as ``Authorization: Bearer <token>``; custom
    ``authentication`` schemes may be forwarded through ``X-A2A-Authentication``.
    Delivery failures are logged by the caller and never fail the task itself.
    """
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-A2A-Notification": "task-update",
    }
    if config.token:
        headers["Authorization"] = f"Bearer {config.token}"
    if config.authentication:
        headers["X-A2A-Authentication"] = str(config.authentication.get("scheme") or "custom")
    if http_client is not None:
        response = await http_client.post(config.url, json=payload, headers=headers)
        response.raise_for_status()
        return
    response = await _net.request(
        "POST",
        config.url,
        json_body=payload,
        headers=headers,
        timeout=timeout,
    )
    if response.status >= 400:
        raise RuntimeError(f"push endpoint returned HTTP {response.status}")


__all__ = ["PushSender", "send_push_notification"]