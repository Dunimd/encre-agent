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
Backends package -- the four wire-protocol LLM adapters.

This package implements exactly four wire protocols:

- **OpenAI Responses / Chat Completions** -- :class:`OpenAIBackend`,
  :class:`OpenAICompatibleBackend`
- **Anthropic Messages** -- :class:`AnthropicBackend`
- **Google Gemini** -- :class:`GoogleBackend`

Vendor-specific behaviour no longer lives here.  It is declared as
:class:`~encre.backends.provider_profile.ProviderProfile` data registered by
the host product, which contributes
:class:`~encre.backends.provider_profile.ProfileAdapter` instances into the
adapter registry at load time.

No built-in models are defined in this package: every backend takes its
model from the caller's configuration.

Shared infrastructure
---------------------
- :class:`OpenAISSEBackend` -- SSE parsing, tool call buffering, and
  non-stream fallback for the OpenAI protocol family.
- :func:`retry_with_backoff` -- exponential-backoff retry for transient HTTP
  errors (429, 502, 503, 504, timeouts, connection errors).
- :class:`BackendRegistry` -- dynamic model metadata registry with
  provider-level defaults and thread-safe registration/resolution.

Typical usage::

    from encre.backends import OpenAIBackend  # noqa: E402

    backend = OpenAIBackend(model="<configured-model>")
    async for event in backend.chat(messages=[{"role": "user", "content": "Hello"}]):
        print(event)
"""

# P1.2 model-adapter drop-in surface: third-party packages register their
# backend with one call and zero core changes.
from encre.backends.adapter_api import BackendAdapter, BackendConfig
from encre.backends.adapter_registry import (
    AdapterRegistry,
    default_registry,
    register_backend_adapter,
    unregister_backend_adapter,
)
from encre.backends.anthropic import AnthropicBackend
from encre.backends.auth import AuthManager
from encre.backends.base import BaseBackend
from encre.backends.connection import (
    ConnectionErrorCategory,
    ConnectionErrorInfo,
    ConnectionHealthMonitor,
    HeartbeatSession,
    format_connection_error,
)
from encre.backends.failover import FailoverBackend
from encre.backends.google import GoogleBackend
from encre.backends.openai import OpenAIBackend
from encre.backends.openai_compatible import OpenAICompatibleBackend
from encre.backends.openai_sse import OpenAISSEBackend
from encre.backends.provider_profile import (
    ProfileAdapter,
    ProfileBackend,
    ProviderProfile,
    build_thinking_kwargs,
)
from encre.backends.retry import (
    DEFAULT_RETRY_CONFIG,
    RetryConfig,
    RetryEvent,
    retry_with_backoff,
)
from encre.backends.router import CostTracker, RouterBackend, TaskCategory

__all__ = [
    "DEFAULT_RETRY_CONFIG",
    "AdapterRegistry",
    "AnthropicBackend",
    "AuthManager",
    "BackendAdapter",
    "BackendConfig",
    "BaseBackend",
    "ConnectionErrorCategory",
    "ConnectionErrorInfo",
    "ConnectionHealthMonitor",
    "CostTracker",
    "FailoverBackend",
    "GoogleBackend",
    "HeartbeatSession",
    "OpenAIBackend",
    "OpenAICompatibleBackend",
    "OpenAISSEBackend",
    "ProfileAdapter",
    "ProfileBackend",
    "ProviderProfile",
    "RetryConfig",
    "RetryEvent",
    "RouterBackend",
    "TaskCategory",
    "build_thinking_kwargs",
    "default_registry",
    "format_connection_error",
    "register_backend_adapter",
    "retry_with_backoff",
    "unregister_backend_adapter",
]
