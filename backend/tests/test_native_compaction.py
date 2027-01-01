#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.

from __future__ import annotations

"""Provider-native compaction contract, replay, and engine integration."""

import json

import httpx

from encre.backends.google import GoogleBackend
from encre.backends.anthropic import AnthropicBackend
from encre.backends.base import (
    NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
    NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
    BaseBackend,
    NativeCompaction,
)
from encre.backends.openai import OpenAIBackend
from encre.backends.openai_compatible import OpenAICompatibleBackend
from encre.backends.provider_local import LocalBackend
from encre.backends.provider_ollama import OllamaBackend
from encre.backends.provider_profile import ProviderProfile, ProfileBackend
from encre.compact.engine import CompactEngine
from encre.utils.types import BackendFinish, BackendText


def _anthropic_client(handler):
    return httpx.AsyncClient(
        base_url="https://api.anthropic.com/v1",
        transport=httpx.MockTransport(handler),
    )


# ── Anthropic on-demand compaction ──────────────────────────────────


async def test_anthropic_native_compact_uses_on_demand_api_and_keeps_block():
    captured: dict = {}
    signed_block = {
        "type": "compaction",
        "content": "server summary",
        "signature": "sig_abc",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content.decode("utf-8"))
        captured["beta"] = request.headers.get("anthropic-beta")
        return httpx.Response(200, json={
            "id": "msg_1",
            "content": [signed_block],
            "stop_reason": "compaction",
            "usage": {"input_tokens": 1000, "output_tokens": 200},
        })

    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    await backend._client.aclose()
    backend._client = _anthropic_client(handler)
    tools = [{"name": "bash", "description": "run", "input_schema": {"type": "object"}}]
    try:
        result = await backend.native_compact(
            [
                {"role": "system", "content": "sys prompt"},
                {"role": "user", "content": "hello"},
            ],
            max_tokens=2048,
            tools=tools,
        )
    finally:
        await backend._client.aclose()

    assert result is not None
    assert result.is_valid()
    assert result.summary == "server summary"
    assert result.protocol == NATIVE_COMPACTION_PROTOCOL_ANTHROPIC
    assert result.scope == backend.native_compaction_scope()
    assert result.block == signed_block
    assert result.response_id == "msg_1"
    assert "prefix_fingerprint" in result.meta
    assert backend.supports_native_compaction() is True

    assert captured["path"].endswith("/v1/messages")
    assert captured["beta"] == "compact-2026-09-04"
    body = captured["body"]
    assert body["compaction"] == {"type": "summarize"}
    assert "context_management" not in body
    assert "stream" not in body
    assert body["max_tokens"] >= 16000
    assert body["system"] == "sys prompt"
    assert body["tools"] == tools
    assert body["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "hello"}]},
    ]


