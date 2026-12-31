#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright 漏 2025-2026 Wenze Wei. All Rights Reserved.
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

__doc__ = """Machine-readable self-description of the plugin API.

The plugin surface is large (facade submodules, 20+ context surfaces,
several capability seams).  A model asked to write a plugin must not
reconstruct that surface from memory, so this module derives it from the live
objects instead: every entry below is read from ``PluginContext``,
``PluginManifest`` or the running ``ServiceRegistry`` rather than hand-written.

This is the single source of truth consumed by the ``plugin_api`` tool, the
system-prompt hint and ``encre-plugin describe``.  Nothing here imports the
agent loop, so it is safe to call from any process.
"""


import dataclasses
import inspect
import json
import re
from pathlib import Path
from typing import Any

from encre.pluginapi._resolver import SUBFACADE_NAMES
from encre.plugins.types import (
    PLUGIN_PACKAGE_PREFIXES,
    PluginKind,
    plugin_package_prefix,
)


def _surface_api_info() -> dict[str, dict[str, Any]]:
    """Return the API class and public method signatures behind each surface.

    Derived from the assignments in ``PluginContext.__init__`` (the single
    place that binds a surface name to its implementation), so a renamed or
    added surface reports its real API without this module keeping a second
    list.  Frozen builds may not ship source: the mapping is then empty and
    :func:`surfaces` degrades to names + permissions only.
    """
    import encre.plugins.context as context_module

    info: dict[str, dict[str, Any]] = {}
    try:
        source = inspect.getsource(context_module.PluginContext.__init__)
    except (OSError, TypeError):
        return info
    for surface, class_name in re.findall(r"self\.(\w+) = _mk\((\w+)", source):
        api_cls = getattr(context_module, class_name, None)
        if api_cls is None:
            continue
        methods: dict[str, str] = {}
        for method_name, member in inspect.getmembers(api_cls, predicate=inspect.isfunction):
            if method_name.startswith("_"):
                continue
            try:
                signature = str(inspect.signature(member))
            except (TypeError, ValueError):
                continue
            doc = (inspect.getdoc(member) or "").split("\n")[0]
            methods[method_name] = f"{method_name}{signature}" + (f" - {doc}" if doc else "")
        info[surface] = {"api": class_name, "methods": methods}
    return info


def surfaces() -> list[dict[str, Any]]:
    """Return every ``PluginContext`` surface with its permission token.

    Derived from :data:`~encre.plugins.context.SURFACE_PERMISSIONS`, so a new
    surface shows up here as soon as it is declared.  Each entry also carries
    the implementing API class and its real method signatures (see
    :func:`_surface_api_info`), which is what a model needs before writing a
    registration call instead of guessing the argument shape.
    """
    from encre.plugins.context import SURFACE_PERMISSIONS

    api_info = _surface_api_info()
    entries: list[dict[str, Any]] = []
    for name in sorted(SURFACE_PERMISSIONS):
        entry: dict[str, Any] = {
            "surface": name,
            "permission": SURFACE_PERMISSIONS[name],
        }
        entry.update(api_info.get(name, {}))
        entries.append(entry)
    return entries


def seams(registry: Any = None) -> list[dict[str, Any]]:
    """Return every capability seam, with the live provider when available.

    Args:
        registry: An optional ``ServiceRegistry`` (usually ``loop.services``).
            When omitted only the built-in seam names are reported.
    """
    from encre.services import SEAMS

    names = set(SEAMS)
    if registry is not None:
        names.update(getattr(registry, "names", lambda: [])())
    entries: list[dict[str, Any]] = []
    for name in sorted(names):
        provider = registry.resolve(name) if registry is not None else None
        entries.append(
            {
                "seam": name,
                "builtin": name in SEAMS,
                "provider": type(provider).__name__ if provider is not None else None,
            }
        )
    return entries


def manifest() -> dict[str, Any]:
    """Return the ``PluginManifest`` fields and the permission tokens they gate."""
    from encre.plugins.context import SURFACE_PERMISSIONS
    from encre.plugins.types import PluginManifest

    fields: list[dict[str, Any]] = []
    for item in dataclasses.fields(PluginManifest):
        fields.append(
            {
                "field": item.name,
                "type": getattr(item.type, "__name__", str(item.type)),
                "required": item.default is dataclasses.MISSING and item.default_factory is dataclasses.MISSING,  # type: ignore[misc]
            }
        )
    return {
        "fields": fields,
        "permissions": dict(sorted(SURFACE_PERMISSIONS.items())),
    }


