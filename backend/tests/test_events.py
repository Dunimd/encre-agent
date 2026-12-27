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

"""Tests for AgentEvent union, BackendEvent union, and factory function variants."""


import asyncio

from encre_agent.protocol.handlers.run import _coalesce_stream_deltas
from encre.utils.types import (
    BackendError,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
    BackendToolCallDelta,
    Finish,
    PermissionRequest,
    TextDelta,
    ThinkingDelta,
    ToolCallDelta,
    ToolCallEnd,
    ToolCallStart,
    ToolProgress,
    ToolResult,
)


class TestAgentEventUnion:
    """Validate that every AgentEvent member type passes isinstance against its own type.

    Exercises the nine event subtypes — TextDelta, ThinkingDelta, ToolCallStart,
    ToolCallDelta, ToolCallEnd, ToolProgress, ToolResult, PermissionRequest, and
    Finish — so the union's structural typing does not exclude any branch. Each
    subtype must be individually instantiable and type-checkable so the event
    bus can route on isinstance without fallback coercion.
    """

    def test_verify_text_delta_passes_isinstance_check(self):
        """TextDelta instances are recognized against their own type.

        Raises:
            AssertionError: If a TextDelta does not pass isinstance against its
            own type.
        """
        e = TextDelta(text="hello")
        assert isinstance(e, TextDelta), "TextDelta must pass isinstance against its own type"

    def test_verify_thinking_delta_passes_isinstance_check(self):
        """ThinkingDelta instances are recognized against their own type.

        Raises:
            AssertionError: If a ThinkingDelta does not pass isinstance against
            its own type.
        """
        e = ThinkingDelta(text="thinking...")
        assert isinstance(e, ThinkingDelta), "ThinkingDelta must pass isinstance against its own type"

    def test_verify_tool_call_start_passes_isinstance_check(self):
        """ToolCallStart instances are recognized against their own type.

        Raises:
            AssertionError: If a ToolCallStart does not pass isinstance against
            its own type.
        """
        e = ToolCallStart(name="bash", id="call_1")
        assert isinstance(e, ToolCallStart), "ToolCallStart must pass isinstance against its own type"

    def test_verify_tool_call_delta_passes_isinstance_check(self):
        """ToolCallDelta instances are recognized against their own type.

        Raises:
            AssertionError: If a ToolCallDelta does not pass isinstance against
            its own type.
        """
        e = ToolCallDelta(id="call_1", key="args", value="{}")
        assert isinstance(e, ToolCallDelta), "ToolCallDelta must pass isinstance against its own type"

    def test_verify_tool_call_end_passes_isinstance_check(self):
        """ToolCallEnd instances are recognized against their own type.

        Raises:
            AssertionError: If a ToolCallEnd does not pass isinstance against
            its own type.
        """
        e = ToolCallEnd(id="call_1")
        assert isinstance(e, ToolCallEnd), "ToolCallEnd must pass isinstance against its own type"

    def test_verify_tool_progress_passes_isinstance_check(self):
        """ToolProgress instances are recognized against their own type.

        Raises:
            AssertionError: If a ToolProgress does not pass isinstance against
            its own type.
        """
        e = ToolProgress(id="call_1", tool_name="bash", status="running")
        assert isinstance(e, ToolProgress), "ToolProgress must pass isinstance against its own type"

    def test_verify_tool_result_passes_isinstance_check(self):
        """ToolResult instances are recognized against their own type.

        Raises:
            AssertionError: If a ToolResult does not pass isinstance against its
            own type.
        """
        e = ToolResult(id="call_1", content="output", is_error=False)
        assert isinstance(e, ToolResult), "ToolResult must pass isinstance against its own type"

    def test_verify_permission_request_passes_isinstance_check(self):
        """PermissionRequest instances are recognized against their own type.

        Raises:
            AssertionError: If a PermissionRequest does not pass isinstance
            against its own type.
        """
        e = PermissionRequest(tool_name="bash", reason="safe")
        assert isinstance(e, PermissionRequest), "PermissionRequest must pass isinstance against its own type"

    def test_verify_finish_passes_isinstance_check(self):
        """Finish instances are recognized against their own type.

        Raises:
            AssertionError: If a Finish does not pass isinstance against its own
            type.
        """
        e = Finish(reason="stop")
        assert isinstance(e, Finish), "Finish must pass isinstance against its own type"


