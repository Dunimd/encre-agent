# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""SPEC H.1 structured output: capability decoupling, native/fallback schemas,
end-to-end SDK validation + at-most-one correction, and Finish/Result plumbing."""


import json
from dataclasses import dataclass
from typing import Any

import pytest

from encre.backends.base import BaseBackend
from encre.backends.google import GoogleBackend
from encre.backends.openai_sse import OpenAISSEBackend
from encre.backends.structured import (
    extract_json_candidate,
    normalize_output_schema,
    validate_structured_text,
)
from encre.config import EncreConfig
from encre.model_gateway import ModelGateway, negotiate_capabilities
from encre.sdk import EncreSDK
from encre.utils.types import create_backend_finish, create_backend_text

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "answer": {"type": "integer"},
        "label": {"type": "string"},
    },
    "required": ["answer", "label"],
}


def _classifier_or_helper(messages: list[dict[str, Any]]) -> bool:
    blob = json.dumps(messages, ensure_ascii=False, default=str)
    return (
        "PERSISTENT long-term memory" in blob
        or "CRITICAL: Respond with TEXT ONLY" in blob
        or "summarising an AI agent conversation" in blob
        or "memory" in blob.lower() and "importance" in blob.lower() and len(messages) <= 2
        and "score" in blob.lower()
    )


class QueueBackend(BaseBackend):
    """Offline scripted backend recording main-conversation requests only."""

    def __init__(self, outputs: list[str], *, window: int = 200000) -> None:
        self.outputs = list(outputs)
        self.window = window
        self.main_requests: list[dict[str, Any]] = []
        self.calls = 0

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Any = None,
        **kwargs: Any,
    ):
        self.calls += 1
        if _classifier_or_helper(messages):
            yield create_backend_text("0.0")
            yield create_backend_finish("stop")
            return
        self.main_requests.append({"messages": list(messages), "kwargs": dict(kwargs)})
        text = self.outputs.pop(0) if self.outputs else "{}"
        yield create_backend_text(text)
        yield create_backend_finish("stop")

    def supports_tool_calling(self) -> bool:
        return True

    def context_window_size(self) -> int:
        return self.window


class NativeSchemaBackend(QueueBackend):
    supports_structured_output = True

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Any = None,
        response_format: dict[str, Any] | None = None,
        **kwargs: Any,
    ):
        self.main_requests.append(
            {
                "messages": list(messages),
                "response_format": response_format,
                "kwargs": dict(kwargs),
            }
        )
        yield create_backend_text(self.outputs.pop(0) if self.outputs else "{}")
        yield create_backend_finish("stop")


def _sdk_with_outputs(outputs: list[str]) -> tuple[EncreSDK, QueueBackend]:
    cfg = EncreConfig(
        model="eval-model",
        backend_type="openai",
        permission_mode="bypass",
    )
    sdk = EncreSDK.from_config(cfg, tools=[], register_builtins=False)
    backend = QueueBackend(outputs)
    sdk.loop.backend = backend
    # Disable background side-effects (user deep-learning etc.) for deterministic tests.
    if hasattr(sdk.loop, "soul_system"):
        sdk.loop.soul_system = None
    return sdk, backend


# ── Capability decoupling ─────────────────────────────────────────────────────


def test_structured_capability_decoupled_from_use_tools() -> None:
    from encre.backends.adaptive import CapabilityPlan

    backend = NativeSchemaBackend([])
    plan = CapabilityPlan(
        use_tools=False,
        use_vision=False,
        use_caching=False,
        use_streaming=True,
        reasons={},
    )
    caps = negotiate_capabilities(None, backend=backend, plan=plan)
    assert caps.tool_calling is False
    assert caps.parallel_tool_calls is False
    assert caps.structured_output is True


# ── ModelGateway native vs prompt fallback ───────────────────────────────────


@pytest.mark.asyncio
async def test_gateway_native_response_format_and_fallback_prompt() -> None:
    native = NativeSchemaBackend(['{"answer": 1, "label": "a"}'])
    gw = ModelGateway(native)
    out = []
    async for ev in gw.stream(messages=[{"role": "user", "content": "hi"}], output_schema=SCHEMA):
        out.append(ev)
    assert len(native.main_requests) == 1
    rf = native.main_requests[0]["response_format"]
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["schema"] == SCHEMA

    # QueueBackend.chat has **kwargs so it technically accepts keywords, but
    # supports_structured_output is absent (False) -> prompt-constraint fallback.
    fb = QueueBackend(['{"answer": 2, "label": "b"}'])
    gw2 = ModelGateway(fb)
    async for _ in gw2.stream(messages=[{"role": "user", "content": "hi"}], output_schema=SCHEMA):
        pass
    req = fb.main_requests[0]
    assert "response_format" not in req["kwargs"]
    assert req["messages"][0]["role"] == "system"
    assert "JSON Schema" in req["messages"][0]["content"]
    assert '"answer"' in req["messages"][0]["content"]


class NarrowBackend(BaseBackend):
    """Backend with no response_format kwarg and **no** **kwargs (strict signature)."""

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Any = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
    ):
        self.seen = messages
        yield create_backend_text('{"answer": 3, "label": "c"}')
        yield create_backend_finish("stop")

    def supports_tool_calling(self) -> bool:
        return False

    def context_window_size(self) -> int:
        return 200000


@pytest.mark.asyncio
async def test_gateway_does_not_pass_unknown_kwarg_to_narrow_backend() -> None:
    nb = NarrowBackend()
    gw = ModelGateway(nb)
    parts = []
    async for ev in gw.stream(messages=[{"role": "user", "content": "hi"}], output_schema=SCHEMA):
        if hasattr(ev, "text"):
            parts.append(ev.text)
    assert "".join(parts) == '{"answer": 3, "label": "c"}'
    assert nb.seen[0]["role"] == "system"


# ── Provider payload mapping (OpenAI & Google) ────────────────────────────────


@pytest.mark.asyncio
async def test_openai_and_google_response_format_payloads(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.backends.structured import build_response_format

    rf = build_response_format(SCHEMA, name="structured_output")

    class CaptureOpenAI(OpenAISSEBackend):
        seen_data: dict[str, Any] | None = None

        async def _stream_response(self, client, headers, data, extra):
            self.seen_data = data
            yield create_backend_finish("stop")

        async def _non_stream_response(self, client, headers, data, extra):
            self.seen_data = data
            yield create_backend_finish("stop")

    ob = CaptureOpenAI(api_key="test-key", model="gpt-4o")
    async for _ in ob.chat(
        messages=[{"role": "user", "content": "hi"}],
        stream=True,
        response_format=rf,
    ):
        pass
    assert ob.seen_data is not None
    assert ob.seen_data["response_format"] == rf

    class CaptureGoogle(GoogleBackend):
        seen_body: dict[str, Any] | None = None

        async def _stream_with_retry(self, url, body):
            self.seen_body = body
            yield create_backend_finish("stop")

        async def _non_stream_with_retry(self, url, body):
            self.seen_body = body
            yield create_backend_finish("stop")

    gb = CaptureGoogle(api_key="test-key", model="gemini-2.0-flash")
    async for _ in gb.chat(
        messages=[{"role": "user", "content": "hi"}],
        stream=False,
        response_format=rf,
    ):
        pass
    assert gb.seen_body is not None
    gen_cfg = gb.seen_body["generationConfig"]
    assert gen_cfg["responseMimeType"] == "application/json"
    assert gen_cfg["responseSchema"]["required"] == ["answer", "label"]


# ── Schema helpers ────────────────────────────────────────────────────────────


def test_extract_and_normalize_variants() -> None:
    assert extract_json_candidate('```json\n{"answer": 5, "label": "ok"}\n```') == {
        "answer": 5,
        "label": "ok",
    }
    assert extract_json_candidate('Here is the result: {"answer": {"nested": 1}} trailing') == {
        "answer": {"nested": 1},
    }

    @dataclass
    class DcOut:
        answer: int
        label: str = "default"

    dsch = normalize_output_schema(DcOut)
    assert dsch["required"] == ["answer"]

    val, err, _ = validate_structured_text(
        '{"answer": "bad"}', SCHEMA
    )
    assert val is None
    assert "answer" in err


# ── End-to-end SDK / Loop ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_sdk_collect_valid_and_fenced_schema() -> None:
    sdk, backend = _sdk_with_outputs(['{"answer": 42, "label": "ok"}'])
    try:
        res = await sdk.collect("Give answer", output_schema=SCHEMA)
    finally:
        sdk.loop.cancel()
        await sdk.aclose()
    assert res.structured_output == {"answer": 42, "label": "ok"}
    assert json.loads(res.text) == {"answer": 42, "label": "ok"}
    assert res.error is None
    assert res.finish_reason == "stop"
    assert len(backend.main_requests) == 1

    sdk2, backend2 = _sdk_with_outputs(['```json\n{"answer": 7, "label": "fence"}\n```'])
    try:
        res2 = await sdk2.collect("Give answer", output_schema=SCHEMA)
    finally:
        sdk2.loop.cancel()
        await sdk2.aclose()
    assert res2.structured_output == {"answer": 7, "label": "fence"}
    assert len(backend2.main_requests) == 1


@pytest.mark.asyncio
async def test_sdk_collect_corrects_once_with_specific_errors() -> None:
    sdk, backend = _sdk_with_outputs(
        [
            '{"answer": "not-an-int", "label": "x"}',
            '{"answer": 99, "label": "fixed"}',
        ]
    )
    try:
        res = await sdk.collect("Compute", output_schema=SCHEMA)
    finally:
        sdk.loop.cancel()
        await sdk.aclose()

    assert res.error is None, res.error
    assert res.finish_reason == "stop"
    assert res.structured_output == {"answer": 99, "label": "fixed"}
    assert json.loads(res.text) == {"answer": 99, "label": "fixed"}
    # Exactly ONE main loop model call + ONE corrective model call.
    assert len(backend.main_requests) == 2
    correction_msgs = backend.main_requests[1]["messages"]
    correction_text = correction_msgs[-1]["content"]
    assert "answer" in correction_text
    assert "failed JSON Schema validation" in correction_text


@pytest.mark.asyncio
async def test_sdk_collect_fails_closed_after_at_most_one_correction() -> None:
    sdk, backend = _sdk_with_outputs(
        [
            '{"answer": "bad1", "label": 1}',
            '{"still": "wrong"}',
            '{"answer": 123, "label": "third-should-never-run"}',
        ]
    )
    events = []
    try:
        async for ev in sdk.run("Compute", output_schema=SCHEMA):
            events.append(ev)
    finally:
        sdk.loop.cancel()
        await sdk.aclose()

    from encre.utils.types import Finish

    finishes = [e for e in events if isinstance(e, Finish)]
    assert finishes, "expected a terminal Finish event"
    fin = finishes[-1]
    assert fin.reason == "error"
    assert fin.error_code == "structured_output_invalid"
    assert fin.error and "after one corrective attempt" in fin.error
    assert fin.structured_output is None
    # Initial call + 1 correction call only; third script entry must remain unused.
    assert len(backend.main_requests) == 2
    assert len(backend.outputs) == 1


def test_normalize_output_schema_accepts_pydantic_model() -> None:
    # Pydantic is an optional output_schema input per SPEC H.1 (harness does not
    # depend on it); CI's minimal harness venv exercises the jsonschema/dataclass
    # path without pydantic and skips this case there.
    BaseModel = pytest.importorskip("pydantic").BaseModel

    class OutModel(BaseModel):
        answer: int
        label: str

    sch = normalize_output_schema(OutModel)
    assert set(sch["required"]) == {"answer", "label"}


@pytest.mark.asyncio
async def test_sdk_collect_pydantic_model_returns_validated_instance() -> None:
    BaseModel = pytest.importorskip("pydantic").BaseModel

    class AnswerModel(BaseModel):
        answer: int
        label: str

    sdk, _backend = _sdk_with_outputs(['{"answer": 12, "label": "pydantic"}'])
    try:
        res = await sdk.collect("Compute", output_schema=AnswerModel)
    finally:
        sdk.loop.cancel()
        await sdk.aclose()
    assert isinstance(res.structured_output, AnswerModel)
    assert res.structured_output.answer == 12
    assert json.loads(res.text) == {"answer": 12, "label": "pydantic"}


def test_public_entrypoints_accept_output_schema() -> None:
    import inspect

    from encre.agent import EncreAgent
    from encre.loop.runner import EncreLoop

    for fn in (
        EncreSDK.run,
        EncreSDK.collect,
        EncreAgent.run,
        EncreLoop.run,
    ):
        assert "output_schema" in inspect.signature(fn).parameters
