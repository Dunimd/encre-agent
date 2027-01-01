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

"""Product-layer sandbox posture plumbing: update_agent and workspace defaults.

The harness owns the posture vocabulary and live loop recording; the product
layer only validates the client value, routes it to ``loop.set_sandbox_posture``
and persists the workspace/global mirrors without leaking a project override
into the global configuration.
"""

import asyncio
import json
from types import SimpleNamespace

from encre.config import EncreConfig
from encre_agent.protocol.handlers import settings as settings_module
from encre_agent.protocol.handlers.settings import SettingsHandlers
from encre_agent.protocol.handlers.workspace_store import (
    _apply_workspace_config,
    _save_workspace_config,
)
from encre_agent.server.protocol import ClientUpdateAgent


class _Loop:
    def __init__(self, config):
        self.config = config
        self.postures: list[str] = []
        self.cleared = 0

    def set_sandbox_posture(self, posture: str) -> str:
        self.postures.append(posture)
        self.config.sandbox_posture = posture
        return posture

    def clear_prompt_cache(self) -> None:
        self.cleared += 1


def _handler(tmp_path=None):
    cfg = EncreConfig()
    cfg.sandbox_posture = "workspace-write"
    default_cfg = EncreConfig()
    default_cfg.sandbox_posture = "workspace-write"
    loop = _Loop(cfg)
    info = SimpleNamespace(
        session_id="s-1",
        agent=SimpleNamespace(config=cfg, loop=loop),
    )
    handler = SettingsHandlers.__new__(SettingsHandlers)
    handler._get_or_create_session = lambda: info
    handler._manager = SimpleNamespace(touch=lambda sid: None)
    handler._default_config = default_cfg
    handler._workspace_path = str(tmp_path) if tmp_path is not None else ""
    handler._persisted = []
    handler._persist_config = lambda session: handler._persisted.append(session.session_id)
    sent = []
    async def _send(ws, name, **kwargs):
        sent.append((name, kwargs))
    handler._send = _send
    return handler, info, default_cfg, loop, sent


def test_client_update_agent_parses_sandbox_posture():
    msg = ClientUpdateAgent.from_dict({"type": "update_agent", "sandbox_posture": "read-only"})
    assert msg.sandbox_posture == "read-only"
    assert ClientUpdateAgent.from_dict({"type": "update_agent"}).sandbox_posture is None


def test_update_agent_routes_posture_to_loop_and_global_default():
    handler, info, default_cfg, loop, sent = _handler()
    asyncio.run(
        handler._h_update_agent(object(), ClientUpdateAgent(sandbox_posture="read_only"))
    )
    assert info.agent.config.sandbox_posture == "read-only"
    assert default_cfg.sandbox_posture == "read-only"
    assert loop.postures == ["read-only"]
    assert loop.cleared == 1
    assert handler._persisted == ["s-1"]
    name, payload = sent[-1]
    assert name == "agent_updated"
    assert payload["config"]["sandbox_posture"] == "read-only"


def test_update_agent_rejects_unknown_posture_without_side_effects():
    handler, info, default_cfg, loop, sent = _handler()
    asyncio.run(
        handler._h_update_agent(
            object(),
            ClientUpdateAgent(sandbox_posture="bogus", system_prompt="should not apply"),
        )
    )
    assert info.agent.config.system_prompt != "should not apply"
    assert default_cfg.sandbox_posture == "workspace-write"
    assert loop.postures == []
    assert handler._persisted == []
    assert sent == [
        (
            "error",
            {
                "message": "Unknown sandbox posture: 'bogus'",
                "code": "bad_request",
            },
        )
    ]


def test_update_agent_workspace_session_mirrors_without_global_leak(tmp_path, monkeypatch):
    handler, info, default_cfg, loop, sent = _handler(tmp_path)
    calls = []
    monkeypatch.setattr(
        settings_module,
        "_save_workspace_config",
        lambda path, patch: calls.append((path, patch)) or patch,
    )
    asyncio.run(
        handler._h_update_agent(object(), ClientUpdateAgent(sandbox_posture="danger-full-access"))
    )
    assert loop.postures == ["danger-full-access"]
    assert info.agent.config.sandbox_posture == "danger-full-access"
    assert default_cfg.sandbox_posture == "workspace-write"
    assert calls == [(str(tmp_path), {"sandbox_posture": "danger-full-access"})]
    assert sent[-1][1]["config"]["sandbox_posture"] == "danger-full-access"


def test_workspace_config_round_trips_and_ignores_invalid_posture(tmp_path):
    folder = tmp_path / "project"
    saved = _save_workspace_config(
        str(folder),
        {"sandbox_posture": "read-only", "permission_mode": "auto"},
    )
    assert saved["sandbox_posture"] == "read-only"
    cfg = EncreConfig()
    _apply_workspace_config(cfg, str(folder))
    assert cfg.sandbox_posture == "read-only"
    assert cfg.permission_mode == "auto"

    # Corrupt posture must not abort applying the rest of the overlay.
    (folder / ".encre" / "config.json").write_text(
        json.dumps({"sandbox_posture": "nonsense", "permission_mode": "bypass"}),
        encoding="utf-8",
    )
    cfg2 = EncreConfig()
    _apply_workspace_config(cfg2, str(folder))
    assert cfg2.sandbox_posture == "workspace-write"
    assert cfg2.permission_mode == "bypass"

    _save_workspace_config(str(folder), {"sandbox_posture": None})
    written = json.loads((folder / ".encre" / "config.json").read_text(encoding="utf-8"))
    assert "sandbox_posture" not in written
