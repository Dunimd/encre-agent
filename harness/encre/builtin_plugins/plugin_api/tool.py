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

__doc__ = """Read-only tool exposing the live plugin API to the model.

The plugin surface is large and moves with the harness; a model asked to
write a plugin must read it from the running process instead of recalling
it.  Every reply is produced by :mod:`encre.pluginapi._describe`, the same
runtime reflection used by ``encre-plugin describe`` and the system prompt.
"""


from typing import Any

from encre.pluginapi.tools import build_tool, dumps
from encre.pluginapi.ui import ui_dict


async def _plugin_api_execute(**kwargs: Any) -> str:
    """Dispatch one plugin-API query and return a JSON reply."""
    from encre import pluginapi

    action = str(kwargs.get("action") or "all").strip().lower()
    name = str(kwargs.get("name") or "").strip()

    if action == "surfaces":
        payload: Any = pluginapi.surfaces()
    elif action == "seams":
        payload = pluginapi.seams()
    elif action == "manifest":
        payload = pluginapi.manifest()
    elif action == "contract":
        payload = pluginapi.ui_contract()
    elif action == "symbol":
        if not name:
            return dumps({"error": "action='symbol' requires 'name'"})
        found = pluginapi.symbol(name)
        if found is None:
            return dumps({"error": f"unknown plugin API symbol: {name}"})
        payload = found
    elif action == "template":
        kind = str(kwargs.get("kind") or "full").strip().lower()
        allowed = ("full", "backend", "ui", "tool", "skill")
        if kind not in allowed:
            return dumps({"error": f"unknown template kind: {kind}"})
        try:
            payload = pluginapi.template(name or "pomodoro", kind)
        except ValueError as exc:
            return dumps({"error": str(exc)})
    elif action == "all":
        payload = pluginapi.describe()
    else:
        return dumps({"error": f"unknown action: {action}"})
    return dumps(payload, indent=2)


plugin_api_tool = build_tool(
    name="plugin_api",
    description=(
        "Read the live Encre plugin authoring kit before writing or modifying "
        "a plugin; load the `plugin-development` skill first for the verified "
        "workflow. Returns the real exported symbols, PluginContext surfaces "
        "with their permission tokens and method signatures, capability seams, "
        "PluginManifest fields, and the frontend UI contract (slots, ea-ui "
        "classes, RPC names, widget markup, iframe/worker model). Never write "
        "plugin code from memory: call this first. "
        "Actions: surfaces | seams | manifest | contract | symbol (requires "
        "name) | template (requires name; optional kind) | all. "
        "`template` returns complete writable package files: kind='full' is a "
        "working interactive pomodoro (backend + sidebar panel, no build "
        "step), 'backend', 'ui', 'tool' or 'skill'. Write the returned files "
        "under a package directory (for example under the session files "
        "directory), then call manage(action='plugin_install', "
        "path='<package-dir>') — it copies the package into the plugin root, "
        "discovers and auto-activates it in one call; its tools register "
        "immediately and are callable directly. Do not copy files into the "
        "plugin directory manually and do not call plugin_restart afterwards. "
        "Explore registered tools with manage(action='discover'). If an "
        "installed package is inactive, activate it explicitly with "
        "manage(action='plugin_activate', name='<dist>'), which returns "
        "already_active for an already-active plugin. Third-party packages "
        "awaiting confirmation are approved with "
        "manage(action='plugin_install', name='<dist>')."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "surfaces",
                    "seams",
                    "manifest",
                    "contract",
                    "symbol",
                    "template",
                    "all",
                ],
                "description": "Which part of the API to describe (default: all).",
            },
            "name": {
                "type": "string",
                "description": ("Exported symbol name for action 'symbol'; plugin name or slug (e.g. pomodoro) for action 'template'."),
            },
            "kind": {
                "type": "string",
                "enum": ["full", "backend", "ui", "tool", "skill"],
                "description": (
                    "Template shape for action 'template': 'full' (working "
                    "backend + sidebar iframe panel, default), 'backend', 'ui' "
                    "(worker js_module), 'tool' or 'skill'."
                ),
            },
        },
        "required": [],
    },
    execute=_plugin_api_execute,
    ui=ui_dict(
        icon="plug-zap",
        label="Plugin API",
        card="item",
        result="json",
        hidden=True,
    ).as_dict(),
    intents=["general", "coding"],
    category="code_intel",
    triggers=["plugin api", "write a plugin", "encre plugin", "manifest fields"],
    semantic_type="read",
    cost_level="low",
    retryability="auto",
    is_concurrency_safe=lambda _: True,
    is_readonly=lambda _: True,
)
