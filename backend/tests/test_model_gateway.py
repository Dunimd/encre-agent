#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Model Gateway V1: capabilities, unified errors, budget and replay records."""

import asyncio

import pytest

from encre.backends.registry import ModelInfo
from encre.errors import ErrorCode, classify_error_code, classify_exception
from encre.model_gateway import (
    ModelBudget,
    ModelBudgetExceeded,
    ModelCallError,
    ModelErrorObservation,
    ModelGateway,
    ModelRecorder,
    negotiate_capabilities,
)
from encre.utils.types import (
    BackendError,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
)


class _FakeBackend:
    model = "fake-model"

    def __init__(self, events=None, error=None):
        self.events = list(events or [])
        self.error = error
        self.calls = 0
        self.last_kwargs = None
        self.multimodal_input_kinds = frozenset({"image"})

    def supports_tool_calling(self):
        return True

    def supports_thinking(self):
        return True

    def supports_prompt_caching(self):
        return True

    def supports_vision_input(self):
        return True

    def supports_structured_output(self):
        return True

    def context_window_size(self):
        return 64000

    async def chat(self, **kwargs):
        self.calls += 1
        self.last_kwargs = kwargs
        for event in self.events:
            yield event
        if self.error is not None:
            raise self.error


def test_capabilities_negotiate_model_backend_and_config():
    info = ModelInfo(
        name="fake-model",
        provider="fake",
        supports_tools=True,
        supports_images=True,
        supports_prompt_caching=True,
        supports_thinking=True,
        extra={"supports_parallel_tool_calls": True},
    )
    caps = negotiate_capabilities(info, backend=_FakeBackend())
    assert caps.tool_calling is True
    assert caps.prompt_cache is True
    assert caps.reasoning is True
    assert caps.vision is True
    assert caps.structured_output is True
    assert caps.parallel_tool_calls is True
    assert caps.context_window == 128000


def test_error_taxonomy_classifies_refusal_protocol_and_budget():
    assert (
        classify_error_code("blocked by content policy", 400)
        == ErrorCode.MODEL_CONTENT_REFUSAL
    )
    assert (
        classify_error_code("", finish_reason="content_filter")
        == ErrorCode.MODEL_CONTENT_REFUSAL
    )
    assert (
        classify_error_code("unexpected end of stream")
        == ErrorCode.MODEL_PROTOCOL_ERROR
    )
    budget_error = ModelBudgetExceeded("requests", 1.0, 1.0)
    assert classify_exception(budget_error) == ErrorCode.MODEL_BUDGET_EXCEEDED


def test_stream_records_digests_and_accounts_budget_and_usage():
    async def run():
        backend = _FakeBackend(
            [
                BackendText("hello"),
                BackendThinking("plan", signature_delta="sig"),
                BackendToolCall(id="c1", name="echo", arguments='{"x": 1}'),
                BackendFinish(
                    reason="stop",
                    usage={
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                        "prompt_tokens_details": {"cached_tokens": 2},
                    },
                ),
            ]
        )
        budget = ModelBudget(max_requests=5, max_total_tokens=1000)
        recorder = ModelRecorder()
        gateway = ModelGateway(backend, budget=budget, recorder=recorder)
        events = [
            event
            async for event in gateway.stream(
                [{"role": "user", "content": "hi"}],
                max_tokens=128,
            )
        ]
        assert [type(event).__name__ for event in events] == [
            "BackendText",
            "BackendThinking",
            "BackendToolCall",
            "BackendFinish",
        ]
        assert budget.requests == 1
        assert budget.input_tokens == 10
        assert budget.output_tokens == 5
        assert budget.total_tokens == 15
        assert budget.cache_read_tokens == 2
        record = recorder.last
        assert record is not None
        assert record.model == "fake-model"
        assert record.finish_reason == "stop"
        assert record.event_count == 4
        assert len(record.request_fingerprint) == 64
        assert len(record.response_digest) == 64
        assert record.error_code is None

    asyncio.run(run())


def test_budget_exceeded_blocks_before_backend_call():
    async def run():
        backend = _FakeBackend([BackendText("x")])
        budget = ModelBudget(max_requests=1)
        gateway = ModelGateway(backend, budget=budget)
        async for _ in gateway.stream([{"role": "user", "content": "one"}]):
            pass
        with pytest.raises(ModelBudgetExceeded) as caught:
            async for _ in gateway.stream([{"role": "user", "content": "two"}]):
                pass
        assert caught.value.error_code == ErrorCode.MODEL_BUDGET_EXCEEDED
        assert backend.calls == 1

    asyncio.run(run())


def test_backend_error_keeps_canonical_code_and_records_failure():
    async def run():
        backend = _FakeBackend(
            [
                BackendError(
                    error="upstream refused",
                    code=ErrorCode.MODEL_CONTENT_REFUSAL.value,
                    category="model",
                    retryable=False,
                )
            ]
        )
        recorder = ModelRecorder()
        gateway = ModelGateway(backend, recorder=recorder)
        with pytest.raises(ModelCallError) as caught:
            await gateway.complete([{"role": "user", "content": "hi"}])
        assert caught.value.error_code == ErrorCode.MODEL_CONTENT_REFUSAL
        assert caught.value.observation.retryable is False
        assert recorder.last is not None
        assert recorder.last.error_code == "model_content_refusal"

    asyncio.run(run())


def test_raised_exception_is_classified_and_recorded_then_reraised():
    async def run():
        recorder = ModelRecorder()
        gateway = ModelGateway(
            _FakeBackend(error=RuntimeError("stream interrupted")),
            recorder=recorder,
        )
        with pytest.raises(RuntimeError, match="stream interrupted"):
            async for _ in gateway.stream([{"role": "user", "content": "hi"}]):
                pass
        assert recorder.last is not None
        assert recorder.last.error_code == "model_protocol_error"

    asyncio.run(run())


def test_observe_error_wraps_agent_error_shape():
    observation = ModelErrorObservation.from_exception(
        RuntimeError("invalid api key")
    )
    assert observation.code == ErrorCode.AUTH_INVALID_KEY.value
    assert observation.category == "auth"
    assert observation.retryable is False
    assert observation.to_dict()["code"] == "auth_invalid_key"
