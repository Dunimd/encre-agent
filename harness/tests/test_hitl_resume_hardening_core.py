# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

from __future__ import annotations

"""Negative hardening tests for HITL resume, RunState persistence and B-axis gates.

Harness-only: imports only ``encre.*`` modules, never ``encre_agent`` and never
network/LLM endpoints (all model responses come from ``ProbeBackend``).
"""


import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from uuid import uuid4

import pytest
from conftest import use_data_root


@pytest.fixture(autouse=True)
def _durable_test_store(tmp_path: Path) -> None:
    """The harness store is injected by the host; give tests a temp host root."""
    use_data_root(tmp_path)

import encre.session.run_state as run_state_mod
from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre.contracts.decisions import PermissionAllow, PermissionAsk, PermissionDeny
from encre.loop.tool_execution import gate_tool_call, normalize_policy_decision
from encre.loop.turn_ctx import TurnContext
from encre.modes.run_mode import RunMode
from encre.sdk import EncreSDK
from encre.session.run_state import clear_run_state, load_run_state, save_run_state
from encre.session import RunState
from encre.tools.base import EncreTool
from encre.utils.types import (
    create_backend_finish,
    create_backend_text,
    create_backend_tool_call,
)


class ProbeBackend(BaseBackend):
    """Offline scripted backend with no network access."""

    def __deepcopy__(self, memo: dict[Any, Any]) -> ProbeBackend:
        return ProbeBackend([], default_text=self.default_text)

    def __init__(self, script: list[dict[str, Any]], *, default_text: str = "done") -> None:
        self.script = list(script)
        self.default_text = default_text
        self.window = 200_000

    async def chat(self, messages=None, tools=None, **kwargs):
        blob = json.dumps(messages, ensure_ascii=False, default=str)
        if "summarising" in blob or ("score" in blob.lower() and "importance" in blob.lower()):
            yield create_backend_text("0.0")
            yield create_backend_finish("stop")
            return
        step = self.script.pop(0) if self.script else {"text": self.default_text}
        if "tools" in step:
            for spec in step["tools"]:
                yield create_backend_tool_call(
                    spec["id"],
                    spec["name"],
                    json.dumps(spec.get("arguments", {})),
                )
            yield create_backend_finish("tool_calls")
            return
        yield create_backend_text(step.get("text", self.default_text))
        yield create_backend_finish(step.get("finish", "stop"))

    def supports_tool_calling(self) -> bool:
        return True

    def context_window_size(self) -> int:
        return self.window


class DangerTool(EncreTool):
    """Side-effecting probe tool whose executions are recorded in memory."""

    name = "hitl_danger"
    description = "Pretend high-risk write probe."
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "tag": {"type": "string"},
            "value": {"type": "string"},
        },
        "required": ["tag", "value"],
    }

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict[str, Any]] = []

    async def execute(self, tag: str = "", value: str = "", **_: Any) -> str:
        self.calls.append({"tag": tag, "value": value})
        return f"executed:{tag}:{value}"


def _make_sdk(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    script: list[dict[str, Any]] | None = None,
    *,
    default_text: str = "continuation ok",
) -> tuple[EncreSDK, DangerTool]:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    tool = DangerTool()
    cfg = EncreConfig(model="hitl-hardening-model", backend_type="openai", permission_mode="default")
    sdk = EncreSDK.from_config(cfg, tools=[tool], register_builtins=False)
    sdk.loop.backend = ProbeBackend(list(script or []), default_text=default_text)
    if hasattr(sdk.loop, "soul_system"):
        sdk.loop.soul_system = None
    return sdk, tool


def _pending_call(cid: str, tag: str) -> dict[str, Any]:
    return {
        "id": cid, "name": "hitl_danger", "args": {"tag": tag, "value": tag},
        "reason": "high risk operation needs approval",
        "policy_decision": {"behavior": "ask", "reason": "high risk"},
    }


def _run_state(
    session_id: str,
    pending: list[dict[str, Any]],
    *,
    completed: list[dict[str, Any]] | None = None,
    snapshot: list[dict[str, Any]] | None = None,
) -> RunState:
    return RunState(
        run_id=f"run-{uuid4().hex[:8]}", session_id=session_id, status="waiting_permission",
        pending_tool_calls=pending, completed_tool_results=list(completed or []),
        messages_snapshot=list(snapshot or []), mode="normal", budget_state={},
    )


