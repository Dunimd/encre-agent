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

"""Core ExecutionKernel fence tests: non-readonly side effects fail closed.

SPEC C.2: lease loss / expiry / superseded fence must reject side effects at
the ToolGateway / CapabilityGateway boundary with ``StaleFenceError`` /
``ExecutionOwnershipError`` (``LostExecutionOwnership``), never run them.
"""


import time
from typing import Any

import pytest

from encre.capability_gateway import (
    CapabilityDescriptor,
    CapabilityGateway,
    CapabilityKind,
    SideEffect,
)
from encre.config import EncreConfig
from encre.contracts.decisions import PolicyDecision
from encre.execution import (
    ExecutionKernel,
    ExecutionOwnershipError,
    ExecutionStatus,
    LostExecutionOwnership,
    StaleFenceError,
    execution_fence_scope,
    session_execution_id,
)
from encre.loop import EncreLoop
from encre.recovery import IdempotencyLedger, RecoveryEngine, RetryableExecutor
from encre.session import EncreSession
from encre.storage.memory import MemoryStore
from encre.utils.types import Finish, create_finish


def _kernel(store: MemoryStore, owner_id: str = "host:101:first", lease_seconds: float = 60.0) -> ExecutionKernel:
    return ExecutionKernel(
        store=store,
        root="/execution",
        owner_id=owner_id,
        lease_seconds=lease_seconds,
    )


def _write_desc() -> CapabilityDescriptor:
    return CapabilityDescriptor(
        id="file_write",
        kind=CapabilityKind.BUILTIN,
        side_effect=SideEffect.WRITE,
        input_schema={"type": "object"},
    )


def _read_desc() -> CapabilityDescriptor:
    return CapabilityDescriptor(
        id="file_read",
        kind=CapabilityKind.BUILTIN,
        side_effect=SideEffect.READ,
        input_schema={"type": "object"},
    )


def test_fence_error_aliases_share_catch_type() -> None:
    assert StaleFenceError is LostExecutionOwnership
    assert ExecutionOwnershipError is LostExecutionOwnership


def test_kernel_verify_rejects_expired_superseded_and_settled_claims() -> None:
    store = MemoryStore()
    k1 = _kernel(store, "host:1:one")
    k2 = _kernel(store, "host:2:two")
    claim = k1.claim("job-1", kind="task")
    k1.verify(claim)  # live claim passes

    # Expired lease on disk is rejected even if local claim deadline differs.
    store_write_claim_expired(k1, claim)
    with pytest.raises(LostExecutionOwnership):
        k1.verify(claim)

    # Reclaim after lease expiry supersedes fence/token of old claim.
    fresh = k2.claim("job-1", kind="task")
    assert fresh.fence > claim.fence
    with pytest.raises(LostExecutionOwnership):
        k1.verify(claim)
    k2.verify(fresh)

    # Settled (completed/cancelled) execution no longer accepts side effects.
    k2.settle(fresh, ExecutionStatus.COMPLETED)
    with pytest.raises(LostExecutionOwnership):
        k2.verify(fresh)


def store_write_claim_expired(kernel: ExecutionKernel, claim: Any) -> None:
    def expire(current: Any) -> Any:
        current.lease_until = time.time() - 10
        return current

    kernel._mutate(claim.execution_id, expire)


def _gw_with_ledger(monkeypatch: pytest.MonkeyPatch, store: MemoryStore) -> CapabilityGateway:
    monkeypatch.setattr("encre.kernel.services.get_store", lambda: store)
    ledger = IdempotencyLedger("/idem/" + str(time.time_ns()))
    return CapabilityGateway(RecoveryEngine(), idempotency=ledger)


@pytest.mark.asyncio
async def test_gateway_blocks_side_effect_after_lease_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    store = MemoryStore()
    kernel = _kernel(store)
    claim = kernel.claim("job-exp", kind="session_turn")
    ran: list[str] = []

    async def side_effect(_args: dict[str, Any]) -> str:
        ran.append("write")
        return "ok"

    gw = _gw_with_ledger(monkeypatch, store)
    with execution_fence_scope(kernel, claim):
        # Live lease: write runs.
        res = await gw.execute(
            _write_desc(), {"path": "a"}, side_effect,
            decision=PolicyDecision.allow("ok", policy_id="test"),
        )
        assert res.succeeded and ran == ["write"]

        # Lease expires on disk before next side effect.
        store_write_claim_expired(kernel, claim)
        with pytest.raises(LostExecutionOwnership):
            await gw.execute(
                _write_desc(), {"path": "b"}, side_effect,
                decision=PolicyDecision.allow("ok", policy_id="test"),
            )
        assert ran == ["write"]

        # Read-only calls are not side effects and are not blocked by write fence.
        read_res = await gw.execute(
            _read_desc(), {}, side_effect,
            decision=PolicyDecision.allow("ok", policy_id="test"),
        )
        assert read_res.succeeded


