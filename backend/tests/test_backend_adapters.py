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

"""Tests for the model-adapter drop-in registry.

The factory under test is the **real** ``create_backend`` -- the same
public entry point the loop, autosafety and the config layer call -- which
delegates to :class:`~encre.backends.adapter_registry.AdapterRegistry`.

Covered invariants:

1. every provider installed by ``encre.provider_catalog`` resolves through
   the default registry to the expected protocol adapter or profile-driven
   backend;
2. an unknown ``backend_type`` raises a ``ValueError`` whose message lists
   the available types;
3. same-name re-registration replaces the adapter in place and
   ``resolve()`` returns the replacement;
4. a custom adapter registered through the public
   ``register_backend_adapter`` API is selected with zero core-file
   changes;
5. dispatch precedence is registration order: the first registered match
   wins;
6. a custom adapter's ``model_info`` enriches ``resolve_model_info`` for
   models the user registry does not know, and unregistering restores the
   previous resolution.
"""

import asyncio

import pytest

from encre.backend import create_backend
from encre.backends import (  # public drop-in import path (acceptance criterion)
    BackendAdapter,
    BackendConfig,
    register_backend_adapter,
    unregister_backend_adapter,
)
from encre.backends.adapter_api import BackendConfig as _BackendConfigModule
from encre.backends.adapter_registry import AdapterRegistry, default_registry
from encre.backends.anthropic import AnthropicBackend
from encre.backends.base import BaseBackend
from encre.backends.failover import FailoverBackend
from encre.backends.google import GoogleBackend
from encre.backends.openai import OpenAIBackend
from encre.backends.openai_compatible import OpenAICompatibleBackend
from encre.backends.provider_bedrock import BedrockBackend
from encre.backends.provider_copilot import GitHubCopilotBackend
from encre.backends.provider_local import LocalBackend
from encre.backends.provider_ollama import OllamaBackend
from encre.backends.provider_profile import ProfileBackend
from encre.backends.registry import (
    REGISTRY,
    ModelInfo,
    resolve_model_info,
)
from encre.backends.router import RouterBackend
from encre_agent.provider_catalog import PROFILES, install_providers
from encre.utils.types import BackendFinish, BackendText

_API_KEY = "sk-adapter-test"
_BASE_URL = "https://unit-test.invalid/v1"

_BASE_PROTOCOL_TYPES = sorted(
    [
        "openai",
        "anthropic",
        "google",
        "openai_compatible",
        "router",
        "failover",
    ]
)

_SPECIAL_TYPES = {
    "ollama": OllamaBackend,
    "local": LocalBackend,
    "bedrock": BedrockBackend,
    "github-copilot": GitHubCopilotBackend,
}

_PROFILE_BY_NAME = {profile.name: profile for profile in PROFILES}
_ALL_INSTALLED_TYPES = sorted(
    set(_BASE_PROTOCOL_TYPES)
    | set(_SPECIAL_TYPES)
    | set(_PROFILE_BY_NAME)
)


@pytest.fixture(scope="module", autouse=True)
def _install_catalog_providers() -> None:
    """Install the product-layer provider profiles once for this module."""
    install_providers()


def test_public_dropin_import_path_exposes_the_contract():
    """`from encre.backends import register_backend_adapter` works (acceptance)."""
    assert register_backend_adapter is not None
    assert unregister_backend_adapter is not None
    assert BackendConfig is _BackendConfigModule
    assert hasattr(BackendAdapter, "matches")
    assert hasattr(BackendAdapter, "create")
    assert hasattr(BackendAdapter, "model_info")
    openai_adapter = default_registry.get("openai")
    assert isinstance(openai_adapter.name, str)
    assert openai_adapter.matches(BackendConfig(backend_type="openai"))
    assert not openai_adapter.matches(BackendConfig(backend_type="anthropic"))


def test_builtin_registry_covers_catalog_provider_set():
    """Every protocol, profile, and special provider is registered exactly once."""
    assert sorted(default_registry.names()) == _ALL_INSTALLED_TYPES


