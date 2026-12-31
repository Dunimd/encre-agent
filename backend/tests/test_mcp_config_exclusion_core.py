#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Product-layer MCP config loader excludes the internal Exa server.

Lives under ``backend/tests`` (not ``harness/tests``) because it exercises
``encre_agent.protocol.handlers.base.HandlerBase`` (SPEC J.1).
"""



def test_mcp_config_loader_ignores_internal_exa_entries(tmp_path, monkeypatch) -> None:
    import encre.storage.io as storage_io
    from encre_agent.protocol.handlers.base import HandlerBase

    path = tmp_path / "mcp.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        storage_io,
        "read_json",
        lambda *_a, **_k: {
            "mcpServers": {
                "exa": {"type": "http", "url": "https://mcp.exa.ai/mcp"},
                "custom": {"type": "http", "url": "https://example.com/mcp"},
            }
        },
    )
    servers = HandlerBase._load_mcp_servers(str(path))
    assert [s["name"] for s in servers] == ["custom"]

    monkeypatch.setattr(
        storage_io,
        "read_json",
        lambda *_a, **_k: {
            "mcpServers": [{"name": "exa"}, {"name": "custom"}]
        },
    )
    assert [s["name"] for s in HandlerBase._load_mcp_servers(str(path))] == ["custom"]

    # Canonical config_store group shape written by save_config().
    monkeypatch.setattr(
        storage_io,
        "read_json",
        lambda *_a, **_k: {
            "mcp_servers": [
                {"name": "exa", "type": "http", "url": "https://mcp.exa.ai/mcp"},
                {"name": "custom", "type": "http", "url": "https://example.com/mcp"},
            ]
        },
    )
    servers = HandlerBase._load_mcp_servers(str(path))
    assert [s["name"] for s in servers] == ["custom"]