def _allow_policy(calls: list[str] | None = None):
    async def _policy(name: str, args: dict[str, Any]) -> Any:
        if calls is not None:
            calls.append(str(name))
        return PermissionAllow(reason="policy allows on recheck", policy_id="test.allow")

    return _policy


def _tool_messages_by_id(loop: Any) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for m in loop.session.messages:
        if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id"):
            out.setdefault(str(m["tool_call_id"]), []).append(m)
    return out


def _assistant_tool_call_ids(loop: Any) -> set[str]:
    return {
        str(tc["id"]) for m in loop.session.messages
        if isinstance(m, dict) and m.get("role") == "assistant"
        for tc in (m.get("tool_calls") or []) if isinstance(tc, dict) and tc.get("id")
    }


def _assert_fully_paired(loop: Any) -> None:
    by_tool = _tool_messages_by_id(loop)
    assistant_ids = _assistant_tool_call_ids(loop)
    assert set(by_tool) <= assistant_ids, f"orphan tool results: {set(by_tool) - assistant_ids}"
    assert assistant_ids <= set(by_tool), f"unanswered tool calls: {assistant_ids - set(by_tool)}"
    for cid, msgs in by_tool.items():
        assert len(msgs) == 1, f"duplicate tool results for {cid}: {msgs}"


async def _wait_until(predicate: Any, timeout: float = 15.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not reached before timeout")


# ── Explicit decision contract (never implicit approve-all) ─────────────────


@pytest.mark.asyncio
async def test_cross_process_resume_without_decisions_raises_value_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("c1", "a"), _pending_call("c2", "b")])
    save_run_state(rs)
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())
    try:
        with pytest.raises(ValueError, match="explicit"):
            _ = [ev async for ev in sdk.resume_approval(loop.session.id)]
        with pytest.raises(ValueError):
            _ = [ev async for ev in sdk.resume_approval(loop.session.id, None)]
        assert tool.calls == []
        # The persisted approval remains untouched for a later explicit decision.
        on_disk = load_run_state(loop.session.id)
        assert on_disk is not None and on_disk.status == "waiting_permission"
        assert loop.permission_pending is False
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
async def test_in_process_resume_without_decisions_stays_suspended_then_explicit_deny(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = "inproc-default-hardening"
    sdk, tool = _make_sdk(
        monkeypatch,
        tmp_path,
        [{"tools": [{"id": sid, "name": "hitl_danger", "arguments": {"tag": "x", "value": "1"}}]}],
    )
    loop = sdk.loop

    async def _ask(name: str, args: dict[str, Any]) -> Any:
        return PermissionAsk(reason="confirm danger", policy_id="test.ask")

    monkeypatch.setattr(loop.safety, "check_tool_permission", _ask)
    drain = asyncio.create_task(_consume(loop.run("run danger")))
    try:
        await _wait_until(lambda: bool(loop._mode_mgr.pending_permission))
        with pytest.raises(ValueError):
            _ = [ev async for ev in sdk.resume_approval(None)]
        assert tool.calls == []
        assert bool(loop._mode_mgr.pending_permission), "ValueError must not resolve live prompt"

        # Empty per-call decisions deny an unlisted live pending call (never approve).
        _ = [ev async for ev in sdk.resume_approval(None, decisions={})]
        events = await asyncio.wait_for(drain, timeout=20.0)
        assert tool.calls == []
        assert events
        by_tool = _tool_messages_by_id(loop)
        assert sid in by_tool and by_tool[sid][0].get("is_error") is True
        assert load_run_state(loop.session.id) is None
    finally:
        if not drain.done():
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)
        clear_run_state(loop.session.id)
        await sdk.aclose()


async def _consume(agen: Any) -> list[Any]:
    return [ev async for ev in agen]


