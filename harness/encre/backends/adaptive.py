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

__doc__ = """Pre-call capability degradation planning (capability-matrix adaptive routing).

The kernel loop no longer assumes that every model supports tool calling, image
input, prompt caching, and streaming responses.  This module takes
:class:`~encre.backends.registry.ModelInfo` as its primary signal, and layers
the backend's own ``supports_*`` capability methods on top as a **stricter**
secondary constraint (the two are AND-combined: if either says no, the
capability is degraded).  Before a backend is actually called, a
:class:`CapabilityPlan` is computed that decides, per dimension:

- ``use_tools``: when False, no tools schema is sent to the backend.  The tool
  catalogue is instead compressed into a plain-text instruction and injected
  into the system prompt (see :func:`tool_intent_fallback`).
- ``use_vision``: when False, image references in messages are stripped and
  replaced with a text description (see :func:`apply_to_messages`).
- ``use_caching``: when False, no caching boundary is injected.
- ``use_streaming``: when False, the request is made non-streamingly.

Design constraint: this module **never raises**.  Any malformed or missing
input must degrade to a conservative plan, and every degraded dimension must
record its reason in :attr:`CapabilityPlan.reasons` so audits and debugging can
see exactly what was turned off and why.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from encre.backends.base import normalize_usage
from encre.backends.multimodal import IMAGE_PART_TYPES as _IMAGE_PART_TYPES
from encre.backends.registry import ModelInfo
from encre.logging_config import get_logger
from encre.utils.types import (
    BackendError,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
    BackendToolCallDelta,
)

logger = get_logger(__name__)

# Placeholder text written into a message when an image part has been stripped.
_IMAGE_OMITTED_TEXT = "[图片已省略：当前模型不支持图像输入]"

# Heading for the tool-intent block injected into the system prompt.
_TOOL_INTENT_HEADER = (
    "[工具意图说明] 当前模型不支持原生工具调用。若需要调用下列工具，"
    "请用文本明确表达意图，格式为："
    '<tool_call>{"name": "工具名", "arguments": { ... }}</tool_call>。'
)


@dataclass
class CapabilityPlan:
    """Four-axis degradation plan computed before a backend call.

    Attributes:
        use_tools: whether to send the tools schema to the backend.
        use_vision: whether messages are allowed to carry image references.
        use_caching: whether prompt-caching boundaries may be injected.
        use_streaming: whether the request should stream.
        reasons: per-degraded-dimension reason (dimension name -> explanation),
            retained for audit and troubleshooting.
    """

    use_tools: bool = True
    use_vision: bool = True
    use_caching: bool = True
    use_streaming: bool = True
    reasons: dict[str, str] = field(default_factory=dict)

    @property
    def degraded(self) -> bool:
        """Whether any dimension has been turned down."""
        return bool(self.reasons)


def _call_backend_flag(backend: Any, method_name: str) -> bool | None:
    """Safely ask a backend for one of its capability flags.

    Args:
        backend: the concrete backend instance; ``None`` means unavailable.
        method_name: a capability method name such as
            ``supports_tool_calling``.

    Returns:
        The boolean result when the method exists and is callable.
        ``None`` when the method is missing or the call raises -- treated as
        "no extra constraint", so that the ModelInfo-based decision stands on
        its own.
    """
    if backend is None:
        return None
    method = getattr(backend, method_name, None)
    if not callable(method):
        return None
    try:
        return bool(method())
    except Exception:
        return None


def compute_plan(
    model_info: ModelInfo | None,
    *,
    backend: Any = None,
    config: Any = None,
) -> CapabilityPlan:
    """Compute the pre-call degradation plan from the model capability matrix.

    Decision rules:

    1. ``ModelInfo`` is the primary signal (``supports_tools`` /
       ``supports_images`` / ``supports_prompt_caching`` /
       ``supports_streaming``).
    2. The backend's capability methods (``supports_tool_calling`` /
       ``supports_vision_input`` / ``supports_prompt_caching``) act as a
       stricter secondary constraint, AND-combined with the primary signal.
    3. When ``model_info`` is ``None`` we must not be blindly optimistic:
       tools / vision / caching are all degraded conservatively; streaming is
       kept (every current backend supports it).

    Args:
        model_info: current model metadata; pass ``None`` when unknown.
        backend: optional backend instance used to layer stricter capability
            constraints.
        config: optional configuration object; explicitly disabling prompt
            caching degrades the caching dimension as well.

    Returns:
        A :class:`CapabilityPlan`. This function never raises.
    """
    reasons: dict[str, str] = {}

    if model_info is None:
        # Unknown model -> conservative defaults: no tools, no images, and no
        # caching boundary. Streaming stays on (see rule 3 above).
        reasons["tools"] = "unknown model -> conservative default"
        reasons["vision"] = "unknown model -> conservative default"
        reasons["caching"] = "unknown model -> conservative default"
        plan = CapabilityPlan(
            use_tools=False,
            use_vision=False,
            use_caching=False,
            use_streaming=True,
            reasons=reasons,
        )
    else:
        name = getattr(model_info, "name", "") or "model"
        use_tools = bool(getattr(model_info, "supports_tools", False))
        use_vision = bool(getattr(model_info, "supports_images", False))
        use_caching = bool(getattr(model_info, "supports_prompt_caching", False))
        use_streaming = bool(getattr(model_info, "supports_streaming", True))
        if not use_tools:
            reasons["tools"] = f"model {name} does not support tool calling"
        if not use_vision:
            reasons["vision"] = f"model {name} does not support image input"
        if not use_caching:
            reasons["caching"] = f"model {name} does not support prompt caching"
        if not use_streaming:
            reasons["streaming"] = f"model {name} does not support streaming"
        plan = CapabilityPlan(
            use_tools=use_tools,
            use_vision=use_vision,
            use_caching=use_caching,
            use_streaming=use_streaming,
            reasons=reasons,
        )

    # Backend capability methods: a stricter secondary constraint (AND). A
    # dimension already degraded above keeps its original reason -- these
    # branches only fire while the plan still had the capability enabled.
    if _call_backend_flag(backend, "supports_tool_calling") is False and plan.use_tools:
        plan.use_tools = False
        plan.reasons["tools"] = "backend does not support tool calling"
    if _call_backend_flag(backend, "supports_vision_input") is False and plan.use_vision:
        plan.use_vision = False
        plan.reasons["vision"] = "backend does not support image input"
    if _call_backend_flag(backend, "supports_prompt_caching") is False and plan.use_caching:
        plan.use_caching = False
        plan.reasons["caching"] = "backend does not support prompt caching"

    # Config override: an explicit "disable prompt caching" setting degrades
    # the caching dimension too.
    if config is not None and not bool(getattr(config, "enable_prompt_caching", True)):
        if plan.use_caching:
            plan.use_caching = False
            plan.reasons["caching"] = "prompt caching disabled by config"

    # Explicit user enablement wins over a stale or absent capability table:
    # relays and self-hosted aliases routinely carry a vision model under a
    # name the registry has never seen, and validation already recorded
    # whether the endpoint accepted an image block.  Only a definitive probe
    # negative ("unsupported") vetoes here -- otherwise the user's toggle is
    # authoritative and stripping their images would be a silent downgrade.
    try:
        active_model = config.get_active_model() if config is not None else None
    except Exception:
        active_model = None
    if active_model is not None:
        model_caps = getattr(active_model, "capabilities", None) or {}
        capability_vision = str(
            model_caps.get("multimodal_input", "") or ""
        ).lower()
        declared_vision = bool(getattr(active_model, "multimodal", False)) or (
            capability_vision == "supported"
        )
        if capability_vision in ("supported", "unsupported"):
            probe_state = capability_vision
        else:
            probe_state = str(
                getattr(active_model, "multimodal_support", "unknown") or "unknown"
            )
        if declared_vision and probe_state != "unsupported" and not plan.use_vision:
            plan.use_vision = True
            plan.reasons.pop("vision", None)

    return plan


def apply_to_tools(
    tools: list[dict[str, Any]] | None,
    plan: CapabilityPlan,
) -> list[dict[str, Any]] | None:
    """Trim the tools schema according to the plan.

    When ``plan.use_tools`` is False, returns ``None`` so that no tools schema
    reaches the backend at all.
    """
    if not plan.use_tools:
        return None
    return tools


def apply_to_messages(
    messages: list[dict[str, Any]],
    plan: CapabilityPlan,
) -> list[dict[str, Any]]:
    """Strip image references from messages according to the plan.

    When ``plan.use_vision`` is False, OpenAI-style
    ``{"type": "image_url", ...}`` and Anthropic-style
    ``{"type": "image", "source": {...}}`` image parts are replaced with a
    text description (preserving alt / text / filename metadata). Returns a
    new message structure; does **not** mutate the input in place.
    """
    if plan.use_vision or not messages:
        return messages

    result: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            result.append(message)
            continue
        content = message.get("content")
        if not isinstance(content, list):
            result.append(message)
            continue
        new_content: list[Any] = []
        for part in content:
            if isinstance(part, dict) and _is_image_part(part):
                new_content.append({"type": "text", "text": _describe_image_part(part)})
            else:
                new_content.append(part)
        new_message = dict(message)
        new_message["content"] = new_content
        result.append(new_message)
    return result


def tool_intent_fallback(tool_payload: list[dict[str, Any]] | None) -> str:
    """Compress the tool catalogue into a plain-text instruction for the system prompt.

    When the tools dimension has been degraded off, the model still needs to
    know which tools exist and how to express a call as text. This reuses the
    shape returned by ``discovery.get_default_tools_payload(...)``
    (OpenAI-style ``{"type": "function", "function": {...}}`` or
    Anthropic-style ``{"name": ..., "description": ...}``) and renders each
    tool as "name + one-sentence purpose" (bare default specs whose
    description is only the tool name render as the name alone).

    Args:
        tool_payload: the active tool list; returns the empty string when
            empty.

    Returns:
        A plain-text instruction block to append to the end of the system
        prompt; ``""`` when there are no usable tools.
    """
    if not tool_payload:
        return ""

    lines: list[str] = []
    for item in tool_payload:
        name, description = _tool_name_and_description(item)
        if not name:
            continue
        summary = _first_sentence(description)
        if summary and summary != name:
            lines.append(f"- {name}: {summary}")
        else:
            lines.append(f"- {name}")
    if not lines:
        return ""

    return _TOOL_INTENT_HEADER + "\n" + "\n".join(lines)


def _is_image_part(part: dict[str, Any]) -> bool:
    """Whether a content part is an image reference."""
    if part.get("type") in _IMAGE_PART_TYPES:
        return True
    # Fallback: some providers emit an image_url/source field without a type.
    if isinstance(part.get("image_url"), dict):
        return True
    source = part.get("source")
    if isinstance(source, dict) and source.get("type") in ("base64", "url"):
        return True
    return False


def expand_tool_images(messages: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Project the ``images`` side-key on tool messages into image content parts.

    :meth:`encre.session.Session.add_tool_result` stores screenshots produced by
    tools under the message's ``images`` side-key (``content`` stays a plain
    string, so frontend rendering, persistence, and compaction need no
    changes). When the backend request is being built, this function unfolds
    those side-keys into OpenAI-style ``image_url`` parts appended to the
    matching tool message's content. Vision degradation is applied afterwards
    by :func:`apply_to_messages`.

    Non-mutating: messages without an ``images`` side-key are returned as-is;
    messages with images produce a new dict.
    """
    if not messages:
        return messages
    out: list[Any] = []
    changed = False
    for message in messages:
        if not (isinstance(message, dict) and message.get("images")):
            out.append(message)
            continue
        content = message.get("content")
        blocks: list[Any] = []
        if isinstance(content, list):
            blocks.extend(content)
        elif content:
            blocks.append({"type": "text", "text": str(content)})
        for img in message.get("images") or []:
            if not isinstance(img, dict) or not img.get("data"):
                continue
            media = str(img.get("media_type") or "image/png")
            blocks.append({
                "type": "image_url",
                "image_url": {"url": f"data:{media};base64,{img['data']}"},
            })
        new_message = dict(message)
        new_message["content"] = blocks if blocks else content
        new_message.pop("images", None)
        out.append(new_message)
        changed = True
    return out if changed else messages


