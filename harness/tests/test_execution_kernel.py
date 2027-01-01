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

import asyncio
import socket
from types import SimpleNamespace

import pytest

from encre.config import EncreConfig
from encre.contracts.delegation import DelegationRequest, DelegationResult
from encre.dag.executor import DagExecutor
from encre.delegation import DelegationEngine
from encre.execution import (
    ExecutionConflict,
    ExecutionKernel,
    ExecutionStatus,
    LostExecutionOwnership,
    session_execution_id,
)
from encre.loop import EncreLoop
from encre.scheduler import EncreScheduler
from encre.scheduler_models import JobState
from encre.session import EncreSession
from encre.storage.memory import MemoryStore
from encre.dag.planner import TaskNode, TaskTree
from encre.utils.types import Finish, create_finish


def _kernel(
    store: MemoryStore,
    *,
    owner_id: str,
    lease_seconds: float = 60.0,
) -> ExecutionKernel:
    return ExecutionKernel(
        store=store,
        root="/execution",
        owner_id=owner_id,
        lease_seconds=lease_seconds,
    )


def test_compare_and_swap_is_atomic_contract() -> None:
    store = MemoryStore()
    assert store.compare_and_swap("k", None, b"one") is True
    assert store.compare_and_swap("k", None, b"two") is False
    assert store.compare_and_swap("k", b"one", b"two") is True
    assert store.read("k") == b"two"


def test_claim_rejects_second_live_owner() -> None:
    store = MemoryStore()
    first = _kernel(store, owner_id="host:101:first")
    second = _kernel(store, owner_id="host:102:second")

    claim = first.claim("job-1", kind="delegation")
    with pytest.raises(ExecutionConflict):
        second.claim("job-1", kind="delegation")

    record = first.get("job-1")
    assert record is not None
    assert record.status is ExecutionStatus.RUNNING
    assert record.claim().fence == claim.fence


def test_stale_owner_is_recovered_with_a_new_fence() -> None:
    store = MemoryStore()
    dead_pid = 2_147_483_647
    dead_owner = f"{socket.gethostname()}:{dead_pid}:dead"
    old_kernel = _kernel(store, owner_id=dead_owner)
    old_claim = old_kernel.claim("job-2", kind="delegation")

    live_kernel = _kernel(store, owner_id=f"{socket.gethostname()}:999999:live")
    recovered = live_kernel.recover_orphaned()
    assert [record.execution_id for record in recovered] == ["job-2"]
    assert live_kernel.get("job-2").status is ExecutionStatus.QUEUED

    new_claim = live_kernel.claim("job-2", kind="delegation")
    assert new_claim.fence > old_claim.fence
    with pytest.raises(LostExecutionOwnership):
        old_kernel.settle(old_claim, ExecutionStatus.COMPLETED)


def test_heartbeat_and_settle_commit_only_with_current_fence() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:201:owner", lease_seconds=30.0)
    claim = kernel.claim("job-3", kind="session_turn")
    renewed = kernel.heartbeat(claim)
    assert renewed.fence == claim.fence
    assert renewed.lease_until >= claim.lease_until

    record = kernel.settle(
        renewed,
        ExecutionStatus.COMPLETED,
        result={"answer": "ok"},
    )
    assert record.status is ExecutionStatus.COMPLETED
    assert record.result == {"answer": "ok"}
    with pytest.raises(LostExecutionOwnership):
        kernel.heartbeat(renewed)


def test_settled_generation_does_not_consume_the_attempt_budget() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:301:owner")
    kernel.max_attempts = 2

    for turn in range(5):
        claim = kernel.claim("session:one", kind="session_turn")
        record = kernel.settle(
            claim,
            ExecutionStatus.COMPLETED,
            result={"turn": turn},
        )
        assert record.attempt == 1
        assert record.recovery_count == 0


