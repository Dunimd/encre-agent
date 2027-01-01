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

__doc__ = """Provider profiles -- declarative configuration on top of the four protocols.

The base layer ships exactly four wire-protocol adapters (OpenAI Responses,
OpenAI Chat, Anthropic Messages, Google Gemini).  Everything a concrete
vendor needs on top of a protocol is expressed as a :class:`ProviderProfile`
value owned by the product layer, not as a new backend class.

The schema is deliberately broad: a profile only declares the protocol, the
real endpoint, and the serialization/capability switches the endpoint
actually documents.  Fields a vendor does not provide stay at their empty
default.  No model identifiers, model aliases, preset model lists, or
model-name heuristics live here -- the model always comes from user
configuration.
"""

import hashlib
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

from encre.backends.adapter_api import BackendConfig
from encre.backends.openai_sse import (
    OPENAI_PROTOCOL_CHAT,
    OPENAI_PROTOCOL_RESPONSES,
    OpenAISSEBackend,
)
from encre.backends.registry import ModelInfo
from encre.logging_config import get_logger
from encre.utils.types import (
    AdaptiveThinking,
    BackendToolCall,
    EnabledThinking,
    ThinkingConfig,
)

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Strict tool-schema support (opt-in through ``ProviderProfile``)
# ---------------------------------------------------------------------------
# Some OpenAI-compatible endpoints validate tool schemas more strictly than
# the OpenAI default: top-level ``parameters`` must be an object, every
# property must be required, ``additionalProperties`` must be false, and tool
# names are limited to ``^[a-zA-Z0-9_-]{1,64}$``.  The helpers below implement
# that generic normalization; they are activated by ``strict_tool_schema``.

_SUPPORTED_SCHEMA_KEYWORDS: frozenset[str] = frozenset(
    {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "enum",
        "anyOf",
        "allOf",
        "oneOf",
        "$ref",
        "$def",
        "description",
        "title",
        "default",
        "pattern",
        "format",
        "const",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
    }
)


def _normalize_tool_schema(schema: Any) -> Any:
    """Strip unsupported JSON Schema keywords and close object schemas."""
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in _SUPPORTED_SCHEMA_KEYWORDS:
            continue
        if key in ("properties", "items"):
            if isinstance(value, dict):
                out[key] = {k: _normalize_tool_schema(v) for k, v in value.items()}
            else:
                out[key] = value
        elif key in ("anyOf", "allOf", "oneOf"):
            if isinstance(value, list):
                out[key] = [_normalize_tool_schema(v) for v in value]
            else:
                out[key] = value
        else:
            out[key] = value
    if out.get("type") == "object" and "properties" in out:
        required = set(out.get("required", []))
        required.update(out["properties"].keys())
        out["required"] = sorted(required)
        out.setdefault("additionalProperties", False)
    return out


_TOOL_NAME_PATTERN = re.compile(r"[^a-zA-Z0-9_-]")


def _sanitize_tool_name(name: str) -> str:
    """Return a tool name matching ``^[a-zA-Z0-9_-]{1,64}$``."""
    original = str(name)
    sanitized = _TOOL_NAME_PATTERN.sub("_", original)[:64]
    if not sanitized:
        sanitized = "tool_" + hashlib.md5(original.encode()).hexdigest()[:8]
    return sanitized


def _resolve_tool_names(tools: list[dict[str, Any]] | None) -> dict[str, str]:
    """Build an injective ``sanitized -> original`` map for function tools."""
    remap: dict[str, str] = {}
    for tool in tools or []:
        if not isinstance(tool, dict) or tool.get("type") != "function":
            continue
        func = tool.get("function")
        if not isinstance(func, dict):
            continue
        original = str(func.get("name", ""))
        sanitized = _sanitize_tool_name(original)
        if sanitized in remap and remap[sanitized] != original:
            suffix = "_" + hashlib.md5(original.encode("utf-8")).hexdigest()[:8]
            candidate = sanitized[: 64 - len(suffix)] + suffix
            while candidate in remap:
                candidate = (
                    candidate[: 64 - len(suffix)]
                    + "_"
                    + hashlib.md5((original + candidate).encode("utf-8")).hexdigest()[:8]
                )
            sanitized = candidate
        remap[sanitized] = original
    return remap


