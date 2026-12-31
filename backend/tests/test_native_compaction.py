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

"""Provider-native compaction: Anthropic compact_20260112 + summarizer preference."""

import json

import httpx
import pytest

from encre.backends.anthropic import AnthropicBackend
from encre.backends.base import BaseBackend
from encre.compact import _compaction
from encre.utils.types import BackendFinish, BackendText


def _client(handler):
    return httpx.AsyncClient(
        base_url="https://api.anthropic.com/v1",
        transport=httpx.MockTransport(handler),
    )


async def test_anthropic_native_compact_requests_server_compaction():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        captured["beta"] = request.headers.get("anthropic-beta")
        return httpx.Response(200, json={
            "id": "msg_1",
            "content": [
                {"type": "compaction", "content": "server summary"},
            ],
            "stop_reason": "compaction",
        })

    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    await backend._client.aclose()
    backend._client = _client(handler)
    try:
        summary = await backend.native_compact(
            [{"role": "user", "content": "hello"}], max_tokens=2048
        )
    finally:
        await backend._client.aclose()
    assert summary == "server summary"
    assert captured["beta"] == "compact-2026-01-12"
    edit = captured["body"]["context_management"]["edits"][0]
    assert edit["type"] == "compact_20260112"
    assert edit["trigger"] == {"type": "input_tokens", "value": 50000}
    assert edit["pause_after_compaction"] is True
    assert captured["body"]["stream"] is False


async def test_anthropic_native_compact_returns_none_on_error_or_missing_block():
    backend = AnthropicBackend(api_key="k", model="claude-sonnet-4-6")
    await backend._client.aclose()

    backend._client = _client(
        lambda request: httpx.Response(400, json={"error": "bad"})
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()

    backend._client = _client(
        lambda request: httpx.Response(200, json={"content": [{"type": "text", "text": "hi"}]})
    )
    try:
        assert await backend.native_compact([{"role": "user", "content": "x"}]) is None
    finally:
        await backend._client.aclose()


class _FakeNativeBackend(BaseBackend):
    def __init__(self, native_summary=None):
        self.native_calls = 0
        self.native_summary = native_summary

    async def native_compact(self, messages, *, max_tokens=4096):
        self.native_calls += 1
        return self.native_summary

    async def chat(self, messages=None, tools=None, **kwargs):
        yield BackendText(text="<summary>fallback summary</summary>")
        yield BackendFinish(reason="stop")

    def supports_tool_calling(self):
        return True

    def supports_prompt_caching(self):
        return False

    def context_window_size(self):
        return 200_000


async def test_summary_prefers_native_when_context_is_large(monkeypatch):
    monkeypatch.setattr(_compaction, "count_message_tokens", lambda _m: 60_000)
    backend = _FakeNativeBackend("<summary>native result</summary>")
    out = await _compaction._generate_summary(backend, [{"role": "user", "content": "x"}])
    assert backend.native_calls == 1
    assert "native result" in out


async def test_summary_skips_native_below_threshold(monkeypatch):
    monkeypatch.setattr(_compaction, "count_message_tokens", lambda _m: 1_000)
    backend = _FakeNativeBackend("native result")
    out = await _compaction._generate_summary(backend, [{"role": "user", "content": "x"}])
    assert backend.native_calls == 0
    assert out == "fallback summary"


async def test_summary_falls_back_when_native_returns_none(monkeypatch):
    monkeypatch.setattr(_compaction, "count_message_tokens", lambda _m: 60_000)
    backend = _FakeNativeBackend(None)
    out = await _compaction._generate_summary(backend, [{"role": "user", "content": "x"}])
    assert backend.native_calls == 1
    assert out == "fallback summary"
