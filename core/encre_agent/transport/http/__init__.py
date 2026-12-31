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

__doc__ = """HTTP transport stack for the server's client endpoints.

:mod:`encre_agent.transport.http` holds the HTTP-based surface of
:class:`encre.channels.base.Channel`: :mod:`encre_agent.transport.http.channel` --
:class:`HTTPChannel`, the stdlib-only request/response channel. One TCP
connection carries exactly one transaction, so the client must name the
conversation itself with ``session_id`` rather than inheriting it from the
connection. ``POST /chat`` returns either the whole reply as JSON or an NDJSON
stream of deltas, and the ``/sessions`` endpoints mirror the
session-management actions the desktop client performs over WebSocket.

Data flow: :class:`HTTPChannel` parses the request and hands the prompt to
:meth:`encre_agent.protocol.session_router.EventRouter.submit` or
:meth:`~encre_agent.protocol.session_router.EventRouter.submit_stream`, tagged with
``channel.name == "http_api"``; events come back over the same writer.

Public API:
    HTTPChannel -- the REST / NDJSON channel.
"""

from encre_agent.transport.http.channel import HTTPChannel

__all__ = [
    "HTTPChannel",
]
