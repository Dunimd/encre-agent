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

"""Shared bind constants, close error and requirement checks for the QQ Bot connector package."""




import os


from encre.pluginapi import PlatformConfig
from encre.pluginapi.system import get_logger


logger = get_logger(__name__)

QQ_BIND_BASE_URL = "https://q.qq.com"

EP_CREATE_BIND_TASK = "/lite/create_bind_task"

EP_POLL_BIND_RESULT = "/lite/poll_bind_result"

QQ_BIND_CONNECT_URL = "https://q.qq.com/qqbot/openclaw/connect.html?task_id={task_id}&_wv=2"

QQ_BIND_TIMEOUT_SECONDS = 10.0

QQ_BIND_STATUS_NONE = 0

QQ_BIND_STATUS_PENDING = 1

QQ_BIND_STATUS_COMPLETED = 2

QQ_BIND_STATUS_EXPIRED = 3


def check_qq_requirements() -> bool:
    """Check if QQ runtime dependencies are available.

    aiohttp and httpx are imported at module level, so ImportError on startup if
    missing. This function is kept for interface compatibility with the
    platform_registry.check_fn contract.
    """
    return True


def _validate_qq_config(config: PlatformConfig) -> bool:
    """Validate QQ Bot configuration."""
    extra = config.extra or {}
    app_id = str(extra.get("app_id") or os.getenv("QQ_APP_ID", "")).strip()
    client_secret = str(extra.get("client_secret") or os.getenv("QQ_CLIENT_SECRET", "")).strip()
    return bool(app_id and client_secret)


class QQCloseError(Exception):
    """Raised when the QQ WebSocket closes with a specific code.

    The code and reason are preserved so the reconnect loop can decide how to
    recover from the close.
    """

    def __init__(self, code, reason=""):
        """Record the WS close frame so the reconnect loop can classify it.

        Args:
            code: Numeric close code from the QQ gateway, or None/falsy. Codes
                such as 4004, 4006 and 4008 drive specific recovery paths in
                ``_listen_loop``.
            reason: Human-readable close reason, kept for log output.

        Note:
            The exception message embeds both fields so a single log line is
            enough to diagnose the reconnect cause.
        """
        self.code = int(code) if code else None
        self.reason = str(reason) if reason else ""
        super().__init__(f"WebSocket closed (code={self.code}, reason={self.reason})")
