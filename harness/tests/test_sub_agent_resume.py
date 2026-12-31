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

import pytest

from encre.contracts.delegation import DelegationRequest
from encre.loop.sub_agent import _load_resumed_sub_agent_session
from conftest import use_data_root as set_data_root


def _write_sub_agent_session(root, sid: str, parent_id: str) -> None:
    from encre.config import EncreConfig
    from encre.session import EncreSession

    set_data_root(root)
    config = EncreConfig()
    session = EncreSession(config)
    session.id = sid
    session.metadata["channel"] = "sub_agent"
    session.metadata["parent_session_id"] = parent_id
    session.parent_session_id = parent_id
    session.add_message("user", "original task")
    session.add_message("assistant", "halfway result")
    target = root / "sub_agents" / sid
    target.mkdir(parents=True, exist_ok=True)
    session.save_to_dir(str(target))


def test_resume_loads_only_owned_sub_agent_session(tmp_path):
    from encre.config import EncreConfig

    _write_sub_agent_session(tmp_path, "sub-owned", "parent-a")
    config = EncreConfig()
    loaded = _load_resumed_sub_agent_session("parent-a", "sub-owned", config)
    assert loaded.id == "sub-owned"
    assert [m["role"] for m in loaded.messages] == ["user", "assistant"]
    assert loaded.messages[1]["content"] == "halfway result"

    with pytest.raises(PermissionError):
        _load_resumed_sub_agent_session("parent-b", "sub-owned", config)
    with pytest.raises(LookupError):
        _load_resumed_sub_agent_session("parent-a", "sub-missing", config)
    with pytest.raises(ValueError):
        _load_resumed_sub_agent_session("parent-a", "../escape", config)
    set_data_root(None)


def test_delegation_request_and_agent_tool_expose_resume_session_id(monkeypatch):
    request = DelegationRequest(prompt="continue", resume_session_id="sub-1")
    assert request.agent_kwargs()["resume_session_id"] == "sub-1"

    from pathlib import Path

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-agent")
    )
    import ea_tool_agent.tool as agent_tool_module

    props = agent_tool_module.agent_tool.input_schema["properties"]
    assert "resume_session_id" in props
