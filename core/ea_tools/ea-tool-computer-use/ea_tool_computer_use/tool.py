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

"""The ``computer`` tool: desktop automation via the vendored engine.

Design contract
---------------
* **Accessibility tree, not pixels.** Every observation is a structured UI
  tree from the OS accessibility API (UIA / AX / AT-SPI). There is no OCR,
  no screenshot matching and no vision-model requirement.
* **Refs, not coordinates.** ``snapshot`` returns qualified refs such as
  ``@s8f3k2p9:e5``. Actions target a ref; coordinate commands exist only for
  the few cases where an element has no accessible surface.
* **Observe, act, observe.** Refs die with their snapshot. On
  ``STALE_REF`` / ``AMBIGUOUS_TARGET`` the caller must snapshot again; the
  tool never guesses between candidates.
* **Cheap by default.** ``observe`` asks for a skeleton, interactive-only,
  compact tree. Dense Electron apps time out on a full walk (measured:
  Trae/OpenCode/Harness fail at the 3000 ms default deadline; the skeleton
  returns in ~2.4 s), and a full browser tree costs ~39 KB of JSON, roughly
  ten thousand tokens, so the tree is trimmed to a ref digest and the model
  drills in with ``root``.

The engine binary is resolved by the ``_binary`` module and is never imported
in process; the ``_runner`` module owns the argv plumbing, including the
Windows rule that a ref must never pass through a shell.
"""

import asyncio
import base64
import json
import re
import threading
from pathlib import Path
from typing import Any

from encre.pluginapi import runtime as _runtime
from encre.pluginapi.fs import read_bytes, temp_dir
from encre.pluginapi.tools import build_tool

from ea_tool_computer_use import _human
from ea_tool_computer_use._binary import (
    BinaryUnavailableError,
    UnsupportedPlatformError,
    ensure_binary,
)
from ea_tool_computer_use._binary import (
    describe as describe_binary,
)
from ea_tool_computer_use._mcp import McpError, McpSession
from ea_tool_computer_use._runner import AgentDesktopError, AgentDesktopRunner, Envelope
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

#: Maximum number of element refs kept in a single observation digest.
MAX_REFS = 200

#: Maximum characters of an element name retained in the digest.
MAX_NAME_CHARS = 120

#: Engine deadline (ms) for a full, non-skeleton accessibility walk.
FULL_OBSERVE_TIMEOUT_MS = 15000

#: Engine deadline (ms) for the default skeleton walk.
SKELETON_OBSERVE_TIMEOUT_MS = 5000

#: Read-only actions, safe to run in parallel with one another.
_READONLY_ACTIONS: frozenset[str] = frozenset(
    {
        "observe",
        "find",
        "get",
        "is",
        "screenshot",
        "status",
        "list_apps",
        "list_windows",
        "clipboard_get",
        "notifications",
    }
)

#: Mutating actions (UI, clipboard, application lifetime) reported as destructive.
_DESTRUCTIVE_ACTIONS: frozenset[str] = frozenset(
    {
        "click",
        "double_click",
        "triple_click",
        "right_click",
        "type",
        "set_value",
        "clear",
        "focus",
        "select",
        "toggle",
        "check",
        "uncheck",
        "expand",
        "collapse",
        "scroll",
        "scroll_to",
        "press",
        "hover",
        "drag",
        "mouse_move",
        "mouse_click",
        "mouse_wheel",
        "launch",
        "close_app",
        "focus_window",
        "resize_window",
        "move_window",
        "minimize",
        "maximize",
        "restore",
        "clipboard_set",
        "clipboard_clear",
        "dismiss_notification",
    }
)

#: Actions that take a single qualified ``<REF>`` positional argument and nothing else.
_REF_ONLY: frozenset[str] = frozenset(
    {
        "click",
        "double_click",
        "triple_click",
        "right_click",
        "clear",
        "focus",
        "toggle",
        "check",
        "uncheck",
        "expand",
        "collapse",
        "scroll_to",
    }
)

#: Tool action name to engine subcommand mapping, for the actions whose argv
#: is a ref plus fixed flags. Kept as data so the dispatch stays readable.
_SUBCOMMAND: dict[str, str] = {
    "observe": "snapshot",
    "screenshot": "screenshot",
    "click": "click",
    "double_click": "double-click",
    "triple_click": "triple-click",
    "right_click": "right-click",
    "type": "type",
    "set_value": "set-value",
    "clear": "clear",
    "focus": "focus",
    "select": "select",
    "toggle": "toggle",
    "check": "check",
    "uncheck": "uncheck",
    "expand": "expand",
    "collapse": "collapse",
    "scroll": "scroll",
    "scroll_to": "scroll-to",
    "press": "press",
    "hover": "hover",
    "drag": "drag",
    "mouse_move": "mouse-move",
    "mouse_click": "mouse-click",
    "mouse_wheel": "mouse-wheel",
    "launch": "launch",
    "close_app": "close-app",
    "list_apps": "list-apps",
    "list_windows": "list-windows",
    "focus_window": "focus-window",
    "resize_window": "resize-window",
    "move_window": "move-window",
    "minimize": "minimize",
    "maximize": "maximize",
    "restore": "restore",
    "clipboard_get": "clipboard-get",
    "clipboard_set": "clipboard-set",
    "clipboard_clear": "clipboard-clear",
    "find": "find",
    "get": "get",
    "is": "is",
    "notifications": "list-notifications",
    "dismiss_notification": "dismiss-notification",
    "wait": "wait",
    "status": "status",
    "version": "version",
}

