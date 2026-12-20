#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Retry observation canonicalization: one record, wire and telemetry projections."""

from encre.contracts.events import new_envelope
from encre.events import KIND_RETRY, BusEventPort, EventSourcedBus, RetryObservation
from encre.telemetry import EncreTelemetry, TelemetrySubscriber
from encre.utils.types import create_retry_notice


def test_retry_factory_returns_canonical_observation():
    notice = create_retry_notice(attempt=2)
    assert isinstance(notice, RetryObservation)
    assert notice.attempt == 2


def test_retry_observation_projects_to_the_existing_wire_shape():
    from encre.events.wire import project_event

    frame = project_event(
        create_retry_notice(
            scope="network",
            attempt=2,
            max_attempts=4,
            delay_ms=1500,
            message="HTTP 503",
            status_code=503,
            error_class="server_error",
        )
    )
    assert frame is not None
    assert frame.name == "retry"
    assert frame.payload == {
        "scope": "network",
        "attempt": 2,
        "max_attempts": 4,
        "delay_ms": 1500,
        "message": "HTTP 503",
        "status_code": 503,
        "error_class": "server_error",
        "session_id": None,
    }


def test_retry_observation_published_on_bus_is_recorded_by_telemetry(monkeypatch):
    recorder = EncreTelemetry(enabled=True, session_id="retry-test")
    monkeypatch.setattr(recorder, "_write_jsonl", lambda record: None)
    bus = EventSourcedBus("retry-test-bus", persist=False)
    subscriber = TelemetrySubscriber(recorder)
    subscriber.attach(bus)
    port = BusEventPort(bus, session_id="retry-test")

    notice = RetryObservation(
        scope="request",
        attempt=3,
        delay_ms=2000,
        message="HTTP 429: rate limit",
        status_code=429,
        error_type="http_status",
        error_detail="429",
    )
    port.publish(new_envelope(KIND_RETRY, payload=notice.to_payload()))

    assert len(recorder.retries) == 1
    recorded = recorder.retries[0]
    assert recorded.attempt == 3
    assert recorded.error_type == "http_status"
    assert recorded.error_detail == "429"
    assert recorded.delay_s == 2.0

    subscriber.detach()
    bus.publish(KIND_RETRY, payload=notice.to_payload())
    assert len(recorder.retries) == 1
