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
from dataclasses import dataclass, field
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

from ._base_capabilities import _BaseCapabilitiesMixin as _BaseCapabilitiesMixin

from ._base_services import _BaseServicesMixin as _BaseServicesMixin

format_backend_error.__module__ = 'encre.backends.base'
normalize_usage.__module__ = 'encre.backends.base'

#: Protocol identifiers stored on provider-native compaction checkpoints.
NATIVE_COMPACTION_PROTOCOL_ANTHROPIC = "anthropic-messages"
NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES = "openai-responses"


@dataclass(frozen=True)
class NativeCompaction:
    """Opaque payload returned by a provider's server-side compaction API.

    Native compaction replaces old conversation state with provider-issued
    material that must be replayed verbatim on later requests:

    * Anthropic on-demand compaction returns one signed ``compaction`` block
      (``block``) that must sit first in the next request's ``messages``.
    * OpenAI Responses compaction returns encrypted checkpoint output items
      (``output_items``) that must be appended to the next request's
      ``input``.

    ``summary`` carries human-readable text when the provider supplies one
    (Anthropic); it is used as a degraded fallback if the active provider
    cannot replay the checkpoint.  ``protocol`` and ``scope`` pin replay to
    the provider/API that issued it.
    """

    summary: str
    protocol: str
    scope: str
    block: dict[str, Any] | None = None
    output_items: tuple[dict[str, Any], ...] = ()
    response_id: str = ""
    usage: dict[str, Any] | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def is_valid(self) -> bool:
        """Return True when the result contains replayable provider state."""
        return bool(self.block) or bool(self.output_items)

    def to_record(self) -> dict[str, Any]:
        """Serialise to the plain dict persisted on the checkpoint message."""
        record: dict[str, Any] = {
            "protocol": self.protocol,
            "scope": self.scope,
        }
        if self.summary:
            record["summary"] = self.summary
        if self.block:
            record["block"] = dict(self.block)
        if self.output_items:
            record["output_items"] = [dict(item) for item in self.output_items]
        if self.response_id:
            record["response_id"] = self.response_id
        if self.usage:
            record["usage"] = dict(self.usage)
        if self.meta:
            record["meta"] = dict(self.meta)
        return record


def find_native_compaction(
    message: Any,
    *,
    protocol: str,
    scope: str,
) -> dict[str, Any] | None:
    """Return the replay record on *message* when it belongs to this backend.

    Returns ``None`` for ordinary messages, foreign-protocol checkpoints, and
    checkpoints issued by another provider/endpoint scope.  Callers then fall
    back to the message's textual content instead of sending opaque material
    the active API would reject.
    """
    if not isinstance(message, dict) or not scope:
        return None
    record = message.get("native_compaction")
    if not isinstance(record, dict):
        return None
    if record.get("protocol") != protocol:
        return None
    if str(record.get("scope") or "") != scope:
        return None
    return record


class BaseBackend(_BaseCapabilitiesMixin, _BaseServicesMixin, ABC):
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

    def supports_native_compaction(self) -> bool:
        """Return True when the provider exposes a server-side compaction API."""
        return False

    def native_compaction_scope(self) -> str:
        """Return the provider/API affinity key for native compaction replay.

        Checkpoints are only replayed when a backend resolves to the same
        scope, so a session switched to another provider or endpoint falls
        back to the checkpoint's readable summary (or a truthful note) rather
        than sending material the new API cannot decode.
        """
        profile = getattr(self, "profile", None)
        provider_name = getattr(profile, "name", "") if profile is not None else ""
        if not provider_name:
            provider_fn = getattr(self, "provider_name", None)
            provider_name = provider_fn() if callable(provider_fn) else type(self).__name__
        protocol = str(getattr(self, "protocol", "") or "")
        base_url = str(
            getattr(self, "api_base_url", "") or getattr(self, "base_url", "") or ""
        ).rstrip("/")
        return f"{protocol}|{provider_name}|{base_url}"

    async def native_compact(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
    ) -> NativeCompaction | None:
        """Compact *messages* server-side into a replayable checkpoint.

        Providers that implement this seam return a :class:`NativeCompaction`
        whose opaque state is replayed on subsequent requests.  Returning
        ``None`` lets the caller fall back to the canonical local summary
        path; the base implementation advertises no native capability.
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
