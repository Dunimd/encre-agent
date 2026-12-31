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

"""Shared constants and log filters for the DingTalk connector package."""

import logging
import os
import re

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

MAX_MESSAGE_LENGTH = 20000

RECONNECT_BACKOFF = [2, 5, 10, 30, 60]

_SESSION_WEBHOOKS_MAX = 500

_DINGTALK_WEBHOOK_RE = re.compile(r"^https://(?:api|oapi)\.dingtalk\.com/")

# DingTalk message type -> runtime content type
DINGTALK_TYPE_MAPPING = {
    "picture": "image",
    "voice": "audio",
}


def check_dingtalk_requirements() -> bool:
    """Check if DingTalk credentials are configured."""
    if not os.getenv("DINGTALK_CLIENT_ID") or not os.getenv("DINGTALK_CLIENT_SECRET"):
        return False
    return True


class _SafeLogFormatFilter(logging.Filter):
    """Protect Encre's log pipeline from malformed third-party log calls.

    dingtalk-stream 0.24.3 (stream.py:89) calls
    ``logger.exception('unknown exception', e)`` -- the message has no
    %-placeholder but the exception is passed as a format argument.  Logging's
    own ``getMessage()`` then raises TypeError inside emit(), and every
    WebSocket connection retry spews a multi-line "--- Logging error ---"
    traceback that buries the real cause (e.g. TimeoutError reaching
    DingTalk's wss gateway).  Rewrite such records into a single readable
    line (keeping the exception traceback) instead of letting logging crash.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Validate a log record before it passes through this filter chain.

        Logging's ``Filter.filter`` contract requires the return value to drive
        whether the record is emitted downstream, so this guard always returns
        ``True`` and only mutates the record when its message template and
        format arguments are inconsistent.  That inconsistency shows up as
        ``TypeErrors`` from ``LogRecord.getMessage()`` during emission (see
        the class docstring for the exact upstream trigger), and normalising
        the record here keeps such records emit-able as a single readable
        line instead of a multi-line logging error.

        Args:
            record: The log record being considered for emission.

        Returns:
            ``True`` unconditionally, so the record always passes through.
        """
        try:
            record.getMessage()
        except Exception:
            parts = []
            for arg in record.args or ():
                parts.append(f"{type(arg).__name__}: {arg}")
            record.msg = f"<malformed log call, formatting failed> args=({', '.join(parts) or '?'})"
            record.args = ()
        return True


def _install_safe_log_filter() -> None:
    """Attach the malformed-log guard to dingtalk-stream's client logger.

    Idempotent -- safe to call from every ``connect()``.  The filter lives on
    ``dingtalk_stream.client`` (the logger the SDK created via
    ``setup_default_logger``), so it runs before both the SDK's own
    StreamHandler and any handlers Encre attaches at the root.
    """
    target = logging.getLogger("dingtalk_stream.client")
    for existing in target.filters:
        if isinstance(existing, _SafeLogFormatFilter):
            return
    target.addFilter(_SafeLogFormatFilter())
