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

__doc__ = """Built-in backend adapters -- the real dispatch table of the factory (P1.2).

Every entry the former hard-coded ``backend_map`` in :mod:`encre.backend`
served is now a real :class:`~encre.backends.adapter_api.BackendAdapter`
instance listed in :data:`BUILTIN_ADAPTERS` (same names, same registration
order, so ``matches()`` reproduces the historical dispatch semantics
exactly -- first registered match wins).

Two adapter shapes exist:

* :class:`SimpleBackendAdapter` -- one concrete backend class matched by
  exact ``backend_type``.  Its ``create()`` reproduces the former factory
  preprocessing verbatim: strip the failover-only ``models`` kwarg, pop
  ``thinking_config`` and merge the provider-specific thinking kwargs
  (``_build_thinking_kwargs``, moved here unchanged), then construct.
* :class:`FailoverAdapter` -- the composite backend.  It keeps the
  historical special case: it receives the raw kwargs (including
  ``models``) and delegates to :func:`_create_failover`, which builds the
  children through the public ``create_backend`` so every child gets the
  same adapter treatment (thinking kwargs, per-model context window).

``model_info`` deliberately returns ``None`` on all built-ins: their model
metadata already lives in the static registry
(:mod:`encre.backends.registry`), so they always decline enrichment.
"""


from typing import Any

from encre.backends.adapter_api import BackendConfig
from encre.backends.anthropic import AnthropicBackend
from encre.backends.base import BaseBackend
from encre.backends.failover import FailoverBackend
from encre.backends.google import GoogleBackend
from encre.backends.openai import OpenAIBackend
from encre.backends.openai_compatible import OpenAICompatibleBackend
from encre.backends.registry import ModelInfo
from encre.backends.router import RouterBackend
from encre.utils.types import (
    AdaptiveThinking,
    EnabledThinking,
    ThinkingConfig,
)


def _build_thinking_kwargs(
    protocol: str,
    thinking_config: ThinkingConfig | None,
) -> dict[str, Any]:
    """Translate a ThinkingConfig into protocol-family constructor kwargs."""
    if thinking_config is None:
        return {}

    enabled = thinking_config.enabled
    level = getattr(thinking_config, "level", "") or ""

    if isinstance(thinking_config, AdaptiveThinking):
        budget = thinking_config.max_tokens
    elif isinstance(thinking_config, EnabledThinking):
        budget = thinking_config.budget_tokens
    else:
        budget = 0

    family = (protocol or "").strip().lower()

    # Anthropic Messages: mode + budget/effort.  Adaptive mode does not
    # accept a budget; it optionally accepts an effort level instead.
    if family == "anthropic":
        if isinstance(thinking_config, AdaptiveThinking):
            mode = "adaptive"
            budget = 0
        elif enabled:
            mode = "enabled"
        else:
            mode = "disabled"
            budget = 0
        result: dict[str, Any] = {"thinking_mode": mode}
        if budget > 0:
            result["thinking_budget_tokens"] = budget
        if level:
            result["thinking_effort"] = level
        return result

    # Google Gemini: enable + budget + level.
    if family == "google":
        return {
            "enable_thinking": enabled,
            "thinking_budget": budget,
            "thinking_level": level,
        }

    # Every OpenAI-family protocol (Responses / Chat) shares the generic
    # thinking toggle plus an optional reasoning effort.  Provider-specific
    # envelopes are declared on the ProviderProfile instead.
    if family.startswith("openai"):
        result = {"thinking_enabled": enabled}
        if level:
            result["reasoning_effort"] = level
        return result

    return {}


def _build_failover_backends(
    models: list[Any],
    default_api_key: str = "",
    default_base_url: str = "",
    fallback_model: str = "",
) -> list[tuple[str, BaseBackend]]:
    """Convert a list of model configs into ``(name, backend)`` pairs."""
    # Deferred import: the factory facade composes this module, while the
    # children must go through the full public factory path (adapter
    # resolution, thinking kwargs, per-model context window).
    from encre.backend import create_backend

    result: list[tuple[str, BaseBackend]] = []
    for m in models:
        if hasattr(m, "enabled") and not m.enabled:
            continue
        if hasattr(m, "name"):  # ModelConfig dataclass
            name = m.name or m.model_id or "unknown"
            bt = m.backend_type or "openai"
            ak = m.api_key or default_api_key
            bu = m.base_url or default_base_url
            md = m.model_id or fallback_model
            tc = getattr(m, "thinking_config", None)
            cw = getattr(m, "context_window", 0) or 0
            eh = getattr(m, "headers", None) or None
            proto = getattr(m, "protocol", "") or ""
            caps = getattr(m, "capabilities", None)
            # Provider "advanced config" sampling overrides (None = unset).
            temp = getattr(m, "temperature", None)
            topp = getattr(m, "top_p", None)
            topk = getattr(m, "top_k", None)
        elif isinstance(m, dict):  # Raw dict
            name = m.get("name") or m.get("model_id", "unknown")
            bt = m.get("backend_type", "openai")
            ak = m.get("api_key", default_api_key)
            bu = m.get("base_url", default_base_url)
            md = m.get("model_id", fallback_model)
            tc = m.get("thinking_config")
            cw = m.get("context_window", 0) or 0
            eh = m.get("headers") or None
            proto = m.get("protocol", "") or ""
            caps = m.get("capabilities", None)
            temp = m.get("temperature")
            topp = m.get("top_p")
            topk = m.get("top_k")
        else:
            continue
        be = create_backend(
            bt,
            api_key=ak,
            base_url=bu,
            model=md,
            thinking_config=tc,
            context_window=cw,
            protocol=proto,
            capabilities=caps,
            extra_headers=eh,
            temperature=temp,
            top_p=topp,
            top_k=topk,
        )
        if be is not None:
            result.append((name, be))
    return result


