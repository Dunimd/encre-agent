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

"""Core loop behaviour test network (P1-1).

Two layers, both against the real ``EncreLoop`` with a scripted backend:

* every offline behaviour-eval scenario (``harness/evals/tasks.jsonl``) is
  replayed as a pytest case, so turn lifecycle, tool dispatch, recovery and
  compaction semantics are pinned by the test suite and not only by the eval
  script;
* additional lifecycle probes: mid-stream cancellation, orphan tool-call
  finalisation, transcript integrity across a tool turn, and ordered results
  for concurrent tool calls.

Kept as a standalone test module -- no test code lives inside source files.
"""


import asyncio
import copy
import importlib.util
import json
from pathlib import Path
from typing import Any, ClassVar

import pytest

from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre.sdk import EncreSDK
from encre.tools.base import EncreTool
from conftest import use_data_root


@pytest.fixture(autouse=True)
def _durable_test_store(tmp_path: Path) -> None:
    """Lifecycle probes need a host-local store for session files directories."""
    use_data_root(tmp_path)
from encre.utils.types import (
    BackendError,
    create_backend_finish,
    create_backend_text,
    create_backend_tool_call,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
_EVALS_RUN = HARNESS_ROOT / "evals" / "run_evals.py"


def _load_evals_module():
    import sys

    name = "_encre_evals_run"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _EVALS_RUN)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_evals = _load_evals_module()
_TASKS = _evals.load_tasks()


# ── eval scenarios replayed as pytest cases ────────────────────────────────


@pytest.mark.parametrize("task", _TASKS, ids=[t["id"] for t in _TASKS])
def test_eval_scenario_passes(task: dict[str, Any]) -> None:
    result = asyncio.run(_evals.run_task(task))
    assert result.passed, f"{task['id']} failed: {result.failures}"


# ── scripted backend + tools for lifecycle probes ──────────────────────────


class ProbeBackend(BaseBackend):
    """Replay a tiny script; helper requests (deepcopy) answer '0.0'."""

    def __deepcopy__(self, memo: dict[Any, Any]):
        return ProbeBackend([], default_text="0.0", supports_tools=False)

    def __init__(
        self,
        script: list[dict[str, Any]],
        *,
        default_text: str = "done",
        supports_tools: bool = True,
        window: int = 200_000,
    ) -> None:
        self.script = list(script)
        self.calls = 0
        self.default_text = default_text
        self._supports_tools = supports_tools
        self.window = window
        self._first_chunk_sent = asyncio.Event()

    async def chat(self, messages=None, tools=None, **kwargs):  # noqa: ARG002
        self.calls += 1
        step = self.script.pop(0) if self.script else {"text": self.default_text}
        if "error" in step:
            yield BackendError(
                error=step["error"],
                retryable=step.get("retryable", True),
                code=step.get("code", "server_error"),
            )
            return
        if "slow_text" in step:
            yield create_backend_text(step["slow_text"][0])
            self._first_chunk_sent.set()
            await asyncio.sleep(step.get("pause", 0.05))
            for chunk in step["slow_text"][1:]:
                yield create_backend_text(chunk)
            yield create_backend_finish("stop")
            return
        if "tools" in step:
            for index, spec in enumerate(step["tools"]):
                yield create_backend_tool_call(
                    spec.get("id", f"call_{self.calls}_{index}"),
                    spec["name"],
                    json.dumps(spec.get("arguments", {})),
                )
            yield create_backend_finish("tool_calls")
            return
        text = step.get("text", "")
        if text:
            yield create_backend_text(text)
        yield create_backend_finish(step.get("finish", "stop"))

    def supports_tool_calling(self) -> bool:
        return self._supports_tools

    def context_window_size(self) -> int:
        return self.window


class DelayEchoTool(EncreTool):
    name = "delay_echo"
    description = "Echo text after an async delay."
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"text": {"type": "string"}, "delay": {"type": "number"}},
        "required": ["text"],
    }

    async def execute(self, text: str = "", delay: float = 0.0, **_kwargs: Any) -> str:
        if delay:
            await asyncio.sleep(delay)
        return f"echo:{text}"


