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

"""Offline flagship tests for production-grade A2A features."""

from __future__ import annotations

import asyncio
import importlib.util

import httpx
import pytest

from encre.a2a import (
    A2ABearerAuth,
    A2AClient,
    A2AError,
    A2ARPCError,
    AgentCard,
    AgentSkill,
    DataPart,
    FilePart,
    FileA2ATaskStore,
    PushNotificationConfig,
    Task,
    TaskStatus,
    TextPart,
    create_a2a_app,
)
from encre.a2a.models import Message

_requires_starlette = pytest.mark.skipif(
    importlib.util.find_spec("starlette") is None,
    reason="A2A server tests require optional starlette (install harness[a2a])",
)


def make_card() -> AgentCard:
    return AgentCard(
        name="Encre Production A2A Agent",
        description="Production-path test agent.",
        url="http://testserver/",
        version="2.0.0",
        capabilities={
            "streaming": True,
            "pushNotifications": True,
            "stateTransitionHistory": True,
        },
        skills=[
            AgentSkill(
                id="chat",
                name="Chat",
                description="Answer prompts",
                tags=["chat"],
            )
        ],
        defaultInputModes=["text/plain"],
        defaultOutputModes=["text/plain"],
        protocolVersion="0.3.0",
        supportsAuthenticatedExtendedCard=True,
        securitySchemes={"bearer": {"type": "http", "scheme": "bearer"}},
        security=[{"bearer": []}],
    )


def client_for(app) -> A2AClient:
    http = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )
    return A2AClient("http://testserver", http_client=http)


def test_extended_models_roundtrip():
    file_part = FilePart(
        file={"uri": "https://files.test/a.pdf", "mimeType": "application/pdf"},
        metadata={"source": "upload"},
    )
    data_part = DataPart(data={"answer": 42, "nested": [1, 2]})
    msg = Message(
        role="user",
        parts=[TextPart(text="hi"), file_part, data_part],
        messageId="m-ext",
    )
    wire = msg.to_dict()
    assert wire["parts"][1]["kind"] == "file"
    assert wire["parts"][2]["data"]["answer"] == 42
    assert Message.from_dict(wire).to_dict() == wire

    cfg = PushNotificationConfig(url="https://hooks.test/a2a", token="t", id="cfg-1")
    assert PushNotificationConfig.from_dict(cfg.to_dict()).to_dict() == cfg.to_dict()

    card = make_card().to_dict()
    assert card["supportsAuthenticatedExtendedCard"] is True
    assert card["securitySchemes"]["bearer"]["scheme"] == "bearer"
    assert AgentCard.from_dict(card).to_dict() == card


@_requires_starlette
def test_file_store_persistence_resubscribe_and_restart_recovery(tmp_path):
    asyncio.run(_file_store_persistence_resubscribe_and_restart_recovery(tmp_path))


async def _file_store_persistence_resubscribe_and_restart_recovery(tmp_path):
    store_dir = tmp_path / "a2a-store"

    async def handler(text: str, context_id: str | None) -> str:
        await asyncio.sleep(0.02)
        return f"durable:{text}"

    app1 = create_a2a_app(handler, card=make_card(), store=FileA2ATaskStore(store_dir))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app1), base_url="http://testserver"
    ) as http:
        client1 = A2AClient("http://testserver", http_client=http)
        task = await client1.send_message("persist", context_id="ctx-file")
        assert task["status"]["state"] == "completed"
        task_id = task["id"]
        await client1.set_push_notification_config(
            task_id, "https://hooks.test/persist", token="secret", config_id="cfg-p"
        )
        events = [ev async for ev in client1.resubscribe(task_id)]
        assert events[0]["kind"] == "status-update"
        assert events[0]["status"]["state"] == "working"
        assert events[-1]["final"] is True
        assert events[-1]["status"]["state"] == "completed"
        assert events[-1]["eventId"]
        filtered = [
            ev
            async for ev in client1.resubscribe(
                task_id, last_event_id=events[-2]["eventId"]
            )
        ]
        assert len(filtered) == 1
        assert filtered[0]["status"]["state"] == "completed"

    # A brand-new app/store instance reads the same durable task and config.
    store2 = FileA2ATaskStore(store_dir)
    app2 = create_a2a_app(handler, card=make_card(), store=store2)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app2), base_url="http://testserver"
    ) as http2:
        client2 = A2AClient("http://testserver", http_client=http2)
        restored = await client2.get_task(task_id)
        assert restored["status"]["state"] == "completed"
        assert restored["artifacts"][0]["parts"][0]["text"] == "durable:persist"
        restored_events = [ev async for ev in client2.resubscribe(task_id)]
        assert restored_events[-1]["final"] is True
        configs = await client2.list_push_notification_configs(task_id)
        assert configs[0]["url"] == "https://hooks.test/persist"

    # A task left in a non-terminal state is failed on the next startup.
    interrupted = Task(
        id="interrupted-1",
        contextId="ctx-old",
        status=TaskStatus(state="working"),
        history=[
            Message(
                role="user",
                parts=[TextPart(text="was running")],
                messageId="m-old",
            )
        ],
        artifacts=[],
    )
    store2.save(interrupted)
    app3 = create_a2a_app(handler, card=make_card(), store=FileA2ATaskStore(store_dir))
    async with app3.router.lifespan_context(app3):
        recovered = FileA2ATaskStore(store_dir).get("interrupted-1")
        assert recovered is not None
        assert recovered.status.state == "failed"
        assert recovered.status.message is not None
        assert "restart" in recovered.status.message.text.lower()


