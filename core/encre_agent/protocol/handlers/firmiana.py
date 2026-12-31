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

__doc__ = """Firmiana domain handlers: status, veto, authorization and wake.

Owned client-message domain for the desktop Firmiana card.
:class:`FirmianaHandlers` is mixed into :class:`encre_agent.transport.ws.EncreWSHandler`
and backs the ``ClientFirmianaStatus`` / ``ClientFirmianaVeto`` /
``ClientFirmianaAuthorize`` / ``ClientFirmianaWake``
entries of that handler's ``_DISPATCH`` table.

Everything here is a thin shell over the shared self-evolution engine
(:func:`encre.improve.evolution.engine.get_shared_evolution_engine`): the
engine owns the state, the handler validates input and frames the answer.  A
veto is executed through the engine's real graph paths (drop / undo / restore
/ archive) -- the handler never touches the graph itself, and an engine that
is not running answers with an error field instead of being implicitly
created.

Tool availability is not negotiated here: Firmiana uses exactly the tools the
plugin system exposes, under the same permission verdicts as any other turn.

Public API:

- :class:`FirmianaHandlers`
"""

import asyncio
from typing import Any

from encre.logging_config import get_logger
from encre_agent.server.protocol import (
    ClientFirmianaAuthorize,
    ClientFirmianaStatus,
    ClientFirmianaVeto,
    ClientFirmianaWake,
    ClientMessageFeedback,
)

logger = get_logger(__name__)


def _firmiana_engine() -> Any:
    """The shared evolution engine, or ``None`` when none is running.

    Reads the module-level singleton without creating one: the engine is
    constructed by the server's start path; a handler must never bootstrap
    the whole evolution system as a side effect of a status poll.
    """
    try:
        from encre.improve.evolution.engine import get_running_evolution_engine

        return get_running_evolution_engine()
    except Exception:
        return None


