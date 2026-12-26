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


import json
from collections.abc import AsyncGenerator
from typing import Any
from encre import BackendEvent
from encre import create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta

from ._bedrock_common import logger as logger


class _BedrockBackend_Part2:
    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
    ) -> AsyncGenerator[BackendEvent]:
        """Send a chat completion request and stream back events.

        Uses the Bedrock Converse API (streaming or non-streaming) to
        generate responses from the configured model.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions in OpenAI format.
            tool_choice: Tool selection strategy (``"auto"``, ``"any"``,
                ``"none"``).
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: If True (default), uses the Converse Stream API.
            enable_caching: Not supported by Bedrock Converse API (ignored).

        Yields:
            :class:`BackendText`, :class:`BackendToolCallDelta`,
            :class:`BackendToolCall`, :class:`BackendFinish`, or
            :class:`BackendError`.
        """
        try:
            await self._ensure_client()
        except ImportError as e:
            yield create_backend_error(str(e))
            return

        import asyncio

        # Convert the OpenAI-style history into Converse API shape and
        # separate out any system prompt (Converse takes it separately).
        converted_messages, system_message = self._convert_messages(messages)

        inference_config: dict[str, Any] = {
            "maxTokens": max_tokens,
            "temperature": temperature,
        }
        # Provider "advanced config" sampling overrides: the Converse API
        # inferenceConfig supports temperature/topP only; topK would be
        # rejected as an unknown field, so it is mapped then dropped.
        self._merge_sampling_overrides(
            inference_config,
            mapping={"top_p": "topP", "top_k": "_unsupported_top_k"},
        )
        inference_config.pop("_unsupported_top_k", None)

        params: dict[str, Any] = {
            "modelId": self.model,
            "messages": converted_messages,
            "inferenceConfig": inference_config,
        }

        if system_message:
            params["system"] = [{"text": system_message}]

        if tools:
            params["toolConfig"] = {
                "tools": self._convert_tools(tools),
            }
            if tool_choice == "any":
                params["toolConfig"]["toolChoice"] = {"any": {}}
            elif tool_choice == "none":
                params["toolConfig"]["toolChoice"] = {"none": {}}

        # Extended thinking is exposed through Converse via provider-specific
        # request fields below. No model-name check is performed: the caller
        # enables thinking explicitly, and the default is to omit the field
        # entirely.
        if self.thinking_mode != "disabled":
            if self.thinking_mode == "adaptive":
                # Adaptive mode ignores budget_tokens; it optionally accepts
                # an effort level through outputConfig.
                params["additionalModelRequestFields"] = {
                    "thinking": {"type": "adaptive"},
                }
                effort = (self.thinking_effort or "").lower()
                if effort in {"low", "medium", "high"}:
                    params["outputConfig"] = {"effort": effort}
            else:
                budget = int(self.thinking_budget_tokens or 16000)
                budget = max(1024, min(budget, 63999))
                params["additionalModelRequestFields"] = {
                    "thinking": {
                        "type": "enabled",
                        "budget_tokens": budget,
                    }
                }

        try:
            loop = asyncio.get_running_loop()

            if stream:
                # boto3 is synchronous; drive the streaming call from a worker thread.
                response = await loop.run_in_executor(
                    None,
                    lambda: self._client.converse_stream(**params),
                )

                stream = response.get("stream", [])
                finish_reason: str = "stop"
                tool_use_buffer: dict[str, Any] | None = None
                tool_index: int = 0
                thinking_block: bool = False  # in-progress block is thinking
                _usage: dict[str, int] | None = None
                # ``thinking_block`` records whether the in-progress content
                # block is reasoning, so its deltas are routed to
                # create_backend_thinking versus create_backend_text.

                # boto3's EventStream is synchronous, so iterating it inline
                # would block the event loop for the whole response. Pump
                # events from a worker thread into an asyncio.Queue and
                # consume them asynchronously here.
                queue: asyncio.Queue[Any] = asyncio.Queue()
                _stream_end: object = object()

                def _pump_stream() -> None:
                    try:
                        for event in stream:
                            loop.call_soon_threadsafe(queue.put_nowait, event)
                    except BaseException as exc:  # surfaced to the consumer
                        loop.call_soon_threadsafe(queue.put_nowait, exc)
                    finally:
                        loop.call_soon_threadsafe(queue.put_nowait, _stream_end)

                loop.run_in_executor(None, _pump_stream)

                try:
                    while True:
                        item = await queue.get()
                        if item is _stream_end:
                            break
                        if isinstance(item, BaseException):
                            raise item
                        event = item

                        if "contentBlockStart" in event:
                            # A new content block begins; classify it as tool vs thinking.
                            start = event["contentBlockStart"]
                            tool_use = start.get("toolUse", {})
                            thinking_data = start.get("thinking", {})
                            if tool_use:
                                thinking_block = False
                                tool_use_buffer = {
                                    "toolUseId": tool_use.get("toolUseId", ""),
                                    "name": tool_use.get("name", ""),
                                    "input": "",
                                }
                                yield create_backend_tool_call_delta(tool_index, "name", tool_use.get("name", ""))
                            elif thinking_data:
                                thinking_block = True
                                # Initial thinking text arrives in contentBlockStart.
                                text = thinking_data.get("text", "")
                                if text:
                                    yield create_backend_thinking(text)
                            else:
                                thinking_block = False

                        elif "contentBlockDelta" in event:
                            delta = event["contentBlockDelta"]
                            if thinking_block:
                                th_text = delta.get("delta", {}).get("text", "")
                                if th_text:
                                    yield create_backend_thinking(th_text)
                            else:
                                text_delta = delta.get("delta", {}).get("text", "")
                                if text_delta:
                                    yield create_backend_text(text_delta)
                            tool_input_delta = delta.get("delta", {}).get("toolInput", {}).get("input", "")
                            if tool_input_delta and tool_use_buffer is not None:
                                if isinstance(tool_input_delta, str):
                                    tool_use_buffer["input"] += tool_input_delta
                                td = tool_input_delta
                                arg_val = td if isinstance(td, str) else json.dumps(td)
                                yield create_backend_tool_call_delta(
                                    tool_index,
                                    "arguments",
                                    arg_val,
                                )

                        elif "contentBlockStop" in event:
                            if tool_use_buffer is not None:
                                buf_input = tool_use_buffer["input"]
                                arg_str = buf_input if isinstance(buf_input, str) else json.dumps(buf_input)
                                yield create_backend_tool_call(
                                    id=tool_use_buffer["toolUseId"],
                                    name=tool_use_buffer["name"],
                                    arguments=arg_str,
                                )
                                tool_use_buffer = None
                                tool_index += 1

                        elif "messageStop" in event:
                            # Message finished; map Bedrock's stop reason.
                            stop_reason = event["messageStop"].get("stopReason", "")
                            if stop_reason == "end_turn":
                                finish_reason = "stop"
                            elif stop_reason == "tool_use":
                                finish_reason = "tool_calls"
                            elif stop_reason == "max_tokens":
                                finish_reason = "max_tokens"
                            else:
                                finish_reason = stop_reason or "stop"

                        elif "internalServerException" in event:
                            yield create_backend_error("Bedrock internal server error")
                            return

                        elif "metadata" in event:
                            meta_usage = event["metadata"].get("usage", {})
                            if meta_usage:
                                _usage = {
                                    "input_tokens": meta_usage.get("inputTokens", 0),
                                    "output_tokens": meta_usage.get("outputTokens", 0),
                                }
                finally:
                    # Close the stream to unblock the pump if the consumer exits early.
                    stream_close = getattr(stream, "close", None)
                    if stream_close is not None:
                        try:
                            stream_close()
                        except Exception:
                            logger.debug("exception suppressed", exc_info=True)
                yield create_backend_finish(finish_reason, usage=_usage)

            else:
                # Non-streaming path: a single blocking Converse call off-thread.
                response = await loop.run_in_executor(
                    None,
                    lambda: self._client.converse(**params),
                )

                output = response.get("output", {})
                message = output.get("message", {})
                content = message.get("content", [])

                for block in content:
                    if "thinking" in block:
                        yield create_backend_thinking(block["thinking"].get("text", ""))
                    elif "text" in block:
                        yield create_backend_text(block["text"])
                    elif "toolUse" in block:
                        tool_use = block["toolUse"]
                        yield create_backend_tool_call(
                            id=tool_use.get("toolUseId", ""),
                            name=tool_use.get("name", ""),
                            arguments=json.dumps(tool_use.get("input", {})),
                        )

                stop_reason = response.get("stopReason", "end_turn")
                usage_raw = response.get("usage", {})
                _non_stream_usage: dict[str, int] | None = None
                if usage_raw:
                    _non_stream_usage = {
                        "input_tokens": usage_raw.get("inputTokens", 0),
                        "output_tokens": usage_raw.get("outputTokens", 0),
                    }
                if stop_reason == "end_turn":
                    yield create_backend_finish("stop", usage=_non_stream_usage)
                elif stop_reason == "tool_use":
                    yield create_backend_finish("tool_calls", usage=_non_stream_usage)
                else:
                    yield create_backend_finish(stop_reason or "stop", usage=_non_stream_usage)

        except Exception as e:
            yield create_backend_error(str(e))

    @staticmethod
    def _to_stability_aspect(width: int, height: int) -> str:
        """Map a pixel size to the closest Stability aspect ratio token.

        Returns the exact ratio for known dimensions and ``"1:1"`` for any
        other size.

        Args:
            width: Image width in pixels.
            height: Image height in pixels.

        Returns:
            A Stability aspect ratio token such as ``"1:1"`` or ``"16:9"``.
        """
        ratios = {
            (1024, 1024): "1:1",
            (1152, 896): "5:4",
            (1216, 832): "3:2",
            (1344, 768): "16:9",
            (1536, 640): "21:9",
            (896, 1152): "4:5",
            (832, 1216): "2:3",
            (768, 1344): "9:16",
            (640, 1536): "9:21",
        }
        return ratios.get((width, height), "1:1")

    async def create_embeddings(
        self,
        input: str | list[str],
        model: str | None = None,
        _encoding_format: str = "float",
        dimensions: int | None = None,
        _user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate embeddings via a caller-supplied Bedrock embedding model.

        Each input text is sent as its own ``InvokeModel`` request. Titan
        Embeddings and Cohere Embed use their native request shapes; any
        other model falls back to a generic ``inputText`` body.

        Args:
            input: Text or list of texts to embed.
            model: Bedrock embedding model ID. Defaults to the backend model.
            _encoding_format: Unused (Bedrock always returns float vectors).
            dimensions: Requested embedding dimension, when the model supports
                it (e.g. Titan Embeddings ``dimensions`` or Cohere
                ``output_dimension``).
            _user: Unused.
            extra_params: Extra request fields merged into the body.

        Returns:
            An :class:`EmbeddingResponse` with one :class:`EmbeddingResult`
            per input text.
        """
        from encre import EmbeddingResponse, EmbeddingResult

        texts = [input] if isinstance(input, str) else list(input)

        model_id = model or self.model
        if not model_id:
            raise ValueError(
                "Bedrock embeddings require an explicit model id"
            )
        embeddings: list[EmbeddingResult] = []
        for idx, text in enumerate(texts):
            if model_id.startswith("amazon.titan-embed"):
                body: dict[str, Any] = {"inputText": text}
                if dimensions is not None:
                    body["dimensions"] = dimensions
                if extra_params:
                    body.update(extra_params)
                payload = await self._invoke_model(model_id, body)
                embedding = payload.get("embedding", []) or []
            elif model_id.startswith("cohere.embed"):
                body = {
                    "texts": [text],
                    "input_type": "search_document",
                }
                if dimensions is not None:
                    body["output_dimension"] = dimensions
                if extra_params:
                    body.update(extra_params)
                payload = await self._invoke_model(model_id, body)
                embeddings_raw = payload.get("embeddings", []) or []
                embedding = embeddings_raw[0] if embeddings_raw and isinstance(embeddings_raw[0], list) else []
            else:
                body = {"inputText": text}
                if dimensions is not None:
                    body["dimensions"] = dimensions
                payload = await self._invoke_model(model_id, body)
                embedding = payload.get("embedding", []) or []

            embeddings.append(
                EmbeddingResult(
                    index=idx,
                    embedding=list(embedding),
                    object="embedding",
                    model=model_id,
                )
            )
        return EmbeddingResponse(
            object="list",
            data=embeddings,
            model=model_id,
            provider="bedrock",
            usage={},
        )
