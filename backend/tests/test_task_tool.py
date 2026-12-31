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

"""Behaviour of the ``ea-tool-task`` durable delegation projection.

The tool owns no task registry: each action reads or mutates records held by
:class:`encre.execution.kernel.ExecutionKernel`.  These tests pin that contract:
create delegates through the active loop and writes a ``surface == "task"``
record, list/get/output read durable state (and ignore foreign records), stop
goes through ``DelegationEngine.cancel_by_id()`` and falls back to the kernel
when no loop is active, and unknown ids produce friendly errors instead of
reviving the removed in-memory task-manager API.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_PKG_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-task"
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

from ea_tool_task.tool import (  # noqa: E402
    _task_create,
    _task_execute,
    _task_get,
    _task_list,
    _task_output,
    _task_stop,
)
from encre.execution import (  # noqa: E402
    ExecutionStatus,
    get_execution_kernel,
    reset_execution_kernel,
)
from encre.kernel.services import reset_shared_services, set_store  # noqa: E402
from encre.storage.memory import MemoryStore  # noqa: E402
from encre.tools import runtime  # noqa: E402


class _FakeSession:
    id = "session-task-tests"


class _FakeDelegation:
    """Minimal stand-in that writes records the way ``DelegationEngine`` does."""

    def __init__(self) -> None:
        self.requests = []
        self.cancelled: list[str] = []

    def spawn(self, request):
        self.requests.append(request)
        execution_id = f"delegation-{len(self.requests)}"
        kernel = get_execution_kernel()
        metadata = request.origin_metadata or {}
        kernel.claim(
            execution_id,
            kind=f"delegation:{request.kind.value}",
            payload={
                "session_id": request.session_id or "",
                "name": request.name,
                "description": str(metadata.get("description", "")),
                "parent_id": str(metadata.get("parent_id", "")),
                "surface": str(metadata.get("surface", "")),
                "prompt_chars": len(request.prompt or ""),
            },
        )
        return SimpleNamespace(id=execution_id)

    def cancel_by_id(self, handle_id: str) -> str:
        self.cancelled.append(handle_id)
        record = get_execution_kernel().cancel(handle_id, reason="cancelled by user")
        return "cancelled" if record is not None else "failed"


class _FakeLoop:
    def __init__(self) -> None:
        self.session = _FakeSession()
        self.delegation = _FakeDelegation()


@pytest.fixture(autouse=True)
def isolated_execution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Give each test a fresh in-memory store and execution kernel."""
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", None)
    reset_shared_services()
    set_store(MemoryStore())
    reset_execution_kernel()
    runtime.set_parent_loop(None)
    try:
        yield
    finally:
        runtime.set_parent_loop(None)
        set_store(None)
        reset_execution_kernel()
        reset_shared_services()


def _completed_task(task_id: str, *, name: str = "done", content: str = "ok") -> None:
    kernel = get_execution_kernel()
    claim = kernel.claim(
        task_id,
        kind="delegation:agent",
        payload={"surface": "task", "name": name, "description": "desc"},
    )
    kernel.settle(claim, ExecutionStatus.COMPLETED, result={"content": content})


# ---------------------------------------------------------------------------
# create
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_requires_name_and_prompt() -> None:
    assert (await _task_create(prompt="only prompt")).startswith("Error:")
    assert (await _task_create(name="only name")).startswith("Error:")


@pytest.mark.asyncio
async def test_create_without_active_loop_returns_error() -> None:
    result = await _task_create(name="research", prompt="do it")
    assert "no active agent loop" in result


@pytest.mark.asyncio
async def test_create_spawns_delegation_and_writes_task_surface_record() -> None:
    loop = _FakeLoop()
    runtime.set_parent_loop(loop)

    result = await _task_create(
        name="research",
        prompt="investigate",
        description="detail",
        parent_id="parent-1",
    )
    assert result.startswith("Task created: ")
    task_id = result.split(": ", 1)[1]

    request = loop.delegation.requests[0]
    assert request.prompt == "investigate"
    assert request.name == "research"
    assert request.session_id == "session-task-tests"
    assert request.origin_metadata["surface"] == "task"

    record = get_execution_kernel().get(task_id)
    assert record is not None
    assert record.kind == "delegation:agent"
    assert record.payload["surface"] == "task"
    assert record.payload["name"] == "research"
    assert record.payload["description"] == "detail"
    assert record.payload["parent_id"] == "parent-1"


