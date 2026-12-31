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

__doc__ = """Generic webhook backend."""


from typing import Any

from encre.pluginapi.web import request_sync

from ea_tool_notify.backends.common import decode_body, status_suffix
from ea_tool_notify.constants import (
    DEFAULT_CONTENT_TYPE,
    DEFAULT_WEBHOOK_METHOD,
    REQUEST_TIMEOUT_SECONDS,
    WEBHOOK_ERROR_BODY_LIMIT,
    WEBHOOK_RESPONSE_LIMIT,
)


def send_webhook(kwargs: dict[str, Any]) -> str:
    """Send one HTTP request to an arbitrary webhook URL."""
    url = str(kwargs.get("url", "") or "")
    if not url:
        return "Missing required field: url"
    method = str(kwargs.get("method", DEFAULT_WEBHOOK_METHOD) or DEFAULT_WEBHOOK_METHOD)
    raw_headers = kwargs.get("headers", {})
    headers = {str(k): str(v) for k, v in raw_headers.items()} if isinstance(raw_headers, dict) else {}
    content_type = kwargs.get("content_type", DEFAULT_CONTENT_TYPE)
    if content_type and "Content-Type" not in headers:
        headers["Content-Type"] = str(content_type)
    body = kwargs.get("body", "")
    data = str(body).encode("utf-8") if body else None
    try:
        resp = request_sync(
            method,
            url,
            headers=headers,
            content=data,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        suffix = status_suffix(resp.status)
        if resp.status >= 400:
            body_text = decode_body(resp.body, WEBHOOK_ERROR_BODY_LIMIT)
            return f"Webhook failed. Status: {resp.status}{suffix}\nBody: {body_text}"
        response_body = decode_body(resp.body, WEBHOOK_RESPONSE_LIMIT)
        return f"Webhook sent. Status: {resp.status}{suffix}\nResponse: {response_body}"
    except Exception as exc:
        return f"Webhook failed: {exc}"
