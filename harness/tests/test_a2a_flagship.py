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

"""Offline flagship tests for the A2A interoperability adapter."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import subprocess
import sys
from types import SimpleNamespace

import httpx
import jsonschema
import pytest

from encre.a2a import (
    A2AArtifact,
    AgentCard,
    AgentSkill,
    Message,
    Task,
    TextPart,
)
from encre.capabilities import net as _net
from encre.a2a.client import A2AClient, A2AError, A2ARPCError
from encre.a2a.server import create_a2a_app

CARD_SCHEMA = {
    "type": "object",
    "required": [
        "name",
        "description",
        "url",
        "version",
        "capabilities",
        "skills",
        "defaultInputModes",
        "defaultOutputModes",
        "protocolVersion",
    ],
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "description": {"type": "string"},
        "url": {"type": "string"},
        "version": {"type": "string", "minLength": 1},
        "capabilities": {
            "type": "object",
            "properties": {"streaming": {"type": "boolean"}},
        },
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "name", "description", "tags"],
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "defaultInputModes": {"type": "array", "items": {"type": "string"}},
        "defaultOutputModes": {"type": "array", "items": {"type": "string"}},
        "protocolVersion": {"type": "string", "minLength": 1},
    },
}


def make_card() -> AgentCard:
    return AgentCard(
        name="Encre A2A Test Agent",
        description="Offline test agent for A2A conformance.",
        url="http://testserver/",
        version="1.2.3",
        capabilities={"streaming": True, "pushNotifications": False},
        skills=[
            AgentSkill(
                id="chat",
                name="Chat",
                description="Answer user prompts",
                tags=["chat", "text"],
            )
        ],
        defaultInputModes=["text/plain"],
        defaultOutputModes=["text/plain"],
        protocolVersion="0.3.0",
    )


def make_client(app, http_client: httpx.AsyncClient | None = None) -> A2AClient:
    if http_client is None:
        http_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )
    return A2AClient("http://testserver", http_client=http_client)


_requires_starlette = pytest.mark.skipif(
    importlib.util.find_spec("starlette") is None,
    reason="A2A server tests require optional starlette (install harness[a2a])",
)


def test_models_and_agent_card_schema():
    card = make_card()
    d = card.to_dict()
    jsonschema.validate(instance=d, schema=CARD_SCHEMA)
    assert AgentCard.from_dict(d).to_dict() == d

    part = TextPart(text="hi")
    assert part.to_dict() == {"kind": "text", "text": "hi"}
    msg = Message.from_dict(
        {
            "role": "user",
            "parts": [{"kind": "text", "text": "hi"}],
            "messageId": "m1",
            "contextId": "c1",
        }
    )
    assert msg.text == "hi"
    assert msg.to_dict()["messageId"] == "m1"

    task = Task(
        id="t1",
        contextId="c1",
        status={"state": "completed"},
        artifacts=[A2AArtifact(parts=[TextPart(text="answer")])],
    )
    td = task.to_dict()
    assert td["kind"] == "task"
    assert td["status"]["state"] == "completed"
    assert td["artifacts"][0]["parts"][0] == {"kind": "text", "text": "answer"}
    assert Task.from_dict(td).to_dict() == td


def test_lazy_package_loading_does_not_touch_core_loop():
    code = (
        "import sys; import encre; "
        "assert 'encre.a2a' not in sys.modules; "
        "import encre.a2a; "
        "assert 'encre.sdk' not in sys.modules; "
        "assert 'starlette.applications' not in sys.modules; "
        "from encre.a2a.server import create_agent_card, create_a2a_app; "
        "print('lazy-ok')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "lazy-ok" in proc.stdout


@_requires_starlette
def test_well_known_agent_card_and_blocking_roundtrip():
    asyncio.run(_well_known_agent_card_and_blocking_roundtrip())


async def _well_known_agent_card_and_blocking_roundtrip():
    received: list[tuple[str, str | None]] = []

    async def handler(text: str, context_id: str | None) -> str:
        received.append((text, context_id))
        return f"echo:{text}"

    app = create_a2a_app(handler, card=make_card())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http_client:
        resp = await http_client.get("/.well-known/agent-card.json")
        assert resp.status_code == 200
        body = resp.json()
        jsonschema.validate(instance=body, schema=CARD_SCHEMA)
        assert body["name"] == "Encre A2A Test Agent"
        assert body["skills"][0]["tags"] == ["chat", "text"]

        client = A2AClient("http://testserver", http_client=http_client)
        fetched_card = await client.get_agent_card()
        assert fetched_card["url"] == "http://testserver/"

        r1 = await client.send_message("hello", context_id="ctx-1")
        assert r1["kind"] == "task"
        assert r1["id"]
        assert r1["contextId"] == "ctx-1"
        assert r1["status"]["state"] == "completed"
        assert r1["status"]["message"]["role"] == "agent"
        assert r1["status"]["message"]["parts"][0] == {
            "kind": "text",
            "text": "echo:hello",
        }
        assert r1["artifacts"][0]["artifactId"]
        assert r1["artifacts"][0]["parts"] == [
            {"kind": "text", "text": "echo:hello"}
        ]

        r2 = await client.send_message("second turn", context_id=r1["contextId"])
        assert r2["contextId"] == "ctx-1"
        assert r2["id"] != r1["id"]
        assert received == [("hello", "ctx-1"), ("second turn", "ctx-1")]

        # contextId passed at params top level is also accepted.
        raw = await http_client.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": 99,
                "method": "message/send",
                "params": {
                    "contextId": "ctx-top-level",
                    "message": {
                        "role": "user",
                        "parts": [{"kind": "text", "text": "top"}],
                    },
                },
            },
        )
        assert raw.status_code == 200
        payload = raw.json()
        assert payload["jsonrpc"] == "2.0"
        assert payload["id"] == 99
        assert payload["result"]["contextId"] == "ctx-top-level"
        assert received[-1] == ("top", "ctx-top-level")

        got = await client.get_task(r1["id"])
        assert got["id"] == r1["id"]
        assert got["status"]["state"] == "completed"

        with pytest.raises(A2ARPCError) as exc_info:
            await client.get_task("does-not-exist")
        assert exc_info.value.code == -32001

        with pytest.raises(A2ARPCError) as exc_info2:
            await client.cancel_task("does-not-exist")
        assert exc_info2.value.code == -32001


@_requires_starlette
def test_nonblocking_send_and_tasks_get_polling():
    asyncio.run(_nonblocking_send_and_tasks_get_polling())


async def _nonblocking_send_and_tasks_get_polling():
    async def handler(text: str, context_id: str | None) -> dict:
        await asyncio.sleep(0.15)
        return {"text": f"done:{text}"}

    app = create_a2a_app(handler, card=make_card().to_dict())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http_client:
        client = A2AClient("http://testserver", http_client=http_client)
        initial = await client.send_message("job", context_id="ctx-async", blocking=False)
        assert initial["status"]["state"] in ("submitted", "working")
        assert initial["contextId"] == "ctx-async"

        deadline = asyncio.get_running_loop().time() + 5.0
        current = initial
        while current["status"]["state"] in ("submitted", "working"):
            assert asyncio.get_running_loop().time() < deadline
            await asyncio.sleep(0.02)
            current = await client.get_task(initial["id"])

        assert current["status"]["state"] == "completed"
        assert current["contextId"] == "ctx-async"
        assert current["artifacts"][0]["parts"][0]["text"] == "done:job"


@_requires_starlette
def test_send_and_wait_auto_polling_and_timeout():
    asyncio.run(_send_and_wait_auto_polling_and_timeout())


async def _send_and_wait_auto_polling_and_timeout():
    calls = {"get": 0}

    async def handler(text: str, context_id: str | None) -> str:
        if text == "hang":
            await asyncio.sleep(10)
            return "never"
        await asyncio.sleep(0.12)
        return f"polled:{text}"

    app = create_a2a_app(handler, card=make_card())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http_client:
        client = A2AClient("http://testserver", http_client=http_client)
        orig_get = client.get_task

        async def counting_get(task_id: str):
            calls["get"] += 1
            return await orig_get(task_id)

        client.get_task = counting_get  # type: ignore[method-assign]
        task = await client.send_and_wait(
            "work", poll_interval=0.01, timeout=5.0, context_id="ctx-poll"
        )
        assert task["status"]["state"] == "completed"
        assert task["contextId"] == "ctx-poll"
        assert task["artifacts"][0]["parts"][0]["text"] == "polled:work"
        assert calls["get"] >= 1

        client.get_task = orig_get  # type: ignore[method-assign]
        # Capture task id from background store to clean it up after timeout.
        task_id_seen: list[str] = []

        def fake_note() -> None:
            for t in app.state.a2a_tasks.list_tasks():
                tid = t.id
                if t.status.state == "working":
                    task_id_seen.append(tid)

        with pytest.raises(TimeoutError):
            await client.send_and_wait(
                "hang", poll_interval=0.02, timeout=0.15, context_id="ctx-slow"
            )
        fake_note()
        assert task_id_seen
        for tid in task_id_seen:
            canceled = await client.cancel_task(tid)
            assert canceled["status"]["state"] == "canceled"


@_requires_starlette
def test_message_stream_sse_events():
    asyncio.run(_message_stream_sse_events())


async def _message_stream_sse_events():
    async def handler(text: str, context_id: str | None) -> str:
        await asyncio.sleep(0.02)
        return f"streamed:{text}"

    app = create_a2a_app(handler, card=make_card())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http_client:
        raw = await http_client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": "rpc-1",
                "method": "message/stream",
                "params": {
                    "message": {
                        "role": "user",
                        "parts": [{"kind": "text", "text": "raw"}],
                    }
                },
            },
            headers={"Accept": "text/event-stream"},
        )
        assert raw.status_code == 200
        assert raw.headers["content-type"].startswith("text/event-stream")
        raw_events = [
            json.loads(line[len("data:") :].strip())
            for line in raw.text.splitlines()
            if line.startswith("data:")
        ]
        assert raw_events[0]["kind"] == "status-update"
        assert raw_events[0]["status"]["state"] == "working"
        assert raw_events[0]["final"] is False
        assert raw_events[-1]["final"] is True
        assert raw_events[-1]["status"]["state"] == "completed"

        client = A2AClient("http://testserver", http_client=http_client)
        events = [
            ev
            async for ev in client.stream_message("stream me", context_id="ctx-sse")
        ]
        assert len(events) >= 3
        assert events[0]["kind"] == "status-update"
        assert events[0]["status"]["state"] == "working"
        assert events[0]["final"] is False
        assert events[0]["contextId"] == "ctx-sse"
        assert events[0]["taskId"]

        artifact_events = [e for e in events if e.get("kind") == "artifact-update"]
        assert artifact_events
        assert artifact_events[0]["taskId"] == events[0]["taskId"]
        assert artifact_events[0]["contextId"] == "ctx-sse"
        assert artifact_events[0]["artifact"]["artifactId"]
        assert artifact_events[0]["artifact"]["parts"] == [
            {"kind": "text", "text": "streamed:stream me"}
        ]

        final = events[-1]
        assert final["kind"] == "status-update"
        assert final["final"] is True
        assert final["status"]["state"] == "completed"
        assert final["taskId"] == events[0]["taskId"]

        stored = await client.get_task(final["taskId"])
        assert stored["status"]["state"] == "completed"
        assert stored["artifacts"][0]["parts"][0]["text"] == "streamed:stream me"


@_requires_starlette
def test_cancel_running_task():
    asyncio.run(_cancel_running_task())


async def _cancel_running_task():
    started = asyncio.Event()
    canceled_in_handler = asyncio.Event()

    async def handler(text: str, context_id: str | None) -> str:
        started.set()
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            canceled_in_handler.set()
            raise
        return "should-not-reach"

    app = create_a2a_app(handler, card=make_card())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http_client:
        client = A2AClient("http://testserver", http_client=http_client)
        initial = await client.send_message(
            "sleep forever", blocking=False, context_id="ctx-cancel"
        )
        await asyncio.wait_for(started.wait(), timeout=3.0)

        canceled = await asyncio.wait_for(
            client.cancel_task(initial["id"]), timeout=3.0
        )
        assert canceled["status"]["state"] == "canceled"
        assert canceled["id"] == initial["id"]
        assert canceled["contextId"] == "ctx-cancel"

        await asyncio.wait_for(canceled_in_handler.wait(), timeout=2.0)
        fetched = await client.get_task(initial["id"])
        assert fetched["status"]["state"] == "canceled"


@_requires_starlette
def test_sdk_factory_default_handler_path():
    asyncio.run(_sdk_factory_default_handler_path())


async def _sdk_factory_default_handler_path():
    closed = {"value": False}

    class FakeSDK:
        async def collect(self, prompt: str):
            return SimpleNamespace(text=f"sdk:{prompt}")

        async def aclose(self) -> None:
            closed["value"] = True

    app = create_a2a_app(
        None, card=make_card(), sdk_factory=lambda: FakeSDK()
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as http_client:
            client = A2AClient("http://testserver", http_client=http_client)
            out = await client.send_and_wait("hi from sdk", timeout=5.0)
            assert out["status"]["state"] == "completed"
            assert out["artifacts"][0]["parts"][0]["text"] == "sdk:hi from sdk"
    assert closed["value"] is True


@_requires_starlette
def test_default_transport_uses_net_seam(monkeypatch):
    asyncio.run(_default_transport_uses_net_seam(monkeypatch))


async def _default_transport_uses_net_seam(monkeypatch):
    async def handler(text: str, context_id: str | None) -> str:
        return f"net-seam:{text}"

    app = create_a2a_app(handler, card=make_card())
    calls: list[tuple[str, str]] = []

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as bridge:

        async def fake_request(method: str, url: str, **kwargs):
            calls.append((method, url))
            path = url.replace("http://testserver", "") or "/"
            headers = dict(kwargs.get("headers") or {})
            body = None
            if kwargs.get("json_body") is not None:
                body = json.dumps(kwargs["json_body"]).encode("utf-8")
            resp = await bridge.request(method, path, content=body, headers=headers)
            return _net.Response(
                status=resp.status_code,
                url=str(resp.url),
                headers=dict(resp.headers),
                body=resp.content,
            )

        monkeypatch.setattr(_net, "request", fake_request)
        async with A2AClient("http://testserver") as client:
            card = await client.get_agent_card()
            assert card["name"] == "Encre A2A Test Agent"

            task = await client.send_message("hello", context_id="ctx-net")
            assert task["status"]["state"] == "completed"
            assert task["artifacts"][0]["artifactId"]
            assert task["artifacts"][0]["parts"][0]["text"] == "net-seam:hello"

            fetched = await client.get_task(task["id"])
            assert fetched["id"] == task["id"]

            events = [
                ev
                async for ev in client.stream_message("stream", context_id="ctx-net-sse")
            ]
            assert events[0]["kind"] == "status-update"
            assert events[-1]["final"] is True
            assert client.last_context_id == "ctx-net-sse"

            async def not_found(method: str, url: str, **kwargs):
                return _net.Response(status=404, url=url, body=b"missing")

            monkeypatch.setattr(_net, "request", not_found)
            with pytest.raises(A2AError):
                await A2AClient("http://testserver").get_agent_card()

    methods_urls = {(m, u) for m, u in calls}
    assert ("GET", "http://testserver/.well-known/agent-card.json") in methods_urls
