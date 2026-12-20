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

"""Canonical retry observation published on the unified event stream.

One failed request can produce retries at several layers: the transport
backoff inside a backend call, the loop's transient-error recovery, or a
fallback-model switch.  They all funnel into :class:`RetryObservation`, which
the loop publishes as a ``retry`` envelope through the
:class:`~encre.contracts.ports.EventPort` seam.

Consumers are projections over that one record:

* the frontend receives it as the transient ``retry`` wire frame;
* :class:`~encre.telemetry.subscriber.TelemetrySubscriber` folds it into
  :class:`~encre.telemetry.recorder.EncreTelemetry` retry statistics.

Keeping the record here means neither the telemetry recorder nor the wire
types own a second, drifting retry shape.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

__all__ = ["KIND_RETRY", "RetryObservation"]

#: Event kind published on the backbone for every retry announcement.
KIND_RETRY = "retry"


@dataclass
class RetryObservation:
    """One retry announcement, shared by the wire projection and telemetry.

    Attributes:
        scope: Which layer is retrying -- ``"request"`` (transient HTTP error
            inside one request), ``"network"`` (the loop re-issuing the call),
            ``"server"`` (loop retry after a server error), ``"model"``
            (switching to the fallback model), or ``"unknown"``.
        attempt: Which attempt is about to run (1-indexed).
        max_attempts: Total attempts allowed, or 0 when unbounded.
        delay_ms: How long the caller waits before the attempt (milliseconds).
        message: Human-readable trigger, e.g. ``HTTP 429: rate limit``.
        status_code: HTTP status that triggered the retry, or 0.
        error_class: The retry engine's :class:`ErrorCode` value, or ``""``.
        error_type: Telemetry bucket (``"http_status"`` / ``"exception"``);
            defaults to the scope when omitted.
        error_detail: Telemetry grouping key; defaults to ``message``.
        delay_s: Delay in seconds for telemetry; defaults to ``delay_ms``.
        timestamp: Wall-clock creation time.
    """

    scope: str = "request"
    attempt: int = 1
    max_attempts: int = 0
    delay_ms: int = 0
    message: str = ""
    status_code: int = 0
    error_class: str = ""
    error_type: str = ""
    error_detail: str = ""
    delay_s: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_payload(self) -> dict[str, Any]:
        """Return the JSON-native payload published on the event backbone."""
        return {
            "scope": self.scope,
            "attempt": self.attempt,
            "max_attempts": self.max_attempts,
            "delay_ms": self.delay_ms,
            "message": self.message,
            "status_code": self.status_code,
            "error_class": self.error_class,
            "error_type": self.error_type or self.scope or "retry",
            "error_detail": self.error_detail or self.message,
            "delay_s": (
                self.delay_s if self.delay_s else self.delay_ms / 1000.0
            ),
            "timestamp": self.timestamp,
        }
