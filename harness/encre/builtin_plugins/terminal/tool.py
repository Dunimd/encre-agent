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

import asyncio
from typing import Any

from encre.pluginapi import ensure_cli_ready_for_plugin, resolve_cli_grants
from encre.pluginapi.fs import is_dir
from encre.pluginapi.git_policy import (
    apply_branch_prefix,
    force_push_violation,
    read_git_settings,
)
from encre.pluginapi.process import (
    BackgroundShellManager,
    TerminalSessionManager,
    default_shell_name,
    discover_shells,
    get_session_files_dir,
    list_processes,
    resolve_shell,
    run_oneshot,
    terminate_process_tree,
)
from encre.pluginapi.runtime import (
    clear_bash_abort_event,
    get_loop_cancel_event,
    get_network_policy,
    get_progress_emitter,
    get_session_id,
    get_workspace,
    record_permission_decision,
    set_bash_abort_event,
)
from encre.pluginapi.system import (
    analyze_bash_command,
    analyze_shell_command,
    host_allowed,
    mask_secrets,
)
from encre.pluginapi.tools import build_tool, dumps
from encre.pluginapi.ui import TERMINAL_LABELS, ui_dict

from .output import _decode, _envelope

_DEFAULT_MAX_CHARS = 30_000


def _terminal_probe_summary() -> tuple[str, str]:
    """Return the host-probed terminal list and current default shell."""
    try:
        shells = discover_shells()
        names = ", ".join(
            str(shell.get("name") or shell.get("id") or "")
            for shell in shells
            if shell.get("name") or shell.get("id")
        )
        default = default_shell_name() or "none"
    except Exception:
        names, default = "", "unavailable"
    return names or "none detected", default


# --- Outbound network policy gate (permissions.network) --------------------


def _network_policy_violation(command: str, terminal: str = "auto") -> str:
    """Return a rejection message when *command* violates the network policy.

    Uses the shared safety-engine shell parser and network detector, so the
    terminal gate and permission layer cannot disagree.  Unparseable,
    obfuscated (substitution/encoded invocation) and target-less network
    commands fail closed outside ``allow`` mode.
    """
    mode, allowlist = get_network_policy()
    if mode == "allow":
        return ""

    analysis = analyze_shell_command(command, terminal)
    if not analyze_bash_command(command).contains_network_access and not analysis["has_network"]:
        return ""
    if not analysis["ok"]:
        return "blocked by network policy: shell command could not be parsed safely"
    if mode == "deny":
        hosts = sorted(set(analysis["hosts"]))
        detail = f"targets: {hosts}" if hosts else "network-capable command"
        return f"blocked by network policy (mode=deny): {detail}"
    if analysis["obfuscated"]:
        return (
            "blocked by network policy (mode=allowlist): shell command uses "
            "substitution or encoded invocation that cannot be allowlisted"
        )
    hosts = analysis["hosts"]
    blocked = sorted({h for h in hosts if not host_allowed(h, allowlist)})
    if hosts and not blocked:
        return ""
    detail = (
        f"domains not in allowlist: {blocked}"
        if blocked
        else "network targets could not be parsed for the allowlist check"
    )
    return f"blocked by network policy (mode=allowlist): {detail}"


def _record_network_block(reason: str) -> None:
    """Write the interception into the telemetry permission channel."""
    record_permission_decision(
        tool_name="bash",
        effect="deny",
        source="network_policy",
        matched_rule=f"network_blocked: {reason[:200]}",
    )


def _record_git_block(reason: str) -> None:
    """Write a Git-policy interception into the telemetry permission channel."""
    record_permission_decision(
        tool_name="bash",
        effect="deny",
        source="git_policy",
        matched_rule=f"git_blocked: {reason[:200]}",
    )


def _plugin_blocked_result(command: str, decision: Any) -> str:
    """Serialized grant refusal shared by the pre- and post-gate checks."""
    return dumps(
        {
            "success": False,
            "error": decision.reason,
            "command": command,
            "plugin": decision.plugin,
            "summary": "blocked by plugin permissions",
        },
    )


def _default_shell_cwd(session_id: str) -> str:
    """Directory a shell runs in when the caller passed no ``cwd``.

    This used to fall through to the process launch directory, which made a
    general (no-workspace) session ``ls`` / ``git status`` / ``npm`` inside the
    app's own source tree -- the same leak that put file writes there.  A bound
    workspace keeps its workspace; without one the shell gets the session's own
    files directory, which is where the prompt says output belongs.  An explicit
    ``cwd`` always wins.
    """
    ws = str(get_workspace() or "").strip()
    if ws and is_dir(ws):
        return ws
    try:
        return str(get_session_files_dir(session_id))
    except Exception:
        return ""


