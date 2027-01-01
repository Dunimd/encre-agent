#!/usr/bin/env python3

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

from __future__ import annotations

"""Persistent team semantics: one team per session, one chosen leader, reused leader session."""


import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from encre.contracts.delegation import DelegationResult, DelegationStatus
from encre.team import runtime as team_mod
from encre.delegation import dialogue as dialogue_mod


class _Session:
    id = "root-session"
    metadata = {"workspace": tempfile.gettempdir()}


class _Loop:
    def __init__(self) -> None:
        self.session = _Session()
        self.calls: list[object] = []

    async def submit_delegation(self, request):
        self.calls.append(request)
        return DelegationResult(
            status=DelegationStatus.COMPLETED,
            content="leader result",
            session_id=request.session_id or request.resume_session_id,
        )


def test_one_team_per_session_reuses_leader_and_records_members(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    loop = _Loop()
    monkeypatch.setattr(team_mod, "_active_loop", lambda: loop)

    first = asyncio.run(team_mod.run_team_task("first task", leader_role="architect", timeout_seconds=10))
    assert first["team_id"].startswith("team_")
    assert first["leader_role"] == "architect"
    assert first["failed"] is False
    assert loop.calls[0].origin_metadata["team_leader"] is True
    assert loop.calls[0].session_id == first["leader_session_id"]

    second = asyncio.run(team_mod.run_team_task("second task", timeout_seconds=10))
    assert second["team_id"] == first["team_id"]
    assert loop.calls[1].resume_session_id == first["leader_session_id"]

    conflict = asyncio.run(team_mod.run_team_task("third task", leader_role="coder", timeout_seconds=10))
    assert "already has a team" in conflict["content"]

    team_mod.record_team_member(
        parent_session_id=_Session.id,
        team_id=first["team_id"],
        role="Coder",
        prompt="implement it",
        session_id="member-1",
        content="done",
        failed=False,
    )
    third = asyncio.run(team_mod.run_team_task("fourth task", timeout_seconds=10))
    assert len(third["members"]) == 1
    assert third["members"][0]["role"] == "Coder"
    assert third["members"][0]["status"] == "completed"
    assert team_mod.load_team(_Session.id)["leader_role"] == "architect"

    team_mod.delete_team(_Session.id)
    assert team_mod.load_team(_Session.id) is None


def test_ensure_team_preinitializes_unbound_team_and_first_task_binds_leader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    loop = _Loop()
    monkeypatch.setattr(team_mod, "_active_loop", lambda: loop)

    team = team_mod.ensure_team(_Session.id, workspace=str(tmp_path))
    assert team["leader_role"] == ""
    assert team["leader_session_id"] == ""
    assert team["started"] is False

    again = team_mod.ensure_team(_Session.id, workspace=str(tmp_path))
    assert again["id"] == team["id"]

    first = asyncio.run(team_mod.run_team_task("first task", leader_role="researcher", timeout_seconds=10))
    assert first["team_id"] == team["id"]
    assert first["leader_role"] == "researcher"
    assert team_mod.load_team(_Session.id)["leader_role"] == "researcher"

    conflict = asyncio.run(team_mod.run_team_task("second task", leader_role="coder", timeout_seconds=10))
    assert "already has a team" in conflict["content"]


def test_root_loop_initializes_team_before_prompt_and_sub_agents_do_not(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from types import SimpleNamespace

    from encre.loop.phases.prompt_build import PromptBuildMixin

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))

    class _PromptLoop(PromptBuildMixin):
        def __init__(self, session_id: str, depth: int) -> None:
            self.session = SimpleNamespace(
                id=session_id, metadata={"workspace": str(tmp_path)}
            )
            self.config = SimpleNamespace(workspace=str(tmp_path))
            self.sub_agent_depth = depth

    root = _PromptLoop("root-session-eager", 0)
    asyncio.run(root._initialize_session_team())
    team = team_mod.load_team("root-session-eager")
    assert team is not None and team["id"] == root._session_team["id"]
    assert team["leader_role"] == ""

    child = _PromptLoop("child-session-eager", 1)
    asyncio.run(child._initialize_session_team())
    assert child._session_team is None
    assert team_mod.load_team("child-session-eager") is None


def test_team_members_share_the_root_session_peer_domain() -> None:
    from encre.loop.sub_agent import _peer_domain_session_id

    # Ordinary sub-agent: immediate parent is its peer domain.
    assert _peer_domain_session_id({}, "parent-session") == "parent-session"
    # A Team Leader's child resolves to the root session owning the Team.
    assert (
        _peer_domain_session_id(
            {"team_id": "team_abc", "team_leader": True, "parent_session_id": "root-session"},
            "leader-session",
        )
        == "root-session"
    )
