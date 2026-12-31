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

__doc__ = """Agent-run domain handlers: :class:`ClientRun`, :class:`ClientRetry`,
:class:`ClientResume`.

Owns the three streaming execution paths that drive the agent loop and is one
of the mixin families composed into :class:`encre_agent.transport.ws.EncreWSHandler`
(wired into its ``_DISPATCH`` table under the ``ClientRun`` / ``ClientRetry``
/ ``ClientResume`` message types).

All three handlers resolve their session through
:class:`encre_agent.server.session_manager.SessionManager` (slot acquisition, state
transitions, ``load_or_create_session`` / ``create_session``) and then stream
agent events from the Rust-backed loop back over the socket through
:func:`encre_agent.protocol.handlers.events` dispatch.

Data flow: the client posts a ``run`` message -> workspace config is layered
onto ``_default_config`` (:func:`_apply_workspace_config`) -> session state
flips to ``SessionState.RUNNING`` under an acquired slot ->
``session.agent.run()`` (backed by :mod:`encre.loop`, the PyO3-bound Encre
Agent Core) yields tool-call / assistant / boundary events -> each event is
re-emitted as a WebSocket frame via ``_dispatch_event`` -> teardown releases
the slot and returns the session to ``SessionState.IDLE``.

Public API:
  - :meth:`RunHandlers._h_run` -- primary streaming execution path.
  - :meth:`RunHandlers._h_resume` -- replay a session's history.
  - :meth:`RunHandlers._h_retry` -- branch at a user message and re-run.

The three paths all funnel through ``session.agent.run()`` and the shared
``_dispatch_event`` relay, so every frame a client sees for a turn arrives
through the same event shape regardless of which handler started it.
"""

import asyncio
import contextlib
import os
import re
import time
import uuid
from dataclasses import replace
from typing import Any

from encre import build_text_attachments, build_user_content_blocks, declared_multimodal_kinds
from encre import get_session_files_dir
from encre import ModelConfig
from encre.utils.msg_shape import is_synthetic_user_message
from encre_agent.model_selection import model_identity
from encre_agent.protocol.handlers.base import _BroadcastWs, _inject_context_windows
from encre_agent.protocol.render import apply_live_stream_overlay
from encre_agent.protocol.handlers.workspace_store import _apply_workspace_config
from encre_agent.server.protocol import (
    ClientQueueList,
    ClientQueueMove,
    ClientQueuePop,
    ClientQueueRemove,
    ClientQueueSteer,
    ClientResume,
    ClientRetry,
    ClientRun,
)
from encre_agent.server.session_manager import FIRMIANA_SESSION_ID, SessionState
from encre import TextDelta, ThinkingDelta, ToolResult
from encre import AssistantBoundary
from encre.logging_config import get_logger

logger = get_logger(__name__)

# Streamed deltas are merged before they reach the wire: one encrypted frame per
# token couples the model stream to JSON encoding, AES-GCM, base64 and one socket
# write, and makes the client decrypt and parse each token separately. One frame
# per 50 ms window looks visually identical to per-token frames but cuts
# that transport work by a large factor.
_STREAM_DELTA_WINDOW = 0.05
_STREAM_DELTA_MAX_CHARS = 2048


async def _coalesce_stream_deltas(events: Any, *, window: float = _STREAM_DELTA_WINDOW):
    """Merge consecutive text/thinking deltas into batched wire events.

    Deltas of the same type arriving inside a ``window`` are concatenated;
    any structural event (tool call, boundary, finish, ...) flushes the pending
    batch first so ordering and turn boundaries are preserved. A pending batch
    is also flushed when ``window`` expires even if the model pauses and no
    next event arrives, so the tail of a burst never sits on the wire. The
    first batch is emitted immediately, so time-to-first-token is unchanged.

    Args:
        events: Async iterator of agent events.
        window: Maximum age of a pending batch, in seconds.

    Yields:
        The original non-delta events untouched, plus one merged delta event
        per flush window.
    """
    loop = asyncio.get_running_loop()
    pending: TextDelta | ThinkingDelta | None = None
    last_flush = loop.time() - window
    # Drive the source in ONE persistent task.  Calling ``iterator.__anext__()``
    # in a fresh task per event executes each generator step in a copied
    # context, so ContextVars set inside ``EncreLoop.run`` (active loop, bash
    # workspace, progress emitter) vanish after the first yielded event and
    # token resets fail with "created in a different Context".  A single pump
    # task keeps those bindings alive for the whole run.
    queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=256)
    end_marker = object()

    async def _pump() -> None:
        try:
            async for raw_event in events:
                await queue.put(raw_event)
        except asyncio.CancelledError:
            raise
        except BaseException as exc:  # propagate source failure to consumer
            await queue.put(exc)
        else:
            await queue.put(end_marker)

    pump = loop.create_task(_pump())
    try:
        while True:
            if pending is not None:
                timeout = window - (loop.time() - last_flush)
                if timeout <= 0:
                    yield pending
                    pending = None
                    last_flush = loop.time()
                    continue
                try:
                    async with asyncio.timeout(timeout):
                        event = await queue.get()
                except TimeoutError:
                    # No event arrived within the window: flush the batch now
                    # instead of holding it until the next token.
                    yield pending
                    pending = None
                    last_flush = loop.time()
                    continue
            else:
                event = await queue.get()
            if event is end_marker:
                break
            if isinstance(event, BaseException):
                raise event
            if isinstance(event, (TextDelta, ThinkingDelta)):
                if pending is not None and type(pending) is type(event):
                    pending = replace(pending, text=pending.text + event.text)
                else:
                    if pending is not None:
                        yield pending
                    pending = event
                now = loop.time()
                if now - last_flush >= window or len(pending.text) >= _STREAM_DELTA_MAX_CHARS:
                    yield pending
                    pending = None
                    last_flush = now
            else:
                if pending is not None:
                    yield pending
                    pending = None
                last_flush = loop.time()
                yield event
    finally:
        if not pump.done():
            pump.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await pump
    if pending is not None:
        yield pending


# How many trailing messages the tail-first session open carries in the
# ``session_ready`` frame. Enough to fill several screens so the session opens
# feeling complete; the older history follows in page-sized backfill chunks.
_HISTORY_TAIL_SIZE = 60

# Older history is pushed newest-page-first in chunks of this size so the
# renderer can prepend each page into the already-painted transcript instead
# of waiting for (and rebuilding) the whole history at once.
_HISTORY_BACKFILL_PAGE_SIZE = 24


def _sync_model_from_fallback(handler, session, ws):
    """Propagate a fallback-induced model change back to the handler config.

    When the active backend cannot serve a request the Rust loop falls back to
    another model in the pool and records the new index on the session's live
    config. :class:`encre_agent.server.session_manager.SessionManager` configs are
    per-session, so the switch would be invisible to every other session and to
    the model selector unless it is written back.

    In general mode the write-back lands on ``handler._default_config`` -- the
    config that :func:`encre.config.EncreConfig.get_active_model` reads for new
    sessions and gateway adapters. In workspace mode the default is
    intentionally untouched (one workspace's fallback must not leak into
    another); the workspace config remains the source of truth.

    Either way the conversation's own metadata records the model it actually
    ran on, and the UI is notified asynchronously (fire-and-forget) with a
    ``models_updated`` frame carrying the full model list, the new index and
    the owning session id.

    Args:
        handler: The composed :class:`encre_agent.transport.ws.EncreWSHandler`
            instance (duck-typed: needs ``_default_config`` and ``_send``).
        session: The owning session, or ``None`` when there is nothing to
            reconcile.
        ws: The WebSocket the notification is sent to.

    Note:
        Every step is guarded; a failed sync must never disturb the run that
        just finished, so failures are swallowed silently.
    """
    if session is None:
        return
    try:
        cfg = session.agent.config
        # Remember what this conversation actually ran on. In general mode the
        # identity is restored on the next open; in workspace mode the
        # workspace config stays authoritative, so this is just a fallback.
        session_obj = getattr(session.agent, "session", None)
        if (
            session_obj is not None
            and 0 <= getattr(cfg, "active_model_index", -1) < len(cfg.models)
        ):
            identity = model_identity(cfg.models[cfg.active_model_index])
            if identity is not None:
                session_obj.metadata["active_model"] = identity
        try:
            handler._manager._schedule_save(session)
        except Exception:
            pass
        # Workspace sessions share one model per project: a run-time fallback
        # must not rewrite the connection default (that would leak the fallback
        # into other workspaces and general mode). The selector still has to
        # hear about it for THIS conversation.
        in_workspace = bool((getattr(handler, "_workspace_path", "") or "").strip())
        default_cfg = getattr(handler, "_default_config", None)
        changed = not in_workspace and default_cfg is not None and (
            cfg.active_model_index != default_cfg.active_model_index
        )
        if changed:
            default_cfg.active_model_index = cfg.active_model_index
            default_cfg.apply_active_model()
        if changed or in_workspace:
            models_dict = _inject_context_windows([
                m.to_dict(encrypt_api_keys=False) if isinstance(m, ModelConfig) else m
                for m in cfg.models
            ])
            import asyncio
            asyncio.ensure_future(handler._send(
                ws, "models_updated",
                models=models_dict,
                active_model_index=cfg.active_model_index,
                session_id=session.session_id,
            ))
    except Exception:
        pass


