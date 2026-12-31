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

__doc__ = """
Abstract base class for all LLM backends.

Defines the :class:`BaseBackend` interface that every provider-specific backend
must implement. The core contract is the :meth:`chat` method, which accepts a
conversation history (OpenAI-format message list) and optional tool definitions,
then yields a stream of :class:`BackendEvent` items.

Lifecycle
---------
1. Instantiate the backend with provider-specific credentials and model name.
2. Call ``chat()`` in an ``async for`` loop to consume the event stream.
3. Call ``aclose()`` when done to release HTTP clients and GPU memory.

BackendEvent types emitted by chat()
-------------------------------------
- :class:`BackendText` -- a text delta (streaming chunk).
- :class:`BackendThinking` -- provider-native reasoning/thinking tokens.
- :class:`BackendToolCallDelta` -- partial tool call name or arguments.
- :class:`BackendToolCall` -- a complete tool call ready for execution.
- :class:`BackendFinish` -- signals the end of the response with a finish reason.
- :class:`BackendError` -- a non-recoverable error that terminated the stream.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from typing import Any
from encre.utils.types import (
    AudioResult,
    BackendEvent,
    BatchListResponse,
    BatchObject,
    BatchRequest,
    EmbeddingResponse,
    FileListResponse,
    FileObject,
    FineTuneEvent,
    FineTuneHyperparameters,
    FineTuneJob,
    FineTuneJobList,
    ImageGenerationResponse,
    ModerationResponse,
    ProviderFileContent,
    RealtimeSession,
    RealtimeSessionConfig,
    ResponseObject,
)

from ._base_common import _USAGE_STANDARD_KEYS as _USAGE_STANDARD_KEYS
from ._base_common import format_backend_error as format_backend_error
from ._base_common import normalize_usage as normalize_usage

from ._base_part1 import _BaseBackend_Part1 as _BaseBackend_Part1

from ._base_part2 import _BaseBackend_Part2 as _BaseBackend_Part2

format_backend_error.__module__ = 'encre.backends.base'
normalize_usage.__module__ = 'encre.backends.base'

class BaseBackend(_BaseBackend_Part1, _BaseBackend_Part2, ABC):
    """Abstract base class for LLM provider backends.

    Every backend in the ``encre.backends`` package extends this class and
    implements the abstract methods below.  The class also provides default
    implementations for optional capabilities (thinking, prompt caching, token
    counting) that subclasses may override when the provider supports them.

    The base package implements the four wire protocols only:

    +---------------------------+-------------------------------------------+
    | Backend                   | Protocol                                  |
    +---------------------------+-------------------------------------------+
    | OpenAIBackend             | OpenAI Responses / Chat Completions       |
    | OpenAICompatibleBackend   | OpenAI Responses / Chat Completions       |
    | AnthropicBackend          | Anthropic Messages                        |
    | GoogleBackend             | Google Gemini                             |
    +---------------------------+-------------------------------------------+

    Vendor differences are declared as ``ProviderProfile`` data registered by
    the host product.  No model list or built-in model is defined here: the
    model always comes from user configuration.
    """

    sampling_overrides: dict[str, Any] = {}

    multimodal_input_kinds: frozenset[str] = frozenset({"image"})

    @abstractmethod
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

        This is the central method of every backend.  It accepts an OpenAI-format
        message list (``[{"role": "user", "content": "..."}, ...]``) and yields
        :class:`BackendEvent` items as the response is produced.

        Args:
            messages: Conversation history in OpenAI message format. Each message
                has ``role`` (``"system"``, ``"user"``, ``"assistant"``, ``"tool"``)
                and ``content`` (string or list of content blocks).
            tools: Optional list of tool definitions in OpenAI function-calling
                format.  When provided, the model may request tool invocations.
            tool_choice: Controls tool selection behaviour.
                ``"auto"`` -- model decides; ``"any"`` -- must use a tool;
                ``"none"`` -- no tool usage; or a specific ``{"type": "function", "function": {"name": "..."}}``.  # noqa: E501
            temperature: Sampling temperature (0.0 = deterministic, 1.0 = creative).
            max_tokens: Maximum number of tokens to generate in the response.
            stream: If True (default), yields text/tool deltas as they arrive.
                If False, yields the complete response as a single burst.
            enable_caching: If True, enables prompt caching optimisations
                (subject to provider support).

        Yields:
            BackendEvent items: :class:`BackendText`, :class:`BackendThinking`,
            :class:`BackendToolCallDelta`, :class:`BackendToolCall`,
            :class:`BackendFinish`, or :class:`BackendError`.
        """
        ...

    async def native_compact(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 4096,
    ) -> str | None:
        """Provider-native compaction summary, when the provider supports it.

        Returns the summary text produced server-side, or ``None`` when the
        provider has no native compaction (callers then fall back to the
        regular model-summarised compaction path).
        """
        return None

    @abstractmethod
    def supports_tool_calling(self) -> bool:
        """Return True if the backend/model supports function/tool calling.

        Backends that return False will have tool definitions stripped before
        the request is sent to the provider.
        """
        ...

    @abstractmethod
    def context_window_size(self) -> int:
        """Return the maximum context window size in tokens.

        This value is used by the agent loop to decide when context compaction
        is needed.  The returned value must reflect the caller's configured
        model limit; the base ships no built-in model table, so implementations
        resolve it from explicit configuration, the user's model registry, or a
        protocol-level fallback -- never from a model-name heuristic.
        """
        ...


_REEXPORTED_IMPORTS = (
    AudioResult,
    BatchListResponse,
    BatchObject,
    BatchRequest,
    EmbeddingResponse,
    FileListResponse,
    FileObject,
    FineTuneEvent,
    FineTuneHyperparameters,
    FineTuneJob,
    FineTuneJobList,
    ImageGenerationResponse,
    ModerationResponse,
    ProviderFileContent,
    RealtimeSession,
    RealtimeSessionConfig,
    ResponseObject,
)
