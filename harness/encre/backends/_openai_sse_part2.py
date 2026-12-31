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


from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.auth import AuthManager
from encre.backends.base import normalize_usage
from encre.backends.connection import ConnectionHealthMonitor, format_connection_error
from encre.backends.retry import DEFAULT_RETRY_CONFIG, RetryConfig, retry_with_backoff
from encre.utils.types import BackendError, BackendEvent, BackendFinish, BackendText, BackendToolCall

from ._openai_sse_common import (
    OPENAI_PROTOCOL_CHAT as OPENAI_PROTOCOL_CHAT,
    OPENAI_PROTOCOL_RESPONSES as OPENAI_PROTOCOL_RESPONSES,
)
from encre.logging_config import get_logger
from ._openai_sse_part1 import (
    _extract_reasoning_text as _extract_reasoning_text,
    project_openai_media as project_openai_media,
    sanitize_openai_messages as sanitize_openai_messages,
)


class _OpenAISSEBackend_Part2:
    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        retry_config: RetryConfig = DEFAULT_RETRY_CONFIG,
        http_timeout: float = 120.0,
        auth_manager: AuthManager | None = None,
        connection_monitor: ConnectionHealthMonitor | None = None,
        fallback_keys: list[str] | None = None,
        reasoning_effort: str = "",
        thinking_enabled: bool = True,
        extra_headers: dict[str, str] | None = None,
        protocol: str = "",
        **_kwargs: Any,
    ) -> None:
        """Initialise the SSE backend.

        Args:
            api_key: API key for authentication.  May be empty for local
                providers.
            base_url: Base URL of the API endpoint.  If empty, the subclass
                should set ``self.api_base_url`` in its own ``__init__``.
            model: Model name to use for completions.
            retry_config: :class:`RetryConfig` for transient error retries.
            http_timeout: HTTP request timeout in seconds.  Default 120s
                (covers long-thinking models like o3 and Claude Opus).
            auth_manager: Pre-configured :class:`AuthManager` for key rotation.
                If not provided but ``fallback_keys`` is given, one is created
                automatically.
            connection_monitor: Pre-configured :class:`ConnectionHealthMonitor`.
                If not provided, a default one is created.
            fallback_keys: Additional API keys for automatic rotation on
                401/403 errors.  Ignored when ``auth_manager`` is given.
            thinking_enabled: Whether to request model thinking/reasoning
                tokens.  Backends that support toggling thinking use this
                to emit ``{"thinking": {"type": "enabled"}}`` (default) or
                ``{"thinking": {"type": "disabled"}}``.
            protocol: Explicit OpenAI wire protocol (``openai-responses`` or
                ``openai-chat``).  Empty selects :attr:`protocol_default`.
            **kwargs: Additional provider-specific parameters.
        """
        self.api_key = api_key
        self.api_base_url = base_url.rstrip("/").removesuffix("/chat/completions")
        # Normalise so the endpoint is always the API root (no trailing path).
        self.model = model
        self.http_timeout = http_timeout
        # OpenAI wire protocol: resolved once here, overridable through
        # ``set_protocol`` (used by ``create_backend`` post-construction and
        # by ``ModelConfig.protocol``).  Unknown values raise instead of
        # silently falling back, so a mistyped protocol cannot degrade.
        self.protocol: str = OPENAI_PROTOCOL_CHAT
        self.set_protocol(protocol or self.protocol_default)
        self.reasoning_effort = reasoning_effort
        self.thinking_enabled = thinking_enabled
        # Runtime observation: True once any response from this provider
        # carried thinking content (``reasoning_content`` / ``reasoning`` /
        # ``thinking`` / ``thought``).  This is the only reliable signal
        # that the server-side thinking mode is active -- model-name
        # heuristics break the moment a user aliases a model, so thinking
        # replay is driven by what the server actually does, never by
        # hardcoded names.
        self._server_thinking_observed = False
        # Custom per-provider HTTP headers (OpenCode's ``options.headers``
        # equivalent).  Merged into every request with user values winning
        # over the built-in defaults (Content-Type / Authorization).
        self.extra_headers: dict[str, str] = dict(extra_headers or {})
        self._client: httpx.AsyncClient | None = None

        # -- Auth management --
        if auth_manager is not None:
            self.auth_manager = auth_manager
        elif fallback_keys:
            self.auth_manager = AuthManager(
                provider=self.api_base_url or "openai",
                api_key=api_key,
                fallback_keys=fallback_keys,
            )
        else:
            self.auth_manager = None

        if self.auth_manager is not None and retry_config.on_auth_required is None:
            from dataclasses import replace
            self.retry_config: RetryConfig = replace(
                retry_config,
                on_auth_required=self.auth_manager.refresh,
            )
        else:
            self.retry_config = retry_config

        # -- Connection health monitor --
        self.connection_monitor = connection_monitor or ConnectionHealthMonitor()

    async def _fetch_model_entries(self) -> list[dict[str, Any]]:
        """Fetch and cache the provider's raw /models entries (5-minute TTL).

        One request path serves both :meth:`list_models` (ids) and
        :meth:`probe_context_window` (metadata), so the endpoint is parsed
        once instead of via parallel fetchers.
        """
        import time

        now = time.time()
        cache_key = f"{self.api_base_url}:{self.api_key[:8] if self.api_key else 'noauth'}"
        if (
            hasattr(self, "_model_entries_cache")
            and hasattr(self, "_model_entries_cache_ts")
            and cache_key == getattr(self, "_model_entries_cache_key", "")
            and now - self._model_entries_cache_ts < 300
        ):
            return self._model_entries_cache  # type: ignore[attr-defined]

        entries: list[dict[str, Any]] = []
        try:
            response = await self._get_client().get(
                f"{self.api_base_url}/models",
                headers=self._build_headers(),
            )
            response.raise_for_status()
            data = response.json()
            raw = data if isinstance(data, list) else (
                data.get("data", []) if isinstance(data, dict) else []
            )
            entries = [item for item in raw if isinstance(item, dict)]
        except Exception:
            entries = []

        self._model_entries_cache = entries
        self._model_entries_cache_ts = now
        self._model_entries_cache_key = cache_key
        return entries

    async def list_models(self) -> list[str]:
        """Return available model IDs from the provider's GET /models endpoint."""
        entries = await self._fetch_model_entries()
        return sorted(str(e.get("id")) for e in entries if e.get("id"))

    async def probe_context_window(self) -> int:
        """Read the model's context window from the provider's /models metadata.

        Uses the shared ``_fetch_model_entries`` path, then falls back to the
        single-model endpoint and finally :meth:`context_window_size`.
        """
        try:
            entries = await self._fetch_model_entries()
            item = next((e for e in entries if e.get("id") == self.model), None)
            value = self._extract_context_window(item)
            if value > 0:
                return value
            from urllib.parse import quote

            detail = await self._get_client().get(
                f"{self.api_base_url}/models/{quote(self.model, safe='')}",
                headers=self._build_headers(),
            )
            if detail.status_code < 400:
                value = self._extract_context_window(detail.json())
                if value > 0:
                    return value
        except Exception:
            get_logger(__name__).debug("context window metadata probe failed", exc_info=True)
        return self.context_window_size()

    def _build_headers(self) -> dict[str, str]:
        """Build HTTP headers for the API request.

        Includes the ``Authorization`` header when ``self.api_key`` is set,
        and always includes ``Content-Type: application/json``.
        When an :class:`AuthManager` is configured, the current active key
        is used (allowing key rotation to take effect).  Custom
        ``extra_headers`` are merged last, so user values override the
        built-in defaults per-header.
        """
        headers: dict[str, str] = {
            "Content-Type": "application/json",
        }
        current_key = (
            self.auth_manager.api_key
            if self.auth_manager is not None
            else self.api_key
        )
        if current_key:
            headers["Authorization"] = f"Bearer {current_key}"
        if self.extra_headers:
            headers.update(self.extra_headers)
        return headers

    def _build_request_data(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
    ) -> dict[str, Any]:
        """Build the JSON request body for the chat completions endpoint.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions.
            tool_choice: Tool selection strategy.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: Whether to request a streaming response.

        Returns:
            A dictionary ready to be serialised as JSON for the API request body.
        """
        # Project Encre history onto the strict OpenAI wire format at this
        # single choke point: strip internal fields, coerce content, rebuild
        # tool_calls, and forward ``reasoning_content`` when thinking is on.
        # Every OpenAI-protocol backend goes through here.
        messages, _keep = sanitize_openai_messages(
            messages, keep_reasoning=self._keep_reasoning_content
        )
        messages = project_openai_media(
            messages,
            allow_audio="audio" in self.multimodal_input_kinds,
            allow_file="pdf" in self.multimodal_input_kinds,
            allow_video="video" in self.multimodal_input_kinds,
        )
        data: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max(max_tokens, 1),
            "stream": stream,
        }
        # Provider "advanced config" sampling overrides win over the loop's
        # internal defaults (some relay servers force-require these fields).
        self._merge_sampling_overrides(data)
        if stream and self._include_stream_usage:
            # Request usage in the final streaming chunk (OpenAI-compatible
            # spec: stream_options.include_usage).  Enabled by default so
            # every OpenAI-chat provider reports token/cache usage; strict
            # endpoints that reject the field are handled by the one-shot
            # fallback in chat(), which latches this flag off.
            data["stream_options"] = {"include_usage": True}
        if tools:
            data["tools"] = tools
            data["tool_choice"] = tool_choice
        # Thinking is enabled by default.  ``_thinking_request_param`` returns
        # the provider-native envelope -- ``{"thinking": {"type": ...}}``,
        # ``{"enable_thinking": ...}``, ``{"reasoning": {...}}``, or
        # ``{"reasoning_effort": ...}`` depending on the declared profile.
        # Returning ``None`` omits the parameter.  See
        # :meth:`_thinking_request_param` for the full matrix.
        thinking_param = self._thinking_request_param()
        if thinking_param:
            data.update(thinking_param)
        return data

    def _thinking_request_param(self) -> dict[str, Any] | None:
        """Return the provider-specific parameter that enables thinking.

        The default is the generic envelope.  Vendors with a different
        shape declare it on their ``ProviderProfile.thinking_mode`` (see
        :class:`~encre.backends.provider_profile.ProfileBackend`), so no
        vendor-specific logic lives in this protocol adapter.

        Anthropic and Google use native thinking protocols and do not pass
        through this method (see :class:`AnthropicBackend._build_thinking_param`
        and :class:`GoogleBackend._build_thinking_config`).

        Return ``None`` to omit the parameter entirely.
        """
        return {
            "thinking": {
                "type": "enabled" if self.thinking_enabled else "disabled",
            }
        }

    @staticmethod
    def _apply_prompt_caching_openai(
        messages: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Split system messages at ``__PROMPT_CACHE_BOUNDARY__`` for prompt caching.

        OpenAI-compatible providers automatically cache the message prefix when it is
        identical across requests.  By splitting a combined system message
        ``[system(static + dynamic)]`` into two system messages
        ``[system(static), system(dynamic)]``, the static prefix becomes a
        stable first message that stays identical every turn, resulting in
        automatic cache hits.  The dynamic content (memory, rules, stage)
        changes per turn in the second system message.

        Args:
            messages: The conversation history to transform.

        Returns:
            A new message list with the system message split at the boundary.
        """
        result: list[dict[str, Any]] = []
        for msg in messages:
            if msg.get("role") != "system":
                result.append(msg)
                continue
            content = msg.get("content", "")
            if not isinstance(content, str):
                result.append(msg)
                continue
            boundary = "__PROMPT_CACHE_BOUNDARY__"
            if boundary not in content:
                result.append(msg)
                continue
            prefix, suffix = content.split(boundary, 1)
            prefix = prefix.strip()
            suffix = suffix.strip()
            if prefix:
                result.append({"role": "system", "content": prefix})
            if suffix:
                result.append({"role": "system", "content": suffix})
        return result

    def _prepare_request_kwargs(self) -> dict[str, Any]:
        """Return additional keyword arguments for the HTTP POST request.

        Subclasses can override this to add provider-specific parameters
        (e.g. ``extra_body`` for a provider's ``thinking`` parameter, or
        custom headers for Anthropic's ``anthropic-version`` header).

        Returns:
            An empty dict by default.  Subclasses should return a dict of
            kwargs to merge into the ``httpx.AsyncClient.post()`` call.
        """
        return {}

    def _extract_extra_stream_events(
        self, delta: dict[str, Any]
    ) -> list[BackendEvent]:
        """Extract reasoning/thinking text from SSE deltas.

        Checks every field name in :data:`_REASONING_FIELD_NAMES`
        (``reasoning_content``, ``reasoning``, ``thinking``, ``thought``,
        ``thoughts``, ``reasoning_text``, ``reasoning_output``) and emits
        a :class:`BackendThinking` event for the first non-empty match.
        Sub-dict shapes (``{"reasoning": {"text": "..."}}``) are also
        handled transparently.
        """
        from encre.utils.types import create_backend_thinking
        reasoning = _extract_reasoning_text(delta)
        if reasoning:
            return [create_backend_thinking(reasoning)]
        return []

    def _extract_extra_non_stream_events(
        self, message: dict[str, Any]
    ) -> list[BackendEvent]:
        """Extract reasoning/thinking text from non-stream responses.

        Same multi-field strategy as the streaming path.
        """
        from encre.utils.types import create_backend_thinking
        reasoning = _extract_reasoning_text(message)
        if reasoning:
            return [create_backend_thinking(reasoning)]
        return []

    def supports_structured_output(self) -> bool:
        """OpenAI-compatible chat/responses endpoints support JSON mode/schema."""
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

        When ``stream=True``, the response is consumed as an SSE stream and
        events are yielded incrementally.  When ``stream=False``, the entire
        response is fetched first, then parsed into the same event types.

        The method is decorated with :func:`retry_with_backoff` for automatic
        retry of transient HTTP errors.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions.
            tool_choice: Tool selection strategy.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: Whether to use SSE streaming.
            enable_caching: If True, applies prompt caching by splitting
                system messages at ``__PROMPT_CACHE_BOUNDARY__`` so the
                static prefix is automatically cached by the provider.

        Yields:
            :class:`BackendText`, :class:`BackendToolCallDelta`,
            :class:`BackendToolCall`, :class:`BackendFinish`.
        """
        if enable_caching:
            try:
                messages = self._apply_prompt_caching_openai(messages)
            except Exception:
                logger = get_logger("encre.backend")
                logger.warning("_apply_prompt_caching_openai failed, using original messages", exc_info=True)

        client = self._get_client()
        headers = self._build_headers()
        if self.protocol == OPENAI_PROTOCOL_RESPONSES:
            # Responses protocol: its request body/stream differ completely
            # from Chat Completions, so it never shares the chat builder.
            # Prompt caching is automatic server-side (no cache-boundary
            # system split is needed).
            responses_data = self._build_responses_request_data(
                messages=messages,
                tools=tools,
                tool_choice=tool_choice,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream,
            )
            if response_format:
                rf_type = str(response_format.get("type") or "")
                if rf_type == "json_schema":
                    js = response_format.get("json_schema") or {}
                    responses_data["text"] = {
                        "format": {
                            "type": "json_schema",
                            "name": js.get("name", "structured_output"),
                            "schema": js.get("schema") or {},
                        }
                    }
                elif rf_type == "json_object":
                    responses_data["text"] = {"format": {"type": "json_object"}}
            if stream:
                async for event in self._responses_stream_response(
                    client, headers, responses_data,
                ):
                    yield event
            else:
                async for event in self._responses_non_stream_response(
                    client, headers, responses_data,
                ):
                    yield event
            return

        data = self._build_request_data(
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
        )
        if response_format:
            data["response_format"] = response_format
        extra_kwargs = self._prepare_request_kwargs()

        # DEBUG: log request body to find 400 cause
        if stream:
            try:
                async for event in self._stream_response(client, headers, data, extra_kwargs):
                    yield event
                return
            except httpx.HTTPStatusError as exc:
                # Most OpenAI-compatible servers accept
                # stream_options.include_usage; a few older relays reject the
                # unknown field.  Retry once without it and latch the flag off
                # for this backend instance so streaming usage/cache stats are
                # collected wherever the provider supports it without breaking
                # strict endpoints.
                if (
                    "stream_options" not in data
                    or exc.response.status_code not in (400, 404, 422)
                ):
                    raise
                error_text = str(exc).lower()
                markers = (
                    "stream_options",
                    "stream options",
                    "include_usage",
                    "include usage",
                    "unknown field",
                    "unknown parameter",
                    "extra_forbidden",
                    "extra inputs",
                    "extra fields",
                    "unexpected keyword",
                    "unrecognized",
                )
                if not any(marker in error_text for marker in markers):
                    raise
                self._include_stream_usage = False
                data.pop("stream_options", None)
                async for event in self._stream_response(client, headers, data, extra_kwargs):
                    yield event
        else:
            async for event in self._non_stream_response(client, headers, data, extra_kwargs):
                yield event

    async def _non_stream_response(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        data: dict[str, Any],
        extra_kwargs: dict[str, Any],
    ) -> AsyncGenerator[BackendEvent]:
        """Send a non-streaming request and parse the single JSON response.

        The response is parsed into the same :class:`BackendEvent` types as
        the streaming path, ensuring the agent loop receives a uniform event
        stream regardless of the streaming setting.

        This method is decorated with :func:`retry_with_backoff` for automatic
        retry of transient HTTP errors.
        """
        @retry_with_backoff(config=self.retry_config)
        async def _do_non_stream() -> AsyncGenerator[BackendEvent]:
            try:
                response = await client.post(
                    f"{self.api_base_url}/chat/completions",
                    headers=headers,
                    json=data,
                    **extra_kwargs,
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

            if "error" in result:
                error_msg = result["error"].get("message", str(result["error"]))
                yield BackendError(error=error_msg)
                return

            choices = result.get("choices", [])
            _non_stream_usage = normalize_usage(result["usage"]) if result.get("usage") else None
            if not choices:
                yield BackendFinish(reason="stop", usage=_non_stream_usage)
                return

            choice = choices[0]
            message = choice.get("message", {})
            finish_reason = choice.get("finish_reason", "stop")

            # Extra events (reasoning_content, etc.)
            # Try message first, then the choice object, then the whole
            # result to cover all three provider shapes.
            _extra_events = self._extract_extra_non_stream_events(message)
            if not _extra_events:
                _extra_events = self._extract_extra_non_stream_events(choice)
            if not _extra_events:
                _extra_events = self._extract_extra_non_stream_events(result)
            if _extra_events:
                # The server is actually thinking -- remember it so
                # follow-up requests replay ``reasoning_content``.
                self._server_thinking_observed = True
            for extra in _extra_events:
                yield extra

            # Text content.
            content = message.get("content", "")
            if content:
                yield BackendText(text=content)

            # Tool calls.
            tool_calls = message.get("tool_calls", [])
            for tc in tool_calls:
                func = tc.get("function", {})
                yield BackendToolCall(
                    id=tc.get("id", ""),
                    name=func.get("name", ""),
                    arguments=func.get("arguments", "{}"),
                )

            yield BackendFinish(reason=finish_reason, usage=_non_stream_usage)

        async for event in _do_non_stream():
            yield event