def test_recover_orphaned_skips_unclaimed_queued_records() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:501:owner")
    kernel.enqueue("job-queued", kind="scheduler")

    assert kernel.recover_orphaned() == []
    assert kernel.recover_orphaned() == []
    record = kernel.get("job-queued")
    assert record is not None
    assert record.status is ExecutionStatus.QUEUED
    assert record.recovery_count == 0


def test_claim_quarantines_and_persists_when_attempt_budget_exhausted() -> None:
    store = MemoryStore()
    dead_pid = 2_147_483_647
    dead_owner = f"{socket.gethostname()}:{dead_pid}:dead"
    kernel = _kernel(store, owner_id=dead_owner, lease_seconds=30.0)
    kernel.max_attempts = 1
    kernel.claim("job-budget", kind="task")

    expired = kernel.get("job-budget")
    assert expired is not None
    expired.lease_until = 0.0
    store.write(kernel._key("job-budget"), expired.to_bytes())

    successor = _kernel(store, owner_id="host:600:new", lease_seconds=30.0)
    successor.max_attempts = 1
    with pytest.raises(ExecutionConflict, match="attempt budget"):
        successor.claim("job-budget", kind="task")

    persisted = successor.get("job-budget")
    assert persisted is not None
    assert persisted.status is ExecutionStatus.QUARANTINED
    assert persisted.owner_id == ""
    assert persisted.claim_token == ""
    assert persisted.lease_until == 0.0


def test_recover_orphaned_does_not_clobber_fresh_claim(monkeypatch) -> None:
    store = MemoryStore()
    dead_pid = 2_147_483_647
    dead_owner = f"{socket.gethostname()}:{dead_pid}:dead"
    old_kernel = _kernel(store, owner_id=dead_owner, lease_seconds=30.0)
    old_kernel.claim("job-race", kind="delegation")

    stale = old_kernel.get("job-race")
    assert stale is not None
    stale.lease_until = 0.0
    store.write(old_kernel._key("job-race"), stale.to_bytes())

    live_kernel = _kernel(store, owner_id="host:700:live", lease_seconds=60.0)
    fresh = live_kernel.claim("job-race", kind="delegation")
    monkeypatch.setattr(live_kernel, "list_records", lambda: [stale])

    assert live_kernel.recover_orphaned() == []

    current = live_kernel.get("job-race")
    assert current is not None
    assert current.status is ExecutionStatus.RUNNING
    assert current.owner_id == fresh.owner_id
    assert current.claim_token == fresh.token
    assert current.fence == fresh.fence


@pytest.mark.asyncio
async def test_delegation_engine_recovers_orphaned_delegations_once() -> None:
    store = MemoryStore()
    dead_owner = f"{socket.gethostname()}:2147483647:dead"
    old = _kernel(store, owner_id=dead_owner)
    old.claim("delegation-orphan", kind="delegation:agent")

    live_kernel = _kernel(store, owner_id="host:511:owner")
    first = DelegationEngine(None, execution_kernel=live_kernel)
    record = live_kernel.get("delegation-orphan")
    assert record is not None
    assert record.status is ExecutionStatus.CANCELLED
    recovery_count = record.recovery_count

    # A second engine from another session shares the same live kernel and
    # must not rescan/rewrite the execution record.
    DelegationEngine(None, execution_kernel=live_kernel)
    after = live_kernel.get("delegation-orphan")
    assert after is not None
    assert after.recovery_count == recovery_count
    assert first._kernel is live_kernel


