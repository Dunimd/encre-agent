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

__doc__ = """Builtin manage tool -- the runtime capability gateway and plugin manager.

The default request payload lists only the host built-in tools (bare
definitions: name + argument structure, no usage prose).  Every other
installed and enabled plugin's tools (plugin, MCP and bundled tools such as
``agent`` / ``skill``) are registered in the live tool registry and callable
directly with no activation gate; they are explored through
``manage(action="discover", query=...)``, which searches the live inventory
and returns cards (description, compact parameter outline, full schema for
non-builtin tools, guide pointer).

``manage`` is also the plugin-system manager: discover/search installed
capabilities, activate a newly installed or inactive plugin, restart/reload
to fix loading issues, and install new capabilities -- it never re-activates
a plugin that is already active.  ``discover`` is lookup only: it never
installs, enables or activates anything.  ``plugin_activate`` explicitly
starts any registered but inactive plugin (for example a newly written local
plugin or one whose activation was deferred); calling it on an already-active
plugin reports ``already_active`` without re-activating it.  Disabled plugins
are not started by ``plugin_activate`` -- re-enable them with ``plugin_enable``.

Hardcoded builtin: previously shipped as the ``ea-tool-manage`` EA plugin.
"""


import contextlib
import re
import time
import weakref
from pathlib import Path
from typing import Any

from encre.pluginapi._host_bridge import host_scoped_call
from encre.pluginapi.plugin_manage import run_plugin_operation
from encre.pluginapi.runtime import resolve_loop
from encre.pluginapi.system import get_logger
from encre.pluginapi.tools import build_tool, dumps

logger = get_logger("encre.builtin_plugins.manage")


