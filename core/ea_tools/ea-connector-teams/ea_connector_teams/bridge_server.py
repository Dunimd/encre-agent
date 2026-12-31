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


"""aiohttp bridge adapter for the Microsoft Teams SDK HTTP server."""


import json


from aiohttp import web


from microsoft_teams.api import ConversationReference as ConversationReference


from microsoft_teams.api.models.invoke_response import AdaptiveCardInvokeResponse as AdaptiveCardInvokeResponse

from encre.pluginapi.system import get_logger
from microsoft_teams.apps.http.adapter import (
    HttpMethod,
    HttpRequest,
    HttpResponse,
    HttpRouteHandler,
)


logger = get_logger(__name__)


class _AiohttpBridgeAdapter:
    """HttpServerAdapter that bridges the Teams SDK into an aiohttp server.

    Without a custom adapter, ``App()`` unconditionally imports fastapi/uvicorn
    and allocates a ``FastAPI()`` instance.  This bridge captures the SDK's
    route registrations and wires them into our own aiohttp ``Application``.
    """

    def __init__(self, aiohttp_app: "web.Application"):
        """Store the aiohttp application that receives the SDK routes.

        Args:
            aiohttp_app: The application created by
                :meth:`TeamsAdapter.connect`; the bridge only borrows it and
                never starts or stops it.
        """
        self._aiohttp_app = aiohttp_app

    def register_route(self, method: "HttpMethod", path: str, handler: "HttpRouteHandler") -> None:
        """Register an SDK route handler as an aiohttp route.

        Adapts the SDK's ``HttpRequest``/``HttpResponse`` contract onto
        :mod:`aiohttp` request and response objects, so the SDK can stay
        transport-agnostic.

        Args:
            method: The HTTP method to bind.
            path: The route path, e.g. ``/api/messages``.
            handler: An SDK call that turns an ``HttpRequest`` into an
                ``HttpResponse`` mapping.
        """

        async def _aiohttp_handler(request: "web.Request") -> "web.Response":
            """Translate one aiohttp request through the SDK handler.

            The SDK returns a plain dict rather than a response object, so
            the mapping is converted back into a JSON :class:`web.Response`
            here.  A response body of ``None`` means the SDK wants an empty
            body, which is preserved instead of being serialised as JSON.
            """
            body = await request.json()
            headers = dict(request.headers)
            result: "HttpResponse" = await handler(HttpRequest(body=body, headers=headers))
            status = result.get("status", 200)
            resp_body = result.get("body")
            if resp_body is not None:
                return web.Response(
                    status=status,
                    body=json.dumps(resp_body),
                    content_type="application/json",
                )
            return web.Response(status=status)

        self._aiohttp_app.router.add_route(method, path, _aiohttp_handler)

    def serve_static(self, path: str, directory: str) -> None:
        """Unsupported static hosting; kept to satisfy the adapter protocol.

        The gateway never serves static assets from a platform adapter, so
        this is a no-op rather than an error.

        Args:
            path: Ignored.
            directory: Ignored.

        Returns:
            ``None``.
        """
        pass

    async def start(self, port: int) -> None:
        """Unsupported by the bridge; the adapter owns the server lifecycle.

        Args:
            port: Ignored.

        Returns:
            Never returns.

        Raises:
            NotImplementedError: Always; calling this means the caller
                bypassed :meth:`TeamsAdapter.connect`.
        """
        raise NotImplementedError("aiohttp server is managed by the adapter")

    async def stop(self) -> None:
        """Unsupported by the bridge; the adapter owns the server lifecycle.

        Args:
            None.

        Returns:
            ``None``.
        """
        pass