async def test_anthropic_native_compact_rejects_unsigned_or_failed_response():
    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    await backend._client.aclose()

    backend._client = _anthropic_client(
        lambda request: httpx.Response(400, json={"error": "bad"})
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()

    backend._client = _anthropic_client(
        lambda request: httpx.Response(200, json={
            "content": [{"type": "compaction", "content": "summary only"}],
        })
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()


def test_anthropic_projection_replays_signed_block_first_and_scopes_it():
    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    scope = backend.native_compaction_scope()
    block = {"type": "compaction", "content": "summary", "signature": "sig_1"}
    record = {
        "protocol": NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
        "scope": scope,
        "summary": "summary",
        "block": block,
    }
    checkpoint = {
        "role": "user",
        "content": "fallback summary text",
        "is_compact_summary": True,
        "native_compaction": record,
    }
    projected = backend._project_messages(
        [checkpoint, {"role": "user", "content": "next request"}],
        native_scope=scope,
    )
    assert projected == [
        {"role": "assistant", "content": [block]},
        {"role": "user", "content": [{"type": "text", "text": "next request"}]},
    ]

    foreign = backend._project_messages(
        [checkpoint],
        native_scope="anthropic|other|https://other.example",
    )
    # Foreign checkpoint is never sent as opaque provider state; the readable
    # fallback content is projected as an ordinary user message instead.
    assert foreign[0]["role"] == "user"
    assert "fallback summary text" in str(foreign[0]["content"])

    headers = backend._anthropic_headers(betas=["compact-2026-09-04"])
    assert headers["anthropic-beta"] == "compact-2026-09-04"


def test_anthropic_headers_merge_cache_and_compaction_betas():
    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    headers = backend._anthropic_headers(
        betas=["context-management-2025-06-27", "compact-2026-09-04"],
    )
    assert headers["anthropic-beta"] == (
        "context-management-2025-06-27,compact-2026-09-04"
    )


async def test_anthropic_recompaction_drops_kept_thinking_when_prefix_changes():
    old_block = {"type": "compaction", "content": "old summary", "signature": "old_sig"}
    new_block = {"type": "compaction", "content": "new summary", "signature": "new_sig"}
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"id": "msg_new", "content": [new_block]})

    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    await backend._client.aclose()
    backend._client = _anthropic_client(handler)
    old_tools = [{"name": "old_tool", "input_schema": {"type": "object"}}]
    new_tools = [{"name": "new_tool", "input_schema": {"type": "object"}}]
    old_fp = backend._anthropic_prefix_fingerprint("sys prompt", old_tools)
    checkpoint = {
        "role": "user",
        "content": "old summary",
        "is_compact_summary": True,
        "native_compaction": {
            "protocol": NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
            "scope": backend.native_compaction_scope(),
            "block": old_block,
            "meta": {"prefix_fingerprint": old_fp},
        },
    }
    messages = [
        {"role": "system", "content": "sys prompt"},
        checkpoint,
        {
            "role": "assistant",
            "content": "kept answer",
            "reasoning_blocks": [{"text": "kept thought", "signature": "think_sig"}],
        },
        {"role": "user", "content": "next"},
    ]
    try:
        mismatch = await backend.native_compact(messages, tools=new_tools)
        matched = await backend.native_compact(messages, tools=old_tools)
    finally:
        await backend._client.aclose()

    assert mismatch is not None and matched is not None
    mismatch_body, matched_body = captured_bodies
    assert mismatch_body["messages"][0] == {
        "role": "assistant", "content": [old_block],
    }
    mismatch_blocks = [
        block
        for msg in mismatch_body["messages"]
        for block in (msg.get("content") if isinstance(msg.get("content"), list) else [])
    ]
    assert all(block.get("type") != "thinking" for block in mismatch_blocks)
    matched_blocks = [
        block
        for msg in matched_body["messages"]
        for block in (msg.get("content") if isinstance(msg.get("content"), list) else [])
    ]
    assert any(
        block.get("type") == "thinking" and block.get("signature") == "think_sig"
        for block in matched_blocks
    )


# ── OpenAI Responses compaction ─────────────────────────────────────


async def test_openai_responses_native_compact_requests_endpoint_and_keeps_items():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={
            "id": "resp_compact",
            "object": "response.compaction",
            "output": [
                {
                    "type": "message",
                    "role": "developer",
                    "content": [{"type": "input_text", "text": "retained developer item"}],
                },
                {
                    "type": "compaction",
                    "id": "cmp_1",
                    "encrypted_content": "enc_payload",
                },
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "kept"}],
                },
            ],
            "usage": {"input_tokens": 1200, "output_tokens": 80},
        })

    backend = OpenAIBackend(
        api_key="k", base_url="https://api.openai.com/v1", model="gpt-5",
        protocol="openai-responses",
    )
    backend._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    tools = [{
        "type": "function",
        "function": {"name": "bash", "description": "run", "parameters": {"type": "object"}},
    }]
    try:
        result = await backend.native_compact(
            [
                {"role": "system", "content": "sys prompt"},
                {"role": "user", "content": "old"},
            ],
            tools=tools,
        )
    finally:
        await backend._client.aclose()

    assert result is not None
    assert result.is_valid()
    assert result.protocol == NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES
    assert result.scope == backend.native_compaction_scope()
    assert result.summary == ""
    assert result.response_id == "resp_compact"
    assert len(result.output_items) == 3
    assert result.output_items[0]["role"] == "developer"
    assert result.output_items[1]["type"] == "compaction"
    assert result.output_items[1]["encrypted_content"] == "enc_payload"
    assert result.output_items[2]["role"] == "assistant"
    assert backend.supports_native_compaction() is True

    assert captured["path"].endswith("/responses/compact")
    body = captured["body"]
    assert body["model"] == "gpt-5"
    assert body["instructions"] == "sys prompt"
    assert body["input"] == [{
        "type": "message",
        "role": "user",
        "content": [{"type": "input_text", "text": "old"}],
    }]
    assert body["tools"][0]["name"] == "bash"
    for forbidden in ("temperature", "max_output_tokens", "stream", "tool_choice"):
        assert forbidden not in body


