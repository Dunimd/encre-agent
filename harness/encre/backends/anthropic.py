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
Anthropic backend -- Claude Opus 4.6/4.7, Sonnet 4.5/4.6, Haiku 4.5 (2026 lineup).

As of May 2026, Anthropic's Claude model lineup includes:

- **Claude Opus 4.6 / 4.7**: Anthropic's most capable models, excelling at
  complex reasoning, code generation, and nuanced analysis. 200K context
  window (1M in beta). Pricing: $5/$25 per 1M tokens (input/output).
  Supports thinking mode and prompt caching (90% off cache reads).

- **Claude Sonnet 4.5 / 4.6**: The balanced workhorse -- strong reasoning at
  lower cost. 200K context (1M in beta for Sonnet 4.6). Pricing: $3/$15 per
  1M tokens. Sonnet 4.6 is currently in beta with extended context support.

- **Claude Haiku 4.5**: The fastest and most cost-effective Claude model.
  200K context. Pricing: $1/$5 per 1M tokens. Ideal for high-throughput,
  latency-sensitive applications.

All Claude models support:
- Tool/function calling (native tool_use API)
- Image inputs (vision)
- Thinking/reasoning tokens (except Haiku)
- Prompt caching (90% discount on cache reads)
- Extended output (8192 tokens default)

This backend implements Anthropic's native Messages API directly (not
OpenAI-compatible), using the ``/v1/messages`` endpoint with SSE streaming.
The protocol differs significantly from OpenAI: it uses named events
(``content_block_start``, ``content_block_delta``, etc.) instead of
OpenAI's ``choices[0].delta`` structure.
"""

import base64
import json
from collections.abc import AsyncGenerator
from typing import Any
import httpx
from encre.backends.auth import AuthManager
from encre.backends.base import BaseBackend, normalize_usage
from encre.backends.connection import (
    ConnectionHealthMonitor,
    format_connection_error,
)
from encre.backends.multimodal import (
    extract_image_source,
    extract_image_url,
    extract_media_source,
)
from encre.backends.retry import (
    DEFAULT_RETRY_CONFIG,
    RetryConfig,
    retry_with_backoff,
)
from encre.backends.stream_adapter import SSEStreamAdapter  # noqa: E402
from encre.logging_config import get_logger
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

from ._anthropic_common import logger as logger

from ._anthropic_part1 import _AnthropicBackend_Part1 as _AnthropicBackend_Part1

from . import _anthropic_part1 as _anthropic_part1

from ._anthropic_part2 import _AnthropicBackend_Part2 as _AnthropicBackend_Part2

from . import _anthropic_part2 as _anthropic_part2

from ._anthropic_part3 import _parse_anthropic_batch as _parse_anthropic_batch

_parse_anthropic_batch.__module__ = 'encre.backends.anthropic'

class AnthropicBackend(_AnthropicBackend_Part1, _AnthropicBackend_Part2, BaseBackend):
    """Anthropic backend implementing the native Messages API.

    The backend is model-agnostic: ``model`` defaults to an empty string and
    is always supplied by the caller's configuration.  No model catalog or
    model-name heuristics are embedded here.

    This backend implements the Anthropic SSE protocol directly, handling:
    - ``content_block_start`` events for text, thinking, and tool_use blocks
    - ``content_block_delta`` events for text deltas, thinking deltas,
      signature deltas, and input_json deltas (tool call arguments)
    - ``content_block_stop`` events to finalise tool calls
    - ``message_delta`` events for finish reasons and usage metadata
    - ``error`` events for API-level errors

    Prompt caching is supported via the ``enable_caching`` parameter, which
    injects ``cache_control`` breakpoints on system messages and the last
    user message.
    """

    multimodal_input_kinds = frozenset({"image", "pdf"})

_anthropic_part1._parse_anthropic_batch = _parse_anthropic_batch
_anthropic_part2._parse_anthropic_batch = _parse_anthropic_batch


_REEXPORTED_IMPORTS = (
    Any,
    AsyncGenerator,
    AuthManager,
    BackendEvent,
    BaseBackend,
    ConnectionHealthMonitor,
    DEFAULT_RETRY_CONFIG,
    RetryConfig,
    SSEStreamAdapter,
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
    format_connection_error,
    get_logger,
    httpx,
    json,
    normalize_usage,
    retry_with_backoff,
)
