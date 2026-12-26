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

"""Model Gateway V1: the single model-call surface for the harness.

Every model request in the kernel crosses this gateway.  The gateway owns the
five model-sovereignty concerns that previously leaked into loop phases:

1. **Capability negotiation** -- :func:`negotiate_capabilities` turns the
   static :class:`~encre.backends.registry.ModelInfo`, the backend's own
   ``supports_*`` flags, the user config and the adaptive
   :class:`~encre.backends.adaptive.CapabilityPlan` into one
   :class:`ModelCapabilities` record.
2. **Unified stream events** -- the gateway re-emits the canonical
   :data:`~encre.utils.types.BackendEvent` union (text, reasoning, tool-call
   deltas, complete tool calls, finish/usage, error) without changing its
   shape, so provider wire differences stay below this layer.
3. **Unified errors** -- :class:`ModelErrorObservation` wraps the canonical
   :mod:`encre.errors` taxonomy (auth, rate limit, timeout, context overflow,
   content refusal, protocol error, budget) with a retryable flag and
   retry-after hint.  :class:`ModelCallError` carries that classification as
   an exception without losing it at UI boundaries.
4. **Unified budget** -- :class:`ModelBudget` accounts requests, tokens,
   optional USD cost and latency; :class:`ModelBudgetExceeded` is raised
   before a request that would breach a hard limit.
5. **Replayable recording** -- :class:`ModelRecorder` persists a
   content-addressed request fingerprint and response digest for every call
   so regressions can be replayed deterministically without storing raw
   prompts.

The gateway wraps any :class:`~encre.backends.base.BaseBackend` (or a
structural :class:`~encre.contracts.ports.ModelPort`) and never duplicates
provider logic.
"""

import hashlib
import json
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from encre.backends.adaptive import CapabilityPlan, compute_plan
from encre.backends.base import normalize_usage
from encre.errors import AgentError, ErrorCode, ErrorCategory, get_error_metadata
from encre.utils.types import (
    BackendError,
    BackendEvent,
    BackendFinish,
    BackendText,
    BackendThinking,
    BackendToolCall,
    BackendToolCallDelta,
)

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "MODEL_EVENT_KINDS",
    "ModelBudget",
    "ModelBudgetExceeded",
    "ModelCallError",
    "ModelCapabilities",
    "ModelErrorObservation",
    "ModelGateway",
    "ModelRecord",
    "ModelRecorder",
    "event_kind",
    "fingerprint_payload",
    "fingerprint_request",
    "negotiate_capabilities",
]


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


@dataclass(frozen=True)
class ModelErrorObservation:
    """Canonical classification of one model-call failure."""

    message: str
    code: str = ErrorCode.UNKNOWN.value
    category: str = ErrorCategory.UNKNOWN.value
    retryable: bool = True
    retry_after: float | None = None
    details: dict[str, Any] | None = None

    @property
    def error_code(self) -> ErrorCode:
        """Return the taxonomy enum member for :attr:`code`."""
        try:
            return ErrorCode(self.code)
        except ValueError:
            return ErrorCode.UNKNOWN

    def to_dict(self) -> dict[str, Any]:
        """Serialise to the canonical ``AgentError`` JSON shape."""
        return {
            "message": self.message,
            "code": self.code,
            "category": self.category,
            "retryable": self.retryable,
            "retry_after": self.retry_after,
            "details": self.details or {},
        }

    @classmethod
    def from_exception(
        cls,
        exc: BaseException,
        *,
        status_code: int | None = None,
        finish_reason: str | None = None,
    ) -> ModelErrorObservation:
        """Classify *exc* through the single platform taxonomy."""
        if isinstance(exc, AgentError):
            agent_err = exc
            return cls(
                message=agent_err.message,
                code=agent_err.code.value,
                category=agent_err.category.value,
                retryable=agent_err.retryable,
                retry_after=agent_err.retry_after,
                details=agent_err.details,
            )
        observation = getattr(exc, "observation", None)
        if isinstance(observation, ModelErrorObservation):
            return observation
        agent_err = AgentError.from_exception(
            exc,
            status_code=status_code,
            finish_reason=finish_reason,
        )
        return cls(
            message=agent_err.message,
            code=agent_err.code.value,
            category=agent_err.category.value,
            retryable=agent_err.retryable,
            retry_after=agent_err.retry_after,
            details=agent_err.details,
        )

    @classmethod
    def from_backend_error(cls, event: BackendError) -> ModelErrorObservation:
        """Classify a ``BackendError`` stream frame without re-parsing text."""
        try:
            code = ErrorCode(event.code)
        except ValueError:
            code = ErrorCode.UNKNOWN
        category = get_error_metadata(code).category
        return cls(
            message=event.error,
            code=code.value,
            category=(event.category if event.category and event.category != "unknown" else category.value),
            retryable=bool(event.retryable),
            retry_after=event.retry_after,
            details=event.details,
        )


