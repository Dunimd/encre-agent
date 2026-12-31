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
Shared SSE (Server-Sent Events) streaming backend for OpenAI-compatible APIs.

This module provides :class:`OpenAISSEBackend`, a reusable base class that
implements the common SSE streaming protocol shared by every OpenAI-compatible
provider.  Subclasses only need to configure the
API endpoint, authentication, and model name -- the SSE parsing, tool call
buffering, and non-stream fallback are all handled here.

Protocol details
----------------
The OpenAI chat completions SSE protocol emits ``data:`` lines with these
event types:

- ``data: {"choices":[{"delta":{"content":"Hello"}}]}`` -- text delta
- ``data: {"choices":[{"delta":{"tool_calls":[{"function":{"name":"search","arguments":""}}]}}]}`` -- tool call start  # noqa: E501
- ``data: {"choices":[{"delta":{"tool_calls":[{"function":{"arguments":"{\"q\":"}}]}}]}`` -- tool call argument delta  # noqa: E501
- ``data: {"choices":[{"delta":{}}]}`` -- empty delta (signals end of a choice)
- ``data: [DONE]`` -- stream complete
- ``data: {"error":{...}}`` -- error event

Tool call buffering
-------------------
Tool call arguments arrive as a sequence of string deltas that must be
concatenated and parsed as JSON.  The backend buffers these deltas in a
per-request buffer, keyed by tool call index, and emits a complete
:class:`BackendToolCall` only when the stream finishes or the choice ends.

Non-stream fallback
-------------------
When ``stream=False``, the backend sends a non-streaming request and parses
the single JSON response body into the same :class:`BackendEvent` types,
ensuring the agent loop always receives a uniform event stream regardless
of the streaming setting.
"""

import json
import time
from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.auth import AuthManager
from encre.backends.base import BaseBackend, normalize_usage
from encre.backends.connection import (
    ConnectionHealthMonitor,
    format_connection_error,
)
from encre.backends.multimodal import MultimodalMixin
from encre.backends.retry import DEFAULT_RETRY_CONFIG, RetryConfig, retry_with_backoff
from encre.backends.stream_adapter import SSEStreamAdapter, StopStream  # noqa: E402
from encre.utils.types import (
    BackendError,
    BackendEvent,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
    BackendToolCallDelta,
)

from ._openai_sse_common import (
    OPENAI_PROTOCOL_CHAT as OPENAI_PROTOCOL_CHAT,
    OPENAI_PROTOCOL_RESPONSES as OPENAI_PROTOCOL_RESPONSES,
    _OPENAI_MSG_FIELDS as _OPENAI_MSG_FIELDS,
    _OPENAI_PROTOCOLS as _OPENAI_PROTOCOLS,
    _OPENAI_TOOL_CALL_FIELDS as _OPENAI_TOOL_CALL_FIELDS,
    _REASONING_FIELD_NAMES as _REASONING_FIELD_NAMES,
)

from ._openai_sse_part1 import (
    _OpenAISSEBackend_Part1 as _OpenAISSEBackend_Part1,
    _coerce_openai_content as _coerce_openai_content,
    _extract_reasoning_text as _extract_reasoning_text,
    _responses_content_parts as _responses_content_parts,
    project_openai_media as project_openai_media,
    responses_input_items as responses_input_items,
    responses_tool_choice as responses_tool_choice,
    responses_tools as responses_tools,
    sanitize_openai_messages as sanitize_openai_messages,
)

from ._openai_sse_part2 import _OpenAISSEBackend_Part2 as _OpenAISSEBackend_Part2

from ._openai_sse_part3 import _OpenAISSEBackend_Part3 as _OpenAISSEBackend_Part3

_extract_reasoning_text.__module__ = 'encre.backends.openai_sse'
_coerce_openai_content.__module__ = 'encre.backends.openai_sse'
project_openai_media.__module__ = 'encre.backends.openai_sse'
sanitize_openai_messages.__module__ = 'encre.backends.openai_sse'
responses_tools.__module__ = 'encre.backends.openai_sse'
responses_tool_choice.__module__ = 'encre.backends.openai_sse'
_responses_content_parts.__module__ = 'encre.backends.openai_sse'
responses_input_items.__module__ = 'encre.backends.openai_sse'

class OpenAISSEBackend(
    _OpenAISSEBackend_Part1,
    _OpenAISSEBackend_Part2,
    _OpenAISSEBackend_Part3,
    MultimodalMixin,
    BaseBackend,
):
    """Base backend for OpenAI-protocol SSE streaming.

    Handles the common SSE parsing, tool call buffering, and non-stream
    fallback logic shared by OpenAI-compatible providers.  Subclasses set :attr:`api_base_url`, :attr:`api_key`, and
    :attr:`model` in their ``__init__``, then call :meth:`chat` to stream
    responses.

    Multimodal capabilities (image generation, audio TTS/STT/translation,
    embeddings, moderation, files, batch, fine-tuning, Realtime, the
    Responses API) are provided by :class:`MultimodalMixin`.

    The backend uses :class:`httpx.AsyncClient` for HTTP communication and
    :func:`retry_with_backoff` for automatic retry of transient errors.

    Subclass responsibilities:
        - Set ``self.api_base_url``, ``self.api_key``, ``self.model``.
        - Override :meth:`context_window_size` if the model has a non-default
          context window.
        - Optionally override :meth:`_prepare_request_kwargs` to add
          provider-specific request parameters.
        - Declare the wire protocol the endpoint speaks through
          ``protocol_default`` (``openai-chat`` for compatibility backends,
          ``openai-responses`` for endpoints that implement the Responses
          API).  ``ModelConfig.protocol`` can override it explicitly.
    """

    protocol_default: str = OPENAI_PROTOCOL_CHAT

    _include_stream_usage: bool = True


_REEXPORTED_IMPORTS = (
    Any,
    AsyncGenerator,
    AuthManager,
    BackendError,
    BackendEvent,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
    BackendToolCallDelta,
    BaseBackend,
    ConnectionHealthMonitor,
    DEFAULT_RETRY_CONFIG,
    RetryConfig,
    SSEStreamAdapter,
    StopStream,
    format_connection_error,
    httpx,
    json,
    normalize_usage,
    retry_with_backoff,
    time,
)
