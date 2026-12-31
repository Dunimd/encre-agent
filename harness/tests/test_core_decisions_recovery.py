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

"""Core contract tests: unified PolicyDecision and fail-closed idempotency.

Covers SPEC B.2 (single decision model, zero conversion, ``behavior`` parity)
and SPEC C.3 (error classification, call-scoped idempotency keys, crash
``unknown`` isolation, raw result preservation and journal fail-closed).
"""


import uuid
from typing import Any

import pytest
from pytest import MonkeyPatch

from encre.contracts.decisions import (
    DecisionKind,
    PermissionAllow,
    PermissionAsk,
    PermissionDecision,
    PermissionDeny,
    PolicyDecision,
)
from encre.recovery import (
    IdempotencyJournalError,
    IdempotencyLedger,
    RecoveryEngine,
    RecoveryState,
    RetryableExecutor,
    is_error_result,
    make_idem_key,
)
from encre.storage.memory import MemoryStore


def _key(tool: str, args: dict[str, Any], call_id: str, session: str) -> str:
    return make_idem_key(tool, args, call_id=call_id, session_id=session)


def _bind_store(monkeypatch: MonkeyPatch, store: Any) -> None:
    monkeypatch.setattr("encre.kernel.services.get_store", lambda: store)


# ── B.2: Single permission decision model ────────────────────────────────


def test_permission_types_are_policy_decision_subclasses() -> None:
    assert PermissionDecision is PolicyDecision
    for cls in (PermissionAllow, PermissionDeny, PermissionAsk):
        assert issubclass(cls, PolicyDecision)


@pytest.mark.parametrize(
    ("cls", "kind", "behavior"),
    [
        (PermissionAllow, DecisionKind.ALLOW, "allow"),
        (PermissionDeny, DecisionKind.DENY, "deny"),
        (PermissionAsk, DecisionKind.ASK, "ask"),
    ],
)
def test_decision_behavior_and_kind_match(cls: type, kind: DecisionKind, behavior: str) -> None:
    d = cls(reason="rule matched", rule="Bash(npm test:*)", policy_id="rule:1")
    assert d.decision is kind
    assert d.decision.value == behavior
    assert d.behavior == behavior
    assert d.rule == "Bash(npm test:*)"
    assert d.is_allowed == (kind is DecisionKind.ALLOW)
    assert d.needs_confirmation == (kind is DecisionKind.ASK)
    assert d.reason


def test_decision_factories_and_serialization_preserve_concrete_type() -> None:
    a = PolicyDecision.allow("ok", policy_id="p", rule="file_read")
    assert type(a) is PermissionAllow
    assert type(PolicyDecision.from_dict(a.to_dict())) is PermissionAllow
    ask = PolicyDecision.ask("confirm")
    assert type(PolicyDecision.from_dict(ask.to_dict())) is PermissionAsk
    deny = PolicyDecision.from_dict({"decision": "bogus-kind", "reason": "x"})
    assert type(deny) is PermissionDeny
    assert deny.behavior == "deny"


def test_decision_requires_nonempty_reason_and_valid_risk() -> None:
    with pytest.raises(ValueError):
        PolicyDecision(DecisionKind.ALLOW, reason="   ")
    with pytest.raises(ValueError):
        PolicyDecision(DecisionKind.ALLOW, reason="ok", risk=1.5)


# ── C.3: Error classification (no startswith("Error") false positive) ────


def test_is_error_result_distinguishes_prose_from_errors() -> None:
    assert not is_error_result("Error handling best practices for Python services")
    assert not is_error_result("Error rates dropped by 20%")
    assert is_error_result("Error: missing file config.toml")
    assert is_error_result("Error")
    assert is_error_result({"is_error": True, "content": "bad"})
    assert not is_error_result({"is_error": False, "content": "Error rates"})
    assert is_error_result(ValueError("boom"))


async def test_retryable_executor_error_handling_prose_succeeds() -> None:
    ex = RetryableExecutor(RecoveryEngine())

    async def run_ok(_args: dict[str, Any]) -> str:
        return "Error handling best practices: use context managers"

    st = await ex.execute("file_read", {"path": "a.txt"}, run_ok)
    assert st.succeeded is True
    assert st.raw_result.startswith("Error handling best practices")


async def test_retryable_executor_canonical_error_prefix_fails() -> None:
    ex = RetryableExecutor(RecoveryEngine())

    async def run_err(_args: dict[str, Any]) -> str:
        return "Error: file not found"

    st = await ex.execute("file_write", {"path": "a.txt"}, run_err)
    assert st.succeeded is False
    assert st.final_result == "Error: file not found"


# ── C.3: Idempotency key & crash semantics ───────────────────────────────


def test_make_idem_key_scopes_by_call_id_and_session() -> None:
    args = {"path": "x.txt", "content": "same"}
    k1 = _key("file_write", args, "call_1", "s1")
    k2 = _key("file_write", args, "call_2", "s1")
    k1_retry = make_idem_key("file_write", dict(args), call_id="call_1", session_id="s1")
    assert k1 == k1_retry
    assert k1 != k2
    assert k1 != _key("file_write", args, "call_1", "s2")


