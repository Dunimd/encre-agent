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

"""Characterization + unit tests for the Firmiana restraint path.

Locks the behavior of encre_agent/firmiana/gate.py (the ProactiveReportGate
restraint math: quiet hours, daily budget, min-gap, and the idle gate) and
encre_agent/firmiana/bus.py (commitment due / arbitration verdict -> evidence
report -> gated surface emit).
"""


from types import SimpleNamespace

import encre_agent.firmiana.bus as bus_mod
import encre_agent.firmiana.gate as gate_mod
from encre_agent.firmiana.bus import (
    ProactiveReportBus,
    build_memory_followup_report,
    build_uncertainty_check_report,
)
from encre_agent.firmiana.gate import ProactiveReportGate


def _cfg(monkeypatch, overrides: dict):
    """Force the gate's hot config to a controlled dict (no disk read)."""
    monkeypatch.setattr(gate_mod, "_hot_config", lambda: dict(overrides))


def _quiet(monkeypatch, in_quiet: bool):
    """Force the quiet-hours signal so tests are timezone-independent."""
    monkeypatch.setattr(gate_mod, "_in_quiet_hours", lambda *_a, **_k: in_quiet)


def test_report_allowed_when_idle(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    assert ProactiveReportGate().allow("memory_followup", now=1000.0) is True


def test_master_switch_off_blocks(monkeypatch):
    _cfg(monkeypatch, {"autonomy_enabled": False})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    assert ProactiveReportGate().allow("memory_followup", now=1000.0) is False


def test_quiet_hours_block(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, True)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    assert ProactiveReportGate().allow("memory_followup", now=1000.0) is False


def test_daily_budget_exhausted(monkeypatch):
    _cfg(monkeypatch, {"autonomy_daily_budget": 1})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    gate = ProactiveReportGate()
    gate.record(now=1000.0)
    # Window cap 1 already charged -> the next message is refused.
    assert gate.allow("memory_followup", now=2000.0) is False


def test_min_gap_too_soon_then_ok(monkeypatch):
    _cfg(
        monkeypatch,
        {"autonomy_daily_budget": 100},
    )
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    gate = ProactiveReportGate()
    gate.record(now=1000.0)
    assert gate.allow("memory_followup", now=1100.0) is False  # 100s < 900s
    assert gate.allow("memory_followup", now=2000.0) is True  # 1000s >= 900s


def test_every_kind_is_idle_gated(monkeypatch):
    """Unrequested reports only speak when the user is away; no kind is exempt."""
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: False)
    gate = ProactiveReportGate()
    for kind in ("memory_followup", "uncertainty_check", "conversation"):
        assert gate.allow(kind, now=1000.0) is False