def sanitize_tools(
    tools: list[dict[str, Any]],
    name_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Normalize tool definitions for endpoints with strict validation."""
    if name_map is None:
        name_map = _resolve_tool_names(tools)
    rename: dict[str, str] = {}
    for sanitized, original in name_map.items():
        rename.setdefault(original, sanitized)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        if tool.get("type") != "function":
            out.append(tool)
            continue
        func = tool.get("function", {})
        if not isinstance(func, dict):
            out.append(tool)
            continue
        original = str(func.get("name", ""))
        name = rename.get(original) or _sanitize_tool_name(original)
        if name in seen:
            continue
        seen.add(name)
        parameters = func.get("parameters")
        if isinstance(parameters, dict):
            parameters = _normalize_tool_schema(parameters)
        else:
            parameters = {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            }
        out.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": str(func.get("description", "")),
                    "parameters": parameters,
                },
            }
        )
    return out


# ---------------------------------------------------------------------------
# Declarative profile
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProviderProfile:
    """Declarative description of one vendor on top of a wire protocol.

    Only protocol-level facts belong here.  Model identifiers, aliases,
    preset model lists and per-model rules are intentionally absent: the
    model is always supplied by the caller's configuration.
    """

    name: str
    protocol: str
    base_url: str = ""
    docs: str = ""
    auth: str = "api_key"
    include_stream_usage: bool = True
    normalize_openai_url: bool = False
    multimodal_kinds: tuple[str, ...] = ("image",)
    thinking_mode: str = "none"
    thinking_effort: str = ""
    thinking_budget_key: str = ""
    context_window: int = 0
    drop_sampling: bool = False
    strip_history_reasoning: bool = False
    keep_tool_reasoning: bool = False
    strict_tool_schema: bool = False
    headers: tuple[tuple[str, str], ...] = ()
    request_extra: tuple[tuple[str, Any], ...] = ()
    supports_thinking: bool = True
    supports_prompt_caching: bool = False
    capabilities: tuple[tuple[str, bool], ...] = ()
    decision_dialect: str = "openai"
    decision_path: str = ""
    endpoint_paths: tuple[tuple[str, str], ...] = ()
    video_transport: str = "multipart"


def _normalize_openai_base_url(base_url: str) -> str:
    """Apply the OpenAI-compatible ``/v1`` normalization when requested."""
    value = (base_url or "").rstrip("/")
    value = value.removesuffix("/chat/completions").rstrip("/")
    if value and not value.endswith("/v1") and not re.search(r"/v\d+$", value):
        value = value + "/v1"
    return value


class ProfileBackend(OpenAISSEBackend):
    """OpenAI-protocol backend driven entirely by a :class:`ProviderProfile`."""

    def __init__(
        self,
        profile: ProviderProfile,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
        context_window: int = 0,
        thinking_configured: bool = False,
        **kwargs: Any,
    ) -> None:
        self.profile = profile
        # Whether the caller supplied an explicit ThinkingConfig.  Without
        # one the provider-native thinking parameter is omitted entirely:
        # the profile cannot know which model is configured, and guessing a
        # shape would risk a 400.
        self._thinking_configured = thinking_configured
        resolved_base_url = base_url or profile.base_url
        if profile.normalize_openai_url:
            resolved_base_url = _normalize_openai_base_url(resolved_base_url)
        headers = dict(kwargs.pop("extra_headers", None) or {})
        headers.update(dict(profile.headers))
        protocol = (
            OPENAI_PROTOCOL_RESPONSES
            if profile.protocol == OPENAI_PROTOCOL_RESPONSES
            else OPENAI_PROTOCOL_CHAT
        )
        super().__init__(
            api_key=api_key,
            base_url=resolved_base_url,
            model=model,
            protocol=protocol,
            extra_headers=headers,
            **kwargs,
        )
        self._context_window = context_window
        self._include_stream_usage = profile.include_stream_usage
        self.multimodal_input_kinds = frozenset(profile.multimodal_kinds)
        self._capability_map = dict(profile.capabilities)
        self.decision_dialect = profile.decision_dialect or "openai"
        self.decision_path = profile.decision_path
        self._endpoint_paths = dict(profile.endpoint_paths)
        self._video_transport = profile.video_transport or "multipart"

    # ── Capability flags ────────────────────────────────────────────────

    def _capability(self, name: str, default: bool) -> bool:
        value = self._capability_map.get(name)
        return default if value is None else bool(value)

    def _endpoint_path(self, key: str, default: str) -> str:
        """Return the profile-declared path override for one endpoint."""
        return self._endpoint_paths.get(key, default)

    def _video_request_transport(self) -> str:
        """Return the request encoding used by video generation jobs."""
        return self._video_transport

    def supports_thinking(self) -> bool:
        if not self.profile.supports_thinking:
            return False
        if (self.profile.thinking_mode or "none").strip().lower() == "none":
            return False
        return self._capability("supports_thinking", True)

    def supports_prompt_caching(self) -> bool:
        if self.profile.supports_prompt_caching:
            return True
        return self._capability("supports_prompt_caching", False)

    def supports_image_generation(self) -> bool:
        return self._capability("supports_image_generation", super().supports_image_generation())

    def supports_image_edit(self) -> bool:
        return self._capability("supports_image_edit", super().supports_image_edit())

    def supports_image_variation(self) -> bool:
        return self._capability("supports_image_variation", super().supports_image_variation())

    def supports_embeddings(self) -> bool:
        return self._capability("supports_embeddings", super().supports_embeddings())

    def supports_moderation(self) -> bool:
        return self._capability("supports_moderation", super().supports_moderation())

    def supports_files(self) -> bool:
        return self._capability("supports_files", super().supports_files())

    def supports_batch(self) -> bool:
        return self._capability("supports_batch", super().supports_batch())

    def supports_fine_tuning(self) -> bool:
        return self._capability("supports_fine_tuning", super().supports_fine_tuning())

    def supports_realtime(self) -> bool:
        return self._capability("supports_realtime", super().supports_realtime())

    def supports_responses_api(self) -> bool:
        return self._capability("supports_responses_api", super().supports_responses_api())

    def supports_native_compaction(self) -> bool:
        return (
            self.protocol == OPENAI_PROTOCOL_RESPONSES
            and self._capability("supports_native_compaction", False)
            and not getattr(self, "_native_compaction_unavailable", False)
        )

    def supports_audio_transcription(self) -> bool:
        return self._capability("supports_audio_transcription", super().supports_audio_transcription())

    def supports_audio_translation(self) -> bool:
        return self._capability("supports_audio_translation", super().supports_audio_translation())

    def supports_text_to_speech(self) -> bool:
        return self._capability("supports_text_to_speech", super().supports_text_to_speech())

    def supports_video_generation(self) -> bool:
        return self._capability("supports_video_generation", super().supports_video_generation())

    def supports_rerank(self) -> bool:
        return self._capability("supports_rerank", super().supports_rerank())

    def supports_decisions(self) -> bool:
        return self._capability("supports_decisions", super().supports_decisions())

    # ── Context window ──────────────────────────────────────────────────

    def context_window_size(self) -> int:
        """Resolve the context window without any built-in model table."""
        if self._context_window > 0:
            return self._context_window
        try:
            from encre.backends.registry import resolve_model_info

            info = resolve_model_info(self.model, provider=self.profile.name)
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception:
            logger.debug("context window lookup failed", exc_info=True)
        if self.profile.context_window > 0:
            return self.profile.context_window
        return super().context_window_size()

    # ── Thinking parameter ──────────────────────────────────────────────

    def _thinking_request_param(self) -> dict[str, Any] | None:
        """Build the provider-native thinking parameter from the profile mode."""
        if not self._thinking_configured:
            return None
        mode = (self.profile.thinking_mode or "none").strip().lower()
        if mode == "none":
            return None
        effort = self.reasoning_effort or self.profile.thinking_effort
        if mode == "envelope":
            return {
                "thinking": {
                    "type": "enabled" if self.thinking_enabled else "disabled",
                }
            }
        if mode == "envelope_force_on":
            return {"thinking": {"type": "enabled"}}
        if mode == "envelope_effort":
            result: dict[str, Any] = {
                "thinking": {
                    "type": "enabled" if self.thinking_enabled else "disabled",
                }
            }
            if effort:
                result["reasoning_effort"] = effort
            return result
        if mode == "enable":
            result = {"enable_thinking": bool(self.thinking_enabled)}
            budget = int(getattr(self, "thinking_budget", 0) or 0)
            if self.thinking_enabled and budget > 0 and self.profile.thinking_budget_key:
                result[self.profile.thinking_budget_key] = budget
            return result
        if mode == "enable_true_only":
            return {"enable_thinking": True} if self.thinking_enabled else None
        if mode == "reasoning":
            body: dict[str, Any] = {"enabled": bool(self.thinking_enabled)}
            if effort:
                body["effort"] = effort
            return {"reasoning": body}
        if mode == "effort":
            if not effort:
                return None
            return {"reasoning_effort": effort}
        return None

    # ── Request building ────────────────────────────────────────────────

    def _build_request_data(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
    ) -> dict[str, Any]:
        if tools and self.profile.strict_tool_schema:
            name_map = getattr(self, "_tool_name_remap_source", None)
            tools = sanitize_tools(tools, name_map)
        data = super()._build_request_data(
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
        )
        if self.profile.drop_sampling:
            data.pop("temperature", None)
            data.pop("top_p", None)
        if self.profile.strip_history_reasoning:
            cleaned: list[dict[str, Any]] = []
            for msg in data.get("messages", []):
                if (
                    isinstance(msg, dict)
                    and msg.get("role") == "assistant"
                    and "reasoning_content" in msg
                ):
                    msg = {k: v for k, v in msg.items() if k != "reasoning_content"}
                cleaned.append(msg)
            data["messages"] = cleaned
        for key, value in self.profile.request_extra:
            data.setdefault(key, value)
        return data

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[Any]:
        """Stream events, restoring original tool names after strict sanitizing."""
        if not self.profile.strict_tool_schema:
            async for event in super().chat(messages, tools=tools, **kwargs):
                yield event
            return
        full_map = _resolve_tool_names(tools)
        self._tool_name_remap_source = full_map
        self._tool_name_remap = {
            sanitized: original
            for sanitized, original in full_map.items()
            if sanitized != original
        }
        async for event in super().chat(messages, tools=tools, **kwargs):
            if isinstance(event, BackendToolCall) and self._tool_name_remap:
                original = self._tool_name_remap.get(event.name)
                if original:
                    event = BackendToolCall(
                        id=event.id, name=original, arguments=event.arguments
                    )
            yield event

    # ── History finalization ────────────────────────────────────────────

    def finalize_history(
        self,
        messages: list[dict[str, Any]],
        session: Any = None,
    ) -> list[dict[str, Any]] | None:
        """Finalize assistant reasoning once at the tool-loop boundary.

        Only profiles that declare ``keep_tool_reasoning`` run this pass:
        reasoning on assistants that carry ``tool_calls`` must be passed
        back, while reasoning on plain assistants is dropped so the context
        stays byte-stable.  Sessions built by older builds may have lost the
        tool-call reasoning from their compacted view; when ``session`` is
        given those messages are healed from the active branch.
        """
        if not self.profile.keep_tool_reasoning:
            return None

        cleaned: list[dict[str, Any]] | None = None

        if session is not None:
            branch_by_seq: dict[int, dict[str, Any]] | None = None
            for idx, msg in enumerate(messages):
                if not isinstance(msg, dict):
                    continue
                if msg.get("role") != "assistant" or not msg.get("tool_calls"):
                    continue
                if msg.get("reasoning_content"):
                    continue
                seq = msg.get("seq_in_branch")
                if not isinstance(seq, int):
                    continue
                if branch_by_seq is None:
                    try:
                        branch_msgs = session.get_branch_messages(session.active_branch_id)
                    except Exception:
                        branch_msgs = []
                    branch_by_seq = {
                        m["seq_in_branch"]: m
                        for m in branch_msgs
                        if isinstance(m, dict) and isinstance(m.get("seq_in_branch"), int)
                    }
                original = branch_by_seq.get(seq)
                reasoning = original.get("reasoning_content") if original else None
                if isinstance(reasoning, str) and reasoning:
                    if cleaned is None:
                        cleaned = [dict(m) if isinstance(m, dict) else m for m in messages]
                    cleaned[idx]["reasoning_content"] = reasoning

        for idx, msg in enumerate(messages):
            if not isinstance(msg, dict):
                continue
            if msg.get("role") != "assistant" or msg.get("tool_calls"):
                continue
            if "reasoning_content" not in msg:
                continue
            if cleaned is None:
                cleaned = [dict(m) if isinstance(m, dict) else m for m in messages]
            cleaned[idx] = {
                k: v for k, v in cleaned[idx].items() if k != "reasoning_content"
            }
        return cleaned


def build_thinking_kwargs(profile: ProviderProfile, config: ThinkingConfig | None) -> dict[str, Any]:
    """Translate a :class:`ThinkingConfig` into constructor kwargs.

    The profile supplies the provider's thinking *shape* at request time;
    this helper only forwards the generic toggle/level/budget values the
    base backend understands.
    """
    if config is None:
        return {}
    enabled = bool(getattr(config, "enabled", True))
    level = getattr(config, "level", "") or ""
    budget = 0
    if isinstance(config, AdaptiveThinking):
        budget = int(config.max_tokens or 0)
    elif isinstance(config, EnabledThinking):
        budget = int(config.budget_tokens or 0)
    result: dict[str, Any] = {"thinking_enabled": enabled}
    if level:
        result["reasoning_effort"] = level
    if budget > 0:
        result["thinking_budget"] = budget
    return result


class ProfileAdapter:
    """Adapter that constructs a :class:`ProfileBackend` from its profile."""

    def __init__(self, profile: ProviderProfile) -> None:
        self.name = profile.name
        self.profile = profile

    def matches(self, config: BackendConfig) -> bool:
        return config.backend_type == self.name

    def create(self, config: BackendConfig) -> ProfileBackend:
        kwargs = dict(config.kwargs)
        kwargs.pop("models", None)
        thinking_config: ThinkingConfig | None = kwargs.pop("thinking_config", None)
        kwargs.setdefault("thinking_configured", thinking_config is not None)
        for key, value in build_thinking_kwargs(self.profile, thinking_config).items():
            kwargs.setdefault(key, value)
        return ProfileBackend(self.profile, **kwargs)

    def model_info(
        self,
        model_name: str,
        config: BackendConfig | None = None,
    ) -> ModelInfo | None:
        """Decline: model metadata comes from the user's registry, not profiles."""
        return None


__all__ = [
    "ProfileAdapter",
    "ProfileBackend",
    "ProviderProfile",
    "build_thinking_kwargs",
    "sanitize_tools",
]
