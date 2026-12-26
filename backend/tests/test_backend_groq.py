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

"""Tests for the Groq provider profile on the canonical OpenAI protocol.

Groq is expressed as a :class:`~encre.backends.provider_profile.ProviderProfile`
in :data:`encre.provider_catalog.PROFILES`; the profile backend supplies all
request behaviour.  The suite covers construction, capability flags, context
window resolution, token counting, request-body assembly (including streaming
usage), and the async close lifecycle.
"""

import asyncio

import pytest

from encre.backend import create_backend
from encre.backends.provider_profile import ProfileBackend
from encre_agent.provider_catalog import PROFILES, install_providers

_GROQ = next(profile for profile in PROFILES if profile.name == "groq")


@pytest.fixture(scope="module", autouse=True)
def _install_providers() -> None:
    """Ensure the product-layer Groq profile adapter is registered."""
    install_providers()


def _backend(**kwargs) -> ProfileBackend:
    """Build a Groq profile backend with dummy credentials by default."""
    kwargs.setdefault("api_key", "gsk-test")
    return ProfileBackend(_GROQ, **kwargs)


# ===========================================================================
# Construction
# ===========================================================================


class TestGroqConstruction:
    """Validate profile-backed construction and endpoint wiring."""

    def test_verify_default_base_url_and_empty_model(self):
        """The profile supplies the endpoint; no built-in model is invented."""
        be = _backend()
        assert be.model == ""
        assert be.api_key == "gsk-test"
        assert be.api_base_url == "https://api.groq.com/openai/v1"

    def test_verify_custom_model_is_stored(self):
        assert _backend(model="llama-4-scout").model == "llama-4-scout"

    def test_verify_gpt_oss_model_variant(self):
        assert _backend(model="gpt-oss-120b").model == "gpt-oss-120b"

    def test_verify_custom_base_url_overrides_default(self):
        be = _backend(base_url="https://custom-groq.example.com/openai/v1")
        assert be.api_base_url == "https://custom-groq.example.com/openai/v1"

    def test_verify_empty_api_key_is_allowed(self):
        be = ProfileBackend(_GROQ)
        assert be.api_key == ""
        assert be.model == ""

    def test_verify_http_timeout_is_forwarded(self):
        assert _backend(http_timeout=30.0).http_timeout == 30.0

    def test_factory_resolves_groq_to_profile_backend(self):
        be = create_backend("groq", api_key="gsk-test", model="llama-4-scout")
        assert isinstance(be, ProfileBackend)
        assert be.profile.name == "groq"
        assert be.api_base_url == "https://api.groq.com/openai/v1"


# ===========================================================================
# Capability checks
# ===========================================================================


class TestGroqCapabilities:
    """Validate capability flags declared by the Groq profile."""

    def test_verify_supports_tool_calling_default(self):
        assert _backend().supports_tool_calling() is True

    def test_verify_supports_tool_calling_across_all_models(self):
        models = ["llama-3.3-70b-versatile", "llama-4-scout", "gpt-oss-120b"]
        for model in models:
            assert _backend(model=model).supports_tool_calling() is True, f"model={model}"

    def test_verify_supports_thinking_returns_bool(self):
        assert isinstance(_backend().supports_thinking(), bool)

    def test_verify_supports_prompt_caching_is_not_claimed(self):
        """Groq does not declare prompt caching, so the profile must decline."""
        assert _backend().supports_prompt_caching() is False


# ===========================================================================
# Context window size
# ===========================================================================


class TestGroqContextWindow:
    """Validate context-window resolution without a built-in model table."""

    def test_verify_default_fallback_window(self):
        assert _backend().context_window_size() == 128000

    def test_verify_configured_context_window_wins(self):
        assert _backend(context_window=131072).context_window_size() == 131072

    def test_verify_context_window_is_positive_integer(self):
        size = _backend().context_window_size()
        assert isinstance(size, int)
        assert size > 0


# ===========================================================================
# Token counting and model attribute
# ===========================================================================


class TestGroqTokens:
    """Validate token-counting resilience and model attribute access."""

    def test_verify_count_tokens_returns_int(self):
        assert isinstance(_backend().count_tokens("hello world"), int)

    def test_verify_count_tokens_empty_string(self):
        assert isinstance(_backend().count_tokens(""), int)

    def test_verify_count_tokens_long_text(self):
        assert isinstance(_backend().count_tokens("Groq ultra-low-latency inference. " * 200), int)

    def test_verify_model_attribute_matches_constructor(self):
        be = _backend(model="llama-4-scout")
        assert be.model == "llama-4-scout"
        assert isinstance(be.model, str)


# ===========================================================================
# Request data building
# ===========================================================================


class TestGroqRequestBuilding:
    """Validate request-body assembly driven by the Groq profile."""

    def test_verify_max_tokens_is_propagated(self):
        data = _backend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=1024,
        )
        assert data["max_tokens"] == 1024

    def test_verify_model_is_included_in_request_body(self):
        data = _backend(model="llama-4-scout")._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert data["model"] == "llama-4-scout"

    def test_verify_streaming_flag_is_respected(self):
        be = _backend()
        data_stream = be._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            stream=True,
        )
        assert data_stream["stream"] is True

        data_nostream = be._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            stream=False,
        )
        assert data_nostream["stream"] is False

    def test_verify_stream_usage_is_requested_only_when_streaming(self):
        """The profile's include_stream_usage maps to stream_options."""
        be = _backend()
        streamed = be._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            stream=True,
        )
        assert streamed["stream_options"] == {"include_usage": True}
        non_streamed = be._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            stream=False,
        )
        assert "stream_options" not in non_streamed

    def test_verify_thinking_parameter_is_omitted_without_config(self):
        data = _backend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert "thinking" not in data
        assert "enable_thinking" not in data
        assert "reasoning_effort" not in data


# ===========================================================================
# Lifecycle
# ===========================================================================


class TestGroqLifecycle:
    """Validate backend resource cleanup and lifecycle safety."""

    def test_verify_aclose_does_not_raise_with_lazy_client(self):
        asyncio.run(_backend().aclose())

    def test_verify_aclose_is_idempotent(self):
        async def _double():
            """Close the backend twice in sequence."""
            be = _backend()
            await be.aclose()
            await be.aclose()

        asyncio.run(_double())