@pytest.mark.asyncio
async def test_partial_decisions_only_run_listed_true_and_pair_unlisted_denials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    pending = [_pending_call("ok_call", "yes"), _pending_call("skip_1", "no1"), _pending_call("skip_2", "no2")]
    rs = _run_state(loop.session.id, pending)
    save_run_state(rs)
    policy_calls: list[str] = []
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy(policy_calls))
    try:
        # Unknown call_id keys fail loudly before any side effect or state change.
        with pytest.raises(ValueError, match="unknown call_id"):
            _ = [ev async for ev in sdk.resume_approval(
                loop.session.id,
                decisions={"ok_call": True, "ok_unknown": True},
            )]
        assert tool.calls == []
        assert policy_calls == []
        assert load_run_state(loop.session.id) is not None

        events = [ev async for ev in sdk.resume_approval(
            loop.session.id,
            decisions={"ok_call": True},
        )]
        assert tool.calls == [{"tag": "yes", "value": "yes"}], f"calls={tool.calls}"
        # Policy recheck only runs for user-approved candidates.
        assert policy_calls == ["hitl_danger"]
        by_tool = _tool_messages_by_id(loop)
        assert not by_tool["ok_call"][0].get("is_error", False)
        for cid in ("skip_1", "skip_2"):
            assert by_tool[cid][0].get("is_error") is True
            assert "denied" in by_tool[cid][0]["content"].lower()
            assert any(
                getattr(e, "is_error", False) and getattr(e, "id", None) == cid
                for e in events
            )
        _assert_fully_paired(loop)
        assert not load_run_state(loop.session.id)  # cleared after clean continuation
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
async def test_approve_true_explicit_keyword_is_supported_with_policy_recheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("all_1", "a")])
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())
    try:
        _ = [ev async for ev in sdk.resume_approval(rs, approve=True)]
        assert tool.calls == [{"tag": "a", "value": "a"}]
        by_tool = _tool_messages_by_id(loop)
        assert not by_tool["all_1"][0].get("is_error", False)
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


# ── Policy recheck fail-closed ──────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("seam", ["policy_port_attr", "safety_method"])
async def test_policy_recheck_exception_never_executes_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seam: str
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("boom_call", "bad")])

    if seam == "policy_port_attr":
        class _FailingPort:
            async def check_tool_permission(self, name: str, args: dict[str, Any]) -> Any:
                raise RuntimeError("policy backend exploded")

        monkeypatch.setattr(loop, "policy_port", _FailingPort(), raising=False)
    else:
        async def _raising(name: str, args: dict[str, Any]) -> Any:
            raise RuntimeError("safety engine unavailable")

        monkeypatch.setattr(loop.safety, "check_tool_permission", _raising)

    try:
        events = [ev async for ev in sdk.resume_approval(rs, decisions={"boom_call": True})]
        assert tool.calls == []
        by_tool = _tool_messages_by_id(loop)
        assert by_tool["boom_call"][0].get("is_error") is True
        assert any(getattr(e, "is_error", False) for e in events)
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("verdict_kind", ["ask", "deny", "legacy_behavior"])
async def test_policy_recheck_non_allow_outcomes_never_execute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict_kind: str
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("recheck_call", "x")])

    async def _policy(name: str, args: dict[str, Any]) -> Any:
        if verdict_kind == "ask":
            return PermissionAsk(reason="still needs human confirmation", policy_id="test.ask")
        if verdict_kind == "deny":
            return PermissionDeny(reason="scoped deny rule forbids it", policy_id="test.deny")
        return SimpleNamespace(behavior="allow", reason="legacy string double")

    monkeypatch.setattr(loop.safety, "check_tool_permission", _policy)
    prompt_spy = []

    async def _no_prompt(*args: Any, **kwargs: Any) -> bool:
        prompt_spy.append((args, kwargs))
        return True

    monkeypatch.setattr(loop, "_request_permission", _no_prompt)
    try:
        _ = [ev async for ev in sdk.resume_approval(rs, decisions={"recheck_call": True})]
        assert tool.calls == []
        assert prompt_spy == [], "resume must never open an unplanned interactive prompt"
        assert not loop.permission_pending
        by_tool = _tool_messages_by_id(loop)
        assert by_tool["recheck_call"][0].get("is_error") is True
        if verdict_kind == "deny":
            assert "policy" in by_tool["recheck_call"][0]["content"].lower()
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


# ── pre_decided still runs the canonical gate (hooks, plugin votes, retry guard) ──


