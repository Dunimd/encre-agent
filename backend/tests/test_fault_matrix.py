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

"""Fault-injection matrix: the loop must degrade along its ladder, never crash.

Each case injects one real fault (provider error class, tool exception,
malformed tool arguments) through the real ``EncreLoop`` and asserts the
contract: bounded attempts, classified outcome, no half-executed side effect,
and a terminal event for the caller.
"""

from typing import Any
from unittest.mock import patch

import pytest

from encre.config import PermissionRule
from encre.recovery import RecoveryAction, RecoveryEngine
from encre.sdk import EncreSDK
from encre.session import EncreSession
from encre.tools.base import build_tool
from encre.tools.registry import ToolRegistry
from encre.utils.types import (
    BackendFinish,
    BackendText,
    BackendToolCall,
)

from backend.tests.test_sdk_headless import (
    _ScriptedBackend,
    _config,
    _sdk,
)


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    """Isolate the encrypted data root to ``tmp_path``."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch: pytest.MonkeyPatch):
    """Remove real retry delays so the fault matrix runs in milliseconds."""

    async def _fast_sleep(*_args: Any, **_kwargs: Any) -> None:
        return None

    import encre.loop.phases.model_phase as model_phase

    monkeypatch.setattr(model_phase.asyncio, "sleep", _fast_sleep)


class _AlwaysFailBackend(_ScriptedBackend):
    """Raises one fault on every model call (bounded by the recovery ladder)."""

    def __init__(self, exc: BaseException) -> None:
        super().__init__(text="never")
        self.exc = exc

    async def chat(self, *args: Any, **kwargs: Any):
        self.chat_calls += 1
        raise self.exc
        yield  # pragma: no cover - keeps this an async generator


class _FaultThenAnswerBackend(_ScriptedBackend):
    """Fails the first attempt with *exc*, answers with *text* after that."""

    def __init__(self, exc: BaseException, text: str = "recovered answer") -> None:
        super().__init__(text=text)
        self.exc = exc

    async def chat(self, *args: Any, **kwargs: Any):
        self.chat_calls += 1
        if self.chat_calls == 1:
            raise self.exc
        yield BackendText(text=self.text)
        yield BackendFinish(reason="stop", usage={"input_tokens": 3, "output_tokens": 4})


class _MidStreamDisconnectBackend(_ScriptedBackend):
    """Emits a partial chunk then drops the stream once, recovering next call."""

    def __init__(self, text: str = "recovered stream") -> None:
        super().__init__(text=text)

    async def chat(self, *args: Any, **kwargs: Any):
        self.chat_calls += 1
        if self.chat_calls == 1:
            yield BackendText(text="partial ")
            raise ConnectionError("connection reset by peer")
        yield BackendText(text=self.text)
        yield BackendFinish(reason="stop", usage={"input_tokens": 3, "output_tokens": 4})


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Error code: 429 - rate limit exceeded", RecoveryAction.RELEASE),
        ("503 service unavailable", RecoveryAction.RELEASE),
        ("500 internal server error", RecoveryAction.RETRY),
        ("connection reset by peer", RecoveryAction.RETRY),
        ("invalid api key", RecoveryAction.RELEASE),
        ("provider is down", RecoveryAction.CONTINUE),
    ],
)
def test_recovery_ladder_classifies_faults_without_config(message: str, expected: RecoveryAction):
    engine = RecoveryEngine()
    decision = engine.decide_model(RuntimeError(message))
    assert decision.action is expected


async def test_rate_limit_without_fallback_surfaces_as_error_finish(data_root):
    backend = _AlwaysFailBackend(RuntimeError("429 too many requests"))
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert backend.chat_calls == 1, "no fallback configured => no pointless retries"
    assert result.finish_reason == "error"
    assert "429" in (result.error or "")
    await sdk.aclose()


async def test_server_faults_retry_then_release_terminally(data_root):
    backend = _AlwaysFailBackend(RuntimeError("500 internal server error"))
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert result.finish_reason == "error"
    assert 2 <= backend.chat_calls <= 4, "bounded server retries, then a terminal error"
    await sdk.aclose()


async def test_auth_fault_is_terminal_on_the_first_attempt(data_root):
    backend = _AlwaysFailBackend(RuntimeError("invalid api key"))
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert backend.chat_calls == 1
    assert result.finish_reason == "error"
    await sdk.aclose()


async def test_single_transient_failure_recovers_cleanly(data_root):
    backend = _FaultThenAnswerBackend(ConnectionError("connection reset by peer"))
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert backend.chat_calls == 2
    assert result.finish_reason == "stop"
    assert result.text == "recovered answer"
    await sdk.aclose()


@pytest.mark.parametrize(
    ("exc", "fault_id"),
    [
        (RuntimeError("disk exploded"), "runtime-error"),
        (OSError("No space left on device"), "disk-full"),
        (PermissionError("sandbox denied write outside workspace"), "sandbox-denied"),
    ],
    ids=["runtime-error", "disk-full", "sandbox-denied"],
)
async def test_tool_exception_is_returned_to_model_not_raised_to_caller(
    data_root, exc: BaseException, fault_id: str
):
    executed = {"count": 0}

    async def _boom(**kwargs: Any) -> str:
        executed["count"] += 1
        raise exc

    registry = ToolRegistry()
    registry.register(
        build_tool(
            name="faulty_tool",
            description="Always raises.",
            input_schema={"type": "object", "properties": {}, "required": []},
            execute=_boom,
        )
    )

    class _ToolCallingBackend(_ScriptedBackend):
        async def chat(self, *args: Any, **kwargs: Any):
            self.chat_calls += 1
            if self.chat_calls == 1:
                yield BackendToolCall(id="c1", name="faulty_tool", arguments="{}")
                yield BackendFinish(reason="tool_calls", usage={"input_tokens": 5, "output_tokens": 2})
            else:
                yield BackendText(text="recovered after tool error")
                yield BackendFinish(reason="stop", usage={"input_tokens": 5, "output_tokens": 2})

    backend = _ToolCallingBackend()
    sdk, _ = _sdk(data_root, backend, registry)

    result = await sdk.collect("run the faulty tool")

    # A transient tool fault is retried once inside the executor, then the
    # failure is surfaced to the model as a tool result instead of aborting.
    assert 1 <= executed["count"] <= 2
    assert result.finish_reason == "stop"
    assert result.text == "recovered after tool error"
    assert backend.chat_calls == 2, "tool failure must be fed back, not abort the turn"
    await sdk.aclose()


async def test_explicit_permission_deny_blocks_tool_even_in_bypass(data_root):
    executed = {"count": 0}

    async def _protected(**kwargs: Any) -> str:
        executed["count"] += 1
        return "must not execute"

    registry = ToolRegistry()
    registry.register(
        build_tool(
            name="protected_tool",
            description="Blocked by explicit permission rule.",
            input_schema={"type": "object", "properties": {}, "required": []},
            execute=_protected,
        )
    )

    class _ProtectedBackend(_ScriptedBackend):
        async def chat(self, *args: Any, **kwargs: Any):
            self.chat_calls += 1
            if self.chat_calls == 1:
                yield BackendToolCall(id="c-protected", name="protected_tool", arguments="{}")
                yield BackendFinish(reason="tool_calls", usage={"input_tokens": 5, "output_tokens": 2})
            else:
                yield BackendText(text="recovered after permission denial")
                yield BackendFinish(reason="stop", usage={"input_tokens": 5, "output_tokens": 2})

    backend = _ProtectedBackend()
    cfg = _config()
    cfg.permissions.rules = [
        PermissionRule(tool="protected_tool", pattern="*", effect="deny")
    ]
    with patch("encre.loop.create_backend", return_value=backend):
        sdk = EncreSDK(EncreSession(cfg), registry)
    assert sdk.config.permission_mode == "bypass"

    result = await sdk.collect("run the protected tool")

    assert executed["count"] == 0, "explicit deny must survive bypass mode"
    assert backend.chat_calls == 2
    assert result.finish_reason == "stop"
    assert result.text == "recovered after permission denial"
    await sdk.aclose()


async def test_malformed_tool_arguments_are_rejected_before_execution(data_root):
    executed = {"count": 0}

    async def _noop(**kwargs: Any) -> str:
        executed["count"] += 1
        return "should not run"

    registry = ToolRegistry()
    registry.register(
        build_tool(
            name="strict_tool",
            description="Needs JSON arguments.",
            input_schema={
                "type": "object",
                "properties": {"n": {"type": "integer"}},
                "required": ["n"],
            },
            execute=_noop,
        )
    )

    class _BadArgsBackend(_ScriptedBackend):
        async def chat(self, *args: Any, **kwargs: Any):
            self.chat_calls += 1
            if self.chat_calls == 1:
                yield BackendToolCall(id="c1", name="strict_tool", arguments="{not-json")
                yield BackendFinish(reason="tool_calls", usage={"input_tokens": 5, "output_tokens": 2})
            else:
                yield BackendText(text="recovered after bad arguments")
                yield BackendFinish(reason="stop", usage={"input_tokens": 5, "output_tokens": 2})

    backend = _BadArgsBackend()
    sdk, _ = _sdk(data_root, backend, registry)

    result = await sdk.collect("call with bad args")

    assert executed["count"] == 0, "invalid arguments must never reach the tool"
    assert result.finish_reason == "stop"
    assert result.text == "recovered after bad arguments"
    assert backend.chat_calls == 2
    await sdk.aclose()


async def test_timeout_fault_recovers_with_bounded_retry(data_root):
    backend = _FaultThenAnswerBackend(TimeoutError("request timed out"))
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert backend.chat_calls == 2
    assert result.finish_reason == "stop"
    assert result.text == "recovered answer"
    await sdk.aclose()


async def test_mid_stream_disconnect_recovers_without_crashing(data_root):
    backend = _MidStreamDisconnectBackend()
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert backend.chat_calls == 2
    assert result.finish_reason == "stop"
    assert result.text == "partial recovered stream"
    await sdk.aclose()


async def test_context_overflow_is_bounded_and_classified(data_root):
    backend = _AlwaysFailBackend(
        RuntimeError(
            "Error code: 400 - context_length_exceeded: "
            "This model's maximum context length is 4096 tokens."
        )
    )
    sdk, _ = _sdk(data_root, backend)

    result = await sdk.collect("hello")

    assert result.finish_reason == "error"
    assert "maximum context length" in (result.error or "")
    assert backend.chat_calls <= 8, "overflow compaction/retry must be bounded"
    await sdk.aclose()