def relocate_tool_images(
    messages: list[dict[str, Any]] | None,
    keep_in_place: bool = False,
) -> list[dict[str, Any]] | None:
    """Re-home image parts inside tool messages per provider rules.

    When ``keep_in_place`` is True (Anthropic family) the messages are returned
    as-is. Otherwise image parts are moved into a synthetic user message placed
    **after the run of tool messages that produced them** -- multiple tool
    results within the same turn stay contiguous (which OpenAI requires for
    tool_call_id response ordering), while images sit immediately next to the
    tool result that produced them.

    Non-mutating: returns the input unchanged when there are no images,
    otherwise returns a new list.
    """
    if keep_in_place or not messages:
        return messages

    def _split_images(content: Any) -> tuple[list[Any], list[Any]]:
        images: list[Any] = []
        rest: list[Any] = []
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and _is_image_part(part):
                    images.append(part)
                else:
                    rest.append(part)
        return images, rest

    out: list[Any] = []
    changed = False
    pending: list[Any] = []

    def _flush() -> None:
        nonlocal pending, changed
        if pending:
            out.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": "[Screenshot attached to the tool result above]"},
                    *pending,
                ],
            })
            pending = []
            changed = True

    for message in messages:
        if isinstance(message, dict) and message.get("role") == "tool":
            images, rest = _split_images(message.get("content"))
            if images:
                new_message = dict(message)
                new_message["content"] = rest if rest else ""
                out.append(new_message)
                pending.extend(images)
                changed = True
            else:
                out.append(message)
            continue
        _flush()
        out.append(message)
    _flush()
    return out if changed else messages