class ModelCallError(Exception):
    """Exception carrying a canonical :class:`ModelErrorObservation`."""

    def __init__(self, observation: ModelErrorObservation) -> None:
        super().__init__(observation.message)
        self.observation = observation
        self.error_code = observation.error_code


class ModelBudgetExceeded(Exception):
    """Raised before a request that would breach a hard model budget."""

    error_code = ErrorCode.MODEL_BUDGET_EXCEEDED

    def __init__(self, limit: str, used: float, maximum: float) -> None:
        super().__init__(
            f"Model budget exceeded for {limit}: used {used} > limit {maximum}"
        )
        self.limit = limit
        self.used = used
        self.maximum = maximum


@dataclass
class ModelBudget:
    """Unified request/token/cost/latency budget for model calls.

    Limits are optional; ``None`` means unlimited.  :meth:`begin_request`
    checks the accumulated totals *before* issuing a request and raises
    :class:`ModelBudgetExceeded` on a breach.  Usage is recorded after the
    stream finishes so one call can never be rejected mid-flight.
    """

    max_requests: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_total_tokens: int | None = None
    max_cost_usd: float | None = None
    max_latency_seconds: float | None = None
    input_cost_per_1m: float = 0.0
    output_cost_per_1m: float = 0.0
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    latency_seconds: float = 0.0

    def check(self) -> None:
        """Raise :class:`ModelBudgetExceeded` when any limit is already hit."""
        checks = (
            ("requests", self.requests, self.max_requests),
            ("input_tokens", self.input_tokens, self.max_input_tokens),
            ("output_tokens", self.output_tokens, self.max_output_tokens),
            ("total_tokens", self.total_tokens, self.max_total_tokens),
            ("cost_usd", self.cost_usd, self.max_cost_usd),
            ("latency_seconds", self.latency_seconds, self.max_latency_seconds),
        )
        for name, used, maximum in checks:
            if maximum is not None and used >= maximum:
                raise ModelBudgetExceeded(name, float(used), float(maximum))

    def begin_request(self) -> None:
        """Check limits, then count one request attempt."""
        self.check()
        self.requests += 1

    def record_usage(
        self,
        usage: dict[str, Any] | None,
        *,
        latency_seconds: float = 0.0,
    ) -> None:
        """Accumulate normalised usage, optional cost and latency."""
        normalized = normalize_usage(usage)
        input_tokens = int(normalized.get("input_tokens", 0) or 0)
        output_tokens = int(normalized.get("output_tokens", 0) or 0)
        total_tokens = int(
            normalized.get("total_tokens", input_tokens + output_tokens) or 0
        )
        self.input_tokens += max(0, input_tokens)
        self.output_tokens += max(0, output_tokens)
        self.total_tokens += max(0, total_tokens)
        self.cache_read_tokens += max(
            0, int(normalized.get("cache_read_input_tokens", 0) or 0)
        )
        self.latency_seconds += max(0.0, float(latency_seconds or 0.0))
        self.cost_usd += (
            max(0, input_tokens) / 1_000_000 * self.input_cost_per_1m
            + max(0, output_tokens) / 1_000_000 * self.output_cost_per_1m
        )

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot for telemetry/UI."""
        return {
            "requests": self.requests,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cost_usd": round(self.cost_usd, 8),
            "latency_seconds": round(self.latency_seconds, 6),
        }


@dataclass
class ModelRecord:
    """One replayable model-call record (digests only, no raw prompts)."""

    model: str
    request_fingerprint: str
    response_digest: str
    finish_reason: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    latency_seconds: float = 0.0
    event_count: int = 0
    error_code: str | None = None
    timestamp: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialise the record for JSONL persistence."""
        return asdict(self)


