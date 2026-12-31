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

__doc__ = """The ``notify`` tool contract.

This module defines the tool name, description, input schema and registration.
Backend delivery lives in :mod:`ea_tool_notify.backends`; async dispatch lives
in :mod:`ea_tool_notify.handlers`.
"""


from encre.pluginapi.tools import build_tool

from ea_tool_notify.handlers import execute_notify

notify_tool = build_tool(
    name="notify",
    description=(
        "Send a notification through the user's connected IM connectors "
        "(QQ, Telegram, WeChat, Slack, Discord, and more), a generic HTTP "
        "webhook, or a native desktop toast.\n\n"
        "WHEN to use: surface progress on long-running work to the user, "
        "alert a connected chat or monitoring channel when a job finishes or "
        "fails, or ping a webhook as part of an automation.\n"
        "WHEN NOT to use: to ask the user a question that needs an answer use "
        "the question tool; for in-conversation status updates just reply in "
        "the chat.\n"
        "TIPS: for 'connector', omit targets to notify every connected "
        "connector, pass a bare connector name such as 'qqbot' to use its "
        "home channel or most recent inbound chat, or pass "
        "'qqbot:<chat_id>' for an explicit destination. Keep messages concise "
        "(chat clients truncate long text). Use 'webhook' only for endpoints "
        "that are not configured as a connector; desktop toasts work "
        "cross-platform but require OS support.\n"
        "PITFALLS: a bare connector name fails when that connector has no "
        "home channel or inbound chat yet; supply 'name:<chat_id>' in that "
        "case. Webhooks that need auth must include credentials in the "
        "headers or URL; desktop notifications on Linux need libnotify-bin "
        "installed."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["connector", "webhook", "desktop"],
                "description": "Notification channel: 'connector' (unified push through connected IM connectors), 'webhook' (arbitrary HTTP request), or 'desktop' (native OS toast/message box).",
            },
            "targets": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional targets for the 'connector' action, e.g. ['qqbot'] or ['qqbot:<chat_id>']. Omit to push through every connected connector.",
            },
            "url": {"type": "string", "description": "Target URL for the 'webhook' action (the endpoint that will receive the POST/PUT request)."},
            "method": {"type": "string", "description": "HTTP method for the 'webhook' action (default POST). Use PUT/PATCH when the target endpoint expects it."},
            "headers": {"type": "object", "description": "Custom HTTP headers for the 'webhook' action (e.g. Authorization, X-Api-Key). Content-Type is added automatically if not provided."},
            "body": {"type": "string", "description": "Raw request body for the 'webhook' action. For JSON endpoints, pass a JSON-serialized string."},
            "content_type": {"type": "string", "description": "Content-Type header value for the 'webhook' action (default application/json). Override for form-encoded or text payloads."},
            "message": {"type": "string", "description": "Notification message text. Required for every action. Keep it concise -- chat clients truncate long messages."},
            "title": {"type": "string", "description": "Title shown in the desktop notification (for the 'desktop' action, default 'Encre Notification')."},
        },
        "required": ["action", "message"],
    },
    execute=execute_notify,
    intents=["general", "system"],
    category="communication",
    semantic_type="network",
    cost_level="low",
    retryability="auto",
    # Webhook sends and desktop toasts never touch local filesystem state,
    # so concurrent invocations are safe to interleave.
    is_concurrency_safe=lambda _: True,
    # Marked destructive because an agent calling this tool can post to an
    # external channel on the user's behalf; the tool registry uses this
    # flag to prompt for confirmation in destructive-aware UIs.
    is_destructive=True,
)
