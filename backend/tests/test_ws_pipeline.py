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

"""Outbound WebSocket pipeline: producers enqueue, one writer drains.

The pipeline exists so the agent loop never waits on socket I/O: ``_send``
serialises and enqueues, and a per-connection writer encrypts and writes in
order.  These tests pin those two properties, plus the failure handling that
closes a broken connection and the ciphertext requirement for inbound frames.
"""

import asyncio
import json
from types import SimpleNamespace

from encre_agent.crypto import decrypt, encrypt
from encre_agent.protocol.handlers.base import HandlerBase
from encre_agent.protocol.handlers.connection import ConnectionState
from encre_agent.server.protocol import _CLIENT_MESSAGE_PARSERS, ClientPing, parse_client_message
from encre_agent.server.session_manager import FIRMIANA_SESSION_ID


class _FakeWs:
    """In-memory socket double that records frames and can simulate a slow or failing peer."""

    def __init__(self, delay: float = 0.0, fail: bool = False) -> None:
        self.frames: list[str] = []
        self.delay = delay
        self.fail = fail

    async def send(self, frame: str) -> None:
        await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("peer gone")
        self.frames.append(frame)


class _StubHandler(HandlerBase):
    """Binds just enough of HandlerBase to exercise ``_send`` and the writer loop."""

    def __init__(self, ws: _FakeWs) -> None:
        self.state = ConnectionState(ws=ws, ws_id="test")
        self.cancelled = 0

    def _connection_for(self, ws):  # noqa: ANN001
        return self.state

    def _cancel_current_task(self, state):  # noqa: ANN001
        self.cancelled += 1


def test_send_does_not_wait_for_socket_writes_and_preserves_order():
    """Enqueueing must return immediately and the writer must emit frames in order."""

    async def scenario() -> None:
        ws = _FakeWs(delay=0.2)
        stub = _StubHandler(ws)
        stub.state.writer_task = asyncio.create_task(stub._writer_loop(stub.state))

        loop = asyncio.get_running_loop()
        started = loop.time()
        for index in range(3):
            await stub._send(ws, "text_delta", text=str(index))
        enqueue_elapsed = loop.time() - started
        assert enqueue_elapsed < 0.1, "producers must not wait on the socket write"

        deadline = loop.time() + 3.0
        while len(ws.frames) < 3 and loop.time() < deadline:
            await asyncio.sleep(0.01)

        assert len(ws.frames) == 3
        assert stub.state.closed is False
        decoded = [json.loads(decrypt(frame)) for frame in ws.frames]
        assert [item["type"] for item in decoded] == ["text_delta"] * 3
        assert [item["text"] for item in decoded] == ["0", "1", "2"]
        assert all(not frame.startswith("{") for frame in ws.frames), "frames must be encrypted"

        stub.state.closed = True
        stub.state.writer_task.cancel()
        await asyncio.gather(stub.state.writer_task, return_exceptions=True)

    asyncio.run(scenario())


def test_writer_failure_closes_connection_and_cancels_run():
    """A writer error must close the connection, cancel the run, and reject further frames."""

    async def scenario() -> None:
        ws = _FakeWs(fail=True)
        stub = _StubHandler(ws)
        stub.state.writer_task = asyncio.create_task(stub._writer_loop(stub.state))

        await stub._send(ws, "finish", reason="done")
        await asyncio.gather(stub.state.writer_task, return_exceptions=True)

        assert stub.state.closed is True
        assert stub.cancelled == 1
        await stub._send(ws, "text_delta", text="ignored")
        assert stub.state.outbox.empty(), "a closed connection must not accept more frames"

    asyncio.run(scenario())


def test_slow_consumer_outbox_overflow_disconnects_without_blocking_producers():
    """A full outbox closes only the lagging connection (code 4408), never the producer."""

    class _SlowWs:
        def __init__(self) -> None:
            self.close_args: tuple[int, str] | None = None
            self.release = asyncio.Event()

        async def send(self, frame: str) -> None:
            await self.release.wait()

        async def close(self, code: int = 1000, reason: str = "") -> None:
            self.close_args = (code, reason)
            self.release.set()

    async def scenario() -> None:
        ws = _SlowWs()
        stub = _StubHandler(ws)
        stub.state.outbox = asyncio.Queue(maxsize=1)
        stub.state.writer_task = asyncio.create_task(stub._writer_loop(stub.state))

        await stub._send(ws, "text_delta", text="0")
        await asyncio.sleep(0.05)  # writer is now blocked in ws.send
        await stub._send(ws, "text_delta", text="1")  # fills the one-slot outbox

        loop = asyncio.get_running_loop()
        started = loop.time()
        await stub._send(ws, "text_delta", text="2")
        assert loop.time() - started < 0.5, "overflow must not wait on the slow socket"

        assert stub.state.closed is True
        assert ws.close_args == (4408, "outbox overflow")
        assert stub.cancelled == 1
        await asyncio.gather(stub.state.writer_task, return_exceptions=True)

    asyncio.run(scenario())


