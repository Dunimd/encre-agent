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

__doc__ = """Slash-command execution over the WebSocket protocol.

Every endpoint consumes the same slash-command catalogue.  This domain mixin
turns one :class:`ClientSlashCommand` frame into the real server action --
session switching, model selection, cancellation, compaction, steering,
permission decisions and read-only status/help replies -- instead of letting a
client fake or block a command locally.

Public API:
- :class:`CommandHandlers`
"""

import asyncio
import contextlib
from typing import Any

from encre_agent.server.protocol import (
    ClientCancel,
    ClientNewSession,
    ClientResume,
    ClientSetActiveModel,
    ClientSlashCommand,
    ClientSteer,
)
from encre_agent.server.session_manager import SessionState
from encre_agent.slash_commands import unified_command_defs
from encre.execution import (
    ExecutionConflict,
    ExecutionStatus,
    LostExecutionOwnership,
    get_execution_kernel,
    session_execution_id,
)
from encre.session_modes import SESSION_MODES
from encre.logging_config import get_logger

logger = get_logger(__name__)

_ALIASES = {"compress": "compact"}


class CommandHandlers:
    """Execute slash commands against the connection's active session."""

    async def _slash_result(
        self,
        ws: Any,
        command: str,
        ok: bool,
        message: str,
        session_id: str = "",
        kind: str = "",
    ) -> None:
        """Send the user-visible completion of one slash command."""
        await self._send(
            ws,
            "slash_command_result",
            command=command,
            ok=ok,
            message=message,
            kind=kind or ("info" if ok else "error"),
            session_id=session_id or self._current_session_id or "",
        )

    def _slash_sessions(self) -> list[dict[str, Any]]:
        """Current channel's session rows, newest first."""
        channel = "workspace" if self._workspace_path else "normal"
        return self._list_all_sessions(channel_filter=channel)

    async def _h_slash_command(self, ws: Any, msg: ClientSlashCommand) -> None:
        """Execute one slash command for the active session."""
        name = str(msg.command or "").strip().lstrip("/").lower()
        name = _ALIASES.get(name, name)
        args = str(msg.args or "")
        try:
            if name in ("new", "clear"):
                await self._h_new_session(
                    ws,
                    ClientNewSession(type="new_session", request_id=msg.request_id),
                )
                text = "New session started." if name == "new" else "Session cleared."
                await self._slash_result(ws, name, True, text)
                return

            if name == "sessions":
                rows = await asyncio.to_thread(self._slash_sessions)
                current = self._current_session_id or ""
                if not rows:
                    await self._slash_result(
                        ws, name, True,
                        "This conversation has no sessions yet; send a message first.",
                    )
                    return
                lines = ["Your sessions (newest first):"]
                for row in rows[:30]:
                    sid = str(row.get("session_id", ""))
                    label = " ".join(
                        str(row.get("name") or row.get("preview") or "untitled").split()
                    )[:48]
                    marker = "  <- current" if sid == current else ""
                    lines.append(f"- {sid[:8]}  {label}{marker}")
                if len(rows) > 30:
                    lines.append(f"... and {len(rows) - 30} more. Use /resume <id> or the sidebar.")
                lines.append("Switch with /resume <id>.")
                await self._slash_result(ws, name, True, "\n".join(lines))
                return

            if name == "resume":
                arg = args.strip().split(maxsplit=1)[0].lower() if args.strip() else ""
                if not arg:
                    await self._slash_result(
                        ws, name, True,
                        "Usage: /resume <session id> -- list options with /sessions.",
                    )
                    return
                rows = await asyncio.to_thread(self._slash_sessions)
                current = self._current_session_id or ""
                ids = [str(row.get("session_id", "")) for row in rows if row.get("session_id")]
                hits = [sid for sid in ids if sid.lower().startswith(arg)]
                if len(hits) > 1:
                    await self._slash_result(
                        ws, name, False,
                        f"'{arg}' matches {len(hits)} sessions; use a longer id from /sessions.",
                    )
                    return
                if not hits:
                    await self._slash_result(
                        ws, name, False,
                        f"Session '{arg}' was not found. /sessions lists the available ids.",
                    )
                    return
                target = hits[0]
                if target == current:
                    await self._slash_result(ws, name, True, f"Already on session {target[:8]}.")
                    return
                await self._h_resume(
                    ws,
                    ClientResume(type="resume", session_id=target, request_id=msg.request_id),
                )
                await self._slash_result(ws, name, True, f"Switched to session {target[:8]}.")
                return

            if name == "model":
                info = self._get_or_create_session()
                cfg = info.agent.config
                models = list(cfg.models)
                current_idx = int(getattr(cfg, "active_model_index", 0) or 0)
                arg = args.strip().split()[0] if args.strip() else ""
                if not arg:
                    lines = ["Available models:"]
                    for i, m in enumerate(models):
                        mid = getattr(m, "model_id", "") or getattr(m, "name", "")
                        label = getattr(m, "name", "") or mid
                        enabled = getattr(m, "enabled", True)
                        marker = " (current)" if i == current_idx else ""
                        suffix = "" if enabled else " (disabled)"
                        lines.append(f"/model {mid}{marker}{suffix}  {label}")
                    await self._slash_result(ws, name, True, "\n".join(lines), info.session_id)
                    return
                needle = arg.lower()
                match_idx = None
                for i, m in enumerate(models):
                    mid = str(getattr(m, "model_id", "") or "")
                    label = str(getattr(m, "name", "") or "")
                    if needle in (mid.lower(), label.lower()):
                        match_idx = i
                        break
                if match_idx is None:
                    await self._slash_result(
                        ws, name, False,
                        f"Unknown model '{arg}'. Send /model to list available models.",
                        info.session_id,
                    )
                    return
                target = models[match_idx]
                if getattr(target, "enabled", True) is False:
                    await self._slash_result(
                        ws, name, False,
                        f"Model '{arg}' is disabled.",
                        info.session_id,
                    )
                    return
                await self._h_set_active_model(
                    ws, ClientSetActiveModel(type="set_active_model", model_index=match_idx),
                )
                await self._slash_result(
                    ws, name, True,
                    f"Model set to {getattr(target, 'model_id', '') or getattr(target, 'name', arg)}.",
                    info.session_id,
                )
                return

            if name == "status":
                info = self._get_or_create_session()
                cfg = info.agent.config
                session = info.agent.session
                loop = getattr(info.agent, "loop", None)
                mode = str(getattr(cfg, "slash_command_mode", "") or "")
                model = str(getattr(cfg, "model", "") or "")
                lines = ["Status:"]
                lines.append(f"Session: {info.session_id[:8]}")
                lines.append(f"Mode: {mode or 'normal'}")
                lines.append(f"Model: {model or 'auto'}")
                try:
                    from encre import count_message_tokens

                    ctx_msgs = session.get_context_messages()
                    window = 0
                    backend = getattr(loop, "backend", None)
                    if backend is not None:
                        window = int(backend.context_window_size() or 0)
                    lines.append(
                        f"Context: {count_message_tokens(ctx_msgs) // 1000}k / "
                        f"{window // 1000}k tokens ({len(ctx_msgs)} messages)"
                    )
                except Exception:
                    logger.debug("status context failed", exc_info=True)
                ws_path = str((session.metadata or {}).get("workspace", "") or "")
                lines.append(f"Workspace: {ws_path or '-'}")
                await self._slash_result(ws, name, True, "\n".join(lines), info.session_id)
                return

            if name == "help":
                info = self._manager.get_live_session(self._current_session_id or "")
                registry = getattr(getattr(info, "agent", None), "command_registry", None)
                lines = ["Available commands:"]
                for definition in unified_command_defs(registry):
                    hint = f" {definition['argument_hint']}" if definition.get("argument_hint") else ""
                    lines.append(f"/{definition['name']}{hint} — {definition.get('description', '')}")
                lines.append("Session modes:")
                for mode_def in SESSION_MODES:
                    lines.append(f"/{mode_def.slash} — {mode_def.description}")
                lines.append("Send a command by itself for details; unknown /commands go to the agent.")
                await self._slash_result(ws, name, True, "\n".join(lines))
                return

            if name == "stop":
                sid = msg.session_id or self._current_session_id or ""
                info = self._manager.get_live_session(sid) if sid else None
                live = bool(info is not None) and (
                    self._manager.is_execution_live(sid)
                    or info.state == SessionState.AWAITING_APPROVAL
                )
                if not live:
                    await self._slash_result(
                        ws, name, False, "Nothing is running in this conversation.", sid,
                    )
                    return
                await self._h_cancel(ws, ClientCancel(type="cancel", session_id=sid))
                await self._slash_result(ws, name, True, "Stopped. Send a message to continue.", sid)
                return

            if name == "steer":
                instruction = args.strip()
                if not instruction:
                    await self._slash_result(ws, name, False, "Usage: /steer <instruction>")
                    return
                sid = msg.session_id or self._current_session_id or ""
                info = self._manager.get_live_session(sid) if sid else None
                loop = getattr(getattr(info, "agent", None), "loop", None) if info else None
                if loop is None or getattr(loop, "_steer_queue", None) is None:
                    await self._slash_result(
                        ws, name, False, "No active turn to steer right now.", sid,
                    )
                    return
                await self._h_steer(ws, ClientSteer(type="steer", session_id=sid, prompt=instruction))
                await self._slash_result(ws, name, True, "Instruction queued for the current turn.", sid)
                return

            if name in ("approve", "deny"):
                sid = msg.session_id or self._current_session_id or ""
                info = self._manager.get_live_session(sid) if sid else None
                agent = getattr(info, "agent", None) if info else None
                loop = getattr(agent, "loop", None) if agent else None
                if loop is None or not getattr(loop, "permission_pending", False):
                    await self._slash_result(
                        ws, name, False, "Nothing is pending approval right now.", sid,
                    )
                    return
                if name == "approve":
                    remember = args.strip().lower() in ("always", "remember")
                    agent.respond_permission(True, remember)
                    text = (
                        "Approved and remembered for this session."
                        if remember else "Approved. Continuing."
                    )
                else:
                    agent.respond_permission(False)
                    text = "Denied. The agent will take another route."
                if info.state == SessionState.AWAITING_APPROVAL:
                    self._manager.set_session_state(sid, SessionState.RUNNING)
                await self._slash_result(ws, name, True, text, sid)
                return

            if name == "compact":
                sid = msg.session_id or self._current_session_id or ""
                info = self._manager.get_live_session(sid) if sid else None
                if info is None:
                    await self._slash_result(
                        ws, name, False, "No loaded session to compact yet; send a message first.",
                    )
                    return
                state = self._manager.get_session_state(sid)
                if state != SessionState.IDLE.value:
                    await self._slash_result(
                        ws, name, False,
                        "The agent is busy; wait for the turn to end or send /stop first.",
                        sid,
                    )
                    return
                loop = getattr(info.agent, "loop", None)
                if loop is None:
                    await self._slash_result(ws, name, False, "Nothing to compact.", sid)
                    return
                from encre.session import compact_notice_anchor, compact_notice_position

                before = info.agent.session.get_context_messages()
                if not before:
                    await self._slash_result(ws, name, False, "Nothing to compact.", sid)
                    return
                notice_id, anchor_id = compact_notice_anchor(before)
                _compact_anchor = {
                    "notice_id": notice_id,
                    "anchor_id": anchor_id,
                    "anchor_message_id": "",
                    "anchor_segment_index": -1,
                }

                async def _push_state() -> None:
                    state_mgr = getattr(loop, "state_manager", None)
                    if state_mgr is None:
                        return
                    mode = getattr(loop, "mode", None)
                    await self._send(
                        ws,
                        "agent_state",
                        state=state_mgr.snapshot(),
                        mode=str(mode.value) if mode is not None else "general",
                        session_id=sid,
                        session_state=self._manager.get_session_state(sid),
                    )

                async def _settle_compact_idle() -> None:
                    """Release the manual-compaction RUNNING window."""
                    info.metadata.pop("compact_starting", None)
                    self._manager.set_session_state(sid, SessionState.IDLE)
                    with contextlib.suppress(Exception):
                        await _push_state()

                async def _on_compact_start(nid: str, aid: str) -> None:
                    # Called by force_compact only AFTER the loop entered its
                    # real COMPACTING state: notify the frontend at that point.
                    anchor_message_id, anchor_segment_index = compact_notice_position(
                        info.agent.session.messages, aid,
                    )
                    _compact_anchor.update({
                        "notice_id": nid,
                        "anchor_id": aid,
                        "anchor_message_id": anchor_message_id,
                        "anchor_segment_index": int(anchor_segment_index),
                    })
                    info.metadata["compact_starting"] = {
                        "notice_id": nid,
                        "anchor_id": aid,
                        "anchor_message_id": anchor_message_id,
                        "anchor_segment_index": int(anchor_segment_index),
                        "session_id": sid,
                    }
                    await self._send(
                        ws, "compact_starting",
                        notice_id=nid,
                        anchor_id=aid,
                        anchor_message_id=anchor_message_id,
                        anchor_segment_index=int(anchor_segment_index),
                        session_id=sid,
                    )
                    await _push_state()

                async def _run_compact() -> None:
                    """Background task: compaction must never block the WS
                    receive loop so sessions stay switchable.  It claims the
                    durable session execution record (same ownership lock as a
                    normal turn) so RUNNING survives mode switches / session
                    list refreshes, and releases it when settling."""
                    claim = None
                    heartbeat: asyncio.Task | None = None
                    final_status = ExecutionStatus.COMPLETED
                    kernel = getattr(loop, "execution_kernel", None) or get_execution_kernel()
                    try:
                        try:
                            claim = await asyncio.to_thread(
                                kernel.claim,
                                session_execution_id(sid),
                                kind="session_compact",
                                payload={"session_id": sid},
                            )
                        except ExecutionConflict:
                            final_status = ExecutionStatus.FAILED
                            await self._slash_result(
                                ws, name, False,
                                "The agent is busy; wait for the current task to end.",
                                sid,
                            )
                            return
                        self._manager.set_session_state(sid, SessionState.RUNNING)
                        await _push_state()
                        if claim is not None and hasattr(loop, "_heartbeat_execution"):
                            heartbeat = asyncio.create_task(loop._heartbeat_execution(claim))
                        result = (
                            await loop.force_compact(force=True, on_start=_on_compact_start)
                            if hasattr(loop, "force_compact") else None
                        )
                        if not result:
                            await self._send(
                                ws, "compact_failed",
                                reason="nothing_to_compact",
                                notice_id=_compact_anchor["notice_id"],
                                session_id=sid,
                            )
                            await self._slash_result(
                                ws, name, False,
                                "Nothing to compact -- the context is below the compaction threshold.",
                                sid,
                            )
                            return
                        try:
                            self._manager._schedule_save(info)
                        except Exception:
                            logger.debug("compact save failed", exc_info=True)
                        # One source of truth: the compact notice shows the same
                        # total context occupancy the gauge displays (fixed
                        # system/tools/skills overhead + message segment), not
                        # the message-only token count.
                        usage_payload = self.context_usage_payload(info)
                        total_after = int(result["new_tokens"])
                        total_before = int(result["old_tokens"])
                        if usage_payload:
                            total_after = int(usage_payload.get("context_tokens") or total_after)
                            bd = usage_payload.get("breakdown") or {}
                            messages_after = int(bd.get("messages_tokens") or result["new_tokens"])
                            total_before = max(0, total_after - messages_after + int(result["old_tokens"]))
                        await self._send(
                            ws, "compact",
                            old_count=result["old_count"],
                            new_count=result["new_count"],
                            old_tokens=total_before,
                            new_tokens=total_after,
                            notice_id=_compact_anchor["notice_id"],
                            anchor_id=_compact_anchor["anchor_id"],
                            anchor_message_id=_compact_anchor["anchor_message_id"],
                            anchor_segment_index=_compact_anchor["anchor_segment_index"],
                            session_id=sid,
                        )
                        await _push_state()
                        try:
                            if usage_payload:
                                await self._send(ws, "context_usage", **usage_payload)
                        except Exception:
                            logger.debug("compact context_usage failed", exc_info=True)
                        await self._slash_result(
                            ws, name, True,
                            f"Context compacted: {total_before // 1000}k -> "
                            f"{total_after // 1000}k tokens "
                            f"({result['old_count']} -> {result['new_count']} messages).",
                            sid,
                        )
                    except Exception as exc:
                        final_status = ExecutionStatus.FAILED
                        logger.error("/%s failed: %s", name, exc, exc_info=True)
                        with contextlib.suppress(Exception):
                            await self._send(
                                ws, "compact_failed",
                                reason=str(exc),
                                notice_id=_compact_anchor["notice_id"],
                                session_id=sid,
                            )
                        with contextlib.suppress(Exception):
                            await self._slash_result(ws, name, False, f"Command failed: {exc}", sid)
                    finally:
                        if heartbeat is not None:
                            heartbeat.cancel()
                            with contextlib.suppress(BaseException):
                                await heartbeat
                        if claim is not None:
                            with contextlib.suppress(LostExecutionOwnership, Exception):
                                await asyncio.to_thread(
                                    kernel.settle, claim, final_status,
                                )
                        await _settle_compact_idle()

                task = asyncio.create_task(_run_compact())
                tasks = getattr(self, "_compact_tasks", None)
                if tasks is None:
                    tasks = set()
                    self._compact_tasks = tasks
                self._track_task(task, tasks)
                return

            if name == "init":
                from encre.slash_commands import all_builtin_commands

                init_cmd = next((c for c in all_builtin_commands() if c.name == "init"), None)
                body = init_cmd.render_prompt(args) if init_cmd is not None else ""
                if not body:
                    await self._slash_result(ws, name, False, "Init prompt is not available.")
                    return
                await self._slash_result(ws, name, True, body, kind="rewrite")
                return

            await self._slash_result(ws, name, False, f"Unknown command: /{name}")
        except Exception as exc:
            logger.error("/%s failed: %s", name, exc, exc_info=True)
            await self._slash_result(ws, name, False, f"Command failed: {exc}")