def _describe_image_part(part: dict[str, Any]) -> str:
    """Render a stripped image part as a text description that keeps its metadata."""
    meta: list[str] = []
    for key in ("alt", "text", "filename", "name", "title"):
        value = part.get(key)
        if isinstance(value, str) and value.strip():
            meta.append(value.strip())

    source = part.get("image_url") if isinstance(part.get("image_url"), dict) else part.get("source")
    if isinstance(source, dict):
        url = source.get("url")
        if isinstance(url, str) and url:
            meta.append(_describe_url(url))
        media_type = source.get("media_type") or source.get("mime_type")
        if isinstance(media_type, str) and media_type:
            meta.append(media_type)

    if not meta:
        return _IMAGE_OMITTED_TEXT
    return f"{_IMAGE_OMITTED_TEXT}（{'，'.join(meta)}）"


def _describe_url(url: str) -> str:
    """Compress an image URL into a short description, avoiding inline base64."""
    if url.startswith("data:"):
        header = url.split(",", 1)[0]
        return f"内联图片数据（{header}）"
    if len(url) > 120:
        return url[:117] + "..."
    return url


def _tool_name_and_description(item: Any) -> tuple[str, str]:
    """Extract the name and description from an OpenAI- or Anthropic-style tool definition."""
    if not isinstance(item, dict):
        return "", ""
    function = item.get("function")
    if isinstance(function, dict):
        return str(function.get("name") or ""), str(function.get("description") or "")
    return str(item.get("name") or ""), str(item.get("description") or "")


