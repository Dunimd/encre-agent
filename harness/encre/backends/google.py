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
Google backend -- Generative Language API (Gemini protocol).

This module implements the Gemini wire protocol only.  It carries no model
catalog, default model, pricing table, or model-name heuristics: the model
is always supplied by the caller's configuration.

Protocol capabilities:
- Tool/function calling (via Google's functionCall/functionResponse protocol)
- Thinking/reasoning tokens
- Multimodal inputs (text, images, video, audio)
- Google Search grounding (optional, via ``enable_grounding``)
- Streaming and non-streaming responses

This backend implements Google's Generative Language API directly (not
OpenAI-compatible), using the ``streamGenerateContent`` and
``generateContent`` endpoints.  The protocol uses a different message format
than OpenAI: roles are ``user``/``model``/``function``, and tool calls use
``functionCall``/``functionResponse`` blocks instead of OpenAI's
``tool_calls`` array.

Retry logic via :func:`retry_with_backoff` handles transient HTTP errors
(429, 502, 503, 504) and network timeouts for both streaming and non-streaming
requests.
"""

import base64
import json
from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.base import BaseBackend, normalize_usage
from encre.backends.multimodal import (
    extract_image_source,
    extract_image_url,
    extract_media_source,
)
from encre.backends.retry import (
    RetryConfig,
    _get_retry_after,
    retry_with_backoff,
)
from encre.backends.stream_adapter import SSEStreamAdapter  # noqa: E402
from encre.utils.tokens import estimate_tokens
from encre.utils.types import (
    BackendEvent,
    create_backend_error,
    create_backend_finish,
    create_backend_text,
    create_backend_thinking,
    create_backend_tool_call,
    create_backend_tool_call_delta,
)

from ._google_common import logger as logger

from ._google_part1 import _GoogleBackend_Part1 as _GoogleBackend_Part1

from ._google_part2 import _GoogleBackend_Part2 as _GoogleBackend_Part2

from ._google_part3 import _GoogleBackend_Part3 as _GoogleBackend_Part3

class GoogleBackend(_GoogleBackend_Part1, _GoogleBackend_Part2, _GoogleBackend_Part3, BaseBackend):
    """Google backend for the 2026 Gemini model lineup.

    Supports Gemini 2.5 Pro (default) and Gemini 2.5 Flash via Google's
    Generative Language API at ``https://generativelanguage.googleapis.com/v1beta``.

    This backend handles the full protocol conversion between OpenAI's message
    format and Google's format, including:
    - Role mapping: ``user`` -> ``user``, ``assistant`` -> ``model``,
      ``tool`` -> ``function``, ``system`` -> ``systemInstruction``
    - Tool conversion: OpenAI ``function`` tools -> Google ``functionDeclaration``
    - Content block conversion: text, image_url, and image_data blocks
    - Tool call buffering for streaming responses
    - Finish reason mapping (STOP, MAX_TOKENS, SAFETY, etc.)

    Optional Google Search grounding can be enabled via the ``enable_grounding``
    parameter, which adds a ``googleSearch`` tool to the request.
    """

    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    multimodal_input_kinds = frozenset({"image", "pdf", "audio", "video"})


_REEXPORTED_IMPORTS = (
    Any,
    AsyncGenerator,
    BackendEvent,
    BaseBackend,
    RetryConfig,
    SSEStreamAdapter,
    _get_retry_after,
    base64,
    create_backend_error,
    create_backend_finish,
    create_backend_text,
    create_backend_thinking,
    create_backend_tool_call,
    create_backend_tool_call_delta,
    estimate_tokens,
    extract_image_source,
    extract_image_url,
    extract_media_source,
    httpx,
    json,
    normalize_usage,
    retry_with_backoff,
)
