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

"""
OpenTelemetry integration for Encre.

Provides a single ``Tracer`` wrapper that is a no-op when
``opentelemetry-api`` is not installed or when tracing is disabled
in config.  When active it emits traces compatible with
OpenInference / Arize Phoenix / Jaeger / any OTLP collector.

Usage in ``loop.py``::

    from encre.tracing import maybe_get_tracer  # noqa: E402
    tracer = maybe_get_tracer()

    with tracer.start_span("agent_turn") as span:
        span.set_attribute("turn", n)
        ...
"""
from collections.abc import Generator  # noqa: E402
from contextlib import contextmanager, suppress  # noqa: E402
from contextvars import ContextVar  # noqa: E402
from typing import Any  # noqa: E402

from encre.logging_config import get_logger  # noqa: E402
from encre.utils.text import truncate_ellipsis as _truncate  # noqa: E402

logger = get_logger("encre.tracing")

# ---------------------------------------------------------------------------
# Lazy OTel imports -- the module works without opentelemetry installed
# ---------------------------------------------------------------------------

try:
    from opentelemetry import trace as otel_trace  # noqa: E402
    from opentelemetry.trace import SpanKind, set_span_in_context  # noqa: E402

    _OTEL_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by the no-extra smoke test
    # ``opentelemetry-*`` ships in the optional ``tracing`` extra.  The core
    # install must stay importable, so a missing extra degrades every span to
    # a no-op instead of raising at import time.
    otel_trace = None  # type: ignore[assignment]

    class SpanKind:  # type: ignore[no-redef]
        """Minimal stand-in for ``opentelemetry.trace.SpanKind``."""

        INTERNAL = "INTERNAL"
        CLIENT = "CLIENT"

    def set_span_in_context(span: Any) -> Any:  # type: ignore[misc]
        """Stand-in for ``opentelemetry.trace.set_span_in_context``."""
        return span

    _OTEL_AVAILABLE = False
    logger.info("[tracing] opentelemetry-api not installed; traces are no-ops")


# ---------------------------------------------------------------------------
# No-op span when OTel is unavailable or disabled
# ---------------------------------------------------------------------------


class _NoOpSpan:
    """Context manager that does nothing -- drops all attributes and events."""

    def __enter__(self) -> _NoOpSpan:
        return self

    def __exit__(self, *args: Any) -> None:
        pass

    def set_attribute(self, key: str, value: Any) -> None:
        pass

    def set_attributes(self, attrs: dict[str, Any]) -> None:
        pass

    def add_event(self, name: str, attributes: dict[str, Any] | None = None) -> None:
        pass

    def set_status(self, status: Any) -> None:
        pass

    def record_exception(self, exc: Exception) -> None:
        logger.debug("exception suppressed", exc_info=True)

    def end(self) -> None:
        pass


class _NoOpTracer:
    """Tracer that returns ``_NoOpSpan`` for every call."""

    def start_span(self, *_args: Any, **_kwargs: Any) -> _NoOpSpan:
        return _NoOpSpan()

    def start_as_current_span(self, *_args: Any, **_kwargs: Any) -> _NoOpSpan:
        return _NoOpSpan()

    @contextmanager
    def start_span_cm(self, _name: str, **_kwargs: Any) -> Generator[_NoOpSpan]:
        yield _NoOpSpan()


# ---------------------------------------------------------------------------
# Real tracer (wraps opentelemetry-sdk)
# ---------------------------------------------------------------------------


class _RealTracer:
    """Thin wrapper around an OTel ``Tracer``.

    Created once by :func:`setup_tracing`.  Falls back to ``_NoOpTracer``
    silently on init failure.
    """

    def __init__(self, service_name: str = "encre", endpoint: str = "") -> None:
        self._tracer: Any = None
        self._provider: Any = None
        self._mem_exporter: Any = None
        try:
            if not _OTEL_AVAILABLE:
                logger.info("[tracing] opentelemetry-api not installed; traces are no-ops")
                return
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import SimpleSpanProcessor
            from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
                InMemorySpanExporter,
            )

            resource = Resource.create({"service.name": service_name or "encre"})
            provider = TracerProvider(resource=resource)
            self._provider = provider

            # Always record local spans in-memory for the desktop UI; when an
            # OTLP endpoint is configured ALSO attach the official OTLP/HTTP
            # span exporter through the official OTel BatchSpanProcessor.
            _mem_exporter = InMemorySpanExporter()
            provider.add_span_processor(SimpleSpanProcessor(_mem_exporter))
            self._mem_exporter = _mem_exporter

            if endpoint:
                try:
                    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                        OTLPSpanExporter,
                    )
                    from opentelemetry.sdk.trace.export import BatchSpanProcessor

                    traces_url = endpoint.rstrip("/")
                    if not traces_url.endswith("/v1/traces"):
                        traces_url = traces_url + "/v1/traces"
                    exporter = OTLPSpanExporter(endpoint=traces_url, timeout=10.0)
                    provider.add_span_processor(BatchSpanProcessor(exporter))
                except ImportError:
                    logger.info(
                        "[tracing] official OTLP exporter extra not installed; "
                        "spans recorded locally in-memory only"
                    )

            # Use this provider's tracer directly (never overrides the global
            # OTel TracerProvider repeatedly across tests/restarts).
            from encre.contracts.version import HARNESS_VERSION

            self._tracer = provider.get_tracer("encre", HARNESS_VERSION)
            logger.info("[tracing] OpenTelemetry tracer initialised (service=%s, endpoint=%s)",
                        service_name, endpoint or "<local>")
        except Exception as exc:
            logger.warning("[tracing] Failed to init OTel tracer: %s", exc)
            self._tracer = None

    def start_span(self, name: str, **kwargs: Any) -> Any:
        t = self._tracer
        if t is None:
            return _NoOpSpan()
        return t.start_span(name, **kwargs)

    @contextmanager
    def start_span_cm(self, name: str, **kwargs: Any) -> Generator[Any]:
        t = self._tracer
        if t is None:
            yield _NoOpSpan()
            return
        with t.start_as_current_span(name, **kwargs) as span:
            yield span


