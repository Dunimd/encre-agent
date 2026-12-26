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

"""Builtin manage tool -- the runtime capability gateway and plugin manager.

The model-facing tool surface is deliberately small: only the built-in
plugin tools (``BASE_TOOLS``) are visible by default.  Everything else --
optional ``ea-tool-*`` plugins, connectors, the ``skill`` activation tool and
connected MCP servers -- is registered but hidden until this tool exposes it.

``discover`` searches the *already installed* inventory -- tools, plugins and
skills -- by keyword and says exactly how to unlock each match; it never
installs anything.  ``activate`` makes a tool or a whole plugin visible for
the session.  The lifecycle actions install, uninstall, enable, disable,
reload and restart plugins; an activation or install also unlocks the
contributed tools immediately.

Hardcoded builtin: previously shipped as the ``ea-tool-manage`` EA plugin.
"""

from __future__ import annotations

import contextlib
import re
import time
from typing import Any

from encre.pluginapi.runtime import resolve_loop
from encre.pluginapi.system import get_logger
from encre.pluginapi.tools import build_tool, dumps

logger = get_logger("encre.builtin_plugins.manage")


async def _manage_execute(**kwargs: Any) -> str:
    action = (kwargs.get("action") or "").strip()
    if not action:
        return (
            "Error: 'action' is required. "
            "Choose: discover, activate, install_agent, install_skill, "
            "install_mcp, plugin_list, plugin_install, plugin_activate, "
            "plugin_uninstall, plugin_enable, plugin_disable, plugin_reload, "
            "plugin_restart, evo_status, evo_reflect, evo_veto, "
            "firmiana_speak, firmiana_task"
        )

    loop = resolve_loop()
    if loop is None:
        return "Error: manage requires a parent loop reference."

    if action == "discover":
        return await _discover(loop, kwargs)
    elif action == "activate":
        return await _activate(loop, kwargs)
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
    elif action == "plugin_activate":
        return await _plugin_activate(loop, kwargs)
    elif action == "plugin_uninstall":
        return await _plugin_uninstall(loop, kwargs)
    elif action == "plugin_enable":
        return await _plugin_enable(loop, kwargs)
    elif action == "plugin_disable":
        return await _plugin_disable(loop, kwargs)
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
    elif action == "firmiana_speak":
        return _firmiana_speak(loop, kwargs)
    elif action == "firmiana_task":
        return _firmiana_task(loop, kwargs)
    else:
        return (
            f"Error: unknown action '{action}'. "
            "Choose: discover, activate, install_agent, install_skill, "
            "install_mcp, plugin_list, plugin_install, plugin_activate, "
            "plugin_uninstall, plugin_enable, plugin_disable, plugin_reload, "
            "plugin_restart, evo_status, evo_reflect, evo_veto, "
            "firmiana_speak, firmiana_task"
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
    states = registry.snapshot_states()
    names = states.keys() if isinstance(states, dict) else []
    for plugin_name in names:
        manifest = registry.get_manifest(str(plugin_name))
        if manifest is not None and name in (getattr(manifest, "provides_tools", None) or []):
            return str(plugin_name)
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
    """Queue a reflect (dream consolidation) duty for the Firmiana governor."""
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
        return (
            "Error: evo_veto requires task_id (an arbitration task from "
            "evo_status) or entry_id (a direct node veto)."
        )
    result = engine.submit_veto(
        task_id,
        entry_id=entry_id,
        reason=str(kwargs.get("reason") or ""),
        session_id=_session_id(loop),
    )
    return dumps(result)


def _firmiana_speak(loop: Any, kwargs: dict[str, Any]) -> str:
    """Let Firmiana initiate a conversation on the ``firmiana-main`` channel."""
    engine = _evo_engine(loop)
    governor = getattr(engine, "governor", None) if engine is not None else None
    if governor is None or not hasattr(governor, "firmiana_speak"):
        return "Error: no Firmiana governor is bound to this loop."
    text = str(kwargs.get("text") or kwargs.get("prompt") or "").strip()
    if not text:
        return "Error: firmiana_speak requires text."
    result = governor.firmiana_speak(
        text,
        kind=str(kwargs.get("message_kind") or "conversation"),
        reason=str(kwargs.get("reason") or ""),
    )
    return dumps(result)


def _firmiana_task(loop: Any, kwargs: dict[str, Any]) -> str:
    """Let Firmiana create a real scheduled task on the user's behalf."""
    engine = _evo_engine(loop)
    governor = getattr(engine, "governor", None) if engine is not None else None
    if governor is None or not hasattr(governor, "firmiana_create_task"):
        return "Error: no Firmiana governor is bound to this loop."
    title = str(kwargs.get("title") or kwargs.get("name") or "").strip()
    prompt = str(kwargs.get("prompt") or "").strip()
    if not title or not prompt:
        return "Error: firmiana_task requires title and prompt."
    fire_at = kwargs.get("fire_at")
    try:
        fire_at = float(fire_at) if fire_at not in (None, "") else None
    except (TypeError, ValueError):
        fire_at = None
    result = governor.firmiana_create_task(
        title=title,
        prompt=prompt,
        cron=str(kwargs.get("cron") or ""),
        fire_at=fire_at,
        reason=str(kwargs.get("reason") or ""),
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

        return uninstall_package(registry, str(op.get("plugin_name") or name))
    if action == "plugin_install":
        # Inverse of confirming a pending plugin: it was registered but not
        # activated before the confirmation, so deactivate only.
        return bool(registry.deactivate(name))
    if action == "plugin_activate":
        # Inverse of a logical activation: back to DISCOVERED, contributions
        # unwound through the plugin's own deactivate hooks.
        return bool(registry.deactivate(name))
    if action == "plugin_uninstall":
        # Inverse of an uninstall: restore the ledger record, re-discover the
        # package from its on-disk ``pkg_dir`` (uninstall never deletes
        # files), and re-activate.  The ledger record was captured before the
        # uninstall dropped it.
        rec = op.get("ledger_record")
        if isinstance(rec, dict) and rec:
            registry.record_installed(
                name,
                str(rec.get("version", "")),
                source=str(rec.get("source", "user")),
                pkg_dir=str(rec.get("pkg_dir", "")),
                sha256=str(rec.get("sha256", "")),
            )
            registry.discover_all()
        return bool(registry.activate(name, host=registry.default_host_dict()))
    if action == "plugin_enable":
        if op.get("had_ledger"):
            return bool(registry.set_plugin_enabled(name, False))
        # The enabled plugin had no ledger entry: the enable was a
        # session-only activation, so a session-only deactivation inverts it.
        return bool(registry.deactivate(name))
    if action == "plugin_disable":
        if op.get("had_ledger"):
            return bool(registry.set_plugin_enabled(name, True))
        return bool(registry.activate(name, host=registry.default_host_dict()))
    return False


async def _plugin_list(_loop: Any, _kwargs: dict[str, Any]) -> str:
    """List every plugin with lifecycle state, failures, and pending items."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    payload: dict[str, Any] = {
        "plugins": registry.snapshot_states(),
        "failed": registry.list_failed(),
        "pending": registry.pending_plugins(),
    }
    return dumps(payload, indent=2)


async def _plugin_install(loop: Any, kwargs: dict[str, Any]) -> str:
    """Confirm and activate a PENDING third-party plugin (executes its code)."""
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."
    name = (kwargs.get("name") or "").strip()
    if not name:
        pending = registry.pending_plugins()
        if pending:
            return dumps(
                {
                    "error": "'name' is required.",
                    "pending_plugins": pending,
                },
                indent=2,
            )
        return "Error: 'name' is required. No pending plugins await confirmation."
    pending_names = {
        str(item.get("name") or "")
        for item in registry.pending_plugins()
        if isinstance(item, dict)
    }
    if name not in pending_names:
        state = next(
            (
                item.get("state")
                for item in registry.snapshot_states()
                if item.get("name") == name
            ),
            None,
        )
        if state is None:
            return dumps(
                {
                    "status": "failed",
                    "name": name,
                    "reason": (
                        f"'{name}' is not awaiting confirmation and is not registered. "
                        "plugin_install only approves PENDING third-party plugins. "
                        "For a local package you wrote yourself, put it under the "
                        "plugins directory and call plugin_restart so discovery "
                        "registers it."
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
    ok = registry.confirm_activation(name, host=registry.default_host_dict())
    if not ok:
        reason = registry.list_failed().get(name) or "activation failed (no error recorded)"
        return dumps({"status": "failed", "name": name, "reason": reason}, indent=2)
    manifest = registry.get_manifest(name)
    _record_manage_op(loop, "plugin_install", name=name)
    added = _expose_plugin_tools(loop, name)
    return dumps(
        {
            "status": "activated",
            "name": name,
            "version": getattr(manifest, "version", ""),
            "newly_visible": added,
            "note": "The plugin's tools are available from your next turn.",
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
        return (
            f"Error: '{name}' is a built-in plugin: it cannot be uninstalled. "
            "Use plugin_reload to apply an updated version."
        )
    # Capture the ledger record BEFORE it is dropped so a rollback can
    # restore the plugin from it (pkg_dir, version, sha256, ...).
    ledger_record = registry.installed_records().get(name)
    from encre.pluginapi.plugin_manage import uninstall_package

    removed = uninstall_package(registry, name)
    _record_manage_op(_loop, "plugin_uninstall", name=name, ledger_record=ledger_record)
    return dumps(
        {
            "status": "uninstalled" if removed else "not_registered",
            "name": name,
            "unregistered": removed,
        },
        indent=2,
    )


async def _plugin_enable(loop: Any, kwargs: dict[str, Any]) -> str:
    """Re-enable a disabled plugin (ledger flag + live re-activation)."""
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
    if registry.set_plugin_enabled(name, True):
        _record_manage_op(loop, "plugin_enable", name=name, had_ledger=name in registry.installed_records())
        state = registry.plugin_state(name)
        added = _expose_plugin_tools(loop, name)
        return dumps(
            {
                "status": "enabled",
                "name": name,
                "state": state.value if state else "unknown",
                "newly_visible": added,
            },
            indent=2,
        )
    # Never user-installed: no ledger entry -- activate it directly.
    ok = registry.activate(name, host=registry.default_host_dict())
    added = _expose_plugin_tools(loop, name) if ok else []
    return dumps(
        {
            "status": "enabled" if ok else "failed",
            "name": name,
            "newly_visible": added,
            "note": None if ok else "activation failed; see plugin_list for the reason",
        },
        indent=2,
    )


async def _plugin_disable(_loop: Any, kwargs: dict[str, Any]) -> str:
    """Disable a plugin (ledger flag + immediate deactivation)."""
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
        return (
            f"Error: '{name}' is a built-in plugin: it cannot be disabled. "
            "Use plugin_reload to apply an updated version."
        )
    if registry.set_plugin_enabled(name, False):
        _record_manage_op(_loop, "plugin_disable", name=name, had_ledger=name in registry.installed_records())
        return dumps({"status": "disabled", "name": name}, indent=2)
    # Never user-installed: no ledger entry -- deactivate for this session.
    ok = registry.deactivate(name)
    return dumps(
        {
            "status": "disabled" if ok else "failed",
            "name": name,
            "note": "session-only (plugin was not user-installed)" if ok else None,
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
    ok = registry.reload_plugin(name)
    if not ok:
        reason = registry.list_failed().get(name, "reload failed")
        return dumps({"status": "failed", "name": name, "reason": reason}, indent=2)
    return dumps({"status": "reloaded", "name": name}, indent=2)


async def _plugin_restart(_loop: Any, _kwargs: dict[str, Any]) -> str:
    """Rediscover packages without cold-starting the whole plugin catalogue.

    The old implementation called ``activate_all``, which activates every
    non-manual registered plugin (200+ bundled tool/skill packages) and made a
    restart block the event loop for seconds. A restart only needs to restore
    the plugins that were live before plus any newly discovered package;
    everything else stays lazy until it is explicitly activated.
    """
    registry = _plugin_registry()
    if registry is None:
        return "Error: plugin registry is not available in this process."

    active_before = set(registry.list_activated())
    names_before = {manifest.name for manifest in registry.list_all()}

    registry.deactivate_all()
    # Discovery imports package metadata and can take a while; run it off the
    # event loop so the desktop UI and WebSocket stay responsive.
    found = await registry.adiscover_all()

    names_after = {manifest.name for manifest in registry.list_all()}
    targets = active_before | (names_after - names_before)
    results: dict[str, bool] = {}
    for name in sorted(targets):
        results[name] = registry.activate(name, host=registry.default_host_dict())
    ok = sum(1 for value in results.values() if value)
    return dumps(
        {
            "status": "restarted",
            "rediscovered": found,
            "activated": f"{ok}/{len(results)}",
            "scope": "previously-active + newly-discovered",
            "failed": registry.list_failed(),
        },
        indent=2,
    )


def _session_id(loop: Any) -> str:
    """Return the loop's session id ('' when unavailable)."""
    return str(getattr(getattr(loop, "session", None), "id", "") or "")


def _plugin_tool_names(loop: Any, plugin_name: str) -> list[str]:
    """Names of the registered tools an activated plugin contributes."""
    registry = _plugin_registry()
    if registry is None:
        return []
    tool_registry = getattr(loop, "tool_registry", None)
    names: list[str] = []
    if tool_registry is not None:
        for name in tool_registry.list_tools():
            try:
                if registry.tool_owner(name) == plugin_name:
                    names.append(name)
            except Exception:
                continue
    if not names:
        manifest = registry.get_manifest(plugin_name)
        names = [str(n) for n in (getattr(manifest, "provides_tools", None) or [])]
    return sorted(names)


def _expose_plugin_tools(loop: Any, plugin_name: str) -> list[str]:
    """Unlock an activated plugin's tools on the session's visible surface."""
    discovery = getattr(loop, "discovery", None)
    session_id = _session_id(loop)
    if discovery is None or not session_id:
        return []
    return discovery.activate_tools(session_id, _plugin_tool_names(loop, plugin_name))


_WORD_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+")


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
        if len(run) > 1 and not run.isascii():
            terms.update(run[index:index + 2] for index in range(len(run) - 1))
    return terms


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
    for skill in registry.list_all():
        aliases = [str(a).lower() for a in (getattr(skill, "aliases", None) or []) if str(a)]
        text = " ".join(
            (
                str(getattr(skill, "name", "") or ""),
                str(getattr(skill, "description", "") or ""),
                " ".join(aliases),
                str(getattr(skill, "when_to_use", "") or ""),
            )
        ).lower()
        terms = _search_terms(text)
        overlap = len(query_terms & terms)
        # An alias is an explicit author intent; a substring hit counts even
        # when CJK word segmentation does not produce an identical token.
        alias_hit = any(
            len(alias) >= 2 and (alias in lowered or lowered in alias)
            for alias in aliases
        )
        if overlap or alias_hit:
            score = overlap / max(len(query_terms), 1) + (1.0 if alias_hit else 0.0)
            scored.append((score, skill))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "name": str(getattr(skill, "name", "") or ""),
            "description": str(getattr(skill, "description", "") or ""),
            "activate": (
                "First manage(action='activate', name='skill'); "
                f"then skill(action='activate', name='{getattr(skill, 'name', '')}')"
            ),
        }
        for _score, skill in scored[:top_k]
    ]