async def _bash_execute(**kwargs: Any) -> str:
    command = kwargs.get("command", "")
    if not command:
        return dumps({"success": False, "error": "command is required", "summary": "no command"})

    # `auto` uses the host-probed default shell; explicit values are accepted
    # only when the base capability probes them on this machine.
    requested = str(kwargs.get("terminal", "auto")).strip().lower() or "auto"
    terminal = resolve_shell(requested)
    if not terminal:
        available, _default = _terminal_probe_summary()
        return dumps(
            {
                "success": False,
                "error": f"terminal {requested!r} is not available; available now: {available}",
                "summary": "terminal unavailable",
            },
        )

    # Network policy gate: refuse the command before any shell is spawned
    # when permissions.network forbids its targets.
    violation = _network_policy_violation(command, terminal)
    if violation:
        _record_network_block(f"{violation}; command: {command[:200]}")
        return dumps(
            {"success": False, "error": violation, "command": command, "summary": "blocked by network policy"},
        )

    # Git workflow policy: enforce the Settings · Git choices for commands the
    # generic Bash tool runs directly, not just the dedicated Git tool.
    branch_prefix, force_push_allowed = read_git_settings()
    git_violation = force_push_violation(command, force_push_allowed)
    if git_violation:
        _record_git_block(f"{git_violation}; command: {command[:200]}")
        return dumps(
            {
                "success": False,
                "error": git_violation,
                "command": command,
                "summary": "blocked by Git settings",
            },
        )
    # Namespace newly created branches under the configured prefix.
    command = apply_branch_prefix(command, branch_prefix)

    cwd = str(kwargs.get("cwd") or "").strip() or _default_shell_cwd(get_session_id()) or None
    timeout = min(max(1, int(kwargs.get("timeout", 120))), 600)
    max_chars = min(max(0, int(kwargs.get("max_output_chars", _DEFAULT_MAX_CHARS))), 10_000_000)
    # Per-call posture written exclusively by the permission gate after an
    # approved ``sandbox_permissions`` escalation (never taken from model args).
    posture = str(kwargs.get("sandbox_posture") or "").strip() or None

    # A CLI owned by an installed plugin (``requires_bins``) runs under that
    # plugin's effective resource grants — the Rust sandbox enforces network,
    # extra file roots and secret-env allow-list from the manifest, and a
    # disabled ``process_spawn`` refuses the command before it starts.
    decision = resolve_cli_grants(command)
    if decision is not None and not decision.allowed:
        return _plugin_blocked_result(command, decision)
    if decision is not None:
        readiness = await ensure_cli_ready_for_plugin(decision.plugin)
        if readiness is not None and not readiness.ready:
            return dumps(
                {
                    "success": False,
                    "error": readiness.message or f"plugin '{decision.plugin}' CLI is not ready",
                    "command": command,
                    "plugin": decision.plugin,
                    "code": f"cli_{readiness.stage or 'not_ready'}_required",
                    "readiness": readiness.public_payload(),
                    "summary": "CLI plugin not ready",
                },
            )
        if readiness is not None:
            # Recompute after a completed login so newly materialised auth env
            # (token-based plugins) reaches the spawned command; permissions
            # may also have changed while waiting.
            decision = resolve_cli_grants(command)
            if decision is not None and not decision.allowed:
                return _plugin_blocked_result(command, decision)
    grants = decision.grants if decision is not None else None
    env = decision.env if decision is not None and decision.env else None

    if bool(kwargs.get("run_in_background", False)):
        mgr = BackgroundShellManager.instance()
        try:
            rec = await mgr.spawn(
                command, cwd=cwd, terminal=terminal, workspace=get_workspace(),
                grants=grants, env=env, session_id=get_session_id(),
                posture=posture,
            )
        except Exception as exc:
            return dumps({"success": False, "error": f"spawn failed: {exc}", "summary": "background spawn failed"})
        return dumps(
            {
                "success": True,
                "id": rec.id,
                "running": True,
                "command": mask_secrets(rec.command),
                "cwd": rec.cwd,
                "started_at": rec.started_at,
                "terminal": terminal,
                "isolation": getattr(rec, "isolation", "none"),
                "enforcement": getattr(rec, "enforcement", "partial"),
                "summary": f"background shell started as {rec.id}",
                "hint": "Use bash_output with this id to read output.",
            },
        )

    # Every foreground command runs through the terminal-session path so the
    # user's Stop action kills it immediately (stop_event -> shell killed)
    # and output streams to the frontend while it runs.  The Rust one-shot
    # sandbox_execute is only a fallback for platforms where no session
    # shell could be spawned at all.
    mgr = TerminalSessionManager.instance()
    emitter = get_progress_emitter()
    on_chunk = emitter if emitter is not None else None
    session_id = get_session_id()
    event = asyncio.Event()
    set_bash_abort_event(session_id, event)
    # A whole-turn Stop may leave the tool task itself alive (streaming
    # pre-execution runs it in its own task), so the shell also watches the
    # loop's cancel flag: either signal kills the command.
    cancel_event = get_loop_cancel_event()
    cancel_watcher: asyncio.Task[Any] | None = None
    if cancel_event is not None:
        async def _on_turn_cancel() -> None:
            await cancel_event.wait()
            event.set()

        cancel_watcher = asyncio.create_task(_on_turn_cancel())
    try:
        result = await mgr.execute(
            terminal,
            command,
            cwd=cwd,
            timeout=timeout,
            on_chunk=on_chunk,
            stop_event=event,
            workspace=get_workspace(),
            grants=grants,
            env=env,
            posture=posture,
        )
    except asyncio.CancelledError:
        # The turn is being aborted: the manager already killed the shell
        # and dropped the session, so propagate the cancellation signal
        # for the loop to emit its usual cancelled-tool tombstone.
        raise
    except FileNotFoundError as exc:
        # No usable session shell on this platform -- fall back to the
        # interruptible one-shot executor from the unified spawn seam.  The
        # long-task contract is preserved (stop_event -> kill_tree tears the
        # whole process tree down), so user Stop keeps working; the response
        # reports isolation="none" truthfully since no OS confinement is
        # applied on this path.
        try:
            shot = await run_oneshot(
                command,
                cwd=cwd,
                timeout=timeout,
                stop_event=event,
                env=env,
                max_output=10_000_000,
            )
        except Exception as exc2:
            return dumps(
                {
                    "success": False,
                    "error": f"{exc}; fallback failed: {exc2}",
                    "command": command,
                    "terminal": terminal,
                    "cwd": cwd or "",
                    "summary": "terminal error",
                },
            )
        st, sm = _decode(shot.stdout)
        et, em = _decode(shot.stderr)
        return _envelope(
            command,
            st,
            et,
            shot.exit_code,
            cwd,
            shot.elapsed_ms,
            sm,
            em,
            max_chars,
            interrupted=shot.interrupted,
            timed_out=shot.timed_out,
            isolation="none",
            enforcement="partial",
        )
    except Exception as exc:
        return dumps(
            {"success": False, "error": str(exc), "command": command, "terminal": terminal, "cwd": cwd or "", "summary": "terminal error"},
        )
    finally:
        if cancel_watcher is not None:
            cancel_watcher.cancel()
        clear_bash_abort_event(session_id)
    st, sm = _decode(result.get("stdout", ""))
    et, em = _decode(result.get("stderr", ""))
    return _envelope(
        command,
        st,
        et,
        result.get("exit_code", 0),
        cwd,
        result.get("elapsed_ms", 0),
        sm,
        em,
        max_chars,
        interrupted=bool(result.get("interrupted")),
        timed_out=bool(result.get("timed_out")),
        isolation=str(result.get("isolation") or "none"),
        enforcement=result.get("enforcement"),
    )