#: Characters stripped from the session id to form the engine namespace token.
_SESSION_RE = re.compile(r"[^A-Za-z0-9_-]+")

_runner: AgentDesktopRunner | None = None


# ---------------------------------------------------------------------------
# Session token derivation and process-wide runner management
# ---------------------------------------------------------------------------


def _session_token() -> str:
    """Return the engine namespace token for the current harness session.

    Refs resolve only inside the session that produced them, so the token is
    derived from the harness session id instead of being generated per call.
    An empty or unbound session falls back to ``ea-default``.
    """
    raw = ""
    try:
        raw = str(_runtime.get_session_id() or "")
    except Exception:  # pragma: no cover - runtime not bound outside a loop
        raw = ""
    token = _SESSION_RE.sub("-", raw).strip("-")[:64]
    return token or "ea-default"


def _get_runner() -> AgentDesktopRunner:
    """Return the process-wide runner, rebinding it when the session changes.

    The runner is keyed by session token; a new harness session gets a fresh
    ``AgentDesktopRunner`` with its own engine process namespace.
    """
    global _runner
    token = _session_token()
    if _runner is None or _runner.session != token:
        _runner = AgentDesktopRunner(session=token)
    return _runner


def _global_flags(params: dict[str, Any]) -> list[str]:
    """Return engine flags that must precede the subcommand (global scope).

    Adds ``--headed`` when physical input is requested so pointer moves and
    focus changes reach the real desktop.
    """
    flags: list[str] = []
    if params.get("headed"):
        # Physical input moves the pointer and may steal focus. It is off by
        # default so a headless action never disturbs the user's desktop.
        flags.append("--headed")
    return flags


def _opt(args: list[str], flag: str, value: Any) -> None:
    """Append ``flag value`` to ``args`` when ``value`` is set.

    Skips ``None``, empty strings and ``False`` so optional engine flags are
    only emitted for parameters the caller actually supplied.
    """
    if value is None or value == "" or value is False:
        return
    args += [flag, str(value)]


def _flag(args: list[str], flag: str, enabled: Any) -> None:
    """Append the valueless boolean switch ``flag`` when ``enabled`` is truthy."""
    if enabled:
        args.append(flag)


def _ref_arg(params: dict[str, Any], action: str) -> str:
    """Return the required ``ref`` parameter or raise a user-facing error.

    Raises ``ValueError`` when the ref is missing or is not qualified with a
    snapshot id (``@<snapshot_id>:eN``), which happens when the caller reuses
    a ref from an expired snapshot.
    """
    ref = str(params.get("ref") or "").strip()
    if not ref:
        raise ValueError(f"action '{action}' requires a 'ref' from the last observe (for example @s8f3k2p9:e5)")
    if ref.startswith("@") and ":" not in ref:
        raise ValueError(
            f"'{ref}' is missing its snapshot id. Refs are only valid as "
            "@<snapshot_id>:eN — call observe again and use a ref from the "
            "new tree."
        )
    return ref


def _xy(params: dict[str, Any], name: str = "xy") -> str:
    """Return the ``x,y`` string the engine expects for coordinate actions.

    Prefers the explicit ``xy`` parameter when present, otherwise builds the
    pair from ``x`` and ``y``. Raises ``ValueError`` when either coordinate is
    absent and ``xy`` was not supplied.
    """
    if name == "xy" and params.get("xy"):
        return str(params["xy"])
    x, y = params.get("x"), params.get("y")
    if x is None or y is None:
        raise ValueError("coordinate actions require 'x' and 'y'")
    return f"{int(x)},{int(y)}"


# ---------------------------------------------------------------------------
# Engine argv construction (tool action to subcommand slice)
# ---------------------------------------------------------------------------


