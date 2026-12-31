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

__doc__ = """Data-center domain handlers: survey, module rows, session trace.

Owned client-message domain for the desktop data-center page.
:class:`DataCenterHandlers` is mixed into
:class:`encre_agent.transport.ws.EncreWSHandler` and backs the
``ClientDataCenterSurvey`` / ``ClientDataCenterModule`` /
``ClientDataCenterSession`` entries of that handler's ``_DISPATCH`` table.

The data plane itself lives in :mod:`encre_agent.server.datacenter`, which owns the
filesystem inspection, the browser-store decryption (key never leaves the
process; passwords are masked in core) and the read-only session trace.  This
mixin is a thin validation and offloading shell: every inspection is a
blocking filesystem walk, so it runs in a worker thread via
``asyncio.to_thread``, and a store read that raises surfaces as an error
field rather than an exception, because the data root is written concurrently
by the live backend.

Input validation mirrors the data-plane contract: module ids are
alphanumerics plus underscores (they key both the renderer registry join and
filesystem paths), session ids are uuid-shaped hex/hyphen strings
(:data:`encre_agent.server.datacenter._SESSION_ID_RE`), and a turn index is
bounded.  Invalid input answers with the same error-field frame shape as a
failed read, so the renderer always receives a response to correlate.

Public API:

- :class:`DataCenterHandlers`
"""

import asyncio
from typing import Any

from encre_agent.server.datacenter import _SESSION_ID_RE, module_rows, session_trace, survey
from encre.logging_config import get_logger
from encre_agent.server.protocol import (
    ClientDataCenterModule,
    ClientDataCenterSession,
    ClientDataCenterSurvey,
)

logger = get_logger(__name__)

#: Upper bound for a trace-detail turn index; guards against a client asking
#: for an absurd index on a session with thousands of turns.
_MAX_TURN_INDEX = 10_000


class DataCenterHandlers:
    """Data-center read-only inspection handlers.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; holds no state of
    its own and uses ``_send`` from
    :class:`~encre_agent.protocol.handlers.base.HandlerBase`.

    Lifecycle: stateless; every request is an independent filesystem read
    answered with exactly one response frame.
    """

    async def _h_data_center_survey(self, ws: Any, _msg: ClientDataCenterSurvey) -> None:
        """Reply with the data-root survey (files/bytes per category+module).

        Args:
            ws: The connection to answer.
            _msg: ``ClientDataCenterSurvey``; carries no request payload.

        Returns:
            None.  Sends ``datacenter_survey`` with the survey payload under
            ``survey``.  A failed scan (an unreadable data root) degrades to
            an ``error`` field instead of a dropped frame.
        """
        try:
            data = await asyncio.to_thread(survey)
        except Exception as exc:  # noqa: BLE001 - the failure is surfaced as an error frame
            logger.exception("datacenter survey failed")
            await self._send(ws, "datacenter_survey", survey=None, error=str(exc))
            return
        await self._send(ws, "datacenter_survey", survey=data, error="")

    async def _h_data_center_module(self, ws: Any, msg: ClientDataCenterModule) -> None:
        """Reply with one module's records for its inspection table.

        Args:
            ws: The connection to answer.
            msg: ``ClientDataCenterModule`` with the ``module_id`` registry key.

        Returns:
            None.  Sends ``datacenter_rows`` with ``module_id``, the row list
            under ``data``, and an ``error`` field -- non-empty for a rejected
            id or a failed read, empty on success.  A module without a row
            reader is a truthful ``unsupported`` frame, never invented data.
        """
        module_id = msg.module_id
        if not module_id or not module_id.replace("_", "").isalnum():
            await self._send(ws, "datacenter_rows", module_id=module_id,
                             data=None, error="bad module id")
            return
        try:
            data = await asyncio.to_thread(module_rows, module_id)
        except Exception as exc:  # noqa: BLE001 - the failure is surfaced as an error frame
            logger.exception("datacenter module %s failed", module_id)
            await self._send(ws, "datacenter_rows", module_id=module_id,
                             data=None, error=str(exc))
            return
        await self._send(ws, "datacenter_rows", module_id=module_id,
                         data=data, error="")

    async def _h_data_center_session(self, ws: Any, msg: ClientDataCenterSession) -> None:
        """Reply with one session's read-only conversation trace.

        Without ``turn`` the payload is the overview (name + the flat event
        stream); with ``turn`` it is that turn's full messages. Every payload
        is verbatim disk data: redaction is limited to length clips and
        image-payload omission, both stated in the payload rather than silently.

        Args:
            ws: The connection to answer.
            msg: ``ClientDataCenterSession`` with ``session_id`` and the
                optional ``turn`` index.

        Returns:
            None.  Sends ``datacenter_trace`` with ``session_id``, the
            overview or detail payload under ``data``, and an ``error`` field
            -- non-empty for a rejected id/turn or a failed read.
        """
        sid = msg.session_id
        if not sid or not _SESSION_ID_RE.match(sid):
            await self._send(ws, "datacenter_trace", session_id=sid,
                             data=None, error="bad session id")
            return
        turn = msg.turn
        if turn is not None and (turn < 0 or turn > _MAX_TURN_INDEX):
            await self._send(ws, "datacenter_trace", session_id=sid,
                             data=None, error="bad turn")
            return
        try:
            data = await asyncio.to_thread(session_trace, sid, turn)
        except Exception as exc:  # noqa: BLE001 - the failure is surfaced as an error frame
            logger.exception("datacenter session trace %s failed", sid)
            await self._send(ws, "datacenter_trace", session_id=sid,
                             data=None, error=str(exc))
            return
        await self._send(ws, "datacenter_trace", session_id=sid,
                         data=data, error="")