_AVAILABLE_TERMINALS, _DEFAULT_TERMINAL = _terminal_probe_summary()

terminal_tool = build_tool(
    name="bash",
    description=(
        "Execute a shell command. Prefer dedicated file/search tools first. "
        f"terminal='auto' uses the host-discovered default ({_DEFAULT_TERMINAL}); "
        f"available now: {_AVAILABLE_TERMINALS}. "
        "Supports cwd, timeout, run_in_background, max_output_chars; returns JSON "
        "{success, exit_code, stdout, stderr, elapsed_ms, summary}. If a confined "
        "command is denied for lack of permissions, retry once with "
        "sandbox_permissions='require_escalated' and a justification to ask the user."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Shell command (required)."},
            "terminal": {
                "type": "string",
                "description": (
                    "Terminal to use (optional, default 'auto' = host-discovered default: "
                    f"{_DEFAULT_TERMINAL}). Available on this system now: "
                    f"{_AVAILABLE_TERMINALS}. Pass one of the probed names to switch terminals."
                ),
            },
            "timeout": {"type": "integer", "description": "Timeout seconds (default 120, max 600)."},
            "cwd": {
                "type": "string",
                "description": "Working directory (optional). Defaults to the bound workspace; "
                "with no workspace, to this session's own files directory -- never the app's "
                "launch folder. Pass it explicitly whenever the command targets a specific project.",
            },
            "run_in_background": {"type": "boolean", "description": "Run in background and return a shell id for bash_output (optional)."},
            "max_output_chars": {"type": "integer", "description": "Output truncation threshold (default 30000)."},
            "sandbox_permissions": {
                "type": "string",
                "enum": ["require_escalated"],
                "description": (
                    "Optional. Pass \"require_escalated\" to ask the user to run this one "
                    "command without OS sandbox confinement (danger-full-access). Only "
                    "after a confined command was denied for lack of permissions; "
                    "requires justification. Approval is per call and never persists."
                ),
            },
            "justification": {
                "type": "string",
                "description": "Short reason shown to the user when requesting sandbox_permissions escalation.",
            },
        },
        "required": ["command"],
    },
    execute=_bash_execute,
    is_concurrency_safe=lambda _: False,
    ui=ui_dict(
        icon="terminal",
        body="terminal",
        result="json",
        keys=("command", "cmd", "input", "shell_command", "script"),
        terminal_labels=dict(TERMINAL_LABELS),
    ).as_dict(),
    intents=["general", "coding", "data"],
    category="shell",
    triggers=["shell", "terminal", "command", "run", "bash"],
    semantic_type="exec",
    is_destructive=True,
    cost_level="high",
    retryability="guarded",
)


