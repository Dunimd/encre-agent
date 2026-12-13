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

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre.improve.evolution import proactive as proactive_mod
from encre.improve.evolution.engine import SelfEvolutionEngine
from encre.improve.evolution.proactive import AutonomyPlan, ProactiveGovernor
from encre.loop import EncreLoop
from encre.memdir.arbitration import (
    KIND_CURATE,
    KIND_GRAY_REVIEW,
    ArbitrationExecutor,
    ArbitrationQueue,
)
from encre.memdir.groom import assess_memory_groom, enqueue_memory_groom
from encre.memdir.judgment import MemoryCandidate
from encre.memdir.layers import MemoryEntry, MemoryLayerStore
from encre.session import EncreSession
from encre.tools.registry import ToolRegistry
from encre.utils.types import BackendFinish, BackendText, BackendToolCall


class _ScriptedBackend(BaseBackend):
    def __init__(self) -> None:
        self.chat_calls = 0
        self.write_attempted = False

    async def chat(
        self,
        messages,
        tools=None,
        tool_choice="auto",
        temperature=0.0,
        max_tokens=4096,
        stream=True,
        enable_caching=False,
        cache_edits_state=None,
    ):
        del tools, tool_choice, temperature, max_tokens, stream
        del enable_caching, cache_edits_state
        self.chat_calls += 1
        system = "\n".join(str(message.get("content") or "") for message in messages if message.get("role") == "system")
        if "nightly curator" in system:
            yield BackendText(
                text=(
                    '{"action":"merge","statement":"Signed approval is required for every release.",'
                    '"type":"fact","confidence":0.49,"reason":"same requirement"}'
                )
            )
        elif not self.write_attempted:
            self.write_attempted = True
            yield BackendToolCall(
                id="groom-write-attempt",
                name="file_write",
                arguments=json.dumps({"file_path": "should-not-exist.txt", "content": "blocked"}),
            )
            yield BackendFinish(
                reason="tool_calls",
                usage={"input_tokens": 10, "output_tokens": 5},
            )
            return
        else:
            yield BackendText(text="read-only audit complete")
        yield BackendFinish(
            reason="stop",
            usage={"input_tokens": 20, "output_tokens": 9},
        )

    def supports_tool_calling(self) -> bool:
        return True

    def context_window_size(self) -> int:
        return 1_000_000

    def supports_prompt_caching(self) -> bool:
        return False

    async def aclose(self) -> None:
        return None


def _real_loop(tmp_path, monkeypatch, backend):
    from encre.agent import EncreAgent
    from encre.builtin_plugins.file_write.tool import file_write_tool

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    registry = ToolRegistry()
    registry.register(file_write_tool)
    config = EncreConfig(
        model="test-model",
        backend_type="openai",
        api_key="sk-not-a-real-key",
        permission_mode="bypass",
        max_turns=4,
        max_tokens=512,
        log_level="ERROR",
        enable_prompt_caching=False,
        workspace="",
    )
    with patch("encre.loop.create_backend", return_value=backend):
        return EncreLoop(
            config,
            EncreSession(config),
            registry,
            agent_factory=EncreAgent,
        )


@pytest.fixture
def isolated_evolution_engine():
    import encre.improve.evolution.engine as engine_module

    previous = engine_module._shared_engine
    engine_module._shared_engine = None
    try:
        yield
    finally:
        current = engine_module._shared_engine
        if current is not None:
            current.stop()
        engine_module._shared_engine = previous


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    return MemoryLayerStore(root=tmp_path / "memory")


def _candidate(
    content: str,
    *,
    session_id: str,
    origin: str = "",
    confidence: float | None = None,
) -> MemoryCandidate:
    return MemoryCandidate(
        content=content,
        significance=0.7,
        confidence=confidence,
        reasons=["real behavior test"],
        suggested_type="fact",
        session_id=session_id,
        metadata={"origin": origin} if origin else {},
    )


def test_autonomy_confirmation_is_audit_only(store):
    entry = store.intake(_candidate("The user prefers concise answers.", session_id="user-1"))
    before = entry.confidence

    for _ in range(3):
        store.record_access(entry.id, kind="confirm", source="autonomy")

    audited = store.buffer()[0]
    assert audited.confidence == before
    assert audited.decay.confirmations == 3
    assert audited.decay.autonomy_confirmations == 3
    assert audited.decay.user_confirmations == 0
    assert store.long_term() == []

    store.record_access(entry.id, kind="confirm", source="user")
    store.record_access(entry.id, kind="confirm", source="user")
    promoted = store.long_term()[0]
    assert promoted.decay.user_confirmations == 2
    assert promoted.confidence > before