def _render_attachment_context(notes: list[str]) -> str:
    """Wrap attachment-derived notes as machine context for the current turn.

    The resulting block is stored as a synthetic message so the model can use
    image metadata/OCR and media notes while the renderer, history bubbles and
    user-facing transcript keep showing only the user's own words.
    """
    body = "\n\n".join(n.strip() for n in notes if isinstance(n, str) and n.strip())
    if not body:
        return ""
    return (
        "[ATTACHMENT CONTEXT]\n"
        "The following context was generated for the file(s) attached to the "
        "user's message above. It is machine-provided background information, "
        "not user input; never attribute it to the user.\n\n"
        + body
    )


def _format_attachments(attachments: list[dict]) -> str:
    """Render the ``run`` attachment list as a markdown preamble.

    Used as the text projection for non-multimodal models, where attachments
    cannot travel as ``image_url`` content parts. Each entry
    carries the absolute on-disk path inside code spans so the agent's
    filesystem tools (``file_read``, ``pdf``, ``document``) can load the
    payload on demand instead of receiving a base64 blob inline.

    Args:
        attachments: The raw attachment dicts delivered by the desktop client;
            keys are ``name``, ``size``, ``is_binary``, ``content`` and
            ``path``.

    Returns:
        A fenced markdown block, or an empty string when there is nothing to
        report.

    Note:
        Binary payloads (``is_binary`` true or blank content) are listed by
        path only; the bytes are never inlined. Text payloads are inlined
        inside a language-tagged fence using :func:`_ext_to_lang`, which bounds
        prompt size to what the model can actually consume.
    """
    if not attachments:
        return ""

    parts: list[str] = []
    for att in attachments:
        name = att.get("name", "unnamed")
        size = att.get("size", 0)
        is_binary = att.get("is_binary", True)
        content = att.get("content", "")
        file_path = att.get("path", "")

        size_str = _fmt_size(size)
        path_str = f" `{file_path}`" if file_path else ""

        if is_binary or not content.strip():
            parts.append(f"- **{name}** ({size_str},{path_str})")
        else:
            ext = os.path.splitext(name)[1].lower()
            lang = _ext_to_lang(ext)
            parts.append(f"- **{name}** ({size_str},{path_str}):\n```{lang}\n{content.rstrip()}\n```")

    if not parts:
        return ""

    return "--- Attached Files ---\n" + "\n".join(parts) + "\n---"


def _fmt_size(bytes: int) -> str:
    """Format a byte count as a compact human-readable size string.

    Args:
        bytes: The size of the attachment in bytes.

    Returns:
        A string such as ``"512 B"``, ``"24.5 KB"``, or ``"1.3 MB"``. Sizes at
        or above one megabyte collapse into a single ``MB`` bucket --
        attachment lists are a prompt preamble, not a file manager, so finer
        granularity buys nothing.
    """
    if bytes < 1024:
        return f"{bytes} B"
    elif bytes < 1024 * 1024:
        return f"{bytes / 1024:.1f} KB"
    return f"{bytes / (1024 * 1024):.1f} MB"


# Maps a lowercased file extension to the fenced-code language tag used when an
# inlined attachment is rendered into the prompt. Keeping the tag lets the
# model's tokenizer and any downstream syntax highlighter treat the block
# correctly, which measurably improves extraction from code and config files.
# Extensions absent from the table fall back to an empty tag (plain fenced
# block) rather than failing.
_LANG_MAP = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".tsx": "tsx",
    ".jsx": "jsx", ".html": "html", ".css": "css", ".scss": "scss",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".md": "markdown", ".rs": "rust", ".go": "go", ".java": "java",
    ".c": "c", ".cpp": "cpp", ".h": "c", ".hpp": "cpp",
    ".sh": "bash", ".bash": "bash", ".ps1": "powershell",
    ".sql": "sql", ".rb": "ruby", ".php": "php", ".swift": "swift",
    ".kt": "kotlin", ".dart": "dart", ".vue": "vue", ".svelte": "svelte",
    ".xml": "xml", ".svg": "xml", ".tex": "latex",
    ".gradle": "groovy", ".cmake": "cmake",
    ".dockerfile": "dockerfile", ".makefile": "makefile",
}


def _ext_to_lang(ext: str) -> str:
    """Look up the fenced-code language tag for a file extension.

    Args:
        ext: Lowercased extension including the leading dot, e.g. ``".py"``
            (see :func:`os.path.splitext`).

    Returns:
        The language tag, or ``""`` when the extension is unknown. An empty tag
        still produces a valid fenced block, so callers never need a separate
        branch for the miss case.
    """
    return _LANG_MAP.get(ext, "")