def symbol(name: str) -> dict[str, Any] | None:
    """Return the real signature of one exported plugin API symbol.

    Args:
        name: A name exported by ``encre.pluginapi``, optionally qualified as
            ``<submodule>.<symbol>`` (e.g. ``"tools.build_tool"``).

    Returns:
        A dict with ``name``/``kind``/``signature``/``doc``, or ``None`` when
        the name is not part of the public surface or is ambiguous.
    """
    import importlib

    import encre.pluginapi as api
    from encre.pluginapi._resolver import SUBFACADE_NAMES

    if not isinstance(name, str) or not name or name.startswith("_"):
        return None
    target: Any = None
    if "." in name:
        sub, _, attr = name.partition(".")
        if sub not in SUBFACADE_NAMES or not attr or attr.startswith("_"):
            return None
        submod = importlib.import_module(f"encre.pluginapi.{sub}")
        if attr not in getattr(submod, "__all__", ()):
            return None
        target = getattr(submod, attr, None)
    else:
        if name in getattr(api, "__all__", ()):
            target = getattr(api, name, None)
        else:
            candidates: list[Any] = []
            for sub in SUBFACADE_NAMES:
                submod = importlib.import_module(f"encre.pluginapi.{sub}")
                if name in getattr(submod, "__all__", ()):
                    candidates.append(getattr(submod, name, None))
            unique_ids = {id(c) for c in candidates if c is not None}
            if len(unique_ids) == 1:
                target = candidates[0]
    if target is None or inspect.ismodule(target):
        return None
    try:
        signature = str(inspect.signature(target))
    except (TypeError, ValueError):
        signature = ""
    return {
        "name": name,
        "kind": "class" if inspect.isclass(target) else "function",
        "signature": signature,
        "doc": (inspect.getdoc(target) or "").split("\n")[0],
    }


_TEMPLATE_PYPROJECT = """\
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "__DIST__"
version = "0.1.0"
description = "__TITLE__"
readme = "README.md"
requires-python = ">=3.11"
dependencies = ["encre-harness>=0.5.1"]

[project.entry-points."ea.plugins"]
__EP__ = "__MODULE__.plugin:create_plugin"

[tool.setuptools.packages.find]
where = ["."]
include = ["__MODULE__*"]

[tool.setuptools.package-data]
__MODULE__ = ["ui/**/*", "skills/**/*", "README.md"]
"""

_TEMPLATE_PLUGIN_FULL = '''"""__TITLE__ 鈥?Encre Agent plugin."""


from typing import Any

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource, dumps

_DEFAULTS: dict[str, Any] = {
    "focus_minutes": __FOCUS__,
    "break_minutes": __BREAK__,
    "phase": "focus",
    "remaining": __FOCUS__ * 60,
    "running": False,
    "completed": 0,
}


class __CLS__Tool:
    """Model-callable controls for the __TITLE__ timer."""

    name = "__TOOL__"
    description = (
        "Control the __TITLE__ timer. action=status returns the current phase "
        "and remaining seconds; start/pause/reset/complete change it; "
        "configure sets the focus and break minutes."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["status", "start", "pause", "reset", "complete", "configure"],
                "description": "Timer operation (default: status).",
            },
            "focus_minutes": {"type": "integer", "minimum": 1, "maximum": 180},
            "break_minutes": {"type": "integer", "minimum": 1, "maximum": 60},
        },
        "required": [],
    }

    plugin: Any = None

    async def execute(self, **kwargs: Any) -> str:
        action = str(kwargs.get("action") or "status")
        if self.plugin is None:
            return dumps({"ok": False, "error": "plugin is not activated"})
        return dumps(self.plugin.apply(action, kwargs))


class __CLS__Plugin(EncrePlugin):
    """A focus timer with a sidebar panel and model-callable controls."""

    _context: Any = None

    manifest = PluginManifest(
        name="__DIST__",
        display_name="__TITLE__",
        version="0.1.0",
        description="A pomodoro focus timer with a sidebar panel.",
        icon="layout-grid",
        author="you",
        license="Apache-2.0",
        source=PluginSource.INSTALLED,
        tier="user",
        # Default to isolated process transport; in-process execution requires
        # explicit host/admin approval via ENCRE_ALLOW_LOCAL_PLUGINS.
        allow_local=False,
        engines={"encre": ">=0.5"},
        tags=["pomodoro", "timer", "productivity"],
        permissions=[
            "tools:register",
            "commands:register",
            "ws:register",
            "ui:register",
        ],
        provides_tools=["__TOOL__"],
        contributes={
            "ui_providers": [
                {
                    "name": "__DIST__-panel",
                    "title": "__TITLE__",
                    "description": "Pomodoro focus timer",
                    "entry_point": "ui/panel.html",
                    "mount_point": "sidebar",
                }
            ]
        },
        ui_permissions={"providers": True},
    )

    def get_tools(self) -> list[Any]:
        tool = __CLS__Tool()
        tool.plugin = self
        return [tool]

    def on_activate(self, context: Any = None) -> None:
        if context is None:
            return
        self._context = context
        context.tools.register(self.get_tools()[0])
        context.commands.register(
            {
                "name": "__SLUG__",
                "description": "Pomodoro timer: start | pause | reset | status",
                "handler": self._on_command,
            }
        )
        context.ws_handlers.register("plugin_ui_action", self._on_ui_action)
        context.logger.info("%s activated", self.manifest.name)

    # 鈹€鈹€ state 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

    def _state(self) -> dict[str, Any]:
        state = dict(_DEFAULTS)
        context = self._context
        if context is None:
            return state
        for key, default in _DEFAULTS.items():
            value = context.state.get(key, default)
            if isinstance(value, type(default)) or isinstance(value, int | float):
                state[key] = value
        return state

    def _save(self, state: dict[str, Any]) -> None:
        context = self._context
        if context is None:
            return
        for key, value in state.items():
            context.state.set(key, value)

    def apply(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Apply one timer action and return the persisted state."""
        state = self._state()
        action = (action or "status").lower()
        if action == "configure":
            if payload.get("focus_minutes"):
                state["focus_minutes"] = max(1, int(payload["focus_minutes"]))
            if payload.get("break_minutes"):
                state["break_minutes"] = max(1, int(payload["break_minutes"]))
            if not state["running"]:
                state["remaining"] = int(state["focus_minutes"]) * 60
        elif action == "start":
            state["running"] = True
        elif action == "pause":
            state["running"] = False
        elif action == "reset":
            state["running"] = False
            state["phase"] = "focus"
            state["remaining"] = int(state["focus_minutes"]) * 60
        elif action == "complete":
            state["completed"] = int(state.get("completed", 0)) + 1
            if state.get("phase") == "focus":
                state["phase"] = "break"
                state["remaining"] = int(state["break_minutes"]) * 60
            else:
                state["phase"] = "focus"
                state["remaining"] = int(state["focus_minutes"]) * 60
            state["running"] = False
        self._save(state)
        return {"ok": True, "data": state}

    async def _on_command(self, args: str, **_: Any) -> str:
        action = (args or "status").strip().split()[0] if (args or "").strip() else "status"
        data = self.apply(action, {})["data"]
        minutes, seconds = divmod(int(data["remaining"]), 60)
        return (
            f"Pomodoro {data['phase']}: {minutes:02d}:{seconds:02d} "
            f"({'running' if data['running'] else 'paused'}); "
            f"completed={data['completed']}"
        )

    async def _on_ui_action(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        if action == "sync":
            state = self._state()
            for key in ("remaining", "completed"):
                if key in payload:
                    try:
                        state[key] = int(payload[key])
                    except (TypeError, ValueError):
                        pass
            if payload.get("phase") in ("focus", "break"):
                state["phase"] = payload["phase"]
            state["running"] = bool(payload.get("running", state["running"]))
            self._save(state)
            return {"ok": True, "data": state}
        return self.apply(action, payload)


def create_plugin() -> __CLS__Plugin:
    """Entry point factory (ea.plugins)."""
    return __CLS__Plugin()
'''

