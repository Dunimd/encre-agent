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

__doc__ = """Tests for the product-layer Firmiana domain and its host hooks."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID


def test_host_hooks_registered_on_package_import() -> None:
    """Importing the Firmiana package installs every generic host hook."""
    from encre.contracts.host_hooks import host_hook

    for name in (
        "session.prompt_brief",
        "session.tool_policy",
        "evolution.self_run_brief",
        "evolution.control_surface_session",
        "manage.host_actions",
    ):
        assert host_hook(name) is not None, name


def test_session_brief_only_on_firmiana_thread_or_idle() -> None:
    from encre_agent.firmiana import persona

    firmiana = persona.session_brief(FIRMIANA_SESSION_ID, agent_mode="default", has_stable_profile=True)
    assert "Firmiana" in firmiana
    other = persona.session_brief("ordinary-session", agent_mode="default", has_stable_profile=True)
    assert other == ""
    idle = persona.session_brief("some-session", agent_mode="idle", has_stable_profile=False)
    assert idle and idle == persona.steward_brief()


def test_session_tool_policy_enforces_grants(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre_agent.firmiana import authority

    monkeypatch.setattr(
        authority,
        "get_firmiana_authority",
        lambda: SimpleNamespace(is_granted=lambda scope: scope == "memory"),
    )
    assert authority.session_tool_policy(FIRMIANA_SESSION_ID, "memory_search") == ""
    denied = authority.session_tool_policy(FIRMIANA_SESSION_ID, "browser_navigate")
    assert "browser" in denied
    assert authority.session_tool_policy("ordinary-session", "browser_navigate") == ""


def test_path_guard_extra_roots_policy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from encre.kernel.services import set_store
    from encre.storage.file_store import install_storage
    from encre.tools import path_guard

    from encre_agent.firmiana import authority

    previous_policy = path_guard._extra_roots_policy
    install_storage(root=tmp_path)
    try:
        monkeypatch.setattr(path_guard, "remap_path", lambda p, **kw: p)
        monkeypatch.setattr(path_guard, "_loop_is_general", lambda loop: False)

        workspace = tmp_path / "ws"
        workspace.mkdir()
        fake_loop = SimpleNamespace(
            session=SimpleNamespace(id=FIRMIANA_SESSION_ID),
            config=SimpleNamespace(workspace=str(workspace), permissions=SimpleNamespace(extra_paths=[])),
        )
        monkeypatch.setattr(path_guard, "_resolve_loop", lambda: fake_loop)

        captured: list[list[str]] = []

        def fake_validate(
            path: str,
            *,
            tool: str,
            for_write: bool,
            workspace_roots: list[str],
            extra_paths: Any = None,
        ) -> Any:
            captured.append(list(workspace_roots))
            return path_guard.PathGuardResult(True, "", path)

        monkeypatch.setattr(path_guard, "validate_path", fake_validate)

        granted = False
        monkeypatch.setattr(
            authority,
            "get_firmiana_authority",
            lambda: SimpleNamespace(is_granted=lambda scope: granted if scope == "files" else False),
        )
        path_guard.set_extra_path_roots_policy(authority.firmiana_extra_path_roots)

        path_guard.guard_tool_path("notes.txt", tool="file_read", for_write=False)
        firmiana_root = str(tmp_path / "firmiana")
        assert firmiana_root in captured[-1]
        assert str(Path.home()) not in captured[-1]
        assert str(workspace) in captured[-1]

        granted = True
        path_guard.guard_tool_path("notes.txt", tool="file_read", for_write=False)
        assert firmiana_root in captured[-1]
        assert str(Path.home()) in captured[-1]

        # Fail-closed default when no policy provider is registered.
        path_guard.set_extra_path_roots_policy(None)
        path_guard.guard_tool_path("notes.txt", tool="file_read", for_write=False)
        assert firmiana_root not in captured[-1]
        assert str(Path.home()) not in captured[-1]

        # Non-Firmiana sessions never receive Firmiana roots from the policy.
        assert authority.firmiana_extra_path_roots("ordinary-session") == []
    finally:
        path_guard.set_extra_path_roots_policy(previous_policy)
        set_store(None)


def test_governor_turn_in_flight_state_values() -> None:
    from encre.loop.state import LoopState

    from encre.improve.autonomy.governor import AutonomyGovernor

    def make_governor(state: Any) -> AutonomyGovernor:
        loop = SimpleNamespace(state_manager=SimpleNamespace(loop_state=SimpleNamespace(state=state)))
        gov = AutonomyGovernor.__new__(AutonomyGovernor)
        gov._engine = SimpleNamespace(_runtime_bindings=[lambda: loop])
        return gov

    assert make_governor(LoopState.IDLE)._any_turn_in_flight() is False
    assert make_governor(LoopState.STOPPED)._any_turn_in_flight() is False
    assert make_governor(None)._any_turn_in_flight() is False
    assert make_governor(LoopState.RUNNING)._any_turn_in_flight() is True
    assert make_governor("running")._any_turn_in_flight() is True
    assert make_governor(LoopState.WAITING_PERMISSION)._any_turn_in_flight() is True