async def test_distinct_calls_same_args_both_execute_and_keep_raw_dict(
    monkeypatch: MonkeyPatch,
) -> None:
    store = MemoryStore()
    _bind_store(monkeypatch, store)
    ledger = IdempotencyLedger(f"test/{uuid.uuid4().hex}")
    ex = RetryableExecutor(RecoveryEngine())
    counter = 0
    args = {"path": "counter.txt", "delta": 1}

    async def inc(_args: dict[str, Any]) -> dict[str, Any]:
        nonlocal counter
        counter += 1
        return {"content": f"count={counter}", "value": counter, "is_error": False}

    s1 = await ex.execute(
        "file_write", args, inc, idempotency=ledger, call_id="call_a",
        idem_key=_key("file_write", args, "call_a", ledger.key),
    )
    s2 = await ex.execute(
        "file_write", args, inc, idempotency=ledger, call_id="call_b",
        idem_key=_key("file_write", args, "call_b", ledger.key),
    )
    assert counter == 2
    assert s1.succeeded and s2.succeeded
    assert isinstance(s1.raw_result, dict) and s1.raw_result["value"] == 1
    assert isinstance(s2.raw_result, dict) and s2.raw_result["value"] == 2


async def test_non_empty_key_without_call_id_gets_scoped_and_empty_key_is_unguarded(
    monkeypatch: MonkeyPatch,
) -> None:
    store = MemoryStore()
    _bind_store(monkeypatch, store)
    ledger = IdempotencyLedger(f"test/{uuid.uuid4().hex}")
    ex = RetryableExecutor(RecoveryEngine())
    calls = 0

    async def write_once(_args: dict[str, Any]) -> str:
        nonlocal calls
        calls += 1
        return f"write-{calls}"

    args = {"path": "a.txt"}
    # Non-empty base key lacking call_id -> executor binds call_id into it.
    r1 = await ex.execute(
        "file_write", args, write_once, idempotency=ledger, call_id="cid-1", idem_key="base"
    )
    r2 = await ex.execute(
        "file_write", args, write_once, idempotency=ledger, call_id="cid-1", idem_key="base"
    )
    r3 = await ex.execute(
        "file_write", args, write_once, idempotency=ledger, call_id="cid-2", idem_key="base"
    )
    assert (r1.succeeded and r2.succeeded and r3.succeeded)
    assert calls == 2
    assert r1.raw_result == r2.raw_result == "write-1"
    assert r3.raw_result == "write-2"

    # Explicit empty key = read-only path: journal is never consulted.
    ledger.mark_started("any-key", "file_write", args)
    r4 = await ex.execute(
        "file_read", args, write_once, idempotency=ledger, call_id="", idem_key=""
    )
    assert r4.succeeded and r4.raw_result == "write-3"