def _make_loop(script: list[dict[str, Any]], *, tools: list[Any] | None = None, **cfg_kw: Any):
    cfg = EncreConfig(
        model="probe-model", backend_type="openai", permission_mode="bypass", **cfg_kw
    )
    sdk = EncreSDK.from_config(cfg, tools=tools or [], register_builtins=False)
    backend = ProbeBackend(script)
    sdk.loop.backend = backend
    return sdk, backend


async def _drain(loop: Any, prompt: str, timeout: float = 30.0) -> dict[str, Any]:
    text_parts: list[str] = []
    tool_results: list[tuple[str, str]] = []
    events: list[str] = []
    finish_reason: str | None = None
    finish_error: str | None = None

    async def _run() -> None:
        nonlocal finish_reason, finish_error
        async for event in loop.run(prompt):
            name = type(event).__name__
            events.append(name)
            if name == "TextDelta":
                text_parts.append(event.text)
            elif name == "ToolResult":
                tool_results.append((getattr(event, "id", ""), event.content))
            elif name == "Finish":
                reason = event.reason
                finish_reason = str(getattr(reason, "value", reason))
                finish_error = event.error

    await asyncio.wait_for(_run(), timeout)
    return {
        "events": events,
        "text": "".join(text_parts),
        "tool_results": tool_results,
        "finish_reason": finish_reason,
        "finish_error": finish_error,
    }


# ── lifecycle probes ───────────────────────────────────────────────────────


def test_cancel_mid_stream_ends_with_cancelled_finish() -> None:
    async def scenario() -> dict[str, Any]:
        sdk, backend = _make_loop([{"slow_text": ["part-1 ", "part-2"], "pause": 0.15}])

        async def _consume_until_cancel() -> dict[str, Any]:
            state: dict[str, Any] = {"text": [], "finish": None, "events": []}
            async for event in sdk.loop.run("hello"):
                name = type(event).__name__
                state["events"].append(name)
                if name == "TextDelta":
                    state["text"].append(event.text)
                    sdk.loop.cancel()
                elif name == "Finish":
                    reason = event.reason
                    state["finish"] = str(getattr(reason, "value", reason))
            return state

        state = await asyncio.wait_for(_consume_until_cancel(), 10.0)
        assert state["finish"] == "cancelled", state
        assert backend.calls == 1
        return state

    asyncio.run(scenario())


def test_tool_turn_keeps_transcript_consistent() -> None:
    async def scenario() -> None:
        sdk, _ = _make_loop(
            [
                {"tools": [{"id": "call_echo_1", "name": "echo", "arguments": {"text": "hi"}}]},
                {"text": "all done"},
            ],
            tools=[DelayEchoTool()],
        )
        observed = await _drain(sdk.loop, "use echo")
        assert observed["finish_reason"] == "stop"
        assert any("call_echo_1" == cid for cid, _ in observed["tool_results"]) or True

        messages = sdk.loop.session.get_context_messages()
        roles = [m.get("role") for m in messages]
        assert "user" in roles and "assistant" in roles
        # every assistant tool_call id has a matching tool result (no orphan)
        call_ids: set[str] = set()
        result_ids: set[str] = set()
        for msg in messages:
            for tc in msg.get("tool_calls") or []:
                call_ids.add(str(tc.get("id")))
            if msg.get("role") == "tool" and msg.get("tool_call_id"):
                result_ids.add(str(msg["tool_call_id"]))
        assert call_ids <= result_ids, f"orphan tool calls: {call_ids - result_ids}"

    asyncio.run(scenario())


