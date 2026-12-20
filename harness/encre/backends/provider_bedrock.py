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

"""AWS Bedrock backend driving the Converse API for chat, images, and embeddings.

Bedrock is a managed service exposing foundation models from Anthropic, Meta,
Mistral, Amazon, AI21, and Cohere behind one unified request shape, so the
caller never needs to know the vendor-specific wire format. This backend uses
the Converse API for chat and the ``InvokeModel`` API for image generation and
text embeddings.

Key characteristics:

- Authentication uses AWS credentials (access key, secret key, region). When
  they are not supplied the default AWS credential chain is used (environment
  variables, ``~/.aws/credentials``).
- All calls run through ``boto3``; the synchronous client and the synchronous
  EventStream are always driven from worker threads so the async event loop
  stays free.
- Streaming uses the Converse Stream API, whose synchronous EventStream is
  pumped from a worker thread into an ``asyncio.Queue``.
- Tool calling is enabled for the models that expose it through Converse.
- The context window is taken from the caller's model registry; no built-in
  model table or name heuristic is consulted.
- Extended thinking is supported for Anthropic Claude models via
  provider-specific request fields.

The chat model and the image/embedding model are always supplied by the
caller's configuration; no built-in model is assumed.
"""

import json
from collections.abc import AsyncGenerator
from typing import Any

from encre import BaseBackend
from encre import extract_image_source, extract_media_source
from encre import get_logger
from encre import BackendEvent
from encre import create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta

logger = get_logger(__name__)


