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

"""Characterization tests for the handler circuit breaker.

Locks the CURRENT behavior of `HandlerCircuitBreaker` in
`events/ledger.py` -- failure counting, open/close gating, success reset
and exponential cooldown backoff.
"""

from encre.events.ledger import HandlerCircuitBreaker


def test_fresh_breaker_allows():
    cb = HandlerCircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
    assert cb.allow("k") is True


def test_failures_below_threshold_stay_closed():
    cb = HandlerCircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
    assert cb.record_failure("k") is False
    assert cb.record_failure("k") is False
    assert cb.allow("k") is True


def test_failure_at_threshold_opens():
    cb = HandlerCircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
    cb.record_failure("k")
    cb.record_failure("k")
    assert cb.record_failure("k") is True  # opened


def test_open_breaker_gates_attempts():
    cb = HandlerCircuitBreaker(failure_threshold=1, cooldown_seconds=30.0)
    cb.record_failure("k")  # opens immediately
    assert cb.allow("k") is False


def test_record_success_resets():
    cb = HandlerCircuitBreaker(failure_threshold=1, cooldown_seconds=30.0)
    cb.record_failure("k")
    cb.record_success("k")
    assert cb.allow("k") is True
    assert cb.status("k")["failures"] == 0


def test_status_snapshot_fields():
    cb = HandlerCircuitBreaker(failure_threshold=3, cooldown_seconds=30.0)
    cb.record_failure("k")
    snap = cb.status("k")
    assert set(snap) == {"failures", "open_until", "cooldown"}
    assert snap["failures"] == 1


def test_cooldown_doubles_exponentially():
    cb = HandlerCircuitBreaker(failure_threshold=1, cooldown_seconds=10.0,
                               max_cooldown=1000.0)
    cb.record_failure("k")  # open #1
    first = cb.status("k")["cooldown"]
    cb.record_failure("k")  # open #2 (already open; cooldown was doubled)
    second = cb.status("k")["cooldown"]
    assert second == first * 2


def test_cooldown_capped_at_max():
    cb = HandlerCircuitBreaker(failure_threshold=1, cooldown_seconds=100.0,
                               max_cooldown=150.0)
    for _ in range(6):
        cb.record_failure("k")
    assert cb.status("k")["cooldown"] <= 150.0