async def _discover(loop: Any, kwargs: dict[str, Any]) -> str:
    """Read the already-installed tools, plugins and skills and say how to unlock.

    Discover never installs anything: every tool and plugin it reports is
    already installed (bundled by default).  Hidden ones are only dormant --
    each non-active card carries the exact ``manage(action='activate', ...)``
    call that makes it usable.  Install actions exist only for capabilities
    that discover cannot find at all.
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

    session_id = _session_id(loop)
    visible = set(discovery.get_active_tool_names(session_id)) if session_id else set()
    plugin_registry = _plugin_registry()
    payload: dict[str, Any] = {}

    if kind in ("tool", "all"):
        cards: list[dict[str, Any]] = []
        for result in discovery.search(query, top_k=top_k, category=category):
            card: dict[str, Any] = {
                "name": result["name"],
                "category": result["category"],
                "description": result["description"],
                "parameters": result["parameters"],
                "installed": True,
                "active": result["name"] in visible,
            }
            if plugin_registry is not None:
                with contextlib.suppress(Exception):
                    owner = plugin_registry.tool_owner(result["name"])
                    if owner:
                        card["plugin"] = owner
            if not card["active"]:
                card["activate"] = f"manage(action='activate', name='{result['name']}')"
            cards.append(card)
        if cards:
            payload["tools"] = cards

    if kind in ("plugin", "all"):
        plugins = discovery.search_plugins(query, top_k=top_k)
        if plugins:
            payload["plugins"] = plugins

    if kind in ("skill", "all"):
        skills = _match_skills(loop, query, top_k)
        if skills:
            payload["skills"] = skills

    if not payload:
        cats = discovery.list_by_category()
        cat_summary = ", ".join(f"{k} ({len(v)})" for k, v in sorted(cats.items()))
        return (
            f"No match for '{query}'. Try a broader query or a category. "
            f"Available tool categories: {cat_summary}."
        )

    payload["note"] = (
        "Every tool and plugin listed here is already installed -- nothing is "
        "installed by discover, and no install action is needed to use them. "
        "Tools with \"active\": false are simply hidden: run the activate call "
        "on their card to make them callable. A matched skill needs the `skill` "
        "tool: activate `skill` first, then call it. Install actions exist only "
        "for capabilities that discover cannot find at all."
    )
    return dumps(payload, indent=2)


async def _activate(loop: Any, kwargs: dict[str, Any]) -> str:
    """Reveal a hidden tool, plugin or the ``skill`` tool for this session."""
    name = (kwargs.get("name") or "").strip()
    if not name:
        return "Error: 'name' is required (a tool name, plugin name, or 'skill')."
    discovery = getattr(loop, "discovery", None)
    session_id = _session_id(loop)
    if discovery is None or not session_id:
        return "Error: tool discovery is not available for this loop."

    tool_registry = getattr(loop, "tool_registry", None)
    known_tools = set(tool_registry.list_tools()) if tool_registry is not None else set()
    registry = _plugin_registry()
    tools: list[str] = []
    plugin: str | None = None

    if name in known_tools:
        tools = [name]
    elif registry is not None:
        resolved = _resolve_plugin_name(registry, name)
        if resolved is None:
            return dumps(
                {
                    "status": "not_found",
                    "name": name,
                    "hint": "Use manage(action='discover', query=...) to find the right name.",
                },
                indent=2,
            )
        plugin = resolved
        state = registry.plugin_state(resolved)
        if getattr(state, "name", "") != "ACTIVATED":
            if not registry.activate(resolved, host=registry.default_host_dict()):
                reason = registry.list_failed().get(resolved, "activation failed")
                return dumps({"status": "failed", "name": resolved, "reason": reason}, indent=2)
            _record_manage_op(loop, "plugin_activate", name=resolved)
            sync = getattr(loop, "_sync_activated_plugin_tools", None)
            if callable(sync):
                sync()
        tools = _plugin_tool_names(loop, resolved)
    else:
        return "Error: plugin registry is not available in this process."

    added = discovery.activate_tools(session_id, tools)
    return dumps(
        {
            "status": "activated",
            "name": name,
            "plugin": plugin,
            "tools": tools,
            "newly_visible": added,
            "note": (
                "These tools are in your tool list now and can be called directly."
                if added
                else "Nothing new to unlock: the tools were already visible."
            ),
        },
        indent=2,
    )


async def _plugin_activate(loop: Any, kwargs: dict[str, Any]) -> str:
    """Activate a registered (not yet active) plugin and reveal its tools.

    Logical activation, not a physical install: flips the plugin into the
    ACTIVATED state, merging its contributions (tools / sub-agents / MCP
    servers / skills) into the live runtime.  The contributed tools are also
    unlocked on this session's visible surface.
    """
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
    pre_state = registry.plugin_state(name)
    manifest = registry.get_manifest(name)
    if registry.activate(name, host=registry.default_host_dict()):
        # Journal the state flip (unless the plugin was already live, in which
        # case this changed nothing): a rollback that leaves the plugin
        # activated would hand the model tools the discarded turn never had.
        if getattr(pre_state, "name", "") != "ACTIVATED":
            _record_manage_op(loop, "plugin_activate", name=name)
            sync = getattr(loop, "_sync_activated_plugin_tools", None)
            if callable(sync):
                sync()
        added = _expose_plugin_tools(loop, name)
        return dumps(
            {
                "status": "activated",
                "name": name,
                "tools": getattr(manifest, "provides_tools", []) or [],
                "newly_visible": added,
                "note": "Contributions are live and the tool schemas are in your tool list.",
            },
            indent=2,
        )
    reason = registry.list_failed().get(name, "activation failed")
    return dumps({"status": "failed", "name": name, "reason": reason}, indent=2)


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
    return (
        f"Error: {action} refused by the permission gate "
        f"(effect={effect or 'unavailable'}, source={source}): {reason or 'policy'}"
    )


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
    result = install_package(registry, spec)
    if not result.ok:
        return f"Error: failed to install '{spec.name}': {result.reason}"
    _record_manage_op(loop, action, name=spec.name, plugin_name=plugin_name)
    added = _expose_plugin_tools(loop, plugin_name)
    return dumps(
        {
            "status": "installed",
            "name": spec.name,
            "plugin": plugin_name,
            "package": result.pkg_dir,
            "managed": True,
            "newly_visible": added,
            "note": "Installed as a standard plugin package: disable/uninstall it via manage(plugin_disable/plugin_uninstall).",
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
    from encre.pluginapi.plugin_manage import mcp_spec

    name = (kwargs.get("name") or "").strip()
    command = (kwargs.get("command") or "").strip()
    url = (kwargs.get("url") or "").strip()
    args_raw = kwargs.get("args")
    if not name:
        return "Error: install_mcp requires 'name'."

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
        spec = mcp_spec(name, server, source="model")
    except ValueError as e:
        return f"Error: install_mcp: {e}"
    return await _install_via_pipeline(
        loop, "install_mcp", spec, {"command": command, "args": args, "url": url}
    )


manage_tool = build_tool(
    name="manage",
    description=(
        "Capability gateway for the runtime. The default tool surface is small "
        "(file, shell, web search, memory, Plugin API, manage); every optional "
        "plugin, connector, skill and MCP tool is already installed but hidden "
        "until you expose it here.\n\n"
        "WHEN to use: whenever the task needs a capability you cannot see. Run "
        "'discover' with a natural-language description -- it reads the "
        "already-installed tools, plugins and skills (discover never installs "
        "anything) and every hidden card carries "
        "the exact 'activate' call that unlocks it. Then run 'activate' with "
        "the tool name, the plugin name (unlocks all its tools), or 'skill' "
        "(unlocks the skill activation tool). Install new sub-agents / skills "
        "/ MCP servers only when discover finds no existing match at all; the "
        "install actions run through the single plugin package pipeline "
        "(permission gate, manifest validation, activation gates). Use "
        "'plugin_list' to inspect installed and PENDING plugins.\n"
        "WHEN NOT to use: the built-in tools are already installed and visible "
        "-- call them directly, no discover or activate needed. Do not disable "
        "or uninstall plugins without a reason; there "
        "is no protected tier, so any plugin (bundled or third-party) can be "
        "disabled or uninstalled and will not come back until re-enabled.\n"
        'TIPS: describe the capability ("run SQL queries"), not a tool name; '
        "pass 'kind' to narrow the search and 'category' to narrow tools; give "
        "agents a focused system_prompt and a narrow tool_policy; verify MCP "
        "connectivity right after install_mcp; after plugin_restart check the "
        "returned 'failed' map.\n"
        "PITFALLS: a hidden tool is NOT callable -- discover + activate first; "
        "discover results are already installed, so never install them, just "
        "activate; "
        "vague queries return too many irrelevant matches; install_mcp with "
        "stdio spawns a long-lived child process, so prefer HTTP transport "
        "when available; plugin_disable persists across restarts for "
        "user-installed plugins (session-only otherwise).\n\n"
        "Actions:\n"
        "  discover        - Read the already-installed tools, plugins and "
        "skills and report how to unlock each match. Never installs anything. "
        "Requires: query. Optional: "
        "top_k (default 5, max 15), kind (tool/plugin/skill/all), category "
        "(filesystem/search/shell/web/infra/data/code_intel/gui/docs/media/"
        "memory/task/delegation).\n"
        "  activate        - Make a hidden tool, plugin or 'skill' tool "
        "visible for this session. Requires: name.\n"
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
        "  plugin_install  - Confirm and activate a PENDING plugin "
        "(executes its code). Requires: name.\n"
        "  plugin_activate - Activate a registered plugin (logical, "
        "non-destructive: merges contributions into the live runtime). "
        "Requires: name.\n"
        "  plugin_uninstall - Logical uninstall (deactivate, unregister, "
        "ledger-remove; no files are deleted). Requires: name.\n"
        "  plugin_enable   - Re-enable a disabled plugin. Requires: name.\n"
        "  plugin_disable  - Disable a plugin (persists for user-installed "
        "plugins). Requires: name.\n"
        "  plugin_reload   - Hot-reload one plugin (deactivate, re-import, "
        "re-activate). Requires: name.\n"
        "  plugin_restart  - Rediscover packages and reactivate the previously "
        "active set plus newly discovered packages. Bundled plugins that were "
        "lazy stay lazy, so this no longer cold-starts the whole catalogue. "
        "No arguments.\n"
        "  evo_status      - Report the self-evolution system's liveness: "
        "engine, Firmiana governor, pending arbitration tasks (each with the "
        "task_id evo_veto aims at) and queued Firmiana duties. No arguments.\n"
        "  evo_reflect     - Queue a reflect (memory consolidation) duty the "
        "Firmiana governor runs on its next tick. Optional: reason, scope "
        "('buffer'/'all').\n"
        "  evo_veto        - Apply the user's veto over one evolution "
        "decision: drop a pending arbitration task before it lands, undo a "
        "landed verdict, or archive/restore a node directly. Requires: "
        "task_id (from evo_status) or entry_id. Optional: reason.\n"
        "  firmiana_speak  - Initiate a proactive Firmiana conversation on "
        "firmiana-main (requires the proactive grant). Requires: text. "
        "Optional: message_kind, reason.\n"
        "  firmiana_task   - Create a real scheduled task (requires the proactive "
        "grant). Requires: title, prompt. Optional: cron, fire_at, reason."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "discover",
                    "activate",
                    "install_agent",
                    "install_skill",
                    "install_mcp",
                    "plugin_list",
                    "plugin_install",
                    "plugin_activate",
                    "plugin_uninstall",
                    "plugin_enable",
                    "plugin_disable",
                    "plugin_reload",
                    "plugin_restart",
                    "evo_status",
                    "evo_reflect",
                    "evo_veto",
                    "firmiana_speak",
                    "firmiana_task",
                ],
                "description": (
                    "What to do: discover (search hidden tools, plugins and "
                    "skills), activate (unlock a tool/plugin/skill for this "
                    "session), package and install a new sub-agent, skill, or "
                    "MCP server, or manage the plugin lifecycle."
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
                    "Name of the tool or plugin to activate, or the name of "
                    "the tool/agent/skill/MCP server to install, or the "
                    "plugin to manage (for plugin_install, "
                    "plugin_uninstall, plugin_enable, plugin_disable, "
                    "plugin_reload)."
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
                    "Arbitration task id to veto (for evo_veto; get one from "
                    "evo_status pending_tasks). Preferred over entry_id."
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
                    "Why the action is taken (for evo_reflect and evo_veto); "
                    "stamped into the audit trail and reported to Firmiana."
                ),
            },
            "scope": {
                "type": "string",
                "enum": ["buffer", "all"],
                "description": "Reflect scope hint (for evo_reflect): 'buffer' consolidates recent memory, 'all' runs a full pass.",
            },
            "text": {
                "type": "string",
                "description": "Message text Firmiana proactively sends (for firmiana_speak).",
            },
            "message_kind": {
                "type": "string",
                "description": "Firmiana proactive message kind (for firmiana_speak; default conversation).",
            },
            "title": {
                "type": "string",
                "description": "Task title (for firmiana_task).",
            },
            "prompt": {
                "type": "string",
                "description": "Task instruction/prompt (for firmiana_task).",
            },
            "cron": {
                "type": "string",
                "description": "Optional cron expression for a recurring task (for firmiana_task).",
            },
            "fire_at": {
                "type": "number",
                "description": "Optional Unix timestamp for a one-shot task (for firmiana_task).",
            },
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
        "proactive message",
        "create task",
        "schedule task",
    ],
    always_available=True,
    is_concurrency_safe=lambda _: False,
    is_readonly=False,
    is_destructive=True,
)
