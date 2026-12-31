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
import re
from typing import Any
import httpx
from encre.backends.auth import AuthManager
from encre.backends.base import normalize_usage
from encre.backends.connection import ConnectionHealthMonitor, format_connection_error
from encre.backends.retry import DEFAULT_RETRY_CONFIG, RetryConfig, retry_with_backoff
from encre.backends.stream_adapter import SSEStreamAdapter
from encre.utils.tokens import estimate_tokens
from encre.utils.types import BackendEvent, create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta
from typing import TYPE_CHECKING

from ._anthropic_common import logger as logger

if TYPE_CHECKING:
    from .anthropic import _parse_anthropic_batch as _parse_anthropic_batch


class _AnthropicBackend_Part1:
    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        thinking_budget_tokens: int = 16000,
        thinking_mode: str = "enabled",
        thinking_effort: str = "",
        auth_manager: AuthManager | None = None,
        connection_monitor: ConnectionHealthMonitor | None = None,
        fallback_keys: list[str] | None = None,
        extra_headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialise the Anthropic backend.

        Args:
            api_key: Anthropic API key.  Required for authentication via the
                ``x-api-key`` header.
            base_url: API root.  Defaults to ``https://api.anthropic.com/v1``;
                a missing version suffix (or a pasted ``/messages`` endpoint)
                is normalised so Anthropic-compatible relays work unchanged.
            model: Model name supplied by the caller.  Empty by default; no
                built-in model is assumed.
            thinking_budget_tokens: Token budget for extended thinking when
                ``thinking_mode == "enabled"``.  Must be smaller than
                ``max_tokens``.  Default 16,000.  Anthropic's documented
                maximum is 63,999 tokens (``MAX_THINKING_TOKENS``); the
                default 31,999 can be doubled by passing a larger value.
            thinking_mode: One of ``"enabled"`` (default, explicit budget),
                ``"adaptive"`` (the model decides how much to think), or
                ``"disabled"``.  The native API rejects the parameter on
                models that do not support extended thinking, so the caller
                should select a mode that matches the configured model.
            thinking_effort: Optional effort level for ``"adaptive"`` mode.
                One of ``"low"``, ``"medium"``, ``"high"``.  Empty string
                leaves the choice to the model.  Ignored in ``"enabled"``
                and ``"disabled"`` modes.
            auth_manager: Pre-configured :class:`AuthManager` for key rotation.
                If not provided but ``fallback_keys`` is given, one is created
                automatically.
            connection_monitor: Pre-configured :class:`ConnectionHealthMonitor`.
                If not provided, a default one is created.
            fallback_keys: Additional API keys for automatic rotation on
                401/403 errors.  Ignored when ``auth_manager`` is given.
            **kwargs: Additional arguments.  Supports ``retry_config`` for
                custom :class:`RetryConfig`.
        """
        self.api_key = api_key
        resolved_base = (base_url or "").strip().rstrip("/")
        resolved_base = resolved_base.removesuffix("/messages").rstrip("/")
        if not resolved_base:
            resolved_base = "https://api.anthropic.com/v1"
        elif not re.search(r"/v\d+$", resolved_base):
            resolved_base = f"{resolved_base}/v1"
        self.base_url = resolved_base
        self.model = model
        self.thinking_budget_tokens = thinking_budget_tokens
        self.thinking_mode = thinking_mode
        self.thinking_effort = thinking_effort
        self.retry_config: RetryConfig = kwargs.pop("retry_config", DEFAULT_RETRY_CONFIG)

        # -- Auth management --
        if auth_manager is not None:
            self.auth_manager = auth_manager
        elif fallback_keys:
            self.auth_manager = AuthManager(
                provider="anthropic",
                api_key=api_key,
                fallback_keys=fallback_keys,
            )
        else:
            self.auth_manager = None

        if self.auth_manager is not None and self.retry_config.on_auth_required is None:
            from dataclasses import replace

            self.retry_config = replace(
                self.retry_config,
                on_auth_required=self.auth_manager.refresh,
            )

        # -- Connection health monitor --
        self.connection_monitor = connection_monitor or ConnectionHealthMonitor()

        # HTTP client (x-api-key in defaults for non-chat calls; overridden
        # per-request in chat() when auth_manager is active for key rotation).
        # Custom ``extra_headers`` ride as client defaults and are merged last
        # per-request too, so user values win over the built-in ones.
        self.extra_headers: dict[str, str] = dict(extra_headers or {})
        self._client = httpx.AsyncClient(
            base_url=resolved_base,
            headers={
                "x-api-key": self.auth_manager.api_key if self.auth_manager else self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
                **self.extra_headers,
            },
            timeout=httpx.Timeout(300.0, connect=30.0),
        )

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

        Implements Anthropic's Messages API with SSE streaming.  The method
        handles the full event lifecycle: content block start/delta/stop for
        text, thinking, and tool_use blocks, plus message-level deltas for
        finish reasons.

        Args:
            messages: Conversation history in OpenAI message format.  System
                messages are extracted and sent via the ``system`` parameter.
            tools: Optional tool definitions in OpenAI format.  Converted to
                Anthropic's ``tools`` parameter format.
            tool_choice: Tool selection strategy.  ``"auto"``, ``"any"``, or
                ``"none"``.  Mapped to Anthropic's ``tool_choice.type``.
            temperature: Sampling temperature (0.0 = deterministic).
            max_tokens: Maximum tokens to generate.
            stream: If True (default), uses SSE streaming.  If False, uses
                non-streaming request.
            enable_caching: If True, injects ``cache_control`` breakpoints
                for prompt caching (90% discount on cache reads).

        Yields:
            :class:`BackendText`, :class:`BackendThinking`,
            :class:`BackendToolCallDelta`, :class:`BackendToolCall`,
            :class:`BackendFinish`, or :class:`BackendError`.
        """
        if enable_caching:
            # Annotate system + last user message with cache breakpoints.
            messages = self._apply_prompt_caching(messages)

        # Cached microcompact: if the loop queued cache_edits deletions, splice
        # the cache_edits content block into the outgoing messages AT THE API
        # LAYER (the local messages stay unchanged so the cache prefix is
        # preserved).  Mirrors Claude Code's addCacheBreakpoints
        # (services/api/claude.ts:3107-3162).  cache_edits is an Anthropic
        # first-party capability; it is a no-op on non-Anthropic backends.
        _cache_edits_beta: bool = False
        if cache_edits_state is not None and enable_caching:
            try:
                from encre.backends.cache_edits import (
                    CACHE_EDITING_BETA_HEADER,
                    attach_cache_edits,
                    consume_pending,
                    get_pinned,
                )

                _pending = consume_pending(cache_edits_state)
                _pinned = get_pinned(cache_edits_state)
                if _pending is not None or _pinned:
                    messages = attach_cache_edits(messages, _pending, _pinned)
                    _cache_edits_beta = True
            except Exception:
                logger.debug("attach failed", exc_info=True)

        # Extract system messages: the Messages API requires them in the
        # ``system`` parameter, not inside ``messages`` (which would 400).
        # Multiple system messages are merged; text blocks keep their
        # ``cache_control`` annotations so prompt caching still applies.
        system_blocks: list[dict[str, Any]] = []
        non_system_messages: list[dict[str, Any]] = []
        for msg in messages:
            if msg.get("role") != "system":
                non_system_messages.append(msg)
                continue
            content = msg.get("content", "")
            if isinstance(content, str):
                if content:
                    system_blocks.append({"type": "text", "text": content})
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        system_blocks.append(dict(block))

        # Assemble the Anthropic Messages API request body.  The harness
        # history is OpenAI-format (tool_calls / role:"tool"), so it must be
        # projected into native blocks before it can be sent.
        body: dict[str, Any] = {
            "model": self.model,
            "messages": self._normalize_media_blocks(
                self._project_messages(non_system_messages)
            ),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": stream,
        }
        # Provider "advanced config" sampling overrides (top_k / top_p are
        # native Anthropic Messages API fields).
        self._merge_sampling_overrides(body)
        if system_blocks:
            if any("cache_control" in block for block in system_blocks):
                body["system"] = system_blocks
            else:
                merged_system = "\n\n".join(
                    block.get("text", "") for block in system_blocks
                )
                if merged_system:
                    body["system"] = merged_system
        if tools:
            body["tools"] = tools

        if tool_choice == "auto":
            body["tool_choice"] = {"type": "auto"}
        elif tool_choice == "any":
            body["tool_choice"] = {"type": "any"}
        elif tool_choice == "none":
            body["tool_choice"] = {"type": "none"}

        thinking_param = self._build_thinking_param(max_tokens)
        if thinking_param is not None:
            # Enable extended thinking when the model/config supports it.
            body["thinking"] = thinking_param

        try:

            async def _make_request() -> httpx.Response:
                # Build per-request headers so the active (possibly rotated)
                # API key from the auth manager is always used.
                _req_headers: dict[str, str] = {}
                if self.auth_manager is not None:
                    _req_headers["x-api-key"] = self.auth_manager.api_key
                elif self.api_key:
                    _req_headers["x-api-key"] = self.api_key
                # cache_edits requires the context-management beta header
                # (latched on once enabled, matching Claude Code's
                # cache-editing header latch).  Only sent when we actually
                # attached a cache_edits block this request.
                if _cache_edits_beta:
                    _req_headers["anthropic-beta"] = CACHE_EDITING_BETA_HEADER
                if self.extra_headers:
                    _req_headers.update(self.extra_headers)

                _url = str(self._client.base_url)
                try:
                    resp = await self._client.send(
                        self._client.build_request(
                            "POST",
                            "/messages",
                            json=body,
                            headers=_req_headers,
                        ),
                        stream=True,
                    )
                    if self.connection_monitor:
                        self.connection_monitor.record_success(_url)
                    if self.auth_manager and resp.status_code not in (401, 403):
                        self.auth_manager.record_auth_success()
                    return resp
                except Exception as exc:
                    if self.connection_monitor:
                        self.connection_monitor.record_failure(
                            _url,
                            format_connection_error(exc),
                        )
                    raise

            _retry_decorator = retry_with_backoff(config=self.retry_config)
            _retried_request = _retry_decorator(_make_request)
            resp = await _retried_request()

            async with resp:
                if resp.status_code != 200:
                    if self.auth_manager and resp.status_code in (401, 403):
                        self.auth_manager.record_auth_failure()
                    error_body = await resp.aread()
                    error_text = error_body.decode(errors="replace")
                    msg = f"Anthropic API error {resp.status_code}: {error_text}"
                    logger.error(msg)
                    yield create_backend_error(msg)
                    return

                current_tool_use: dict[str, Any] | None = None
                current_tool_index: int = 0
                finish_reason: str = "stop"
                _input_tokens: int = 0
                _output_tokens: int = 0
                _cache_deleted: int = 0
                _cache_read: int = 0
                _cache_creation: int = 0

                def _map_frame(event_type: str, data: dict[str, Any]) -> list[BackendEvent]:
                    """Map one Anthropic SSE frame (event type + JSON data)."""
                    nonlocal current_tool_use, current_tool_index, finish_reason
                    nonlocal _input_tokens, _output_tokens, _cache_deleted
                    nonlocal _cache_read, _cache_creation
                    events: list[BackendEvent] = []

                    if event_type == "message_start":
                        msg = data.get("message", {})
                        msg_usage = msg.get("usage", {})
                        _input_tokens = msg_usage.get("input_tokens", 0)
                        # Anthropic reports prompt-cache hits separately:
                        # cache_read_input_tokens = tokens served from cache,
                        # cache_creation_input_tokens = tokens written to
                        # cache this request (billed at a write premium).
                        _cache_read = msg_usage.get("cache_read_input_tokens", 0) or 0
                        _cache_creation = msg_usage.get("cache_creation_input_tokens", 0) or 0
                        if not _cache_creation:
                            creation = msg_usage.get("cache_creation")
                            if isinstance(creation, dict):
                                _cache_creation = int(
                                    creation.get("cache_creation_input_tokens", 0) or 0
                                ) or (
                                    int(creation.get("ephemeral_5m_input_tokens", 0) or 0)
                                    + int(creation.get("ephemeral_1h_input_tokens", 0) or 0)
                                )
                        # Mark every registered tool_result as "sent to API" so
                        # the next turn's deletion candidates are eligible.
                        # This is safe to do here because message_start fires
                        # exactly once per request, after the API accepted it.
                        if cache_edits_state is not None:
                            try:
                                from encre.backends.cache_edits import mark_sent_to_api

                                mark_sent_to_api(cache_edits_state)
                            except Exception:
                                logger.debug("exception suppressed", exc_info=True)
                    elif event_type == "content_block_start":
                        # A new content block begins (text, thinking, tool_use).
                        block = data.get("content_block", {})
                        if block.get("type") == "text":
                            text = block.get("text", "")
                            if text:
                                events.append(create_backend_text(text))
                        elif block.get("type") == "thinking":
                            thinking_text = block.get("thinking", "")
                            if thinking_text:
                                events.append(create_backend_thinking(thinking_text))
                        elif block.get("type") == "redacted_thinking":
                            events.append(create_backend_thinking("[Thinking redacted]"))
                        elif block.get("type") == "tool_use":
                            current_tool_use = {
                                "id": block.get("id", ""),
                                "name": block.get("name", ""),
                                "arguments": "",
                            }
                            current_tool_index = data.get("index", 0)
                            events.append(
                                create_backend_tool_call_delta(
                                    current_tool_index, "name", block.get("name", "")
                                )
                            )

                    elif event_type == "content_block_delta":
                        # Incremental update to the current block.
                        delta = data.get("delta", {})
                        if delta.get("type") == "text_delta":
                            text = delta.get("text", "")
                            if text:
                                events.append(create_backend_text(text))
                        elif delta.get("type") == "thinking_delta":
                            thinking_text = delta.get("thinking", "")
                            if thinking_text:
                                events.append(create_backend_thinking(thinking_text))
                        elif delta.get("type") == "signature_delta":
                            sig = delta.get("signature", "")
                            if sig:
                                events.append(
                                    create_backend_thinking("", signature_delta=sig)
                                )
                        elif delta.get("type") == "input_json_delta":
                            partial = delta.get("partial_json", "")
                            if current_tool_use is not None:
                                current_tool_use["arguments"] += partial
                            events.append(
                                create_backend_tool_call_delta(
                                    data.get("index", 0), "arguments", partial
                                )
                            )

                    elif event_type == "content_block_stop":
                        # Block finished; flush any pending tool call.
                        if current_tool_use is not None:
                            events.append(
                                create_backend_tool_call(
                                    id=current_tool_use["id"],
                                    name=current_tool_use["name"],
                                    arguments=current_tool_use["arguments"],
                                )
                            )
                            current_tool_use = None

                    elif event_type == "message_delta":
                        # Message-level update carrying the stop reason and usage.
                        delta = data.get("delta", {})
                        stop_reason = delta.get("stop_reason", "")
                        # Map Anthropic stop reasons to our finish reasons.
                        if stop_reason == "end_turn":
                            finish_reason = "stop"
                        elif stop_reason == "tool_use":
                            finish_reason = "tool_calls"
                        elif stop_reason == "max_tokens":
                            finish_reason = "max_tokens"
                        else:
                            finish_reason = stop_reason or "stop"
                        msg_usage = data.get("usage", {})
                        if msg_usage.get("input_tokens"):
                            _input_tokens = int(msg_usage["input_tokens"] or 0)
                        _output_tokens = msg_usage.get("output_tokens", _output_tokens)
                        if msg_usage.get("cache_read_input_tokens"):
                            _cache_read = max(
                                _cache_read,
                                int(msg_usage["cache_read_input_tokens"] or 0),
                            )
                        if msg_usage.get("cache_creation_input_tokens"):
                            _cache_creation = max(
                                _cache_creation,
                                int(msg_usage["cache_creation_input_tokens"] or 0),
                            )
                        _cache_deleted = msg_usage.get("cache_deleted_input_tokens", 0)

                    elif event_type == "error":
                        # In-band error frames do not end the stream: surface
                        # the error and keep consuming until it ends.
                        error_data = data.get("error", {})
                        err_msg = error_data.get("message", str(data))
                        logger.error('Anthropic stream error: %s', err_msg)
                        events.append(create_backend_error(err_msg))
                    return events

                def _on_stream_end() -> list[BackendEvent]:
                    """Emit Finish with the usage accumulated across frames."""
                    _usage = None
                    if _input_tokens or _output_tokens or _cache_read or _cache_creation:
                        _raw_usage: dict[str, Any] = {
                            "input_tokens": _input_tokens,
                            "output_tokens": _output_tokens,
                        }
                        if _cache_read:
                            _raw_usage["cache_read_input_tokens"] = _cache_read
                        if _cache_creation:
                            _raw_usage["cache_creation_input_tokens"] = _cache_creation
                        if _cache_deleted:
                            _raw_usage["cache_deleted_input_tokens"] = _cache_deleted
                        # Anthropic's ``input_tokens`` excludes the cache
                        # figures; tell the normalizer so
                        # ``input_tokens_total`` covers the whole prompt.
                        _usage = normalize_usage(_raw_usage, input_excludes_cache=True)
                    return [create_backend_finish(finish_reason, usage=_usage)]

                # Consume via the shared SSE driver: the paired "event:"/
                # "data:" line protocol, strict JSON, no [DONE] sentinel, and
                # the response lifecycle live in the adapter; the frame
                # mapping above stays provider-specific.
                adapter = SSEStreamAdapter(
                    resp,
                    _map_frame,
                    _on_stream_end,
                    paired_events=True,
                    strict_json=True,
                    done_sentinel=None,
                )
                async for event in adapter.events():
                    yield event

        except Exception as e:
            logger.error('Anthropic backend request failed: %s', e, extra={'model': self.model})
            yield create_backend_error(str(e))

    def supports_tool_calling(self) -> bool:
        """All Claude models support native tool calling via the tool_use API."""
        return True

    async def native_compact(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 4096,
    ) -> str | None:
        """Summarise *messages* using Anthropic server-side compaction.

        Sends a non-streaming Messages request with the
        ``compact_20260112`` context-management edit and
        ``pause_after_compaction`` so the response carries only the
        server-generated compaction block.  Returns its summary text, or
        ``None`` on any non-200/parse failure (the caller falls back to the
        local summary call).
        """
        if not messages:
            return None
        system_blocks: list[dict[str, Any]] = []
        non_system: list[dict[str, Any]] = []
        for msg in messages:
            if msg.get("role") != "system":
                non_system.append(msg)
                continue
            content = msg.get("content", "")
            if isinstance(content, str):
                if content:
                    system_blocks.append({"type": "text", "text": content})
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        system_blocks.append(dict(block))
        body: dict[str, Any] = {
            "model": self.model,
            "messages": self._normalize_media_blocks(self._project_messages(non_system)),
            "max_tokens": max(1024, int(max_tokens)),
            "stream": False,
            "context_management": {
                "edits": [{
                    "type": "compact_20260112",
                    "trigger": {"type": "input_tokens", "value": 50000},
                    "pause_after_compaction": True,
                }]
            },
        }
        if system_blocks:
            merged = "\n\n".join(b.get("text", "") for b in system_blocks)
            if merged:
                body["system"] = merged
        headers: dict[str, str] = {"anthropic-beta": "compact-2026-01-12"}
        if self.auth_manager is not None:
            headers["x-api-key"] = self.auth_manager.api_key
        elif self.api_key:
            headers["x-api-key"] = self.api_key
        if self.extra_headers:
            headers.update(self.extra_headers)
        try:
            resp = await self._client.post("/messages", json=body, headers=headers)
            if resp.status_code != 200:
                logger.info(
                    "anthropic native compaction unavailable (%s)",
                    resp.status_code,
                )
                return None
            data = resp.json()
        except Exception as exc:
            logger.debug("anthropic native compaction failed: %s", exc)
            return None
        blocks = data.get("content") if isinstance(data, dict) else None
        if not isinstance(blocks, list):
            return None
        parts = [
            str(block.get("content", ""))
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "compaction"
        ]
        summary = "\n\n".join(p.strip() for p in parts if p.strip())
        return summary or None

    def _build_thinking_param(self, max_tokens: int) -> dict[str, Any] | None:
        """Return the Anthropic extended-thinking parameter, or ``None``.

        Anthropic's Messages API supports three extended-thinking modes:

        * ``"adaptive"``: the model decides how much to think.  Returns
          ``{"type": "adaptive"}`` or ``{"type": "adaptive",
          "effort": "low|medium|high"}`` when an effort level is set.
        * ``"enabled"``: explicit token budget.  Returns
          ``{"type": "enabled", "budget_tokens": N}`` where ``N`` is
          clamped to fit under ``max_tokens - 1``.
        * ``"disabled"``: returns ``None`` (omit the parameter).

        No model-name checks are performed: the caller selects a mode that
        matches the configured model.

        Anthropic's documented budget range is 1,024..31,999 tokens,
        with a doubled maximum (63,999) available via the
        ``MAX_THINKING_TOKENS`` beta header.  We clamp to ``max_tokens -
        1024`` to ensure there is always enough room for the final
        answer.
        """
        if self.thinking_mode == "disabled":
            return None
        if self.thinking_mode == "adaptive":
            effort = (self.thinking_effort or "").lower()
            if effort in {"low", "medium", "high"}:
                return {"type": "adaptive", "effort": effort}
            return {"type": "adaptive"}
        # Explicit budget mode (default).
        budget = int(self.thinking_budget_tokens or 16000)
        # Clamp to the documented maximum and leave room for the answer.
        budget = max(1024, min(budget, min(max_tokens - 1024, 63999)))
        return {"type": "enabled", "budget_tokens": budget}

    def context_window_size(self) -> int:
        """Return the context window from the user's model registry.

        No built-in model table or model-name heuristic is consulted.  When
        the registry has no entry the protocol default is used; an explicit
        per-model ``context_window`` is applied by the factory afterwards.
        """
        try:
            from encre.backends.registry import resolve_model_info

            info = resolve_model_info(self.model, provider="anthropic")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception as exc:
            logger.debug("context_window lookup failed for anthropic backend: %s", exc)
        return super().context_window_size()

    async def aclose(self) -> None:
        """Close the HTTP client session."""
        await self._client.aclose()

    def supports_thinking(self) -> bool:
        """Claude Opus and Sonnet support thinking tokens; Haiku does not."""
        return True

    def supports_prompt_caching(self) -> bool:
        """All Claude models support prompt caching at 90% off cache reads."""
        return True

    def count_tokens(self, text: str) -> int:
        """Count tokens through the shared estimator (encre.utils.tokens).

        One implementation serves every backend: native Rust tokenizer
        first, tiktoken fallback, char/4 last.  For exact Anthropic
        counts, use the ``/v1/messages/count_tokens`` endpoint (async).
        """
        if not text:
            return 0
        return estimate_tokens(text, model=self.model)

    def supports_files(self) -> bool:
        return True

    def supports_batch(self) -> bool:
        return True

    def supports_vision_input(self) -> bool:
        return True