def _build_argv(action: str, params: dict[str, Any]) -> tuple[list[str], str | None, dict[str, Any]]:
    """Translate one tool call into engine argv for the CLI transport.

    Args:
        action: Tool action name (a key of ``_SUBCOMMAND``).
        params: Tool parameters passed by the model.

    Returns:
        ``(args, stdin_text, meta)``: ``args`` is the subcommand slice with
        the global flags already prepended, ``stdin_text`` is piped to the
        child for the ``--stdin`` variants, and ``meta`` carries tool-side
        hints such as the screenshot path to attach.

    Raises:
        ValueError: When the action is unknown or a required parameter is
            absent.
    """
    command = _SUBCOMMAND.get(action)
    if command is None:
        raise ValueError(f"unknown action '{action}'")

    args = _global_flags(params)
    meta: dict[str, Any] = {}
    stdin_text: str | None = None
    timeout_ms = params.get("timeout_ms")

    args.append(command)

    if action == "observe":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--surface", params.get("surface"))
        _opt(args, "--root", params.get("root"))
        _opt(args, "--max-depth", params.get("max_depth"))
        if params.get("skeleton", True) and not params.get("root"):
            args.append("--skeleton")
        if params.get("compact", True):
            args.append("--compact")
        if params.get("interactive", True):
            args.append("-i")
        if params.get("include_bounds"):
            args.append("--include-bounds")
        _opt(args, "--wait-for", params.get("wait_for"))
        _opt(args, "--wait-for-gone", params.get("wait_for_gone"))
        default_deadline = SKELETON_OBSERVE_TIMEOUT_MS if params.get("skeleton", True) else FULL_OBSERVE_TIMEOUT_MS
        args += ["--timeout-ms", str(timeout_ms or default_deadline)]

    elif action == "screenshot":
        path = Path(temp_dir(prefix="encre-shot-")) / "shot.png"
        args += [str(path)]
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--screen", params.get("screen"))
        meta["screenshot_path"] = str(path)

    elif action in _REF_ONLY or action in ("type", "set_value", "select", "get", "is"):
        args.append(_ref_arg(params, action))
        if action == "type":
            text = params.get("text")
            if text is None:
                raise ValueError("action 'type' requires 'text'")
            # --stdin keeps the payload out of the process argument list and
            # avoids Windows command-line quoting problems with non-ASCII text.
            args.append("--stdin")
            stdin_text = str(text)
            _opt(args, "--interval-ms", params.get("interval_ms"))
        elif action == "set_value":
            value = params.get("value", params.get("text"))
            if value is None:
                raise ValueError("action 'set_value' requires 'value'")
            args.append("--stdin")
            stdin_text = str(value)
        elif action == "select":
            value = params.get("value", params.get("text"))
            if value is None:
                raise ValueError("action 'select' requires 'value'")
            args.append(str(value))
        elif action in ("get", "is"):
            _opt(args, "--property", params.get("property"))
        _opt(args, "--timeout-ms", timeout_ms)

    elif action == "scroll":
        args.append(_ref_arg(params, action))
        _opt(args, "--direction", params.get("direction"))
        _opt(args, "--amount", params.get("amount"))
        _opt(args, "--timeout-ms", timeout_ms)

    elif action == "press":
        combo = params.get("key") or params.get("combo")
        if not combo:
            raise ValueError("action 'press' requires 'key' (e.g. 'ctrl+c')")
        args.append(str(combo))
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        if params.get("force"):
            args.append("--force")

    elif action == "hover":
        if params.get("ref"):
            args.append(str(params["ref"]))
        else:
            _opt(args, "--xy", _xy(params))
        _opt(args, "--duration", params.get("duration"))

    elif action == "drag":
        _opt(args, "--from", params.get("from_ref"))
        if not params.get("from_ref"):
            _opt(args, "--from-xy", _xy(params, "from_xy") if params.get("from_xy") else _xy(params))
        _opt(args, "--to", params.get("to_ref"))
        if not params.get("to_ref"):
            if params.get("to_xy"):
                _opt(args, "--to-xy", params["to_xy"])
            else:
                x2, y2 = params.get("x2"), params.get("y2")
                if x2 is None or y2 is None:
                    raise ValueError("action 'drag' requires 'to_ref' or 'to_xy'/'x2,y2'")
                _opt(args, "--to-xy", f"{int(x2)},{int(y2)}")
        _opt(args, "--duration", params.get("duration"))

    elif action == "mouse_move":
        _opt(args, "--xy", _xy(params))

    elif action == "mouse_click":
        _opt(args, "--xy", _xy(params))
        _opt(args, "--button", params.get("button"))
        _opt(args, "--count", params.get("count"))

    elif action == "mouse_wheel":
        _opt(args, "--x", params.get("x"))
        _opt(args, "--y", params.get("y"))
        _opt(args, "--dy", params.get("amount"))
        _opt(args, "--dx", params.get("dx"))

    elif action == "launch":
        app = params.get("app")
        if not app:
            raise ValueError("action 'launch' requires 'app'")
        args.append(str(app))
        _flag(args, "--activate", params.get("activate"))
        _opt(args, "--cwd", params.get("cwd"))
        for value in params.get("arg") or []:
            _opt(args, "--arg", value)

    elif action == "close_app":
        app = params.get("app")
        if not app:
            raise ValueError("action 'close_app' requires 'app'")
        args.append(str(app))
        if params.get("force"):
            args.append("--force")

    elif action == "list_apps" or action == "list_windows":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--timeout-ms", timeout_ms)

    elif action == "focus_window":
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--app", params.get("app"))
        _opt(args, "--title", params.get("title"))

    elif action == "resize_window":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--width", params.get("width"))
        _opt(args, "--height", params.get("height"))
        if not params.get("width") or not params.get("height"):
            raise ValueError("action 'resize_window' requires 'width' and 'height'")

    elif action == "move_window":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--x", params.get("x"))
        _opt(args, "--y", params.get("y"))
        if params.get("x") is None or params.get("y") is None:
            raise ValueError("action 'move_window' requires 'x' and 'y'")

    elif action in ("minimize", "maximize", "restore"):
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))

    elif action == "clipboard_get":
        _opt(args, "--format", params.get("format"))

    elif action == "clipboard_set":
        text = params.get("text")
        if text is None:
            raise ValueError("action 'clipboard_set' requires 'text'")
        args.append("--stdin")
        stdin_text = str(text)

    elif action == "clipboard_clear":
        pass

    elif action == "find":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--window-id", params.get("window_id"))
        _opt(args, "--root", params.get("root"))
        _opt(args, "--surface", params.get("surface"))
        _opt(args, "--role", params.get("role"))
        _opt(args, "--name", params.get("name"))
        _opt(args, "--text", params.get("text"))
        _opt(args, "--value", params.get("value"))
        _opt(args, "--state", params.get("state"))
        _opt(args, "--limit", params.get("limit"))
        if params.get("exact"):
            args.append("--exact")
        _opt(args, "--timeout-ms", timeout_ms)

    elif action == "notifications":
        _opt(args, "--app", params.get("app"))
        _opt(args, "--text", params.get("text"))
        _opt(args, "--limit", params.get("limit"))

    elif action == "dismiss_notification":
        if params.get("index") is None:
            raise ValueError("action 'dismiss_notification' requires 'index'")
        args.append(str(int(params["index"])))
        _opt(args, "--app", params.get("app"))

    elif action == "wait":
        if params.get("ms") is not None:
            args.append(str(int(params["ms"])))
        _opt(args, "--element", params.get("ref"))
        _opt(args, "--text", params.get("text"))
        _opt(args, "--window", params.get("window"))
        _opt(args, "--timeout", params.get("timeout_ms"))
        if len(args) <= 1 + len(_global_flags(params)):
            raise ValueError("action 'wait' needs one of 'ms', 'ref', 'text' or 'window'")

    elif action in ("status", "version"):
        pass

    return args, stdin_text, meta


