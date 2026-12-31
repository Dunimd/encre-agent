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

from __future__ import annotations

__doc__ = """Event-driven domain span handle (SPEC I.1).

The loop never creates OTel spans or imports ``encre.tracing`` directly.
Instead it records span attributes on a lightweight :class:`DomainSpan`
value object; ``end()`` emits a ``trace_span`` domain event through the
injected loop emitter (the unified event stream), and the telemetry
subscriber turns that event into a standard OpenTelemetry span.
"""


import time
from typing import Any, Callable

__all__ = ["DomainSpan"]


def _scalar(value: Any) -> bool | int | float | str | None:
    if value is None:
        return None
    if isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        return value[:2000]
    if isinstance(value, (list, tuple)):
        # OTel attributes accept homogeneous sequences; keep primitive items
        # instead of stringifying the container (e.g. finish reasons).
        return [
            str(item)[:2000] if isinstance(item, str) else item
            for item in value[:32]
            if item is None or isinstance(item, (str, int, float, bool))
        ]
    return str(value)[:2000]


class DomainSpan:
    """Loop-local span attribute recorder that emits ``trace_span`` on ``end``."""

    __slots__ = ("name", "span_kind", "session_id", "turn", "attributes", "start_time_ns", "_emitter", "_ended")

    def __init__(
        self,
        name: str,
        *,
        span_kind: str = "INTERNAL",
        attributes: dict[str, Any] | None = None,
        session_id: str = "",
        turn: int = 0,
        emitter: Callable[..., Any] | None = None,
    ) -> None:
        self.name = str(name)
        self.span_kind = str(span_kind or "INTERNAL")
        self.session_id = str(session_id or "")
        self.turn = int(turn or 0)
        self.attributes: dict[str, Any] = {}
        self.start_time_ns = time.time_ns()
        self._emitter = emitter
        self._ended = False
        if attributes:
            self.set_attributes(attributes)

    def set_attribute(self, key: str, value: Any) -> None:
        if self._ended or not key:
            return
        v = _scalar(value)
        if v is not None:
            self.attributes[str(key)] = v

    def set_attributes(self, attrs: dict[str, Any]) -> None:
        if not isinstance(attrs, dict):
            return
        for k, v in attrs.items():
            self.set_attribute(k, v)

    def record_exception(self, exc: BaseException) -> None:
        self.set_attribute("exception.type", type(exc).__name__)
        self.set_attribute("exception.message", str(exc))
        self.set_attribute("error", True)

    def end(self) -> None:
        if self._ended:
            return
        self._ended = True
        emit = self._emitter
        if not callable(emit):
            return
        payload = {
            "name": self.name,
            "span_kind": self.span_kind,
            "session_id": self.session_id,
            "turn": self.turn,
            "start_time_ns": self.start_time_ns,
            "end_time_ns": time.time_ns(),
            "attributes": dict(self.attributes),
        }
        try:
            emit("trace_span", payload)
        except TypeError:
            try:
                emit(kind="trace_span", payload=payload)
            except Exception:
                return
        except Exception:
            return