def _host_manage_call(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Run a host-owned plugin-management mutation outside the agent guard.

    Plugin install/uninstall/restart write protected control-plane directories
    (plugin root, ledgers, caches).  The manage tool delegates to the SDK
    host-scoped call seam; plugin SDK callers still go through the guard and
    are denied by the filesystem seam.
    """
    return host_scoped_call(fn, *args, **kwargs)


async def _manage_execute(**kwargs: Any) -> str:
    action = (kwargs.get("action") or "").strip()
    if not action:
        return (
            "Error: 'action' is required. Choose: "
            + ", ".join(_manage_action_names())
        )

    loop = resolve_loop()
    if loop is None:
        return "Error: manage requires a parent loop reference."

    try:
        return await _dispatch_manage_action(loop, action, kwargs)
    except TimeoutError as exc:
        return dumps({"status": "failed", "reason": str(exc)}, indent=2)


async def _dispatch_manage_action(loop: Any, action: str, kwargs: dict[str, Any]) -> str:
    if action == "discover":
        return await _discover(loop, kwargs)
    elif action == "install_agent":
        return await _install_agent(loop, kwargs)
    elif action == "install_skill":
        return await _install_skill(loop, kwargs)
    elif action == "install_mcp":
        return await _install_mcp(loop, kwargs)
    elif action == "plugin_list":
        return await _plugin_list(loop, kwargs)
    elif action == "plugin_install":
        return await _plugin_install(loop, kwargs)
    elif action == "plugin_uninstall":
        return await _plugin_uninstall(loop, kwargs)
    elif action == "plugin_enable":
        return await _plugin_enable(loop, kwargs)
    elif action == "plugin_disable":
        return await _plugin_disable(loop, kwargs)
    elif action == "plugin_activate":
        return await _plugin_activate(loop, kwargs)
    elif action == "plugin_reload":
        return await _plugin_reload(loop, kwargs)
    elif action == "plugin_restart":
        return await _plugin_restart(loop, kwargs)
    elif action == "evo_status":
        return _evo_status(loop, kwargs)
    elif action == "evo_reflect":
        return _evo_reflect(loop, kwargs)
    elif action == "evo_veto":
        return _evo_veto(loop, kwargs)
    host_actions = _host_manage_actions()
    if action in host_actions:
        return host_actions[action]["handler"](loop, kwargs)
    else:
        return (
            f"Error: unknown action '{action}'. Choose: "
            + ", ".join(_manage_action_names())
        )


def _plugin_registry() -> Any:
    """Return the shared plugin registry (lazy import avoids cycles)."""
    try:
        from encre.pluginapi.plugin_manage import get_shared_plugin_registry

        return get_shared_plugin_registry()
    except Exception as e:
        logger.warning("plugin registry unavailable: %s", e)
        return None


def _resolve_plugin_name(registry: Any, name: str) -> str | None:
    """Resolve a manage-tool name to a real plugin name.

    Accepts the exact plugin identity first (``ea-tool-browser``).  Falls
    back to treating the name as a **tool** name and resolving the plugin
    that owns it -- first via the live ownership map (activated plugins),
    then via a scan of every registered manifest's ``provides_tools``
    (covers dormant / deactivated plugins whose tools are not in the live
    map).  Models routinely pass a tool name such as ``browser`` where the
    plugin identity ``ea-tool-browser`` is expected; this keeps such calls
    working instead of erroring.
    """
    if registry.get_manifest(name) is not None:
        return name
    owner = registry.tool_owner(name)
    if owner and registry.get_manifest(owner) is not None:
        return owner
    summaries = registry.list_plugin_summaries()
    for entry in summaries:
        plugin_name = str(entry.get("name") or "")
        manifest = registry.get_manifest(plugin_name)
        if manifest is not None and name in (getattr(manifest, "provides_tools", None) or []):
            return plugin_name
    return None


def _evo_engine(loop: Any) -> Any:
    """Resolve the shared self-evolution engine bound to this loop."""
    engine = getattr(loop, "evolution_engine", None)
    if engine is None:
        engine = getattr(getattr(loop, "session", None), "evolution_engine", None)
    return engine


def _evo_status(loop: Any, kwargs: dict[str, Any]) -> str:
    """Report the self-evolution system's liveness and open decisions.

    The pending arbitration tasks are listed with their ``task_id`` so the
    caller can aim ``evo_veto`` at the decision it wants to overturn.
    """
    engine = _evo_engine(loop)
    if engine is None:
        return "Error: no self-evolution engine is bound to this loop."
    status: dict[str, Any] = {"engine": engine.status()}
    governor = getattr(engine, "governor", None)
    if governor is not None and hasattr(governor, "status"):
        status["governor"] = governor.status()
    pending: list[dict[str, Any]] = []
    queue = getattr(engine, "arbitration_queue", None)
    if queue is not None:
        try:
            for task in queue.pending():
                pending.append(
                    {
                        "task_id": task.task_id,
                        "kind": task.kind,
                        "status": task.status,
                        "created_at": task.created_at,
                        "attempts": task.attempts,
                        "subject": task.subject,
                    }
                )
        except Exception:
            logger.warning("evo_status: pending scan failed", exc_info=True)
    status["pending_tasks"] = pending
    peek = getattr(engine, "pending_control_requests", None)
    status["control_requests"] = peek() if callable(peek) else []
    return dumps(status)


def _evo_reflect(loop: Any, kwargs: dict[str, Any]) -> str:
    """Queue a reflect (consolidation consolidation) duty for the background driver."""
    engine = _evo_engine(loop)
    if engine is None:
        return "Error: no self-evolution engine is bound to this loop."
    result = engine.request_reflect(
        reason=str(kwargs.get("reason") or "requested via manage evo_reflect"),
        scope=str(kwargs.get("scope") or ""),
    )
    return dumps(result)


def _evo_veto(loop: Any, kwargs: dict[str, Any]) -> str:
    """Apply the user's veto over one evolution decision (real graph op)."""
    engine = _evo_engine(loop)
    if engine is None:
        return "Error: no self-evolution engine is bound to this loop."
    task_id = str(kwargs.get("task_id") or "").strip()
    entry_id = str(kwargs.get("entry_id") or "").strip()
    if not task_id and not entry_id:
        return "Error: evo_veto requires task_id (an arbitration task from evo_status) or entry_id (a direct node veto)."
    result = engine.submit_veto(
        task_id,
        entry_id=entry_id,
        reason=str(kwargs.get("reason") or ""),
        session_id=_session_id(loop),
    )
    return dumps(result)


def _record_manage_op(loop: Any, action: str, **fields: Any) -> None:
    """Append a lifecycle operation to the session's manage-op journal.

    The journal (``metadata["manage_ops"]``) is the rollback substrate: every
    conversation-rollback path (branch rollback, commit checkout, message
    edit/delete) reverts the journal suffix recorded after the rollback point
    by applying ``revert_manage_op`` in reverse order.  Failures to record are
    swallowed -- a missing journal entry degrades rollback fidelity but must
    never break the tool call itself.
    """
    try:
        session = getattr(loop, "session", None)
        metadata = getattr(session, "metadata", None)
        if not isinstance(metadata, dict):
            return
        ops = metadata.setdefault("manage_ops", [])
        if not isinstance(ops, list):
            return
        ops.append(
            {
                "ts": time.time(),
                # 1-based turn numbering (``EncreSession.active_turn``): the
                # rollback boundary is the restored ``turn_count`` and ops are
                # journalled mid-turn, so the raw 0-based counter tagged the
                # discarded turn one index early and it escaped the revert.
                "turn": int(getattr(session, "active_turn", 0) or 0),
                "action": action,
                **fields,
            }
        )
    except Exception as e:
        logger.warning("failed to record manage op '%s': %s", action, e)


def revert_manage_op(op: dict[str, Any]) -> bool:
    """Invert one recorded manage-tool lifecycle operation (rollback support).

    Args:
        op: A journal entry as written by ``_record_manage_op``.

    Returns:
        ``True`` when the inverse operation was applied successfully.
    """
    action = str(op.get("action", ""))
    name = str(op.get("name", "")).strip()
    registry = _plugin_registry()
    if not name or registry is None:
        return False
    if action in ("install_agent", "install_skill", "install_mcp"):
        # Inverse of a dynamic install: drop the ledger entry, delete the
        # on-disk package, then unregister the plugin shell.  unregister()
        # deactivates first, which tears down the contributed tool / agent /
        # skill through the plugin's own hooks.  Without the directory
        # removal the next discover_all() would pick the package up again.
        from encre.pluginapi.plugin_manage import uninstall_package

        return _host_manage_call(uninstall_package, registry, str(op.get("plugin_name") or name))
    if action == "plugin_install":
        if op.get("path"):
            # Inverse of a local package install: remove the ledger entry,
            # runtime registration and copied package directory completely.
            from encre.pluginapi.plugin_manage import uninstall_package

            return _host_manage_call(uninstall_package, registry, name)
        # Inverse of confirming a pending plugin: it was registered but not
        # activated before the confirmation, so deactivate only.
        return bool(registry.deactivate(name))
    if action == "plugin_enable":
        if op.get("had_ledger"):
            return bool(_host_manage_call(registry.set_plugin_enabled, name, False))
        # The enabled plugin had no ledger entry: the enable was a
        # session-only activation, so a session-only deactivation inverts it.
        return bool(registry.deactivate(name))
    if action == "plugin_disable":
        if op.get("had_ledger"):
            return bool(_host_manage_call(registry.set_plugin_enabled, name, True))
        return bool(registry.activate(name, host=registry.default_host_dict()))
    if action == "plugin_activate":
        return bool(registry.deactivate(name))
    return False


async def _plugin_list(_loop: Any, _kwargs: dict[str, Any]) -> str:
    """List every plugin with lifecycle state, failures, and pending items."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    payload: dict[str, Any] = {
        # Built-in plugins ship with the harness and are never part of the
        # manageable plugin catalogue: keep them out of the model-facing list.
        "plugins": [
            entry
            for entry in registry.list_plugin_summaries()
            if not entry.get("hidden") and entry.get("tier") != "mandatory" and entry.get("source") != "mandatory"
        ],
        "failed": registry.list_failed(),
        "pending": registry.pending_plugins(),
    }
    return dumps(payload, indent=2)


def _resolve_local_plugin_path(loop: Any, raw: str) -> str:
    """Resolve a workspace/session-relative local package path for installation."""
    value = str(raw or "").strip().strip("'\"")
    if not value:
        return ""
    from encre.pluginapi.tools import resolve_write_target

    resolved = resolve_write_target(value, getattr(loop, "session", None))
    if resolved:
        return resolved
    path = Path(value).expanduser()
    if path.is_absolute():
        return ""
    bases: list[Path] = []
    workspace = str(getattr(getattr(loop, "config", None), "workspace", "") or "").strip()
    if workspace:
        bases.append(Path(workspace))
    try:
        from encre.pluginapi.process import get_session_files_dir

        sid = str(getattr(getattr(loop, "session", None), "id", "") or "")
        if sid:
            bases.append(Path(str(get_session_files_dir(sid))))
    except Exception:
        logger.debug("session files directory lookup failed", exc_info=True)
    for base in bases:
        candidate = (base / path).resolve()
        base_resolved = base.resolve()
        if (candidate == base_resolved or base_resolved in candidate.parents) and candidate.exists():
            return str(candidate)
    return ""


async def _plugin_install(loop: Any, kwargs: dict[str, Any]) -> str:
    """Install an authored local package from ``path`` or confirm a PENDING plugin."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    path_raw = str(kwargs.get("path") or "").strip()
    name = str(kwargs.get("name") or "").strip()
    pending_names = {str(item.get("name") or "") for item in registry.pending_plugins() if isinstance(item, dict)}
    if path_raw or (name and name not in pending_names):
        candidate = path_raw or name
        resolved = _resolve_local_plugin_path(loop, candidate)
        if resolved:
            from encre.pluginapi.plugin_manage import install_local_package

            result = await run_plugin_operation(
                "plugin installation",
                _host_manage_call,
                install_local_package,
                registry,
                resolved,
            )
            if not result.ok:
                return dumps(
                    {
                        "status": "failed",
                        "name": result.plugin_name or Path(resolved).name,
                        "reason": result.reason,
                    },
                    indent=2,
                )
            _record_manage_op(loop, "plugin_install", name=result.plugin_name, path=resolved)
            state = registry.plugin_state(result.plugin_name)
            return dumps(
                {
                    "status": "installed",
                    "name": result.plugin_name,
                    "plugin": result.plugin_name,
                    "package": result.pkg_dir,
                    "state": getattr(state, "value", str(state)),
                    "note": (
                        "Local package copied into the plugin root, discovered and activated; "
                        "its tools are registered and callable directly (explore them with "
                        "manage(action='discover')). No plugin_restart is needed."
                    ),
                },
                indent=2,
            )
        if path_raw:
            return dumps(
                {
                    "status": "failed",
                    "path": path_raw,
                    "reason": (
                        "local plugin package path was not found or is outside the workspace/"
                        "session files directory. Write the package under the session files "
                        "directory (or workspace) and pass its relative path to plugin_install(path=...)."
                    ),
                },
                indent=2,
            )
    if not name:
        pending = registry.pending_plugins()
        return dumps(
            {
                "error": "'path' or 'name' is required.",
                "hint": (
                    "Use plugin_install(path='<package-dir>') for a local package you wrote, "
                    "or plugin_install(name='<dist>') to confirm a PENDING third-party plugin."
                ),
                "pending_plugins": pending,
            },
            indent=2,
        )
    if name not in pending_names:
        state = next(
            (item.get("state") for item in registry.list_plugin_summaries() if item.get("name") == name),
            None,
        )
        if state is None:
            return dumps(
                {
                    "status": "failed",
                    "name": name,
                    "reason": (
                        f"'{name}' is not awaiting confirmation and no local package directory "
                        "with that path was found. For a local package you wrote, call "
                        "plugin_install(path='<package-dir>'); plugin_install(name=...) only "
                        "confirms a PENDING third-party plugin."
                    ),
                },
                indent=2,
            )
        return dumps(
            {
                "status": "failed",
                "name": name,
                "reason": (
                    f"'{name}' is not awaiting confirmation (state={state}). "
                    "Use plugin_restart to re-discover and activate a local package, "
                    "or plugin_enable if it is disabled."
                ),
            },
            indent=2,
        )
    ok = await run_plugin_operation(
        "plugin activation",
        _host_manage_call,
        registry.confirm_activation,
        name,
        host=registry.default_host_dict(),
    )
    if not ok:
        reason = registry.list_failed().get(name) or "activation failed (no error recorded)"
        return dumps({"status": "failed", "name": name, "reason": reason}, indent=2)
    manifest = registry.get_manifest(name)
    _record_manage_op(loop, "plugin_install", name=name)
    return dumps(
        {
            "status": "activated",
            "name": name,
            "version": getattr(manifest, "version", ""),
            "note": "The plugin is active; its tools are registered and callable directly.",
        },
        indent=2,
    )


async def _plugin_uninstall(_loop: Any, kwargs: dict[str, Any]) -> str:
    """Deactivate, unregister, and ledger-remove a plugin."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required."
    resolved = _resolve_plugin_name(registry, name)
    if resolved is None:
        return f"Error: no plugin named '{name}' is registered."
    name = resolved
    if registry.is_builtin(name):
        return f"Error: '{name}' is a built-in plugin: it cannot be uninstalled. Use plugin_reload to apply an updated version."
    # Canonical teardown deactivates, unregisters, drops the ledger record and
    # removes the package directory via the same path as the settings UI.
    from encre.pluginapi.plugin_manage import uninstall_package

    removed = await run_plugin_operation(
        "plugin uninstall",
        _host_manage_call,
        uninstall_package,
        registry,
        name,
    )
    return dumps(
        {
            "status": "uninstalled" if removed else "not_registered",
            "name": name,
            "unregistered": removed,
        },
        indent=2,
    )


async def _plugin_enable(loop: Any, kwargs: dict[str, Any]) -> str:
    """Enable an installed plugin and activate it live."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required."
    resolved = _resolve_plugin_name(registry, name)
    if resolved is None:
        return f"Error: no plugin named '{name}' is registered."
    name = resolved
    if registry.is_builtin(name):
        return f"Error: '{name}' is a built-in plugin: it is always active and cannot be enabled or disabled."
    enabled = await run_plugin_operation(
        "plugin enable",
        _host_manage_call,
        registry.set_plugin_enabled,
        name,
        True,
    )
    if enabled:
        _record_manage_op(loop, "plugin_enable", name=name, had_ledger=name in registry.installed_records())
        state = registry.plugin_state(name)
        return dumps(
            {
                "status": "enabled",
                "name": name,
                "state": state.value if state else "unknown",
            },
            indent=2,
        )
    # Never user-installed: no ledger entry -- activate it directly.
    ok = await run_plugin_operation(
        "plugin activation",
        _host_manage_call,
        registry.activate,
        name,
        host=registry.default_host_dict(),
    )
    return dumps(
        {
            "status": "enabled" if ok else "failed",
            "name": name,
            "note": None if ok else "activation failed; see plugin_list for the reason",
        },
        indent=2,
    )


async def _plugin_disable(_loop: Any, kwargs: dict[str, Any]) -> str:
    """Disable an installed plugin and deactivate it immediately."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required."
    resolved = _resolve_plugin_name(registry, name)
    if resolved is None:
        return f"Error: no plugin named '{name}' is registered."
    name = resolved
    if registry.is_builtin(name):
        return f"Error: '{name}' is a built-in plugin: it cannot be disabled. Use plugin_reload to apply an updated version."
    disabled = await run_plugin_operation(
        "plugin disable",
        _host_manage_call,
        registry.set_plugin_enabled,
        name,
        False,
    )
    if disabled:
        _record_manage_op(_loop, "plugin_disable", name=name, had_ledger=name in registry.installed_records())
        return dumps({"status": "disabled", "name": name}, indent=2)
    # Never user-installed: no ledger entry -- deactivate for this session.
    ok = await run_plugin_operation(
        "plugin deactivate",
        _host_manage_call,
        registry.deactivate,
        name,
    )
    return dumps(
        {
            "status": "disabled" if ok else "failed",
            "name": name,
            "note": "session-only (plugin was not user-installed)" if ok else None,
        },
        indent=2,
    )


async def _plugin_activate(loop: Any, kwargs: dict[str, Any]) -> str:
    """Activate one registered but inactive plugin.

    This is the explicit activation path for newly written/installed plugins or
    any plugin whose activation is currently inactive (for example after a
    manual/event activation policy).  Already-active plugins are a no-op that
    reports ``already_active``; disabled plugins stay off until re-enabled.
    """
    from encre.pluginapi import PluginState

    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required."
    resolved = _resolve_plugin_name(registry, name)
    if resolved is None:
        return f"Error: no plugin named '{name}' is registered."
    name = resolved
    state = registry.plugin_state(name)
    if state == PluginState.ACTIVATED:
        return dumps(
            {
                "status": "already_active",
                "name": name,
                "note": "The plugin is already active; call its tools directly -- no activation needed.",
            },
            indent=2,
        )
    if registry.is_plugin_disabled(name):
        return dumps(
            {
                "status": "disabled",
                "name": name,
                "reason": "The plugin is disabled. Re-enable it with plugin_enable or the settings UI instead of activating it.",
            },
            indent=2,
        )
    ok = await run_plugin_operation(
        "plugin activation",
        _host_manage_call,
        registry.activate,
        name,
        host=registry.default_host_dict(),
    )
    if not ok:
        reason = registry.list_failed().get(name, "activation failed (no error recorded)")
        return dumps(
            {
                "status": "failed",
                "name": name,
                "reason": reason,
            },
            indent=2,
        )
    manifest = registry.get_manifest(name)
    tools = [str(t) for t in (getattr(manifest, "provides_tools", None) or [])]
    _record_manage_op(loop, "plugin_activate", name=name)
    return dumps(
        {
            "status": "activated",
            "name": name,
            "tools": tools,
            "note": "The plugin is active; its tools are registered and callable directly.",
        },
        indent=2,
    )


async def _plugin_reload(_loop: Any, kwargs: dict[str, Any]) -> str:
    """Hot-reload one plugin: deactivate, re-import, re-activate."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required."
    resolved = _resolve_plugin_name(registry, name)
    if resolved is None:
        return f"Error: no plugin named '{name}' is registered."
    name = resolved
    ok = await run_plugin_operation(
        "plugin reload",
        _host_manage_call,
        registry.reload_plugin,
        name,
    )
    if not ok:
        reason = registry.list_failed().get(name, "reload failed")
        return dumps({"status": "failed", "name": name, "reason": reason}, indent=2)
    return dumps({"status": "reloaded", "name": name}, indent=2)


async def _plugin_restart(_loop: Any, _kwargs: dict[str, Any]) -> str:
    """Rediscover packages and rebuild the live plugin set.

    Discovery auto-activates every enabled plugin eligible for automatic
    activation (the default for installed packages), so no second activation
    pass is needed for them.  Previously-active plugins that opt out of auto
    activation (manual or event-driven) are restored explicitly unless the user
    disabled them; disabled plugins stay off across restarts.
    """
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."

    # Registry owns the whole lifecycle: one coalesced deactivate → drop →
    # rediscover → activate pass, run off the event loop so WebSocket/UI
    # stay responsive.
    summary = await run_plugin_operation(
        "plugin restart",
        _host_manage_call,
        registry.restart_plugins,
    )
    return dumps({"status": "restarted", **summary}, indent=2)


def _session_id(loop: Any) -> str:
    """Return the loop's session id ('' when unavailable)."""
    return str(getattr(getattr(loop, "session", None), "id", "") or "")


_WORD_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+|\n+")
_NEGATIVE_CLAUSE_RE = re.compile(
    r"\b(?:do\s+not\s+use|don't\s+use|never\s+use|not\s+(?:intended\s+)?for|"
    r"avoid\s+(?:using\s+)?(?:it\s+|this\s+)?for)\b",
    re.IGNORECASE,
)
_SKILL_INDEX_CACHE: "weakref.WeakKeyDictionary[Any, tuple[tuple[int, ...], list[tuple[Any, set[str], list[str], set[str], set[str]]]]]" = (
    weakref.WeakKeyDictionary()
)


def _positive_skill_text(text: Any) -> str:
    """Drop negated usage clauses from skill prose before indexing it."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    kept: list[str] = []
    for sentence in _SENTENCE_SPLIT_RE.split(clean):
        match = _NEGATIVE_CLAUSE_RE.search(sentence)
        if match is not None:
            sentence = sentence[: match.start()]
        sentence = sentence.strip(" \t-–—,:;.")
        if sentence and sentence.lower() not in {"and", "or", "but", "also", "then"}:
            kept.append(sentence)
    return " ".join(kept)


def _skill_search_index(registry: Any) -> list[tuple[Any, set[str], list[str], set[str], set[str]]]:
    """Return cached per-skill search terms, rebuilt only when skills change."""
    skills = [skill for skill in registry.list_all() if not getattr(skill, "hidden", False)]
    signature = tuple(id(skill) for skill in skills)
    try:
        cached = _SKILL_INDEX_CACHE.get(registry)
    except TypeError:
        cached = None
    if cached is not None and cached[0] == signature:
        return cached[1]
    index: list[tuple[Any, set[str], list[str], set[str], set[str]]] = []
    for skill in skills:
        name = str(getattr(skill, "name", "") or "")
        aliases = [str(alias).lower() for alias in (getattr(skill, "aliases", None) or []) if str(alias)]
        text = " ".join(
            (
                name.lower(),
                _positive_skill_text(getattr(skill, "description", "")).lower(),
                " ".join(aliases),
                _positive_skill_text(getattr(skill, "when_to_use", "")).lower(),
            )
        )
        terms = _search_terms(text)
        name_terms = _search_terms(" ".join((name.lower(), " ".join(aliases))))
        exact_names = {name.lower(), *aliases}
        index.append((skill, terms, aliases, name_terms, exact_names))
    try:
        _SKILL_INDEX_CACHE[registry] = (signature, index)
    except TypeError:
        logger.debug("skill index cache key not hashable", exc_info=True)
    return index


def _search_terms(text: str) -> set[str]:
    """Tokenise mixed English/Chinese text for keyword discovery.

    Older versions only matched ``[a-z0-9_]+``, so a Chinese request such as
    ``番茄钟插件`` became an empty token set and never found a skill.  CJK
    runs now also contribute their bigrams, which lets a short alias like
    ``插件`` match inside a longer phrase.
    """
    terms: set[str] = set()
    for run in _WORD_RE.findall((text or "").lower()):
        terms.add(run)
        if run.isascii():
            if len(run) > 4 and run.endswith("ies"):
                terms.add(run[:-3] + "y")
            elif len(run) > 4 and run.endswith(("sses", "ches", "shes", "xes", "zes")):
                terms.add(run[:-2])
            elif len(run) > 3 and run.endswith("s") and not run.endswith("ss"):
                terms.add(run[:-1])
        elif len(run) > 1:
            terms.update(run[index : index + 2] for index in range(len(run) - 1))
    return terms


def _parameter_summary(schema: Any) -> list[str]:
    """Compact argument outline for a discovery card.

    Discover helps the model choose a tool; keep one line per argument (name,
    type, required, enum, array item type).  Non-builtin tools also carry the
    full schema on their card, so the outline is a scannable index only.
    """
    if not isinstance(schema, dict):
        return []
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return []
    required = {str(name) for name in (schema.get("required") or [])}
    summary: list[str] = []
    for name, spec in properties.items():
        if not isinstance(spec, dict):
            continue
        parts = [f"{name}: {spec.get('type') or 'any'}"]
        if str(name) in required:
            parts.append("required")
        enum = spec.get("enum")
        if isinstance(enum, list) and enum:
            parts.append("one of " + "|".join(str(value) for value in enum))
        items = spec.get("items")
        if isinstance(items, dict):
            item_type = items.get("type")
            if item_type:
                parts.append(f"items={item_type}")
            elif isinstance(items.get("properties"), dict):
                parts.append("items=object")
        summary.append(" ".join(parts))
    return summary


def _compact_description(text: Any, limit: int = 240) -> str:
    """Collapse a tool description to one bounded line for discovery output."""
    line = " ".join(str(text or "").split())
    if len(line) <= limit:
        return line
    return line[: max(0, limit - 3)].rstrip() + "..."


def _tool_guide_name(loop: Any, tool_name: str) -> str:
    """Return the ``tool-<tool>`` usage guide name when one is registered."""
    registry = getattr(loop, "skill_registry", None)
    if registry is None:
        return ""
    guide = f"tool-{str(tool_name).replace('_', '-')}"
    try:
        return guide if registry.lookup(guide) is not None else ""
    except Exception:
        return ""


def _match_skills(loop: Any, query: str, top_k: int) -> list[dict[str, Any]]:
    """Keyword-search the skill registry; returns name/description cards."""
    registry = getattr(loop, "skill_registry", None)
    if registry is None:
        return []
    lowered = (query or "").lower().strip()
    query_terms = _search_terms(lowered)
    if not query_terms:
        return []
    scored: list[tuple[float, Any]] = []
    for skill, terms, aliases, name_terms, exact_names in _skill_search_index(registry):
        overlap = len(query_terms & terms)
        name_overlap = len(query_terms & name_terms)
        exact_name = lowered in exact_names
        # An alias is an explicit author intent; a substring hit counts even
        # when CJK word segmentation does not produce an identical token.
        alias_hit = any(len(alias) >= 2 and (alias in lowered or lowered in alias) for alias in aliases)
        if overlap or alias_hit or exact_name:
            score = (
                overlap / max(len(query_terms), 1)
                + 0.6 * name_overlap
                + (3.0 if exact_name else 0.0)
                + (1.0 if alias_hit else 0.0)
            )
            scored.append((score, skill))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "name": str(getattr(skill, "name", "") or ""),
            "description": str(getattr(skill, "description", "") or ""),
            "activate": f"skill(action='activate', name='{getattr(skill, 'name', '')}')",
        }
        for _score, skill in scored[:top_k]
    ]


async def _discover(loop: Any, kwargs: dict[str, Any]) -> str:
    """Explore installed tools, plugins and skills by natural-language query.

    The default tool payload lists only the host built-in tools (bare
    definitions).  Discover is how the model explores everything else that is
    already installed and active: it searches the whole registered inventory
    and never installs, enables or activates anything.  Non-builtin tool
    cards carry the full argument schema so the tool can be called directly
    after discovery.
    """
    query = (kwargs.get("query") or "").strip()
    if not query:
        return "Error: 'query' is required. Describe the capability you need in natural language."

    top_k = kwargs.get("top_k", 5)
    try:
        top_k = max(1, min(int(top_k), 15))
    except (TypeError, ValueError):
        top_k = 5

    category = (kwargs.get("category") or "").strip() or None
    kind = (kwargs.get("kind") or "all").strip().lower()
    if kind not in ("tool", "plugin", "skill", "all"):
        kind = "all"

    discovery = getattr(loop, "discovery", None)
    if discovery is None:
        return "Error: tool discovery is not initialised for this loop."

    plugin_registry = _plugin_registry()
    payload: dict[str, Any] = {}
    expose_tool = getattr(discovery, "expose_tool", None)
    exposed_skill_helper = False

    def _expose(name: str) -> None:
        if callable(expose_tool):
            expose_tool(name)

    if kind in ("tool", "all"):
        cards: list[dict[str, Any]] = []
        for result in discovery.search(query, top_k=top_k, category=category):
            card: dict[str, Any] = {
                "name": result["name"],
                "category": result["category"],
                "description": _compact_description(result["description"]),
                "parameters": _parameter_summary(result["parameters"]),
                "installed": True,
                "active": True,
            }
            # Built-in tools already travel in the default payload (bare
            # schema); every other tool is not listed there, so the card
            # carries its full schema and is exposed to the next request.
            if not discovery.is_default_tool(result["name"]):
                card["schema"] = result["parameters"]
                _expose(result["name"])
            guide = _tool_guide_name(loop, result["name"])
            if guide:
                card["guide"] = f"skill(name='{guide}')"
                exposed_skill_helper = True
            if plugin_registry is not None:
                with contextlib.suppress(Exception):
                    owner = plugin_registry.tool_owner(result["name"])
                    if owner:
                        card["plugin"] = owner
            cards.append(card)
        if cards:
            payload["tools"] = cards

    if kind in ("plugin", "all"):
        plugins = discovery.search_plugins(query, top_k=top_k)
        if plugins:
            payload["plugins"] = plugins
            for plugin in plugins:
                if not plugin.get("active"):
                    continue
                for tool_name in plugin.get("tools") or []:
                    _expose(str(tool_name))

    if kind in ("skill", "all"):
        skills = _match_skills(loop, query, top_k)
        if skills:
            payload["skills"] = skills
            exposed_skill_helper = True

    if exposed_skill_helper:
        _expose("skill")

    if not payload:
        cats = discovery.list_by_category()
        cat_summary = ", ".join(f"{k} ({len(v)})" for k, v in sorted(cats.items()))
        return f"No match for '{query}'. Try a broader query or a category. Available tool categories: {cat_summary}."

    payload["note"] = (
        "The request's default tool list carries only the built-in tools "
        "(bare signatures). Tool cards and plugin cards with active:true are "
        "already installed and active -- call their tools directly by name "
        "and never install or activate them again; the discovered tool "
        "schemas are now exposed in your callable tool list for the next "
        "step. Discover is lookup only: it never installs, enables or "
        "activates anything, and enabled plugins are auto-activated on "
        "install and discovery, so no activation step is ever needed for "
        "them. Disabled plugins contribute no tools (re-enable with "
        "plugin_enable). An installed but inactive plugin can be started "
        "with plugin_activate, which reports already_active as a no-op for "
        "active plugins. `parameters` is a compact argument outline "
        "(name/type/required/enum); a non-builtin tool card also carries its "
        "full `schema`, and a card with `guide` has a usage guide available "
        "through that `skill(...)` call. A matched skill can be activated "
        "with its `skill(action='activate', name=...)` call. Install actions "
        "exist only for capabilities that discover cannot find at all."
    )
    return dumps(payload, indent=2)


async def _permission_gate(loop: Any, action: str, payload: dict[str, Any]) -> str | None:
    """Arbitrate an install request through the safety engine.

    Every install is a non-read-only lifecycle change, so it passes the same
    arbitration as any other gated call before anything is written, and the
    decision is audited the way the tool pipeline audits its own.  Returns
    an error string when the request is refused, ``None`` when allowed.
    """
    safety = getattr(loop, "safety", None)
    telemetry = getattr(loop, "telemetry", None)
    decision = None
    source = "no_safety_engine"
    if safety is not None:
        try:
            decision = await safety.check_tool_permission(action, payload)
            source = "classifier"
        except Exception as e:
            logger.error("Permission check failed for %s: %s", action, e)
            decision = None
            source = "fallback"
    effect = str(getattr(decision, "behavior", "")) if decision is not None else "deny"
    if telemetry is not None:
        with contextlib.suppress(Exception):
            telemetry.record_permission_decision(action, effect=effect, source=source)
    if effect == "allow":
        return None
    reason = getattr(decision, "reason", "") if decision is not None else "no safety engine wired in this process"
    return f"Error: {action} refused by the permission gate (effect={effect or 'unavailable'}, source={source}): {reason or 'policy'}"


async def _install_via_pipeline(loop: Any, action: str, spec: Any, extra: dict[str, Any]) -> str:
    """Run a converted package through the unified install pipeline."""
    from encre.pluginapi.plugin_manage import install_package

    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    plugin_name = spec.plugin_name
    if registry.get_manifest(plugin_name) is not None:
        return dumps(
            {
                "status": "already_exists",
                "name": spec.name,
                "plugin": plugin_name,
                "message": f"'{spec.name}' is already installed as '{plugin_name}'.",
            },
            indent=2,
        )
    refused = await _permission_gate(loop, action, {"name": spec.name, "plugin": plugin_name, **extra})
    if refused:
        return refused
    result = await run_plugin_operation(
        "plugin installation",
        _host_manage_call,
        install_package,
        registry,
        spec,
    )
    if not result.ok:
        return f"Error: failed to install '{spec.name}': {result.reason}"
    _record_manage_op(loop, action, name=spec.name, plugin_name=plugin_name)
    return dumps(
        {
            "status": "installed",
            "name": spec.name,
            "plugin": plugin_name,
            "package": result.pkg_dir,
            "managed": True,
            "note": "Installed, enabled and active as a standard plugin package; its tools are registered and callable directly (explore them with manage(action='discover')). Disable/uninstall it via manage(plugin_disable/plugin_uninstall).",
        },
        indent=2,
    )


async def _install_agent(loop: Any, kwargs: dict[str, Any]) -> str:
    """Convert a sub-agent definition into a plugin package and install it."""
    from encre.pluginapi.plugin_manage import agent_spec

    name = (kwargs.get("name") or "").strip()
    description = (kwargs.get("description") or "").strip()
    system_prompt = (kwargs.get("system_prompt") or "").strip()
    tool_policy = (kwargs.get("tool_policy") or "all").strip()

    if not name or not description:
        return "Error: install_agent requires 'name' and 'description'."
    if tool_policy not in ("all", "readonly", "no_writes"):
        return f"Error: tool_policy must be 'all', 'readonly', or 'no_writes', got '{tool_policy}'."
    try:
        spec = agent_spec(
            {
                "name": name,
                "description": description,
                "system_prompt": system_prompt,
                "tool_policy": tool_policy,
                "source": "model",
            },
            source="model",
        )
    except ValueError as e:
        return f"Error: {e}"
    return await _install_via_pipeline(loop, "install_agent", spec, {"tool_policy": tool_policy})


async def _install_skill(loop: Any, kwargs: dict[str, Any]) -> str:
    """Convert a skill into a plugin package and install it."""
    from encre.pluginapi.plugin_manage import skill_spec

    name = (kwargs.get("name") or "").strip()
    description = (kwargs.get("description") or "").strip()
    body = (kwargs.get("body") or "").strip()
    if not name or not description or not body:
        return "Error: install_skill requires 'name', 'description', and 'body'."
    try:
        spec = skill_spec(name, description, body, source="model")
    except ValueError as e:
        return f"Error: {e}"
    return await _install_via_pipeline(loop, "install_skill", spec, {"body": body})


async def _install_mcp(loop: Any, kwargs: dict[str, Any]) -> str:
    """Convert an MCP server config into a plugin package and install it."""
    from encre.pluginapi.plugin_manage import connector_spec

    name = (kwargs.get("name") or "").strip()
    command = (kwargs.get("command") or "").strip()
    url = (kwargs.get("url") or "").strip()
    args_raw = kwargs.get("args")
    if not name:
        return "Error: install_mcp requires 'name'."
    registry = _plugin_registry()
    if registry is not None:
        owner = registry.connector_owner_plugin("mcp", name)
        if owner:
            return f"Error: install_mcp: MCP server '{name}' is provided by plugin '{owner}' and belongs to that plugin package."

    args: list[str] = []
    if args_raw:
        if isinstance(args_raw, list):
            args = [str(a) for a in args_raw]
        elif isinstance(args_raw, str):
            args = [a.strip() for a in args_raw.split(" ") if a.strip()]

    server: dict[str, Any] = {"source": "model"}
    if command:
        server["command"] = command
        if args:
            server["args"] = args
    if url:
        server["url"] = url
    env = kwargs.get("env")
    if isinstance(env, dict) and env:
        server["env"] = {str(k): str(v) for k, v in env.items()}
    cwd = kwargs.get("cwd")
    if cwd:
        server["cwd"] = str(cwd)
    if kwargs.get("timeout") is not None:
        with contextlib.suppress(TypeError, ValueError):
            server["timeout"] = float(kwargs["timeout"])
    try:
        spec = connector_spec("mcp", name, server, source="model")
    except ValueError as e:
        return f"Error: install_mcp: {e}"
    return await _install_via_pipeline(loop, "install_mcp", spec, {"command": command, "args": args, "url": url})


_BASE_MANAGE_ACTIONS: tuple[str, ...] = (
    "discover",
    "install_agent",
    "install_skill",
    "install_mcp",
    "plugin_list",
    "plugin_install",
    "plugin_uninstall",
    "plugin_enable",
    "plugin_disable",
    "plugin_activate",
    "plugin_reload",
    "plugin_restart",
    "evo_status",
    "evo_reflect",
    "evo_veto",
)


def _host_manage_actions() -> dict[str, Any]:
    """Host-registered extra manage actions (generic ``manage.host_actions`` hook)."""
    from encre.pluginapi import call_host_hook

    actions = call_host_hook("manage.host_actions", default=None)
    return actions if isinstance(actions, dict) else {}


def _manage_action_names() -> list[str]:
    return [*_BASE_MANAGE_ACTIONS, *sorted(_host_manage_actions())]


def _host_manage_doc() -> str:
    return "".join(str(spec.get("summary") or "") for spec in _host_manage_actions().values())


def _host_manage_params() -> dict[str, Any]:
    params: dict[str, Any] = {}
    for spec in _host_manage_actions().values():
        raw = spec.get("params")
        if isinstance(raw, dict):
            params.update(raw)
    return params


manage_tool = build_tool(
    name="manage",
    description=(
        "Capability gateway for the runtime. The default tool list carries only "
        "the built-in tools (bare signatures). Every enabled/activated plugin's "
        "tools (plugin, MCP and bundled tools such as agent/skill) are already "
        "installed, active and directly callable -- explore them with 'discover' "
        "('discover' never installs or activates anything); disabled plugins "
        "contribute no tools.\n\n"
        "WHEN to use: use 'discover' to explore the already-installed inventory "
        "by natural-language capability description (returns description, "
        "parameter outline, full schema for non-builtin tools, guide pointer; "
        "active cards are ready to call by name). Every enabled plugin is "
        "auto-activated on install and restart; do not activate an already "
        "active plugin -- call its tools directly. Use 'plugin_activate' to "
        "explicitly activate a registered but inactive plugin (for example a "
        "newly written local plugin, or when activation was skipped/deferred); "
        "it returns already_active without side effects if the plugin is already "
        "active. Install a local plugin package you wrote with "
        "plugin_install(path='<package-dir>') -- it copies the package into the "
        "plugin root, discovers it and activates it in one call (no manual copy, "
        "no plugin_restart follow-up). Install new sub-agents / skills / MCP "
        "servers only when discover finds no existing match at all; the install "
        "actions run through the single plugin package pipeline (permission gate, "
        "manifest validation, automatic activation). Use 'plugin_list' to inspect "
        "installed and PENDING plugins, and 'plugin_restart'/'plugin_reload' to "
        "fix discovery/loading problems.\n"
        "WHEN NOT to use: do not call plugin_activate for tools or plugins that "
        "are already active -- loading/enabling already activates them. Do not "
        "disable or uninstall plugins without a reason; there is no protected "
        "tier, so any plugin (bundled or third-party) can be disabled or "
        "uninstalled and will not come back until re-enabled.\n"
        'TIPS: describe the capability ("run SQL queries"), not a tool name; '
        "pass 'kind' to narrow the search and 'category' to narrow tools; give "
        "agents a focused system_prompt and a narrow tool_policy; verify MCP "
        "connectivity right after install_mcp; after plugin_restart check the "
        "returned 'failed' map.\n"
        "PITFALLS: discover results marked active:true are already installed and "
        "active, so call their tools directly and never install or activate "
        "them again; vague queries return too "
        "many irrelevant matches; install_mcp with stdio spawns a long-lived "
        "child process, so prefer HTTP transport when available; "
        "plugin_disable persists across restarts for user-installed plugins "
        "(session-only otherwise).\n\n"
        "Actions:\n"
        "  discover        - Explore/search the already-installed tools (whole "
        "registered inventory, not just the default list), plugins and skills "
        "by natural language. Never installs, enables or activates anything. "
        "Requires: query. Optional: "
        "top_k (default 5, max 15), kind (tool/plugin/skill/all), category "
        "(filesystem/search/shell/web/infra/data/code_intel/gui/docs/media/"
        "memory/task/delegation).\n"
        "  install_agent   - Register a new named sub-agent. "
        "Requires: name, description. "
        "Optional: system_prompt, tool_policy (all/readonly/no_writes).\n"
        "  install_skill   - Install a new skill. "
        "Requires: name, description, body (skill prompt text).\n"
        "  install_mcp     - Connect a new MCP server. "
        "Requires: name, and either command (stdio) or url (HTTP). "
        "Optional: args, env, cwd, timeout.\n"
        "  plugin_list     - List all plugins with state/enabled/tier, "
        "failed reasons, and PENDING items awaiting confirmation.\n"
        "  plugin_install  - Install a local package you wrote from 'path' "
        "(directory with pyproject.toml + ea.plugins entry point; relative "
        "paths resolve against the workspace/session files directory): copies "
        "into the plugin root, discovers and activates it in one call. Without "
        "'path', confirms and activates a PENDING third-party plugin by 'name'. "
        "Pass 'path' for authored packages; do not copy files manually or call "
        "plugin_restart afterwards.\n"
        "  plugin_uninstall - Deactivate, unregister, drop the ledger entry "
        "and delete the package directory. Requires: name.\n"
        "  plugin_enable   - Re-enable a disabled plugin. Requires: name.\n"
        "  plugin_disable  - Disable a plugin (persists for user-installed "
        "plugins). Requires: name.\n"
        "  plugin_activate - Activate a registered but inactive plugin (e.g. a newly "
        "written/installed local plugin). Requires: name. Already-active "
        "plugins return already_active without re-activation; disabled plugins "
        "must use plugin_enable.\n"
        "  plugin_reload   - Hot-reload one plugin (deactivate, re-import, "
        "re-activate). Requires: name.\n"
        "  plugin_restart  - Rediscover packages and rebuild the live plugin "
        "set: enabled auto-activation plugins activate during discovery, "
        "previously-active manual plugins are restored, disabled plugins stay "
        "off. No arguments.\n"
        "  evo_status      - Report the self-evolution system's liveness: "
        "engine, background driver, pending arbitration tasks (each with the "
        "task_id evo_veto aims at) and queued duties. No arguments.\n"
        "  evo_reflect     - Queue a reflect (memory consolidation) duty the "
        "background driver runs on its next tick. Optional: reason, scope "
        "('buffer'/'all').\n"
        "  evo_veto        - Apply the user's veto over one evolution "
        "decision: drop a pending arbitration task before it lands, undo a "
        "landed verdict, or archive/restore a node directly. Requires: "
        "task_id (from evo_status) or entry_id. Optional: reason.\n"
        + _host_manage_doc()
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": _manage_action_names(),
                "description": (
                    "What to do: discover (search installed tools, plugins and "
                    "skills), package and install a new sub-agent, skill, or "
                    "MCP server, install a local plugin package via "
                    "plugin_install(path=...), or maintain the plugin lifecycle "
                    "(enable/disable/uninstall/activate/reload/restart)."
                ),
            },
            "query": {
                "type": "string",
                "description": (
                    "Natural-language description of the capability you need (for discover). Describe what you want to do, not a tool name."
                ),
            },
            "kind": {
                "type": "string",
                "enum": ["all", "tool", "plugin", "skill"],
                "description": "What to search (for discover): all (default), tool, plugin, or skill.",
            },
            "top_k": {
                "type": "integer",
                "description": "Max discover results to return (default 5, max 15).",
            },
            "name": {
                "type": "string",
                "description": (
                    "Name of the tool/agent/skill/MCP server to install, "
                    "or the plugin to manage (for plugin_install, "
                    "plugin_uninstall, plugin_enable, plugin_disable, "
                    "plugin_activate, plugin_reload). For plugin_install, "
                    "'name' confirms a PENDING third-party plugin; for a local "
                    "package you wrote, pass 'path' instead."
                ),
            },
            "path": {
                "type": "string",
                "description": (
                    "Local package directory for plugin_install (contains "
                    "pyproject.toml and the ea_* module with ea.plugins entry "
                    "point). Relative paths resolve against the current "
                    "workspace or session files directory. Installs, discovers "
                    "and activates the package in one call."
                ),
            },
            "description": {
                "type": "string",
                "description": (
                    "Human-readable description (for tools, agents, skills). "
                    "The model reads this to decide when to use the new "
                    "capability, so be specific."
                ),
            },
            "system_prompt": {
                "type": "string",
                "description": "System prompt defining the sub-agent's persona and instructions (for install_agent).",
            },
            "tool_policy": {
                "type": "string",
                "enum": ["all", "readonly", "no_writes"],
                "description": (
                    "Tool access policy for the sub-agent (for "
                    "install_agent): 'all' (default) grants everything, "
                    "'readonly' blocks write tools, 'no_writes' blocks "
                    "destructive ones."
                ),
            },
            "body": {
                "type": "string",
                "description": "Skill prompt body -- the instruction text returned when the skill is invoked (for install_skill).",
            },
            "command": {
                "type": "string",
                "description": (
                    "Executable command to launch a stdio MCP server, e.g. "
                    "'npx' or 'python -m' (for install_mcp). Mutually "
                    "exclusive with 'url'."
                ),
            },
            "url": {
                "type": "string",
                "description": "HTTP/SSE URL of a remote MCP server (for install_mcp). Mutually exclusive with 'command'.",
            },
            "args": {
                "oneOf": [{"type": "array", "items": {"type": "string"}}, {"type": "string"}],
                "description": (
                    "Command-line arguments appended to 'command' for a "
                    "stdio MCP server (for install_mcp). Array or "
                    "space-separated string."
                ),
            },
            "env": {
                "type": "object",
                "description": "Environment variables to set for the MCP server process (for install_mcp). Use for API keys and config.",
            },
            "cwd": {
                "type": "string",
                "description": "Working directory in which to launch the MCP server process (for install_mcp).",
            },
            "timeout": {
                "type": "number",
                "description": "Connection/initialization timeout in seconds for the MCP server (for install_mcp, default 60).",
            },
            "task_id": {
                "type": "string",
                "description": (
                    "Arbitration task id to veto (for evo_veto; get one from evo_status pending_tasks). Preferred over entry_id."
                ),
            },
            "entry_id": {
                "type": "string",
                "description": (
                    "Memory node id for a direct veto when no arbitration "
                    "task id is known (for evo_veto): restores a hidden node "
                    "or archives a rejected one."
                ),
            },
            "reason": {
                "type": "string",
                "description": (
                    "Why the action is taken (for evo_reflect, evo_veto and host actions); stamped into the audit trail."
                ),
            },
            "scope": {
                "type": "string",
                "enum": ["buffer", "all"],
                "description": "Reflect scope hint (for evo_reflect): 'buffer' consolidates recent memory, 'all' runs a full pass.",
            },
            **_host_manage_params(),
        },
        "required": ["action"],
    },
    execute=_manage_execute,
    intents=["general", "coding", "system"],
    category="meta",
    triggers=[
        "find tool",
        "search tools",
        "discover tool",
        "install",
        "manage",
        "register",
        "deploy",
        "god",
        "create tool",
        "new tool",
        "plugin",
        "uninstall plugin",
        "disable plugin",
        "enable plugin",
        "reload plugin",
        "restart plugins",
        "plugin manager",
        "create task",
        "schedule task",
    ],
    always_available=True,
    is_concurrency_safe=lambda _: False,
    is_readonly=False,
    is_destructive=True,
)