@_requires_starlette
def test_bearer_auth_and_authenticated_extended_card(monkeypatch):
    asyncio.run(_bearer_auth_and_authenticated_extended_card(monkeypatch))


async def _bearer_auth_and_authenticated_extended_card(monkeypatch):
    monkeypatch.setenv("ENCRE_TEST_A2A_SERVER_TOKEN", "top-secret-token")

    async def handler(text: str, context_id: str | None) -> str:
        return f"secure:{text}"

    public_card = AgentCard.from_dict(make_card().to_dict())
    extended = AgentCard.from_dict(make_card().to_dict())
    extended.description = "Authenticated extended description"
    app = create_a2a_app(
        handler,
        card=public_card,
        extended_card=extended,
        auth={"type": "bearer", "token_env": "ENCRE_TEST_A2A_SERVER_TOKEN"},
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http:
        card_resp = await http.get("/.well-known/agent-card.json")
        assert card_resp.status_code == 200
        assert card_resp.json()["description"] == "Production-path test agent."

        unauthorized_rpc = await http.post(
            "/",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tasks/get",
                "params": {"id": "x"},
            },
        )
        assert unauthorized_rpc.status_code == 401
        assert unauthorized_rpc.headers["www-authenticate"].startswith("Bearer")

        unauthorized_ext = await http.get("/.well-known/agent-card-extended.json")
        assert unauthorized_ext.status_code == 401

        anon_client = A2AClient("http://testserver", http_client=http)
        with pytest.raises(A2AError):
            await anon_client.send_message("blocked")

        monkeypatch.setenv("ENCRE_TEST_A2A_CLIENT_TOKEN", "top-secret-token")
        client = A2AClient(
            "http://testserver",
            http_client=http,
            auth={"type": "bearer", "token_env": "ENCRE_TEST_A2A_CLIENT_TOKEN"},
        )
        task = await client.send_message("allowed")
        assert task["status"]["state"] == "completed"
        assert task["artifacts"][0]["parts"][0]["text"] == "secure:allowed"

        fetched_extended = await client.get_authenticated_extended_card()
        assert fetched_extended["description"] == "Authenticated extended description"

    verifier = A2ABearerAuth(token="abc")
    assert await verifier.verify("Bearer abc") is True
    assert await verifier.verify("Bearer nope") is False
    assert await verifier.verify(None) is False


@_requires_starlette
def test_oauth2_client_credentials_refresh_on_401(monkeypatch):
    asyncio.run(_oauth2_client_credentials_refresh_on_401(monkeypatch))


