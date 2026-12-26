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

"""End-to-end round trips: adapter -> GatewayClient -> WsBridgeServer -> EventRouter -> back.

A stub remote adapter submits a message over the real WebSocket bridge, the server
resolves a session through ``runner.resolve_session`` and runs ``EventRouter`` with a
canned agent, and the streamed deltas travel back to the adapter.  These tests guard
against the "message processed but never sent back" failure class.
"""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from encre.config import EncreConfig
from encre.utils.types import Finish, TextDelta
from encre_agent.gateway.platforms.base import MessageEvent, SendResult
from encre_agent.gateway.session import SessionSource, SessionStore
from encre_agent.gateway.ws_bridge.client import GatewayClient
from encre_agent.gateway.ws_bridge.server import WsBridgeServer
from encre_agent.protocol.session_router import EventRouter
from encre_agent.server.session_manager import SessionManager


class _StubAdapter:
    """Remote adapter double using a real GatewayClient and recording replies."""

    name = "test"

    def __init__(self, gateway_url: str) -> None:
        self._client = GatewayClient(self.name, gateway_url)
        self.sent: list[tuple[str, str]] = []
        self._message_handler: Any = None

    def set_message_handler(self, handler: Any) -> None:
        self._message_handler = handler

    async def send(self, chat_id: str, content: str, *, reply_to: str | None = None, metadata: Any = None) -> SendResult:
        self.sent.append((chat_id, content))
        return SendResult(success=True, message_id="m1")

    async def disconnect(self) -> None:
        await self._client.disconnect()

    async def process_with_stream(
        self,
        text: str,
        chat_id: str,
        session_id: str | None = None,
        *,
        source: SessionSource | None = None,
    ) -> None:
        response_text = ""
        async for event in self._client.submit_stream(
            text,
            session_id=session_id,
            source=source.to_dict() if source else None,
        ):
            if isinstance(event, TextDelta) and event.text:
                response_text += event.text
            elif isinstance(event, Finish) and event.error:
                raise AssertionError(f"stream finished with error: {event.error}")
        if response_text:
            self.sent.append((chat_id, response_text))

    async def handle_message(self, event: MessageEvent) -> None:
        source = event.source
        chat_id = source.chat_id if source else ""
        if self._message_handler is not None:
            await self._message_handler(event)
        else:
            await self.process_with_stream(event.text, chat_id, source=source)


class _FakeAgent:
    """Canned streaming agent reusing the real session, telemetry and loop handles."""

    def __init__(self, response_text: str, real_agent: Any) -> None:
        self._text = response_text
        self.session = real_agent.session
        self.telemetry = real_agent.telemetry
        self.loop = real_agent.loop

    def add_message(self, role: str, content: str) -> None:
        return None

    async def run(self, *, prompt: str, system_prompt: str | None = None, custom_instructions: str | None = None):
        yield TextDelta(text=self._text)
        yield Finish(reason="done")


def _build_engine(tmp_path: Path, response_text: str) -> tuple[Any, SessionStore, SessionManager]:
    workspace = tmp_path / "ws"
    workspace.mkdir(parents=True, exist_ok=True)
    config = EncreConfig()
    config.workspace = str(workspace)

    sm = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    router = EventRouter(sm, config)
    store = SessionStore(db_path=tmp_path / "routing.db")

    original_create = sm.create_session

    def fake_create(*args: Any, **kwargs: Any):
        info = original_create(*args, **kwargs)
        info.agent = _FakeAgent(response_text, info.agent)
        return info

    sm.create_session = fake_create  # type: ignore[method-assign]

    class _Engine:
        _router = router
        _session_store = store
        _instances: dict[str, Any] = {}

        async def resolve_session(self, channel_name: str, source: SessionSource) -> str:
            def _create() -> str:
                info = sm.create_session(config=config)
                info.metadata["source"] = source.to_dict()
                info.metadata["channel"] = source.platform
                info.agent.session.metadata["channel"] = source.platform
                return info.session_id

            return store.get_or_create(source, _create)

    return _Engine(), store, sm


async def _start_bridge(tmp_path: Path, response_text: str) -> tuple[WsBridgeServer, _StubAdapter, SessionStore, SessionManager]:
    engine, store, sm = _build_engine(tmp_path, response_text)
    gw = WsBridgeServer(runner=engine, host="127.0.0.1", port=0)
    await gw.start()
    port = gw._server.sockets[0].getsockname()[1]
    adapter = _StubAdapter(f"ws://127.0.0.1:{port}/gateway")
    await adapter._client.connect()
    assert adapter._client.is_connected
    return gw, adapter, store, sm


async def _stop_bridge(gw: WsBridgeServer, adapter: _StubAdapter, store: SessionStore, sm: SessionManager) -> None:
    await adapter.disconnect()
    await gw.stop()
    store.close()
    await sm.shutdown()


@pytest.mark.asyncio
async def test_verify_legacy_path_no_source_returns_response(tmp_path: Path) -> None:
    """Source-less submissions fall back to a per-adapter persisted session and reply."""
    gw, adapter, store, sm = await _start_bridge(tmp_path, "Hello from agent")
    try:
        await asyncio.wait_for(
            adapter.process_with_stream("hello", "chat-1", session_id=None),
            timeout=20,
        )
        assert len(adapter.sent) >= 1, f"Expected response sent, got {adapter.sent}"
        chat_id, text = adapter.sent[0]
        assert chat_id == "chat-1"
        assert "Hello from agent" in text
    finally:
        await _stop_bridge(gw, adapter, store, sm)


@pytest.mark.asyncio
async def test_verify_handle_message_no_handler_fallback_returns_response(tmp_path: Path) -> None:
    """Without a custom handler, handle_message streams by the event's source."""
    gw, adapter, store, sm = await _start_bridge(tmp_path, "Response from handle_message")
    try:
        event = MessageEvent(
            text="hello from handle_message",
            source=SessionSource(platform="test", chat_id="chat-2", chat_type="dm", user_id="u1"),
        )
        await asyncio.wait_for(adapter.handle_message(event), timeout=20)

        assert len(adapter.sent) >= 1, f"Expected response sent, got {adapter.sent}"
        chat_id, text = adapter.sent[0]
        assert chat_id == "chat-2"
        assert "Response from handle_message" in text
    finally:
        await _stop_bridge(gw, adapter, store, sm)


@pytest.mark.asyncio
async def test_verify_handle_message_with_handler_returns_response(tmp_path: Path) -> None:
    """A registered handler runs and still produces a reply for its chat id."""
    gw, adapter, store, sm = await _start_bridge(tmp_path, "Handler response")
    try:
        handler_called = False

        async def handler(event: MessageEvent) -> None:
            nonlocal handler_called
            handler_called = True
            source = event.source
            await adapter.process_with_stream(
                event.text,
                source.chat_id if source else "",
                source=source,
            )

        adapter.set_message_handler(handler)
        event = MessageEvent(
            text="hello with handler",
            source=SessionSource(platform="test", chat_id="chat-3", chat_type="dm", user_id="u1"),
        )
        await asyncio.wait_for(adapter.handle_message(event), timeout=20)

        assert handler_called, "handler was not called"
        assert len(adapter.sent) >= 1, f"Expected response sent, got {adapter.sent}"
        chat_id, text = adapter.sent[0]
        assert chat_id == "chat-3"
        assert "Handler response" in text
    finally:
        await _stop_bridge(gw, adapter, store, sm)