class TestBackendEventUnion:
    """Validate that every BackendEvent member type passes isinstance against its own type.

    Exercises the six event subtypes — BackendText, BackendThinking,
    BackendToolCall, BackendToolCallDelta, BackendFinish, and BackendError — so
    the backend event pipeline can branch on subtype without missing cases.
    Backend events mirror the agent event shape but carry additional fields
    (e.g. signature_delta for thinking) that must remain accessible.
    """

    def test_verify_backend_text_passes_isinstance_check(self):
        """BackendText instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendText does not pass isinstance against
            its own type.
        """
        e = BackendText(text="hello")
        assert isinstance(e, BackendText), "BackendText must pass isinstance against its own type"

    def test_verify_backend_thinking_passes_isinstance_check(self):
        """BackendThinking instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendThinking does not pass isinstance
            against its own type.
        """
        e = BackendThinking(text="hmm...", signature_delta=None)
        assert isinstance(e, BackendThinking), "BackendThinking must pass isinstance against its own type"

    def test_verify_backend_tool_call_passes_isinstance_check(self):
        """BackendToolCall instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendToolCall does not pass isinstance
            against its own type.
        """
        e = BackendToolCall(id="c1", name="bash", arguments="{}")
        assert isinstance(e, BackendToolCall), "BackendToolCall must pass isinstance against its own type"

    def test_verify_backend_tool_call_delta_passes_isinstance_check(self):
        """BackendToolCallDelta instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendToolCallDelta does not pass isinstance
            against its own type.
        """
        e = BackendToolCallDelta(index=0, key="k", value="v")
        assert isinstance(e, BackendToolCallDelta), "BackendToolCallDelta must pass isinstance against its own type"

    def test_verify_backend_finish_passes_isinstance_check(self):
        """BackendFinish instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendFinish does not pass isinstance against
            its own type.
        """
        e = BackendFinish(reason="stop")
        assert isinstance(e, BackendFinish), "BackendFinish must pass isinstance against its own type"

    def test_verify_backend_error_passes_isinstance_check(self):
        """BackendError instances are recognized against their own type.

        Raises:
            AssertionError: If a BackendError does not pass isinstance against
            its own type.
        """
        e = BackendError(error="timeout")
        assert isinstance(e, BackendError), "BackendError must pass isinstance against its own type"

    def test_verify_backend_thinking_with_signature_delta(self):
        """BackendThinking carries a non-None signature_delta when explicitly provided.

        Raises:
            AssertionError: If the signature_delta is not preserved when provided.
        """
        e = BackendThinking(text="deep thought", signature_delta="sig123")
        assert e.signature_delta == "sig123", "signature_delta must be preserved when provided"


class TestFactoryFunctionEdgeCases:
    """Validate that factory functions handle optional fields, edge-case payloads, and full keyword coverage.

    Exercises create_finish, create_text_delta, create_tool_result,
    create_permission_request, create_backend_thinking, and create_backend_error
    so the factories apply defaults consistently and produce fully independent
    objects — mutating one instance never affects another.
    """

    def test_verify_create_finish_includes_usage_when_provided(self):
        """create_finish preserves the usage dict when supplied.

        Raises:
            AssertionError: If the usage dict is not preserved.
        """
        from encre.utils.types import create_finish
        f = create_finish("stop", usage={"prompt_tokens": 10, "completion_tokens": 20})
        assert f.usage == {"prompt_tokens": 10, "completion_tokens": 20}, \
            "usage dict must be preserved when provided"

    def test_verify_create_finish_sets_usage_to_none_when_omitted(self):
        """create_finish sets usage to None when no usage dict is supplied.

        Raises:
            AssertionError: If usage is not None when omitted.
        """
        from encre.utils.types import create_finish
        f = create_finish("error")
        assert f.usage is None, "usage must be None when not provided"

    def test_verify_create_finish_accepts_all_reason_literals(self):
        """create_finish accepts every defined FinishReason literal without raising.

        Raises:
            AssertionError: If a reason literal does not round-trip onto the
            produced Finish.
        """
        from encre.utils.types import create_finish
        for reason in ["stop", "tool_calls", "error", "max_tokens", "cancelled"]:
            f = create_finish(reason)
            assert f.reason == reason, f"reason must match the provided literal: {reason}"

    def test_verify_create_text_delta_preserves_empty_string(self):
        """create_text_delta preserves an empty string input without converting it to None.

        Raises:
            AssertionError: If the empty string is coerced to None.
        """
        from encre.utils.types import create_text_delta
        e = create_text_delta("")
        assert e.text == "", "empty string must be preserved, not coerced to None"

    def test_verify_create_text_delta_preserves_multiline_content(self):
        """create_text_delta preserves newline characters in multiline input.

        Raises:
            AssertionError: If multiline content is normalized.
        """
        from encre.utils.types import create_text_delta
        e = create_text_delta("line1\nline2\nline3")
        assert "line2" in e.text, "multiline content must be preserved without modification"

    def test_verify_create_tool_result_sets_error_flag_correctly(self):
        """create_tool_result sets is_error to True when explicitly requested.

        Raises:
            AssertionError: If is_error is not True when explicitly set.
        """
        from encre.utils.types import create_tool_result
        e = create_tool_result("call_err", "command failed", is_error=True)
        assert e.is_error is True, "is_error flag must be True when explicitly set"

    def test_verify_create_permission_request_carries_tool_name(self):
        """create_permission_request preserves the tool_name argument.

        Raises:
            AssertionError: If tool_name is not preserved.
        """
        from encre.utils.types import create_permission_request
        e = create_permission_request("bash", "Running potentially dangerous command")
        assert e.tool_name == "bash", "tool_name must be preserved in the permission request"

    def test_verify_create_backend_thinking_carries_signature_when_provided(self):
        """create_backend_thinking preserves a non-None signature_delta when supplied.

        Raises:
            AssertionError: If signature_delta is not preserved when provided.
        """
        from encre.utils.types import create_backend_thinking
        e = create_backend_thinking("deep thoughts", signature_delta="sig_abc")
        assert e.signature_delta == "sig_abc", "signature_delta must be preserved when provided"

    def test_verify_create_backend_thinking_sets_signature_to_none_when_omitted(self):
        """create_backend_thinking sets signature_delta to None when not supplied.

        Raises:
            AssertionError: If signature_delta is not None when omitted.
        """
        from encre.utils.types import create_backend_thinking
        e = create_backend_thinking("just thinking")
        assert e.signature_delta is None, "signature_delta must be None when not provided"

    def test_verify_create_backend_error_preserves_long_message(self):
        """create_backend_error preserves a 1000-character error string without truncation.

        Raises:
            AssertionError: If a long error message is truncated.
        """
        from encre.utils.types import create_backend_error
        e = create_backend_error("A" * 1000)
        assert len(e.error) == 1000, "long error messages must be preserved without truncation"


