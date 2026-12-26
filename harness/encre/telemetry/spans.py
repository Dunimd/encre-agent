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

"""Event-subscription -> OpenTelemetry span bridge (SPEC I.1).

Subscribes to loop domain events (``turn_trace_started``, ``turn_trace_ended``,
``trace_span``) on the unified event bus and materialises standard OpenTelemetry
spans using the single configured OTel tracer.  Nothing in the agent loop holds
or calls an OTel tracer directly.

Event handlers receive ``LedgerEvent`` (from ``EventSourcedBus``) or plain dict
payloads, so both bus attach and direct unit invocation work.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["TelemetrySpanSubscriber"]

_TURN_SPAN: ContextVar[Any] = ContextVar("encre_otel_turn_span", default=None)
_TURN_CTX: ContextVar[Any] = ContextVar("encre_otel_turn_ctx", default=None)
_TURN_START_NS: ContextVar[int] = ContextVar("encre_otel_turn_start_ns", default=0)


def _payload_of(event: Any) -> dict[str, Any]:
    if isinstance(event, dict):
        inner = event.get("payload")
        return inner if isinstance(inner, dict) else event
    inner = getattr(event, "payload", None)
    return inner if isinstance(inner, dict) else {}


def _otlp_kind(span_kind: str, fallback: str = "INTERNAL") -> Any:
    try:
        from opentelemetry.trace import SpanKind

        return SpanKind.CLIENT if span_kind == "CLIENT" else SpanKind.INTERNAL
    except ImportError:
        return span_kind or fallback


class TelemetrySpanSubscriber:
    """Translate domain span events into OpenTelemetry SDK spans."""

    def __init__(self, tracer: Any | None = None) -> None:
        self._tracer = tracer
        self._bus: Any = None
        self._reg_subs: list[Any] = []

    def _resolve_tracer(self) -> Any:
        if self._tracer is not None:
            return self._tracer
        from encre.tracing import maybe_get_tracer

        return maybe_get_tracer()

    def attach(self, bus: Any) -> None:
        if bus is self._bus:
            return
        self.detach()
        from encre.triggers import get_shared_registry

        reg = get_shared_registry()
        self._reg_subs = [
            reg.subscribe_kinds(
                owner="telemetry.spans",
                kinds=kind,
                handler=handler,
                bus=bus,
                name=f"telemetry.spans:{kind}:{id(self):x}",
            )
            for kind, handler in (
                ("trace_span", self._on_trace_span),
                ("turn_trace_started", self._on_turn_started),
                ("turn_trace_ended", self._on_turn_ended),
            )
        ]
        self._bus = bus

    def detach(self) -> None:
        from encre.triggers import get_shared_registry

        reg = get_shared_registry()
        for token in self._reg_subs:
            reg.unregister(token)
        self._reg_subs.clear()
        self._bus = None

    def _close_turn_span(self, end_ns: int | None = None) -> None:
        span = _TURN_SPAN.get()
        _TURN_SPAN.set(None)
        _TURN_CTX.set(None)
        _TURN_START_NS.set(0)
        if span is None:
            return
        try:
            span.end(end_time=end_ns) if end_ns else span.end()
        except TypeError:
            try:
                span.end()
            except Exception as exc:
                logger.debug("[telemetry.spans] turn span end failed: %s", exc)
        except Exception as exc:
            logger.debug("[telemetry.spans] turn span end failed: %s", exc)

    def _on_turn_started(self, event: Any) -> None:
        try:
            import time

            payload = _payload_of(event)
            self._close_turn_span()
            tracer = self._resolve_tracer()
            if tracer is None:
                return
            sid = str(payload.get("session_id") or "")
            turn = int(payload.get("turn") or 0)
            start_ns = int(payload.get("start_time_ns") or time.time_ns())
            span = tracer.start_span(
                "agent.turn",
                kind=_otlp_kind("INTERNAL"),
                attributes={"session.id": sid, "turn": turn},
                start_time=start_ns,
            )
            ctx = None
            try:
                from opentelemetry.trace import set_span_in_context

                ctx = set_span_in_context(span)
            except Exception as exc:
                logger.debug("[telemetry.spans] set_span_in_context failed: %s", exc)
            _TURN_SPAN.set(span)
            _TURN_CTX.set(ctx)
            _TURN_START_NS.set(start_ns)
        except Exception as exc:
            logger.debug("[telemetry.spans] on turn start failed: %s", exc)

    def _on_turn_ended(self, event: Any) -> None:
        try:
            import time

            payload = _payload_of(event)
            self._close_turn_span(int(payload.get("end_time_ns") or time.time_ns()))
        except Exception as exc:
            logger.debug("[telemetry.spans] on turn end failed: %s", exc)

    def _on_trace_span(self, event: Any) -> None:
        try:
            payload = _payload_of(event)
            name = str(payload.get("name") or "span")
            raw_attrs = payload.get("attributes")
            attrs: dict[str, Any] = dict(raw_attrs) if isinstance(raw_attrs, dict) else {}
            start_ns = int(payload.get("start_time_ns") or 0) or None
            end_ns = int(payload.get("end_time_ns") or 0) or None

            tracer = self._resolve_tracer()
            if tracer is None:
                return
            kw: dict[str, Any] = {
                "kind": _otlp_kind(str(payload.get("span_kind") or "INTERNAL")),
                "attributes": attrs,
            }
            if start_ns is not None:
                kw["start_time"] = start_ns
            ctx = _TURN_CTX.get()
            if ctx is not None:
                kw["context"] = ctx
            span = tracer.start_span(name, **kw)
            try:
                if attrs:
                    span.set_attributes(attrs)
                if attrs.get("error"):
                    try:
                        from opentelemetry.trace import Status, StatusCode

                        span.set_status(Status(StatusCode.ERROR, str(attrs.get("exception.message") or "error")))
                    except ImportError as exc:
                        logger.debug("[telemetry.spans] Status unavailable: %s", exc)
                if end_ns is not None:
                    try:
                        span.end(end_time=end_ns)
                        return
                    except TypeError as exc:
                        logger.debug("[telemetry.spans] end(end_time) unsupported, fallback: %s", exc)
                span.end()
            except TypeError:
                span.end()
        except Exception as exc:
            logger.debug("[telemetry.spans] on trace_span failed: %s", exc)