def test_bus_emits_when_allowed(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    sent: list[dict] = []
    monkeypatch.setattr(
        bus_mod, "emit_firmiana_report", lambda payload: sent.append(payload) or True
    )
    bus = ProactiveReportBus()
    entry = SimpleNamespace(content="a promise", metadata={}, id="c-9")
    event = {"entry": entry, "stage": 0}
    bus._on_event("commitment_due", event)
    assert len(sent) == 1
    assert sent[0]["kind"] == "memory_followup"


def test_bus_ignores_autonomy_run(monkeypatch):
    """A finished self-run the user asked for is not pushed into Firmiana."""
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    sent: list[dict] = []
    monkeypatch.setattr(
        bus_mod, "emit_firmiana_report", lambda payload: sent.append(payload) or True
    )
    bus = ProactiveReportBus()
    event = SimpleNamespace(
        kind="autonomy_run",
        payload={"kind": "commitment", "reason": "r", "max_turns": 4, "session_id": "s"},
    )
    bus._on_event("autonomy_run", event)
    assert sent == []


def test_bus_ignores_other_kinds(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    sent: list[dict] = []
    monkeypatch.setattr(
        bus_mod, "emit_firmiana_report", lambda payload: sent.append(payload) or True
    )
    bus = ProactiveReportBus()
    bus._on_event("memory_candidate", SimpleNamespace(payload={}))
    assert sent == []


def test_bus_records_only_on_emit(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    # emit fails -> budget/min-gap must NOT be charged.
    monkeypatch.setattr(bus_mod, "emit_firmiana_report", lambda _payload: False)
    bus = ProactiveReportBus()
    entry = SimpleNamespace(content="a promise", metadata={}, id="c-4")
    event = {"entry": entry, "stage": 0}
    bus._on_event("commitment_due", event)
    # First emit failed, so the gate was not charged: a retry still allowed.
    sent_again: list[dict] = []
    monkeypatch.setattr(bus_mod, "emit_firmiana_report", lambda p: sent_again.append(p) or True)
    bus._on_event("commitment_due", event)
    assert len(sent_again) == 1
    # Within min-gap this is now refused (charged by the successful emit).
    bus._on_event("commitment_due", event)
    assert len(sent_again) == 1


# ── B-class: memory-driven follow-up ─────────────────────────────────────────


def test_memory_followup_builder_shape():
    entry = SimpleNamespace(
        content="summarize the weekly report",
        metadata={"deadline_ts": 1700000000.0},
        id="c-1",
    )
    report = build_memory_followup_report(entry, stage=1)
    assert report is not None
    assert report["session_id"] == "firmiana-main"
    assert report["kind"] == "memory_followup"
    assert "summarize the weekly report" in report["text"]
    assert report["evidence"]["source"] == "due_commitment"
    assert report["evidence"]["notify_stage"] == 1
    assert "ts" in report


def test_memory_followup_builder_drops_empty():
    entry = SimpleNamespace(content="", metadata={}, id="c-2")
    assert build_memory_followup_report(entry, stage=0) is None


def test_memory_followup_routed_and_idle_gated(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    entry = SimpleNamespace(content="a promise", metadata={}, id="c-3")
    report = build_memory_followup_report(entry, stage=0)
    assert report is not None
    sent: list[dict] = []
    monkeypatch.setattr(bus_mod, "emit_firmiana_report", lambda p: sent.append(p) or True)
    bus = ProactiveReportBus()
    # User is idle -> the B-class report is admitted.
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    bus._emit_gated(report, "memory_followup")
    assert len(sent) == 1
    assert sent[0]["kind"] == "memory_followup"
    # User active -> idle gate refuses it.
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: False)
    bus2 = ProactiveReportBus()
    bus2._emit_gated(report, "memory_followup")
    assert len(sent) == 1  # unchanged


# ── uncertainty check (self-evolution asks the user) ─────────────────────────


def test_uncertainty_builder_low_confidence_destructive():
    event = SimpleNamespace(
        payload={
            "task_id": "t-1",
            "kind": "preference",
            "action": "discard",
            "confidence": 0.2,
            "reason": "looks stale",
        }
    )
    report = build_uncertainty_check_report(event)
    assert report is not None
    assert report["session_id"] == "firmiana-main"
    assert report["kind"] == "uncertainty_check"
    assert report["evidence"]["action"] == "discard"
    assert report["evidence"]["confidence"] == 0.2


def test_uncertainty_builder_drops_non_uncertain():
    # Destructive but high-confidence -> not uncertainty.
    hi = SimpleNamespace(
        payload={"task_id": "t", "kind": "k", "action": "discard", "confidence": 0.9, "reason": "r"}
    )
    assert build_uncertainty_check_report(hi) is None
    # Low-confidence but non-destructive (keep/promote) -> not uncertainty.
    keep = SimpleNamespace(
        payload={"task_id": "t", "kind": "k", "action": "keep", "confidence": 0.1, "reason": "r"}
    )
    assert build_uncertainty_check_report(keep) is None


def test_uncertainty_builder_malformed_dropped():
    assert build_uncertainty_check_report(SimpleNamespace(payload=None)) is None


def test_bus_routes_arbitration_to_uncertainty(monkeypatch):
    _cfg(monkeypatch, {})
    _quiet(monkeypatch, False)
    sent: list[dict] = []
    monkeypatch.setattr(bus_mod, "emit_firmiana_report", lambda p: sent.append(p) or True)
    # uncertainty_check is idle-gated: only admitted while the user is idle.
    monkeypatch.setattr(ProactiveReportGate, "_user_idle", lambda _self: True)
    bus = ProactiveReportBus()
    event = SimpleNamespace(
        kind="arbitration_verdict",
        payload={
            "task_id": "t", "kind": "k", "action": "replace",
            "confidence": 0.3, "reason": "r",
        },
    )
    bus._on_event("arbitration_verdict", event)
    assert len(sent) == 1
    assert sent[0]["kind"] == "uncertainty_check"