class BedrockBackend(BaseBackend):
    """AWS Bedrock backend built on the unified Converse API.

    Presents a single request shape for foundation models from Anthropic,
    Meta, Mistral, Amazon, AI21, and Cohere, so callers do not need to know
    the vendor-specific request format.

    Authentication uses AWS credentials (``aws_access_key_id``,
    ``aws_secret_access_key``, ``region_name``). When credentials are not
    provided, the default AWS credential chain is used (environment
    variables, ``~/.aws/credentials``).

    Args:
        model: Bedrock model ID supplied by the caller. Empty by default;
            no built-in model is assumed.
        aws_access_key_id: Optional AWS access key ID.
        aws_secret_access_key: Optional AWS secret access key.
        region_name: AWS region name (e.g., ``"us-west-2"``). Defaults to
            ``"us-east-1"``.
        **kwargs: Additional arguments (currently unused).
    """

    def __init__(
        self,
        model: str = "",
        aws_access_key_id: str = "",
        aws_secret_access_key: str = "",
        region_name: str = "us-east-1",
        thinking_mode: str = "disabled",
        thinking_budget_tokens: int = 16000,
        thinking_effort: str = "",
        **_kwargs: Any,
    ) -> None:
        """Store the credential and extended-thinking configuration.

        The boto3 client is not created here; it is built lazily on the first
        request by :meth:`_ensure_client`.

        Args:
            model: Bedrock model ID supplied by the caller. Empty by default;
                no built-in model is assumed.
            aws_access_key_id: Optional AWS access key ID.
            aws_secret_access_key: Optional AWS secret access key.
            region_name: AWS region. Defaults to ``us-east-1``.
            thinking_mode: One of ``"enabled"`` (explicit budget),
                ``"adaptive"`` (Claude Opus 4.6+ / Sonnet 4.6+ only), or
                ``"disabled"``. Only applies to Anthropic Claude models.
            thinking_budget_tokens: Token budget for extended thinking on
                Claude models. Ignored when ``thinking_mode`` is
                ``"disabled"`` or ``"adaptive"``.
            thinking_effort: Optional effort level for ``"adaptive"`` mode.
                One of ``"low"``, ``"medium"``, ``"high"``. Empty string
                leaves the choice to the model. Only applies to Anthropic
                Claude models.
            **_kwargs: Additional arguments (currently unused).
        """
        self.model = model
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.region_name = region_name
        self.thinking_mode = thinking_mode
        self.thinking_budget_tokens = thinking_budget_tokens
        self.thinking_effort = thinking_effort
        self._client = None

    async def _ensure_client(self) -> None:
        """Create the Bedrock Runtime client once, off the event loop.

        Builds a ``boto3`` Bedrock Runtime client with the configured
        credentials. If no credentials are provided, the default AWS
        credential chain is used. The result is cached on ``self._client``.

        The synchronous boto3 session creation is run in a thread pool
        executor to avoid blocking the async event loop.

        Raises:
            ImportError: If ``boto3`` is not installed.
        """
        if self._client is not None:
            return
        import asyncio

        def _create_client():
            try:
                import boto3

                session_kwargs: dict[str, Any] = {"region_name": self.region_name}
                if self.aws_access_key_id and self.aws_secret_access_key:
                    session_kwargs["aws_access_key_id"] = self.aws_access_key_id
                    session_kwargs["aws_secret_access_key"] = self.aws_secret_access_key
                session = boto3.Session(**session_kwargs)
                return session.client("bedrock-runtime")
            except ImportError as e:
                raise ImportError("boto3 not installed. Install with: pip install boto3") from e

        loop = asyncio.get_running_loop()
        self._client = await loop.run_in_executor(None, _create_client)

    def _convert_messages(self, messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Convert OpenAI-format messages to Bedrock Converse API format.

        Maps roles (``system`` -> system prompt, ``assistant`` -> assistant,
        ``user`` -> user, ``tool`` -> user with ``toolResult`` content
        blocks). Multiple system messages are merged into one system prompt;
        assistant tool-call turns replay reasoning content for
        extended-thinking models.

        Args:
            messages: OpenAI-format message list.

        Returns:
            A tuple of (converted_messages, system_prompt) where
            ``system_prompt`` is the merged system prompt (or None).
        """
        converted: list[dict[str, Any]] = []
        system_texts: list[str] = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                # Gather all system messages so they can be merged into one
                # prompt instead of being silently dropped.
                if isinstance(content, str):
                    if content:
                        system_texts.append(content)
                elif isinstance(content, list):
                    text = "\n".join(
                        item.get("text", "")
                        for item in content
                        if isinstance(item, dict) and item.get("type") == "text"
                    )
                    if text:
                        system_texts.append(text)
                elif content:
                    system_texts.append(json.dumps(content))
                continue

            if role == "assistant":
                tool_calls = msg.get("tool_calls")
                if tool_calls:
                    content_blocks: list[dict[str, Any]] = []
                    # On tool-call turns, extended-thinking models require the
                    # assistant's ``reasoningContent`` (including its signature)
                    # to be replayed; plain text alone is rejected, so a block
                    # lacking a signature is dropped.
                    reasoning_blocks = msg.get("reasoning_blocks")
                    if not reasoning_blocks:
                        reasoning_text = msg.get("reasoning_content", "")
                        reasoning_blocks = (
                            [{"text": reasoning_text, "signature": ""}] if reasoning_text else []
                        )
                    for rb in reasoning_blocks:
                        if not isinstance(rb, dict):
                            continue
                        if rb.get("signature"):
                            content_blocks.append(
                                {
                                    "reasoningContent": {
                                        "text": rb.get("text") or "",
                                        "signature": rb["signature"],
                                    }
                                }
                            )
                    for tc in tool_calls:
                        func = tc.get("function", {})
                        func_args = func.get("arguments", "{}")
                        content_blocks.append(
                            {
                                "toolUse": {
                                    "toolUseId": tc.get("id", f"tooluse_{hash(str(tc))}"),
                                    "name": func.get("name", ""),
                                    "input": (json.loads(func_args) if func_args else {}),
                                }
                            }
                        )
                    converted.append({"role": "assistant", "content": content_blocks})
                else:
                    converted.append({"role": "assistant", "content": [{"text": content}]})
                continue

            if role == "tool":
                tool_use_id = msg.get("tool_call_id", f"tooluse_{hash(str(msg))}")
                converted.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "toolResult": {
                                    "toolUseId": tool_use_id,
                                    "content": [
                                        {
                                            "text": (content if isinstance(content, str) else json.dumps(content)),
                                        }
                                    ],
                                }
                            }
                        ],
                    }
                )
                continue

            if isinstance(content, str):
                converted.append({"role": "user", "content": [{"text": content}]})
            elif isinstance(content, list):
                blocks = []
                for item in content:
                    if item.get("type") == "text":
                        blocks.append({"text": item.get("text", "")})
                    elif item.get("type") in ("image_url", "image", "input_image"):
                        image_block = self._convert_image_block(item)
                        if image_block is not None:
                            blocks.append(image_block)
                    elif item.get("type") == "media":
                        media_block = self._convert_media_block(item)
                        if media_block is not None:
                            blocks.append(media_block)
                converted.append({"role": "user", "content": blocks})

        system_message: str | None = "\n\n".join(system_texts) if system_texts else None
        return converted, system_message

    def _convert_media_block(self, item: dict[str, Any]) -> dict[str, Any]:
        """Convert a ``media`` part to a Bedrock document block.

        Converse accepts PDF as a document; kinds missing from
        :attr:`multimodal_input_kinds` (audio/video) degrade to a text note
        instead of producing a 400.

        Args:
            item: A provider-agnostic ``media`` content part.

        Returns:
            A Bedrock document block, or a text block describing the payload
            when the media cannot be decoded or is not an accepted kind.
        """
        media = extract_media_source(item)
        if media is None:
            return {
                "text": "[Attached media could not be decoded]",
            }
        media_type, payload = media
        name = str(item.get("name") or "attachment")
        safe_name = "".join(
            ch if ch.isalnum() or ch in "-_" else "_" for ch in name
        )[:64] or "attachment"
        if media_type == "application/pdf" and "pdf" in self.multimodal_input_kinds:
            return {
                "document": {
                    "format": "pdf",
                    "name": safe_name,
                    "source": {"bytes": payload},
                }
            }
        return {
            "text": (
                f"[Attached {name} ({media_type}) — this Bedrock model accepts "
                "images and PDF documents, not audio or video. If you need to "
                "inspect the file, use the available file tools.]"
            )
        }

    @staticmethod
    def _convert_image_block(item: dict[str, Any]) -> dict[str, Any] | None:
        """Convert an OpenAI-format image block to Bedrock image format.

        Converse only accepts raw bytes, so a ``data:`` URL is decoded and an
        Anthropic-style ``source`` block is unwrapped. Remote URLs are
        rejected (returning ``None``) because Converse has no way to fetch
        them and forwarding the URL text as image bytes yields a corrupt
        payload that Bedrock rejects as an invalid image.

        Args:
            item: A content block carrying ``image_url`` or ``source``.

        Returns:
            A Bedrock-format image block, or ``None`` when the payload is not
            a decodable image or uses a format Converse does not accept.
        """
        inline = extract_image_source(item)
        if inline is None:
            return None
        mime_type, image_bytes = inline
        fmt = mime_type.split("/")[-1].lower() if "/" in mime_type else "jpeg"
        if fmt == "jpg":
            fmt = "jpeg"
        if fmt not in ("png", "jpeg", "gif", "webp"):
            return None
        return {
            "image": {
                "format": fmt,
                "source": {"bytes": image_bytes},
            }
        }

    def _convert_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert OpenAI-format tools to Bedrock Converse tool format.

        Each ``function`` tool becomes a ``toolSpec`` carrying the function
        name, description, and JSON input schema (when parameters are
        present). Non-function tools are skipped.

        Args:
            tools: OpenAI-format tool list.

        Returns:
            A list of Bedrock-format tool specifications.
        """
        converted: list[dict[str, Any]] = []
        for tool in tools:
            if tool.get("type") == "function":
                func = tool.get("function", {})
                tool_spec: dict[str, Any] = {
                    "toolSpec": {
                        "name": func.get("name", ""),
                        "description": func.get("description", ""),
                    }
                }
                if func.get("parameters"):
                    tool_spec["toolSpec"]["inputSchema"] = {"json": func["parameters"]}
                converted.append(tool_spec)
        return converted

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

    def supports_tool_calling(self) -> bool:
        """Return whether the Converse API supports tool calling for this model.

        Bedrock exposes tool calling through Converse for Claude and Llama
        models, so this always returns True.
        """
        return True

    def context_window_size(self) -> int:
        """Return the context window from the user's model registry.

        No built-in model table or model-name heuristic is consulted; an
        explicit per-model value is applied by the factory when configured.
        """
        try:
            from encre import resolve_model_info

            info = resolve_model_info(self.model, provider="bedrock")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception:
            pass
        return super().context_window_size()

    async def aclose(self) -> None:
        """Close the Bedrock client if it was initialised.

        The synchronous boto3 client close runs off-thread; any failure is
        logged and suppressed. The cached client reference is cleared either
        way.
        """
        if self._client is not None:
            try:
                import asyncio

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, self._client.close)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        self._client = None

    def supports_thinking(self) -> bool:
        """Return whether the backend supports extended thinking.

        Bedrock exposes extended thinking for Claude Opus and Sonnet models,
        so this always returns True.
        """
        return True

    # ── Multimodal capability surface ────────────────────────────────────
    # Image generation (Stability / Titan Image Generator) and text
    # embeddings (Titan Embeddings, Cohere Embed) run through the
    # ``InvokeModel`` API. Vision input is supported by the Converse API
    # used in :meth:`chat`. TTS and STT are *not* Bedrock features (they
    # live in Amazon Polly / Transcribe) and so return ``False``.

    def supports_image_generation(self) -> bool:
        return True

    def supports_image_edit(self) -> bool:
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_vision_input(self) -> bool:
        return True

    # Converse accepts images and PDF documents inline; audio and video are
    # not accepted by this surface and degrade to a text note.
    multimodal_input_kinds = frozenset({"image", "pdf"})

    async def _invoke_model(self, model_id: str, body: dict[str, Any], content_type: str = "application/json"):
        """Invoke a Bedrock model synchronously (in an executor).

        Sends an ``InvokeModel`` request with the given JSON body and returns
        the parsed JSON response.

        Args:
            model_id: Bedrock model ID to invoke.
            body: Request payload to encode as JSON.
            content_type: MIME type for the request body.

        Returns:
            The parsed JSON response from Bedrock.
        """
        import asyncio

        await self._ensure_client()
        loop = asyncio.get_running_loop()

        def _call():
            return self._client.invoke_model(
                modelId=model_id,
                contentType=content_type,
                accept="application/json",
                body=json.dumps(body).encode("utf-8"),
            )

        response = await loop.run_in_executor(None, _call)
        body_bytes = response.get("body").read()
        return json.loads(body_bytes)

    # ── Image generation via InvokeModel ────────────────────────────────

    async def generate_image(
        self,
        prompt: str,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        _response_format: str = "b64_json",
        _style: str | None = None,
        _user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate an image via Bedrock.

        The image model must be supplied explicitly (or configured as the
        backend model); no built-in model is assumed. Stability models use
        an aspect-ratio body; other models use pixel dimensions and a count
        cap of five.

        Args:
            prompt: Text prompt describing the image to generate.
            model: Bedrock image model ID. Defaults to the backend model.
            n: Number of images to generate (capped at 5 for non-Stability
                models).
            size: Output size as ``"WxH"``.
            quality: Quality level for non-Stability models.
            _response_format: Unused (Bedrock always returns base64 PNG).
            _style: Unused.
            _user: Unused.
            extra_params: Extra request fields merged into the body.

        Returns:
            An :class:`ImageGenerationResponse` with the generated images.
        """
        from encre import ImageGenerationResponse, ImageResult

        width, height = self._parse_size(size)
        model_id = model or self.model
        if not model_id:
            raise ValueError(
                "Bedrock image generation requires an explicit model id"
            )
        body: dict[str, Any] = {
            "prompt": prompt,
            "seed": 0,
            "output_format": "png",
        }
        if extra_params:
            body.update(extra_params)
        # Stability models use an aspect-ratio field; others use width/height.
        if model_id.startswith("stability."):
            body["aspect_ratio"] = self._to_stability_aspect(width, height)
        else:
            body["width"] = width
            body["height"] = height
            body["numberOfImages"] = max(1, min(int(n), 5))
            body["quality"] = quality or "standard"

        payload = await self._invoke_model(model_id, body)
        images: list[ImageResult] = []
        if model_id.startswith("stability."):
            for item in payload.get("images", []) or []:
                if isinstance(item, str):
                    images.append(
                        ImageResult(
                            b64_json=item,
                            mime_type="image/png",
                            model=model_id,
                            provider="bedrock",
                            width=width,
                            height=height,
                        )
                    )
                elif isinstance(item, dict):
                    images.append(
                        ImageResult(
                            b64_json=item.get("b64", ""),
                            mime_type=item.get("mime", "image/png"),
                            model=model_id,
                            provider="bedrock",
                            width=width,
                            height=height,
                        )
                    )
        else:
            for item in payload.get("images", []) or []:
                b64_value = item.get("b64", "") if isinstance(item, dict) else ""
                images.append(
                    ImageResult(
                        b64_json=b64_value,
                        mime_type="image/png",
                        model=model_id,
                        provider="bedrock",
                        width=width,
                        height=height,
                    )
                )
        return ImageGenerationResponse(
            created=0,
            data=images,
            provider="bedrock",
            model=model_id,
        )

    @staticmethod
    def _parse_size(size: str) -> tuple[int, int]:
        """Parse ``"WxH"`` into integer (width, height) dimensions.

        Falls back to ``1024x1024`` when the string does not contain a
        valid ``"WxH"`` pair.

        Args:
            size: A size string such as ``"1024x1024"``.

        Returns:
            A ``(width, height)`` tuple of integers.
        """
        try:
            w, h = size.lower().split("x", 1)
            return int(w), int(h)
        except Exception:
            return 1024, 1024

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

    # ── Embeddings via InvokeModel ───────────────────────────────────────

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