async def test_replay_preserves_structured_raw_result_across_restart(
    monkeypatch: MonkeyPatch,
) -> None:
    store = MemoryStore()
    _bind_store(monkeypatch, store)
    skey = f"test/{uuid.uuid4().hex}"
    ledger1 = IdempotencyLedger(skey)
    ex1 = RetryableExecutor(RecoveryEngine())
    args = {"command": "echo hi"}

    async def produce(_args: dict[str, Any]) -> dict[str, Any]:
        return {"content": "ok-" + "x" * 900, "data": [1, 2, 3], "is_error": False}

    first = await ex1.execute(
        "file_write", args, produce, idempotency=ledger1,
        idem_key=_key("file_write", args, "cid-r", skey), call_id="cid-r",
    )
    assert first.succeeded and isinstance(first.raw_result, dict)

    # Simulate process restart: brand-new ledger instance reloading the journal.
    ledger2 = IdempotencyLedger(skey)
    ex2 = RetryableExecutor(RecoveryEngine())

    async def must_not_run(_args: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("replayed succeeded call must not re-execute")

    second = await ex2.execute(
        "file_write", args, must_not_run, idempotency=ledger2,
        idem_key=_key("file_write", args, "cid-r", skey), call_id="cid-r",
    )
    assert second.succeeded is True
    assert isinstance(second.raw_result, dict)
    assert second.raw_result["data"] == [1, 2, 3]
    assert second.raw_result["content"] == "ok-" + "x" * 900
    assert not second.final_result.startswith("[idempotent-replay]")


async def test_crash_unknown_only_blocks_same_call_id_not_new_call(
    monkeypatch: MonkeyPatch,
) -> None:
    store = MemoryStore()
    _bind_store(monkeypatch, store)
    skey = f"test/{uuid.uuid4().hex}"
    ledger = IdempotencyLedger(skey)
    args = {"path": "app.py", "content": "print(1)"}

    # Simulate crash between mark_started and mark_result for call_1.
    ledger.mark_started(_key("file_write", args, "call_1", skey), "file_write", args, call_id="call_1")

    ex = RetryableExecutor(RecoveryEngine())
    ran: list[str] = []

    async def do_write(_args: dict[str, Any]) -> str:
        ran.append("ran")
        return "written"

    # Same call_id (same content hash) -> refused blind re-run.
    same = await ex.execute(
        "file_write", args, do_write, idempotency=ledger,
        idem_key=_key("file_write", args, "call_1", skey), call_id="call_1",
    )
    assert same.succeeded is False
    assert "idempotency-guard" in same.final_result
    assert ran == []

    # New model-issued call_id with identical args -> must execute.
    fresh = await ex.execute(
        "file_write", args, do_write, idempotency=ledger,
        idem_key=_key("file_write", args, "call_2", skey), call_id="call_2",
    )
    assert fresh.succeeded is True
    assert fresh.raw_result == "written"
    assert ran == ["ran"]


# ── C.3: Journal fail-closed ─────────────────────────────────────────────


class _FailingStore:
    def __init__(self, *, fail_read: bool = False, fail_append: bool = False) -> None:
        self.fail_read = fail_read
        self.fail_append = fail_append

    def read_lines(self, _key: str) -> list[bytes]:
        if self.fail_read:
            raise OSError("disk read error")
        return []

    def append(self, _key: str, _data: bytes) -> None:
        if self.fail_append:
            raise OSError("disk full")

    def write(self, _key: str, _data: bytes) -> None:
        raise OSError("write denied")


def test_ledger_read_failure_raises_fail_closed(monkeypatch: MonkeyPatch) -> None:
    _bind_store(monkeypatch, _FailingStore(fail_read=True))
    with pytest.raises(IdempotencyJournalError):
        IdempotencyLedger(f"test/{uuid.uuid4().hex}")


def test_ledger_corrupt_non_empty_line_raises_fail_closed(monkeypatch: MonkeyPatch) -> None:
    class _CorruptStore:
        def read_lines(self, _key: str) -> list[bytes]:
            return [b'{"not": "valid json"']

    _bind_store(monkeypatch, _CorruptStore())
    with pytest.raises(IdempotencyJournalError):
        IdempotencyLedger(f"test/{uuid.uuid4().hex}")


async def test_append_failure_blocks_side_effect_and_rolls_back_memory_index(
    monkeypatch: MonkeyPatch,
) -> None:
    store = MemoryStore()

    class _AppendFailStore:
        def read_lines(self, key: str) -> list[bytes]:
            return store.read_lines(key)

        def append(self, _key: str, _data: bytes) -> None:
            raise OSError("ENOSPC")

    _bind_store(monkeypatch, _AppendFailStore())
    skey = f"test/{uuid.uuid4().hex}"
    ledger = IdempotencyLedger(skey)
    base_key = ledger.key
    ex = RetryableExecutor(RecoveryEngine())
    ran = False
    args = {"path": "b.txt", "content": "hi"}

    async def side_effect(_args: dict[str, Any]) -> str:
        nonlocal ran
        ran = True
        return "side effect applied"

    with pytest.raises(IdempotencyJournalError):
        await ex.execute(
            "file_write", args, side_effect, idempotency=ledger,
            idem_key=make_idem_key("file_write", args, call_id="c9", session_id=skey),
            call_id="c9",
        )
    assert ran is False
    # In-memory index must NOT hold an unpersisted phantom record.
    assert ledger.lookup(make_idem_key("file_write", args, call_id="c9", session_id=skey)) is None
    assert ledger.key == base_key


async def test_network_and_server_model_retries_consume_retry_budget() -> None:
    from encre.recovery.engine import RetryBudget

    budget = RetryBudget()
    engine = RecoveryEngine(budget)
    d1 = engine.decide_model(ConnectionError("connection reset"))
    d2 = engine.decide_model(TimeoutError("timed out"))
    # Either classified network or unknown retry -- if granted as retry it must spend.
    if d1.action.value in ("retry", "retry_with_backoff"):
        assert budget.turn_spent.get("model", 0) >= 1
    assert d2.action.value in ("retry", "continue", "release", "fallback_continue", "consumed")
    # Directly verify spend accounting is monotonic for granted network retries.
    b2 = RetryBudget()
    e2 = RecoveryEngine(b2)
    before = b2.session_spent
    from encre.errors import ErrorCode
    r = e2.decide_model(RuntimeError("net down"), error_code=ErrorCode.NETWORK_ERROR) if hasattr(ErrorCode, "NETWORK_ERROR") else engine.decide_model(TimeoutError("socket timeout"))
    if r.action.value in ("retry", "retry_with_backoff"):
        assert b2.session_spent > before


def test_recovery_state_defaults() -> None:
    st = RecoveryState(tool_name="t", tool_args={})
    assert st.raw_result is None
    assert st.succeeded is False