# ---------------------------------------------------------------------------
# Global tracer singleton
# ---------------------------------------------------------------------------

_tracer: _RealTracer | _NoOpTracer = _NoOpTracer()


def setup_tracing(
    enabled: bool = False,
    service_name: str = "encre",
    endpoint: str = "",
) -> None:
    """Configure the global tracer singleton.

    Call once at application startup (e.g. after config is loaded).
    When ``enabled`` is ``False`` or ``opentelemetry-api`` is not
    installed, all subsequent :func:`maybe_get_tracer` calls return a
    no-op tracer.
    """
    global _tracer
    if not enabled:
        _tracer = _NoOpTracer()
        return
    _tracer = _RealTracer(service_name=service_name, endpoint=endpoint)


def maybe_get_tracer() -> _RealTracer | _NoOpTracer:
    """Return the global tracer (no-op if tracing is disabled or
    ``setup_tracing`` was never called)."""
    return _tracer


# ---------------------------------------------------------------------------
# Turn-scoped trace correlation
# ---------------------------------------------------------------------------
# Without this, every llm.* / tool.* span is an orphan: no shared identity
# ties the spans emitted during one turn together, and cross-referencing a
# Phoenix/Jaeger waterfall against a session is guesswork.  The loop runner
# opens a turn-level parent span via :func:`begin_turn_trace`; the child
# helpers (:func:`trace_tool_call`, :func:`trace_llm_call`) then inherit the
# parent through an explicit OTel context (robust across ``create_task``
# boundaries, which snapshot contextvars) and carry the same ``session.id``
# / ``turn`` attributes so correlated filtering works even when the parent
# span was dropped (no-op tracer, exporter failure).

_turn_span_var: ContextVar[Any] = ContextVar("encre_turn_span", default=None)
_turn_attrs_var: ContextVar[dict[str, Any] | None] = ContextVar("encre_turn_attrs", default=None)


def begin_turn_trace(session_id: str, turn: int) -> None:
    """Open the turn-level parent span and set the correlation context.

    Settles any span left open by the previous turn first, so a loop that
    forgets to close one never stacks open spans.  Safe on the no-op tracer
    (attributes are still published to the contextvar so child spans carry
    them).  Sub-agent runners running in their own task get their own
    contextvar copy -- parent turns are never polluted.
    """
    end_turn_trace()
    attrs = {"session.id": str(session_id or ""), "turn": int(turn or 0)}
    _turn_attrs_var.set(attrs)
    if isinstance(_tracer, _NoOpTracer):
        _turn_span_var.set(None)
        return
    try:
        span = _tracer.start_span("agent.turn", attributes=dict(attrs))
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        span = None
    _turn_span_var.set(span)


def end_turn_trace() -> None:
    """Close the current turn span and clear the correlation context."""
    span = _turn_span_var.get()
    _turn_span_var.set(None)
    _turn_attrs_var.set({})
    if span is not None:
        with suppress(Exception):
            span.end()


def _turn_context_kwargs() -> dict[str, Any]:
    """Parent-context kwargs for a child span (empty when no turn is open)."""
    parent = _turn_span_var.get()
    if parent is None:
        return {}
    return {"context": set_span_in_context(parent)}


# ---------------------------------------------------------------------------
# Convenience helpers for loop.py
# ---------------------------------------------------------------------------


def trace_tool_call(tracer: Any, tool_name: str, tool_args: dict[str, Any]) -> Any:
    """Start a span for a single tool execution.

    Returns the span (already active).  Caller **must** exit the span
    after the tool completes::

        span = trace_tool_call(tracer, "file_read", {"path": "..."})
        try:
            result = await tool.execute(...)
            span.set_attribute("success", True)
        except Exception as e:
            span.record_exception(e)
            span.set_status(Status(StatusCode.ERROR, str(e)))
            raise
        finally:
            span.end()
    """
    span = tracer.start_span(
        f"tool.{tool_name}",
        kind=SpanKind.INTERNAL if _OTEL_AVAILABLE else None,
        attributes={
            "tool.name": tool_name,
            "tool.args_summary": _truncate(str(tool_args), 200),
            **(_turn_attrs_var.get() or {}),
        },
        **_turn_context_kwargs(),
    )
    return span


def trace_llm_call(tracer: Any, model: str, prompt_preview: str) -> Any:
    """Start a span for an LLM backend call.

    Follows the OpenInference semantic convention for LLM spans::

        span.set_attribute("llm.model", model)
        span.set_attribute("llm.input_messages", ...)
        span.set_attribute("llm.token_count.prompt", N)
        span.set_attribute("llm.token_count.completion", M)
    """
    span = tracer.start_span(
        f"llm.{model}",
        kind=SpanKind.CLIENT if _OTEL_AVAILABLE else None,
        attributes={
            "llm.model": model,
            "llm.input_messages": _truncate(prompt_preview, 500),
            "llm.provider": "openai" if "openai" in model.lower() else "unknown",
            **(_turn_attrs_var.get() or {}),
        },
        **_turn_context_kwargs(),
    )
    return span