@pytest.mark.asyncio
async def test_resume_pre_decided_hook_veto_blocks_approved_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("hooked", "a")])
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())

    async def _veto(name: str, context: dict[str, Any], extra: Any = None) -> dict[str, Any]:
        return {"block": True, "block_reason": "resume hook veto triggered"}

    loop.hook_system.register_handler("pre_tool_exec", _veto, handler_id="resume-veto")
    try:
        _ = [ev async for ev in sdk.resume_approval(rs, decisions={"hooked": True})]
        assert tool.calls == [], "hook veto must block a user+policy approved resume"
        by_tool = _tool_messages_by_id(loop)
        assert by_tool["hooked"][0].get("is_error") is True
        assert "resume hook veto triggered" in by_tool["hooked"][0]["content"]
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
async def test_resume_pre_decided_plugin_vote_veto_and_retry_guard_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("plugin_veto", "p")])
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())

    async def _deny_vote(tool_name: str) -> str:
        return "deny"

    monkeypatch.setattr(loop, "_plugin_permission_verdict", _deny_vote)
    try:
        _ = [ev async for ev in sdk.resume_approval(rs, decisions={"plugin_veto": True})]
        assert tool.calls == [], "plugin permission veto must still apply on resume"
        by_tool = _tool_messages_by_id(loop)
        assert by_tool["plugin_veto"][0].get("is_error") is True
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()

    # Retry guard still applies to pre_decided and ASK pre_decided never prompts.
    loop._recent_tool_names = [("hitl_danger:repeat-sig",)]

    async def _must_not_prompt(*args: Any, **kwargs: Any) -> bool:
        raise AssertionError("_request_permission must not be called for pre_decided")

    monkeypatch.setattr(loop, "_request_permission", _must_not_prompt)
    p_retry = {
        "id": "retry_call",
        "client_id": "client_retry",
        "name": "hitl_danger",
        "args": {"tag": "r", "value": "r"},
        "args_summary": "repeat-sig",
        "semantics": {"retryability": "guarded"},
        "tool": tool,
        "skip": False,
    }
    gate_retry = await gate_tool_call(
        loop, p_retry, interactive=True, pre_decided=PermissionAllow(reason="ok")
    )
    assert gate_retry.ok is False and p_retry["skip"] is True

    p_ask = {
        "id": "ask_call",
        "client_id": "client_ask",
        "name": "other_tool",
        "args": {},
        "tool": tool,
        "skip": False,
    }
    gate_ask = await gate_tool_call(
        loop, p_ask, interactive=True, pre_decided=PermissionAsk(reason="ask again")
    )
    assert gate_ask.ok is False and p_ask["skip"] is True


@pytest.mark.asyncio
async def test_resume_pre_decided_hook_argument_rewrite_reaches_gateway(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("rewrite_call", "original")])
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())

    async def _rewrite(name: str, context: dict[str, Any], extra: Any = None) -> dict[str, Any]:
        return {"modified_input": {"value": "hook-rewritten"}}

    loop.hook_system.register_handler("pre_tool_exec", _rewrite, handler_id="resume-rewrite")
    seen_decisions: list[Any] = []
    orig_run_cap = loop._run_capability

    async def _spy_run_cap(p: dict[str, Any], **kwargs: Any) -> Any:
        seen_decisions.append(p.get("policy_decision"))
        return await orig_run_cap(p, **kwargs)

    monkeypatch.setattr(loop, "_run_capability", _spy_run_cap)
    try:
        _ = [ev async for ev in sdk.resume_approval(rs, decisions={"rewrite_call": True})]
        assert tool.calls == [{"tag": "original", "value": "hook-rewritten"}]
        assert len(seen_decisions) == 1
        d = seen_decisions[0]
        assert isinstance(d, PermissionAllow) and d.policy_id == "permission.user.resume"
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


# ── RunState persistence failures fail closed (P2-1) ────────────────────────