def _first_sentence(text: str, limit: int = 120) -> str:
    """Compress a tool description to one sentence so it does not bloat the prompt."""
    text = " ".join(str(text).split())
    if not text:
        return ""
    for sep in ("。", ". ", "\n"):
        index = text.find(sep)
        if 0 <= index < limit:
            return text[: index + 1].strip()
    return text[:limit].strip()



class _EventKind(str, Enum):
    """Canonical stream-event names exposed to observers."""

    TEXT_DELTA = "text_delta"
    REASONING_DELTA = "reasoning_delta"
    TOOL_CALL_DELTA = "tool_call_delta"
    TOOL_CALL = "tool_call"
    USAGE = "usage"
    FINISH = "finish"
    ERROR = "error"


MODEL_EVENT_KINDS: dict[str, str] = {
    "BackendText": _EventKind.TEXT_DELTA.value,
    "BackendThinking": _EventKind.REASONING_DELTA.value,
    "BackendToolCallDelta": _EventKind.TOOL_CALL_DELTA.value,
    "BackendToolCall": _EventKind.TOOL_CALL.value,
    "BackendFinish": _EventKind.FINISH.value,
    "BackendError": _EventKind.ERROR.value,
}


def event_kind(event: Any) -> str:
    """Return the canonical kind name for a backend stream event."""
    return MODEL_EVENT_KINDS.get(type(event).__name__, "unknown")