# ---------------------------------------------------------------------------
# list / get / output
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_filters_to_the_task_surface() -> None:
    loop = _FakeLoop()
    runtime.set_parent_loop(loop)
    await _task_create(name="mine", prompt="p")

    kernel = get_execution_kernel()
    kernel.claim(
        "delegation-foreign",
        kind="delegation:agent",
        payload={"surface": "agent", "name": "foreign"},
    )
    kernel.claim("dag:w:n", kind="dag", payload={"surface": "task", "name": "dag-node"})

    listing = await _task_list()
    assert "mine" in listing
    assert "foreign" not in listing
    assert "dag-node" not in listing


@pytest.mark.asyncio
async def test_list_status_filter_reads_durable_status() -> None:
    _completed_task("task-done", name="finished")

    completed = await _task_list(status="completed")
    assert "finished" in completed
    assert (await _task_list(status="running")) == "No tasks found."


@pytest.mark.asyncio
async def test_list_with_no_records_is_friendly() -> None:
    assert (await _task_list()) == "No tasks found."


@pytest.mark.asyncio
async def test_get_returns_a_durable_snapshot() -> None:
    _completed_task("task-1", name="snapshot", content="the answer")

    text = await _task_get(task_id="task-1")
    assert "ID: task-1" in text
    assert "Name: snapshot" in text
    assert "Status: completed" in text
    assert "Description: desc" in text
    assert "Result: the answer" in text


@pytest.mark.asyncio
async def test_get_rejects_unknown_and_foreign_records() -> None:
    get_execution_kernel().claim(
        "delegation-other",
        kind="delegation:agent",
        payload={"surface": "agent", "name": "other"},
    )
    assert (await _task_get(task_id="missing")).startswith("Error: Task not found")
    assert (await _task_get(task_id="delegation-other")).startswith("Error: Task not found")


@pytest.mark.asyncio
async def test_output_requires_task_id() -> None:
    assert (await _task_output()).startswith("Error: task_id is required.")


@pytest.mark.asyncio
async def test_output_returns_json_for_a_terminal_task() -> None:
    _completed_task("task-2", name="json", content="payload")

    raw = await _task_output(task_id="task-2", block=False)
    data = json.loads(raw)
    assert data["id"] == "task-2"
    assert data["name"] == "json"
    assert data["status"] == "completed"
    assert data["result"] == "payload"


@pytest.mark.asyncio
async def test_output_blocking_returns_immediately_when_timeout_is_zero() -> None:
    kernel = get_execution_kernel()
    kernel.enqueue(
        "task-queued",
        kind="delegation:agent",
        payload={"surface": "task", "name": "queued"},
    )

    raw = await _task_output(task_id="task-queued", block=True, timeout=0)
    data = json.loads(raw)
    assert data["status"] == "pending"


# ---------------------------------------------------------------------------
# stop
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stop_unknown_task_returns_error() -> None:
    assert (await _task_stop(task_id="missing")).startswith("Error: Task not found")
    assert (await _task_stop()).startswith("Error: task_id is required.")


@pytest.mark.asyncio
async def test_stop_active_task_goes_through_cancel_by_id() -> None:
    loop = _FakeLoop()
    runtime.set_parent_loop(loop)
    created = await _task_create(name="cancel-me", prompt="p")
    task_id = created.split(": ", 1)[1]

    result = await _task_stop(task_id=task_id)

    assert loop.delegation.cancelled == [task_id]
    assert "cancelled" in result
    assert get_execution_kernel().get(task_id).status is ExecutionStatus.CANCELLED


@pytest.mark.asyncio
async def test_stop_terminal_task_is_idempotent() -> None:
    _completed_task("task-3")

    result = await _task_stop(task_id="task-3")
    assert "already completed" in result
    assert get_execution_kernel().get("task-3").status is ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_stop_without_loop_cancels_the_durable_record() -> None:
    kernel = get_execution_kernel()
    kernel.claim(
        "task-4",
        kind="delegation:agent",
        payload={"surface": "task", "name": "no-loop"},
    )

    result = await _task_stop(task_id="task-4")

    assert "cancelled" in result
    assert kernel.get("task-4").status is ExecutionStatus.CANCELLED


# ---------------------------------------------------------------------------
# dispatch
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_execute_validates_the_action() -> None:
    assert "'action' is required" in await _task_execute()
    assert "unknown action 'bogus'" in await _task_execute(action="bogus")
