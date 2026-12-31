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
Model metadata registry -- user-supplied model info.

This module provides two mechanisms for resolving model metadata:

1. :class:`BackendRegistry` -- a dynamic, thread-safe registry that maps model
   names to :class:`ModelInfo` dataclass instances.  The registry starts empty;
   models are registered at runtime by configuration or the product layer.

2. :func:`resolve_model_info` -- a convenience function that checks the
   registry, then asks the registered backend adapters, and finally returns a
   neutral :class:`ModelInfo` record.

No built-in model or provider table is embedded: model names, aliases,
context windows, capabilities, and pricing must come from user configuration
or a registered adapter.  The dataclass field defaults are structural
fallbacks for arithmetic, never a claim about a specific vendor or model.
"""

import threading
from dataclasses import dataclass
from typing import Any


@dataclass
class ModelInfo:
    """Metadata for a single LLM model.

    This dataclass stores all information needed by the agent loop to make
    decisions about context management, cost tracking, and capability detection.

    Attributes:
        name: Canonical model name as configured by the user.
        provider: Provider identifier as configured by the user.
        context_window: Maximum total tokens (input + output) the model supports.
        max_output_tokens: Maximum tokens the model can generate in one response.
        supports_tools: Whether the model supports function/tool calling.
        supports_thinking: Whether the model emits reasoning/thinking tokens.
        supports_images: Whether the model accepts image inputs.
        supports_prompt_caching: Whether prompt caching is available.
        supports_streaming: Whether streaming responses are supported.
        aliases: Alternative names that resolve to this model.
        pricing_input_per_1m: Cost per 1M input tokens in USD.
        pricing_output_per_1m: Cost per 1M output tokens in USD.
        extra: Provider-specific metadata (e.g. ``{"thinking_budget": 32000}``).
    """

    name: str
    provider: str
    context_window: int = 128000
    max_output_tokens: int = 8192
    supports_tools: bool = True
    supports_thinking: bool = False
    supports_images: bool = False
    supports_prompt_caching: bool = False
    supports_streaming: bool = True
    aliases: list[str] | None = None
    pricing_input_per_1m: float = 0.0
    pricing_output_per_1m: float = 0.0
    extra: dict[str, Any] | None = None


class BackendRegistry:
    """Thread-safe registry for user-supplied model metadata.

    The registry starts empty: no built-in model list is embedded.  Model
    metadata is registered at runtime via :meth:`register` (config or the
    product layer) and resolved by exact name or alias.

    Thread safety is guaranteed by a :class:`threading.Lock` around all
    read-write operations.

    Typical usage::

        registry = BackendRegistry()
        registry.register(ModelInfo(name="<configured-model>", provider="<provider-id>"))
        info = registry.resolve("<configured-model>")
    """

    def __init__(self) -> None:
        """Initialise an empty registry."""
        self._models: dict[str, ModelInfo] = {}
        self._lock = threading.Lock()

    def register(self, model: ModelInfo) -> None:
        """Register a new model or update an existing one.

        Args:
            model: The :class:`ModelInfo` instance to register.  If a model
                with the same name already exists, it is overwritten.
        """
        with self._lock:
            self._models[model.name] = model
            if model.aliases:
                for alias in model.aliases:
                    self._models[alias] = model

    def resolve(self, model_name: str) -> ModelInfo | None:
        """Look up a model by name or alias.

        Args:
            model_name: The model name or alias to look up.

        Returns:
            The :class:`ModelInfo` if found, or ``None`` if the model is not
            registered.
        """
        with self._lock:
            return self._models.get(model_name)

    def unregister(self, model_name: str) -> None:
        """Remove a model from the registry.

        Args:
            model_name: The canonical name of the model to remove.
        """
        with self._lock:
            self._models.pop(model_name, None)

    def list_models(self) -> list[ModelInfo]:
        """Return a snapshot of all registered models.

        Returns:
            A list of :class:`ModelInfo` instances (deduplicated by canonical name).
        """
        seen: set[str] = set()
        result: list[ModelInfo] = []
        with self._lock:
            for _name, info in self._models.items():
                if info.name not in seen:
                    seen.add(info.name)
                    result.append(info)
        return result


# Global singleton registry instance.
REGISTRY = BackendRegistry()


def resolve_model_info(model_name: str, provider: str | None = None) -> ModelInfo:
    """Resolve model metadata from the registry, adapters, or a neutral record.

    Resolution order:

    1. the global :data:`REGISTRY` (exact name or alias);
    2. adapter enrichment -- a registered backend adapter may describe custom
       models (built-in adapters decline and return ``None``);
    3. a neutral :class:`ModelInfo` carrying only the supplied name/provider.

    No provider-level defaults are invented here: the base ships no built-in
    model or vendor table, so a model the caller did not describe keeps the
    dataclass structural defaults instead of guessed vendor values.

    Args:
        model_name: The model name to resolve.
        provider: Optional provider hint stored on the neutral record when
            nothing else resolves the model.

    Returns:
        A :class:`ModelInfo` instance.  Never ``None``.
    """
    # Try the registry first.
    info = REGISTRY.resolve(model_name)
    if info is not None:
        return info

    # Adapter enrichment (P1.2): a registered backend adapter may describe
    # custom models the static registry does not know.  Built-in adapters
    # decline (return None), so this is a no-op unless an embedder opted in
    # via register_backend_adapter.  Deferred import keeps the module graph
    # acyclic (adapter_registry composes the backend classes).
    from encre.backends.adapter_registry import default_registry

    adapter_info = default_registry.model_info(model_name)
    if adapter_info is not None:
        return adapter_info

    # Unknown model: return a neutral record with no vendor assumptions.
    return ModelInfo(name=model_name, provider=provider or "")