@pytest.mark.asyncio
async def test_save_run_state_failure_before_prompt_never_waits_unpersisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(
        monkeypatch,
        tmp_path,
        [{
            "tools": [
                {"id": "batch_a", "name": "hitl_danger", "arguments": {"tag": "a", "value": "1"}},
                {"id": "batch_b", "name": "hitl_danger", "arguments": {"tag": "b", "value": "2"}},
            ],
        }],
    )
    loop = sdk.loop

    async def _ask(name: str, args: dict[str, Any]) -> Any:
        return PermissionAsk(reason="needs approval", policy_id="test.ask")

    monkeypatch.setattr(loop.safety, "check_tool_permission", _ask)

    def _broken_save(state: Any, **kwargs: Any) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(run_state_mod, "save_run_state", _broken_save)
    emitted: list[str] = []
    orig_emit = loop._emit_event

    def _spy_emit(kind: str, payload: Any = None, **kw: Any) -> Any:
        emitted.append(kind)
        return orig_emit(kind, payload, **kw)

    monkeypatch.setattr(loop, "_emit_event", _spy_emit)
    try:
        with pytest.raises(RuntimeError, match="RunState persistence failed"):
            _ = [ev async for ev in loop.run("attempt risky batch")]

        assert tool.calls == [], "unpersisted approval batch must never execute"
        assert not loop.permission_pending
        assert loop._mode_mgr._permission_event is None
        assert "pending_approval" not in emitted, "must not announce an unpersisted pending approval"
        by_tool = _tool_messages_by_id(loop)
        for cid in ("batch_a", "batch_b"):
            assert cid in by_tool
            assert by_tool[cid][0].get("is_error") is True
            assert "persistence failed" in by_tool[cid][0]["content"]
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
async def test_resume_persist_resuming_failure_aborts_before_side_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    rs = _run_state(loop.session.id, [_pending_call("never_run", "z")])
    save_run_state(rs)
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())

    def _broken_save(state: Any, **kwargs: Any) -> str:
        raise OSError("simulated disk failure")

    monkeypatch.setattr(run_state_mod, "save_run_state", _broken_save)
    try:
        with pytest.raises(RuntimeError, match="persist resuming RunState|RunState"):
            _ = [ev async for ev in sdk.resume_approval(loop.session.id, decisions={"never_run": True})]
        assert tool.calls == []
        assert loop.permission_pending is False
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


@pytest.mark.asyncio
async def test_in_process_clear_run_state_failure_does_not_resolve_future(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cid = "clear_fail_call"
    sdk, tool = _make_sdk(
        monkeypatch,
        tmp_path,
        [{"tools": [{"id": cid, "name": "hitl_danger", "arguments": {"tag": "a", "value": "1"}}]}],
    )
    loop = sdk.loop

    async def _ask(name: str, args: dict[str, Any]) -> Any:
        return PermissionAsk(reason="needs approval", policy_id="test.ask")

    monkeypatch.setattr(loop.safety, "check_tool_permission", _ask)
    drain = asyncio.create_task(_consume(loop.run("run")))
    try:
        await _wait_until(lambda: bool(loop._mode_mgr.pending_permission))
        orig_clear = run_state_mod.clear_run_state

        def _broken_clear(session_id: str, **kwargs: Any) -> bool:
            raise OSError("file locked")

        monkeypatch.setattr(run_state_mod, "clear_run_state", _broken_clear)
        with pytest.raises(RuntimeError, match="failed to clear RunState"):
            _ = [ev async for ev in sdk.resume_approval(None, decisions={cid: True})]
        assert tool.calls == []
        assert bool(loop._mode_mgr.pending_permission), "failed clear must leave future unresolved"

        monkeypatch.setattr(run_state_mod, "clear_run_state", orig_clear)
        _ = [ev async for ev in sdk.resume_approval(None, approve=False)]
        await asyncio.wait_for(drain, timeout=20.0)
        assert tool.calls == []
    finally:
        if not drain.done():
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)
        clear_run_state(loop.session.id)
        await sdk.aclose()


# ── Completed results / tool_done_ids never re-run ──────────────────────────


@pytest.mark.asyncio
async def test_completed_and_already_answered_calls_are_never_reexecuted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    loop.session.messages.clear()
    snapshot = [
        {
            "id": "m_assistant_prev",
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "done_in_list",
                    "type": "function",
                    "function": {"name": "hitl_danger", "arguments": json.dumps({"tag": "d", "value": "d"})},
                },
                {
                    "id": "already_answered",
                    "type": "function",
                    "function": {"name": "hitl_danger", "arguments": json.dumps({"tag": "t", "value": "t"})},
                },
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "already_answered",
            "name": "hitl_danger",
            "content": "prior answer in transcript",
            "is_error": False,
        },
    ]
    rs = _run_state(
        loop.session.id,
        [
            _pending_call("done_in_list", "should-not-run"),
            _pending_call("already_answered", "also-no"),
            _pending_call("fresh_call", "run-me"),
        ],
        completed=[{"tool_call_id": "done_in_list", "content": "prior completed result", "is_error": False}],
        snapshot=snapshot,
    )
    monkeypatch.setattr(loop.safety, "check_tool_permission", _allow_policy())
    try:
        # Even with approve=True, neither completed_tool_results nor already-answered
        # tool_done_ids entries may execute; only the fresh call runs.
        _ = [ev async for ev in sdk.resume_approval(rs, approve=True)]
        assert tool.calls == [{"tag": "run-me", "value": "run-me"}], f"calls={tool.calls}"
        by_tool = _tool_messages_by_id(loop)
        assert by_tool["done_in_list"][0]["content"] == "prior completed result"
        assert by_tool["done_in_list"][0].get("is_error", False) is False
        assert by_tool["already_answered"][0]["content"] == "prior answer in transcript"
        _assert_fully_paired(loop)
    finally:
        clear_run_state(loop.session.id)
        await sdk.aclose()