# ---------------------------------------------------------------------------
# Background shell session management (previously the ea-tool-bash-io EA
# plugin; inlined so the shell lifecycle lives beside the bash tool that
# spawns the sessions).
# ---------------------------------------------------------------------------


def _mask_snapshot(value: Any) -> Any:
    """Redact credentials recursively from background-shell snapshots."""
    if isinstance(value, str):
        return mask_secrets(value)
    if isinstance(value, dict):
        return {key: _mask_snapshot(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_snapshot(item) for item in value]
    return value


async def _bash_output_execute(**kwargs: Any) -> str:
    """Read new output from a backgrounded shell started via bash."""
    shell_id = str(kwargs.get("id", "")).strip()
    if not shell_id:
        return "Error: id is required"

    mgr = BackgroundShellManager.instance()

    wait = bool(kwargs.get("wait", False))
    if wait:
        try:
            timeout = max(0.0, min(60.0, float(kwargs.get("wait_seconds", 5.0))))
        except (TypeError, ValueError):
            timeout = 5.0
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            snap = mgr.read_new_output(shell_id)
            if "error" in snap:
                return f"Error: {snap['error']}"
            if snap["stdout"] or snap["stderr"] or not snap["running"]:
                return dumps(_mask_snapshot(snap))
            if asyncio.get_running_loop().time() >= deadline:
                return dumps(_mask_snapshot(snap))
            await asyncio.sleep(0.15)

    snap = mgr.read_new_output(shell_id)
    if "error" in snap:
        return f"Error: {snap['error']}"
    return dumps(_mask_snapshot(snap))


async def _bash_kill_execute(**kwargs: Any) -> str:
    """Stop a backgrounded shell started via bash."""
    shell_id = str(kwargs.get("id", "")).strip()
    if not shell_id:
        return "Error: id is required"
    force = bool(kwargs.get("force", False))
    result = await BackgroundShellManager.instance().kill(shell_id, force=force)
    if "error" in result:
        return f"Error: {result['error']}"
    return dumps(_mask_snapshot(result))


async def _bash_list_execute(**_kwargs: Any) -> str:
    """List all backgrounded shells tracked in this session."""
    shells = BackgroundShellManager.instance().list_shells()
    return dumps(_mask_snapshot(shells))


bash_output_tool = build_tool(
    name="bash_output",
    description=(
        "Read new output from a background shell started with bash "
        "(run_in_background=true). Wait=true blocks up to wait_seconds "
        "(default 5, max 60) for new output or shell exit; output is incremental."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "id": {
                "type": "string",
                "description": "Shell id returned from bash(run_in_background=true) (required).",
            },
            "wait": {
                "type": "boolean",
                "description": "If true, poll until new bytes arrive or the shell exits (optional, default false).",
            },
            "wait_seconds": {
                "type": "number",
                "description": "Max seconds to wait when wait=true (optional, default 5, capped at 60).",
            },
        },
        "required": ["id"],
    },
    execute=_bash_output_execute,
    is_concurrency_safe=lambda _: True,
    ui=ui_dict(icon="terminal", label="Bash Output", body="terminal", result="json").as_dict(),
    intents=["general", "coding"],
    category="shell",
    semantic_type="exec",
)