_TEMPLATE_PLUGIN_BACKEND = '''"""__TITLE__ 鈥?Encre Agent backend plugin."""


from typing import Any

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource, dumps


class __CLS__Tool:
    """A model-callable tool: name + description + JSON schema + execute."""

    name = "__TOOL__"
    description = "Return a friendly pong."
    input_schema = {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": [],
    }

    async def execute(self, **kwargs: Any) -> str:
        return dumps({"ok": True, "reply": str(kwargs.get("text") or "pong")})


class __CLS__Plugin(EncrePlugin):
    _context: Any = None

    manifest = PluginManifest(
        name="__DIST__",
        display_name="__TITLE__",
        version="0.1.0",
        description="__TITLE__ backend plugin.",
        icon="layout-grid",
        author="you",
        license="Apache-2.0",
        source=PluginSource.INSTALLED,
        tier="user",
        allow_local=False,
        engines={"encre": ">=0.5"},
        tags=["example"],
        permissions=["tools:register", "commands:register", "ws:register"],
        provides_tools=["__TOOL__"],
    )

    def get_tools(self) -> list[Any]:
        return [__CLS__Tool()]

    def on_activate(self, context: Any = None) -> None:
        if context is None:
            return
        self._context = context
        context.tools.register(self.get_tools()[0])
        context.commands.register(
            {
                "name": "__SLUG__",
                "description": "__TITLE__ command",
                "handler": self._on_command,
            }
        )
        context.ws_handlers.register("plugin_ui_action", self._on_ui_action)
        context.logger.info("%s activated", self.manifest.name)

    async def _on_command(self, args: str, **_: Any) -> str:
        return "Hello from __TITLE__!"

    async def _on_ui_action(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "data": {"action": action, "payload": payload}}


def create_plugin() -> __CLS__Plugin:
    """Entry point factory (ea.plugins)."""
    return __CLS__Plugin()
'''

_TEMPLATE_PLUGIN_UI = '''"""__TITLE__ 鈥?Encre Agent frontend plugin."""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


class __CLS__Plugin(EncrePlugin):
    manifest = PluginManifest(
        name="__DIST__",
        display_name="__TITLE__",
        version="0.1.0",
        description="__TITLE__ frontend widget.",
        icon="layout-grid",
        author="you",
        license="Apache-2.0",
        source=PluginSource.INSTALLED,
        tier="user",
        allow_local=False,
        engines={"encre": ">=0.5"},
        permissions=["ui:register"],
        contributes={
            "ui_contributions": [
                {"kind": "js_module", "spec": {"path": "ui/plugin.js"}},
            ]
        },
    )

    def get_tools(self) -> list:
        return []


def create_plugin() -> __CLS__Plugin:
    """Entry point factory (ea.plugins)."""
    return __CLS__Plugin()
'''

