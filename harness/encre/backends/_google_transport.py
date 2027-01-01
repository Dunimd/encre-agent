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


import base64
import json
import re
from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.base import normalize_usage
from encre.backends.multimodal import (
    extract_image_source,
    extract_image_url,
    extract_media_source,
    media_kind_of,
)
from encre.backends.retry import RetryConfig, _get_retry_after, retry_with_backoff
from encre.backends.stream_adapter import SSEStreamAdapter
from encre.utils.types import BackendEvent, create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta

from ._google_common import logger as logger


class _GoogleTransportMixin:
    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        enable_grounding: bool = False,
        enable_thinking: bool = True,
        thinking_budget: int = -1,
        thinking_level: str = "",
        extra_headers: dict[str, str] | None = None,
        **_kwargs: Any,
    ) -> None:
        """Initialise the Google backend.

        Args:
            api_key: Google AI Studio API key.  Required for authentication
                via the ``key`` query parameter.
            base_url: Custom API base URL.  Defaults to
                ``https://generativelanguage.googleapis.com/v1beta``; a
                version-less root is normalised with ``/v1beta`` so
                Gemini-compatible relays work unchanged.
            model: Model name supplied by the caller.  Empty by default; no
                built-in model is assumed.
            extra_headers: User-configured headers merged into every request.
            enable_grounding: If True, enables Google Search grounding for
                real-time information retrieval.
            enable_thinking: If True (default), enables the model's native
                thinking mode.  Gemini 2.5 emits a ``thought`` part in the
                response; Gemini 3.0 emits ``reasoning_text`` blocks.  Both
                are extracted as :class:`BackendThinking` events.
            thinking_budget: Token budget for the thinking phase on
                **Gemini 2.5** models.  ``-1`` (default) lets the model
                decide dynamically; ``0`` disables thinking; any positive
                integer is the explicit budget.  Ignored on Gemini 3.0+.
            thinking_level: Effort level for the thinking phase on
                **Gemini 3.0** models.  One of ``"minimal"``, ``"low"``,
                ``"medium"``, ``"high"``.  Empty string (default) leaves
                the choice to the model.  Ignored on Gemini 2.5.
            **_kwargs: Additional arguments (currently unused).
        """
        self.api_key = api_key
        resolved_base = (base_url or "").strip().rstrip("/")
        if not resolved_base:
            resolved_base = self.DEFAULT_BASE_URL
        elif not re.search(r"/v\d+(?:beta\d*|alpha\d*)?$", resolved_base):
            resolved_base = f"{resolved_base}/v1beta"
        self.base_url = resolved_base
        self.extra_headers: dict[str, str] = dict(extra_headers or {})
        self.model = model
        self.enable_grounding = enable_grounding
        self.enable_thinking = enable_thinking
        self.thinking_budget = thinking_budget
        self.thinking_level = thinking_level
        self._client = httpx.AsyncClient(
            headers=dict(self.extra_headers),
            timeout=httpx.Timeout(300.0, connect=30.0),
        )
        rc = _kwargs.get("retry_config")
        if not isinstance(rc, RetryConfig):
            rc = RetryConfig(
                max_retries=int(_kwargs.get("max_retries", 3)),
                rate_limit_retries=int(_kwargs.get("rate_limit_retries", 3)),
                base_delay=1.0,
                max_delay=60.0,
                retryable_status_codes={429, 502, 503, 504},
            )
        self.retry_config: RetryConfig = rc
        # Reuse the shared retry engine for BOTH streaming and non-streaming:
        # it honours Retry-After headers, 429/5xx classification, retry notices,
        # and spends from the same RequestAttemptBudget / RetryBudget counter
        # as RecoveryEngine (no independent max_retries x rate_limit_retries).
        self._decorated_stream = retry_with_backoff(config=self.retry_config)(
            self._do_stream
        )
        self._decorated_non_stream = retry_with_backoff(config=self.retry_config)(
            self._do_non_stream
        )

    def _convert_messages(
        self,
        messages: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Convert OpenAI-format messages to Google Generative Language format.

        Handles role mapping, content block conversion, and system instruction
        extraction.  Tool call messages from the assistant are converted to
        ``functionCall`` blocks, and tool response messages are converted to
        ``functionResponse`` blocks.

        Args:
            messages: OpenAI-format message list.

        Returns:
            A tuple of (contents, system_instruction) where ``contents`` is the
            converted message list and ``system_instruction`` is the extracted
            system prompt (or None).
        """
        contents: list[dict[str, Any]] = []
        system_texts: list[str] = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                # Collect every system message; multiple system messages are
                # merged so none is silently dropped.
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    text = "\n".join(
                        item.get("text", "")
                        for item in content
                        if isinstance(item, dict) and item.get("type") == "text"
                    )
                else:
                    text = json.dumps(content) if content else ""
                if text:
                    system_texts.append(text)
                continue

            parts: list[dict[str, Any]] = []

            if isinstance(content, str):
                parts.append({"text": content})
            elif isinstance(content, list):
                for item in content:
                    if item.get("type") == "text":
                        parts.append({"text": item.get("text", "")})
                    elif item.get("type") == "media":
                        # Gemini accepts PDF, audio and video inline, but only
                        # for the kinds the active model declared; anything
                        # else degrades to a text note like every other wire.
                        media = extract_media_source(item)
                        if media is not None:
                            media_type, payload = media
                            kind = media_kind_of(media_type)
                            allowed = getattr(self, "multimodal_input_kinds", None)
                            if (
                                isinstance(allowed, (set, frozenset, tuple, list))
                                and kind is not None
                                and kind not in allowed
                            ):
                                name = str(item.get("name") or "attachment")
                                parts.append({
                                    "text": (
                                        f"[Attached {name} ({media_type}) omitted: "
                                        f"the active model does not accept {kind} input.]"
                                    ),
                                })
                                continue
                            parts.append(
                                {
                                    "inline_data": {
                                        "mime_type": media_type,
                                        "data": base64.b64encode(payload).decode("ascii"),
                                    },
                                }
                            )
                    elif item.get("type") in ("image_url", "image", "image_data", "input_image"):
                        # Gemini's inline_data.data must be the raw base64
                        # payload, not a ``data:<mime>;base64,`` URL.  The
                        # shared decoder handles every supported block shape
                        # (OpenAI image_url, Anthropic source, flat data).
                        inline = extract_image_source(item)
                        if inline is not None:
                            media_type, payload = inline
                            parts.append(
                                {
                                    "inline_data": {
                                        "mime_type": media_type,
                                        "data": base64.b64encode(payload).decode("ascii"),
                                    },
                                }
                            )
                            continue
                        remote = extract_image_url(item)
                        if remote is not None:
                            parts.append(
                                {
                                    "file_data": {
                                        "mime_type": item.get("mime_type") or "image/jpeg",
                                        "file_uri": remote,
                                    },
                                }
                            )
            elif isinstance(content, dict):
                parts.append({"text": json.dumps(content)})

            if role == "assistant":
                tool_calls = msg.get("tool_calls")
                if tool_calls:
                    for tc in tool_calls:
                        func = tc.get("function", {})
                        func_args = func.get("arguments", "")
                        parts.append(
                            {
                                "functionCall": {
                                    "name": func.get("name", ""),
                                    "args": (json.loads(func_args) if func_args else {}),
                                },
                            }
                        )
                else:
                    mapped_role = "model"
                    contents.append({"role": mapped_role, "parts": parts})
                    continue

            elif role == "tool":
                tool_name = msg.get("name", "")
                resp_content = content if isinstance(content, str) else json.dumps(content)
                mapped_content: list[dict[str, Any]] = [
                    {
                        "functionResponse": {
                            "name": tool_name,
                            "response": {"content": resp_content},
                        }
                    }
                ]
                mapped_role = "function"
                contents.append({"role": mapped_role, "parts": mapped_content})
                continue

            if role == "user":
                mapped_role = "user"
            elif role == "assistant":
                mapped_role = "model"
            else:
                mapped_role = "user"

            contents.append({"role": mapped_role, "parts": parts})

        system_instruction: dict[str, Any] | None = (
            {"parts": [{"text": "\n\n".join(system_texts)}]} if system_texts else None
        )
        return contents, system_instruction

    def _convert_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert OpenAI-format tools to Google function declarations.

        Args:
            tools: OpenAI-format tool list (``[{"type": "function", "function": {...}}]``).

        Returns:
            A list of Google-format tool declarations with ``functionDeclarations``.
        """
        function_declarations: list[dict[str, Any]] = []
        for tool in tools:
            if tool.get("type") == "function":
                func = tool.get("function", {})
                declaration: dict[str, Any] = {
                    "name": func.get("name", ""),
                }
                if func.get("description"):
                    declaration["description"] = func["description"]
                if func.get("parameters"):
                    declaration["parameters"] = func["parameters"]
                function_declarations.append(declaration)
        return [{"functionDeclarations": function_declarations}]

    def _build_thinking_config(self) -> dict[str, Any] | None:
        """Return the Gemini thinking config, or ``None`` when disabled.

        ``thinking_budget`` and ``thinking_level`` are mutually exclusive:
        the API rejects requests that include both.  No model-name check is
        performed -- the caller selects the fields appropriate for the
        configured model:

        * ``thinking_level`` set: emit it and let the model decide effort.
        * ``enable_thinking`` False: emit ``{"thinking_budget": 0}``.
        * otherwise: emit the configured ``thinking_budget`` (``-1`` lets
          the model decide dynamically).
        """
        if self.thinking_level:
            level = self.thinking_level.upper()
            if level in {"MINIMAL", "LOW", "MEDIUM", "HIGH"}:
                return {"thinking_level": level}
        if not self.enable_thinking:
            return {"thinking_budget": 0}
        budget = int(self.thinking_budget)
        if budget < -1:
            budget = -1
        return {"thinking_budget": budget}

    def _build_body(
        self,
        contents: list[dict[str, Any]],
        system_instruction: dict[str, Any] | None,
        tools: list[dict[str, Any]] | None,
        tool_choice: str,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Build the request body for Gemini API calls."""
        generation_config: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        # Provider "advanced config" sampling overrides -- Gemini uses
        # camelCase generationConfig keys.
        self._merge_sampling_overrides(
            generation_config, mapping={"top_p": "topP", "top_k": "topK"},
        )

        if tool_choice == "any":
            generation_config["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
        elif tool_choice == "none":
            generation_config["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
        elif tool_choice == "auto":
            generation_config["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}

        thinking_config = self._build_thinking_config()
        if thinking_config is not None:
            generation_config["thinkingConfig"] = thinking_config

        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }

        if system_instruction:
            body["systemInstruction"] = system_instruction

        if tools:
            body["tools"] = self._convert_tools(tools)

        if self.enable_grounding:
            body["tools"] = [*body.get("tools", []), {"googleSearch": {}}]

        return body

    def supports_structured_output(self) -> bool:
        """Gemini generateContent supports responseMimeType/responseSchema."""
        return True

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
        response_format: dict[str, Any] | None = None,
    ) -> AsyncGenerator[BackendEvent]:
        """Send a chat completion request and stream back events.

        Implements Google's Generative Language API with SSE streaming for
        ``streamGenerateContent`` and non-streaming for ``generateContent``.
        Both paths use exponential backoff retry for transient errors.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions in OpenAI format.
            tool_choice: Tool selection strategy (``"auto"``, ``"any"``, ``"none"``).
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: If True (default), uses SSE streaming.
            enable_caching: Not yet supported by Google's API (ignored).

        Yields:
            :class:`BackendText`, :class:`BackendToolCallDelta`,
            :class:`BackendToolCall`, :class:`BackendFinish`, or
            :class:`BackendError`.
        """
        contents, system_instruction = self._convert_messages(messages)
        body = self._build_body(
            contents,
            system_instruction,
            tools,
            tool_choice,
            temperature,
            max_tokens,
        )
        if response_format:
            from encre.backends.structured import google_response_schema

            gen_cfg = body.setdefault("generationConfig", {})
            gen_cfg["responseMimeType"] = "application/json"
            rf_type = str(response_format.get("type") or "")
            if rf_type == "json_schema":
                js = response_format.get("json_schema") or {}
                gen_cfg["responseSchema"] = google_response_schema(js.get("schema") or {})
            else:
                gen_cfg.pop("responseSchema", None)

        endpoint = f"/models/{self.model}:streamGenerateContent" if stream else f"/models/{self.model}:generateContent"
        url = f"{self.base_url}{endpoint}?key={self.api_key}&alt=sse" if stream else f"{self.base_url}{endpoint}?key={self.api_key}"

        try:
            if stream:
                async for event in self._stream_with_retry(url, body):
                    yield event
            else:
                async for event in self._non_stream_with_retry(url, body):
                    yield event
        except Exception as e:
            status_code = getattr(getattr(e, "response", None), "status_code", None)
            status = int(status_code) if isinstance(status_code, int) else None
            retry_after: float | None = None
            if isinstance(e, httpx.HTTPStatusError):
                retry_after = _get_retry_after(e.response)
            from encre.errors import classify_error_code, get_error_metadata

            code = classify_error_code(str(e), status)
            meta = get_error_metadata(code)
            msg = str(e)
            if status == 429:
                msg = f"Gemini rate limit (HTTP 429): {msg}"
            yield create_backend_error(
                msg,
                code=code.value,
                category=meta.category.value,
                retryable=bool(meta.retryable),
                retry_after=retry_after,
                details={"status_code": status} if status else None,
            )

    async def _stream_with_retry(self, url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]:
        """Stream via the shared ``retry_with_backoff`` engine (unified budget)."""
        async for event in self._decorated_stream(url, body):
            yield event

    async def _non_stream_with_retry(self, url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]:
        """Non-streaming via the shared ``retry_with_backoff`` engine."""
        async for event in self._decorated_non_stream(url, body):
            yield event

    async def _do_stream(self, url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]:
        """Execute a single streaming request to Gemini API."""
        async with self._client.stream("POST", url, json=body) as resp:
            if resp.status_code != 200:
                error_body = await resp.aread()
                error_text = error_body.decode(errors="replace")
                logger.error("Gemini API error %s: %s", resp.status_code, error_text)
                raise httpx.HTTPStatusError(
                    f"Gemini API error {resp.status_code}: {error_text}",
                    request=resp.request,
                    response=resp,
                )

            tool_call_buffers: dict[int, dict[str, Any]] = {}
            current_idx = 0
            finish_reason: str = "stop"
            accumulated_text: dict[int, str] = {}
            _usage_metadata: dict[str, Any] | None = None

            def _map_frame(_event_type: str, chunk: dict[str, Any]) -> list[BackendEvent]:
                """Map one Gemini SSE frame (a GenerateContentResponse)."""
                nonlocal current_idx, finish_reason, _usage_metadata
                events: list[BackendEvent] = []

                candidates = chunk.get("candidates", [])
                if not candidates:
                    if "usageMetadata" in chunk:
                        _usage_metadata = chunk["usageMetadata"]
                    return events

                candidate = candidates[0]
                content = candidate.get("content", {})
                parts = content.get("parts", [])

                for part_idx, part in enumerate(parts):
                    # Gemini thinking content can appear in several shapes:
                    # 2.5: {"thought": "..."}      -- a top-level ``thought`` key
                    # 3.0: {"text": "...", "thought": true}  -- a text part flagged as thought
                    # 3.0: {"thoughtSignature": "..."} + plain text follows in next part
                    # 3.0 alt: {"reasoning_text": "..."}
                    if part.get("thought") is True and isinstance(part.get("text"), str):
                        th = part.get("text", "")
                        if th:
                            events.append(create_backend_thinking(th))
                    elif "thought" in part and isinstance(part.get("thought"), str):
                        th = part.get("thought", "")
                        if th:
                            events.append(create_backend_thinking(th))
                    elif "reasoning_text" in part:
                        th = part.get("reasoning_text", "")
                        if th:
                            events.append(create_backend_thinking(th))
                    elif "text" in part:
                        text = part.get("text", "")
                        if text:
                            # Gemini may resend cumulative text; emit only the
                            # newly-appended suffix as an incremental delta.
                            if part_idx not in accumulated_text:
                                accumulated_text[part_idx] = ""
                            prev = accumulated_text[part_idx]
                            new_part = text[len(prev) :] if text.startswith(prev) else text
                            accumulated_text[part_idx] = text
                            if new_part:
                                events.append(create_backend_text(new_part))
                    elif "functionCall" in part:
                        fc = part["functionCall"]
                        buf_idx = current_idx
                        current_idx += 1
                        name = fc.get("name", "")
                        args = fc.get("args", {})
                        args_str = json.dumps(args) if isinstance(args, dict) else str(args)
                        tool_call_buffers[buf_idx] = {
                            "id": f"call_{buf_idx}",
                            "name": name,
                            "arguments": args_str,
                        }
                        events.append(create_backend_tool_call_delta(buf_idx, "name", name))
                        events.append(
                            create_backend_tool_call_delta(buf_idx, "arguments", args_str)
                        )

                finish = candidate.get("finishReason")
                if finish:
                    finish_reason = self._map_finish_reason(finish)

                if "usageMetadata" in chunk:
                    _usage_metadata = chunk["usageMetadata"]
                elif candidate.get("usageMetadata"):
                    _usage_metadata = candidate["usageMetadata"]
                return events

            def _on_stream_end() -> list[BackendEvent]:
                """Flush buffered tool calls and emit the deferred Finish."""
                events: list[BackendEvent] = []
                for idx in sorted(tool_call_buffers.keys()):
                    buf = tool_call_buffers[idx]
                    events.append(
                        create_backend_tool_call(
                            id=buf["id"],
                            name=buf["name"],
                            arguments=buf["arguments"],
                        )
                    )

                _usage = None
                if _usage_metadata:
                    # Gemini implicit caching: cachedContentTokenCount is the
                    # portion of promptTokenCount served from cache.
                    _usage = normalize_usage(
                        {
                            "input_tokens": _usage_metadata.get("promptTokenCount", 0),
                            "output_tokens": _usage_metadata.get(
                                "candidatesTokenCount", 0
                            ),
                            "cachedContentTokenCount": _usage_metadata.get(
                                "cachedContentTokenCount", 0
                            )
                            or 0,
                        }
                    )
                events.append(create_backend_finish(finish_reason, usage=_usage))
                return events

            # Consume via the shared SSE driver: plain "data:" lines with no
            # event pairing, no [DONE] sentinel, tolerant JSON parsing, and
            # the response lifecycle live in the adapter; the Gemini frame
            # mapping above stays provider-specific.
            adapter = SSEStreamAdapter(resp, _map_frame, _on_stream_end, done_sentinel=None)
            async for event in adapter.events():
                yield event

    def supports_tool_calling(self) -> bool:
        """Gemini models support function calling via functionDeclarations."""
        return True

    async def aclose(self) -> None:
        """Close the HTTP client session."""
        await self._client.aclose()