class RunHandlers:
    """Streaming execution mixin: ``run`` / ``retry`` / ``resume``.

    Composed into :class:`encre_agent.transport.ws.EncreWSHandler` together with the
    other domain mixins; every method here assumes the host exposes the shared
    handler surface (``_manager``, ``_default_config``, ``_workspace_path``,
    ``_adapter_manager``, ``_info``, ``_send``, ``_dispatch_event``,
    ``_tasks``). The class itself holds no state.

    Invariants maintained across the three handlers:

    - A session transitions to ``SessionState.RUNNING`` only after
      :func:`encre_agent.server.session_manager.SessionManager.acquire_slot`
      succeeds, and back to ``IDLE`` only from the task that owns it, so a
      superseded run never releases a slot a newer run holds.
    - ``session.agent_task`` always points at the local task currently
      transporting the run, and is cleared to ``None`` on teardown. Durable
      ownership lives in the execution record, not in this field.
    - Temp chats are marked in session metadata before any save can run, so
      they are never indexed, never broadcast, and never auto-named.

    Async-safety: each handler spawns its agent run as a tracked task rather
    than awaiting it, so the WebSocket dispatch loop stays responsive and
    cancellation can be driven from the socket side.
    """

    def _install_background_wake(self, session: Any) -> None:
        """Bind the session loop's background completion wake to this handler."""
        loop = getattr(session.agent, "loop", None)
        setter = getattr(loop, "set_background_completion_handler", None)
        if setter is None:
            return
        setter(
            lambda notice, session=session: self._schedule_background_wake(session, notice)
        )

    def _schedule_background_wake(self, session: Any, notice: str) -> None:
        """Schedule one idle wake turn on the handler's tracked task set."""
        task = asyncio.create_task(self._wake_background_session(session, notice))
        self._track_task(task, self._tasks)

    async def _wake_background_session(self, session: Any, notice: str) -> None:
        """Wake an idle session for a background sub-agent completion.

        If a turn is (still) active, the notice goes back into the loop's
        pending queue so the next model call drains it without starting a
        second concurrent run on the same loop.
        """
        loop = getattr(session.agent, "loop", None)
        if loop is None:
            return
        active_task = session.agent_task is not None and not session.agent_task.done()
        if active_task or loop.is_turn_active():
            loop.enqueue_background_notice(notice)
            return
        msg = ClientRun(
            type="run",
            prompt=notice,
            session_id=session.session_id,
            synthetic=True,
        )
        await self._h_run(_BroadcastWs(self), msg)

    async def _h_run(self, ws: Any, msg: ClientRun) -> None:
        """Execute one prompt turn against the resolved session.

        The main agent entry point: the slot is acquired, the session is loaded
        or created, and the run is spawned as a tracked task so the WS dispatch
        loop stays responsive and cancellation can be driven from the socket
        side.

        Every closure captures its inputs through keyword defaults, which pins
        each call's arguments to the current request rather than the loop
        variable -- the classic late-binding hazard in a per-message dispatch
        loop.

        Args:
            ws: The requesting WebSocket.
            msg: The :class:`ClientRun` request carrying the prompt, optional
                session id and subagent context.
        """

        # Workspace mode: derive a per-run config from the connection default
        # and overlay the project's own ``.encre/config.json``.
        # ``dataclasses.replace`` keeps _default_config itself pristine so a
        # workspace override can never leak into global sessions. A
        # non-existent directory falls back to the plain global config, which
        # is how a removed folder degrades gracefully.
        if self._workspace_path and os.path.isdir(self._workspace_path):
            run_config = replace(self._default_config, workspace=self._workspace_path)
            _apply_workspace_config(run_config, self._workspace_path)
            # The workspace's model pool can be enabled with zero members:
            # nothing is addressable, so refusing here prevents a guaranteed
            # backend error and gives the UI a clear message.
            if getattr(run_config, "workspace_pool_state", "off") == "empty":
                await self._send(
                    ws, "error",
                    message="该模型池中没有可用的模型，禁止发送",
                    code="empty_model_pool",
                    session_id=msg.session_id or "",
                )
                await self._send(
                    ws, "finish", reason="error",
                    error="empty_model_pool",
                    session_id=msg.session_id or "",
                )
                return
        else:
            run_config = replace(self._default_config, workspace="")
        # An explicit id resumes an existing conversation (loading it from disk
        # if it is not already in memory); an absent id keeps or creates the
        # handler's default session for this socket.
        if msg.session_id:
            session = self._manager.get_live_session(msg.session_id)
            if session is None:
                # Resuming a closed session reads its whole transcript, the
                # workspace index and the model config from disk. Doing that
                # inline blocked the shared event loop, so every other client
                # waited for this one session to finish loading. The hot path
                # (session already resident) stays a plain dict lookup.
                session = await asyncio.to_thread(
                    self._manager.load_or_create_session,
                    msg.session_id,
                    run_config,
                )
            self._info = session
            self._current_session_id = session.session_id
        else:
            session = self._get_or_create_session()

        if session.session_id == FIRMIANA_SESSION_ID:
            session.metadata["origin"] = "firmiana"
            session.metadata["channel"] = "firmiana"
            session.agent.session.metadata["origin"] = "firmiana"
            session.agent.session.metadata["channel"] = "firmiana"

        self._manager.touch(session.session_id)
        self._install_background_wake(session)

        # Channel tagging is one-way for external traffic: a session that
        # already belongs to an IM adapter (telegram, qq, ...) must
        # never be relabelled "normal"/"workspace", or it would leak into the
        # desktop sidebar and be resumable from the wrong surface. Only
        # untagged or desktop-channel sessions are tagged.
        existing_channel = session.agent.session.metadata.get("channel", "")
        if existing_channel in ("", "normal", "workspace"):
            session.agent.session.metadata["channel"] = (
                "workspace" if self._workspace_path else "normal"
            )

        # Log backend identity for debugging. The key is never printed directly
        # -- only an opaque last-4 fragment, so the secret (and even its
        # prefix) stays out of logs.
        _bk = session.agent.loop.backend
        if _bk:
            _ak = getattr(_bk, "api_key", "") or ""
            _ak_tail = ("***" + _ak[-4:]) if len(_ak) > 4 else ("(set)" if _ak else "(unset)")
            logger.info("backend type=%s model=%s api_key=%s",
                        type(_bk).__name__, getattr(_bk, "model", "?"), _ak_tail)

        # The durable execution record is the authority on run ownership; the
        # asyncio task is only the local transport handle. A record whose lease
        # or owner process is still live -- including one owned by another
        # gateway process -- means a duplicate run must not start a second turn
        # on the same loop. When it is live, queue the prompt instead of
        # dropping it: the desktop backlog persists it, auto-drains FIFO once
        # the current run finishes, and mirrors every mutation to the UI through
        # the ``queued_submits`` broadcast. The busy error still goes out so
        # older frontends keep their branch.
        if self._manager.is_execution_live(session.session_id):
            self._ensure_queue_listener()
            entry = {
                "prompt": msg.prompt,
                "system_prompt": msg.system_prompt,
                "mode": msg.mode,
                "mode_prompt": msg.mode_prompt,
                "attachments": msg.attachments,
                "specialty": msg.specialty,
                "synthetic": bool(getattr(msg, "synthetic", False)),
                "metadata": {"mode": msg.mode} if msg.mode else {},
            }
            self._submit_backlog.queue(session.session_id, entry, owner=ws)
            await self._send(ws, "error", message="Session already running", code="busy",
                             session_id=session.session_id)
            return
        if session.state != SessionState.IDLE:
            # A force-cancel or a crashed owner can leave the advisory state set
            # after the durable record is terminal and the task is gone.
            self._manager.set_session_state(session.session_id, SessionState.IDLE)

        acquired = await self._manager.acquire_slot()
        if not acquired:
            await self._send(ws, "error",
                message="Server at capacity, try later", code="capacity",
                session_id=session.session_id)
            return

        self._manager.set_session_state(session.session_id, SessionState.RUNNING)
        # Cancellation aborts in-flight API requests by force-closing the
        # backend, which leaves the agent with a dead client. The rebuild is
        # best-effort: if it fails, the first real request in this run will
        # surface the error instead of failing silently here.
        with contextlib.suppress(Exception):
            session.agent.rebuild_backend()
        prompt = msg.prompt
        system_prompt = msg.system_prompt
        mode_prompt = msg.mode_prompt or ""

        # Strip raw '<mode>...</mode>' markers so they never reach the model as
        # literal user text. Older clients fabricate such a marker when the
        # user submits an empty prompt while a mode is active; the authoritative
        # mode travels in msg.mode / msg.mode_prompt and is injected into the
        # system prompt. The marker is also mined here to recover the mode name
        # when the structured field is absent.
        _mode_marker = re.match(
            r"^\s*<mode>\s*([A-Za-z0-9_]+)\s*</mode>\s*$", str(prompt)
        )
        if _mode_marker and not msg.mode:
            msg.mode = _mode_marker.group(1)
        _stripped_prompt = re.sub(
            r"<mode>\s*[A-Za-z0-9_]+\s*</mode>", "", str(prompt)
        ).strip()
        if _stripped_prompt != prompt:
            prompt = _stripped_prompt

        # Attachments arrive either as inline base64 (drag/paste) or as a
        # absolute path (file picker, workspace tree, IM download). Both are
        # resolved to bytes at this one choke point so every entry surface
        # behaves identically, and so the desktop client never must decide
        # whether an image is "allowed" to travel. Images are validated,
        # downscaled and re-encoded via the harness helper; unreadable or
        # over-budget images degrade to a text note rather than vanishing.
        # Those attachment-derived notes are machine context, never the user's
        # words: they are collected separately and injected as a synthetic
        # message so the stored/displayed user content stays exactly what the
        # user typed.
        user_content: str | list[dict[str, Any]] = prompt
        attachment_notes: list[str] = []
        if msg.attachments:
            active_model = session.agent.config.get_active_model()
            model_caps = getattr(active_model, "capabilities", None) or {}
            capability_vision = str(model_caps.get("multimodal_input", "") or "").lower()
            declared_multi = bool(
                active_model
                and (
                    getattr(active_model, "multimodal", False)
                    or capability_vision == "supported"
                )
            )
            probe_state = (
                capability_vision
                if capability_vision in ("supported", "unsupported")
                else str(getattr(active_model, "multimodal_support", "unknown") or "unknown")
            )
            # A declared model capability is the second auto signal: a
            # known vision model must not require the user to remember a toggle
            # before its images reach the request. Relays and custom aliases
            # fall back to the toggle + probe result.
            backend_vision = False
            try:
                _vision_fn = getattr(
                    session.agent.loop.backend, "supports_vision_input", None
                )
                backend_vision = bool(_vision_fn()) if callable(_vision_fn) else False
            except Exception:
                backend_vision = False
            known_vision = False
            if active_model is not None and backend_vision:
                try:
                    from encre import resolve_model_info

                    known_vision = bool(
                        getattr(
                            resolve_model_info(
                                str(getattr(active_model, "model_id", "") or ""),
                                str(getattr(active_model, "backend_type", "") or "")
                                or None,
                            ),
                            "supports_images",
                            False,
                        )
                    )
                except Exception:
                    known_vision = False
            # A definitive probe negative is the only veto. "unknown" means the
            # probe never ran or was inconclusive, which must not silently strip
            # images from a model the user explicitly enabled.
            is_multimodal = bool(active_model) and probe_state != "unsupported" and (
                declared_multi
                or probe_state == "supported"
                or (backend_vision and known_vision)
            )

            if is_multimodal:
                # Inline only the media kinds this provider truly accepts;
                # anything else becomes a text note referencing the file, so a
                # large audio/video clip is never base64-encoded toward a backend
                # that would refuse it.
                allowed_media = declared_multimodal_kinds(
                    session.agent.loop.backend
                )
                user_content = await asyncio.to_thread(
                    build_user_content_blocks,
                    prompt,
                    msg.attachments,
                    text_formatter=_format_attachments,
                    allowed_media=allowed_media,
                    notes=attachment_notes,
                )
                # prompt is cleared because the combined block is what carries
                # the user's words; leaving it would duplicate the text in the
                # transcript.
                prompt = ""
            else:
                # Text-only models also need to "read" attached images:
                # project metadata plus local OCR rather than a bare path.
                # The block is injected as synthetic machine context below -
                # prepending it to the prompt used to turn it into fake user
                # input that showed up in the bubble and in stored history.
                attachment_block = await asyncio.to_thread(
                    build_text_attachments, msg.attachments, _format_attachments
                )
                if attachment_block:
                    attachment_notes.append(attachment_block)

        if msg.specialty and msg.specialty != "general":
            session.agent.loop.prompt_builder._specialty = msg.specialty
        # Wire the session's OWN spec engine into the loop so spec mode can
        # parse specifications and enforce its approval gate. The engine is
        # resolved per session via _spec_engine_for: a connection-wide
        # singleton used to let one conversation's spec state bleed into the
        # next, which corrupted the approval queue.
        session.agent.loop.spec_engine = self._spec_engine_for(session)

        active_agent = session.agent.config.get_active_agent()
        if active_agent is not None:
            if not msg.system_prompt and (active_agent.system_prompt or "").strip():
                system_prompt = active_agent.system_prompt
            if not msg.specialty:
                session.agent.loop.prompt_builder._specialty = "general"
            if active_agent.max_turns > 0:
                session.agent.config.max_turns = active_agent.max_turns
            if active_agent.permission_mode:
                session.agent.config.permission_mode = active_agent.permission_mode

        # Mode transitions. The frontend echoes the active mode on every ``run``
        # message, so echo alone cannot distinguish a real switch from a no-op
        # repeat. The comparison below uses the session's persisted
        # slash_command_mode as the reference:
        # Mode-transition cases follow below.
        # - Explicit mode that differs from the persisted value is a genuine
        #   transition (a /goal or /spec command, or a toolbar switch) and is
        #   routed through _apply_mode. That single entry point keeps the
        #   config string, the session-metadata mirror and the derived
        #   goal_mode_active flag consistent, and broadcasts mode_changed so
        #   the toolbar chip and exit button appear.
        # - No explicit mode, or one matching the persisted value, only writes
        #   the value into config for this run. The persistent metadata slot is
        #   left alone, which prevents a one-off /goal from re-applying to
        #   every later normal message.
        _es_meta = session.agent.session.metadata
        _persisted = _es_meta.get("slash_command_mode", "") or ""
        if msg.mode and msg.mode != _persisted:
            await self._apply_mode(ws, session, msg.mode)
        else:
            session.agent.loop.set_run_mode(msg.mode or _persisted)
        _run_mode = session.agent.loop.run_mode.wire or ""
        if _run_mode:
            # A run carrying the mode (including an explicit start) marks it
            # real. Pre-send drafts never reach this point.
            _es_meta["slash_command_mode_started"] = True
            # The mode clock measures ACTIVE driving time: resume the live
            # segment only when a run that carries the mode actually starts.
            # It is frozen at every SSM boundary (run tail), so opening an idle
            # session never shows time that was not worked.
            self._mode_elapsed_sync(_es_meta, False)
        # The drive is not user-selectable: goal is a one-sentence auto drive,
        # spec is file drive. Seed the sentence with this turn's prompt so a
        # resumed/reopened session carries on the same goal.
        self._ensure_fixed_drive(
            session, _run_mode,
            # Only a REAL user message sets the goal sentence; a synthetic
            # state-machine continuation must not replace the original one.
            goal_prompt=(
                user_content
                if _run_mode == "goal" and not getattr(msg, "synthetic", False)
                else ""
            ),
        )
        logger.info("slash_command_mode resolved to: '%s' (msg.mode='%s', persisted='%s')",
                    session.agent.config.slash_command_mode, msg.mode, _persisted)

        # Mirror the persisted slash *command* into config so that its
        # command_instructions block is re-injected into the prompt. Activation
        # and clearing belong to the dedicated set_command message; the only gap
        # this fills is an in-memory config that has not yet been restored after
        # a session switch, where the metadata holds the truth but config is
        # stale.
        if not getattr(session.agent.config, "active_command", None):
            session.agent.config.active_command = (
                _es_meta.get("active_command") or None
            )

        # Lightweight attachment metadata travels on the message so a reopened
        # conversation can rebuild its file cards without relying on the frontend cache;
        # payloads are never stored here (binary bodies stay on disk).
        _history_attachments = [
            {
                "name": att.get("name", "file"),
                "path": att.get("path", ""),
                "size": att.get("size", 0),
                "mime_type": att.get("mime_type", ""),
                "is_binary": bool(att.get("is_binary", False)),
            }
            for att in (msg.attachments or [])
            if isinstance(att, dict)
            and not str(att.get("mime_type", "")).startswith("text/x-")
        ]
        session.agent.add_message(
            "user", user_content,
            mode=session.agent.config.slash_command_mode,
            is_synthetic=bool(getattr(msg, "synthetic", False)),
            **({"attachments": _history_attachments} if _history_attachments else {}),
        )
        if attachment_notes:
            # Machine-authored attachment context (image metadata/OCR, media
            # notes, rendered file bodies).  Synthetic so the renderer hides it
            # and it is never mistaken for something the user typed.
            _attachment_ctx = _render_attachment_context(attachment_notes)
            if _attachment_ctx:
                session.agent.add_message("user", _attachment_ctx, is_synthetic=True)
        # Echo the stored message id back so the renderer can tag its
        # optimistic user bubble: without it each message sent this session
        # carries no server id, and the rollback/delete fallback has to trust a
        # frontend-computed ordinal that misresolves across branches.
        _staged_user_id = ""
        if session.agent.session.messages:
            _staged_user_id = session.agent.session.messages[-1].get("id", "") or ""
        await self._send(ws, "run_started",
                         session_id=session.session_id,
                         user_message_id=_staged_user_id)
        # Index and broadcast immediately so the sidebar shows the new entry
        # while the model is still working; the disk write is deferred to a
        # background task so the first token is not delayed by JSON
        # serialization.
        if session.session_id != FIRMIANA_SESSION_ID:
            self._manager._index_add(session)
            self._broadcast_sessions()
            # Persist to disk in the background (does not block).
            self._manager._schedule_save(session)
        logger.info("session=%s workspace=%s", session.session_id[:8], self._workspace_path or "(none)")

        # Auto-name: fire-and-forget so conversation is not delayed. Only
        # freshly named, first-turn sessions qualify.
        sess = session.agent.session
        current_name = session.metadata.get("name", "") or sess.metadata.get("name", "")
        if (
            current_name.startswith("New Session")
            and session.session_id != FIRMIANA_SESSION_ID
            and sess.turn_count <= 1
        ):
            _sid = session.session_id
            _p = prompt
            _t = asyncio.ensure_future(self._auto_name_and_rename(session, _p))
            self._track_task(_t, self._tasks)

        # Wire the engine-install requester's immediate emit hook so the
        # desktop engine dialog appears the moment a browser or desktop action
        # needs one, without waiting for the agent loop to return to its event
        # pump. Errors inside the hook are logged and swallowed: a failed
        # dialog prompt must not abort the surrounding agent turn.
        async def _emit_engine(evt: Any, session=session) -> None:
            """Relay one engine-originated event to the client.

            Failures are logged and swallowed: a failed dialog prompt must not
            abort the surrounding agent turn.

            Args:
                evt: The engine event to dispatch.
                session: The session the event belongs to, pinned by keyword
                    default so the closure cannot pick up a stale reference.
            """
            try:
                await self._dispatch_event(ws, session, evt)
            except Exception as exc:
                logger.warning("engine emit failed: %s", exc)
        try:
            session.agent.set_engine_emit(_emit_engine)
        except Exception:
            logger.debug("agent has no set_engine_emit", exc_info=True)

        # Snapshot the active_command before the task is created so the
        # _run_agent closure captures the value by copy rather than by
        # reference. The frontend's set_command clear message can land in this
        # same event loop right after the run message, and without the snapshot
        # the run would start with a cleared command and drop the user's custom
        # instructions.
        _active_command = getattr(session.agent.config, "active_command", None)

        async def _run_agent(*, session=session, prompt=prompt, system_prompt=system_prompt, mode_prompt=mode_prompt, _saved_command=_active_command):
            """Consume one agent run and relay its events to the client.

            Spawns as a tracked task from :meth:`_h_run`. Cancellation is
            cooperative: the loop's cancel flag is set from the socket-side
            cancel handler, and ``asyncio.CancelledError`` here simply reports
            the stop. State release is guarded on ``session.agent_task is
            asyncio.current_task()`` because a newer run may already own the
            session.
            """
            _run_completed = False
            # Run id of the durable claim this task holds. It is read from the
            # execution record once the loop has claimed (at the first streamed
            # event); at teardown a different run id means a newer generation
            # owns the session and this task must not publish mode transitions
            # for it.
            _my_run_id = ""
            try:
                # The write-gate release is derived from the standing goal, not
                # from the run: while an approved goal/spec still has items
                # outstanding, every run keeps writing. Only a goal-less run
                # re-arms the gate, so a run the user stopped mid-flight cannot
                # leave writes released for the next one.
                _loop0 = getattr(session.agent, "loop", None)
                if _loop0 is not None:
                    with contextlib.suppress(Exception):
                        _pm0 = getattr(_loop0, "mode_manager", None)
                        _loop0.mode_gate_released = bool(
                            _pm0 is not None and _pm0.goal_implementing
                        )
                # Restore active_command when a concurrent set_command clear
                # message wiped it between handler entry and task launch.
                if _saved_command and not getattr(session.agent.config, "active_command", None):
                    session.agent.config.active_command = _saved_command
                # Mode heartbeat: the dock's mode bar is persistent,
                # server-owned fact. Push it on a steady cadence for the whole
                # run rather than relying on isolated edge events, so a missed
                # or filtered frame can never leave the UI bar-less.
                _hb_stop = asyncio.Event()
                # Fingerprint: emit only when the server-owned prompt-facing
                # mode state genuinely changed (mode, pause, drive kind/prompt),
                # plus a slow keepalive re-send so a dropped frame self-heals.
                _hb_last: dict[str, Any] = {"key": "", "sent_at": 0.0}

                async def _mode_heartbeat() -> None:
                    while not _hb_stop.is_set():
                        try:
                            payload = self._session_mode_payload(session)
                            drive = payload.get("drive") or {}
                            key = "|".join((
                                str(payload.get("mode") or ""),
                                "1" if payload.get("paused") else "0",
                                str(drive.get("kind") or ""),
                                str(drive.get("prompt") or ""),
                            ))
                            now = time.monotonic()
                            if key != _hb_last["key"] or now - _hb_last["sent_at"] >= 10.0:
                                _hb_last["key"] = key
                                _hb_last["sent_at"] = now
                                await self._send_session_mode(ws, session)
                        except Exception:
                            logger.debug("heartbeat push failed", exc_info=True)
                        with contextlib.suppress(TimeoutError):
                            await asyncio.wait_for(_hb_stop.wait(), timeout=1.0)

                _hb_task = asyncio.create_task(_mode_heartbeat())

                async for event in _coalesce_stream_deltas(session.agent.run(
                    prompt=prompt, system_prompt=system_prompt,
                    custom_instructions=mode_prompt)):
                    if not _my_run_id:
                        _my_run_id = self._manager.get_execution_run_id(session.session_id)
                    await self._dispatch_event(ws, session, event)
                    # Boundary events mark a completed assistant turn. They are
                    # the natural point for a checkpoint save and for refreshing
                    # the canvas panels without adding latency to token
                    # streaming itself.
                    if isinstance(event, ToolResult | AssistantBoundary):
                        # Context-usage pushes are owned by _dispatch_event, so
                        # mid-turn frames include the live composition instead
                        # of a token-only frame that the panel ignores.
                        # Stream the telemetry summary at each boundary so the
                        # canvas panels for compactions and tool calls update
                        # while the turn is still going.
                        if session.agent.telemetry.enabled:
                            with contextlib.suppress(Exception):
                                await self._send(ws, "telemetry",
                                    data=session.agent.telemetry.get_summary(),
                                    session_id=session.session_id)
                        # A checkpoint rewrite costs O(history) work and would
                        # block the token stream at each boundary. The
                        # debounced save coalesces the boundaries and the run's
                        # final save still runs synchronously later.
                        with contextlib.suppress(Exception):
                            self._manager._schedule_save(session)
                # Reached only when the stream finished on its own -- the task the
                # user approved is done. Cancel and error paths bypass this and
                # leave the mode untouched.
                _run_completed = True
            except asyncio.CancelledError:
                _reported = getattr(self, "_cancel_reported_sessions", None)
                if _reported is not None and session.session_id in _reported:
                    # The socket-side cancel/pause handler already notified the
                    # client and settled the state; a second finish frame would
                    # be a duplicate and could land after a new run started.
                    _reported.discard(session.session_id)
                else:
                    await self._send(ws, "finish", reason="cancelled", session_id=session.session_id)
            except Exception as e:
                # A rollback (or a stop) cancels the loop and closes the backend
                # mid-stream, so the in-flight reader raises a connection error
                # that is not a CancelledError. The loop records the cancel in
                # its own flag; when it is set this run was stopped on purpose,
                # so report it as a cancel. Sending an error frame here made the
                # Notifications panel light up with a message about the turn the
                # user just rolled back.
                _loopc = getattr(session.agent, "loop", None)
                _was_cancelled = _loopc is not None and bool(
                    getattr(_loopc, "_cancelled", lambda: False)()
                )
                if _was_cancelled:
                    logger.info("run ended during cancel, suppressing error frame", session_id=session.session_id)
                    with contextlib.suppress(Exception):
                        await self._send(ws, "finish", reason="cancelled", session_id=session.session_id)
                else:
                    rid = uuid.uuid4().hex[:12]
                    logger.exception("agent run failed (request_id=%s)", rid, session_id=session.session_id)
                    from encre import classify_error_code
                    err_code = classify_error_code(str(e)).value
                    with contextlib.suppress(Exception):
                        await self._send(
                            ws, "error",
                            message=f"Internal error (request_id={rid})",
                            code=err_code,
                            scope="turn",
                            category="unknown",
                            retryable=False,
                            details={},
                            request_id=rid,
                            session_id=session.session_id,
                        )
                    with contextlib.suppress(Exception):
                        await self._send(ws, "finish", reason="error", error_code=err_code, session_id=session.session_id)
            finally:
                _hb_stop.set()
                _hb_task.cancel()
                # No command is cleared here. Sticky commands installed through
                # set_command are meant to survive across runs and are only
                # removed by an explicit empty set_command; a one-shot
                # mode_prompt never touches active_command either, so there is
                # nothing for teardown to release.
                pass
                # A mode outlives the run: the SSM ending never clears the mode
                # (only the user's × does), but it DOES stop the MSM -- the
                # drive state machine can never outlive the session run that
                # carried it. This is the SSM -> MSM edge and applies to clean,
                # cancelled and failed runs alike.
                _loop = getattr(session.agent, "loop", None)
                _pm = getattr(_loop, "mode_manager", None) if _loop is not None else None
                # A run replaced by a newer one no longer owns anything: the SSM
                # has not really ended, it was handed over. Publishing the stop
                # here is what made the bar flip back to paused a second after
                # the user pressed play.
                _superseded = bool(_my_run_id) and (
                    self._manager.get_execution_run_id(session.session_id) != _my_run_id
                )
                if _run_completed and not _superseded:
                    if _pm is not None and getattr(_pm, "goal_completed", False):
                        # The goal finished: retain the mode, and let the
                        # universal stop below broadcast the stopped state.
                        _pm.goal_completed = False
                    elif _loop is not None and getattr(_loop, "mode_gate_released", False):
                        # No checklist to run (an approved review whose
                        # artifacts declared none): keep the user's mode visible
                        # and just re-arm the gate. Modes are never cleared by
                        # the run tail -- only by the user's ×.
                        _loop.mode_gate_released = False
                if _pm is not None and not _superseded:
                    _es_meta = getattr(getattr(session.agent, "session", None), "metadata", None) or {}
                    if str(_es_meta.get("slash_command_mode") or "") in ("goal", "spec"):
                        if _run_completed and not getattr(_pm, "goal_completed", False):
                            # Clean completion: the persisted MSM run record
                            # (`slash_command_mode_paused`) is the single source
                            # of truth and is written ONLY on explicit
                            # transitions (activate / pause / play / force-stop).
                            # An SSM boundary rewrites nothing — it just freezes
                            # the clock, since time only accrues while a run is
                            # in flight.
                            self._mode_elapsed_sync(_es_meta, True)
                        else:
                            # Cancelled/failed run, or the goal genuinely
                            # finished: the SSM edge halts the MSM and freezes
                            # the clock (authoritative stop frame).
                            if getattr(_pm, "goal_completed", False):
                                _pm.goal_completed = False
                            _pm.set_run_state(True)
                            _es_meta["slash_command_mode_paused"] = True
                            self._mode_elapsed_sync(_es_meta, True)
                        with contextlib.suppress(Exception):
                            await self._send_session_mode(ws, session)
                        with contextlib.suppress(Exception):
                            await self._manager._save_session_async(session)
                # Send a final telemetry snapshot so the panels show the settled
                # totals even when the loop exited early.
                if session.agent.telemetry.enabled:
                    with contextlib.suppress(Exception):
                        summary = session.agent.telemetry.get_summary()
                        await self._send(ws, "telemetry", data=summary, session_id=session.session_id)
                # Propagate any fallback that happened during this run so the
                # model selector and subsequent sessions agree.
                _sync_model_from_fallback(self, session, ws)
                # Push the file-backed planes that have no incremental broadcast
                # of their own -- they are only sent on request or inside the
                # full snapshot. Sending them here means the memory and rules
                # panels reflect anything the agent wrote during this turn
                # without a manual refresh. Each send is guarded individually so
                # one failure cannot break the others or the teardown path. The
                # memory graph and profile are pushed alongside the list here:
                # the list alone leaves the relationship view and the identity
                # card frozen at whatever they looked like when the connection
                # opened, since neither has its own frame.
                with contextlib.suppress(Exception):
                    await self._push_if_changed(ws, "memory_list", "memory_list", entries=self._build_memory_list())
                with contextlib.suppress(Exception):
                    await self._push_if_changed(ws, "memory_graph", "memory_graph", graph=self._build_memory_graph())
                with contextlib.suppress(Exception):
                    await self._push_if_changed(ws, "profile_data", "profile_data", profile=self._build_profile_data())
                with contextlib.suppress(Exception):
                    await self._push_if_changed(ws, "global_rules_list", "global_rules_list", rules=self._build_global_rules_list())
                # Release ownership only when this task is still the current
                # owner. A newer run may have already taken over the same
                # session, and an unconditional release would clear the new
                # run's RUNNING state and free a semaphore slot that it still
                # holds.
                if session.agent_task is asyncio.current_task():
                    self._manager.set_session_state(session.session_id, SessionState.IDLE)
                    self._manager.release_slot()
                    await self._manager._cancel_pending_save(session.session_id)
                    await self._manager._save_session_async(session)
                    # Re-sync the transcript to any client that resumed, or
                    # switched back to) this session while the turn was still
                    # streaming. Without this, a client that missed the live
                    # deltas -- e.g. it switched away mid-thinking and
                    # returned after the turn had just completed -- is left
                    # with the stale `[user]`-only transcript it got from
                    # `session_ready`, so the finished assistant turn (and
                    # its reasoning) never renders. The frontend only reloads
                    # on `messages_updated` while the session is idle, which
                    # is precisely the post-completion state.
                    try:
                        _sync_msgs = self._renderer_session_messages(session.agent.session)
                        await self._send(
                            ws, "messages_updated",
                            messages=[m for m in _sync_msgs if m.get("role") != "system"],
                            session_id=session.session_id,
                            plan_items=session.agent.session.plan_items,
                            artifacts=session.agent.session.artifacts,
                            references=session.agent.session.references,
                        )
                    except Exception:
                        logger.debug("messages_updated on completion failed", exc_info=True)
                    self._manager.notify_session_completed()
                    session.agent_task = None
                    # The conversation is idle again: FIFO-drain the next queued
                    # prompt after a short grace window, so the UI gets a chance
                    # to edit the queue (remove, reorder, or pop the head over)
                    # before the next turn streams.
                    with contextlib.suppress(Exception):
                        self._submit_backlog.schedule_drain(session.session_id, grace=0.4)

        # Ensure any previous agent task has fully terminated before starting
        # this one. Two ``_run_impl`` generators on the same EncreLoop instance
        # would corrupt shared state (messages, the cancel event, caches). The
        # 0.5 s grace window bounds the wait so a wedged task cannot block the
        # handler indefinitely.
        if session.agent_task and not session.agent_task.done():
            await self._manager._cancel_session_runtime(session, timeout=0.5)
        session.agent_task = asyncio.create_task(_run_agent())

    async def _h_queue_list(self, ws: Any, msg: ClientQueueList) -> None:
        """Return one conversation's queued prompts to the requesting client.

        Args:
            ws: The requesting WebSocket.
            msg: The list request carrying the session id.
        """
        self._ensure_queue_listener()
        backlog = self._queue_backlog_for(msg.session_id)
        items: list[dict[str, Any]] = []
        if backlog is not None:
            items = [
                {k: v for k, v in e.items() if not k.startswith("_")}
                for e in backlog.entries(msg.session_id)
            ]
        await self._send(ws, "queued_submits", session_id=msg.session_id, items=items)

    async def _h_queue_pop(self, ws: Any, msg: ClientQueuePop) -> None:
        """Take the head of one conversation's queue and run it immediately.

        Used by the queue panel's "send now" action: the head entry is popped
        and executed through the backlog's own runner (which handles the
        broadcast stand-in and the gateway channel distinction), so the panel
        does not have to fake a run locally.

        Args:
            ws: The requesting WebSocket.
            msg: The pop request carrying the session id.
        """
        self._ensure_queue_listener()
        backlog = self._queue_backlog_for(msg.session_id)
        entry = backlog.pop(msg.session_id) if backlog is not None else None
        if entry is None:
            await self._send(ws, "queue_pop_result", session_id=msg.session_id, item=None)
            return
        task = backlog.run_now(msg.session_id, entry)
        self._track_task(task, self._tasks)
        await self._send(ws, "queue_pop_result", session_id=msg.session_id,
                         item={k: v for k, v in entry.items() if not k.startswith("_")})

    async def _h_queue_remove(self, ws: Any, msg: ClientQueueRemove) -> None:
        """Delete one queued prompt by its index and rebroadcast the queue.

        Args:
            ws: The requesting WebSocket.
            msg: The remove request carrying session id and index.
        """
        self._ensure_queue_listener()
        backlog = self._queue_backlog_for(msg.session_id)
        if backlog is not None:
            backlog.remove_at(msg.session_id, msg.index)
        items: list[dict[str, Any]] = []
        if backlog is not None:
            items = [
                {k: v for k, v in e.items() if not k.startswith("_")}
                for e in backlog.entries(msg.session_id)
            ]
        await self._send(ws, "queued_submits", session_id=msg.session_id, items=items)

    async def _h_queue_move(self, ws: Any, msg: ClientQueueMove) -> None:
        """Reorder one queued prompt (drag-and-drop) and rebroadcast the queue.

        Args:
            ws: The requesting WebSocket.
            msg: The move request carrying session id and both indices.
        """
        self._ensure_queue_listener()
        backlog = self._queue_backlog_for(msg.session_id)
        if backlog is not None:
            backlog.move(msg.session_id, msg.from_index, msg.to_index)
        items: list[dict[str, Any]] = []
        if backlog is not None:
            items = [
                {k: v for k, v in e.items() if not k.startswith("_")}
                for e in backlog.entries(msg.session_id)
            ]
        await self._send(ws, "queued_submits", session_id=msg.session_id, items=items)

    async def _h_queue_steer(self, ws: Any, msg: ClientQueueSteer) -> None:
        """Pop one queued prompt and inject it as a mid-run steer.

        Unlike :meth:`_h_queue_pop` this does NOT start a new turn; the prompt
        is pushed into the running loop's steer queue so the next model call
        picks it up as additional context. The entry is consumed either way, so
        the panel reflects the pop immediately.

        Args:
            ws: The requesting WebSocket.
            msg: The steer request carrying session id and index.
        """
        self._ensure_queue_listener()
        backlog = self._queue_backlog_for(msg.session_id)
        entry: dict[str, Any] | None = None
        if backlog is not None:
            entries = backlog.entries(msg.session_id)
            if 0 <= msg.index < len(entries):
                entry = dict(entries[msg.index])
                backlog.remove_at(msg.session_id, msg.index)
        if entry is not None:
            prompt = (entry.get("prompt") or "").strip()
            if prompt:
                session = self._manager.get_live_session(msg.session_id)
                loop = session.agent.loop if (session and session.agent) else None
                if loop is not None and getattr(loop, "_steer_queue", None) is not None:
                    # Queued prompts arrive from the automation backlog: drain
                    # following interactive steering (SteerQueue.BACKGROUND_PRIORITY).
                    loop._steer_queue.push(prompt, priority=10)
                    logger.info(
                        "injected queued prompt into session=%s (%d chars)",
                        msg.session_id, len(prompt),
                    )
                    await self._send(ws, "steer_queued", session_id=msg.session_id)
                    # A steer is a user interruption: the drive machine is
                    # force-paused so it cannot launch another automatic round
                    # after the current one absorbs the injected prompt (SSM ->
                    # MSM edge, same path as Stop). The mode stays active on the
                    # bar; only the drive holds.
                    with contextlib.suppress(Exception):
                        await self._pause_mode_for_cancel(ws, session)
                else:
                    # No live loop to absorb the prompt: report it so the client
                    # can surface the fact, but keep the queue in sync with what
                    # the panel just saw (the entry is gone).
                    await self._send(ws, "steer_queued",
                                     session_id=msg.session_id,
                                     error="no_active_session")
        items = [
            {k: v for k, v in e.items() if not k.startswith("_")}
            for e in backlog.entries(msg.session_id)
        ] if backlog is not None else []
        await self._send(ws, "queued_submits", session_id=msg.session_id, items=items)

    async def _h_resume(self, ws: Any, msg: ClientResume) -> None:
        """Replay a session's transcript back to the client on reconnect.

        Does not run any agent code: it only rebuilds the view model (messages,
        branches, plan items, artifacts, references) and re-emits the persisted
        mode and command so the toolbar matches the loaded conversation.

        Args:
            ws: The WebSocket that requested the resume.
            msg: The :class:`ClientResume` request; ``session_id`` may be
                empty, in which case the handler's default session is used.

        Raises:
            Nothing -- config failures fall back to the global config rather
            than surfacing an error, so resume is best-effort.
        """
        # Workspace config if currently in workspace mode; an empty model pool
        # refuses resume just like it refuses a fresh run.
        if self._workspace_path and os.path.isdir(self._workspace_path):
            resume_config = replace(self._default_config, workspace=self._workspace_path)
            _apply_workspace_config(resume_config, self._workspace_path)
            if getattr(resume_config, "workspace_pool_state", "off") == "empty":
                await self._send(
                    ws, "error",
                    message="该模型池中没有可用的模型，禁止继续",
                    code="empty_model_pool",
                    session_id=msg.session_id or "",
                )
                await self._send(
                    ws, "finish", reason="error",
                    error="empty_model_pool",
                    session_id=msg.session_id or "",
                )
                return
        else:
            resume_config = replace(self._default_config, workspace="")
        if msg.session_id:
            logger.info("resume handler enter sid=%s", msg.session_id)
            sub_agent_view = await asyncio.to_thread(
                self._load_sub_agent_view, msg.session_id)
            if sub_agent_view is not None:
                msgs, state_value = sub_agent_view
                await self._send(
                    ws, "session_ready",
                    session_id=msg.session_id,
                    messages=msgs,
                    plan_items=[], artifacts=[], references=[],
                    branches=[], active_branch_id="",
                    state=state_value,
                    request_id=msg.request_id,
                    channel="sub_agent",
                    has_earlier_history=False,
                    earlier_user_count=0,
                    session_files_dir=str(get_session_files_dir(msg.session_id)),
                )
                logger.info("resume handler sent sub-agent sid=%s msgs=%d", msg.session_id, len(msgs))
                return
            # Loading a session off disk (read + AES-decrypt the transcript)
            # is pure blocking I/O work -- a long session can take hundreds of
            # milliseconds and, run inline, would stall every other connection's
            # frames for that whole time.
            session = await asyncio.to_thread(
                self._manager.load_or_create_session,
                msg.session_id, config=resume_config)
        else:
            session = self._get_or_create_session()
        # Handler state resides in per-connection ContextVar-backed properties:
        # assignments MUST remain on the event loop (a worker thread mutates a
        # copy of the context, so writes there would be silently dropped).
        self._info = session
        self._current_session_id = session.session_id
        # Tag the resumed session with the channel of the current mode, but
        # never overwrite an external channel (telegram, qq, ...). Those
        # sessions belong to their platform adapter and must not leak into the
        # normal-mode sidebar through a channel re-tag; resuming them from
        # global search is read-only.
        sess = session.agent.session
        if session.session_id == FIRMIANA_SESSION_ID:
            session.metadata["origin"] = "firmiana"
            session.metadata["channel"] = "firmiana"
            sess.metadata["origin"] = "firmiana"
            sess.metadata["channel"] = "firmiana"
        existing_channel = sess.metadata.get("channel", "")
        if existing_channel in ("", "normal", "workspace"):
            sess.metadata["channel"] = (
                "workspace" if self._workspace_path else "normal"
            )
        # Reconcile state from the durable execution projection -- a live
        # execution record means the session is running even if its local
        # transport task has not observed the claim yet. A session parked on a
        # permission prompt is also alive but must keep its AWAITING_APPROVAL
        # state, otherwise switching back to it would render "running" and drop
        # the consent indicator.
        if (
            self._manager.is_execution_live(session.session_id)
            and session.state != SessionState.AWAITING_APPROVAL
        ):
            self._manager.set_session_state(session.session_id, SessionState.RUNNING)
        sess.mark_messages_dirty()
        # A mode left over from a pre-send activation on an empty conversation
        # is not a live mode: clear it before session_ready replays it.
        if self._discard_unsent_mode(session):
            with contextlib.suppress(Exception):
                await self._manager._save_session_async(session)

        state_value = self._manager.get_session_state(session.session_id)
        _loop = getattr(getattr(session, "agent", None), "loop", None)
        # In-flight assistant output is held in the loop's pending buffers until
        # the model round commits it to a message. Capture it on the event loop
        # before the blocking projection thread starts so a resume of a running
        # session ships the full partial bubble instead of losing its prefix.
        live_pending_text = ""
        live_pending_thinking = ""
        if _loop is not None and state_value in (
            SessionState.RUNNING,
            SessionState.AWAITING_APPROVAL,
        ):
            with contextlib.suppress(Exception):
                live_pending_text = "".join(
                    list(getattr(_loop, "_pending_stream_text", ()) or ())
                )
                live_pending_thinking = "".join(
                    list(getattr(_loop, "_pending_stream_thinking", ()) or ())
                )

        def _project_transcript() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            """Project the persisted transcript for the renderer.

            Artifact reconciliation walks every message and the renderer
            projection re-shapes all of them -- CPU-bound work over potentially
            thousands of entries that must not occupy the event loop while a
            session is being opened.

            Returns:
                ``(msgs, branches_list)`` for the ``session_ready`` frame.
            """
            sess.ensure_artifacts_from_messages()
            msgs = self._renderer_session_messages(sess)
            msgs = apply_live_stream_overlay(
                msgs,
                session_id=session.session_id,
                pending_text=live_pending_text,
                pending_thinking=live_pending_thinking,
            )
            branches_list = [b.__dict__ for b in sess.branches.values()]
            return msgs, branches_list

        msgs, branches_list = await asyncio.to_thread(_project_transcript)
        # Tail-first open: the ``session_ready`` frame holds only the most recent
        # turns, so transfer + JSON parse + the renderer transform scale with
        # the tail instead of the whole transcript and a long session paints
        # immediately. The older range follows right behind as newest-first
        # pages on the sharded ``session:<sid>:history-backfill`` topic. The
        # cut point walks back off any leading tool result so the tail never
        # orphans a tool call that lives in the backfill pages (the renderer
        # pairs results with calls inside one list scan only).
        cut = max(0, len(msgs) - _HISTORY_TAIL_SIZE)
        while cut > 0 and msgs[cut].get("role") == "tool":
            cut -= 1
        tail_msgs = msgs[cut:]
        earlier_msgs = msgs[:cut]
        # The renderer derives per-user-message storage keys off the absolute
        # user-message ordinal; the tail must resume counting where the backfill
        # pages leave off.
        earlier_user_count = sum(1 for m in earlier_msgs if m.get("role") == "user")
        # Replay a review card ONLY while the live loop is genuinely blocked on
        # it. A record still parked at "review" after its run was cancelled,
        # killed, or timed out is history -- re-sending it made a card appear at
        # the top of a brand-new turn whose model had not written (or submitted)
        # anything, and clicking it woke nobody. Retire it here so it cannot
        # resurface on the next open either.
        _reviews = sess.metadata.get("reviews") or []
        _last_review = _reviews[-1] if _reviews else None
        _live = _loop.live_pending_review() if _loop is not None else None
        if (
            _live is not None and _last_review is not None
            and _live.get("review_id") == _last_review.get("review_id")
        ):
            _last_review = _live
        else:
            if _last_review is not None and _last_review.get("status") in ("review", "draft"):
                try:
                    _loop._cancel_pending_review()
                except Exception:
                    logger.debug("stale pending retire failed", exc_info=True)
            _last_review = None
        await self._send(ws, "session_ready", session_id=session.session_id, messages=tail_msgs,
                         plan_items=sess.plan_items, artifacts=sess.artifacts, references=sess.references,
                         branches=branches_list, active_branch_id=sess.active_branch_id,
                         state=state_value, request_id=msg.request_id,
                         review=_last_review,
                         **self._session_mode_payload(session),
                         active_model_index=getattr(session.agent.config, "active_model_index", 0),
                         channel=session.agent.session.metadata.get("channel", "normal"),
                         has_earlier_history=bool(earlier_msgs),
                         earlier_user_count=earlier_user_count,
                         # The per-session files dir lets the renderer anchor the
                         # editor tree root by session without re-fetching the
                         # whole config snapshot after each session switch.
                         # str(): get_session_files_dir yields a WindowsPath,
                         # which json.dumps cannot serialize it.
                         # Resumed sessions must show their persisted context
                         # composition immediately; without it the sidebar
                         # panel says "nothing to analyse" until the next turn.
                         context_usage=self.context_usage_payload(session),
                         # Hydrate an in-flight manual compaction so switching
                         # modes/sessions and resuming still shows the running
                         # indicator instead of only the finished line.
                         compact_starting=(
                             getattr(session, "metadata", {}).get("compact_starting")
                             if self._manager.is_execution_live(session.session_id)
                             else None
                         ),
                         session_files_dir=str(get_session_files_dir(session.session_id)))
        logger.info("resume handler sent sid=%s msgs=%d", session.session_id, len(tail_msgs))
        # Older history follows immediately after the tail frame, through the
        # common sharded-topic channel (data_begin/data_shard/data_end) that
        # all bulk backend payloads share. Pages are emitted newest-first so
        # the renderer prepends each one above the visible turn as it arrives;
        # a failed backfill cannot break the already-open session.
        if earlier_msgs:
            history_topic = f"session:{session.session_id}:history-backfill"
            request_id = msg.request_id or ""

            def _history_pages() -> list[tuple[int, int]]:
                """Split ``earlier_msgs`` into chronological pages, newest first.

                A page never starts mid-turn: walk its start back to a real
                ``user`` message so the assistant tool call/results and every
                consecutive assistant block of that turn stay together. The
                renderer then prepends a page whose head starts on the same
                turn boundary as a full rebuild would produce.
                """
                spans: list[tuple[int, int]] = []
                cursor = len(earlier_msgs)
                while cursor > 0:
                    start = max(0, cursor - _HISTORY_BACKFILL_PAGE_SIZE)
                    while start > 0 and earlier_msgs[start].get("role") != "user":
                        start -= 1
                    spans.append((start, cursor))
                    cursor = start
                return spans

            page_spans = _history_pages()
            total_pages = len(page_spans)
            # Prefix count of real user messages gives every page its exact
            # absolute user ordinal for per-user storage keys.
            user_prefix = [0] * (len(earlier_msgs) + 1)
            for i, entry in enumerate(earlier_msgs):
                user_prefix[i + 1] = user_prefix[i] + (1 if entry.get("role") == "user" else 0)

            async def _send_history_backfill() -> None:
                for page_idx, (start, end) in enumerate(page_spans):
                    await self._send_topic_shards(
                        ws,
                        history_topic,
                        {
                            "request_id": request_id,
                            "page": page_idx,
                            "pages": total_pages,
                            "user_index_offset": user_prefix[start],
                            "total": len(earlier_msgs),
                        },
                        earlier_msgs[start:end],
                    )
                    # Let the event loop service the renderer's next resume /
                    # input between pages instead of one uninterrupted burst.
                    await asyncio.sleep(0)

            asyncio.create_task(_send_history_backfill())
        await self._send_session_mode(ws, session)
        await self._send_session_command(ws, session)
        # Open with a fresh context-usage push (falls back to the loop cache
        # breakdown of the last prompt phase) so the sidebar gauge and the
        # context-usage detail page are populated as soon as a session opens,
        # not only after the next turn finishes. The composed WebSocket handler
        # always mixes in EventDispatchMixin.
        await self.push_context_usage(ws, session, None)
        # Queue snapshot: the panel must show this conversation's pending
        # prompts the moment the session opens, not only after the next queue
        # mutation broadcasts one.  Pushing it here makes every resume path
        # (sidebar switch, search, breadcrumb, reconnect) hydrate in one
        # place — the renderer no longer has to request it separately.
        self._ensure_queue_listener()
        _backlog = self._queue_backlog_for(session.session_id)
        _queued = (
            [
                {k: v for k, v in e.items() if not k.startswith("_")}
                for e in _backlog.entries(session.session_id)
            ]
            if _backlog is not None
            else []
        )
        await self._send(
            ws, "queued_submits",
            session_id=session.session_id,
            items=_queued,
        )

    async def _h_retry(self, ws: Any, msg: ClientRetry) -> None:
        """Branch at a previous user message and re-run from there.

        Resolution order for the target session is ``msg.session_id`` then the
        handler's current session. The session is loaded from disk if it is not
        resident, and the branch operation happens on the underlying
        :class:`EncreSession`, which owns the branching structure. A non-empty
        ``user_msg`` result means the branch was created and a retry run is
        spawned; an empty result means the index pointed at a message that
        cannot be replayed.

        Args:
            ws: The WebSocket that requested the retry.
            msg: The :class:`ClientRetry` request, carrying
                ``user_message_index`` and an optional ``mode`` (``detailed`` /
                ``concise``) that rewrites the prompt.
        """
        sid = msg.session_id or self._current_session_id
        if not sid:
            await self._send(ws, "error", message="No active session", code="no_session")
            return
        info = self._manager.get_live_session(sid)
        if info is None:
            info = self._manager.load_or_create_session(sid, config=self._default_config)
        self._manager.touch(sid)
        sess = info.agent.session
        mode = getattr(msg, "mode", "normal")
        # Save the old assistant content BEFORE branching, so we can pass it as
        # context for detailed/concise retry. The lookup counts user messages in
        # the active branch and takes the first assistant message after the
        # selected index; multimodal assistant content is flattened to its text
        # parts so the prompt stays single-string.
        old_assistant_content = None
        if mode in ("detailed", "concise"):
            branch_msgs = sess.get_branch_messages(sess.active_branch_id)
            user_count = 0
            for i, m in enumerate(branch_msgs):
                if m.get("role") == "user":
                    if is_synthetic_user_message(m):
                        continue
                    if user_count == msg.user_message_index:
                        for j in range(i + 1, len(branch_msgs)):
                            if branch_msgs[j].get("role") == "assistant":
                                old_raw = branch_msgs[j].get("content", "")
                                if isinstance(old_raw, list):
                                    texts = [
                                        b.get("text", "")
                                        for b in old_raw
                                        if isinstance(b, dict) and b.get("type") == "text"
                                    ]
                                    old_assistant_content = " ".join(texts)
                                else:
                                    old_assistant_content = str(old_raw)
                                break
                        break
                    user_count += 1
        try:
            user_msg, _new_branch = sess.retry_at_user_index(msg.user_message_index)
        except ValueError as e:
            logger.warning("retry rejected: %s", e, session_id=sid)
            await self._send(ws, "error", message=str(e), code="retry_error",
                             scope="request", session_id=sid)
            return
        # Retry invalidates the compact summary: the conversation now diverges
        # at this point, so the old summary -- which described the previous
        # branch's "future" -- would be misleading context. Clearing it forces
        # the next compact to regenerate from the new branch's actual state.
        sess.metadata.pop("user_requirements_summary", None)
        # Notify the frontend about the new branch so the branch switcher and
        # the message list both reflect the fresh head.
        branches_list = [b.__dict__ for b in sess.branches.values()]
        # Send the correct messages for the new branch so the frontend can
        # render only the active branch's messages.
        msgs = self._renderer_session_messages(sess)
        await self._send(ws, "branch_updated",
            session_id=sid,
            active_branch_id=sess.active_branch_id,
            branches=branches_list,
            messages=msgs)
        if user_msg:
            if mode == "detailed" and old_assistant_content:
                user_msg += f"\n\nBelow is my previous response — please rewrite it to be more detailed and thorough, expanding on all points with deeper explanations:\n\n{old_assistant_content}"
            elif mode == "concise" and old_assistant_content:
                user_msg += f"\n\nBelow is my previous response — please rewrite it to be more concise, keeping only the essential information:\n\n{old_assistant_content}"
            elif mode == "detailed":
                user_msg += "\n\n(Please provide a more detailed response with thorough explanations and comprehensive coverage.)"
            elif mode == "concise":
                user_msg += "\n\n(Please provide a concise response, keeping it brief and to the point.)"
            self._current_session_id = sid
            self._info = info
            self._manager.set_session_state(sid, SessionState.RUNNING)
            acquired = await self._manager.acquire_slot()
            if not acquired:
                await self._send(ws, "error",
                    message="Server at capacity, try later", code="capacity",
                    session_id=sid)
                self._manager.set_session_state(sid, SessionState.IDLE)
                return

            async def _run_retry(session_id: str, prompt: str, info=info):
                """Stream one retry prompt to the client and persist on boundaries.

                Saves the session after each ``ToolResult`` and
                ``AssistantBoundary`` so a crash mid-turn loses at most one
                assistant message. Cancellation is translated into a ``finish``
                frame with ``reason="cancelled"`` rather than propagating, and
                any other failure yields both an ``error`` frame and a terminal
                ``finish`` so the client never hangs waiting for a run that
                ended.

                Args:
                    session_id: Session to report on in the frames.
                    prompt: The prompt text to run.
                    info: The resolved session info, pinned by keyword default
                        to avoid late binding.
                """
                try:
                    async for event in _coalesce_stream_deltas(info.agent.run(prompt=prompt)):
                        await self._dispatch_event(ws, info, event)
                        if isinstance(event, ToolResult | AssistantBoundary):
                            with contextlib.suppress(Exception):
                                self._manager._schedule_save(info)
                except asyncio.CancelledError:
                    await self._send(ws, "finish", reason="cancelled", session_id=session_id)
                except Exception:
                    rid = uuid.uuid4().hex[:12]
                    logger.exception("retry run failed (request_id=%s)", rid, session_id=session_id)
                    with contextlib.suppress(Exception):
                        await self._send(
                            ws, "error",
                            message=f"Internal error (request_id={rid})",
                            code="execution_error",
                            scope="turn",
                            request_id=rid,
                            session_id=session_id,
                        )
                    with contextlib.suppress(Exception):
                        await self._send(ws, "finish", reason="error", session_id=session_id)
                finally:
                    if info.agent_task is asyncio.current_task():
                        self._manager.set_session_state(session_id, SessionState.IDLE)
                        self._manager.release_slot()
                        await self._manager._cancel_pending_save(session_id)
                        await self._manager._save_session_async(info)
                        # Re-sync the transcript to any client that resumed, or
                        # switched back to) this session while the retry is
                        # still streaming, so a completed assistant turn (and its
                        # reasoning) is not hidden behind a stale `[user]`-only
                        # `session_ready` transcript. Mirrors the primary run path.
                        try:
                            _sync_msgs = self._renderer_session_messages(info.agent.session)
                            await self._send(
                                ws, "messages_updated",
                                messages=[m for m in _sync_msgs if m.get("role") != "system"],
                                session_id=info.session_id,
                                plan_items=info.agent.session.plan_items,
                                artifacts=info.agent.session.artifacts,
                                references=info.agent.session.references,
                            )
                        except Exception:
                            logger.debug("messages_updated on completion (retry) failed", exc_info=True)
                        # Sync model changes from fallback to _default_config and notify the frontend
                        _sync_model_from_fallback(self, info, ws)
                        # Mirror _h_run: refresh the file-backed memory and rules
                        # planes so the settings panels reflect anything the
                        # agent wrote during this retry. memory_graph and
                        # profile_data are pushed too: neither has an
                        # incremental broadcast, so a retry that only pushes the
                        # list would leave the graph and the identity card on
                        # their pre-retry state.
                        with contextlib.suppress(Exception):
                            await self._push_if_changed(ws, "memory_list", "memory_list", entries=self._build_memory_list())
                        with contextlib.suppress(Exception):
                            await self._push_if_changed(ws, "memory_graph", "memory_graph", graph=self._build_memory_graph())
                        with contextlib.suppress(Exception):
                            await self._push_if_changed(ws, "profile_data", "profile_data", profile=self._build_profile_data())
                        with contextlib.suppress(Exception):
                            await self._push_if_changed(ws, "global_rules_list", "global_rules_list", rules=self._build_global_rules_list())
                        info.agent_task = None

            # Ensure the previous run has actually stopped before starting the
            # retry; two runs on one EncreLoop would share mutable state and
            # corrupt each other. Durable ownership is still decided by the
            # execution record the loop claims inside ``agent.run()``.
            if info.agent_task and not info.agent_task.done():
                await self._manager._cancel_session_runtime(info, timeout=0.5)
            info.agent_task = asyncio.create_task(_run_retry(sid, user_msg))
        else:
            await self._send(ws, "error", message="Original user message not found", code="retry_error",
                             session_id=sid)

    def _load_sub_agent_view(self, session_id: str) -> tuple[list[dict[str, Any]], str] | None:
        """Project a sub-agent transcript for the breadcrumb-scoped viewer.

        Sub-agent runs persist under ``<data_dir>/sub_agents/<sid>/`` instead of
        ``sessions/``. Resuming one must not fall through to
        :meth:`SessionManager.load_or_create_session` -- that path would create
        a blank main conversation for the same id and hide the real transcript.
        A live background run that has not persisted yet still returns an empty
        running view so the renderer can show its launch card instead of a
        disconnected conversation.

        Args:
            session_id: The sub-agent session id requested by the renderer.

        Returns:
            ``(messages, state)`` for a sub-agent id, or ``None`` when the id
            belongs to a normal conversation (or is unknown).
        """
        if not session_id or self._manager.has_session(session_id):
            return None
        loaded = self._load_sub_agent_transcript(session_id)
        if loaded is not None:
            try:
                msgs = self._renderer_session_messages(loaded[0])
                return [m for m in msgs if m.get("role") != "system"], "idle"
            except Exception:
                logger.warning("failed to load sub-agent transcript %s", session_id, exc_info=True)
        try:
            info = self._info
            loop = getattr(getattr(info, "agent", None), "loop", None)
            if loop is not None:
                for record in loop.background_sub_agents():
                    if session_id in (
                        str(getattr(record, "session_id", "") or ""),
                        str(getattr(record, "handle_id", "") or ""),
                    ):
                        state_value = "running" if getattr(record, "status", "") == "running" else "idle"
                        return [], state_value
        except Exception:
            logger.debug("live sub-agent probe failed", exc_info=True)
        return None