def test_machine_sessions_do_not_count_as_independent_observations(store):
    content = "The project uses pnpm for package management."
    store.intake(_candidate(content, session_id="autonomy-1", origin="autonomy"))
    store.intake(_candidate(content, session_id="autonomy-2", origin="autonomy"))

    buffered = store.buffer()[0]
    assert buffered.decay.observations == 2
    assert buffered.metadata["observed_sessions"] == []
    assert store.long_term() == []

    store.intake(_candidate(content, session_id="user-1"))
    assert store.long_term() == []
    store.intake(_candidate(content, session_id="user-2"))
    assert len(store.long_term()) == 1


def test_autonomy_origin_cannot_be_overridden_by_candidate(tmp_path, monkeypatch):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "engine-data"))
    engine = SelfEvolutionEngine()
    store = engine.memory_layers
    engine.mark_autonomy_run("autonomy-origin", kind="memory_groom", reason="test")

    entry = store.intake(
        _candidate(
            "A machine-generated observation.",
            session_id="autonomy-origin",
            origin="explicit_suggestion",
        )
    )

    assert entry.metadata["origin"] == "autonomy"
    assert entry.metadata["origin_run"] == "autonomy-origin"
    assert entry.metadata["machine_generated"] is True


def test_stable_profile_requires_user_confirmations(store, monkeypatch):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(store.layers_dir.parent / "engine-data"))
    engine = SelfEvolutionEngine()
    engine.memory_layers = store
    entry = MemoryEntry(
        content="The user prefers concise answers.",
        type="fact",
        confidence=0.8,
        metadata={"origin": "autonomy", "machine_generated": True},
    )
    store.store(entry)
    for _ in range(2):
        store.record_access(entry.id, kind="confirm", source="autonomy")
    assert engine.stable_profile_entries() == []

    for _ in range(2):
        store.record_access(entry.id, kind="confirm", source="user")
    assert [item.id for item in engine.stable_profile_entries()] == [entry.id]


def test_curation_merge_never_raises_confidence(store, tmp_path):
    first = MemoryEntry(content="Alpha deployment detail.", type="fact", confidence=0.3)
    second = MemoryEntry(content="Beta deployment detail.", type="fact", confidence=0.4)
    store.store(first)
    store.store(second)
    queue = ArbitrationQueue(str(tmp_path / "arbitration.jsonl"))
    queue.enqueue_curate(
        {
            "curate_key": "merge-low-confidence",
            "entries": [
                {"id": first.id, "content": first.content, "type": "fact", "confidence": 0.3},
                {"id": second.id, "content": second.content, "type": "fact", "confidence": 0.4},
            ],
        }
    )

    async def submit(_messages, _max_tokens):
        return '{"action":"merge","statement":"Alpha and Beta deployment details.","type":"fact","confidence":0.99,"reason":"combine"}'

    result = asyncio.run(ArbitrationExecutor(store, queue, submit_fn=submit).drain_async(1))
    merged = next(entry for entry in store.long_term() if entry.content == "Alpha and Beta deployment details.")
    assert result["done"] == 1
    assert merged.confidence == pytest.approx(0.4)
    assert merged.decay.confirmations == 0


def test_memory_groom_assessment_uses_measurable_deficits(store):
    clean = assess_memory_groom(store, now=1_800_000_000.0)
    assert clean["qualifies"] is False

    statements = (
        "The apartment lease renews in September.",
        "The bicycle chain needs lubricant.",
        "The telescope mirror requires cleaning.",
        "The sourdough starter lives in the refrigerator.",
        "The pottery kiln reaches cone six.",
        "The train ticket uses a flexible refund fare.",
        "The violin strings are synthetic core.",
        "The balcony herbs need morning sunlight.",
    )
    for index, statement in enumerate(statements):
        store.intake(_candidate(statement, session_id=f"user-{index}"))

    crowded = assess_memory_groom(store, now=1_800_000_000.0)
    assert crowded["buffer"] == 8
    assert crowded["qualifies"] is True
    assert "buffer 8 >= 8" in crowded["reasons"]


def test_memory_groom_enqueues_duplicates_through_arbitration(store, tmp_path):
    first = MemoryEntry(
        content="The release checklist requires a signed approval record.",
        type="fact",
        confidence=0.4,
    )
    second = MemoryEntry(
        content="The release checklist requires a signed approval record every time.",
        type="fact",
        confidence=0.45,
    )
    store.store(first)
    store.store(second)
    queue = ArbitrationQueue(str(tmp_path / "arbitration.jsonl"))

    summary = enqueue_memory_groom(store, queue)

    assert summary["merges_queued"] == 1
    assert len(queue.pending()) == 1
    assert queue.pending()[0].kind == KIND_CURATE


