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

__doc__ = """Telemetry as a subscriber of the unified event stream.

Telemetry no longer receives direct calls from the turn engine.  The engine
publishes domain and metrics events onto the append-only backbone, and
:class:`TelemetrySubscriber` translates the ones it owns into recorder calls.
The recorder keeps its historical JSONL schema, so every existing consumer
(the desktop panels, ``get_all_sessions_usage`` and the OTLP bridge) is
unchanged.

Subscribing rather than calling gives three properties the direct path could
not offer:

* **One exit.**  Adding a new observation means emitting a kind, not editing
  the phases; a second consumer can subscribe to the same kind.
* **Replayability.**  The event is already on the ledger, so a session's
  telemetry can be rebuilt by replaying it through this subscriber.
* **Isolation.**  The bus catches observer failures, so a telemetry fault can
  never abort a turn.
"""


from typing import Any

from encre.events.ledger import EventSourcedBus, LedgerEvent
from encre.events.lifecycle import PromptCacheReported
from encre.logging_config import get_logger
from encre.telemetry.recorder import EncreTelemetry

logger = get_logger(__name__)

__all__ = ["TelemetrySubscriber"]

#: Event kinds translated into recorder calls.
_TOOL_CALL_KIND = "tool_call"
_PERMISSION_KIND = "permission_decision"
_CONTEXT_BREAKDOWN_KIND = "context_breakdown"
_CONTEXT_USAGE_KIND = "context_usage"
_TURN_KIND = "turn_completed"
_RETRY_KIND = "retry"
_PROMPT_CACHE_KIND = f"lifecycle:{PromptCacheReported.__name__}"


def _text(payload: dict[str, Any], key: str, default: str = "") -> str:
    """Read ``key`` as a string, treating ``None`` as the default."""
    value = payload.get(key)
    if value is None:
        return default
    return str(value)


def _int(payload: dict[str, Any], key: str, default: int = 0) -> int:
    """Read ``key`` as an int, falling back on malformed values."""
    try:
        return int(payload.get(key, default) or default)
    except (TypeError, ValueError):
        return default


def _float(payload: dict[str, Any], key: str, default: float = 0.0) -> float:
    """Read ``key`` as a float, falling back on malformed values."""
    try:
        return float(payload.get(key, default) or default)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any) -> int:
    """Coerce one value to an int, defaulting to ``0``."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class TelemetrySubscriber:
    """Translate backbone events into :class:`EncreTelemetry` records.

    Args:
        recorder: The telemetry recorder that owns the JSONL output.  A
            disabled recorder ignores every call, so attaching this
            subscriber is always safe and costs only the fan-out.
    """

    def __init__(self, recorder: EncreTelemetry) -> None:
        self._recorder = recorder
        self._bus: EventSourcedBus | None = None
        self._reg_subs: list[Any] = []

    @property
    def attached(self) -> bool:
        """Whether the subscriber is currently attached to a bus."""
        return self._bus is not None

    def attach(self, bus: EventSourcedBus) -> None:
        """Subscribe every handler to ``bus`` via SubscriptionRegistry (idempotent)."""
        if bus is self._bus:
            return
        self.detach()
        from encre.triggers import get_shared_registry

        reg = get_shared_registry()
        pairs = [
            (_TOOL_CALL_KIND, self._on_tool_call),
            (_PERMISSION_KIND, self._on_permission_decision),
            (_CONTEXT_BREAKDOWN_KIND, self._on_context_breakdown),
            (_CONTEXT_USAGE_KIND, self._on_context_usage),
            (_TURN_KIND, self._on_turn_completed),
            (_RETRY_KIND, self._on_retry),
            (_PROMPT_CACHE_KIND, self._on_prompt_cache),
        ]
        self._reg_subs = [
            reg.subscribe_kinds(
                owner="telemetry.recorder",
                kinds=kind,
                handler=handler,
                bus=bus,
                name=f"telemetry.recorder:{kind}:{id(self):x}",
            )
            for kind, handler in pairs
        ]
        self._bus = bus

    def detach(self) -> None:
        """Remove every handler via SubscriptionRegistry."""
        if self._bus is None and not self._reg_subs:
            return
        from encre.triggers import get_shared_registry

        reg = get_shared_registry()
        for token in self._reg_subs:
            reg.unregister(token)
        self._reg_subs.clear()
        self._bus = None

    def _on_tool_call(self, event: LedgerEvent) -> None:
        """Record one tool invocation from a ``tool_call`` event."""
        payload = event.payload
        self._recorder.record_tool_call(
            tool_name=_text(payload, "tool_name"),
            latency_ms=_float(payload, "latency_ms"),
            success=bool(payload.get("success", True)),
            tokens_used=_int(payload, "tokens_used"),
            error_message=_text(payload, "error_message"),
        )

    def _on_permission_decision(self, event: LedgerEvent) -> None:
        """Record one permission decision from a ``permission_decision`` event."""
        payload = event.payload
        self._recorder.record_permission_decision(
            tool_name=_text(payload, "tool_name"),
            effect=_text(payload, "effect"),
            source=_text(payload, "source"),
            matched_rule=_text(payload, "matched_rule"),
        )

    def _on_context_breakdown(self, event: LedgerEvent) -> None:
        """Record the compiled-context section breakdown."""
        sections = event.payload.get("sections")
        if not isinstance(sections, dict):
            return
        self._recorder.record_context_breakdown(
            {str(k): _as_int(v) for k, v in sections.items()}
        )

    def _on_context_usage(self, event: LedgerEvent) -> None:
        """Record the per-request context-usage composition."""
        usage = event.payload.get("usage")
        if isinstance(usage, dict):
            self._recorder.record_context_usage(usage)

    def _on_retry(self, event: LedgerEvent) -> None:
        """Record one retry observation from a ``retry`` event."""
        payload = event.payload
        error_type = _text(payload, "error_type") or _text(payload, "scope") or "retry"
        error_detail = _text(payload, "error_detail") or _text(payload, "message")
        delay_s = _float(payload, "delay_s")
        if delay_s <= 0.0:
            delay_s = _float(payload, "delay_ms") / 1000.0
        self._recorder.record_retry(
            attempt=_int(payload, "attempt", 1),
            error_type=error_type,
            error_detail=error_detail,
            delay_s=delay_s,
        )

    def _on_prompt_cache(self, event: LedgerEvent) -> None:
        """Record one per-request prompt-cache diagnostic report."""
        report = event.payload.get("event")
        if report is None:
            return
        if isinstance(report, dict):
            payload = dict(report)
        elif hasattr(report, "to_payload"):
            payload = report.to_payload()
        else:
            return
        self._recorder.record_prompt_cache(payload)

    def _on_turn_completed(self, event: LedgerEvent) -> None:
        """Record one finished turn with its latency, tokens and cost."""
        payload = event.payload
        raw_usage = payload.get("token_usage")
        token_usage: dict[str, int] = {}
        if isinstance(raw_usage, dict):
            for key, value in raw_usage.items():
                try:
                    token_usage[str(key)] = int(value or 0)
                except (TypeError, ValueError):
                    continue
        self._recorder.record_turn(
            turn_number=_int(payload, "turn_number"),
            event_count=_int(payload, "event_count"),
            latency_ms=_float(payload, "latency_ms"),
            compact_triggered=bool(payload.get("compact_triggered", False)),
            token_usage=token_usage,
            model=_text(payload, "model"),
            channel=_text(payload, "channel"),
        )
