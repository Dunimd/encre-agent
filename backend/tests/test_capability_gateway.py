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

"""Capability Gateway + Effect Intent/Reconciler coverage."""


import asyncio

import pytest

from encre.capability_gateway import (
    CapabilityDescriptor,
    CapabilityGateway,
    CapabilityKind,
    IdempotencyMode,
    SideEffect,
)
from encre.contracts.decisions import PolicyDecision
from encre.effects import EffectReconciler, EffectStatus
from encre.kernel.services import get_store, set_store
from encre.recovery import IdempotencyLedger
from encre.tools.base import build_tool
from encre.storage.memory import MemoryStore


@pytest.fixture
def ledger():
    previous = get_store()
    set_store(MemoryStore())
    try:
        yield IdempotencyLedger("session/test")
    finally:
        set_store(previous)


def _write_tool(calls: list[dict] | None = None):
    async def _execute(**kwargs):
        if calls is not None:
            calls.append(kwargs)
        return "written"

    return build_tool(
        name="file_write",
        description="write a file",
        input_schema={
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path"],
        },
        execute=_execute,
        semantic_type="write",
    )


def _read_tool():
    async def _execute(**kwargs):
        return "contents"

    return build_tool(
        name="file_read",
        description="read a file",
        input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
        execute=_execute,
        is_readonly=True,
    )


def test_descriptor_inference_and_side_effect() -> None:
    write_desc = CapabilityDescriptor.from_tool(_write_tool(), args={"path": "a.txt"})
    assert write_desc.id == "file_write"
    assert write_desc.side_effect is SideEffect.WRITE
    assert write_desc.idempotency is IdempotencyMode.KEYED
    assert write_desc.requires_effect_intent
    assert "filesystem:write" in write_desc.permissions

    read_desc = CapabilityDescriptor.from_tool(_read_tool(), args={"path": "a.txt"})
    assert read_desc.side_effect is SideEffect.READ
    assert not read_desc.requires_effect_intent

    plugin_tool = build_tool(
        name="plugin__remote_write",
        description="remote write",
        input_schema={},
        execute=lambda **_: "ok",
        source="plugin",
    )
    plugin_desc = CapabilityDescriptor.from_tool(plugin_tool)
    assert plugin_desc.kind is CapabilityKind.PLUGIN
    assert plugin_desc.side_effect is SideEffect.EXTERNAL

    destructive = build_tool(
        name="file_delete",
        description="delete a file",
        input_schema={},
        execute=lambda **_: "ok",
        is_destructive=True,
    )
    assert CapabilityDescriptor.from_tool(destructive).side_effect is SideEffect.IRREVERSIBLE


def test_admission_requires_policy_and_valid_schema() -> None:
    gateway = CapabilityGateway()
    desc = CapabilityDescriptor.from_tool(_write_tool(), args={"path": "a.txt"})
    denied = gateway.admit(desc, {"path": "a.txt"}, None)
    assert denied.denied
    assert denied.decision.decision.value == "deny"

    ask = gateway.admit(desc, {"path": "a.txt"}, PolicyDecision.ask("needs confirmation"))
    assert ask.denied

    invalid = gateway.admit(
        desc,
        {},
        PolicyDecision.allow("ok", policy_id="test"),
    )
    assert invalid.denied
    assert "missing required field" in invalid.reason

    allowed = gateway.admit(
        desc,
        {"path": "a.txt"},
        PolicyDecision.allow("ok", policy_id="test"),
    )
    assert allowed.allowed


