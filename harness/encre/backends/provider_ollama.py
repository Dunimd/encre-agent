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

__doc__ = """Ollama backend -- locally-hosted models via the Ollama API.

Ollama is a local model runner. It exposes an OpenAI-compatible API at
``http://localhost:11434/v1`` plus a native API used here to discover the
loaded model's real context length.

This backend extends :class:`OpenAISSEBackend`; the model is always supplied
by the caller's configuration (no built-in default).

Context window detection
------------------------
On the first ``chat()`` call, this backend queries Ollama's native
``/api/show`` endpoint to retrieve the model's actual ``context_length``
(``num_ctx`` parameter). The retrieved value is cached and returned by
``context_window_size()``. If the query fails, the conservative default
of 8192 is used.
"""

from collections.abc import AsyncGenerator
import re
from typing import Any

from encre import OpenAISSEBackend
from encre.logging_config import get_logger
from encre import BackendEvent

logger = get_logger(__name__)


class OllamaBackend(OpenAISSEBackend):
    """Ollama backend for locally-hosted open-source models.

    Connects to a local Ollama instance at ``http://localhost:11434/v1``
    (configurable via ``base_url``). Supports any model available in the
    local Ollama library.

    This backend inherits all SSE streaming, tool calling, and error handling
    from :class:`OpenAISSEBackend`, with the addition of dynamic context
    window detection via Ollama's native API.
    """

    DEFAULT_BASE_URL = "http://localhost:11434/v1"

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        **kwargs: Any,
    ) -> None:
        """Initialise the Ollama backend.

        Forwards to the parent backend with a default base URL, and
        initialises the context-window cache to an unknown state.

        Args:
            api_key: Not required for local Ollama (defaults to empty string).
            base_url: Custom API base URL. Defaults to
                ``http://localhost:11434/v1``.
            model: Model name supplied by the caller. Must be a model that
                has been pulled into the local Ollama instance.
            **kwargs: Additional arguments passed to :class:`OpenAISSEBackend`.
        """
        if not base_url:
            base_url = self.DEFAULT_BASE_URL
        base_url = base_url.strip().rstrip("/")
        base_url = base_url.removesuffix("/chat/completions").rstrip("/")
        if base_url and not re.search(r"/v\d+$", base_url):
            base_url = f"{base_url}/v1"
        super().__init__(api_key=api_key, base_url=base_url, model=model, **kwargs)
        self._context_window_cache: int | None = None

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
    ) -> AsyncGenerator[BackendEvent]:
        """Send a chat completion request, fetching model info first if needed.

        On the first call, queries Ollama for the model's real context
        window before delegating the actual request to the parent backend.
        The ``cache_edits_state`` argument is forwarded only when set.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions.
            tool_choice: Tool selection strategy.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: If True (default), streams the response.
            enable_caching: Whether to enable prompt caching.
            cache_edits_state: Optional cache edit state forwarded to the
                parent backend.

        Yields:
            Events from the parent backend.
        """
        if self._context_window_cache is None:
            await self._fetch_model_context_window()
        _chat_kwargs: dict[str, Any] = {
            "messages": messages,
            "tools": tools,
            "tool_choice": tool_choice,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
            "enable_caching": enable_caching,
        }
        if cache_edits_state is not None:
            _chat_kwargs["cache_edits_state"] = cache_edits_state
        async for event in super().chat(**_chat_kwargs):
            yield event

    async def probe_context_window(self) -> int:
        """Query Ollama's /api/show for the real context length, then return it."""
        await self._fetch_model_context_window()
        return self.context_window_size()

    def context_window_size(self) -> int:
        """Return the context window size for the loaded model.

        Returns the cached value discovered from Ollama, or the conservative
        default of 8192 when detection has not run or failed.

        Returns:
            The context window size in tokens.
        """
        return self._context_window_cache or 8192

    async def _fetch_model_context_window(self) -> None:
        """Query Ollama's ``/api/show`` for the model's actual context length.

        Reads ``model_info.context_length`` from the show response and caches
        it. Any failure falls back to the 8192 default and caches that value
        so the query runs only once.
        """
        try:
            client = self._get_client()
            base = self.api_base_url.rstrip("/").removesuffix("/v1")
            resp = await client.post(
                f"{base}/api/show",
                json={"name": self.model},
            )
            if resp.status_code == 200:
                data = resp.json()
                ctx = (
                    data.get("model_info", {}).get("context_length", 0)
                    or data.get("model_info", {}).get(
                        f"{self.model}.context_length", 0
                    )
                )
                if ctx and ctx > 0:
                    self._context_window_cache = ctx
                    return
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        self._context_window_cache = 8192

    async def list_models(self) -> list[str]:
        """Fetch available models from the local Ollama instance.

        Queries Ollama's ``/api/tags`` endpoint and returns the sorted model
        names, falling back to the parent backend on any failure. Results
        are cached for five minutes per base URL.

        Returns:
            A sorted list of available model names.
        """
        import time
        now = time.time()
        cache_key = f"ollama:{self.api_base_url}"
        if (
            hasattr(self, "_models_cache")
            and hasattr(self, "_models_cache_ts")
            and cache_key == getattr(self, "_models_cache_key", "")
            and now - self._models_cache_ts < 300
        ):
            return self._models_cache  # type: ignore[attr-defined]

        try:
            client = self._get_client()
            base = self.api_base_url.rstrip("/").removesuffix("/v1")
            resp = await client.get(f"{base}/api/tags")
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", [])]
                models.sort()
            else:
                models = await super().list_models()
        except Exception:
            models = await super().list_models()

        self._models_cache = models
        self._models_cache_ts = now
        self._models_cache_key = cache_key
        return models

    # ── Multimodal/Extended API capability surface ──────────────────────
    # Ollama supports local embeddings, stateless Responses, OpenAI-compatible
    # audio endpoints, and the System One decision endpoint. It does NOT
    # support image generation/editing, moderation, files, batch, fine-tuning,
    # video generation, rerank, or realtime.

    decision_dialect = "systemone"

    def supports_image_generation(self) -> bool:
        return False

    def supports_image_edit(self) -> bool:
        return False

    def supports_image_variation(self) -> bool:
        return False

    def supports_embeddings(self) -> bool:
        return True

    def supports_moderation(self) -> bool:
        return False

    def supports_files(self) -> bool:
        return False

    def supports_batch(self) -> bool:
        return False

    def supports_fine_tuning(self) -> bool:
        return False

    def supports_responses_api(self) -> bool:
        return True

    def supports_realtime(self) -> bool:
        return False

    def supports_audio_transcription(self) -> bool:
        return True

    def supports_audio_translation(self) -> bool:
        return True

    def supports_text_to_speech(self) -> bool:
        return True

    def supports_video_generation(self) -> bool:
        return False

    def supports_rerank(self) -> bool:
        return False

    def supports_decisions(self) -> bool:
        return True


__all__ = ["OllamaBackend"]