@pytest.mark.asyncio
async def test_loop_run_uses_the_durable_execution_claim() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:401:owner")
    config = EncreConfig(backend_type="openai", model="mock", api_key="test")
    first = EncreLoop(config, EncreSession(config))
    second = EncreLoop(config, EncreSession(config))
    second.session.id = first.session.id
    first.execution_kernel = kernel
    second.execution_kernel = kernel

    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_run(*_args, **_kwargs):
        started.set()
        await release.wait()
        yield create_finish("end_turn")

    first._run_owned = slow_run

    async def drain(loop: EncreLoop) -> list[object]:
        return [event async for event in loop.run("hello")]

    owner = asyncio.create_task(drain(first))
    await started.wait()

    conflict = await drain(second)
    assert any(isinstance(event, Finish) and event.reason == "error" for event in conflict)

    release.set()
    assert any(isinstance(event, Finish) for event in await owner)
    record = kernel.get(session_execution_id(first.session.id))
    assert record is not None
    assert record.status is ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_delegation_engine_uses_durable_records() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:501:owner")
    started = asyncio.Event()
    release = asyncio.Event()

    class Runner:
        async def run(self, **_kwargs):
            started.set()
            await release.wait()
            return {"content": "finished", "session_id": "child"}

    engine = DelegationEngine(Runner(), execution_kernel=kernel)
    handle = engine.spawn(DelegationRequest(prompt="work", session_id="parent"))
    await started.wait()

    running = kernel.get(handle.id)
    assert running is not None
    assert running.kind == "delegation:agent"
    assert running.status is ExecutionStatus.RUNNING
    assert [item.id for item in engine.active()] == [handle.id]

    release.set()
    result = await engine.wait(handle)
    settled = kernel.get(handle.id)
    assert result.content == "finished"
    assert settled is not None
    assert settled.status is ExecutionStatus.COMPLETED
    assert engine.active() == []


@pytest.mark.asyncio
async def test_two_schedulers_cannot_execute_one_job() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:601:owner")
    started = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []

    class FirstLoop:
        async def submit_delegation(self, request):
            calls.append("first")
            started.set()
            await release.wait()
            return DelegationResult(content="first owner", session_id="first")

    class SecondLoop:
        async def submit_delegation(self, request):
            calls.append("second")
            return DelegationResult(content="second owner", session_id="second")

    first = EncreScheduler(
        durable_path="/scheduler/jobs.json",
        execution_kernel=kernel,
    )
    job_id = first.schedule(name="single owner", prompt="run once", fire_at=1.0)
    second = EncreScheduler(
        durable_path="/scheduler/jobs.json",
        execution_kernel=kernel,
    )
    assert job_id in second._jobs

    first._agent_factory = lambda _config: SimpleNamespace(loop=FirstLoop())
    second._agent_factory = lambda _config: SimpleNamespace(loop=SecondLoop())
    owner = asyncio.create_task(first._execute_job(first._jobs[job_id]))
    await started.wait()
    await second._execute_job(second._jobs[job_id])

    release.set()
    await owner
    assert calls == ["first"]
    assert first._jobs[job_id].state in {JobState.COMPLETED, JobState.PENDING}
    record = kernel.get(f"scheduler:{job_id}")
    assert record is not None
    assert record.status is ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_dag_nodes_use_one_durable_fence() -> None:
    store = MemoryStore()
    kernel = _kernel(store, owner_id="host:701:owner")
    started = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []

    async def runner(node, _context):
        calls.append(node.id)
        started.set()
        await release.wait()
        return "node output"

    def make_tree() -> TaskTree:
        node = TaskNode(
            id="build",
            name="Build",
            description="Build the result",
        )
        return TaskTree(
            goal="ship",
            nodes={node.id: node},
            entry_nodes=[node.id],
            exit_nodes=[node.id],
        )

    first = DagExecutor(runner, execution_kernel=kernel)
    second = DagExecutor(runner, execution_kernel=kernel)
    workflow_id = "workflow-1"
    owner = asyncio.create_task(first.run(make_tree(), context={"workflow_id": workflow_id}))
    await started.wait()
    blocked = await second.run(make_tree(), context={"workflow_id": workflow_id})

    assert blocked.success is False
    assert blocked.node_results["build"].status == "failed"
    assert calls == ["build"]

    release.set()
    completed = await owner
    assert completed.success is True
    record = kernel.get(f"dag:{workflow_id}:build")
    assert record is not None
    assert record.status is ExecutionStatus.COMPLETED