_TEMPLATE_PLUGIN_SKILL = '''"""__TITLE__ 鈥?Encre Agent skill package."""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


class __CLS__Plugin(EncrePlugin):
    manifest = PluginManifest(
        name="__DIST__",
        display_name="__TITLE__",
        version="0.1.0",
        description="__TITLE__ skill.",
        icon="layout-grid",
        author="you",
        license="Apache-2.0",
        source=PluginSource.INSTALLED,
        tier="user",
        engines={"encre": ">=0.5"},
        permissions=[],
        provides_skills=["__SKILL__"],
    )

    def get_tools(self) -> list:
        return []


def create_plugin() -> __CLS__Plugin:
    """Entry point factory (ea.plugins)."""
    return __CLS__Plugin()
'''

_TEMPLATE_PLUGIN_TOOL = '''"""__TITLE__ 鈥?Encre Agent tool package."""


from typing import Any

from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource

from .tool import create_tool


class __CLS__Plugin(EncrePlugin):
    manifest = PluginManifest(
        name="__DIST__",
        display_name="__TITLE__",
        version="0.1.0",
        description="__TITLE__ tool.",
        icon="layout-grid",
        author="you",
        license="Apache-2.0",
        source=PluginSource.INSTALLED,
        tier="user",
        engines={"encre": ">=0.5"},
        permissions=["tools:register"],
        provides_tools=["__TOOL__"],
        provides_skills=["tool-__SLUG__"],
    )

    def get_tools(self) -> list[Any]:
        return [create_tool()]


def create_plugin() -> __CLS__Plugin:
    """Entry point factory (ea.plugins)."""
    return __CLS__Plugin()
'''

_TEMPLATE_TOOL_PY = '''"""Implementation of the __TOOL__ tool."""


from typing import Any

from encre.pluginapi import build_tool, dumps


async def _execute(query: str = "", **_: Any) -> str:
    """Do the work and return a string (usually JSON via dumps)."""
    return dumps({"ok": True, "query": query})


def create_tool():
    """Build one tool object; the plugin returns it from get_tools()."""
    return build_tool(
        name="__TOOL__",
        description="__TITLE__. Describe when the model should call this.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to act on."},
            },
            "required": [],
        },
        execute=_execute,
        category="general",
        triggers=["__SLUG__", "__TOOL__"],
        is_readonly=lambda _input: True,
        is_concurrency_safe=lambda _input: True,
    )
'''