async def _oauth2_client_credentials_refresh_on_401(monkeypatch):
    monkeypatch.setenv("ENCRE_TEST_A2A_CLIENT_ID", "client-id")
    monkeypatch.setenv("ENCRE_TEST_A2A_CLIENT_SECRET", "client-secret")
    state = {"tokens": 0, "accepted": set(), "forms": []}

    async def handler(text: str, context_id: str | None) -> str:
        return f"oauth:{text}"

    # The server accepts every token except the first issued one, forcing one
    # refresh after a 401.
    app = create_a2a_app(
        handler,
        card=make_card(),
        auth=lambda token: token in state["accepted"],
    )
    asgi = httpx.ASGITransport(app=app)

    async def routed(request: httpx.Request) -> httpx.Response:
        if request.url.host == "auth.test":
            from urllib.parse import parse_qs

            form = parse_qs(request.content.decode())
            state["forms"].append(form)
            state["tokens"] += 1
            token = f"token-{state['tokens']}"
            if token != "token-1":
                state["accepted"].add(token)
            return httpx.Response(
                200,
                json={"access_token": token, "token_type": "Bearer", "expires_in": 3600},
            )
        return await asgi.handle_async_request(request)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(routed), base_url="http://testserver"
    ) as http:
        client = A2AClient(
            "http://testserver",
            http_client=http,
            auth={
                "type": "oauth2",
                "token_url": "https://auth.test/token",
                "client_id_env": "ENCRE_TEST_A2A_CLIENT_ID",
                "client_secret_env": "ENCRE_TEST_A2A_CLIENT_SECRET",
            },
        )
        task = await client.send_message("oauth-hello")
        assert task["status"]["state"] == "completed"
        assert task["artifacts"][0]["parts"][0]["text"] == "oauth:oauth-hello"

    assert state["tokens"] == 2
    first_form = state["forms"][0]
    assert first_form["grant_type"] == ["client_credentials"]
    assert first_form["client_id"] == ["client-id"]
    assert first_form["client_secret"] == ["client-secret"]


@_requires_starlette
def test_push_notification_config_crud_and_delivery():
    asyncio.run(_push_notification_config_crud_and_delivery())


async def _push_notification_config_crud_and_delivery():
    sent: list[tuple[PushNotificationConfig, dict]] = []

    async def handler(text: str, context_id: str | None) -> str:
        await asyncio.sleep(0.08)
        return f"pushed:{text}"

    async def sender(config: PushNotificationConfig, payload: dict) -> None:
        sent.append((config, payload))

    app = create_a2a_app(handler, card=make_card(), push_sender=sender)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http:
        client = A2AClient("http://testserver", http_client=http)
        initial = await client.send_message(
            "notify",
            context_id="ctx-push",
            blocking=False,
            push_notification_config={
                "url": "https://hooks.test/one",
                "token": "initial-token",
                "id": "cfg-1",
            },
        )
        task_id = initial["id"]
        second = await client.set_push_notification_config(
            task_id,
            "https://hooks.test/two",
            token="second-token",
            config_id="cfg-2",
        )
        assert second["id"] == "cfg-2"
        configs = await client.list_push_notification_configs(task_id)
        assert {cfg["id"] for cfg in configs} == {"cfg-1", "cfg-2"}
        fetched = await client.get_push_notification_config(task_id, "cfg-2")
        assert fetched["token"] == "second-token"
        deleted = await client.delete_push_notification_config(task_id, "cfg-2")
        assert deleted["deleted"] is True
        with pytest.raises(A2ARPCError) as exc_info:
            await client.get_push_notification_config(task_id, "cfg-2")
        assert exc_info.value.code == -32001

        deadline = asyncio.get_running_loop().time() + 3.0
        while asyncio.get_running_loop().time() < deadline:
            if any(p["status"]["state"] == "completed" for _c, p in sent):
                break
            await asyncio.sleep(0.02)

    completed = [
        (cfg, payload)
        for cfg, payload in sent
        if payload["status"]["state"] == "completed"
    ]
    assert completed
    cfg, payload = completed[-1]
    assert cfg.id == "cfg-1"
    assert cfg.token == "initial-token"
    assert payload["id"] == task_id
    assert payload["artifacts"][0]["parts"][0]["text"] == "pushed:notify"


@_requires_starlette
def test_structured_parts_and_unknown_method_error():
    asyncio.run(_structured_parts_and_unknown_method_error())


async def _structured_parts_and_unknown_method_error():
    seen: list[tuple[str, str | None]] = []

    async def handler(text: str, context_id: str | None) -> str:
        seen.append((text, context_id))
        return "ok"

    app = create_a2a_app(handler, card=make_card())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http:
        client = A2AClient("http://testserver", http_client=http)
        parts = [
            {"kind": "text", "text": "describe this"},
            {"kind": "file", "file": {"uri": "https://files.test/a.png"}},
            {"kind": "data", "data": {"x": 1}},
        ]
        task = await client.send_message(parts=parts, context_id="ctx-parts")
        assert task["status"]["state"] == "completed"
        assert seen == [("describe this", "ctx-parts")]
        history = task["history"]
        assert history[0]["parts"][1] == parts[1]
        assert history[0]["parts"][2] == parts[2]

        raw = await http.post(
            "/",
            json={"jsonrpc": "2.0", "id": 7, "method": "nope/method", "params": {}},
        )
        assert raw.json()["error"]["code"] == -32601