async def test_openai_responses_native_compact_unavailable_or_malformed():
    backend = OpenAIBackend(
        api_key="k", base_url="https://api.openai.com/v1", model="gpt-5",
        protocol="openai-responses",
    )
    backend._client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(404, json={}))
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()

    backend._client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={
            "object": "response.compaction",
            "output": [{"type": "message", "role": "assistant", "content": []}],
        }))
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()

    chat_backend = OpenAIBackend(
        api_key="k", base_url="https://api.openai.com/v1", model="gpt-5",
        protocol="openai-chat",
    )
    assert chat_backend.supports_native_compaction() is False
    assert await chat_backend.native_compact([{"role": "user", "content": "x"}]) is None


def test_openai_responses_projection_replays_checkpoint_items_and_scopes_them():
    backend = OpenAIBackend(
        api_key="k", base_url="https://api.openai.com/v1", model="gpt-5",
        protocol="openai-responses",
    )
    scope = backend.native_compaction_scope()
    output_items = [
        {"type": "compaction", "id": "cmp_1", "encrypted_content": "enc_payload"},
        {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "kept"}]},
    ]
    checkpoint = {
        "role": "user",
        "content": "provider-native checkpoint note",
        "is_compact_summary": True,
        "native_compaction": {
            "protocol": NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
            "scope": scope,
            "output_items": output_items,
        },
    }
    data = backend._build_responses_request_data(
        [
            {"role": "system", "content": "sys"},
            checkpoint,
            {"role": "user", "content": "next"},
        ],
    )
    assert data["instructions"] == "sys"
    assert data["input"][:2] == output_items
    assert data["input"][2]["role"] == "user"
    assert data["input"][2]["content"][0]["text"] == "next"
    assert "native_compaction" not in json.dumps(data)

    foreign_checkpoint = {
        "role": "user",
        "content": "provider-native checkpoint note",
        "is_compact_summary": True,
        "native_compaction": {
            "protocol": NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
            "scope": "openai-responses|other-provider|https://other.example/v1",
            "output_items": output_items,
        },
    }
    foreign_data = backend._build_responses_request_data([foreign_checkpoint])
    dumped = json.dumps(foreign_data)
    assert "enc_payload" not in dumped
    assert "provider-native checkpoint note" in dumped


# ── Compact engine integration ──────────────────────────────────────


class _FakeNativeBackend(BaseBackend):
    def __init__(self, result=None, *, fallback_text: str = ""):
        self.native_calls = 0
        self.native_inputs: list[list[dict]] = []
        self.native_tools: list[list[dict] | None] = []
        self.result = result
        self.fallback_text = fallback_text
        self.chat_calls = 0

    def supports_native_compaction(self) -> bool:
        return True

    async def native_compact(self, messages, *, max_tokens=4096, tools=None):
        self.native_calls += 1
        self.native_inputs.append([dict(m) for m in messages])
        self.native_tools.append(tools)
        return self.result

    async def chat(self, messages=None, tools=None, **kwargs):
        self.chat_calls += 1
        yield BackendText(text=self.fallback_text)
        yield BackendFinish(reason="stop")

    def supports_tool_calling(self):
        return True

    def supports_prompt_caching(self):
        return False

    def context_window_size(self):
        return 200_000