# ---------------------------------------------------------------------------
# Result shaping (snapshot digest and error payload rendering)
# ---------------------------------------------------------------------------


def _trim_name(value: Any) -> str:
    """Collapse whitespace and cap an element name for the digest.

    Returns the name with runs of whitespace replaced by a single space,
    trimmed to ``MAX_NAME_CHARS`` characters.
    """
    text = " ".join(str(value or "").split())
    return text[:MAX_NAME_CHARS]


def _collect_refs(node: Any, out: list[dict[str, Any]], limit: int) -> int:
    """Collect ``(ref, role, name)`` entries depth-first until ``limit`` is met.

    Recurses into dict nodes and lists. Each element contributes one digest
    entry when it has a ``ref_id``; the total count of refs encountered is
    returned even when the output list is capped, so the caller can report
    truncation.
    """
    total = 0
    if isinstance(node, dict):
        ref = node.get("ref_id")
        if ref:
            total += 1
            if len(out) < limit:
                entry: dict[str, Any] = {
                    "ref": ref,
                    "role": node.get("role") or "",
                }
                name = _trim_name(node.get("name") or node.get("value"))
                if name:
                    entry["name"] = name
                actions = node.get("available_actions")
                if actions:
                    entry["actions"] = list(actions)[:6]
                children_count = node.get("children_count")
                if children_count:
                    entry["children"] = children_count
                out.append(entry)
        for child in node.get("children") or []:
            total += _collect_refs(child, out, limit)
    elif isinstance(node, list):
        for item in node:
            total += _collect_refs(item, out, limit)
    return total


def _observation(data: dict[str, Any]) -> dict[str, Any]:
    """Turn a raw snapshot payload into a compact, model-friendly digest.

    Builds the digest from the tree, carrying over the app name, snapshot id,
    ref count and completeness flag. Adds ``truncated``/``hint`` keys when
    refs were capped or the walk found nothing interactive.
    """
    refs: list[dict[str, Any]] = []
    total = _collect_refs(data.get("tree") or {}, refs, MAX_REFS)
    digest: dict[str, Any] = {
        "app": data.get("app") or "",
        "snapshot_id": data.get("snapshot_id") or "",
        "ref_count": data.get("ref_count") if data.get("ref_count") is not None else total,
        "complete": data.get("complete"),
        "refs": refs,
    }
    if total > len(refs):
        digest["truncated"] = True
        digest["shown"] = len(refs)
        digest["hint"] = "Tree truncated. Call observe again with 'root' set to a container ref to get its children only."
    if not refs:
        digest["hint"] = "No interactive refs. Retry with interactive=false or surface='desktop' / 'taskbar' to widen the walk."
    return digest


def _attach_image(png_bytes: bytes) -> bool:
    """Hand one PNG to the tool-result image channel.

    Returns ``True`` when the image was attached, ``False`` when the runtime
    is not bound or the channel raised (logged as a warning).
    """
    try:
        _runtime.set_pending_tool_images(
            _runtime.get_session_id(),
            _runtime.get_current_tool_call_id(),
            [{"media_type": "image/png", "data": base64.b64encode(png_bytes).decode("ascii")}],
        )
        return True
    except Exception as exc:  # pragma: no cover - runtime not bound
        logger.warning("could not attach screenshot: %s", exc)
        return False


def _error_payload(exc: Exception) -> dict[str, Any]:
    """Render a failure as data the model can act on.

    Maps engine, platform, argument and internal errors to a payload with an
    ``error``, ``code`` and ``retryable`` field, and adds a targeted ``hint``
    for stale refs, timeouts and policy denials.
    """
    if isinstance(exc, AgentDesktopError):
        payload = exc.to_dict()
        if exc.code in ("STALE_REF", "AMBIGUOUS_TARGET"):
            payload["hint"] = "The tree changed. Call observe again and use a ref from the new snapshot; refs never survive a UI change."
        elif exc.code == "TIMEOUT":
            payload["hint"] = (
                "The accessibility walk exceeded its deadline. Retry with "
                "skeleton=true (default) and drill into one container with "
                "'root', or raise timeout_ms."
            )
        elif exc.code == "POLICY_DENIED":
            payload["hint"] = "Physical input is disabled. Set headed=true only when the user expects pointer/focus side effects."
        return payload
    if isinstance(exc, (UnsupportedPlatformError, BinaryUnavailableError)):
        return {"error": str(exc), "code": "ENGINE_UNAVAILABLE", "retryable": False}
    if isinstance(exc, ValueError):
        return {"error": str(exc), "code": "INVALID_ARGS", "retryable": False}
    return {"error": f"{type(exc).__name__}: {exc}", "code": "INTERNAL", "retryable": False}