def _event_to_dict(event: Any) -> dict[str, Any]:
    """Project a backend stream event onto its stable digest shape."""
    if isinstance(event, BackendText):
        return {"kind": "text_delta", "text": event.text}
    if isinstance(event, BackendThinking):
        return {
            "kind": "reasoning_delta",
            "text": event.text,
            "signature_delta": event.signature_delta or "",
        }
    if isinstance(event, BackendToolCallDelta):
        return {
            "kind": "tool_call_delta",
            "index": event.index,
            "key": event.key,
            "value": event.value,
        }
    if isinstance(event, BackendToolCall):
        return {
            "kind": "tool_call",
            "id": event.id,
            "name": event.name,
            "arguments": event.arguments,
        }
    if isinstance(event, BackendFinish):
        return {
            "kind": "finish",
            "reason": event.reason,
            "usage": normalize_usage(event.usage),
        }
    if isinstance(event, BackendError):
        return {
            "kind": "error",
            "error": event.error,
            "code": event.code,
            "category": event.category,
            "retryable": event.retryable,
            "retry_after": event.retry_after,
        }
    return {"kind": "unknown", "type": type(event).__name__}


def _event_digest_bytes(event: Any) -> bytes:
    """Return the canonical, newline-terminated bytes of one event."""
    try:
        rendered = json.dumps(
            _event_to_dict(event),
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )
    except (TypeError, ValueError, RecursionError):
        rendered = repr(event)
    return (rendered + "\n").encode("utf-8")


def fingerprint_payload(payload: Any) -> str:
    """Return a stable SHA-256 digest for any JSON-like payload."""
    try:
        rendered = json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )
    except (TypeError, ValueError, RecursionError):
        rendered = repr(payload)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def fingerprint_request(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    params: dict[str, Any],
) -> str:
    """Content-addressed fingerprint for one model request."""
    return fingerprint_payload(
        {
            "messages": messages,
            "tools": tools or [],
            "params": params,
        }
    )


