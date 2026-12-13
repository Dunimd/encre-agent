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

"""Ember domain handlers: status snapshot and decision veto.

Owned client-message domain for the desktop Ember card.
:class:`EmberHandlers` is mixed into :class:`encre.transport.ws.EncreWSHandler`
and backs the ``ClientEmberStatus`` / ``ClientEmberVeto`` entries of that
handler's ``_DISPATCH`` table.

Everything here is a thin shell over the shared self-evolution engine
(:func:`encre.improve.evolution.engine.get_shared_evolution_engine`): the
engine owns the state, the handler validates input and frames the answer.  A
veto is executed through the engine's real graph paths (drop / undo / restore
/ archive) -- the handler never touches the graph itself, and an engine that
is not running answers with an error field instead of being implicitly
created.

Tool availability is not negotiated here: Ember uses exactly the tools the
plugin system exposes, under the same permission verdicts as any other turn.

Public API:

- :class:`EmberHandlers`
"""

import logging
from typing import Any

from encre.server.protocol import ClientEmberStatus, ClientEmberVeto

logger = logging.getLogger(__name__)


def _ember_engine() -> Any:
    """The shared evolution engine, or ``None`` when none is running.

    Reads the module-level singleton without creating one: the engine is
    constructed by the server's start path; a handler must never bootstrap
    the whole evolution system as a side effect of a status poll.
    """
    try:
        from encre.improve.evolution import engine as _engine_mod

        shared = getattr(_engine_mod, "_shared_engine", None)
        return shared
    except Exception:
        return None


class EmberHandlers:
    """Ember card handlers: status and veto.

    Mixed into :class:`encre.transport.ws.EncreWSHandler`; holds no state of
    its own and uses ``_send`` from
    :class:`~encre.protocol.handlers.base.HandlerBase`.

    Lifecycle: stateless; every request reads or mutates the shared engine
    synchronously (in-memory state, no I/O) and is answered with exactly one
    response frame.
    """

    async def _h_ember_status(self, ws: Any, _msg: ClientEmberStatus) -> None:
        """Reply with the Ember self-evolution status snapshot.

        Args:
            ws: The connection to answer.
            _msg: ``ClientEmberStatus``; carries no request payload.

        Returns:
            None.  Sends ``ember_status`` with the snapshot under ``status``:
            the engine liveness, the governor heartbeat and work log, the
            queued Ember duties and the pending arbitration tasks (each carrying
            the ``task_id`` a veto targets).  A missing engine degrades to an
            ``error`` field, never to a fabricated snapshot.
        """
        engine = _ember_engine()
        if engine is None:
            await self._send(ws, "ember_status", status=None,
                             error="evolution engine not running")
            return
        try:
            status: dict[str, Any] = {"engine": engine.status()}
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
            logger.error("ember status failed: %s", exc)
            await self._send(ws, "ember_status", status=None, error=str(exc))
            return
        await self._send(ws, "ember_status", status=status, error="")

    async def _h_ember_veto(self, ws: Any, msg: ClientEmberVeto) -> None:
        """Apply the user's veto over one self-evolution decision.

        Args:
            ws: The connection to answer.
            msg: ``ClientEmberVeto`` with ``task_id`` (preferred) or
                ``entry_id``, plus the user's ``reason`` for the audit trail.

        Returns:
            None.  Sends ``ember_veto`` with the engine's outcome under
            ``result`` (``ok``/``stage``/``restored``/``archived``/
            ``detail``).  A veto without a target, or against a missing
            engine, answers with an ``error`` field.
        """
        task_id = msg.task_id.strip()
        entry_id = msg.entry_id.strip()
        if not task_id and not entry_id:
            await self._send(ws, "ember_veto", result=None,
                             error="ember_veto requires task_id or entry_id")
            return
        engine = _ember_engine()
        if engine is None:
            await self._send(ws, "ember_veto", result=None,
                             error="evolution engine not running")
            return
        try:
            result = engine.submit_veto(
                task_id,
                entry_id=entry_id,
                reason=msg.reason,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as an error frame
            logger.error("ember veto failed: %s", exc)
            await self._send(ws, "ember_veto", result=None, error=str(exc))
            return
        await self._send(ws, "ember_veto", result=result, error="")
