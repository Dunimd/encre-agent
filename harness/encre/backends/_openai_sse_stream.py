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


import time
from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.base import (
    NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
    NativeCompaction,
    normalize_usage,
)
from encre.backends.connection import format_connection_error
from encre.backends.retry import retry_with_backoff
from encre.backends.stream_adapter import SSEStreamAdapter, StopStream
from encre.utils.types import BackendError, BackendEvent, BackendFinish, BackendText, BackendThinking, BackendToolCall, BackendToolCallDelta

from encre.logging_config import get_logger
from ._openai_sse_common import OPENAI_PROTOCOL_RESPONSES
from ._openai_sse_messages import (
    responses_input_items as responses_input_items,
    responses_tool_choice as responses_tool_choice,
    responses_tools as responses_tools,
    sanitize_openai_messages as sanitize_openai_messages,
)


class _OpenAISSEStreamMixin:
    async def _stream_response(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        data: dict[str, Any],
        _extra_kwargs: dict[str, Any],
    ) -> AsyncGenerator[BackendEvent]:
        """Consume an SSE stream and yield parsed events.

        Uses ``httpx.AsyncClient`` with ``auth=Bearer`` and streams the
        response line by line.  Each ``data:`` line is parsed as JSON and
        converted to the appropriate :class:`BackendEvent`.

        The method handles:
        - Text deltas (``delta.content``)
        - Tool call deltas (``delta.tool_calls``) with argument buffering
        - Empty deltas (signals end of a choice)
        - ``[DONE]`` sentinel (signals end of stream)
        - Error events (``data: {"error": ...}``)
        """
        @retry_with_backoff(config=self.retry_config)
        async def _do_stream() -> AsyncGenerator[BackendEvent]:
            _t_req = time.time()
            _log = get_logger("encre.backend")
            _msg_count = len(data.get("messages", []))
            _sys_len = len(str([m for m in data.get("messages", []) if m.get("role") == "system"]))
            _log.info("POST %s/chat/completions model=%s msgs=%d sys_chars=%d thinking=%s timeout=%.0fs",
                       self.api_base_url, data.get("model", "?"), _msg_count, _sys_len,
                       data.get("thinking", {}).get("type", "disabled"), self.http_timeout)
            _log.info("calling client.stream()...")
            try:
                response = await client.send(
                    client.build_request("POST", f"{self.api_base_url}/chat/completions",
                                         headers=headers, json=data),
                    stream=True,
                )
                if self.connection_monitor:
                    self.connection_monitor.record_success(self.api_base_url)
                if self.auth_manager and response.status_code not in (401, 403):
                    self.auth_manager.record_auth_success()
            except Exception as exc:
                if self.connection_monitor:
                    self.connection_monitor.record_failure(
                        self.api_base_url, format_connection_error(exc),
                    )
                _log.error("client.send() raised %s: %s", type(exc).__name__, exc)
                raise
            _log.info("client.send() done status=%d elapsed=%.2fs",
                       response.status_code, time.time() - _t_req)
            try:
                if response.status_code >= 400:
                    if self.auth_manager and response.status_code in (401, 403):
                        self.auth_manager.record_auth_failure()
                    body = await response.aread()
                    body_text = body.decode("utf-8", errors="replace")
                    _log.error(
                        "HTTP %s response body: %s",
                        response.status_code,
                        body_text[:2000],
                    )
                    # Raise with body text embedded in message so it survives
                    # even if the response object's body becomes unavailable
                    # after response.aclose() in the finally block.
                    raise httpx.HTTPStatusError(
                        f"HTTP {response.status_code}: {body_text}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                # Per-request tool call buffer -- never shared across
                # concurrent chats (an instance-level dict would leak
                # partial tool calls between requests).
                tool_call_buffers: dict[int, dict[str, Any]] = {}

                _stream_usage: dict[str, Any] | None = None
                # Buffer the finish reason: usage typically arrives in the
                # final choices-less frame, so Finish is emitted only after
                # the stream has ended and usage has been captured.
                _finish_reason: str | None = None
                _t_first = time.time()

                def _map_frame(_event_type: str, chunk: dict[str, Any]) -> list[BackendEvent]:
                    """Map one OpenAI-protocol SSE frame to backend events."""
                    nonlocal _stream_usage, _finish_reason
                    events: list[BackendEvent] = []

                    # Error event: deliver the error and stop the stream.
                    # StopStream makes the adapter skip the end-of-stream
                    # hook, so no Finish is emitted after an error frame.
                    if "error" in chunk:
                        error_msg = chunk["error"].get("message", str(chunk["error"]))
                        raise StopStream([BackendError(error=error_msg)])

                    choices = chunk.get("choices", [])
                    if not choices:
                        # Usage may appear in a choices-less final chunk
                        if "usage" in chunk:
                            _stream_usage = normalize_usage(chunk["usage"])
                        return events

                    delta = choices[0].get("delta", {})
                    finish_reason = choices[0].get("finish_reason")

                    # Capture usage from final chunk
                    if "usage" in chunk:
                        _stream_usage = normalize_usage(chunk["usage"])

                    # Extra events (reasoning_content, etc.)
                    # Most providers put reasoning text under
                    # ``choices[0].delta.reasoning_content``.  A few put it
                    # at choice level (``choices[0].reasoning_content``) or
                    # even at chunk top level.  Try delta first, then the
                    # choice object, then the whole chunk so we catch all
                    # three shapes.
                    _extra_events = self._extract_extra_stream_events(delta)
                    if not _extra_events:
                        _extra_events = self._extract_extra_stream_events(choices[0])
                    if not _extra_events:
                        _extra_events = self._extract_extra_stream_events(chunk)
                    if _extra_events:
                        # The server is actually thinking -- remember it so
                        # follow-up requests replay ``reasoning_content``
                        # (provider thinking rules).
                        self._server_thinking_observed = True
                    events.extend(_extra_events)

                    # Text delta.
                    content = delta.get("content")
                    if content:
                        events.append(BackendText(text=content))

                    # Tool call deltas.
                    tool_calls = delta.get("tool_calls")
                    if tool_calls:
                        for tc in tool_calls:
                            idx = tc.get("index", 0)
                            if idx not in tool_call_buffers:
                                tool_call_buffers[idx] = {
                                    "id": tc.get("id") or f"call_{idx}",
                                    "name": "",
                                    "arguments": "",
                                }
                            buf = tool_call_buffers[idx]

                            func = tc.get("function", {})
                            func_name = func.get("name", "")
                            if func_name:
                                buf["name"] += func_name

                            func_args = func.get("arguments", "")
                            if func_args:
                                buf["arguments"] += func_args

                            if func_name:
                                events.append(
                                    BackendToolCallDelta(
                                        index=idx, key="name", value=func_name
                                    )
                                )
                            if func_args:
                                events.append(
                                    BackendToolCallDelta(
                                        index=idx, key="arguments", value=func_args
                                    )
                                )

                    # Finish reason signals the end of this choice.  Flush
                    # buffered tool calls now, but defer Finish until the
                    # stream ends so the final usage frame is included.
                    if finish_reason:
                        _finish_reason = finish_reason
                        for tc in tool_call_buffers.values():
                            events.append(
                                BackendToolCall(
                                    id=tc["id"],
                                    name=tc["name"],
                                    arguments=tc["arguments"],
                                )
                            )
                        tool_call_buffers.clear()

                    return events

                def _on_stream_end() -> list[BackendEvent]:
                    """Flush leftovers and emit Finish with captured usage."""
                    events: list[BackendEvent] = []
                    for tc in tool_call_buffers.values():
                        events.append(
                            BackendToolCall(
                                id=tc["id"],
                                name=tc["name"],
                                arguments=tc["arguments"],
                            )
                        )
                    tool_call_buffers.clear()
                    events.append(
                        BackendFinish(reason=_finish_reason or "stop", usage=_stream_usage)
                    )
                    return events

                # Consume via the shared SSE driver: line mechanics (data:
                # prefix stripping, [DONE] sentinel, tolerant JSON parsing)
                # and the response lifecycle live in the adapter; the
                # OpenAI frame mapping above stays provider-specific.
                adapter = SSEStreamAdapter(
                    response,
                    _map_frame,
                    _on_stream_end,
                    on_first_line=lambda: _log.info(
                        "first SSE line after %.2fs", time.time() - _t_first
                    ),
                )
                async for event in adapter.events():
                    yield event
            finally:
                await response.aclose()

        async for event in _do_stream():
            yield event

    def _build_responses_request_data(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        *,
        compact: bool = False,
    ) -> dict[str, Any]:
        """Build the JSON body for ``POST /responses`` (or ``/responses/compact``).

        Chat messages are projected onto Responses input items
        (:func:`responses_input_items`), chat tool definitions onto flat
        function tools (:func:`responses_tools`), and the chat-only thinking
        envelope onto ``reasoning.effort``.  Internal fields are stripped
        through the same sanitizer every OpenAI-protocol backend uses.

        ``compact=True`` emits only fields accepted by ``/responses/compact``
        (model/input/instructions/tools/reasoning); sampling, token limits and
        streaming flags belong to normal ``/responses`` calls only.
        """
        raw_messages = [msg for msg in messages if isinstance(msg, dict)]
        clean_messages, _keep = sanitize_openai_messages(
            raw_messages, keep_reasoning=self._keep_reasoning_content,
        )
        instructions, items = responses_input_items(
            clean_messages,
            allowed_media=self.multimodal_input_kinds,
            raw_messages=raw_messages,
            native_scope=self.native_compaction_scope(),
        )
        if compact:
            compact_data: dict[str, Any] = {
                "model": self.model,
                "input": items,
            }
            if instructions:
                compact_data["instructions"] = instructions
            if tools:
                compact_data["tools"] = responses_tools(tools)
            thinking_param = self._thinking_request_param() or {}
            effort = thinking_param.get("reasoning_effort")
            if effort:
                compact_data["reasoning"] = {"effort": str(effort)}
            return compact_data
        data: dict[str, Any] = {
            "model": self.model,
            "input": items,
            "temperature": temperature,
            "max_output_tokens": max(max_tokens, 1),
            "stream": stream,
        }
        if instructions:
            data["instructions"] = instructions
        self._merge_sampling_overrides(data)
        if tools:
            data["tools"] = responses_tools(tools)
            data["tool_choice"] = responses_tool_choice(tool_choice)
        # Only the OpenAI reasoning envelope translates to Responses
        # (``reasoning.effort``); provider-specific chat shapes are omitted
        # rather than sent as unknown fields.
        thinking_param = self._thinking_request_param() or {}
        effort = thinking_param.get("reasoning_effort")
        if effort:
            data["reasoning"] = {"effort": str(effort)}
        return data

    async def native_compact(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
    ) -> NativeCompaction | None:
        """Compact *messages* via OpenAI Responses ``POST /responses/compact``.

        The endpoint returns a ``response.compaction`` object whose ``output``
        carries an encrypted ``compaction`` checkpoint plus any preserved
        response items.  Those items are stored verbatim and replayed as
        ``input`` on later Responses requests; the checkpoint is scoped to
        this provider/endpoint so foreign providers degrade to textual
        fallback instead of sending undecodable ciphertext.  Returns ``None``
        on unsupported endpoints or malformed responses so the caller falls
        back to the canonical local summary path.
        """
        if (
            not messages
            or self.protocol != OPENAI_PROTOCOL_RESPONSES
            or getattr(self, "_native_compaction_unavailable", False)
        ):
            return None
        data = self._build_responses_request_data(
            messages, tools=tools, compact=True,
        )
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self.api_base_url}/responses/compact"

        @retry_with_backoff(config=self.retry_config)
        async def _do_compact() -> httpx.Response:
            try:
                response = await client.post(url, headers=headers, json=data)
            except Exception as exc:
                if self.connection_monitor:
                    self.connection_monitor.record_failure(
                        self.api_base_url, format_connection_error(exc),
                    )
                raise
            if self.connection_monitor:
                self.connection_monitor.record_success(self.api_base_url)
            if self.auth_manager:
                if response.status_code in (401, 403):
                    self.auth_manager.record_auth_failure()
                else:
                    self.auth_manager.record_auth_success()
            return response

        try:
            response = await _do_compact()
        except Exception as exc:
            logger = get_logger("encre.backend")
            logger.info("responses native compaction failed: %s", exc)
            return None
        if response.status_code != 200:
            logger = get_logger("encre.backend")
            logger.info(
                "responses native compaction unavailable (%s)",
                response.status_code,
            )
            if response.status_code in (404, 405, 501):
                # Lazy capability probe: the endpoint exists only on some
                # Responses-compatible servers (OpenAI, xAI, vLLM Agentic
                # API); stop probing once it is advertised as absent and let
                # the engine use the canonical local summariser.
                self._native_compaction_unavailable = True
            return None
        try:
            payload = response.json()
        except Exception:
            return None
        if not isinstance(payload, dict) or payload.get("object") != "response.compaction":
            return None
        raw_output = payload.get("output")
        if not isinstance(raw_output, list):
            return None
        output_items: list[dict[str, Any]] = []
        has_checkpoint = False
        for item in raw_output:
            if not isinstance(item, dict):
                continue
            # The compacted window is canonical: keep every retained item
            # (compaction checkpoint, messages, tools/config updates) in the
            # exact order returned -- pruning it would drop carried state.
            if item.get("type") == "compaction":
                encrypted = item.get("encrypted_content")
                if not isinstance(encrypted, str) or not encrypted.strip():
                    return None
                has_checkpoint = True
            output_items.append(dict(item))
        if not has_checkpoint or not output_items:
            return None
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else None
        return NativeCompaction(
            summary="",
            protocol=NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
            scope=self.native_compaction_scope(),
            output_items=tuple(output_items),
            response_id=str(payload.get("id") or ""),
            usage=usage,
            meta={"model": str(self.model)},
        )

    async def _responses_stream_response(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        data: dict[str, Any],
    ) -> AsyncGenerator[BackendEvent]:
        """Consume the Responses API SSE stream and yield backend events.

        Maps ``response.output_text.delta`` to text, reasoning summary
        deltas to thinking, ``function_call`` items/argument deltas to tool
        calls (buffered per call item and flushed with the full arguments),
        and ``response.completed`` / ``response.incomplete`` to the finish
        event with normalized usage.
        """
        @retry_with_backoff(config=self.retry_config)
        async def _do_stream() -> AsyncGenerator[BackendEvent]:
            _log = get_logger("encre.backend")
            _log.info(
                "POST %s/responses model=%s items=%d timeout=%.0fs",
                self.api_base_url, data.get("model", "?"),
                len(data.get("input") or []), self.http_timeout,
            )
            try:
                response = await client.send(
                    client.build_request(
                        "POST", f"{self.api_base_url}/responses",
                        headers=headers, json=data,
                    ),
                    stream=True,
                )
                if self.connection_monitor:
                    self.connection_monitor.record_success(self.api_base_url)
                if self.auth_manager and response.status_code not in (401, 403):
                    self.auth_manager.record_auth_success()
            except Exception as exc:
                if self.connection_monitor:
                    self.connection_monitor.record_failure(
                        self.api_base_url, format_connection_error(exc),
                    )
                raise
            try:
                if response.status_code >= 400:
                    if self.auth_manager and response.status_code in (401, 403):
                        self.auth_manager.record_auth_failure()
                    body = await response.aread()
                    body_text = body.decode("utf-8", errors="replace")
                    _log.error(
                        "HTTP %s response body: %s",
                        response.status_code, body_text[:2000],
                    )
                    raise httpx.HTTPStatusError(
                        f"HTTP {response.status_code}: {body_text}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()

                call_buffers: dict[int, dict[str, Any]] = {}
                index_by_item: dict[str, int] = {}
                next_index = 0
                usage: dict[str, Any] | None = None
                finish_reason = "stop"

                def _register_call(item: dict[str, Any]) -> tuple[int, dict[str, Any]]:
                    """Return (index, buffer) for one ``function_call`` item."""
                    nonlocal next_index
                    item_id = str(item.get("id") or item.get("call_id") or "")
                    index = index_by_item.get(item_id)
                    if index is None:
                        index = next_index
                        next_index += 1
                        if item_id:
                            index_by_item[item_id] = index
                        call_buffers[index] = {
                            "id": str(
                                item.get("call_id") or item_id or f"call_{index}"
                            ),
                            "name": str(item.get("name", "")),
                            "arguments": str(item.get("arguments") or ""),
                        }
                    return index, call_buffers[index]

                def _map_frame(
                    event_type: str, chunk: dict[str, Any],
                ) -> list[BackendEvent]:
                    """Map one Responses SSE frame to backend events."""
                    nonlocal usage, finish_reason
                    events: list[BackendEvent] = []
                    etype = str(chunk.get("type") or event_type or "")
                    if etype in ("error", "response.failed"):
                        error = chunk.get("error")
                        info = error if isinstance(error, dict) else {}
                        raise StopStream([BackendError(
                            error=str(
                                info.get("message")
                                or chunk.get("message")
                                or "Responses API error"
                            ),
                            code=str(info.get("code") or "unknown"),
                        )])
                    if etype == "response.output_text.delta":
                        delta = chunk.get("delta")
                        if isinstance(delta, str) and delta:
                            events.append(BackendText(text=delta))
                        return events
                    if etype == "response.refusal.delta":
                        delta = chunk.get("delta")
                        if isinstance(delta, str) and delta:
                            events.append(BackendText(text=delta))
                        return events
                    if etype in (
                        "response.reasoning_summary_text.delta",
                        "response.reasoning_text.delta",
                    ):
                        delta = chunk.get("delta")
                        if isinstance(delta, str) and delta:
                            self._server_thinking_observed = True
                            events.append(BackendThinking(text=delta))
                        return events
                    if etype == "response.output_item.added":
                        item = chunk.get("item")
                        if isinstance(item, dict) and item.get("type") == "function_call":
                            index, buf = _register_call(item)
                            if buf["name"]:
                                events.append(BackendToolCallDelta(
                                    index=index, key="name", value=buf["name"],
                                ))
                        return events
                    if etype == "response.function_call_arguments.delta":
                        delta = chunk.get("delta")
                        if not isinstance(delta, str) or not delta:
                            return events
                        item_id = str(chunk.get("item_id") or "")
                        index = index_by_item.get(item_id)
                        if index is None:
                            index, buf = _register_call({
                                "id": item_id, "name": "", "arguments": "",
                            })
                        else:
                            buf = call_buffers[index]
                        buf["arguments"] += delta
                        events.append(BackendToolCallDelta(
                            index=index, key="arguments", value=delta,
                        ))
                        return events
                    if etype == "response.output_item.done":
                        item = chunk.get("item")
                        if isinstance(item, dict) and item.get("type") == "function_call":
                            index, buf = _register_call(item)
                            if item.get("name"):
                                buf["name"] = str(item["name"])
                            if item.get("arguments"):
                                buf["arguments"] = str(item["arguments"])
                            events.append(BackendToolCall(
                                id=buf["id"],
                                name=buf["name"],
                                arguments=buf["arguments"] or "{}",
                            ))
                            call_buffers.pop(index, None)
                        return events
                    if etype in ("response.completed", "response.incomplete"):
                        resp = chunk.get("response")
                        info = resp if isinstance(resp, dict) else {}
                        raw_usage = info.get("usage")
                        if isinstance(raw_usage, dict):
                            usage = normalize_usage(raw_usage)
                        status = str(info.get("status") or "")
                        if etype == "response.incomplete" or status == "incomplete":
                            finish_reason = "length"
                        return events
                    return events

                def _on_stream_end() -> list[BackendEvent]:
                    """Flush leftover calls and emit the finish event."""
                    events: list[BackendEvent] = []
                    for buf in call_buffers.values():
                        events.append(BackendToolCall(
                            id=buf["id"],
                            name=buf["name"],
                            arguments=buf["arguments"] or "{}",
                        ))
                    call_buffers.clear()
                    events.append(BackendFinish(reason=finish_reason, usage=usage))
                    return events

                adapter = SSEStreamAdapter(response, _map_frame, _on_stream_end)
                async for event in adapter.events():
                    yield event
            finally:
                await response.aclose()

        async for event in _do_stream():
            yield event

    async def _responses_non_stream_response(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        data: dict[str, Any],
    ) -> AsyncGenerator[BackendEvent]:
        """Send one non-streaming Responses request and parse the body."""
        @retry_with_backoff(config=self.retry_config)
        async def _do_non_stream() -> AsyncGenerator[BackendEvent]:
            try:
                response = await client.post(
                    f"{self.api_base_url}/responses",
                    headers=headers,
                    json=data,
                )
                if self.connection_monitor:
                    self.connection_monitor.record_success(self.api_base_url)
                if self.auth_manager and response.status_code not in (401, 403):
                    self.auth_manager.record_auth_success()
            except Exception as exc:
                if self.connection_monitor:
                    self.connection_monitor.record_failure(
                        self.api_base_url, format_connection_error(exc),
                    )
                raise
            if self.auth_manager and response.status_code in (401, 403):
                self.auth_manager.record_auth_failure()
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                yield BackendError(error="Responses API returned an invalid body")
                return
            if result.get("error"):
                error = result["error"]
                info = error if isinstance(error, dict) else {}
                yield BackendError(
                    error=str(info.get("message") or error),
                    code=str(info.get("code") or "unknown"),
                )
                return

            usage = normalize_usage(result.get("usage"))
            finish_reason = (
                "length" if result.get("status") == "incomplete" else "stop"
            )
            for item in result.get("output") or []:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                if itype == "message":
                    for block in item.get("content") or []:
                        if not isinstance(block, dict):
                            continue
                        btype = block.get("type")
                        if btype == "output_text":
                            text = str(block.get("text", ""))
                            if text:
                                yield BackendText(text=text)
                        elif btype == "refusal":
                            text = str(block.get("refusal", ""))
                            if text:
                                yield BackendText(text=text)
                elif itype == "reasoning":
                    for block in item.get("summary") or []:
                        if (
                            isinstance(block, dict)
                            and block.get("type") == "summary_text"
                        ):
                            text = str(block.get("text", ""))
                            if text:
                                self._server_thinking_observed = True
                                yield BackendThinking(text=text)
                elif itype == "function_call":
                    yield BackendToolCall(
                        id=str(item.get("call_id") or item.get("id") or ""),
                        name=str(item.get("name", "")),
                        arguments=str(item.get("arguments") or "{}"),
                    )
            yield BackendFinish(reason=finish_reason, usage=usage)

        async for event in _do_non_stream():
            yield event