def test_gateway_executes_with_effect_intent_and_observation(ledger) -> None:
    calls: list[dict] = []
    tool = _write_tool(calls)
    desc = CapabilityDescriptor.from_tool(tool, args={"path": "a.txt"})
    gateway = CapabilityGateway(idempotency=ledger)
    seen: list[tuple] = []

    execution = asyncio.run(
        gateway.execute(
            desc,
            {"path": "a.txt", "content": "hi"},
            lambda args: tool.execute(**args),
            decision=PolicyDecision.allow("ok", policy_id="test"),
            idem_key="file_write|stable-key",
            turn_key="turn-1",
            on_effect=lambda intent, obs: seen.append((intent, obs)),
        )
    )

    assert execution.succeeded
    assert execution.final_result == "written"
    assert calls == [{"path": "a.txt", "content": "hi"}]
    assert execution.intent is not None
    assert execution.intent.intent_id == "file_write|stable-key"
    assert execution.intent.side_effect == "write"
    assert execution.observation is not None
    assert execution.observation.status is EffectStatus.SUCCEEDED
    assert len(seen) == 1
    record = ledger.lookup("file_write|stable-key")
    assert record is not None
    assert record.status == "succeeded"
    assert record.capability_id == "file_write"
    assert record.side_effect == "write"
    assert record.idempotency == "keyed"


def test_gateway_denies_without_invoking_tool(ledger) -> None:
    calls: list[dict] = []
    tool = _write_tool(calls)
    desc = CapabilityDescriptor.from_tool(tool, args={"path": "a.txt"})
    gateway = CapabilityGateway(idempotency=ledger)

    execution = asyncio.run(
        gateway.execute(
            desc,
            {"path": "a.txt"},
            lambda args: tool.execute(**args),
            decision=PolicyDecision.deny("not allowed", policy_id="test"),
        )
    )

    assert not execution.succeeded
    assert "capability denied" in execution.final_result
    assert calls == []
    assert ledger.records() == []


def test_effect_requires_bound_ledger() -> None:
    calls: list[dict] = []
    tool = _write_tool(calls)
    desc = CapabilityDescriptor.from_tool(tool, args={"path": "a.txt"})
    gateway = CapabilityGateway(idempotency=None)

    execution = asyncio.run(
        gateway.execute(
            desc,
            {"path": "a.txt"},
            lambda args: tool.execute(**args),
            decision=PolicyDecision.allow("ok", policy_id="test"),
        )
    )

    assert not execution.succeeded
    assert "effect journal" in execution.final_result
    assert calls == []


def test_unknown_effect_refused_then_reconciled(ledger) -> None:
    calls: list[dict] = []
    tool = _write_tool(calls)
    desc = CapabilityDescriptor.from_tool(tool, args={"path": "a.txt"})
    key = "file_write|crash-key"
    ledger.mark_started(
        key,
        "file_write",
        {"path": "a.txt"},
        "turn-1",
        capability_id="file_write",
        side_effect="write",
        idempotency="keyed",
    )

    gateway = CapabilityGateway(idempotency=ledger)
    execution = asyncio.run(
        gateway.execute(
            desc,
            {"path": "a.txt"},
            lambda args: tool.execute(**args),
            decision=PolicyDecision.allow("ok", policy_id="test"),
            idem_key=key,
        )
    )
    assert not execution.succeeded
    assert execution.final_result.startswith("[idempotency-guard]")
    assert calls == []
    assert execution.observation is not None
    assert execution.observation.status is EffectStatus.UNKNOWN

    unresolved = EffectReconciler(ledger).reconcile_key(key)
    assert unresolved is not None
    assert not unresolved.resolved
    assert unresolved.observation.status is EffectStatus.UNKNOWN
    assert ledger.lookup(key).status == "unknown"

    resolved = EffectReconciler(
        ledger,
        verifier=lambda record: (EffectStatus.SUCCEEDED, "verified on disk"),
    ).reconcile_key(key)
    assert resolved is not None
    assert resolved.resolved
    assert resolved.observation.status is EffectStatus.RECONCILED
    assert ledger.lookup(key).status == "succeeded"


def test_reconciler_verifier_failure_stays_unknown(ledger) -> None:
    ledger.mark_started(
        "k",
        "file_write",
        {"path": "b.txt"},
        "turn-2",
        capability_id="file_write",
        side_effect="write",
        idempotency="keyed",
    )

    def _boom(_record):
        raise RuntimeError("probe failed")

    outcome = EffectReconciler(ledger, verifier=_boom).reconcile_all()[0]
    assert not outcome.resolved
    assert outcome.observation.status is EffectStatus.UNKNOWN
    assert ledger.lookup("k").status == "unknown"