class _FakeNonNativeBackend(_FakeNativeBackend):
    def supports_native_compaction(self) -> bool:
        return False


def _checkpoint_result():
    block = {
        "type": "compaction",
        "content": "provider summary",
        "signature": "sig_xyz",
    }
    return NativeCompaction(
        summary="provider summary",
        protocol=NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
        scope="fake|test|https://example.test",
        block=block,
        meta={"prefix_fingerprint": "fp"},
    )


def _sample_conversation():
    return [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "first request " + "a" * 400},
        {"role": "assistant", "content": "first answer " + "b" * 400},
        {"role": "user", "content": "current request"},
    ]


async def test_engine_uses_native_compaction_and_keeps_current_turn_tail():
    result = _checkpoint_result()
    backend = _FakeNativeBackend(result)
    engine = CompactEngine()
    tools = [{"type": "function", "function": {"name": "bash"}}]
    compacted = await engine.compact(
        _sample_conversation(),
        backend=backend,
        tools=tools,
    )
    assert backend.native_calls == 1
    assert backend.chat_calls == 0
    assert backend.native_tools == [tools]
    # Native input excludes the current user turn kept verbatim in the tail.
    assert [m["role"] for m in backend.native_inputs[0]] == [
        "system", "user", "assistant",
    ]
    assert compacted is not None
    assert compacted[0]["role"] == "system"
    checkpoint_msg = compacted[1]
    assert checkpoint_msg["is_compact_summary"] is True
    assert checkpoint_msg["native_compaction"]["block"] == result.block
    assert compacted[-1]["content"] == "current request"


async def test_engine_falls_back_to_local_summary_when_native_fails():
    fallback = (
        "1. Primary Request and Intent\nFix the login bug.\n\n"
        "2. Key Technical Concepts\nPython.\n\n"
        "3. Files and Code Sections\nlogin.py.\n\n"
        "4. Errors and Fixes\nNone.\n\n"
        "5. Problem Solving\nDebugged.\n\n"
        "6. All User Messages\nFix login.\n\n"
        "7. Pending Tasks\nRun tests.\n\n"
        "8. Current Work\nReviewing login.py.\n\n"
        "9. Optional Next Step\nRun pytest."
    )
    backend = _FakeNativeBackend(None, fallback_text=f"<summary>{fallback}</summary>")
    engine = CompactEngine()
    compacted = await engine.compact(
        _sample_conversation(),
        backend=backend,
    )
    assert backend.native_calls == 1
    assert backend.chat_calls == 1
    assert compacted is not None
    assert any(m.get("is_compact_summary") for m in compacted)


async def test_precompute_skipped_for_native_capable_backend():
    backend = _FakeNativeBackend(_checkpoint_result())
    engine = CompactEngine()
    assert await engine.precompute_summary(
        _sample_conversation(), backend, session_id="s1",
    ) is False
    assert backend.native_calls == 0
    assert backend.chat_calls == 0


async def test_local_summary_path_has_no_hidden_native_call(monkeypatch):
    backend = _FakeNonNativeBackend(None, fallback_text="<summary>plain</summary>")
    from encre.compact import _compaction

    out = await _compaction._generate_summary(
        backend, [{"role": "user", "content": "x"}],
    )
    assert out == "plain"
    assert backend.native_calls == 0


# ── Other provider families: honest capability surface ──────────────


async def test_google_ollama_and_local_backends_use_local_summary_fallback():
    google = GoogleBackend(api_key="k", model="gemini-4-neon")
    ollama = OllamaBackend(model="qwen3")
    local = LocalBackend(model="tiny-model")
    try:
        assert google.supports_native_compaction() is False
        assert ollama.supports_native_compaction() is False
        assert local.supports_native_compaction() is False
        assert await google.native_compact(
            [{"role": "user", "content": "x"}],
        ) is None
    finally:
        local._executor.shutdown(wait=False)