_FAILOVER_ACCEPTED = frozenset({"retry_config", "connection_monitor"})


def _create_failover(**kwargs: Any) -> FailoverBackend:
    """Construct a ``FailoverBackend`` from factory kwargs."""
    # Pre-instantiated backends (programmatic use).
    backends = kwargs.pop("backends", None)
    if backends is not None:
        return FailoverBackend(backends=backends, **{
            k: v for k, v in kwargs.items() if k in _FAILOVER_ACCEPTED
        })

    # Model config list (from EncreConfig.models).
    models = kwargs.pop("models", None)
    if models:
        built = _build_failover_backends(
            models,
            default_api_key=kwargs.get("api_key", ""),
            default_base_url=kwargs.get("base_url", ""),
            fallback_model=kwargs.get("model", ""),
        )
        if built:
            return FailoverBackend(backends=built, **{
                k: v for k, v in kwargs.items() if k in _FAILOVER_ACCEPTED
            })

    raise ValueError(
        "FailoverBackend requires either 'backends' (list of tuple) "
        "or 'models' (list of ModelConfig / dict) parameter"
    )


class SimpleBackendAdapter:
    """Adapter for one concrete backend class, matched by exact type string.

    ``create()`` reproduces the former factory preprocessing verbatim:
    strip the failover-only ``models`` kwarg, pop ``thinking_config`` and
    merge the provider-specific thinking kwargs, then construct.
    """

    def __init__(
        self,
        name: str,
        backend_cls: type[BaseBackend],
        protocol: str = "openai-chat",
    ) -> None:
        self.name = name
        self.backend_cls = backend_cls
        self.protocol = protocol

    def matches(self, config: BackendConfig) -> bool:
        """Serve only the exact ``backend_type`` this adapter was built for."""
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> BaseBackend:
        """Construct the backend with the historical kwarg preprocessing."""
        kwargs = dict(config.kwargs)
        kwargs.pop("models", None)
        thinking_config: ThinkingConfig | None = kwargs.pop("thinking_config", None)
        thinking_kwargs = _build_thinking_kwargs(self.protocol, thinking_config)
        for key, value in thinking_kwargs.items():
            kwargs.setdefault(key, value)
        return self.backend_cls(**kwargs)

    def model_info(
        self, model_name: str, config: BackendConfig | None = None,
    ) -> ModelInfo | None:
        """Decline: built-in model metadata lives in the static registry."""
        return None


class FailoverAdapter:
    """Adapter for the composite failover backend.

    Unlike simple backends, failover consumes the raw ``models`` kwarg to
    build its children through the public factory, so ``create()`` forwards
    the kwargs untouched; leftover meta-params are filtered inside
    :func:`_create_failover` (preserving the historical behaviour).
    """

    name = "failover"

    def matches(self, config: BackendConfig) -> bool:
        """Serve only ``backend_type == "failover"``."""
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> BaseBackend:
        """Delegate to the failover constructor (children built lazily)."""
        return _create_failover(**config.kwargs)

    def model_info(
        self, model_name: str, config: BackendConfig | None = None,
    ) -> ModelInfo | None:
        """Decline: failover delegates capability queries to its primary."""
        return None


# ---------------------------------------------------------------------------
# Built-in adapters -- same names and same order as the former hard-coded
# ``backend_map`` (registration order is dispatch precedence).
# ---------------------------------------------------------------------------

BUILTIN_ADAPTERS: tuple[Any, ...] = (
    # The four wire protocols.  Vendor-specific backends are declared as
    # ProviderProfile data in the product layer and registered at import
    # time by the host product's provider registration entry point.
    SimpleBackendAdapter("openai", OpenAIBackend, protocol="openai-responses"),
    SimpleBackendAdapter("anthropic", AnthropicBackend, protocol="anthropic"),
    SimpleBackendAdapter("google", GoogleBackend, protocol="google"),
    SimpleBackendAdapter(
        "openai_compatible", OpenAICompatibleBackend, protocol="openai-chat"
    ),
    SimpleBackendAdapter(
        "anthropic_compatible", AnthropicBackend, protocol="anthropic"
    ),
    SimpleBackendAdapter("google_compatible", GoogleBackend, protocol="google"),
    FailoverAdapter(),
    SimpleBackendAdapter("router", RouterBackend, protocol=""),
)