bash_kill_tool = build_tool(
    name="bash_kill",
    description=(
        "Stop a background shell started with bash(run_in_background=true) by "
        "shell id. Graceful terminate first; force=true escalates to kill."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "id": {
                "type": "string",
                "description": "Shell id to kill (required).",
            },
            "force": {
                "type": "boolean",
                "description": "Use SIGKILL / hard-terminate instead of graceful SIGTERM (optional, default false).",
            },
        },
        "required": ["id"],
    },
    execute=_bash_kill_execute,
    is_concurrency_safe=lambda _: True,
    ui=ui_dict(icon="terminal", label="Bash", body="terminal", result="json").as_dict(),
    intents=["general", "coding"],
    category="shell",
    semantic_type="exec",
    is_destructive=True,
)


bash_list_tool = build_tool(
    name="bash_list",
    description=(
        "List background shells tracked in this session with ids, commands, "
        "running flags and exit codes. Use process_list for system processes."
    ),
    input_schema={
        "type": "object",
        "properties": {},
    },
    execute=_bash_list_execute,
    is_concurrency_safe=lambda _: True,
    is_readonly=True,
    ui=ui_dict(icon="terminal", label="Bash", body="terminal", result="json").as_dict(),
    intents=["general", "coding"],
    category="shell",
    semantic_type="exec",
)


# ---------------------------------------------------------------------------
# System-wide process management
# ---------------------------------------------------------------------------


async def _process_kill_execute(**kwargs: Any) -> str:
    """Kill a system process (and its children) by pid."""
    try:
        pid = int(kwargs.get("pid", 0))
    except (TypeError, ValueError):
        return "Error: pid must be an integer"
    if pid <= 0:
        return "Error: pid is required"
    force = bool(kwargs.get("force", False))
    result = await asyncio.to_thread(terminate_process_tree, pid, force)
    if "error" in result:
        return f"Error: {result['error']}"
    return dumps(result)


async def _process_list_execute(**kwargs: Any) -> str:
    """List system processes, sorted by memory usage by default."""
    name_filter = str(kwargs.get("filter", "") or "").strip().lower()
    try:
        limit = max(1, min(200, int(kwargs.get("limit", 50))))
    except (TypeError, ValueError):
        limit = 50
    sort_key = str(kwargs.get("sort", "memory") or "memory").lower()
    result = await asyncio.to_thread(
        list_processes,
        name_filter=name_filter,
        limit=limit,
        sort=sort_key,
    )
    return dumps(result)


process_list_tool = build_tool(
    name="process_list",
    description=(
        "List system processes (pid, ppid, name, status, memory_percent). "
        "Supports filter (name substring), limit (default 50, max 200), "
        "sort (memory|name|pid)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "filter": {
                "type": "string",
                "description": "Case-insensitive substring matched against the process name (optional).",
            },
            "limit": {
                "type": "integer",
                "description": "Max entries to return (optional, default 50, capped at 200).",
            },
            "sort": {
                "type": "string",
                "enum": ["memory", "name", "pid"],
                "description": "Sort order (optional, default memory descending).",
            },
        },
    },
    execute=_process_list_execute,
    is_concurrency_safe=lambda _: True,
    is_readonly=True,
    ui=ui_dict(icon="terminal", label="Process List", body="terminal", result="json").as_dict(),
    intents=["general", "coding"],
    category="shell",
    semantic_type="read",
)


process_kill_tool = build_tool(
    name="process_kill",
    description=(
        "Terminate a system process by pid including its child processes. "
        "Graceful first; force=true escalates for survivors. Protected pids "
        "and the agent's own processes are refused."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "pid": {
                "type": "integer",
                "description": "Process id to terminate (required).",
            },
            "force": {
                "type": "boolean",
                "description": "Escalate to SIGKILL after the grace period (optional, default false).",
            },
        },
        "required": ["pid"],
    },
    execute=_process_kill_execute,
    ui=ui_dict(icon="terminal", label="Process Kill", body="terminal", result="json").as_dict(),
    intents=["general", "coding"],
    category="shell",
    semantic_type="exec",
    is_destructive=True,
)