def _simple_kwargs(backend_type: str) -> dict:
    """Minimal constructor kwargs per backend type."""
    if backend_type == "local":
        return {"model": "hf-unit/test-model"}
    if backend_type == "openai_compatible":
        return {"base_url": _BASE_URL, "api_key": _API_KEY, "model": "test-model"}
    if backend_type == "router":
        child = OpenAIBackend(api_key=_API_KEY, model="test-model")
        default_child = OpenAIBackend(api_key=_API_KEY, model="test-model")
        return {"routes": {"code": child}, "default": default_child}
    if backend_type == "failover":
        primary = OpenAIBackend(api_key=_API_KEY, model="test-model")
        return {"backends": [("primary", primary)]}
    return {"api_key": _API_KEY, "model": "test-model"}


@pytest.mark.parametrize("backend_type", _ALL_INSTALLED_TYPES)
def test_every_installed_type_resolves_to_expected_adapter(backend_type):
    """Factory dispatch returns the canonical implementation for each type."""
    be = create_backend(backend_type, **_simple_kwargs(backend_type))
    assert isinstance(be, BaseBackend)
    if backend_type in _PROFILE_BY_NAME:
        assert isinstance(be, ProfileBackend)
        assert be.profile.name == backend_type
    elif backend_type in _SPECIAL_TYPES:
        assert isinstance(be, _SPECIAL_TYPES[backend_type])
    else:
        expected = {
            "openai": OpenAIBackend,
            "anthropic": AnthropicBackend,
            "google": GoogleBackend,
            "openai_compatible": OpenAICompatibleBackend,
            "router": RouterBackend,
            "failover": FailoverBackend,
        }[backend_type]
        assert isinstance(be, expected)


def test_unknown_backend_type_raises_same_valueerror():
    """Unknown types raise ValueError listing the available backend types."""
    with pytest.raises(ValueError) as excinfo:
        create_backend("nonexistent_backend")
    message = str(excinfo.value)
    assert message == (
        "Unknown backend type: nonexistent_backend. "
        f"Available: {sorted(default_registry.names())}"
    )


class _ReplaceFirstAdapter:
    """First of two adapters sharing a name; creates a backend tagged "first"."""

    name = "swap-type"

    def matches(self, config: BackendConfig) -> bool:
        """Claim requests whose backend_type equals this adapter's name."""
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> BaseBackend:
        """Build an OpenAIBackend whose api_key and model are tagged "first"."""
        return OpenAIBackend(api_key="first", model="first-model")

    def model_info(self, model_name, config=None):
        """Decline to describe any model, letting the registry answer."""
        return None


class _ReplaceSecondAdapter(_ReplaceFirstAdapter):
    """Same-named replacement whose created backend is tagged "second"."""

    def create(self, config: BackendConfig) -> BaseBackend:
        """Build an OpenAIBackend whose api_key and model are tagged "second"."""
        return OpenAIBackend(api_key="second", model="second-model")


def test_same_name_reregistration_replaces():
    """Re-registering a name swaps the adapter; resolve() hits the new one."""
    registry = AdapterRegistry()
    registry.register(_ReplaceFirstAdapter())
    first = registry.resolve(BackendConfig(backend_type="swap-type"))
    assert first.api_key == "first"

    registry.register(_ReplaceSecondAdapter())
    assert registry.get("swap-type").name == "swap-type"
    assert len(registry.all()) == 1, "same-name registration must replace, not append"

    second = registry.resolve(BackendConfig(backend_type="swap-type"))
    assert second.api_key == "second", "resolve() must return the replacement"
    assert second.model == "second-model"


class _EchoBackend(BaseBackend):
    """Real minimal ``BaseBackend`` streaming one canned text response."""

    def __init__(self, model: str = "echo") -> None:
        """Store the model name and reset the chat-call counter."""
        self.model = model
        self.chat_calls = 0

    async def chat(self, messages, tools=None, tool_choice="auto",
                   temperature=0.0, max_tokens=4096, stream=True,
                   enable_caching=False, cache_edits_state=None):
        """Yield one echo text event followed by a stop finish event."""
        self.chat_calls += 1
        yield BackendText(text=f"echo:{self.model}")
        yield BackendFinish(reason="stop", usage=None)

    def supports_tool_calling(self) -> bool:
        """Report that the echo backend cannot call tools."""
        return False

    def context_window_size(self) -> int:
        """Report the small fixed window this test backend claims."""
        return 4096


