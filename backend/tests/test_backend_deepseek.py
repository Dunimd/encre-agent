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

"""Tests for the DeepSeek provider profile on the canonical OpenAI protocol.

DeepSeek is no longer a standalone backend class: its vendor facts live in
:data:`encre.provider_catalog.PROFILES` and are applied by
:class:`~encre.backends.provider_profile.ProfileBackend`.  The suite pins
construction, capability flags, context-window resolution, request building
(strict tool schema, thinking envelope, history finalization), token counting
and the async close lifecycle.
"""

import asyncio

import pytest

from encre.backend import create_backend
from encre.backends.provider_profile import ProfileBackend
from encre.backends.registry import REGISTRY, ModelInfo
from encre_agent.provider_catalog import PROFILES, install_providers
from encre.utils.types import AdaptiveThinking

_DEEPSEEK = next(profile for profile in PROFILES if profile.name == "deepseek")


@pytest.fixture(scope="module", autouse=True)
def _install_providers() -> None:
    """Ensure the product-layer DeepSeek profile adapter is registered."""
    install_providers()


def _backend(**kwargs) -> ProfileBackend:
    """Build a DeepSeek profile backend with dummy credentials by default."""
    kwargs.setdefault("api_key", "sk-test")
    return ProfileBackend(_DEEPSEEK, **kwargs)


# ===========================================================================
# Construction
# ===========================================================================

class TestDeepSeekConstruction:
    """Validate profile-backed construction and endpoint wiring."""

    def test_verify_default_base_url_and_empty_model(self):
        """The profile supplies the endpoint; no built-in model is invented."""
        be = _backend()
        assert be.model == ""
        assert be.api_key == "sk-test"
        assert be.api_base_url == "https://api.deepseek.com"

    def test_verify_custom_model_is_stored(self):
        """An explicit model name is preserved verbatim."""
        be = _backend(model="deepseek-v4-flash")
        assert be.model == "deepseek-v4-flash"

    def test_verify_v4_pro_model_variant(self):
        """The higher-capacity model name is accepted unchanged."""
        be = _backend(model="deepseek-v4-pro")
        assert be.model == "deepseek-v4-pro"

    def test_verify_legacy_model_names_are_not_aliased(self):
        """Model aliasing is forbidden in the base layer: names pass through."""
        assert _backend(model="deepseek-chat").model == "deepseek-chat"
        assert _backend(model="deepseek-reasoner").model == "deepseek-reasoner"

    def test_verify_custom_base_url_overrides_default(self):
        """A custom base_url replaces the profile endpoint."""
        be = _backend(base_url="https://custom.deepseek.example.com/v1")
        assert be.api_base_url == "https://custom.deepseek.example.com/v1"

    def test_verify_empty_api_key_is_allowed(self):
        """Construction without an API key does not raise."""
        be = ProfileBackend(_DEEPSEEK)
        assert be.api_key == ""
        assert be.model == ""

    def test_verify_http_timeout_is_forwarded(self):
        """The http_timeout kwarg reaches the SSE base class."""
        be = _backend(http_timeout=90.0)
        assert be.http_timeout == 90.0

    def test_factory_resolves_deepseek_to_profile_backend(self):
        """create_backend('deepseek') uses the installed profile adapter."""
        be = create_backend("deepseek", api_key="sk-test", model="deepseek-v4-flash")
        assert isinstance(be, ProfileBackend)
        assert be.profile.name == "deepseek"
        assert be.api_base_url == "https://api.deepseek.com"


# ===========================================================================
# Capability checks
# ===========================================================================

