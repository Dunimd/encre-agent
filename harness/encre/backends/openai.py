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

__doc__ = """OpenAI protocol adapter -- Responses API and Chat Completions.

This module implements the OpenAI wire protocol only.  It carries no model
catalog, default model, pricing table, or model-name heuristics: the model
is always supplied by the caller's configuration, and model metadata comes
from the user's :class:`~encre.backends.registry.BackendRegistry`.

This backend extends :class:`OpenAISSEBackend` and inherits all SSE
streaming, tool call buffering, and non-stream fallback logic.  The only
customisation is the default API endpoint (``https://api.openai.com/v1``).
"""

from typing import Any

from encre.backends.openai_sse import OPENAI_PROTOCOL_RESPONSES, OpenAISSEBackend
from encre.backends.retry import DEFAULT_RETRY_CONFIG

from encre.logging_config import get_logger

logger = get_logger(__name__)


class OpenAIBackend(OpenAISSEBackend):
    """OpenAI backend for the Responses / Chat Completions protocol.

    The backend is model-agnostic: ``model`` defaults to an empty string and
    must be provided by the user's configuration.  Thinking is expressed as
    an optional ``reasoning_effort`` value; when no effort is configured the
    parameter is omitted so non-reasoning models are not sent an unknown
    field.
    """

    # OpenAI's API supports stream_options.include_usage.
    _include_stream_usage = True

    # The OpenAI family default is Responses; ``openai-chat`` must be
    # selected explicitly (ModelConfig.protocol).
    protocol_default = OPENAI_PROTOCOL_RESPONSES

    # The official Chat Completions API accepts PDF via a ``file`` content
    # part.  Audio input is model-specific, so it stays out of the
    # declaration rather than risking a 400 on a text-only model.
    multimodal_input_kinds = frozenset({"image", "pdf"})

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        **kwargs: Any,
    ) -> None:
        """Initialise the OpenAI backend.

        Args:
            api_key: OpenAI API key.  If empty, falls back to the
                ``OPENAI_API_KEY`` environment variable (handled by the caller).
            base_url: Custom API base URL.  Defaults to
                ``https://api.openai.com/v1``.
            model: Model name supplied by the caller.  Empty by default; no
                built-in model is assumed.
            **kwargs: Additional arguments passed to :class:`OpenAISSEBackend`.
        """
        if not base_url:
            base_url = "https://api.openai.com/v1"
        retry_config = kwargs.pop("retry_config", DEFAULT_RETRY_CONFIG)
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            model=model,
            retry_config=retry_config,
            **kwargs,
        )

    # ── Capabilities ──────────────────────────────────────────────────
    # Only the native OpenAI backend inherits these defaults; generic
    # OpenAI-compatible profiles opt in per endpoint in provider_catalog.

    def supports_image_generation(self) -> bool:
        return True

    def supports_image_edit(self) -> bool:
        return True

    def supports_image_variation(self) -> bool:
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_moderation(self) -> bool:
        return True

    def supports_files(self) -> bool:
        return True

    def supports_batch(self) -> bool:
        return True

    def supports_fine_tuning(self) -> bool:
        return True

    def supports_responses_api(self) -> bool:
        return True

    def supports_native_compaction(self) -> bool:
        """OpenAI's ``/responses/compact`` exists on the Responses protocol."""
        return (
            self.protocol == OPENAI_PROTOCOL_RESPONSES
            and not getattr(self, "_native_compaction_unavailable", False)
        )

    def supports_realtime(self) -> bool:
        return True

    def supports_audio_transcription(self) -> bool:
        return True

    def supports_audio_translation(self) -> bool:
        return True

    def supports_text_to_speech(self) -> bool:
        return True

    def supports_video_generation(self) -> bool:
        return True

    def supports_decisions(self) -> bool:
        return True

    # ── Overrides ─────────────────────────────────────────────────────

    def _thinking_request_param(self) -> dict[str, Any] | None:
        """Return ``reasoning_effort`` only when the user configured one.

        The protocol itself has no model knowledge, so the parameter is
        omitted unless thinking is enabled *and* an effort level is set.
        """
        if not self.thinking_enabled or not self.reasoning_effort:
            return None
        return {"reasoning_effort": self.reasoning_effort}

    def context_window_size(self) -> int:
        """Return the context window from the user's model registry.

        No built-in model table is consulted.  When the registry has no
        entry the protocol default is used; an explicit per-model
        ``context_window`` is applied by the factory afterwards.
        """
        try:
            from encre.backends.registry import resolve_model_info

            info = resolve_model_info(self.model, provider="openai")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception as exc:
            logger.debug("context_window lookup failed for openai backend: %s", exc)
        return super().context_window_size()