class _EchoAdapter:
    """Adapter routing ``test-echo`` requests to the canned echo backend."""

    name = "test-echo"

    def matches(self, config: BackendConfig) -> bool:
        """Claim requests whose backend_type is the echo adapter's name."""
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> BaseBackend:
        """Create an echo backend carrying the requested model name."""
        return _EchoBackend(model=config.model)

    def model_info(self, model_name, config=None):
        """Decline to describe models; the registry must handle them."""
        return None


def test_custom_adapter_dropin_via_public_api():
    """register_backend_adapter makes a new backend_type work end to end."""
    try:
        register_backend_adapter(_EchoAdapter())
        assert "test-echo" in default_registry.names()

        be = create_backend("test-echo", model="third-party-model")
        assert isinstance(be, _EchoBackend), "the custom adapter must be selected"
        assert be.model == "third-party-model", "factory kwargs must reach the backend"

        async def _drain():
            """Consume the streaming chat response and collect every event."""
            chunks = []
            async for event in be.chat(messages=[{"role": "user", "content": "hi"}]):
                chunks.append(event)
            return chunks

        events = asyncio.run(_drain())
        assert isinstance(events[0], BackendText)
        assert events[0].text == "echo:third-party-model"
        assert isinstance(events[1], BackendFinish)
        assert be.chat_calls == 1
    finally:
        assert unregister_backend_adapter("test-echo") is True

    assert unregister_backend_adapter("test-echo") is False, "double remove is a no-op"
    with pytest.raises(ValueError, match="Unknown backend type"):
        create_backend("test-echo")


class _MatchAllAdapter:
    """Matches every request -- isolates pure registration-order semantics."""

    def __init__(self, tag: str) -> None:
        """Bind the adapter name and tag from the given label."""
        self.name = f"precedence-{tag}"
        self.tag = tag

    def matches(self, config: BackendConfig) -> bool:
        """Accept every config so only registration order can decide."""
        return True

    def create(self, config: BackendConfig) -> BaseBackend:
        """Create an OpenAIBackend tagged with this adapter's label."""
        return OpenAIBackend(api_key=self.tag, model=self.tag)

    def model_info(self, model_name, config=None):
        """Decline to describe models."""
        return None


def test_first_registered_match_wins():
    """resolve() dispatches to the earliest registered matching adapter."""
    registry = AdapterRegistry()
    first = _MatchAllAdapter("one")
    second = _MatchAllAdapter("two")
    registry.register(first)
    registry.register(second)

    be = registry.resolve(BackendConfig(backend_type="anything", kwargs={}))
    assert be.api_key == "one", "the first registered match must win"
    assert [a.tag for a in registry.all()] == ["one", "two"], (
        "all() must preserve registration order"
    )


class _DescribeAdapter:
    """Adapter that supplies metadata for unknown ``custom-*`` models."""

    name = "test-describe"

    def matches(self, config: BackendConfig) -> bool:
        """Claim requests whose backend_type is the describe adapter's name."""
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> BaseBackend:
        """Forward the config kwargs straight into an OpenAIBackend."""
        return OpenAIBackend(**config.kwargs)

    def model_info(self, model_name, config=None):
        """Describe ``custom-*`` models; decline everything else."""
        if model_name.startswith("custom-"):
            return ModelInfo(
                name=model_name, provider="custom-vendor",
                context_window=123456, max_output_tokens=4096,
            )
        return None


def test_adapter_model_info_enriches_resolution():
    """A custom adapter can describe models the user registry misses."""
    try:
        register_backend_adapter(_DescribeAdapter())
        info = resolve_model_info("custom-alpha")
        assert info.provider == "custom-vendor", "adapter enrichment must win"
        assert info.context_window == 123456
        assert info.name == "custom-alpha"

        # User-registered metadata keeps priority over adapters.
        REGISTRY.register(
            ModelInfo(name="custom-alpha", provider="registered-vendor", context_window=999)
        )
        registered = resolve_model_info("custom-alpha")
        assert registered.provider == "registered-vendor"
        assert registered.context_window == 999
        REGISTRY.unregister("custom-alpha")

        # Non-matching model names fall through to a neutral record.
        fallback = resolve_model_info("unrelated-model")
        assert fallback.provider == "", (
            "adapters declining must restore the neutral resolution"
        )
    finally:
        unregister_backend_adapter("test-describe")
        REGISTRY.unregister("custom-alpha")

    after = resolve_model_info("custom-alpha")
    assert after.provider == "", "unregistering must undo the enrichment"