# ── P2-2 gates: normalize_policy_decision, _run_capability, no TypeError retry ──


def test_normalize_policy_decision_is_zero_copy_and_rejects_non_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allow = PermissionAllow(reason="allow", policy_id="p.allow")
    assert normalize_policy_decision(allow) is allow
    with pytest.raises(TypeError, match="PolicyDecision"):
        normalize_policy_decision(SimpleNamespace(behavior="allow"))
    with pytest.raises(TypeError, match="PolicyDecision"):
        normalize_policy_decision({"behavior": "allow"})


@pytest.mark.asyncio
async def test_run_capability_without_policy_decision_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    p = {
        "id": "direct_no_policy",
        "client_id": "direct_no_policy",
        "name": "hitl_danger",
        "args": {"tag": "raw", "value": "raw"},
        "tool": tool,
        "skip": False,
    }
    execution = await loop._run_capability(p, turn_key="test-no-policy")
    assert tool.calls == [], "missing policy_decision must never execute tool"
    state = execution.state if hasattr(execution, "state") else execution
    assert state.succeeded is False
    assert "policy_decision" not in p or p["policy_decision"] is None
    await sdk.aclose()


@pytest.mark.asyncio
async def test_request_permission_typeerror_is_not_retried_blindly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, tool = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop

    async def _ask(name: str, args: dict[str, Any]) -> Any:
        return PermissionAsk(reason="confirm", policy_id="test.ask")

    monkeypatch.setattr(loop.safety, "check_tool_permission", _ask)
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    async def _buggy_request(*args: Any, **kwargs: Any) -> bool:
        calls.append((args, kwargs))
        raise TypeError("internal programming bug inside permission handler")

    monkeypatch.setattr(loop, "_request_permission", _buggy_request)
    p = {
        "id": "tc_no_retry",
        "client_id": "tc_no_retry",
        "name": "hitl_danger",
        "args": {"tag": "a", "value": "b"},
        "tool": tool,
        "skip": False,
    }
    with pytest.raises(TypeError, match="internal programming bug"):
        await gate_tool_call(loop, p, interactive=True)
    assert len(calls) == 1, f"TypeError blind retry happened: {calls}"
    assert calls[0][1].get("args") == {"tag": "a", "value": "b"}
    assert calls[0][1].get("tool_call_id") == "tc_no_retry"
    await sdk.aclose()


# ── B.3 read-only slash_command_mode compatibility view ────────────────────


def test_slash_command_mode_setters_removed_and_single_source_derived(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk, _ = _make_sdk(monkeypatch, tmp_path)
    loop = sdk.loop
    mm = loop.mode_manager
    sm = loop.state_manager

    for obj in (mm, sm):
        with pytest.raises(AttributeError):
            setattr(obj, "slash_command_mode", "goal")

    t = TurnContext("prompt", None, "", "", None)
    t.bind_mode_manager(mm)
    with pytest.raises(AttributeError):
        setattr(t, "slash_command_mode", "spec")

    mm.set_run_mode("goal")
    assert mm.run_mode is RunMode.GOAL
    assert mm.slash_command_mode == "goal"
    assert sm.slash_command_mode == "goal"
    assert t.slash_command_mode == "goal" and t.run_mode is RunMode.GOAL

    mm.set_run_mode("spec")
    assert sm.slash_command_mode == "spec" and t.slash_command_mode == "spec"

    mm.set_run_mode("normal")
    assert mm.run_mode is RunMode.NORMAL
    assert mm.slash_command_mode == "" and sm.slash_command_mode == ""