# ---------------------------------------------------------------------------
# Entry point and result dispatch
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Warm MCP sessions (one persistent engine process)
# ---------------------------------------------------------------------------

#: Actions whose MCP argument shape is not verified, or that take positional
#: arguments the MCP surface does not expose. These always use the one-shot
#: CLI transport.
_CLI_ONLY_ACTIONS: frozenset[str] = frozenset({"press", "select", "drag", "hover", "mouse_wheel", "scroll", "set_value"})

#: Tool parameter name to MCP argument name mapping, for names that differ.
_MCP_RENAMES: dict[str, str] = {"ref": "ref_id", "interactive": "interactive_only"}

#: One warm MCP session per (harness session, headed) pair.
_sessions: dict[tuple[str, bool], McpSession] = {}
_sessions_lock = threading.Lock()


def _mcp_session(headed: bool) -> McpSession:
    """Return the warm MCP session for this harness session and delivery mode.

    Creates a fresh ``McpSession`` when none is cached or the cached one is no
    longer alive; the engine binary is ensured before construction.
    """
    token = _session_token()
    key = (token, headed)
    with _sessions_lock:
        session = _sessions.get(key)
        if session is None or not session.alive:
            session = McpSession(ensure_binary(), headed=headed, session=token)
            _sessions[key] = session
    return session