class TestDeepSeekCapabilities:
    """Validate capability flags declared by the DeepSeek profile."""

    def test_verify_supports_tool_calling_default(self):
        assert _backend().supports_tool_calling() is True

    def test_verify_supports_tool_calling_across_models(self):
        models = ["deepseek-chat", "deepseek-v4-flash", "deepseek-v4-pro"]
        for model in models:
            assert _backend(model=model).supports_tool_calling() is True, f"model={model}"

    def test_verify_supports_thinking_default(self):
        assert _backend().supports_thinking() is True

    def test_verify_supports_thinking_across_models(self):
        models = ["deepseek-chat", "deepseek-v4-flash", "deepseek-v4-pro"]
        for model in models:
            assert _backend(model=model).supports_thinking() is True, f"model={model}"

    def test_verify_supports_prompt_caching(self):
        assert _backend().supports_prompt_caching() is True

    def test_verify_disabled_extensions(self):
        """DeepSeek profile disables undocumented extensions, but supports Responses."""
        be = _backend()
        assert be.supports_image_generation() is False
        assert be.supports_image_edit() is False
        assert be.supports_image_variation() is False
        assert be.supports_embeddings() is False
        assert be.supports_moderation() is False
        assert be.supports_files() is False
        assert be.supports_batch() is False
        assert be.supports_fine_tuning() is False
        assert be.supports_responses_api() is True
        assert be.supports_realtime() is False


# ===========================================================================
# Context window size
# ===========================================================================

class TestDeepSeekContextWindow:
    """Validate context-window resolution without a built-in model table."""

    def test_verify_default_fallback_window(self):
        be = _backend()
        assert be.context_window_size() == 128000

    def test_verify_configured_context_window_wins(self):
        be = _backend(model="deepseek-v4-pro", context_window=1048576)
        assert be.context_window_size() == 1048576

    def test_verify_registered_model_metadata_wins(self):
        model_name = "unit-deepseek-model"
        REGISTRY.register(
            ModelInfo(name=model_name, provider="deepseek", context_window=1048576)
        )
        try:
            be = _backend(model=model_name)
            assert be.context_window_size() == 1048576
        finally:
            REGISTRY.unregister(model_name)

    def test_verify_context_window_is_positive_integer(self):
        size = _backend().context_window_size()
        assert isinstance(size, int)
        assert size > 0


# ===========================================================================
# Token counting and model attribute
# ===========================================================================

class TestDeepSeekTokens:
    """Validate token-counting resilience and model attribute access."""

    def test_verify_count_tokens_returns_int(self):
        assert isinstance(_backend().count_tokens("hello world"), int)

    def test_verify_count_tokens_empty_string(self):
        assert isinstance(_backend().count_tokens(""), int)

    def test_verify_count_tokens_long_text(self):
        assert isinstance(_backend().count_tokens("Test " * 500), int)

    def test_verify_model_attribute_matches_constructor(self):
        be = _backend(model="deepseek-v4-pro")
        assert be.model == "deepseek-v4-pro"
        assert isinstance(be.model, str)


# ===========================================================================
# Request data building
# ===========================================================================

