#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """``content_watch`` tool: subscribe to an external content source.

Actions:
    add     -- watch a URL (``kind``: ``url_diff`` or ``rss``).
    remove  -- stop watching by watcher id.
    list    -- show every active watcher.

The watcher publishes ``content_changed`` through the unified trigger
registry when the source actually changes; its ``notify_policy`` controls
whether the change is voiced or stays ledger-only.
"""


from typing import Any

from encre.builtin_plugins.content_watch.engine import get_engine
from encre.pluginapi.tools import build_tool


async def _content_watch_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action") or "list")
    engine = get_engine()
    if action == "add":
        url = str(kwargs.get("url") or "")
        if not url:
            return "Error: 'url' is required for the add action."
        kind = str(kwargs.get("kind") or "url_diff")
        try:
            result = await engine.add(
                kind,
                url,
                name=str(kwargs.get("name") or ""),
                interval=float(kwargs.get("interval") or 300),
                notify_policy=str(kwargs.get("notify_policy") or "on_change"),
            )
        except ValueError as exc:
            return f"Error: {exc}"
        label = {"added": "Watching", "exists": "Already watching"}.get(
            result["status"], result["status"]
        )
        return (
            f"{label}: {result['url']}\n"
            f"watcher_id: {result['id']}\n"
            f"kind: {kind}, policy: {kwargs.get('notify_policy', 'on_change')}\n"
            f"Fire: 'content_changed' events on change; first observation "
            f"establishes the baseline and is not reported."
        )
    if action == "remove":
        result = await engine.remove(str(kwargs.get("watcher_id") or ""))
        if result["status"] == "not_found":
            return f"Error: no watcher with id {result['id']}."
        return f"Removed watcher {result['id']} ({result['url']})."
    if action == "list":
        rows = engine.list()
        if not rows:
            return "No active content watchers."
        lines = [
            f"- {r['id']}  [{r['kind']}]  {r['url']}  policy={r['notify_policy']}"
            f"  name={r['name']}"
            for r in rows
        ]
        return "Active content watchers:\n" + "\n".join(lines)
    return f"Error: unknown action '{action}' (add | remove | list)."


content_watch_tool = build_tool(
    name="content_watch",
    description=(
        "Subscribe to an external content source (webpage diff or RSS/Atom "
        "feed) and get woken when it actually changes. Actions: add, remove, "
        "list. Use notify_policy to control voicing: on_change (default), "
        "always, on_failure, digest, never."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["add", "remove", "list"],
                "description": "What to do with the subscription.",
            },
            "kind": {
                "type": "string",
                "enum": ["url_diff", "rss"],
                "description": "Watcher type (add only). url_diff fires on page "
                "content change; rss fires on new feed items.",
            },
            "url": {"type": "string", "description": "Source URL (add only)."},
            "name": {"type": "string", "description": "Label for the watcher."},
            "interval": {
                "type": "number",
                "description": "Poll interval in seconds (default 300, min 30).",
            },
            "notify_policy": {
                "type": "string",
                "enum": ["on_change", "always", "on_failure", "digest", "never"],
                "description": "Voicing policy for changes (default on_change).",
            },
            "watcher_id": {"type": "string", "description": "Watcher id (remove only)."},
        },
        "required": ["action"],
    },
    execute=_content_watch_execute,
    intents=["general"], category="web",
    semantic_type="network", cost_level="medium", retryability="auto",
    is_concurrency_safe=lambda _: True, is_readonly=False,
)