def test_team_task_board_claim_blockers_and_completion(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    team = team_mod.ensure_team("root-board", str(tmp_path))
    assert team["tasks"] == []

    first = team_mod.add_team_task("root-board", "design", created_by="leader")
    second = team_mod.add_team_task(
        "root-board", "implement", created_by="leader", blocked_by=[first["id"]],
    )
    assert second["status"] == "blocked"

    with pytest.raises(ValueError, match="blocked"):
        team_mod.claim_team_task("root-board", second["id"], "coder-1")

    claimed = team_mod.claim_team_task("root-board", first["id"], "architect-1")
    assert claimed["status"] == "in_progress"
    assert claimed["assignee"] == "architect-1"

    team_mod.update_team_task("root-board", first["id"], status="completed", result="done")
    board = {task["id"]: task for task in team_mod.list_team_tasks("root-board")}
    assert board[first["id"]]["status"] == "completed"
    assert board[second["id"]]["status"] == "pending"


def test_team_listing_and_agent_task_projection(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    team = team_mod.ensure_team("root-proj", "/workspace/demo")
    team["started"] = True
    team["leader_session_id"] = "leader-1"
    team["leader_role"] = "coder"
    team["members"] = [{"session_id": "member-1", "role": "tester", "status": "completed"}]
    team_mod.save_team("root-proj", team)
    team_mod.add_team_task("root-proj", "Ship the fix", assignee="tester")

    listed = team_mod.list_teams()
    assert [key for key, _ in listed] == ["root-proj"]

    from encre_agent.protocol.handlers.team import build_agent_tasks

    snapshot = build_agent_tasks(
        [
            {
                "session_id": "live-1",
                "state": "running",
                "metadata": {
                    "channel": "sub_agent",
                    "name": "worker",
                    "team_id": team["id"],
                    "parent_session_id": "root-proj",
                },
            }
        ],
        listed,
    )
    assert {a["session_id"] for a in snapshot["agents"]} == {"live-1", "leader-1", "member-1"}
    assert snapshot["agents"][0]["session_id"] == "live-1"
    assert snapshot["tasks"][0]["subject"] == "Ship the fix"
    assert snapshot["tasks"][0]["parent_session_id"] == "root-proj"
    assert snapshot["tasks"][0]["team_id"] == team["id"]


def test_cross_session_messages_persist_inbox_and_tools_bind_sender(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from types import SimpleNamespace

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    for sid in ("target-one", "target-two"):
        session_dir = tmp_path / "sessions" / sid
        session_dir.mkdir(parents=True, exist_ok=True)
        (session_dir / "meta.json").write_text('{"title": "demo"}', encoding="utf-8")

    sent = dialogue_mod.send_session_message(
        "root-session", "target-one", "handoff body", kind="handoff"
    )
    unread = dialogue_mod.list_session_messages("target-one", unread_only=True)
    assert [m["id"] for m in unread] == [sent["id"]]
    assert unread[0]["from_session_id"] == "root-session"
    assert dialogue_mod.mark_session_messages_read("target-one", [sent["id"]]) == 1
    assert dialogue_mod.list_session_messages("target-one", unread_only=True) == []
    assert dialogue_mod.list_session_messages("target-one")[0]["read_at"]

    import encre.tools.runtime as tools_runtime
    from encre.delegation.dialogue_tools import _build_shared_collab_tools

    monkeypatch.setattr(
        tools_runtime,
        "resolve_loop",
        lambda: SimpleNamespace(session=SimpleNamespace(id="root-session", metadata={})),
    )
    tools = {tool.name: tool for tool in _build_shared_collab_tools()}
    assert {
        "list_team_tasks", "create_team_task", "claim_team_task", "update_team_task",
        "send_session_message", "list_session_messages", "list_session_targets",
    } <= set(tools)
    result = asyncio.run(
        tools["send_session_message"].execute(
            to_session_id="target-two", content="ping", kind="question"
        )
    )
    assert '"from_session_id": "root-session"' in result
    assert '"to_session_id": "target-two"' in result
    targets = json.loads(asyncio.run(tools["list_session_targets"].execute()))
    assert {item["session_id"] for item in targets["sessions"]} == {
        "target-one", "target-two",
    }
    rejected = asyncio.run(
        tools["send_session_message"].execute(
            to_session_id="root-session", content="self"
        )
    )
    assert rejected.startswith("Error:")


def test_cross_session_message_is_injected_into_next_model_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from types import SimpleNamespace

    from encre.loop.wiring import _LoopWiringMixin

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    dialogue_mod.send_session_message("source-session", "target-session", "please review", kind="request")

    handlers: dict = {}

    class _Bus:
        def on(self, event, handler, **kwargs):
            handlers[event] = handler

    fake = SimpleNamespace(
        session=SimpleNamespace(id="target-session", metadata={"workspace": str(tmp_path)}),
        event_bus=_Bus(),
    )
    _LoopWiringMixin._mount_orchestrator_peer_drain(fake)
    messages = [{"role": "user", "content": "current task"}]
    result = asyncio.run(
        handlers["pre_model_request"](messages=messages, tools=[])
    )
    assert result is not None
    injected = result["modified_input"]["messages"][-1]["content"]
    assert "CROSS-SESSION INPUT" in injected
    assert "please review" in injected
    assert "from_session=source-session" in injected
    assert dialogue_mod.list_session_messages("target-session", unread_only=True) == []