@pytest.mark.asyncio
async def test_gateway_blocks_side_effect_when_fence_superseded_or_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = MemoryStore()
    k1 = _kernel(store, "host:1:one")
    _kernel(store, "host:2:two")
    claim = k1.claim("job-sup", kind="session_turn")
    ran: list[str] = []

    async def side_effect(_args: dict[str, Any]) -> str:
        ran.append("x")
        return "done"

    gw = _gw_with_ledger(monkeypatch, store)
    with execution_fence_scope(k1, claim) as ctx:
        # Cancel execution record (e.g. operator revoked).
        k1.cancel("job-sup", reason="revoked")
        with pytest.raises(ExecutionOwnershipError):
            await gw.execute(
                _write_desc(), {}, side_effect,
                decision=PolicyDecision.allow("ok", policy_id="test"),
            )
        assert ran == []
        assert ctx.lost is True  # sticky loss marker

        # Even an unrelated subsequent call refuses immediately.
        with pytest.raises(LostExecutionOwnership):
            await gw.execute(
                _write_desc(), {}, side_effect,
                decision=PolicyDecision.allow("ok", policy_id="test"),
            )

    # Explicit heartbeat loss signal also blocks before re-reading disk.
    store2 = MemoryStore()
    k3 = _kernel(store2, "host:3:three")
    claim3 = k3.claim("job-hb", kind="session_turn")
    with execution_fence_scope(k3, claim3) as ctx3:
        ctx3.mark_lost("heartbeat rejected stale fence")
        with pytest.raises(StaleFenceError):
            await gw.execute(
                _write_desc(), {}, side_effect,
                decision=PolicyDecision.allow("ok", policy_id="test"),
            )
        assert ran == []


@pytest.mark.asyncio
async def test_retryable_executor_never_retries_fence_loss() -> None:
    ex = RetryableExecutor(RecoveryEngine())
    attempts = 0

    async def losing(_args: dict[str, Any]) -> str:
        nonlocal attempts
        attempts += 1
        raise LostExecutionOwnership("execution fence is no longer current")

    with pytest.raises(LostExecutionOwnership):
        await ex.execute("file_write", {"path": "x"}, losing)
    assert attempts == 1


@pytest.mark.asyncio
async def test_loop_run_propagates_lease_and_blocks_side_effects_after_revoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = MemoryStore()
    monkeypatch.setattr("encre.kernel.services.get_store", lambda: store)
    kernel = _kernel(store)
    config = EncreConfig(backend_type="openai", model="mock", api_key="test")
    loop = EncreLoop(config, EncreSession(config))
    loop.execution_kernel = kernel
    ran: list[str] = []
    outcome: list[str] = []

    async def inner_run(*_args: Any, **_kwargs: Any):
        from encre.execution.scope import current_fence_context

        ctx = current_fence_context()
        outcome.append("ctx-present" if ctx is not None else "ctx-missing")
        exec_id = session_execution_id(loop.session.id)
        # Operator revokes execution lease mid-run.
        kernel.cancel(exec_id, reason="operator revoke")
        gw = CapabilityGateway(RecoveryEngine(), idempotency=IdempotencyLedger(f"/idem/{loop.session.id}"))
        try:
            await gw.execute(
                _write_desc(),
                {"path": "x"},
                _make_recorder(ran),
                decision=PolicyDecision.allow("ok", policy_id="test"),
            )
            outcome.append("side-effect-ran")
        except LostExecutionOwnership:
            outcome.append("side-effect-blocked")
        yield create_finish("stop")

    loop._run_owned = inner_run
    events = [ev async for ev in loop.run("hello")]
    assert "ctx-present" in outcome
    assert "side-effect-blocked" in outcome
    assert ran == []
    assert any(isinstance(e, Finish) for e in events)


def _make_recorder(ran: list[str]):
    async def _rec(_args: dict[str, Any]) -> str:
        ran.append("ran")
        return "ran"

    return _rec
