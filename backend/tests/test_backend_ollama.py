#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Tests for OllamaBackend -- local models via the OpenAI-compatible API.

Ollama keeps a concrete backend because it extends the OpenAI protocol with
native ``/api/show`` context-length discovery and ``/api/tags`` model
listing.  The suite covers construction defaults, capability predicates,
context-window fallbacks, token counting, request-body assembly and the
idempotent async close lifecycle.
"""

import asyncio

import pytest

from encre.backend import create_backend
from encre.backends.provider_ollama import OllamaBackend
from encre_agent.provider_catalog import install_providers


@pytest.fixture(scope="module", autouse=True)
def _install_providers() -> None:
    """Ensure the product-layer Ollama adapter is registered."""
    install_providers()


# ===========================================================================
# Construction
# ===========================================================================


class TestOllamaConstruction:
    """Validate OllamaBackend construction against its local defaults."""

    def test_create_default(self):
        """No built-in model is invented; the local endpoint is the default."""
        be = OllamaBackend()
        assert be.model == ""
        assert be.api_base_url == "http://localhost:11434/v1"
        assert be.api_key == ""

    def test_create_with_base_url(self):
        be = OllamaBackend(base_url="http://192.168.1.100:11434/v1")
        assert be.api_base_url == "http://192.168.1.100:11434/v1"

    def test_create_with_model(self):
        assert OllamaBackend(model="llama3.1").model == "llama3.1"

    def test_create_with_qwen_model(self):
        assert OllamaBackend(model="qwen2.5").model == "qwen2.5"

    def test_create_with_mistral_model(self):
        assert OllamaBackend(model="mistral").model == "mistral"

    def test_create_no_api_key_required(self):
        assert OllamaBackend().api_key == ""

    def test_create_with_http_timeout(self):
        assert OllamaBackend(http_timeout=60.0).http_timeout == 60.0

    def test_create_full_custom(self):
        be = OllamaBackend(
            base_url="http://gpu-server:11434/v1",
            model="deepseek-r1:8b",
            http_timeout=300.0,
        )
        assert be.api_base_url == "http://gpu-server:11434/v1"
        assert be.model == "deepseek-r1:8b"
        assert be.http_timeout == 300.0

    def test_factory_resolves_ollama(self):
        be = create_backend("ollama", model="qwen2.5")
        assert isinstance(be, OllamaBackend)
        assert be.api_base_url == "http://localhost:11434/v1"


# ===========================================================================
# Capability checks
# ===========================================================================


class TestOllamaCapabilities:
    """Validate capability predicates inherited from the OpenAI protocol."""

    def test_supports_tool_calling_returns_bool(self):
        assert isinstance(OllamaBackend().supports_tool_calling(), bool)

    def test_supports_tool_calling_default_true(self):
        assert OllamaBackend().supports_tool_calling() is True

    def test_supports_thinking_returns_bool(self):
        assert isinstance(OllamaBackend().supports_thinking(), bool)

    def test_supports_prompt_caching_returns_bool(self):
        assert isinstance(OllamaBackend().supports_prompt_caching(), bool)


# ===========================================================================
# Context window size
# ===========================================================================


class TestOllamaContextWindow:
    """Validate the conservative context-window default and caching."""

    def test_context_window_size_default(self):
        assert OllamaBackend().context_window_size() == 8192

    def test_context_window_size_different_models(self):
        models = ["llama3.2", "llama3.1", "qwen2.5", "mistral", "deepseek-r1:8b"]
        for model in models:
            assert OllamaBackend(model=model).context_window_size() == 8192, f"model={model}"

    def test_context_window_uses_discovered_value(self):
        """A cached discovery result overrides the conservative default."""
        be = OllamaBackend(model="qwen2.5")
        be._context_window_cache = 32768
        assert be.context_window_size() == 32768

    def test_context_window_positive(self):
        size = OllamaBackend().context_window_size()
        assert size > 0
        assert isinstance(size, int)


# ===========================================================================
# Token counting and model attribute
# ===========================================================================


class TestOllamaTokens:
    """Validate count_tokens() resilience and model attribute access."""

    def test_count_tokens_returns_int(self):
        assert isinstance(OllamaBackend().count_tokens("hello world"), int)

    def test_count_tokens_empty_string(self):
        assert isinstance(OllamaBackend().count_tokens(""), int)

    def test_count_tokens_long_text(self):
        assert isinstance(OllamaBackend().count_tokens("Ollama local model token counting. " * 200), int)

    def test_model_attribute(self):
        be = OllamaBackend(model="mistral")
        assert be.model == "mistral"
        assert isinstance(be.model, str)

    def test_model_default(self):
        assert OllamaBackend().model == ""


# ===========================================================================
# Request data building
# ===========================================================================


class TestOllamaRequestBuilding:
    """Validate _build_request_data inherited from OpenAISSEBackend."""

    def test_build_request_includes_max_tokens(self):
        data = OllamaBackend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=512,
        )
        assert data["max_tokens"] == 512

    def test_build_request_includes_model(self):
        data = OllamaBackend(model="qwen2.5")._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert data["model"] == "qwen2.5"

    def test_build_request_with_tools(self):
        be = OllamaBackend()
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read a file",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ]
        data = be._build_request_data(
            messages=[{"role": "user", "content": "read the file"}],
            tools=tools,
        )
        assert "tools" in data
        assert data["tools"] == tools
        assert "tool_choice" in data

    def test_build_request_without_tools(self):
        data = OllamaBackend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert "tools" not in data
        assert "tool_choice" not in data

    def test_build_request_default_stream(self):
        data = OllamaBackend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert data["stream"] is True

    def test_build_request_default_temperature(self):
        data = OllamaBackend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert data["temperature"] == 0.0


# ===========================================================================
# Lifecycle
# ===========================================================================


class TestOllamaLifecycle:
    """Validate resource cleanup and close idempotency."""

    def test_aclose_does_not_raise(self):
        asyncio.run(OllamaBackend().aclose())

    def test_aclose_idempotent(self):
        async def _double():
            """Close the backend twice in sequence."""
            be = OllamaBackend()
            await be.aclose()
            await be.aclose()

        asyncio.run(_double())