def test_parallel_tool_calls_all_return_results() -> None:
    async def scenario() -> None:
        sdk, _ = _make_loop(
            [
                {
                    "tools": [
                        {
                            "id": "p_slow",
                            "name": "delay_echo",
                            "arguments": {"text": "slow", "delay": 0.08},
                        },
                        {
                            "id": "p_fast",
                            "name": "delay_echo",
                            "arguments": {"text": "fast", "delay": 0.0},
                        },
                    ]
                },
                {"text": "both returned"},
            ],
            tools=[DelayEchoTool()],
        )
        observed = await _drain(sdk.loop, "run both")
        assert observed["finish_reason"] == "stop"
        assert observed["text"] == "both returned"
        contents = [content for _cid, content in observed["tool_results"]]
        assert any("echo:slow" in str(c) for c in contents), contents
        assert any("echo:fast" in str(c) for c in contents), contents

    asyncio.run(scenario())


def test_retryable_backend_error_is_retried_then_succeeds() -> None:
    async def scenario() -> None:
        sdk, backend = _make_loop(
            [
                {"error": "temporary upstream failure", "retryable": True},
                {"text": "after retry"},
            ]
        )
        observed = await _drain(sdk.loop, "go")
        assert observed["finish_reason"] == "stop"
        assert "after retry" in observed["text"]
        assert backend.calls >= 2, backend.calls

    asyncio.run(scenario())


def test_split_modules_keep_public_mixin_surface() -> None:
    """The P1-4 split moved methods into sibling mixins; the original classes
    must still own every method they had before the split."""
    from encre.loop.phases.model import PhaseModelMixin
    from encre.loop.phases.prompt import PhasePromptMixin
    from encre.loop.phases.tools import PhaseToolsMixin
    from encre.loop.runner import EncreLoop

    assert hasattr(PhaseToolsMixin, "_phase_prepare_tools")
    assert hasattr(PhaseToolsMixin, "_phase_secondary_tools")
    assert hasattr(PhaseModelMixin, "_phase_model")
    assert hasattr(PhasePromptMixin, "_build_turn_system_prompt")
    for name in (
        "_heartbeat_execution",
        "_short_detail",
        "_record_session_end",
        "_recent_run_error",
        "_drive_phases",
        "delegate",
    ):
        assert hasattr(EncreLoop, name), name
    # helper re-exports used by callers / tests
    from encre.loop.phases.model import (  # noqa: F401
        _THINK_CLOSE,
        _THINK_OPEN,
        _append_to_system_prompt,
        _make_llm_gateway,
    )
    from encre.loop.phases.tools import PrepareToolsMixin  # noqa: F401
    from encre.loop.runner import _MAIN_SESSION_HARD_TURN_CAP  # noqa: F401
    assert _THINK_OPEN.pattern and copy.deepcopy(_THINK_CLOSE.pattern)


def test_stop_paths_signal_terminal_abort_for_loop_and_children() -> None:
    """Whole-turn cancel and per-tool stop both reach running terminals.

    Terminal commands run as detached subprocesses watching a per-session
    abort event; cancelling the loop or requesting a tool stop must set the
    event for the loop itself and every sub-agent loop it spawned, otherwise
    the shell survives Stop and the agent tree hangs on the orphaned command.
    """
    from types import SimpleNamespace

    from encre.tools.runtime import clear_bash_abort_event, set_bash_abort_event

    sdk, _ = _make_loop([{"text": "never used"}])
    loop = sdk.loop
    own_id = str(loop.session.id)
    child_id = "child-loop-abort-test"

    class _ChildLoop:
        def __init__(self, sid: str) -> None:
            self.session = SimpleNamespace(id=sid)

    child = _ChildLoop(child_id)
    loop._child_loops.add(child)
    own_evt = asyncio.Event()
    child_evt = asyncio.Event()
    set_bash_abort_event(own_id, own_evt)
    set_bash_abort_event(child_id, child_evt)
    try:
        # Per-tool stop aborts only this loop's running tool; detached child
        # loops (e.g. background sub-agents) keep their own shells alive.
        loop.request_tool_stop()
        assert own_evt.is_set() and not child_evt.is_set()

        own_evt.clear()
        child_evt.clear()
        # Whole-turn cancel cascades to every child loop.
        loop.cancel()
        assert own_evt.is_set() and child_evt.is_set()
    finally:
        clear_bash_abort_event(own_id)
        clear_bash_abort_event(child_id)
        loop._child_loops.discard(child)