def _mcp_arguments(session: McpSession, tool_name: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
    """Map tool parameters onto the engine's MCP schema for ``tool_name``.

    Validation is done against the server's own schema, so an argument the
    engine does not take is dropped instead of being guessed at, and a missing
    required argument raises `McpError`, which makes the caller fall back to
    the CLI path rather than sending a wrong request.

    The tool's own observation defaults are applied here as well: they live in
    `_build_argv` for the CLI path, and without them the MCP path would
    silently request a full tree (measured 141 refs versus a 6-ref skeleton).

    Args:
        session: The warm MCP session whose schema is consulted.
        tool_name: Engine MCP tool name (``desktop_<subcommand>``).
        action: Tool action name, used to apply observation defaults.
        params: Tool parameters supplied by the model.

    Returns:
        The argument dict to send, filtered to schema properties with the
        observation defaults applied.

    Raises:
        McpError: When a schema-required argument is missing from the call.
    """
    schema = (session.tools().get(tool_name) or {}).get("inputSchema") or {}
    properties = schema.get("properties") or {}
    required = schema.get("required") or []

    arguments: dict[str, Any] = {}
    for key, value in params.items():
        if key in ("action", "headed", "human", "timeout"):
            continue
        name = _MCP_RENAMES.get(key, key)
        if name not in properties or value is None or value == "" or value is False:
            continue
        arguments[name] = value

    if action == "observe" and "skeleton" in properties:
        if "root" not in arguments:
            arguments.setdefault("skeleton", True)
        arguments.setdefault("compact", True)
        arguments.setdefault("interactive_only", True)
        if "timeout_ms" in properties and "timeout_ms" not in arguments:
            arguments["timeout_ms"] = SKELETON_OBSERVE_TIMEOUT_MS if arguments.get("skeleton") else FULL_OBSERVE_TIMEOUT_MS

    if "xy" in properties and "xy" not in arguments and params.get("x") is not None and params.get("y") is not None:
        arguments["xy"] = f"{params['x']},{params['y']}"

    missing = [name for name in required if name not in arguments]
    if missing:
        raise McpError(f"{tool_name} requires {missing}, which this call did not provide")
    return arguments


async def _call_mcp(action: str, params: dict[str, Any], timeout: float) -> Envelope:
    """Invoke one action over the warm MCP session.

    Starts the session, maps the parameters, calls the engine tool and
    converts an error payload into an ``AgentDesktopError``.
    """
    session = _mcp_session(bool(params.get("headed")))
    await asyncio.to_thread(session.start)
    tool_name = "desktop_" + _SUBCOMMAND[action].replace("-", "_")
    arguments = _mcp_arguments(session, tool_name, action, params)
    payload = await asyncio.to_thread(session.call_tool, tool_name, arguments, timeout)
    if not payload.get("ok", True):
        error = payload.get("error") or {}
        raise AgentDesktopError(
            str(error.get("message") or error.get("code") or f"{tool_name} failed"),
            code=str(error.get("code") or ""),
            suggestion=str(error.get("suggestion") or ""),
            retry=str(((error.get("disposition") or {}).get("retry")) or ""),
            details=error.get("details"),
            command=str(payload.get("command") or ""),
        )
    return Envelope.from_payload(payload)


def _cursor_position(session: McpSession, fallback: tuple[float, float]) -> tuple[float, float]:
    """Read the pointer position, or synthesise a plausible start point.

    Returns the engine cursor position when available, else the supplied
    ``fallback`` (used as the starting point of a human-like approach path).
    """
    try:
        payload = session.call_tool("desktop_get_cursor_position", {}, timeout=10.0)
        data = payload.get("data") or {}
        x, y = data.get("x"), data.get("y")
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            return float(x), float(y)
    except Exception:
        pass
    return fallback


async def _human_pointer(action: str, params: dict[str, Any], timeout: float) -> dict:
    """Deliver a pointer action along a human-like approach path.

    Requires physical delivery: the accessibility API cannot move a cursor, so
    this always uses the headed session regardless of the ``headed`` flag.
    When ``x``/``y`` are missing it returns an ``INVALID_ARGS`` payload instead
    of raising.
    """
    if params.get("x") is None or params.get("y") is None:
        return {
            "error": "human pointer motion needs x and y; use a ref-based action for semantic delivery",
            "code": "INVALID_ARGS",
        }

    session = _mcp_session(True)
    await asyncio.to_thread(session.start)
    target = (float(params["x"]), float(params["y"]))
    start = await asyncio.to_thread(_cursor_position, session, (target[0] - 160.0, target[1] - 120.0))

    async def call(name: str, arguments: dict) -> dict:
        return await asyncio.to_thread(session.call_tool, name, arguments, timeout)

    if action == "mouse_move":
        stats = await _human.move(call, start, target)
        return {"command": "mouse-move", "human": True, "from": list(start), **stats}

    result = await _human.click(
        call,
        start,
        target,
        button=str(params.get("button") or "left"),
        count=int(params.get("count") or 1),
    )
    return {
        "command": "mouse-click",
        "human": True,
        "from": list(start),
        "to": list(target),
        **result,
    }


async def _observe_fast(params: dict[str, Any], timeout: float) -> Envelope | None:
    """Try the cheap observation: the app's focused surface.

    A window-wide accessibility walk costs about 3.9 s on a dense Electron app
    because the engine enumerates the whole subtree; reading only the focused
    surface costs about 0.17 s (measured on Trae CN). It returns the same tree
    for a single-window app, so it is tried first and falls back silently.

    Args:
        params: Tool parameters for the observation.
        timeout: Per-call timeout in seconds.

    Returns:
        The envelope when the fast path produced refs, else ``None``.
    """
    fast = dict(params)
    fast["surface"] = "focused"
    try:
        envelope = await _call_mcp("observe", fast, timeout)
    except (AgentDesktopError, McpError):
        return None
    data = envelope.data if isinstance(envelope.data, dict) else {}
    if not data.get("ref_count"):
        return None
    data["via"] = "focused-surface"
    return envelope


async def _windows_for(runner: AgentDesktopRunner, app: str, timeout: float = 20.0) -> list[dict[str, Any]]:
    """Best-effort window listing for ``app``; never raises.

    Returns an empty list when ``app`` is blank or the engine call fails, so
    the caller can diff window ids around a launch without extra error
    handling.
    """
    if not app:
        return []
    try:
        envelope = await runner.run(["list-windows", "--app", app], timeout=timeout)
    except Exception:
        return []
    return envelope.data if isinstance(envelope.data, list) else []


async def computer_execute(**params: Any) -> str:
    """Run one computer-control action and return a JSON string.

    Dispatches ``observe``/``find``/``wait``/``launch`` through the warm MCP
    session (falling back to the one-shot CLI for actions the MCP surface
    cannot express) and shapes the result into a model-friendly JSON payload.
    Never raises; failures are returned as ``_error_payload`` JSON.
    """
    action = str(params.pop("action", "") or "").strip()
    if not action:
        return json.dumps({"error": "action is required", "code": "INVALID_ARGS"})

    # App-wide device permission gate: display for screenshots, input for
    # pointer/keyboard/clipboard/window mutations, system for read-only
    # observation.  Mirrors the safety engine's hard-floor check for direct
    # callers outside the executor.
    try:
        from encre.pluginapi.device import COMPUTER_ACTION_CATEGORIES, is_device_permission_allowed

        category = COMPUTER_ACTION_CATEGORIES.get(action)
        if category and not is_device_permission_allowed(category):
            return json.dumps(
                {
                    "error": (
                        f"Device permission '{category}' is disabled in "
                        "Settings > Device Permissions."
                    ),
                    "code": "POLICY_DENIED",
                    "category": category,
                },
                ensure_ascii=False,
            )
    except Exception:
        logger.debug("device permission check skipped", exc_info=True)

    if action == "engine":
        return json.dumps(describe_binary(), ensure_ascii=False)

    try:
        args, stdin_text, meta = _build_argv(action, params)
    except ValueError as exc:
        return json.dumps(_error_payload(exc), ensure_ascii=False)

    runner = _get_runner()
    timeout_s = (params.get("timeout_ms") or 60000) / 1000.0
    if action in ("observe", "find", "wait", "launch"):
        timeout_s = max(timeout_s, 90.0)

    # Pointer actions may be delivered along a human-like path. That needs
    # physical input plus a warm session (15-30 intermediate positions), so it
    # bypasses both the semantic ref path and the one-shot CLI.
    human = params.get("human")
    if human is None:
        human = action in ("mouse_move", "mouse_click")
    if human and action in ("mouse_move", "mouse_click"):
        return json.dumps(await _human_pointer(action, params, timeout_s), ensure_ascii=False)

    # A packaged app's launch PID is usually a shim, and titles are ambiguous
    # once another window of the same app is open. Diffing window ids around
    # the launch is the only reliable way to tell the caller which window it
    # just created, and prevents acting on the wrong document.
    before: list[dict[str, Any]] = []
    if action == "launch":
        before = await _windows_for(runner, str(params.get("app") or ""))

    # Use the warm MCP session first (one process for the whole conversation);
    # the one-shot CLI stays as the fallback for actions it cannot express.
    envelope: Envelope | None = None
    if action == "observe" and params.get("app") and not params.get("window_id") and not params.get("surface"):
        # Dense Electron apps cost about 3.9 s for a window-wide walk but
        # about 0.17 s for the focused surface; try the cheap read first.
        envelope = await _observe_fast(params, timeout_s)

    if envelope is None:
        try:
            if action in _CLI_ONLY_ACTIONS:
                raise McpError("action uses the CLI transport")
            envelope = await _call_mcp(action, params, timeout_s)
        except AgentDesktopError as exc:
            return json.dumps(_error_payload(exc), ensure_ascii=False)
        except McpError:
            try:
                envelope = await runner.run(args, timeout=timeout_s, stdin_text=stdin_text)
            except Exception as exc:
                return json.dumps(_error_payload(exc), ensure_ascii=False)

    if action == "observe":
        result = _observation(envelope.data if isinstance(envelope.data, dict) else {})
    elif action == "screenshot":
        path = meta.get("screenshot_path")
        attached = False
        png = b""
        try:
            png = read_bytes(path) if path else b""
        except OSError as exc:
            logger.warning("screenshot read failed: %s", exc)
        if png:
            attached = _attach_image(png)
        result = {
            "captured": bool(png),
            "bytes": len(png),
            "image_attached": attached,
            "hint": "" if attached else "Screenshot captured but not attached to context.",
        }
    elif isinstance(envelope.data, dict):
        result = dict(envelope.data)
        result.setdefault("command", envelope.command)
        if action == "launch":
            known = {str(w.get("id")) for w in before}
            after = await _windows_for(runner, str(params.get("app") or ""))
            created = [w for w in after if str(w.get("id")) not in known]
            result["windows"] = created
            if created:
                result["window_id"] = created[0].get("id")
            elif not result.get("window_id"):
                result["hint"] = (
                    "No new window was attributed to this launch. Use "
                    "list_windows to pick one by id before acting; do not "
                    "assume the frontmost window is yours."
                )
    elif isinstance(envelope.data, list):
        # Window and notification listings return a bare list; wrap it with a key.
        key = "windows" if action == "list_windows" else "items"
        result = {
            "command": envelope.command,
            "count": len(envelope.data),
            key: envelope.data,
        }
    else:
        result = {"command": envelope.command, "value": envelope.data}

    return json.dumps(result, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Tool schema (build_tool descriptor)
# ---------------------------------------------------------------------------

_ACTIONS = [*sorted(_SUBCOMMAND), "engine"]

computer_tool = build_tool(
    name="computer",
    description=(
        "WHAT: Operate desktop applications on Windows, macOS and Linux "
        "through the OS accessibility tree. Returns a compact digest of "
        "actionable element refs, not pixels. "
        "WHEN: Any task that needs a native GUI — read what an app shows, "
        "click/type/press, drive menus and dialogs, manage windows, read the "
        "clipboard, or capture a window image. "
        "HOW: 1) `observe` (optionally with `app`) returns refs like "
        "@s8f3k2p9:e5. 2) Act with an action targeting that `ref`. 3) "
        "`observe` again to verify. Refs expire when the UI changes: on "
        "STALE_REF or AMBIGUOUS_TARGET, observe again — never reuse an old "
        "ref. For dense Electron apps observe returns a skeleton; drill into "
        "one container with `root`. "
        "LIMITS: Default is headless semantic delivery — no pointer movement, "
        "no focus stealing. Set headed=true only when the user expects real "
        "mouse/keyboard input. Browser *page* automation with selectors is the "
        "separate `browser` tool, not this one."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": _ACTIONS,
                "description": (
                    "observe: snapshot the UI tree as a ref digest (start here). "
                    "click/double_click/triple_click/right_click/clear/focus/"
                    "toggle/check/uncheck/expand/collapse/scroll_to: act on a ref. "
                    "type/set_value/select: put text into a ref. "
                    "scroll: scroll a ref. press: send a key combo. "
                    "drag/hover/mouse_move/mouse_click/mouse_wheel: pointer input. "
                    "find: search elements by role/name/text. get/is: read one "
                    "element property or state. screenshot: capture a window as "
                    "an attached image. "
                    "launch/close_app/list_apps/list_windows/focus_window/"
                    "resize_window/move_window/minimize/maximize/restore: window "
                    "and app lifecycle. clipboard_get/set/clear: clipboard. "
                    "notifications/dismiss_notification: system notifications. "
                    "wait: sleep or block until an element/text/window appears. "
                    "status/engine: engine health and version."
                ),
            },
            "ref": {
                "type": "string",
                "description": (
                    "Element reference from the last observe, exactly as returned (@<snapshot_id>:eN). Required by ref actions."
                ),
            },
            "app": {
                "type": "string",
                "description": (
                    "Application name as listed by list_apps (e.g. 'notepad.exe'). Scopes observe/screenshot and most window actions."
                ),
            },
            "window_id": {
                "type": "string",
                "description": "Window id from list_windows; disambiguates multi-window apps.",
            },
            "root": {
                "type": "string",
                "description": (
                    "Observe only: start the walk at this container ref instead of the window root. Use it to drill into a skeleton."
                ),
            },
            "surface": {
                "type": "string",
                "description": (
                    "Observe only: which accessibility surface to read (window, focused, menu, sheet, alert, desktop, taskbar, ...)."
                ),
            },
            "skeleton": {
                "type": "boolean",
                "description": ("Observe only: shallow overview with children counts (default true). Dense apps time out on a full walk."),
            },
            "compact": {
                "type": "boolean",
                "description": "Observe only: collapse single-child unnamed nodes (default true).",
            },
            "interactive": {
                "type": "boolean",
                "description": "Observe only: interactive elements only (default true).",
            },
            "include_bounds": {
                "type": "boolean",
                "description": "Observe only: include element geometry.",
            },
            "max_depth": {
                "type": "integer",
                "description": "Observe only: maximum tree depth (engine default 10).",
            },
            "text": {
                "type": "string",
                "description": "Text to type, clipboard text, or text to match in find/wait.",
            },
            "value": {
                "type": "string",
                "description": "Value for set_value/select, or the value to match in find.",
            },
            "key": {
                "type": "string",
                "description": "Key combo for press, e.g. 'ctrl+c', 'return', 'alt+F4'.",
            },
            "property": {
                "type": "string",
                "description": ("For get: text|value|title|bounds|role|states. For is: visible|enabled|checked|focused|expanded|selected."),
            },
            "direction": {
                "type": "string",
                "enum": ["up", "down", "left", "right"],
                "description": "Scroll direction.",
            },
            "amount": {
                "type": "integer",
                "description": "Scroll amount, or wheel delta for mouse_wheel.",
            },
            "x": {"type": "integer", "description": "Screen X for pointer/window actions."},
            "y": {"type": "integer", "description": "Screen Y for pointer/window actions."},
            "x2": {"type": "integer", "description": "Drag end X."},
            "y2": {"type": "integer", "description": "Drag end Y."},
            "xy": {
                "type": "string",
                "description": "Explicit 'x,y' point, overrides x/y for pointer actions.",
            },
            "from_ref": {"type": "string", "description": "Drag source ref."},
            "to_ref": {"type": "string", "description": "Drag target ref."},
            "from_xy": {"type": "string", "description": "Drag source 'x,y' when there is no ref."},
            "to_xy": {"type": "string", "description": "Drag target 'x,y' when there is no ref."},
            "width": {"type": "integer", "description": "resize_window width."},
            "height": {"type": "integer", "description": "resize_window height."},
            "title": {"type": "string", "description": "Window title to focus."},
            "role": {"type": "string", "description": "find: accessibility role filter."},
            "name": {"type": "string", "description": "find: accessible name filter."},
            "state": {"type": "string", "description": "find: state filter (enabled, focused, ...)."},
            "exact": {"type": "boolean", "description": "find: exact matching instead of substring."},
            "limit": {"type": "integer", "description": "find/notifications: max results."},
            "index": {"type": "integer", "description": "dismiss_notification: notification index."},
            "ms": {"type": "integer", "description": "wait: sleep duration in milliseconds."},
            "window": {"type": "string", "description": "wait: block until a window with this title appears."},
            "wait_for": {
                "type": "string",
                "description": "Observe only: poll until a 'role:text' selector appears.",
            },
            "wait_for_gone": {
                "type": "string",
                "description": "Observe only: poll until no element matches the selector.",
            },
            "activate": {"type": "boolean", "description": "launch: wait for the app's window."},
            "cwd": {"type": "string", "description": "launch: working directory."},
            "arg": {
                "type": "array",
                "items": {"type": "string"},
                "description": "launch: command-line arguments.",
            },
            "force": {
                "type": "boolean",
                "description": "close_app: terminate instead of asking; press: bypass safety checks.",
            },
            "format": {"type": "string", "description": "clipboard_get: text format to read."},
            "screen": {"type": "integer", "description": "screenshot: display index (0 = primary)."},
            "duration": {"type": "number", "description": "hover/drag: motion duration in seconds."},
            "interval_ms": {
                "type": "integer",
                "description": "type: type one keystroke every N ms instead of inserting at once.",
            },
            "headed": {
                "type": "boolean",
                "description": (
                    "Allow physical pointer/keyboard delivery and focus changes. Off by default: headless actions never disturb the user."
                ),
            },
            "human": {
                "type": "boolean",
                "description": (
                    "mouse_move/mouse_click only: approach the target along a human-like curve "
                    "(bezier bow, smoothstep easing, hand jitter, occasional overshoot) instead of "
                    "teleporting the cursor. Default true. Requires x/y and physical delivery."
                ),
            },
            "timeout_ms": {
                "type": "integer",
                "description": "Engine deadline for this action in milliseconds.",
            },
            "timeout": {"type": "number", "description": "Alias for timeout_ms in seconds."},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    execute=computer_execute,
    intents=["coding", "system"],
    category="system",
    semantic_type="exec",
    cost_level="high",
    retryability="auto",
    always_available=False,
    is_destructive=lambda args: args.get("action", "") in _DESTRUCTIVE_ACTIONS,
    is_concurrency_safe=lambda args: args.get("action", "") in _READONLY_ACTIONS,
    max_result_size_chars=60000,
)
