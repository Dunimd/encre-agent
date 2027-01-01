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

__doc__ = """``content_watch`` tool: subscribe to external content sources.

Actions:
    providers -- list available watch kinds (builtin + plugin-contributed).
    templates -- list one-call subscription templates (category-filterable).
    add       -- watch a target (kind + target + params) or use template_id.
    remove    -- stop watching by watcher id.
    list      -- show every active watcher, including provider health.
    check     -- poll one watcher (or all) immediately.
    updates   -- read recent detected changes (newest first).

Detected changes are persisted per watcher (last 20) and also published as
``content_changed`` through the unified trigger registry for host listeners.
"""

import time
from typing import Any

from encre.builtin_plugins.content_watch.engine import get_engine
from encre.pluginapi.tools import build_tool


def _format_time(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts > 0 else "-"


async def _content_watch_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action") or "list")
    engine = get_engine()
    if action not in ("add", "providers", "templates"):
        engine.resume()
    if action == "templates":
        category = str(kwargs.get("category") or "").strip().lower()
        rows = engine.templates()
        if category:
            rows = [row for row in rows if str(row.get("category") or "").lower() == category]
        if not rows:
            return "No subscription templates are available."
        lines = ["Subscription templates:"]
        for row in rows:
            target_note = str(row.get("target") or "")
            if not target_note:
                target_note = f"<{row.get('target_label') or 'target'}>"
            detail = (
                f"- {row['id']}  [{row.get('category') or 'general'}/"
                f"{row.get('kind') or '?'}]  {row.get('label') or row['id']}  "
                f"target={target_note}  interval={int(float(row.get('interval') or 300))}s"
            )
            if row.get("description"):
                detail += f"  :: {row['description']}"
            lines.append(detail)
        return "\n".join(lines)
    if action == "providers":
        specs = engine.providers()
        if not specs:
            return "No watch providers are registered."
        lines = ["Available watch providers:"]
        for spec in specs:
            schema = spec.get("params_schema") or {}
            required = list(schema.get("required") or []) if isinstance(schema, dict) else []
            origin = spec.get("source") or "unknown"
            detail = f"- {spec['kind']}  [{spec.get('label') or spec['kind']}]  source={origin}"
            if required:
                detail += f"  required_params={','.join(str(x) for x in required)}"
            if spec.get("description"):
                detail += f"  :: {spec['description']}"
            lines.append(detail)
        return "\n".join(lines)
    if action == "add":
        template_id = str(kwargs.get("template_id") or "").strip().lower()
        kind = str(kwargs.get("kind") or "").strip().lower()
        target = str(kwargs.get("target") or "").strip()
        if not template_id and not target:
            return "Error: 'target' is required for the add action (or use 'template_id')."
        if not template_id and not kind:
            kind = "url_diff"
        raw_params = kwargs.get("params")
        if raw_params is not None and not isinstance(raw_params, dict):
            return "Error: 'params' must be a JSON object."
        raw_interval = kwargs.get("interval")
        try:
            interval = float(raw_interval) if raw_interval not in (None, "") else None
        except (TypeError, ValueError):
            return "Error: 'interval' must be a number."
        try:
            result = await engine.add(
                kind,
                target,
                dict(raw_params or {}),
                template_id=template_id,
                name=str(kwargs.get("name") or ""),
                interval=interval,
                notify_policy=str(kwargs.get("notify_policy") or ""),
            )
        except ValueError as exc:
            return f"Error: {exc}"
        label = {"added": "Watching", "exists": "Already watching"}.get(
            result["status"], result["status"]
        )
        template_note = f"\ntemplate: {result['template_id']}" if result.get("template_id") else ""
        return (
            f"{label}: {result['target']}\n"
            f"watcher_id: {result['id']}\n"
            f"kind: {result['kind']}, policy: {result.get('notify_policy', 'on_change')}"
            f"{template_note}\n"
            f"Fire: 'content_changed' events on change; first observation "
            f"establishes the baseline and is not reported."
        )
    if action == "remove":
        result = await engine.remove(str(kwargs.get("watcher_id") or ""))
        if result["status"] == "not_found":
            return f"Error: no watcher with id {result['id']}."
        return f"Removed watcher {result['id']} ({result['target']})."
    if action == "list":
        rows = engine.list()
        if not rows:
            return "No active content watchers."
        lines = []
        for r in rows:
            health = (
                f"error={r['last_error']} (failures={r['failures']})"
                if r.get("last_error")
                else "ok"
            )
            if not r.get("provider_available", True):
                health = f"provider unavailable ({r['kind']}); {health}"
            lines.append(
                f"- {r['id']}  [{r['kind']}]  {r['target']}  policy={r['notify_policy']}"
                f"  name={r['name']}  last_ok={_format_time(r['last_success'])}  health={health}"
            )
        return "Active content watchers:\n" + "\n".join(lines)
    if action == "check":
        watcher_id = str(kwargs.get("watcher_id") or "")
        if watcher_id and not any(r["id"] == watcher_id for r in engine.list()):
            return f"Error: no watcher with id {watcher_id}."
        results = await engine.check(watcher_id)
        if not results:
            return "No active content watchers."
        lines = []
        for row in results:
            detail = f"- {row['id']}  {row['status']}"
            if row.get("error"):
                detail += f"  error={row['error']}"
            lines.append(detail)
        return "Watch check results:\n" + "\n".join(lines)
    if action == "updates":
        try:
            limit = int(kwargs.get("limit") or 20)
        except (TypeError, ValueError):
            limit = 20
        rows = engine.updates(
            watcher_id=str(kwargs.get("watcher_id") or ""),
            limit=limit,
        )
        if not rows:
            return "No content updates."
        lines = []
        for row in rows:
            lines.append(
                f"- {_format_time(row['at'])}  {row['watcher_id']}  {row['name']}  {row['target']}"
                f"  :: {row['summary']}"
            )
        return "Recent content updates:\n" + "\n".join(lines)
    return (
        f"Error: unknown action '{action}' "
        "(providers | templates | add | remove | list | check | updates)."
    )


content_watch_tool = build_tool(
    name="content_watch",
    description=(
        "Subscribe to an external content source and read detected changes. "
        "Call action 'providers' for available watch kinds (builtin "
        "url_diff/rss plus plugin-contributed kinds with their params), or "
        "action 'templates' for ready-made subscriptions (feeds, categories, "
        "repository scopes) that 'add' accepts via template_id. Actions: "
        "providers, templates, add, remove, list, check, updates. Changes are "
        "stored per watcher and listed newest first by updates; notify_policy "
        "controls whether a change is voiced (on_change default, always, "
        "on_failure, digest, never)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["providers", "templates", "add", "remove", "list", "check", "updates"],
                "description": "What to do.",
            },
            "template_id": {
                "type": "string",
                "description": "Subscription template id (add/templates); when set, "
                "kind/target/params/interval default to the template values.",
            },
            "category": {
                "type": "string",
                "description": "Category filter for the templates action (e.g. ai, "
                "design, fashion, automation, research, tech, web, general).",
            },
            "kind": {
                "type": "string",
                "description": "Watch provider kind (add only), e.g. url_diff or rss; "
                "call providers for plugin-contributed kinds.",
            },
            "target": {
                "type": "string",
                "description": "What to watch (add only): URL, feed URL, or the "
                "provider's target_label (e.g. owner/repo).",
            },
            "params": {
                "type": "object",
                "description": "Provider-specific parameters (add only); see the "
                "provider's params_schema from the providers action.",
            },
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
            "watcher_id": {
                "type": "string",
                "description": "Watcher id (remove | check | updates).",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum recent updates to return (default 20, max 100).",
            },
        },
        "required": ["action"],
    },
    execute=_content_watch_execute,
    intents=["general"],
    category="web",
    semantic_type="network",
    cost_level="medium",
    retryability="auto",
    is_concurrency_safe=lambda _: True,
    is_readonly=False,
    ui={"icon": "eye", "label": "Content Watch", "card": "item", "body": "pre", "result": "text"},
)