class ModelRecorder:
    """Bounded in-memory recorder plus optional sink for replay records."""

    def __init__(
        self,
        *,
        max_entries: int = 200,
        sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.max_entries = max(1, int(max_entries))
        self.sink = sink
        self._entries: list[ModelRecord] = []

    def record(self, record: ModelRecord) -> ModelRecord:
        """Append *record*, trim the window and notify the sink."""
        self._entries.append(record)
        if len(self._entries) > self.max_entries:
            del self._entries[: len(self._entries) - self.max_entries]
        if self.sink is not None:
            try:
                self.sink(record.to_dict())
            except Exception as exc:
                logger.debug("model gateway record sink raised: %s", exc)
        return record

    @property
    def entries(self) -> list[ModelRecord]:
        """Return a shallow copy of the retained records."""
        return list(self._entries)

    @property
    def last(self) -> ModelRecord | None:
        """Return the most recent record, if any."""
        return self._entries[-1] if self._entries else None

    def reset(self) -> None:
        """Clear the retained records."""
        self._entries.clear()


def create_model_port(backend: Any, **kwargs: Any) -> Any:
    """Create a ``ModelPort`` over ``backend`` without exposing the concrete class.

    Kept at module level for non-loop helpers; loop phases use
    ``loop._get_model_port`` (typed ``ModelPort``) instead.
    """
    from encre.contracts.ports import ModelPort

    port: ModelPort = ModelGateway(backend, **kwargs)
    return port


class ModelGateway:
    """Single model-call gateway over one backend.

    Args:
        backend: concrete backend implementing ``chat``.
        model_info: optional :class:`~encre.backends.registry.ModelInfo`.
        config: optional harness config for capability negotiation.
        budget: optional shared :class:`ModelBudget`.
        recorder: optional shared :class:`ModelRecorder`.
        model_name: override for the recorded model identifier.
    """

    def __init__(
        self,
        backend: Any,
        *,
        model_info: Any = None,
        config: Any = None,
        budget: ModelBudget | None = None,
        recorder: ModelRecorder | None = None,
        model_name: str = "",
    ) -> None:
        self.backend = backend
        self.model_info = model_info
        self.config = config
        self.budget = budget
        self.recorder = recorder
        self.model_name = (
            model_name
            or str(getattr(backend, "model", "") or "")
            or str(getattr(config, "model", "") or "")
        )
        self.timeout_seconds: float | None = None
        self._rf_kw_supported: bool | None = None

    def _chat_accepts_response_format(self) -> bool:
        cached = self._rf_kw_supported
        if cached is not None:
            return cached
        import inspect

        ok = False
        try:
            sig = inspect.signature(self.backend.chat)
            params = sig.parameters
            ok = "response_format" in params or any(
                p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
        except (TypeError, ValueError):
            ok = False
        self._rf_kw_supported = ok
        return ok

    def plan(self) -> CapabilityPlan:
        """Compute the current adaptive degradation plan."""
        return compute_plan(
            self.model_info,
            backend=self.backend,
            config=self.config,
        )

    def capabilities(self, plan: CapabilityPlan | None = None) -> ModelCapabilities:
        """Return the negotiated capability matrix for this model."""
        return negotiate_capabilities(
            self.model_info,
            backend=self.backend,
            config=self.config,
            plan=plan,
        )

    def observe_error(
        self,
        exc: BaseException,
        *,
        status_code: int | None = None,
        finish_reason: str | None = None,
    ) -> ModelErrorObservation:
        """Classify *exc* through the canonical gateway taxonomy."""
        return ModelErrorObservation.from_exception(
            exc,
            status_code=status_code,
            finish_reason=finish_reason,
        )

    def _record(
        self,
        *,
        request_fingerprint: str,
        response_digest: str,
        finish_reason: str,
        usage: dict[str, Any],
        latency_seconds: float,
        event_count: int,
        error_code: str | None,
    ) -> None:
        if self.recorder is None:
            return
        self.recorder.record(
            ModelRecord(
                model=self.model_name,
                request_fingerprint=request_fingerprint,
                response_digest=response_digest,
                finish_reason=finish_reason,
                usage=dict(usage),
                latency_seconds=round(latency_seconds, 6),
                event_count=event_count,
                error_code=error_code,
                timestamp=time.time(),
            )
        )

    async def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
        output_schema: dict | type | None = None,
    ) -> AsyncIterator[BackendEvent]:
        """Stream canonical backend events through the gateway.

        Counts the request against the budget before calling the backend,
        records request/response digests on completion or failure, and
        re-raises the original exception after recording so the loop's
        recovery path keeps its status codes and retry hints.
        """
        if self.budget is not None:
            self.budget.begin_request()
        chat_extra: dict[str, Any] = {}
        outgoing_messages = messages
        if output_schema is not None:
            from encre.backends.structured import (
                build_response_format,
                normalize_output_schema,
                schema_name,
                schema_system_instruction,
            )

            schema_dict = normalize_output_schema(output_schema)
            plan = self.plan()
            caps = self.capabilities(plan)
            use_native_json_schema = False
            if self._chat_accepts_response_format() and caps.structured_output:
                model_l = str(
                    getattr(self.backend, "model", "") or self.model_name or ""
                ).lower()
                js_supported = not model_l.startswith("gpt-3.5")
                chat_extra["response_format"] = build_response_format(
                    schema_dict,
                    name=schema_name(output_schema),
                    json_schema_supported=js_supported,
                )
                use_native_json_schema = js_supported
            if not use_native_json_schema:
                outgoing_messages = [
                    {"role": "system", "content": schema_system_instruction(schema_dict)},
                    *list(messages),
                ]
        params = {
            "tools": tools or [],
            "tool_choice": tool_choice,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
            "enable_caching": enable_caching,
        }
        request_fp = fingerprint_request(outgoing_messages, tools, params)
        started = time.perf_counter()
        digest = hashlib.sha256()
        event_count = 0
        usage: dict[str, Any] = {}
        finish_reason = ""
        error_code: str | None = None
        recorded = False

        def _finalize(code: str | None) -> None:
            nonlocal recorded
            if recorded:
                return
            recorded = True
            latency = time.perf_counter() - started
            if self.budget is not None:
                self.budget.record_usage(usage, latency_seconds=latency)
            self._record(
                request_fingerprint=request_fp,
                response_digest=digest.hexdigest(),
                finish_reason=finish_reason,
                usage=usage,
                latency_seconds=latency,
                event_count=event_count,
                error_code=code,
            )

        from encre.backends.retry import (
            CURRENT_ATTEMPT_BUDGET,
            RETRY_BUDGET_SINK,
            RequestAttemptBudget,
        )

        prev_cab = CURRENT_ATTEMPT_BUDGET.get()
        if prev_cab is None:
            # Single attempt/deadline counter shared by transport retries and
            # any outer RecoveryEngine retries (draws from the turn's
            # RetryBudget when one is active; bounded locally otherwise).
            # Restored via ``.set(prev)`` (never ``Token.reset``) because async
            # generator ``aclose`` may run in a different Context.
            CURRENT_ATTEMPT_BUDGET.set(
                RequestAttemptBudget(
                    RETRY_BUDGET_SINK.get(),
                    timeout_seconds=self.timeout_seconds,
                )
            )
        try:
            async for event in self.backend.chat(
                messages=outgoing_messages,
                tools=tools,
                tool_choice=tool_choice,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream,
                enable_caching=enable_caching,
                cache_edits_state=cache_edits_state,
                **chat_extra,
            ):
                digest.update(_event_digest_bytes(event))
                event_count += 1
                if isinstance(event, BackendFinish):
                    usage = normalize_usage(event.usage)
                    finish_reason = event.reason
                elif isinstance(event, BackendError):
                    error_code = event.code
                    # Record immediately: a consumer may raise on this frame
                    # and Python does not synchronously close the generator.
                    _finalize(error_code)
                yield event
        except Exception as exc:
            observation = self.observe_error(exc)
            _finalize(observation.code)
            raise
        else:
            _finalize(error_code)
        finally:
            if prev_cab is None:
                CURRENT_ATTEMPT_BUDGET.set(None)
            # Consumer-side early exit (``complete`` on finish, or ``aclose``)
            # closes the generator with GeneratorExit without entering ``else``.
            if not recorded:
                _finalize(error_code)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int | None = None,
        system: str | None = None,
        output_schema: dict | type | None = None,
    ) -> str:
        """Collect the assistant text of one non-streaming call."""
        msgs = list(messages)
        if system:
            msgs = [{"role": "system", "content": str(system)}, *msgs]
        parts: list[str] = []
        async for event in self.stream(
            messages=msgs,
            max_tokens=max_tokens or 4096,
            stream=False,
            output_schema=output_schema,
        ):
            if isinstance(event, BackendText):
                parts.append(event.text)
            elif isinstance(event, BackendError):
                raise ModelCallError(ModelErrorObservation.from_backend_error(event))
            elif isinstance(event, BackendFinish):
                break
        return "".join(parts)
