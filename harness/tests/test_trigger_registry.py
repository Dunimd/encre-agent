# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Characterization tests for the unified trigger subscription layer.

Locks the contracts that end the wildcard-subscription era:

* the registry dedupes by stable key — the same logical subscription
  registered twice wires the bus exactly once;
* explicit-kind subscriptions only receive their declared kinds;
* wildcard subscriptions remain possible but are auditable;
* notify policies decide voicing per the ``should_notify`` contract.
"""

from encre.triggers import (
    Action,
    Subscription,
    TriggerSource,
    should_notify,
)
from encre.triggers.registry import SubscriptionRegistry


class _FakeBus:
    """Records subscribe/unsubscribe calls; no real fan-out."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.removed: list[tuple[str, object]] = []

    def subscribe(self, kind: str, handler: object) -> None:
        self.calls.append((kind, handler))

    def unsubscribe(self, kind: str, handler: object) -> None:
        self.removed.append((kind, handler))


class _Event:
    def __init__(self, kind: str, payload: dict | None = None):
        self.kind = kind
        self.payload = payload or {}


def _sub(**overrides) -> Subscription:
    defaults = dict(
        owner="test.owner",
        source=TriggerSource.EVENT,
        kinds=("memory_candidate",),
        action=Action.WAKE_AGENT,
        name="probe",
    )
    defaults.update(overrides)
    return Subscription(**defaults)


def test_register_wires_only_declared_kinds():
    bus = _FakeBus()
    registry = SubscriptionRegistry(bus)
    sub = _sub(kinds=("memory_candidate", "phase:turn_end"))
    registry.register(sub, lambda event: None)
    assert sorted(k for k, _ in bus.calls) == ["memory_candidate", "phase:turn_end"]


def test_duplicate_registration_wires_bus_once():
    bus = _FakeBus()
    registry = SubscriptionRegistry(bus)
    first = registry.register(_sub(), lambda event: "a")
    second = registry.register(_sub(), lambda event: "b")
    assert first is second  # first registration wins
    assert len(bus.calls) == 1  # wired exactly once


def test_registration_before_attach_replays():
    registry = SubscriptionRegistry()
    registry.register(_sub(), lambda event: None)
    bus = _FakeBus()
    registry.attach_bus(bus)
    assert len(bus.calls) == 1


def test_dispatch_filters_non_matching_kinds():
    bus = _FakeBus()
    registry = SubscriptionRegistry(bus)
    seen: list[object] = []
    registry.register(_sub(kinds=("memory_candidate",)), seen.append)
    # pull the wired dispatch closure for memory_candidate
    dispatch = next(h for k, h in bus.calls if k == "memory_candidate")
    dispatch(_Event("memory_candidate", {"a": 1}))
    dispatch(_Event("phase:turn_end", {"a": 1}))  # not declared: filtered
    assert len(seen) == 1


def test_describe_reports_owners_and_wildcards():
    bus = _FakeBus()
    registry = SubscriptionRegistry(bus)
    registry.register(_sub(), lambda event: None)
    registry.register(_sub(kinds=("*",), owner="test.bridge", name="bridge"),
                      lambda event: None)
    rows = registry.describe()
    assert len(rows) == 2
    assert {r["owner"] for r in rows} == {"test.owner", "test.bridge"}
    assert registry.wildcard_count() == 1


def test_unregister_removes_wiring():
    bus = _FakeBus()
    registry = SubscriptionRegistry(bus)
    sub = _sub()
    registry.register(sub, lambda event: None)
    assert registry.unregister(sub) is True
    assert registry.unregister(sub) is False  # already gone
    assert registry.describe() == []


def test_should_notify_policy_matrix():
    assert should_notify("always", changed=False, failed=False) is True
    assert should_notify("on_change", changed=True, failed=False) is True
    assert should_notify("on_change", changed=False, failed=False) is False
    assert should_notify("on_failure", changed=True, failed=False) is False
    assert should_notify("on_failure", changed=False, failed=True) is True
    assert should_notify("digest", changed=True, failed=False) is False
    assert should_notify("never", changed=True, failed=False) is False
    # failures still reach the ledger path under every policy except never
    assert should_notify("digest", changed=False, failed=True) is True
    assert should_notify("never", changed=False, failed=True) is False
    # malformed policy falls back to on_change semantics
    assert should_notify("bogus", changed=True, failed=False) is True
    assert should_notify("bogus", changed=False, failed=False) is False
