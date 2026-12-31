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

__doc__ = """Unified connector notification backend.

Routes through the product gateway's connected connectors via the public
``encre.pluginapi.gateway`` facade, so QQ, Telegram, WeChat, Slack, Discord and
the rest all share one push path instead of hardcoded vendor webhooks.
"""


from typing import Any


def _normalize_targets(raw: Any) -> list[str] | None:
    """Coerce a model-supplied target field into a clean list, or None for all."""
    if raw is None:
        return None
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple)):
        items = [str(part).strip() for part in raw]
    else:
        items = []
    cleaned = [item for item in items if item]
    return cleaned or None


def _format_results(results: list[dict[str, Any]]) -> str:
    """Format per-target delivery outcomes into concise tool text."""
    if not results:
        return "No connector targets to notify."
    lines: list[str] = []
    for result in results:
        target = str(result.get("target", "") or "")
        if result.get("success"):
            message_id = result.get("message_id")
            suffix = f" (message_id={message_id})" if message_id else ""
            lines.append(f"Connector notification sent via {target}{suffix}")
            continue
        error = str(result.get("error") or "unknown error")
        hint = ""
        if "chat_id" in error and ":" not in target:
            hint = f". Specify '{target}:<chat_id>' or receive a message through that connector first"
        lines.append(f"Connector notification failed via {target}: {error}{hint}")
    return "\n".join(lines)


async def send_connector(kwargs: dict[str, Any]) -> str:
    """Send one message through the gateway's connected connectors."""
    message = str(kwargs.get("message", "") or "")
    if not message:
        return "Missing required field: message"
    try:
        from encre.pluginapi.gateway import deliver_to_connectors, list_connectors
    except Exception as exc:
        return f"Connector notifications unavailable: {exc}"

    targets = _normalize_targets(kwargs.get("targets"))
    if targets is None:
        try:
            connectors = list_connectors()
        except Exception as exc:
            return f"Connector notifications unavailable: {exc}"
        if not connectors:
            return (
                "No connected connectors. Connect a connector (for example QQ, Telegram, WeChat, "
                "Slack, or Discord) first, or use action='webhook'/'desktop'."
            )
        targets = [str(c.get("name", "")) for c in connectors if c.get("name")]
    if not targets:
        return "No connector targets to notify."

    try:
        results = await deliver_to_connectors(message, targets)
    except Exception as exc:
        return f"Connector notification failed: {exc}"
    return _format_results(results)