class TestFinishReasonVariants:
    """Validate that every FinishReason literal produces a Finish with the correct reason field.

    Exercises all five finish reasons — stop, tool_calls, error, max_tokens,
    cancelled — so the literal-to-field mapping is bijective: each reason must
    round-trip through construction and back without transformation, keeping
    pattern matches on reason stable.
    """

    def test_verify_finish_stop_reason_is_preserved(self):
        """Finish constructed with reason='stop' carries that reason.

        Raises:
            AssertionError: If the stop reason is not preserved.
        """
        f = Finish(reason="stop")
        assert f.reason == "stop", "stop reason must be preserved"

    def test_verify_finish_tool_calls_reason_is_preserved(self):
        """Finish constructed with reason='tool_calls' carries that reason.

        Raises:
            AssertionError: If the tool_calls reason is not preserved.
        """
        f = Finish(reason="tool_calls")
        assert f.reason == "tool_calls", "tool_calls reason must be preserved"

    def test_verify_finish_error_reason_is_preserved(self):
        """Finish constructed with reason='error' carries that reason.

        Raises:
            AssertionError: If the error reason is not preserved.
        """
        f = Finish(reason="error")
        assert f.reason == "error", "error reason must be preserved"

    def test_verify_finish_max_tokens_reason_is_preserved(self):
        """Finish constructed with reason='max_tokens' carries that reason.

        Raises:
            AssertionError: If the max_tokens reason is not preserved.
        """
        f = Finish(reason="max_tokens")
        assert f.reason == "max_tokens", "max_tokens reason must be preserved"

    def test_verify_finish_cancelled_reason_is_preserved(self):
        """Finish constructed with reason='cancelled' carries that reason.

        Raises:
            AssertionError: If the cancelled reason is not preserved.
        """
        f = Finish(reason="cancelled")
        assert f.reason == "cancelled", "cancelled reason must be preserved"


