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

"""SPEC G.1 / G.2: serializable RunState and cross-process resume_approval.

Covers:
* schema round-trip + incompatible schema_version ValueError + fs persistence;
* in-process suspension writes RunState + publishes pending_approval, and
  in-process resume_approval / resolve_permission resolves the live Future and
  clears RunState;
* cross-process resume from a persisted RunState on a fresh loop/session:
  approved tool executes once via ToolGateway, refused tool is not executed and
  receives is_error=True tool result, prior completed tools are never re-run,
  native paired messages stay paired, loop continues to a final answer, and
  replaying the same RunState never re-executes settled tools;
* policy hard-deny still blocks user-approved calls on resume.
"""


import asyncio
import json
from pathlib import Path
from typing import Any, ClassVar

import pytest
from conftest import use_data_root

from encre.backends.base import BaseBackend
from encre.capabilities import fs
from encre.config import EncreConfig
from encre.contracts.decisions import PermissionAllow, PermissionAsk, PermissionDeny
from encre.sdk import EncreSDK
from encre.session import RUN_STATE_SCHEMA_VERSION, RunState
from encre.session.run_state import (
    clear_run_state,
    load_run_state,
    run_state_path,
    save_run_state,
)
from encre.storage.io import key_exists, write_text
from encre.tools.base import EncreTool
from encre.utils.types import (
    TextDelta,
    create_backend_finish,
    create_backend_text,
    create_backend_tool_call,
)

@pytest.fixture(autouse=True)
def _durable_test_store(tmp_path: Path) -> None:
    """RunState persistence goes through the host-injected store seam."""
    use_data_root(tmp_path)


class ProbeBackend(BaseBackend):
    def __deepcopy__(self, memo: dict[Any, Any]):
        return ProbeBackend([], default_text="0.0")

    def __init__(self, script: list[dict[str, Any]], *, default_text: str = "done") -> None:
        self.script = list(script)
        self.default_text = default_text
        self.window = 200_000

    async def chat(self, messages=None, tools=None, **kwargs):
        blob = json.dumps(messages, ensure_ascii=False, default=str)
        if "summarising" in blob or "score" in blob.lower() and "importance" in blob.lower():
            yield create_backend_text("0.0")
            yield create_backend_finish("stop")
            return
        step = self.script.pop(0) if self.script else {"text": self.default_text}
        if "tools" in step:
            for index, spec in enumerate(step["tools"]):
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


class RecordTool(EncreTool):
    name = "hitl_record"
    description = "Record an action with an id and tag."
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
        return f"recorded:{tag}:{value}"


def _make_sdk(
    script: list[dict[str, Any]],
    tool: RecordTool,
    *,
    default_text: str = "done",
) -> tuple[EncreSDK, ProbeBackend]:
    cfg = EncreConfig(
        model="hitl-model",
        backend_type="openai",
        permission_mode="default",
    )
    sdk = EncreSDK.from_config(cfg, tools=[tool], register_builtins=False)
    backend = ProbeBackend(script, default_text=default_text)
    sdk.loop.backend = backend
    if hasattr(sdk.loop, "soul_system"):
        sdk.loop.soul_system = None
    return sdk, backend


async def _drain(loop: Any, prompt: str) -> list[Any]:
    return [ev async for ev in loop.run(prompt)]


async def _wait_until(predicate: Any, *, timeout: float = 20.0, interval: float = 0.02) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(interval)
    raise AssertionError("condition not reached before timeout")


# ── G.1 RunState contract ─────────────────────────────────────────────────────