def test_fanout_encodes_shared_payload_once_for_all_connections(monkeypatch):
    """Broadcasts serialise once and deliver the same encoded frame to every outbox."""

    async def scenario() -> None:
        stub = _StubHandler(_FakeWs())
        second = ConnectionState(ws=_FakeWs(), ws_id="test2")
        stub._connections_state = SimpleNamespace(states=lambda: [stub.state, second])
        stub.state.writer_task = asyncio.create_task(stub._writer_loop(stub.state))
        second.writer_task = asyncio.create_task(stub._writer_loop(second))

        import encre_agent.protocol.handlers.base as base

        real = base.serialize_server_message
        calls = {"count": 0}

        def counting(msg_type: str, **kwargs):
            calls["count"] += 1
            return real(msg_type, **kwargs)

        monkeypatch.setattr(base, "serialize_server_message", counting)
        stub._fanout("plugin_changed", plugins=[{"name": "demo"}], warmup_complete=True)

        loop = asyncio.get_running_loop()
        deadline = loop.time() + 3.0
        while (not stub.state.ws.frames or not second.ws.frames) and loop.time() < deadline:
            await asyncio.sleep(0.01)

        assert calls["count"] == 1
        assert len(stub.state.ws.frames) == 1
        assert len(second.ws.frames) == 1
        first = json.loads(decrypt(stub.state.ws.frames[0]))
        other = json.loads(decrypt(second.ws.frames[0]))
        assert first == other
        assert first["type"] == "plugin_changed"
        assert first["plugins"] == [{"name": "demo"}]

        for state in (stub.state, second):
            state.closed = True
            state.writer_task.cancel()
            await asyncio.gather(state.writer_task, return_exceptions=True)

    asyncio.run(scenario())


def test_firmiana_run_frames_are_suppressed_but_proactive_messages_pass():
    """Firmiana is direct-send: model output/state never returns to the client."""

    async def scenario() -> None:
        ws = _FakeWs()
        stub = _StubHandler(ws)
        stub.state.writer_task = asyncio.create_task(stub._writer_loop(stub.state))

        await stub._send(ws, "text_delta", session_id=FIRMIANA_SESSION_ID, text="hidden answer")
        await stub._send(ws, "finish", session_id=FIRMIANA_SESSION_ID, reason="stop")
        await stub._send(
            ws,
            "session_ready",
            session_id=FIRMIANA_SESSION_ID,
            messages=[],
            request_id="req-firmiana",
        )
        await stub._send(
            ws,
            "firmiana_message",
            session_id=FIRMIANA_SESSION_ID,
            text="visible proactive note",
            kind="system",
        )
        await stub._send(ws, "text_delta", session_id="ordinary", text="visible answer")

        deadline = asyncio.get_running_loop().time() + 3.0
        while len(ws.frames) < 3 and asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.01)

        decoded = [json.loads(decrypt(frame)) for frame in ws.frames]
        assert [item["type"] for item in decoded] == ["session_ready", "firmiana_message", "text_delta"]
        assert decoded[0]["session_id"] == FIRMIANA_SESSION_ID
        assert decoded[0]["request_id"] == "req-firmiana"
        assert decoded[1]["text"] == "visible proactive note"
        assert decoded[2]["session_id"] == "ordinary"

        stub.state.closed = True
        stub.state.writer_task.cancel()
        await asyncio.gather(stub.state.writer_task, return_exceptions=True)

    asyncio.run(scenario())


def test_inbound_frames_require_ciphertext_after_handshake():
    """The handshake is not a one-off check: later plaintext frames are dropped."""

    plain = json.dumps({"type": "ping"})
    # Before the handshake (or on a permissive caller) plaintext still works.
    assert parse_client_message(plain) is not None
    # The server loop marks the connection encrypted after the first frame.
    assert parse_client_message(plain, require_encryption=True) is None
    assert parse_client_message("not-json", require_encryption=True) is None
    parsed = parse_client_message(encrypt(plain), require_encryption=True)
    assert type(parsed).__name__ == "ClientPing"


def test_client_parser_table_is_built_once():
    """``parse_client_message`` must not rebuild the ~120-entry map per frame."""

    assert isinstance(_CLIENT_MESSAGE_PARSERS, dict)
    assert _CLIENT_MESSAGE_PARSERS["ping"] is ClientPing