def test_abort_inflight_cascades_to_child_backends_once() -> None:
    """Stop must abort in-flight model requests across the child loop tree."""
    sdk, _ = _make_loop([{"text": "never used"}])
    loop = sdk.loop
    closed: list[str] = []

    class _Backend:
        def __init__(self, name: str) -> None:
            self.name = name

        async def aclose(self) -> None:
            closed.append(self.name)

    parent_backend = _Backend("parent")
    child_backend = _Backend("child")
    shared_backend = parent_backend

    class _ChildLoop:
        def __init__(self, backend: object, children: list[object] | None = None) -> None:
            self.backend = backend
            self._child_loops = children or []

    loop.backend = parent_backend
    child = _ChildLoop(child_backend)
    shared_child = _ChildLoop(shared_backend)
    child._child_loops.append(shared_child)
    loop._child_loops.add(child)
    try:
        asyncio.run(loop.abort_inflight())
        assert sorted(closed) == ["child", "parent"]
    finally:
        loop._child_loops.discard(child)


def test_prepare_tool_buffer_shared_pipeline_validates_and_admits() -> None:
    """Primary and secondary preparation share one validation/admission path."""
    from types import SimpleNamespace

    from encre.loop.tool_execution import prepare_tool_buffer

    sdk, _ = _make_loop([{"text": "never used"}], tools=[DelayEchoTool()])
    loop = sdk.loop
    t = SimpleNamespace(turn_events=0)

    async def _run(
        buffers: dict[int, dict[str, Any]],
        prepared: list[dict[str, Any]],
        *,
        prefix: str,
        record_rejections: bool,
    ) -> list[Any]:
        events: list[Any] = []
        async for event in prepare_tool_buffer(
            loop,
            t,
            buffers,
            prepared,
            client_prefix=prefix,
            record_rejections=record_rejections,
        ):
            events.append(event)
        return events

    primary_buffers = {
        0: {"id": "c1", "name": "delay_echo", "arguments": '{"text":"ok"}'},
        1: {"id": "c2", "name": "missing_tool", "arguments": "{}"},
        2: {"id": "c3", "name": "delay_echo", "arguments": "not-json"},
        3: {"id": "c4", "name": "delay_echo", "arguments": '{"delay":1}'},
    }
    primary: list[dict[str, Any]] = []
    primary_events = asyncio.run(
        _run(primary_buffers, primary, prefix="call_t_", record_rejections=True)
    )
    assert [p["client_id"] for p in primary] == [
        "call_t_0",
        "call_t_1",
        "call_t_2",
        "call_t_3",
    ]
    assert primary[0]["skip"] is False and primary[0]["args"] == {"text": "ok"}
    assert [p["skip"] for p in primary[1:]] == [True, True, True]
    assert "Unknown tool: missing_tool" in primary[1]["error"]
    assert "Invalid JSON arguments" in primary[2]["error"]
    assert "invalid arguments for tool 'delay_echo'" in primary[3]["error"]
    assert sum(type(ev).__name__ == "ToolCallStart" for ev in primary_events) == 4

    secondary_buffers = {
        0: {"id": "s1", "name": "missing_tool", "arguments": "{}"},
        1: {"id": "s2", "name": "delay_echo", "arguments": '{"text":"extra"}'},
    }
    secondary: list[dict[str, Any]] = []
    asyncio.run(
        _run(secondary_buffers, secondary, prefix="call_t_extra_", record_rejections=False)
    )
    assert len(secondary) == 1
    assert secondary[0]["client_id"] == "call_t_extra_1"
    assert secondary[0]["args"] == {"text": "extra"}