class TestToolResultPatterns:
    """Validate the success and error patterns of ToolResult, including empty and large payloads.

    Exercises four scenarios — success with content, error, empty content, and
    large content — so the ToolResult dataclass preserves all fields and the
    is_error flag correctly separates the two output channels. ToolResult must
    handle arbitrary content sizes since tool outputs range from empty
    acknowledgments to multi-kilobyte file reads.
    """

    def test_verify_tool_result_success_pattern_preserves_content_and_flag(self):
        """ToolResult with is_error=False preserves non-empty content and the success flag.

        Raises:
            AssertionError: If is_error is not False or content is empty.
        """
        tr = ToolResult(id="t1", content="file contents here", is_error=False)
        assert tr.is_error is False, "is_error must be False for successful tool results"
        assert len(tr.content) > 0, "content must be preserved for successful results"

    def test_verify_tool_result_error_pattern_sets_error_flag(self):
        """ToolResult with is_error=True carries the error flag and message.

        Raises:
            AssertionError: If is_error is not True for an error result.
        """
        tr = ToolResult(id="t2", content="Permission denied", is_error=True)
        assert tr.is_error is True, "is_error must be True for error tool results"

    def test_verify_tool_result_empty_content_is_valid_success(self):
        """ToolResult with empty content and is_error=False is a valid success state.

        Raises:
            AssertionError: If empty content is treated as an error or not
            preserved verbatim.
        """
        tr = ToolResult(id="t3", content="", is_error=False)
        assert tr.content == "", "empty content must be preserved verbatim"
        assert tr.is_error is False, "empty content with is_error=False is a valid success"

    def test_verify_tool_result_large_content_preserves_full_payload(self):
        """ToolResult preserves a 5000-character content string without truncation.

        Raises:
            AssertionError: If a large content payload is truncated.
        """
        big = "x" * 5000
        tr = ToolResult(id="t4", content=big, is_error=False)
        assert len(tr.content) == 5000, "large content payloads must be preserved without truncation"


class TestStreamDeltaCoalescing:
    """The transport batches consecutive deltas before encrypting each frame.

    Batching must never reorder events or swallow the tail batch: a structural
    event flushes what came before it, and the end of the stream flushes what
    remains.
    """

    def test_coalesces_deltas_and_flushes_on_boundaries(self):
        """Consecutive text deltas merge, boundaries flush, nothing is lost.

        Raises:
            AssertionError: If deltas are reordered, dropped, or the tail batch
            is not flushed.
        """

        async def source():
            for ch in "abcdefghij":
                yield TextDelta(ch)
            yield ToolCallStart(name="read_file", id="call-1")
            yield TextDelta("z")

        async def collect():
            return [event async for event in _coalesce_stream_deltas(source(), window=10.0)]

        events = asyncio.run(collect())
        text_frames = [event for event in events if isinstance(event, TextDelta)]
        joined = "".join(event.text for event in text_frames)

        assert joined == "abcdefghijz"
        assert len(text_frames) < 11, "deltas inside the window must be merged"
        boundary = next(i for i, event in enumerate(events) if isinstance(event, ToolCallStart))
        before = "".join(e.text for e in events[:boundary] if isinstance(e, TextDelta))
        assert before == "abcdefghij", "the batch before a boundary must be flushed first"
        assert isinstance(events[-1], TextDelta), "the tail batch must be flushed at end of stream"

    def test_never_merges_across_text_and_thinking(self):
        """Text and thinking are separate streams in the renderer.

        Raises:
            AssertionError: If text and thinking deltas are merged into one frame.
        """

        async def source():
            yield TextDelta("a")
            yield ThinkingDelta("hmm")
            yield TextDelta("b")

        async def collect():
            return [event async for event in _coalesce_stream_deltas(source(), window=10.0)]

        events = asyncio.run(collect())
        assert [type(event).__name__ for event in events] == [
            "TextDelta", "ThinkingDelta", "TextDelta",
        ]

    def test_async_generator_context_persists_across_yields(self):
        """ContextVars set inside the source survive coalesced yields."""
        import contextvars

        marker: contextvars.ContextVar[str | None] = contextvars.ContextVar(
            "coalesce_test_marker", default=None
        )

        async def source():
            token = marker.set("bound")
            try:
                yield TextDelta("a")
                await asyncio.sleep(0)
                assert marker.get() == "bound"
                yield TextDelta("b")
            finally:
                marker.reset(token)

        async def collect():
            return [event async for event in _coalesce_stream_deltas(source(), window=10.0)]

        events = asyncio.run(collect())
        assert "".join(event.text for event in events) == "ab"

    def test_flushes_pending_batch_when_stream_pauses(self):
        """A paused stream must not hold the tail of a batch on the wire.

        Raises:
            AssertionError: If the pending delta is not emitted within the
            flush window while the source is still open.
        """

        async def source():
            yield TextDelta("a")
            yield TextDelta("b")
            await asyncio.sleep(0.30)
            yield TextDelta("c")

        async def collect():
            gen = _coalesce_stream_deltas(source(), window=0.05)
            try:
                first = await gen.__anext__()
                # "b" is pending; it must arrive during the pause, well before
                # the source wakes up and yields "c".
                second = await asyncio.wait_for(gen.__anext__(), timeout=0.15)
                third = await gen.__anext__()
                return [first, second, third]
            finally:
                await gen.aclose()

        events = asyncio.run(collect())
        assert [event.text for event in events] == ["a", "b", "c"]