_TEMPLATE_PANEL_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>__TITLE__</title>
  <style>
    :root { color-scheme: light dark; }
    * { box-sizing: border-box; }
    html, body { margin: 0; background: transparent; color: var(--text, #1a1a1a);
      font: 13px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
    .panel { padding: 14px; display: flex; flex-direction: column; gap: 12px; }
    .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .title { font-weight: 650; letter-spacing: .01em; }
    .phase { font-size: 11px; text-transform: uppercase; letter-spacing: .08em;
      opacity: .65; }
    .clock { font-variant-numeric: tabular-nums; font-size: 44px; font-weight: 700;
      line-height: 1; letter-spacing: -.03em; }
    .track { height: 4px; border-radius: 999px; background: var(--border, #d8d8d8);
      overflow: hidden; }
    .bar { height: 100%; width: 0%; background: var(--accent, #e5484d);
      transition: width .2s linear; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; }
    button { flex: 1; min-width: 72px; padding: 7px 10px; border-radius: 8px;
      border: 1px solid var(--border, #ccc); background: var(--surface, #fff);
      color: inherit; font: inherit; cursor: pointer; }
    button.primary { background: var(--accent, #e5484d); border-color: transparent;
      color: #fff; font-weight: 600; }
    button:active { transform: translateY(1px); }
    .meta { display: flex; justify-content: space-between; font-size: 12px; opacity: .72; }
    label { display: flex; align-items: center; justify-content: space-between;
      gap: 8px; font-size: 12px; opacity: .85; }
    input[type="number"] { width: 64px; padding: 4px 6px; border-radius: 6px;
      border: 1px solid var(--border, #ccc); background: transparent; color: inherit; }
    .hint { font-size: 11px; opacity: .55; }
  </style>
</head>
<body>
  <main class="panel">
    <div class="head">
      <span class="title">__TITLE__</span>
      <span class="phase" id="phase">focus</span>
    </div>
    <div class="clock" id="clock">__FOCUS__:00</div>
    <div class="track"><div class="bar" id="bar"></div></div>
    <div class="row">
      <button class="primary" id="start">Start</button>
      <button id="pause">Pause</button>
      <button id="reset">Reset</button>
    </div>
    <div class="meta">
      <span>Completed: <b id="done">0</b></span>
      <span id="status">idle</span>
    </div>
    <label>Focus <input id="focus" type="number" min="1" max="180" value="__FOCUS__" /></label>
    <label>Break <input id="break" type="number" min="1" max="60" value="__BREAK__" /></label>
    <div class="hint">Runs locally in this panel; state is saved by the plugin backend.</div>
  </main>
  <script>
    (function () {
      "use strict";
      var KIND = "__DIST__";
      var focusInput = document.getElementById("focus");
      var breakInput = document.getElementById("break");
      var clock = document.getElementById("clock");
      var phaseEl = document.getElementById("phase");
      var bar = document.getElementById("bar");
      var doneEl = document.getElementById("done");
      var statusEl = document.getElementById("status");
      var startBtn = document.getElementById("start");
      var pauseBtn = document.getElementById("pause");
      var resetBtn = document.getElementById("reset");
      var state = {
        focus: Number(focusInput.value) || __FOCUS__,
        break: Number(breakInput.value) || __BREAK__,
        phase: "focus",
        remaining: (Number(focusInput.value) || __FOCUS__) * 60,
        running: false,
        completed: 0
      };
      var timer = null;
      var endAt = 0;

      function totalSeconds() {
        return ((state.phase === "focus" ? state.focus : state.break) * 60) || 1;
      }
      function format(seconds) {
        var value = Math.max(0, Math.floor(seconds));
        var m = Math.floor(value / 60);
        var s = value % 60;
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
      }
      function render() {
        clock.textContent = format(state.remaining);
        phaseEl.textContent = state.phase;
        doneEl.textContent = String(state.completed);
        statusEl.textContent = state.running ? "running" : "paused";
        var pct = 100 - (state.remaining / totalSeconds()) * 100;
        bar.style.width = Math.max(0, Math.min(100, pct)) + "%";
      }
      function post(action, payload) {
        try {
          if (window.encre && window.encre.post) {
            window.encre.post("action", {
              kind: KIND,
              action: action,
              payload: payload || {},
              requestId: String(Date.now()) + "-" + Math.random()
            });
          }
        } catch (err) { /* host bridge unavailable: keep local timer */ }
      }
      function tick() {
        state.remaining = Math.max(0, Math.ceil((endAt - Date.now()) / 1000));
        if (state.remaining <= 0) { finish(); return; }
        render();
      }
      function start() {
        if (state.running) return;
        state.running = true;
        endAt = Date.now() + state.remaining * 1000;
        timer = setInterval(tick, 200);
        post("start", { phase: state.phase, remaining: state.remaining });
        render();
      }
      function pause() {
        if (!state.running) return;
        state.running = false;
        if (timer) { clearInterval(timer); timer = null; }
        post("pause", { phase: state.phase, remaining: state.remaining });
        render();
      }
      function reset() {
        if (timer) { clearInterval(timer); timer = null; }
        state.running = false;
        state.phase = "focus";
        state.remaining = state.focus * 60;
        post("reset", {});
        render();
      }
      function finish() {
        if (timer) { clearInterval(timer); timer = null; }
        state.running = false;
        state.completed += 1;
        if (state.phase === "focus") {
          state.phase = "break";
          state.remaining = state.break * 60;
        } else {
          state.phase = "focus";
          state.remaining = state.focus * 60;
        }
        post("complete", {
          phase: state.phase,
          remaining: state.remaining,
          completed: state.completed
        });
        render();
      }
      function applyServer(data) {
        if (!data || typeof data !== "object") return;
        if (typeof data.focus_minutes === "number") { state.focus = data.focus_minutes; }
        if (typeof data.break_minutes === "number") { state.break = data.break_minutes; }
        if (data.phase === "focus" || data.phase === "break") { state.phase = data.phase; }
        if (typeof data.remaining === "number") { state.remaining = data.remaining; }
        if (typeof data.completed === "number") { state.completed = data.completed; }
        if (typeof data.running === "boolean") { state.running = data.running; }
        if (state.running && !timer) {
          endAt = Date.now() + state.remaining * 1000;
          timer = setInterval(tick, 200);
        }
        if (!state.running && timer) { clearInterval(timer); timer = null; }
        render();
      }
      startBtn.addEventListener("click", start);
      pauseBtn.addEventListener("click", pause);
      resetBtn.addEventListener("click", reset);
      focusInput.addEventListener("change", function () {
        state.focus = Math.max(1, Math.min(180, Number(focusInput.value) || __FOCUS__));
        if (!state.running && state.phase === "focus") { state.remaining = state.focus * 60; }
        post("configure", { focus_minutes: state.focus, break_minutes: state.break });
        render();
      });
      breakInput.addEventListener("change", function () {
        state.break = Math.max(1, Math.min(60, Number(breakInput.value) || __BREAK__));
        post("configure", { focus_minutes: state.focus, break_minutes: state.break });
        render();
      });
      window.addEventListener("message", function (event) {
        var data = event.data || {};
        if (data.source !== "encre-plugin-host") return;
        if (data.type === "event" && data.name === "ui_result") {
          var result = data.detail || {};
          var body = result.data || {};
          applyServer(body && body.data ? body.data : body);
        }
      });
      render();
      post("status", {});
      window.addEventListener("beforeunload", function () {
        post("sync", {
          phase: state.phase,
          remaining: state.remaining,
          running: state.running,
          completed: state.completed
        });
      });
    })();
  </script>
</body>
</html>
"""

_TEMPLATE_README = """\
# __DIST__

An Encre Agent plugin generated from the `plugin_api` template.

Install without building: write the files under a package directory (for
example under the session files directory), then call
`manage(action="plugin_install", path="<package-dir>")`. It copies the package
into `<data_root>/plugins/__DIST__/`, discovers it and auto-activates it — its
tools and panel join the live runtime immediately, with no separate copy,
activate or restart step. If the package is installed but inactive (for example
a manual/event activation policy), start it with
`manage(action="plugin_activate", name="__DIST__")`. To build a wheel later:

```bash
encre-plugin build __DIST__
encre-plugin verify __DIST__
```

The manifest lives in `__MODULE__/plugin.py` as a `PluginManifest` class
attribute. Import only from `encre.pluginapi`.
"""

_TEMPLATE_UI_TS = """import {
  definePluginUi,
  actions,
} from "../vendor/encre-plugin-ui-sdk/index.js";

// Runs inside the desktop worker sandbox. Buttons carry data-eaui-action;
// the host forwards those clicks to `onDom`.
definePluginUi({
  render: () => `
    <div class="ea-ui-card" style="padding:12px;max-width:320px">
      <div class="ea-ui-row-title">__TITLE__</div>
      <div class="ea-ui-row-desc" data-eaui-role="status">idle</div>
      <button class="ea-ui-btn" data-eaui-action="start">Start</button>
    </div>`,
  slots: {
    "assist.board": () => `<div class="ea-ui-card" style="padding:12px">__TITLE__</div>`,
  },
  onDom: (event) => {
    actions.send("__DIST__", event.action, event.payload);
  },
  onAction: (event) => {
    // `event.data` is the ui_result detail: {ok, data, request_id}.
    const detail = event.data as { data?: { phase?: string } } | undefined;
    if (detail?.data?.phase) console.log("[__DIST__]", detail.data.phase);
  },
});
"""

_TEMPLATE_SKILL_MD = """\
---
name: __SKILL__
description: Use when the user asks for __SLUG__. Describe the task and trigger in one sentence.
aliases:
  - __SLUG__
when_to_use: The user mentions __SLUG__, or needs the workflow this skill documents.
argument_hint: what to act on
user_invocable: true
context: inline
---

# __TITLE__

State the outcome the agent should produce, then the steps in order.

## Procedure

1. Confirm the input the skill needs.
2. Do the work with the tools the host provides.
3. Verify the result and report exactly what changed.

## Rules

- Keep this file focused on the workflow; put long reference material in
  `references/*.md` and add `resources: references/*` to the frontmatter.
- The host exposes this skill through `skill(action="activate", name="__SKILL__")`.
- This package is discovered from its `skills/` directory; no code registration
  is required beyond `provides_skills` in the manifest.
"""

_TEMPLATE_TOOL_SKILL_MD = """\
---
name: tool-__SLUG__
description: Guide for the __TOOL__ tool. Use when calling __TOOL__.
user_invocable: true
context: inline
---

# __TOOL__

Explain what the tool does, its arguments, and its return shape.

```json
{"query": "example"}
```

Call it with the arguments above and report the returned JSON.
"""

_UI_CONTRACT_FALLBACK: dict[str, Any] = {
    "sdk_version": "0.5.1",
    "contract_version": 1,
    "slots": {
        "sessionRow": "session.row",
        "modelProviderRow": "model.provider-row",
        "assistBoard": "assist.board",
        "marketCard": "market.card",
        "marketDetail": "market.detail",
        "chatToolCard": "chat.tool.card",
    },
    "classes": {},
    "modules": [],
    "rpc": [],
    "iframe_rpc": [],
    "contribution_kinds": [
        "theme",
        "settings",
        "context_menu",
        "search_mode",
        "ui_override",
        "js_module",
    ],
}

_WIDGET_MARKUP: dict[str, str] = {
    "card": '<div class="ea-ui-card">{body}</div>',
    "panel": '<div class="ea-ui-panel">{body}</div>',
    "row": (
        '<div class="ea-ui-row"><div class="ea-ui-row-info">'
        '<div class="ea-ui-row-title">{title}</div>'
        '<div class="ea-ui-row-desc">{desc}</div></div>'
        '<div class="ea-ui-row-control">{control}</div></div>'
    ),
    "button": '<button class="ea-ui-btn" data-eaui-action="{action}">{label}</button>',
    "switch": (
        '<label class="ea-ui-switch"><input type="checkbox" data-eaui-action="{action}" /><span class="ea-ui-switch-slider"></span></label>'
    ),
    "input": ('<input class="ea-ui-input" data-eaui-action="{action}" placeholder="{placeholder}" />'),
    "progress": ('<div class="ea-ui-progress"><div class="ea-ui-progress-bar" style="width:{percent}%"></div></div>'),
}

_TEMPLATE_KINDS = ("full", "backend", "ui", "tool", "skill")

#: Template shape -> plugin kind whose canonical prefix the package carries.
_TEMPLATE_PLUGIN_KIND: dict[str, PluginKind] = {
    "full": PluginKind.CORE,
    "backend": PluginKind.CORE,
    "ui": PluginKind.CORE,
    "tool": PluginKind.TOOL,
    "skill": PluginKind.SKILL,
}


def _slug_parts(name: str) -> tuple[str, str, str]:
    """Return ``(slug, dashed, underscored)`` for a user-supplied name."""
    raw = (name or "pomodoro").strip() or "pomodoro"
    for prefix in PLUGIN_PACKAGE_PREFIXES:
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-") or "pomodoro"
    return slug, slug.replace("_", "-"), slug.replace("-", "_")


def _package_names(name: str, kind: str) -> tuple[str, str, str, str]:
    """Return ``(slug, dist, module, class_name)`` for the requested kind.

    The import module mirrors the distribution name (``ea-plugin-pomodoro`` ->
    ``ea_plugin_pomodoro``), which is what the existing bundled packages use
    and what the entry point / package-data table expect.  The package prefix
    follows the four-kind mapping: core templates use ``ea-plugin-*``, tools
    ``ea-tool-*`` and skills ``ea-skill-*``.
    """
    slug, dashed, _ = _slug_parts(name)
    prefix = plugin_package_prefix(_TEMPLATE_PLUGIN_KIND.get(kind, PluginKind.CORE))
    dist = f"{prefix}{dashed}"
    module = dist.replace("-", "_")
    class_name = "".join(part[:1].upper() + part[1:] for part in dashed.split("-") if part)
    return slug, dist, module, class_name or "Plugin"


def _render(template: str, values: dict[str, Any]) -> str:
    """Substitute ``__TOKEN__`` placeholders without touching literal braces."""
    out = template
    for key, value in values.items():
        out = out.replace(f"__{key}__", str(value))
    return out


def ui_contract() -> dict[str, Any]:
    """Return the frontend plugin contract in one machine-readable block.

    The contract is read from the compiled ``contract.json`` when it ships
    beside the SDK (development checkout or CLI ``sdk`` output); a compact
    built-in fallback keeps the tool useful in a minimal install.  Widget
    markup is included because the ``.d.ts`` alone does not show the HTML
    classes an author must actually write.
    """
    candidates = [
        Path(__file__).resolve().parents[3] / "cli" / "ea_plugin_cli" / "sdk_dist" / "contract.json",
        Path(__file__).resolve().parents[3] / "sdk" / "dist" / "contract.json",
    ]
    contract = dict(_UI_CONTRACT_FALLBACK)
    for candidate in candidates:
        try:
            if candidate.is_file():
                loaded = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    contract.update(loaded)
                    break
        except (OSError, ValueError):
            continue
    contract["mount_points"] = [
        "sidebar",
        "panel",
        "chat-overlay",
        "settings",
        "search",
        "agents",
    ]
    contract["widgets"] = _WIDGET_MARKUP
    contract["runtimes"] = {
        "worker": (
            "ui_contributions js_module (ui/plugin.js) runs in a DOM-less "
            "worker. render()/setSlot() inject sanitized HTML; use "
            "data-eaui-action on clickable elements and definePluginUi.onDom."
        ),
        "iframe": (
            "ui_providers mounts an HTML file in a sandboxed iframe with real "
            "DOM and window.encre.post('action', {kind, action, payload, "
            "requestId}). Use this for a full interactive panel."
        ),
    }
    contract["flow"] = {
        "frontend_to_backend": (
            "post/actions.send(kind, action, payload) -> plugin_ui_action -> context.ws_handlers.register('plugin_ui_action', handler)"
        ),
        "backend_to_frontend": (
            "handler returns {'ok': True, 'data': {...}} -> plugin_ui_result "
            "-> iframe receives message {type:'event', name:'ui_result'} or "
            "worker receives on('ui_result')"
        ),
        "push": "context.broadcast.send('plugin_<name>_event', payload)",
    }
    try:
        from encre.storage.io import local_path
        from encre.storage.keys import storage_key

        resolved = local_path(storage_key("plugins"))
        contract["paths"] = {"plugins_dir": str(resolved) if resolved is not None else "<host-local>/plugins"}
    except Exception:
        contract["paths"] = {"plugins_dir": "<host-local>/plugins"}
    contract["build"] = {
        "cli": ["encre-plugin build <dist>", "encre-plugin verify <dist>"],
        "no_shell": (
            "Write the files from template(action='template') under a package "
            "directory (for example under the session files directory), then call "
            "manage(action='plugin_install', path='<package-dir>') — it copies, "
            "discovers and activates the package in one call."
        ),
    }
    return contract


def template(name: str = "pomodoro", kind: str = "full") -> dict[str, Any]:
    """Return a complete, writable plugin package for a new plugin.

    This is the zero-shell authoring path: every file is ready to write
    verbatim, and ``kind="full"`` is a working interactive pomodoro (backend
    tool + slash command + WS actions + sidebar iframe panel) that needs no
    build step.  The same generator backs ``encre-plugin init``.

    Args:
        name: Plugin name or slug.  ``ea-`` prefixes are stripped and the
            correct prefix for ``kind`` is applied.
        kind: ``full`` (default), ``backend``, ``ui``, ``tool`` or ``skill``.
    """
    shape = (kind or "full").strip().lower()
    if shape not in _TEMPLATE_KINDS:
        raise ValueError(f"unknown template kind: {kind}")
    slug, dist, module, class_name = _package_names(name, shape)
    title = " ".join(part[:1].upper() + part[1:] for part in slug.split("-"))
    tool_name = slug.replace("-", "_")
    focus, break_minutes = 25, 5

    values = {
        "DIST": dist,
        "MODULE": module,
        "SLUG": slug,
        "TITLE": title,
        "TOOL": tool_name,
        "CLS": class_name,
        "EP": slug,
        "SKILL": slug,
        "FOCUS": focus,
        "BREAK": break_minutes,
    }
    files: dict[str, str] = {
        "pyproject.toml": _render(_TEMPLATE_PYPROJECT, values),
        f"{module}/__init__.py": f'"""{dist}."""\n',
        "README.md": _render(_TEMPLATE_README, values),
    }

    if shape == "full":
        files[f"{module}/plugin.py"] = _render(_TEMPLATE_PLUGIN_FULL, values)
        files[f"{module}/ui/panel.html"] = _render(_TEMPLATE_PANEL_HTML, values)
    elif shape == "backend":
        files[f"{module}/plugin.py"] = _render(_TEMPLATE_PLUGIN_BACKEND, values)
    elif shape == "ui":
        files[f"{module}/plugin.py"] = _render(_TEMPLATE_PLUGIN_UI, values)
        files[f"{module}/ui/src/index.ts"] = _render(_TEMPLATE_UI_TS, values)
    elif shape == "tool":
        files[f"{module}/plugin.py"] = _render(_TEMPLATE_PLUGIN_TOOL, values)
        files[f"{module}/tool.py"] = _render(_TEMPLATE_TOOL_PY, values)
        files[f"{module}/skills/tool-{slug}.md"] = _render(_TEMPLATE_TOOL_SKILL_MD, values)
    else:
        files[f"{module}/plugin.py"] = _render(_TEMPLATE_PLUGIN_SKILL, values)
        files[f"{module}/skills/{slug}/SKILL.md"] = _render(_TEMPLATE_SKILL_MD, values)

    next_steps = [
        f"Materialize every file in `files` under {dist}/ (encre-plugin init does this automatically).",
        f"Call manage(action='plugin_install', path='<path-to-{dist}>') — it copies "
        "the package into the plugin root, discovers it and auto-activates it in "
        "one call. Relative paths resolve against the current workspace or "
        "session files directory; no manual copy and no plugin_restart follow-up.",
        "Check the returned state / package and manage(action='plugin_list'); if "
        "the package stays inactive (e.g. a deferred/manual activation policy), "
        "start it with manage(action='plugin_activate', name='<dist>').",
        "A PENDING third-party package is approved with manage(action='plugin_install', name='<tool-or-package>').",
        f"Verify with manage(action='discover', query='{dist}') — every card "
        "returned is already installed and active, ready to call directly.",
    ]
    if shape == "ui":
        next_steps.append(f"Build the worker bundle: encre-plugin build {dist}")
    notes = [
        "The manifest is a PluginManifest class attribute in plugin.py; there is no manifest.json.",
        "Import only from encre.pluginapi (and its facade submodules).",
        "A full/backend plugin registers a tool, a slash command and a plugin_ui_action handler.",
        "A ui_providers entry_point is an HTML file; a js_module points at ui/plugin.js.",
        "A skill package is discovered from skills/<name>/SKILL.md; no get_skills() is needed.",
    ]
    return {
        "kind": shape,
        "dist": dist,
        "module": module,
        "files": files,
        "needs_sdk": shape == "ui",
        "next_steps": next_steps,
        "notes": notes,
    }


def describe(registry: Any = None) -> dict[str, Any]:
    """Return the full machine-readable description of the plugin API.

    Args:
        registry: Optional live ``ServiceRegistry``; when supplied the seam
            entries report the provider currently serving each seam.
    """
    import encre.pluginapi as api

    return {
        "exports": sorted(name for name in dir(api) if not name.startswith("_") and name.isidentifier()),
        "surfaces": surfaces(),
        "seams": seams(registry),
        "manifest": manifest(),
        "submodules": list(SUBFACADE_NAMES),
        "ui": ui_contract(),
        "template_kinds": list(_TEMPLATE_KINDS),
    }


__all__ = [
    "describe",
    "manifest",
    "seams",
    "surfaces",
    "symbol",
    "template",
    "ui_contract",
]