def _message_text(content: Any) -> str:
    """Flatten one stored message content (str or content-block list) to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                text = block.get("text")
                if text:
                    parts.append(str(text))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return str(content or "")


class FirmianaHandlers:
    """Firmiana card handlers: status and veto.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; holds no state of
    its own and uses ``_send`` from
    :class:`~encre_agent.protocol.handlers.base.HandlerBase`.

    Lifecycle: stateless; every request reads or mutates the shared engine
    synchronously (in-memory state, no I/O) and is answered with exactly one
    response frame.
    """

    async def _h_firmiana_status(self, ws: Any, _msg: ClientFirmianaStatus) -> None:
        """Reply with the Firmiana self-evolution status snapshot.

        Args:
            ws: The connection to answer.
            _msg: ``ClientFirmianaStatus``; carries no request payload.

        Returns:
            None.  Sends ``firmiana_status`` with the snapshot under ``status``:
            the engine liveness, the governor heartbeat and work log, the
            queued control requests and the pending arbitration tasks (each carrying
            the ``task_id`` a veto targets).  A missing engine degrades to an
            ``error`` field, never to a fabricated snapshot.
        """
        from encre_agent.firmiana.authority import get_firmiana_authority

        authority = get_firmiana_authority()
        authority_payload = {
            "scopes": authority.scopes(),
            "grants": authority.grants(),
            "audit": authority.recent_audit(12),
        }
        engine = _firmiana_engine()
        if engine is None:
            await self._send(
                ws,
                "firmiana_status",
                status={
                    "engine": None,
                    "governor": None,
                    "authority": authority_payload,
                    "pending_tasks": [],
                    "control_requests": [],
                },
                error="evolution engine not running",
            )
            return
        try:
            status: dict[str, Any] = {
                "engine": engine.status(),
                "authority": authority_payload,
            }
            governor = getattr(engine, "governor", None)
            if governor is not None and hasattr(governor, "status"):
                status["governor"] = governor.status()
            pending: list[dict[str, Any]] = []
            queue = getattr(engine, "arbitration_queue", None)
            if queue is not None:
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
            status["pending_tasks"] = pending
            status["control_requests"] = engine.pending_control_requests()
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("firmiana status failed: %s", exc)
            await self._send(ws, "firmiana_status", status=None, error=str(exc))
            return
        await self._send(ws, "firmiana_status", status=status, error="")

    async def _h_firmiana_veto(self, ws: Any, msg: ClientFirmianaVeto) -> None:
        """Apply the user's veto over one self-evolution decision.

        Args:
            ws: The connection to answer.
            msg: ``ClientFirmianaVeto`` with ``task_id`` (preferred) or
                ``entry_id``, plus the user's ``reason`` for the audit trail.

        Returns:
            None.  Sends ``firmiana_veto`` with the engine's outcome under
            ``result`` (``ok``/``stage``/``restored``/``archived``/
            ``detail``).  A veto without a target, or against a missing
            engine, answers with an ``error`` field.
        """
        task_id = msg.task_id.strip()
        entry_id = msg.entry_id.strip()
        if not task_id and not entry_id:
            await self._send(ws, "firmiana_veto", result=None,
                             error="firmiana_veto requires task_id or entry_id")
            return
        engine = _firmiana_engine()
        if engine is None:
            await self._send(ws, "firmiana_veto", result=None,
                             error="evolution engine not running")
            return
        try:
            result = engine.submit_veto(
                task_id,
                entry_id=entry_id,
                reason=msg.reason,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("firmiana veto failed: %s", exc)
            await self._send(ws, "firmiana_veto", result=None, error=str(exc))
            return
        await self._send(ws, "firmiana_veto", result=result, error="")

    async def _h_firmiana_authorize(
        self, ws: Any, msg: ClientFirmianaAuthorize
    ) -> None:
        """Grant or revoke one Firmiana capability scope from the user."""
        from encre_agent.firmiana.authority import FIRMIANA_SCOPES, get_firmiana_authority

        authority = get_firmiana_authority()
        scope = msg.scope.strip().lower()
        if scope not in FIRMIANA_SCOPES:
            await self._send(
                ws,
                "firmiana_authorize",
                result=None,
                error=f"unknown Firmiana scope: {scope or '<empty>'}",
            )
            return
        try:
            result = authority.set_grant(
                scope,
                msg.granted,
                reason=msg.reason,
                actor="user",
            )
            result = {
                "ok": True,
                **result,
                "scopes": authority.scopes(),
                "audit": authority.recent_audit(12),
            }
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("firmiana authorize failed: %s", exc)
            await self._send(ws, "firmiana_authorize", result=None, error=str(exc))
            return
        await self._send(ws, "firmiana_authorize", result=result, error="")

    async def _h_message_feedback(
        self, ws: Any, msg: ClientMessageFeedback
    ) -> None:
        """Record one thumbs-up/down rating and hand it to self-evolution.

        Resolves the rated assistant message and its preceding user request
        from the owning session when resident (falling back to the text the
        client sent), then calls the engine's single feedback entry point:
        durable ledger append, answer-lesson update, and a Firmiana-judged
        arbitration task.  A background drain is scheduled so the judgment
        starts immediately instead of waiting for the next governor tick.

        Args:
            ws: The connection to answer.
            msg: ``ClientMessageFeedback`` with rating, session and message ids.

        Returns:
            None.  Sends ``message_feedback`` with the recorded result.
        """
        rating = str(msg.rating or "").strip().lower()
        if rating not in ("up", "down"):
            await self._send(
                ws,
                "message_feedback",
                ok=False,
                result=None,
                error="rating must be up or down",
            )
            return
        sid = str(msg.session_id or self._current_session_id or "").strip()
        message_id = str(msg.message_id or "").strip()
        prompt = ""
        answer = ""
        if sid:
            info = self._manager.get_live_session(sid)
            if info is None and self._manager.index_entry(sid) is not None:
                try:
                    info = await asyncio.to_thread(
                        self._manager.load_or_create_session, sid
                    )
                except Exception:
                    info = None
            if info is not None:
                try:
                    messages = list(info.agent.session.messages)
                except Exception:
                    messages = []
                target_idx = -1
                for index, item in enumerate(messages):
                    mid = str(item.get("id", "") or "")
                    if mid == message_id or (
                        message_id and mid.endswith(":M:" + message_id)
                    ):
                        target_idx = index
                        break
                if target_idx >= 0:
                    answer = _message_text(messages[target_idx].get("content", ""))
                    for index in range(target_idx - 1, -1, -1):
                        item = messages[index]
                        if (
                            item.get("role") == "user"
                            and not item.get("is_synthetic")
                        ):
                            prompt = _message_text(item.get("content", ""))
                            break
        if not answer:
            answer = msg.content
        if not prompt:
            prompt = msg.prompt
        try:
            from encre.improve.evolution.engine import record_user_feedback

            result = record_user_feedback(
                session_id=sid,
                message_id=message_id,
                rating=rating,
                prompt=prompt,
                answer=answer,
                source="desktop",
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("message feedback failed: %s", exc)
            await self._send(
                ws,
                "message_feedback",
                ok=False,
                result={"message_id": message_id, "rating": rating},
                error=str(exc),
            )
            return
        engine = _firmiana_engine()
        if engine is not None and result.get("queued"):
            executor = getattr(engine, "arbitration_executor", None)
            if executor is not None:
                async def _drain() -> None:
                    try:
                        await executor.drain_async(2)
                    except Exception:
                        logger.debug(
                            "feedback arbitration drain failed",
                            exc_info=True,
                        )

                task = asyncio.create_task(_drain())
                self._track_task(task, self._background_tasks)
        await self._send(
            ws,
            "message_feedback",
            ok=bool(result.get("recorded")),
            result=result,
            error=str(result.get("error", "") or ""),
        )

    async def _h_firmiana_wake(
        self, ws: Any, msg: ClientFirmianaWake
    ) -> None:
        """Wake Firmiana to organize memory: queue a model-driven memory review.

        The wake is a real control request on the shared evolution engine, not
        a chat message: the harness governor drains the queue and runs the
        memory-review self-run, where the model decides whether and how to use
        the ``memory_*`` tools.  Requires the ``memory`` grant; refused wakes
        are audited.
        """
        import time as _time

        from encre_agent.firmiana.authority import get_firmiana_authority

        authority = get_firmiana_authority()
        if not authority.is_granted("memory"):
            authority.audit(
                "wake_denied",
                reason=str(msg.reason or "")[:300],
                source=msg.source,
                missing_scope="memory",
            )
            await self._send(
                ws,
                "firmiana_wake",
                result=None,
                error="memory scope is not authorized for Firmiana",
            )
            return
        engine = _firmiana_engine()
        if engine is None:
            await self._send(
                ws,
                "firmiana_wake",
                result=None,
                error="evolution engine not running",
            )
            return
        queued: dict[str, Any] = {}
        try:
            request_review = getattr(engine, "request_memory_review", None)
            if callable(request_review):
                queued = dict(
                    request_review(f"Firmiana wake: {msg.reason or msg.source}") or {}
                )
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("firmiana wake failed: %s", exc)
            await self._send(ws, "firmiana_wake", result=None, error=str(exc))
            return
        reason = str(msg.reason or "")[:300]
        session_id = msg.session_id or ""
        authority.audit(
            "wake",
            reason=reason,
            source=msg.source,
            session_id=session_id,
            queued=queued,
        )
        result = {
            "ok": True,
            "woke": True,
            "reason": reason,
            "source": msg.source,
            "session_id": session_id,
            "queued": queued,
            "at": _time.time(),
            "grants": authority.grants(),
        }
        await self._send(ws, "firmiana_wake", result=result, error="")