def test_run_state_roundtrip_and_schema_guard(tmp_path: Path) -> None:
    rs = RunState(
        run_id="r-1",
        session_id="s-1",
        active_branch_id="br_0002",
        status="waiting_permission",
        pending_tool_calls=[
            {
                "id": "call_1",
                "name": "hitl_record",
                "args": {"tag": "a", "value": "1"},
                "reason": "ask user",
                "policy_decision": {"behavior": "ask", "reason": "ask user"},
            }
        ],
        completed_tool_results=[{"tool_call_id": "call_0", "content": "ok", "is_error": False}],
        messages_snapshot=[{"role": "user", "content": "hi"}],
        mode="normal",
        budget_state={"used_tokens": 12, "max_tokens": 1000},
    )
    assert rs.schema_version == RUN_STATE_SCHEMA_VERSION
    d = rs.to_dict()
    assert {"schema_version", "run_id", "session_id", "active_branch_id", "created_at", "status",
            "pending_tool_calls", "completed_tool_results", "messages_snapshot", "mode", "budget_state"} <= set(d)
    rs2 = RunState.from_dict(d)
    assert rs2.to_dict() == d
    rs3 = RunState.from_json(rs.to_json())
    assert rs3.to_dict() == d
    # Deep-copy isolation: mutating source data never mutates RunState.
    d["pending_tool_calls"][0]["args"]["value"] = "mutated"
    assert rs2.pending_tool_calls[0]["args"]["value"] == "1"

    bad_version = dict(d, schema_version=999)
    with pytest.raises(ValueError, match="schema_version"):
        RunState.from_dict(bad_version)
    with pytest.raises(ValueError, match="schema_version"):
        RunState.from_json(json.dumps(bad_version))
    with pytest.raises(ValueError):
        RunState.from_dict({"schema_version": 1, "run_id": "", "session_id": "s"})
    with pytest.raises(ValueError):
        RunState.from_json("not json{{")

    # Path-traversal session ids never escape run_state_dir.
    inside = run_state_path("../../etc/passwd", base_dir=tmp_path)
    assert Path(inside).resolve().parent == tmp_path.resolve()

    import encre.session as session_pkg

    assert session_pkg.RunState is RunState
    assert "RunState" in session_pkg.__all__


def test_run_state_fs_persistence_and_version_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    rs = RunState(
        run_id="r-p",
        session_id="sess-p",
        pending_tool_calls=[
            {"id": "c1", "name": "hitl_record", "args": {"tag": "x", "value": "y"},
             "reason": "ask", "policy_decision": {"behavior": "ask"}}
        ],
    )
    saved = save_run_state(rs)
    assert key_exists(saved)
    loaded = load_run_state("sess-p")
    assert loaded is not None and loaded.to_dict() == rs.to_dict()
    loaded_by_file = load_run_state(saved)
    assert loaded_by_file is not None and loaded_by_file.session_id == "sess-p"
    assert load_run_state("sess-does-not-exist") is None

    # Corrupt schema version on disk surfaces ValueError rather than silent resume.
    bad_path = str(run_state_path("sess-bad"))
    write_text(bad_path, json.dumps({"schema_version": 42, "run_id": "r", "session_id": "sess-bad"}))
    with pytest.raises(ValueError, match="schema_version"):
        load_run_state("sess-bad")
    clear_run_state("sess-bad")

    assert clear_run_state("sess-p") is True
    assert clear_run_state("sess-p") is False
    assert load_run_state("sess-p") is None


# ── G.2 in-process pending permission persistence & resolution ────────────────


@pytest.mark.asyncio
async def test_in_process_hitl_persists_runstate_and_resolves_in_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    tool = RecordTool()
    sdk, _ = _make_sdk(
        [
            {"tools": [{"id": "call_inproc", "name": "hitl_record", "arguments": {"tag": "inproc", "value": "yes"}}]},
            {"text": "in-process approved and finished"},
        ],
        tool,
    )
    orig_check = sdk.loop.safety.check_tool_permission

    async def _ask_policy(name: str, args: dict[str, Any]) -> Any:
        if name == "hitl_record":
            return PermissionAsk(reason="test approval required")
        return await orig_check(name, args)

    monkeypatch.setattr(sdk.loop.safety, "check_tool_permission", _ask_policy)
    emitted: list[tuple[str, dict[str, Any]]] = []
    orig_emit = sdk.loop._emit_event

    def _spy_emit(kind: str, payload: dict[str, Any] | None = None, **kw: Any) -> None:
        emitted.append((kind, payload or {}))
        orig_emit(kind, payload, **kw)

    monkeypatch.setattr(sdk.loop, "_emit_event", _spy_emit)

    drain = asyncio.create_task(_drain(sdk.loop, "run record"))
    try:
        rs_path = run_state_path(sdk.loop.session.id)
        await _wait_until(
            lambda: key_exists(rs_path) and bool(sdk.loop._mode_mgr.pending_permission)
        )
        pending_info = sdk.loop._mode_mgr.pending_permission
        assert pending_info["tool_call_id"] == "call_inproc"

        # pending_approval published on unified event stream before suspension.
        pa = [p for k, p in emitted if k == "pending_approval"]
        assert pa, f"pending_approval not published; kinds={ {k for k, _ in emitted} }"
        assert pa[-1]["session_id"] == sdk.loop.session.id

        # Persisted RunState has complete {id, name, args, reason, policy_decision}.
        rs_on_disk = load_run_state(sdk.loop.session.id)
        assert rs_on_disk is not None and rs_on_disk.status == "waiting_permission"
        assert rs_on_disk.pending_tool_calls[0]["id"] == "call_inproc"
        assert rs_on_disk.pending_tool_calls[0]["name"] == "hitl_record"
        assert rs_on_disk.pending_tool_calls[0]["args"] == {"tag": "inproc", "value": "yes"}
        assert "reason" in rs_on_disk.pending_tool_calls[0]
        assert rs_on_disk.pending_tool_calls[0]["policy_decision"]["behavior"] == "ask"
        assert tool.calls == []  # not executed while suspended

        # In-process resume resolves the live Future and yields no new stream.
        resumed_events = [ev async for ev in sdk.resume_approval(
            None, {"call_inproc": True}
        )]
        assert resumed_events == []
        events = await asyncio.wait_for(drain, timeout=30.0)
    finally:
        if not drain.done():
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)

    assert tool.calls == [{"tag": "inproc", "value": "yes"}]
    texts = [e.text for e in events if isinstance(e, TextDelta)]
    assert any("in-process approved and finished" in t for t in texts)
    assert not key_exists(run_state_path(sdk.loop.session.id)), "RunState must be cleared after resolution"