class TestDeepSeekRequestBuilding:
    """Validate profile-driven request sanitization and thinking envelopes."""

    def test_verify_max_tokens_is_propagated(self):
        data = _backend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=512,
        )
        assert data["max_tokens"] == 512

    def test_verify_model_is_included_in_request_body(self):
        data = _backend(model="deepseek-v4-flash")._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
        )
        assert data["model"] == "deepseek-v4-flash"

    def test_verify_temperature_is_passthrough(self):
        data = _backend()._build_request_data(
            messages=[{"role": "user", "content": "hello"}],
            temperature=0.7,
        )
        assert data["temperature"] == 0.7

    def test_verify_internal_message_fields_are_stripped(self):
        """Only protocol fields survive; null content becomes an empty string."""
        be = _backend()
        data = be._build_request_data(
            messages=[{
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "bash", "arguments": '{"command": "ls"}'},
                    "_client_id": "call_0_0",
                }],
                "branch_id": "br_0001",
                "seq_in_branch": 5,
                "id": "msg_1",
                "parent_id": "msg_0",
                "usage": {"prompt_tokens": 10},
                "segments": [{"kind": "tool", "tool_id": "call_1"}],
                "reasoning_content": "think",
            }, {
                "role": "tool",
                "content": "ok",
                "tool_call_id": "call_1",
                "_client_id": "call_0_0",
                "branch_id": "br_0001",
            }],
        )
        assistant = data["messages"][0]
        for bad in ("branch_id", "seq_in_branch", "id", "parent_id", "usage", "segments", "_client_id"):
            assert bad not in assistant, bad
        assert assistant["content"] == ""
        assert assistant["tool_calls"][0] == {
            "id": "call_1",
            "type": "function",
            "function": {"name": "bash", "arguments": '{"command": "ls"}'},
        }
        tool_msg = data["messages"][1]
        assert tool_msg == {"role": "tool", "content": "ok", "tool_call_id": "call_1"}

    def test_reasoning_is_kept_on_wire_when_history_carries_it(self):
        """Thinking history is forwarded so thinking endpoints do not 400."""
        be = _backend(thinking_enabled=True)
        assistant = be._build_request_data(messages=[{
            "role": "assistant",
            "content": "an answer",
            "reasoning_content": "think",
        }])["messages"][0]
        assert assistant["reasoning_content"] == "think"

        off = _backend(thinking_enabled=False)
        historical = off._build_request_data(messages=[{
            "role": "assistant",
            "content": "an answer",
            "reasoning_content": "think",
        }])["messages"][0]
        assert historical["reasoning_content"] == "think"

        fresh = off._build_request_data(messages=[{
            "role": "assistant",
            "content": "an answer",
        }])["messages"][0]
        assert "reasoning_content" not in fresh

    def test_finalize_history_keeps_tool_reasoning_and_drops_plain(self):
        """Only tool-call assistants replay reasoning after finalization."""
        be = _backend()
        messages = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }],
                "reasoning_content": "tool-think",
            },
            {
                "role": "assistant",
                "content": "done",
                "reasoning_content": "plain-think",
            },
        ]
        final = be.finalize_history(messages)
        assert final is not None
        assert final[0]["reasoning_content"] == "tool-think"
        assert "reasoning_content" not in final[1]

    def test_verify_tool_schemas_are_normalized_for_deepseek_validation(self):
        """Strict tool schemas require all properties and close objects."""
        data = _backend()._build_request_data(
            messages=[{"role": "user", "content": "hi"}],
            tools=[{
                "type": "function",
                "function": {
                    "name": "bash",
                    "description": "Run shell command",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {"type": "string", "minLength": 1},
                            "cwd": {"type": "string"},
                        },
                    },
                },
            }],
        )
        params = data["tools"][0]["function"]["parameters"]
        assert sorted(params["required"]) == ["command", "cwd"]
        assert params["additionalProperties"] is False
        assert "minLength" not in params["properties"]["command"]

    def test_thinking_envelope_from_profile_and_config(self):
        """DeepSeek uses the envelope_effort shape when thinking is configured."""
        no_config = _backend()._build_request_data(messages=[{"role": "user", "content": "hi"}])
        assert "thinking" not in no_config

        be = create_backend(
            "deepseek",
            api_key="sk-test",
            model="deepseek-v4-flash",
            thinking_config=AdaptiveThinking(level="high", max_tokens=4096),
        )
        enabled = be._build_request_data(messages=[{"role": "user", "content": "hi"}])
        assert enabled["thinking"] == {"type": "enabled"}
        assert enabled["reasoning_effort"] == "high"

        off = _backend(
            model="deepseek-v4-flash",
            thinking_configured=True,
            thinking_enabled=False,
        )
        disabled = off._build_request_data(messages=[{"role": "user", "content": "hi"}])
        assert disabled["thinking"] == {"type": "disabled"}


# ===========================================================================
# Lifecycle
# ===========================================================================

class TestDeepSeekLifecycle:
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