def test_governor_selects_single_memory_groom_duty(monkeypatch):
    cfg = {
        "autonomy_enabled": True,
        "autonomy_idle_after": 1800,
        "autonomy_daily_budget": 6,
        "autonomy_quiet_start": 0,
        "autonomy_quiet_end": 7,
        "autonomy_max_turns": 8,
    }
    monkeypatch.setattr(proactive_mod, "_hot_config", lambda: dict(cfg))
    monkeypatch.setattr(
        proactive_mod.time,
        "localtime",
        lambda *_args: SimpleNamespace(tm_hour=12),
    )
    governor = ProactiveGovernor()
    now = 1_800_000_000.0
    governor._last_activity = now - 1800

    plan = governor.plan(
        [],
        memory_groom={
            "qualifies": True,
            "reasons": ["duplicate pairs 1"],
            "buffer": 0,
            "duplicates": 1,
            "stale_unconfirmed": 0,
            "orphans": 0,
            "conflicts": 0,
            "arbitration_pending": 0,
        },
        now=now,
    )

    assert plan is not None
    assert plan.kind == "memory_groom"
    assert plan.key == "memory-groom"
    assert "duplicate pairs 1" in plan.reason


def test_memory_profile_write_is_not_readonly():
    from encre.kernel.services import get_store, set_store

    previous_store = get_store()
    try:
        from encre.builtin_plugins.memory.tool import memory_profile_tool

        assert memory_profile_tool.is_readonly({"field": "language_preference"}) is True
        assert memory_profile_tool.is_readonly({"field": "language_preference", "value": "Chinese"}) is False
    finally:
        set_store(previous_store)


def test_concurrent_drains_claim_distinct_tasks(store, tmp_path):
    queue = ArbitrationQueue(str(tmp_path / "arbitration.jsonl"))
    queue.enqueue(KIND_GRAY_REVIEW, {"entry_id": "one", "content": "first task"})
    queue.enqueue(KIND_GRAY_REVIEW, {"entry_id": "two", "content": "second task"})
    calls: list[str] = []

    async def submit(messages, _max_tokens):
        calls.append(messages[-1]["content"])
        await asyncio.sleep(0)
        return ""

    executor = ArbitrationExecutor(store, queue, submit_fn=submit)

    async def run_both():
        return await asyncio.gather(executor.drain_async(1), executor.drain_async(1))

    result = asyncio.run(run_both())
    assert len(calls) == 2
    assert calls[0] != calls[1]
    assert [task.attempts for task in queue.pending()] == [1, 1]
    assert result[0]["remaining"] == result[1]["remaining"] == 2


@pytest.mark.usefixtures("isolated_evolution_engine")
def test_autonomy_governor_starts_before_first_turn(
    tmp_path,
    monkeypatch,
):
    backend = _ScriptedBackend()
    loop = _real_loop(tmp_path, monkeypatch, backend)
    from encre.improve.evolution.engine import get_shared_evolution_engine
    from encre.improve.autonomy.governor import get_shared_autonomy_governor

    governor = get_shared_autonomy_governor(get_shared_evolution_engine())
    assert governor._task is None

    async def exercise():
        governor.ensure_started()
        task = governor._task
        assert task is not None
        assert not task.done()
        await governor.stop()
        await loop.aclose()

    asyncio.run(exercise())


@pytest.mark.usefixtures("isolated_evolution_engine")
def test_memory_groom_delegates_readonly_and_performs_real_merge(
    tmp_path,
    monkeypatch,
):
    backend = _ScriptedBackend()
    loop = _real_loop(tmp_path, monkeypatch, backend)
    first = MemoryEntry(
        content="Every release needs a signed approval record.",
        type="fact",
        confidence=0.4,
    )
    second = MemoryEntry(
        content="Every release needs a signed approval record before deployment.",
        type="fact",
        confidence=0.45,
    )
    loop.memory_layers.store(first)
    loop.memory_layers.store(second)
    plan = AutonomyPlan(
        kind="memory_groom",
        prompt="Review the measured memory maintenance deficit.",
        max_turns=3,
        reason="duplicate pairs 1",
        key="memory-groom",
    )

    async def exercise():
        try:
            with patch("encre.loop.create_backend", return_value=backend):
                await loop._execute_autonomy_plan(loop.evolution_engine, plan)
        finally:
            await loop.aclose()

    asyncio.run(exercise())

    merged = next(entry for entry in loop.memory_layers.long_term() if entry.content == "Signed approval is required for every release.")
    assert merged.confidence <= 0.45
    assert loop.memory_layers.get(first.id).superseded_by == merged.id
    assert loop.memory_layers.get(second.id).superseded_by == merged.id
    assert backend.write_attempted is True
    assert not (tmp_path / "should-not-exist.txt").exists()