# ── G.2 cross-process resume from persisted RunState ──────────────────────────


async def _make_interrupted_persisted_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[RunState, str]:
    """Run a real turn that suspends mid-batch and is interrupted/cancelled."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    tool1 = RecordTool()
    sdk1, _ = _make_sdk(
        [
            {
                "tools": [
                    {"id": "call_prior", "name": "hitl_record", "arguments": {"tag": "prior", "value": "done"}},
                    {"id": "call_ok", "name": "hitl_record", "arguments": {"tag": "keep", "value": "run-me"}},
                    {"id": "call_no", "name": "hitl_record", "arguments": {"tag": "refuse", "value": "never-run"}},
                ],
            }
        ],
        tool1,
    )
    orig_check = sdk1.loop.safety.check_tool_permission

    async def _ask_selective(name: str, args: dict[str, Any]) -> Any:
        if name == "hitl_record" and args.get("tag") in ("keep", "refuse"):
            return PermissionAsk(reason="user review required")
        if name == "hitl_record" and args.get("tag") == "prior":
            return PermissionAllow(reason="pre-allowed prior")
        return await orig_check(name, args)

    monkeypatch.setattr(sdk1.loop.safety, "check_tool_permission", _ask_selective)

    # Pre-load completed prior result to verify prior completed work is never re-run on resume.
    sdk1.loop.session.add_message(
        "assistant",
        "",
        tool_calls=[{
            "id": "call_done_before",
            "type": "function",
            "function": {"name": "hitl_record", "arguments": json.dumps({"tag": "before", "value": "done"})},
        }],
    )
    sdk1.loop.session.add_tool_result("call_done_before", "already-done-result", is_error=False)

    drain = asyncio.create_task(_drain(sdk1.loop, "execute the batch"))
    rs_path = run_state_path(sdk1.loop.session.id)
    try:
        await _wait_until(
            lambda: key_exists(rs_path) and bool(sdk1.loop._mode_mgr.pending_permission),
        )
        # Prior tool in the same batch should already have executed; the other two are pending.
        await asyncio.sleep(0.05)
        drain.cancel()
        await asyncio.gather(drain, return_exceptions=True)
        # Cancellation is processed by the suspended permission coroutine.
        await _wait_until(
            lambda: (lambda r: r is not None and r.status == "interrupted")(load_run_state(sdk1.loop.session.id)),
            timeout=10.0,
        )
    finally:
        if not drain.done():
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)

    rs = load_run_state(sdk1.loop.session.id)
    assert rs is not None
    assert rs.status == "interrupted"
    pending_ids = {c["id"] for c in rs.pending_tool_calls}
    assert "call_ok" in pending_ids and "call_no" in pending_ids, (
        f"expected both batch siblings in pending_tool_calls, got {pending_ids}"
    )
    # Transcript snapshot already has assistant tool_calls for both pending ids.
    assert any(
        m.get("role") == "assistant"
        and {tc["id"] for tc in (m.get("tool_calls") or [])} >= {"call_ok", "call_no"}
        for m in rs.messages_snapshot
    )
    assert rs.completed_tool_results, "completed_tool_results should be populated"
    completed_ids = {r["tool_call_id"] for r in rs.completed_tool_results}
    snap_tool_ids = {m["tool_call_id"] for m in rs.messages_snapshot if m.get("role") == "tool"}
    assert "call_done_before" in completed_ids
    # Parallel sibling is either already completed (in snapshot/completed list) or
    # conservatively still listed in pending_tool_calls so resume settles it once.
    assert "call_prior" in (completed_ids | snap_tool_ids | pending_ids)
    # Sequential gating may leave the allowed sibling pending when an earlier
    # sibling prompts; nothing disallowed may have run before the interrupt.
    assert all(c["tag"] != "refuse" for c in tool1.calls)
    prior_run_count = len(tool1.calls)

    # Fresh SDK (new process-equivalent state): brand-new empty session on disk root.
    assert rs.session_id == sdk1.loop.session.id
    assert key_exists(rs_path)
    return rs, rs_path


@pytest.mark.asyncio
async def test_cross_process_resume_approves_refuses_continues_and_never_reruns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rs, rs_path = await _make_interrupted_persisted_run(tmp_path, monkeypatch)
    keep_orig_path = str(tmp_path / "original_snapshot.json")
    fs.write_text(keep_orig_path, rs.to_json(), root=str(tmp_path))

    # Fresh session + fresh loop + fresh tool registry (simulating a new OS process).
    tool2 = RecordTool()
    sdk2, _ = _make_sdk(
        [{"text": "Final answer after HITL resume: approved ran, refused skipped."}],
        tool2,
        default_text="Final answer after HITL resume: approved ran, refused skipped.",
    )
    # Clean runtime session binding while keeping persisted session id independent.
    sdk2.loop.session.messages.clear()
    orig_check2 = sdk2.loop.safety.check_tool_permission

    async def _policy2(name: str, args: dict[str, Any]) -> Any:
        if name == "hitl_record":
            return PermissionAllow(reason="resume gate already evaluated")
        return await orig_check2(name, args)

    monkeypatch.setattr(sdk2.loop.safety, "check_tool_permission", _policy2)

    prior_already_recorded = "call_prior" in rs.completed_tool_results or any(
        m.get("tool_call_id") == "call_prior" for m in rs.messages_snapshot if m.get("role") == "tool"
    )
    events = [ev async for ev in sdk2.resume_approval(
        rs.session_id,
        decisions={"call_prior": True, "call_ok": True, "call_no": False},
    )]

    # Approved pending call executed exactly once on fresh loop; refused never ran.
    keep_runs = [c for c in tool2.calls if c["tag"] == "keep"]
    refuse_runs = [c for c in tool2.calls if c["tag"] == "refuse"]
    assert keep_runs == [{"tag": "keep", "value": "run-me"}], f"unexpected tool2 calls: {tool2.calls}"
    assert refuse_runs == []
    prior_runs = [c for c in tool2.calls if c["tag"] == "prior"]
    if prior_already_recorded:
        assert prior_runs == []  # already finished before crash -> never re-run
    else:
        assert len(prior_runs) <= 1

    msgs = sdk2.loop.session.messages
    by_tool_id = {str(m["tool_call_id"]): m for m in msgs if m.get("role") == "tool"}
    assert "call_ok" in by_tool_id and not by_tool_id["call_ok"].get("is_error", False)
    assert "call_no" in by_tool_id and by_tool_id["call_no"].get("is_error") is True
    assert "refused" in by_tool_id["call_no"]["content"].lower() or "denied" in by_tool_id["call_no"]["content"].lower()
    # Prior tool results present and not duplicated.
    prior_msgs = [m for m in msgs if m.get("role") == "tool" and m.get("tool_call_id") == "call_done_before"]
    assert len(prior_msgs) == 1 and prior_msgs[0]["content"] == "already-done-result"

    # Native assistant/tool pairing: every tool message has a matching assistant tool_call and vice versa.
    assistant_tcs = {
        tc["id"]
        for m in msgs if m.get("role") == "assistant"
        for tc in (m.get("tool_calls") or []) if tc.get("id")
    }
    tool_msg_ids = {m["tool_call_id"] for m in msgs if m.get("role") == "tool"}
    assert tool_msg_ids <= assistant_tcs, f"orphan tool results: {tool_msg_ids - assistant_tcs}"
    assert assistant_tcs <= tool_msg_ids, f"unanswered tool calls: {assistant_tcs - tool_msg_ids}"

    # Continued loop emitted final answer text and Finish(stop).
    texts = [e.text for e in events if isinstance(e, TextDelta)]
    assert any("Final answer after HITL resume" in t for t in texts), f"texts={texts}"
    assert any(getattr(e, "reason", None) == "stop" for e in events), "continuation Finish(stop) missing"

    # RunState file cleaned on normal completion.
    assert not key_exists(rs_path), "RunState file must be cleared after cross-process resume completes"

    # Replaying the same original RunState (e.g. client retry after network drop) never re-runs tools.
    replay_events = [ev async for ev in sdk2.resume_approval(
        load_run_state(keep_orig_path),
        decisions={"call_ok": True, "call_no": True},
    )]
    assert [c for c in tool2.calls if c["tag"] == "keep"] == [{"tag": "keep", "value": "run-me"}], (
        f"replay re-executed already-settled tool: {tool2.calls}"
    )
    assert not [c for c in tool2.calls if c["tag"] == "refuse"], "replay executed refused tool"
    assert replay_events  # continuation still produced a response

    # Explicit JSON file path also loads correctly on a fresh independent loop.
    tool3 = RecordTool()
    sdk3, _ = _make_sdk([{"text": "third"}], tool3, default_text="third")
    sdk3.loop.session.messages.clear()

    async def _policy3(name: str, args: dict[str, Any]) -> Any:
        return PermissionAllow(reason="ok")

    monkeypatch.setattr(sdk3.loop.safety, "check_tool_permission", _policy3)
    _ = [ev async for ev in sdk3.resume_approval(
        keep_orig_path, decisions={"call_ok": True, "call_no": False}
    )]
    assert [c for c in tool3.calls if c["tag"] == "keep"] == [{"tag": "keep", "value": "run-me"}]
    assert all(c["tag"] != "refuse" for c in tool3.calls)
    await sdk2.aclose()
    await sdk3.aclose()


@pytest.mark.asyncio
async def test_cross_process_resume_policy_hard_deny_and_missing_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    # No persisted RunState for unknown session -> FileNotFoundError.
    tool_missing = RecordTool()
    sdk_missing, _ = _make_sdk([{"text": "unused"}], tool_missing)
    sdk_missing.loop.session.messages.clear()
    with pytest.raises(FileNotFoundError):
        _ = [ev async for ev in sdk_missing.resume_approval("never-existed-session-xyz", decisions={})]
    await sdk_missing.aclose()

    rs = RunState(
        run_id="r-harddeny",
        session_id="sess-harddeny",
        status="waiting_permission",
        pending_tool_calls=[
            {"id": "call_deny", "name": "hitl_record", "args": {"tag": "bad", "value": "x"},
             "reason": "ask", "policy_decision": {"behavior": "ask"}},
        ],
        messages_snapshot=[],
        budget_state={},
    )
    save_run_state(rs)
    tool = RecordTool()
    sdk, _ = _make_sdk([{"text": "handled policy denial"}], tool, default_text="handled policy denial")
    sdk.loop.session.messages.clear()

    async def _deny_policy(name: str, args: dict[str, Any]) -> Any:
        if name == "hitl_record":
            return PermissionDeny(reason="hard security policy forbids tag=bad")
        return PermissionAllow(reason="ok")

    monkeypatch.setattr(sdk.loop.safety, "check_tool_permission", _deny_policy)
    ev_deny = [ev async for ev in sdk.resume_approval(rs, decisions={"call_deny": True})]
    assert any(getattr(e, "is_error", False) for e in ev_deny)
    assert tool.calls == []  # user approval never overrides policy deny
    tool_msgs = [m for m in sdk.loop.session.messages if m.get("role") == "tool"]
    assert len(tool_msgs) == 1 and tool_msgs[0].get("is_error") is True
    assert any("policy" in m["content"].lower() for m in tool_msgs)
    assert not key_exists(run_state_path("sess-harddeny"))
    await sdk.aclose()