@dataclass(frozen=True)
class ModelCapabilities:
    """Negotiated capability matrix for the active model.

    Attributes:
        tool_calling: native tool/function calling is usable.
        structured_output: provider-native JSON/structured output is usable.
        parallel_tool_calls: multiple tool calls may be emitted in one turn.
        prompt_cache: prompt-cache boundaries may be sent.
        reasoning: reasoning / thinking deltas are expected.
        vision: image content parts are accepted.
        audio: audio input is accepted.
        streaming: streaming transport is available.
        context_window: maximum context tokens (0 when unknown).
        max_output_tokens: maximum output tokens (0 when unknown).
        reasons: dimension -> degradation reason for audit.
    """

    tool_calling: bool = False
    structured_output: bool = False
    parallel_tool_calls: bool = False
    prompt_cache: bool = False
    reasoning: bool = False
    vision: bool = False
    audio: bool = False
    streaming: bool = True
    context_window: int = 0
    max_output_tokens: int = 0
    reasons: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialise the capability matrix for events and telemetry."""
        return asdict(self)


def _backend_flag(backend: Any, method_name: str) -> bool | None:
    """Ask *backend* for an optional boolean capability flag (method or bool attr)."""
    if backend is None:
        return None
    method = getattr(backend, method_name, None)
    if isinstance(method, bool):
        return method
    if not callable(method):
        return None
    try:
        return bool(method())
    except Exception:
        return None


def _model_extra_flag(model_info: Any, key: str) -> bool | None:
    """Read an optional capability flag from ``ModelInfo.extra``."""
    if model_info is None:
        return None
    extra = getattr(model_info, "extra", None)
    if not isinstance(extra, dict) or key not in extra:
        return None
    try:
        return bool(extra.get(key))
    except Exception:
        return None


def negotiate_capabilities(
    model_info: Any = None,
    *,
    backend: Any = None,
    config: Any = None,
    plan: CapabilityPlan | None = None,
) -> ModelCapabilities:
    """Negotiate the effective capability matrix for one model call.

    The adaptive four-axis :class:`CapabilityPlan` remains the single
    degradation authority; this function layers the additional model-era
    dimensions (structured output, parallel tool calls, reasoning, audio) on
    top.  It never raises: unknown inputs degrade conservatively.
    """
    reasons: dict[str, str] = {}
    try:
        if plan is None:
            plan = compute_plan(model_info, backend=backend, config=config)
    except Exception:
        plan = CapabilityPlan(
            use_tools=False,
            use_vision=False,
            use_caching=False,
            use_streaming=True,
            reasons={"plan": "capability plan failed -> conservative default"},
        )
    reasons.update(dict(plan.reasons or {}))

    structured = _model_extra_flag(model_info, "supports_structured_output")
    backend_structured = _backend_flag(backend, "supports_structured_output")
    if structured is None and backend_structured is not None:
        structured = backend_structured
    parallel = _model_extra_flag(model_info, "supports_parallel_tool_calls")
    backend_parallel = _backend_flag(backend, "supports_parallel_tool_calls")
    if parallel is None and backend_parallel is not None:
        parallel = backend_parallel
    audio = _model_extra_flag(model_info, "supports_audio")
    backend_audio = _backend_flag(backend, "supports_audio_input")
    if audio is None and backend_audio is not None:
        audio = backend_audio
    if audio is None and backend is not None:
        kinds = getattr(backend, "multimodal_input_kinds", None)
        if isinstance(kinds, (set, frozenset, tuple, list)):
            audio = "audio" in kinds

    if model_info is not None and bool(getattr(model_info, "supports_thinking", False)):
        reasoning = True
    else:
        reasoning = bool(_backend_flag(backend, "supports_thinking") is True)
    if not reasoning:
        reasons.setdefault("reasoning", "model/backend does not declare reasoning output")
    # Structured output is orthogonal to tool calling (SPEC H.1): a model that
    # cannot call tools may still natively emit schema-constrained JSON.
    if not plan.use_tools:
        parallel = False
    elif structured is None:
        structured = False
        reasons.setdefault("structured_output", "capability not declared")
    if not plan.use_tools or parallel is None:
        if plan.use_tools:
            reasons.setdefault("parallel_tool_calls", "capability not declared")
        parallel = False
    if audio is None:
        audio = False
        reasons.setdefault("audio", "capability not declared")

    context_window = 0
    max_output_tokens = 0
    if model_info is not None:
        try:
            context_window = int(getattr(model_info, "context_window", 0) or 0)
            max_output_tokens = int(getattr(model_info, "max_output_tokens", 0) or 0)
        except (TypeError, ValueError):
            context_window = 0
            max_output_tokens = 0
    if context_window <= 0 and backend is not None:
        method = getattr(backend, "context_window_size", None)
        if callable(method):
            try:
                context_window = int(method() or 0)
            except Exception:
                context_window = 0

    return ModelCapabilities(
        tool_calling=bool(plan.use_tools),
        structured_output=bool(structured),
        parallel_tool_calls=bool(parallel),
        prompt_cache=bool(plan.use_caching),
        reasoning=bool(reasoning),
        vision=bool(plan.use_vision),
        audio=bool(audio),
        streaming=bool(plan.use_streaming),
        context_window=max(0, context_window),
        max_output_tokens=max(0, max_output_tokens),
        reasons=reasons,
    )

__all__ = [
    "CapabilityPlan",
    "apply_to_messages",
    "apply_to_tools",
    "compute_plan",
    "tool_intent_fallback",
    "MODEL_EVENT_KINDS",
    "ModelCapabilities",
    "event_kind",
    "fingerprint_payload",
    "fingerprint_request",
    "negotiate_capabilities",
]