async def test_profile_backend_requires_explicit_native_compaction_capability():
    lmstudio = ProfileBackend(
        ProviderProfile(
            name="lmstudio",
            protocol="openai-chat",
            capabilities=(("supports_responses_api", True),),
        ),
        api_key="",
        base_url="http://localhost:1234/v1",
        model="local-model",
    )
    lmstudio.set_protocol("openai-responses")
    assert lmstudio.supports_native_compaction() is False

    azure = ProfileBackend(
        ProviderProfile(
            name="azure-openai",
            protocol="openai-chat",
            capabilities=(
                ("supports_responses_api", True),
                ("supports_native_compaction", True),
            ),
        ),
        api_key="k",
        base_url="https://example.openai.azure.com/openai/v1",
        model="gpt-5",
    )
    assert azure.supports_native_compaction() is False
    azure.set_protocol("openai-responses")
    assert azure.supports_native_compaction() is True


async def test_openai_compatible_responses_probes_compaction_once_and_caches_miss():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(404, json={"error": "not found"})

    backend = OpenAICompatibleBackend(
        api_key="local",
        base_url="http://localhost:9000/v1",
        model="local-model",
        protocol="openai-responses",
    )
    backend._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        assert backend.supports_native_compaction() is True
        assert await backend.native_compact(
            [{"role": "user", "content": "x"}],
        ) is None
        assert backend.supports_native_compaction() is False
        assert await backend.native_compact(
            [{"role": "user", "content": "y"}],
        ) is None
    finally:
        await backend._client.aclose()
    assert calls == ["/v1/responses/compact"]


async def test_openai_compatible_chat_protocol_has_no_native_compaction():
    backend = OpenAICompatibleBackend(
        api_key="local",
        base_url="http://localhost:8000/v1",
        model="local-model",
        protocol="openai-chat",
    )
    assert backend.supports_native_compaction() is False
    assert await backend.native_compact(
        [{"role": "user", "content": "x"}],
    ) is None


async def test_vllm_agentic_compact_window_is_preserved_and_replayed():
    window = {
        "id": "resp_local",
        "object": "response.compaction",
        "output": [
            {
                "type": "message",
                "id": "msg_local",
                "role": "user",
                "status": "completed",
                "content": "Remember the deployment constraints.",
            },
            {
                "type": "compaction",
                "id": "cmp_local",
                "encrypted_content": "The user asked that constraints be preserved.",
            },
        ],
        "usage": {"input_tokens": 1200, "output_tokens": 180, "total_tokens": 1380},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/responses/compact"
        return httpx.Response(200, json=window)

    backend = OpenAICompatibleBackend(
        api_key="local",
        base_url="http://localhost:9000/v1",
        model="local-model",
        protocol="openai-responses",
    )
    backend._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        result = await backend.native_compact(
            [{"role": "user", "content": "Remember the deployment constraints."}],
        )
        assert result is not None
        assert result.is_valid()
        assert list(result.output_items) == window["output"]
        assert result.response_id == "resp_local"

        checkpoint = {
            "role": "user",
            "content": "",
            "is_compact_summary": True,
            "native_compaction": result.to_record(),
        }
        body = backend._build_responses_request_data(
            [
                {"role": "system", "content": "sys"},
                checkpoint,
                {"role": "user", "content": "Continue the task."},
            ],
            compact=False,
        )
        assert body["input"][0] == window["output"][0]
        assert body["input"][1] == window["output"][1]
        assert body["input"][2]["role"] == "user"
    finally:
        await backend._client.aclose()


async def test_anthropic_compatible_relay_is_downgraded_after_ignoring_compaction():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={
            "id": "msg_relay",
            "content": [{"type": "text", "text": "plain reply"}],
        })

    backend = AnthropicBackend(
        api_key="k",
        base_url="https://relay.example/anthropic",
        model="claude-sonnet-4-6",
    )
    await backend._client.aclose()
    backend._client = _anthropic_client(handler)
    try:
        assert await backend.native_compact(
            [{"role": "user", "content": "x"}],
        ) is None
        assert backend.supports_native_compaction() is False
        assert await backend.native_compact(
            [{"role": "user", "content": "y"}],
        ) is None
    finally:
        await backend._client.aclose()
    assert len(calls) == 1
