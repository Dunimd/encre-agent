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

__doc__ = """OpenAI-compatible backend -- generic adapter for any OpenAI-protocol API.

This is the catch-all adapter for endpoints that speak the OpenAI protocol
but are not covered by a :class:`~encre.backends.provider_profile.ProviderProfile`
(for example a self-hosted vLLM server).  It supports:

- SSE streaming with text, tool calls, and reasoning/thinking tokens
- Provider-specific reasoning content (``reasoning_content`` delta field)
- Context window sizing from explicit configuration or the user's registry
- Automatic URL normalisation (appends ``/v1`` if missing)

The adapter is model-agnostic: it carries no model catalog, default model,
or model-name heuristics.
"""

import re
from typing import Any

from encre.backends.openai_sse import OPENAI_PROTOCOL_RESPONSES, OpenAISSEBackend
from encre.logging_config import get_logger

logger = get_logger(__name__)


class OpenAICompatibleBackend(OpenAISSEBackend):
    """Generic backend for any OpenAI-compatible API endpoint.

    Works with any provider serving an OpenAI-compatible chat completions API.
    Supports reasoning/thinking tokens (``reasoning_content``) when the
    endpoint emits them.

    Configure with the provider's base URL and desired model name.

    Examples:
        - local server: ``base_url="http://localhost:8000/v1"``
        - hosted gateway: ``base_url="https://<gateway-host>/v1"``

    Args:
        api_key: API key for the provider.
        base_url: Base URL of the OpenAI-compatible API endpoint.
        model: Model name to use.  Empty by default; no built-in model is
            assumed.
        context_window: Optional explicit context window size override.
        **kwargs: Additional arguments passed to :class:`OpenAISSEBackend`.
    """

    #: Generic OpenAI-protocol endpoints follow the family default:
    #: Responses.  Chat-Completions-only relays must set
    #: ``ModelConfig.protocol = "openai-chat"`` explicitly.
    protocol_default = OPENAI_PROTOCOL_RESPONSES

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        context_window: int = 0,
        **kwargs: Any,
    ) -> None:
        # Normalise the base URL: many providers use /v1, but users may omit it
        # -- and some users paste the full chat-completions endpoint.  Strip a
        # trailing ``/chat/completions`` first so the path is not doubled (the
        # request layer appends ``/chat/completions`` itself); only then decide
        # whether ``/v1`` needs to be added.
        base_url = (base_url or "").rstrip("/")
        base_url = base_url.removesuffix("/chat/completions").rstrip("/")
        if base_url and not base_url.endswith("/v1") and not re.search(r"/v\d+$", base_url):
            base_url = base_url + "/v1"
        super().__init__(api_key=api_key, base_url=base_url, model=model, **kwargs)
        self._context_window = context_window

    # ── Capabilities ──────────────────────────────────────────────────

    def supports_native_compaction(self) -> bool:
        """Probe ``/responses/compact`` lazily on Responses-compatible servers.

        Local vLLM Agentic API and compatible gateways expose the OpenAI
        standalone compaction endpoint; plain Responses servers do not.  The
        first compaction attempt is allowed for Responses-protocol endpoints,
        and a 404/405/501 response flips ``_native_compaction_unavailable`` so
        later compactions fall straight back to the local summariser.
        """
        return (
            self.protocol == OPENAI_PROTOCOL_RESPONSES
            and not getattr(self, "_native_compaction_unavailable", False)
        )

    def _thinking_request_param(self) -> dict[str, Any] | None:
        """Generic OpenAI-compatible endpoints only forward ``reasoning_effort``.

        The base :meth:`OpenAISSEBackend._thinking_request_param` defaults to
        a provider envelope that only a handful of endpoints accept.  Unknown third-party
        routers often reject it with HTTP 400.  Because this class is the
        catch-all for "looks like OpenAI but isn't a known provider", the
        safe default is to omit the thinking envelope and only forward an
        explicitly configured effort.
        """
        if not self.thinking_enabled:
            return None
        if self.reasoning_effort:
            return {"reasoning_effort": self.reasoning_effort}
        return None

    # ── Context window ──────────────────────────────────────────────────

    def context_window_size(self) -> int:
        """Return the context window size for this model.

        Resolution order: explicitly configured value, the user's model
        registry, then the protocol default.  No model-name heuristics are
        used.
        """
        if self._context_window > 0:
            return self._context_window
        try:
            from encre.backends.registry import resolve_model_info

            info = resolve_model_info(self.model, provider="openai")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception:
            logger.debug("context window lookup failed", exc_info=True)
        return super().context_window_size()
