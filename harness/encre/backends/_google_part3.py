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


from typing import Any


class _GoogleBackend_Part3:
    async def create_realtime_session(
        self,
        config=None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Open a Gemini Live realtime session.

        Gemini Live uses a WebSocket protocol at
        ``wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent``.
        This implementation returns a session descriptor whose ``transport``
        is the websocket if ``websockets`` (or ``httpx_ws``) is installed;
        otherwise the caller must open the websocket themselves.
        """
        from encre.utils.types import RealtimeSession

        cfg = config
        if cfg is None:
            from encre.utils.types import RealtimeSessionConfig

            cfg = RealtimeSessionConfig(model=self.model)

        model_name = cfg.model or self.model
        if not model_name:
            raise ValueError("realtime sessions require an explicit model id")
        transport = await self._open_gemini_live_transport(model_name, cfg, extra_params)
        return RealtimeSession(
            session_id="",
            model=model_name,
            expires_at=0,
            transport=transport,
            provider="google",
        )

    async def close_realtime_session(
        self,
        session,
    ) -> None:
        transport = session.transport
        if transport is None:
            return
        close = getattr(transport, "aclose", None) or getattr(transport, "close", None)
        if close is None:
            return
        result = close()
        if hasattr(result, "__await__"):
            await result

    def supports_grounding(self) -> bool:
        """Gemini models support Google Search grounding."""
        return True
