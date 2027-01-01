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

"""Boundary tests for the Codex configuration compatibility layer."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from encre import codex_compat
from encre.codex_compat import (
    apply_codex_config,
    approval_policy_to_permission_settings,
    build_codex_context,
    load_agents_chain,
    load_project_config,
    load_user_config,
    merge_mcp_servers,
)


def _codex_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "codex-home"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    return home


def _git_workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "repo"
    (ws / ".git").mkdir(parents=True)
    return ws


def test_load_agents_chain_layers_global_root_and_leaf(tmp_path: Path, monkeypatch) -> None:
    home = _codex_home(tmp_path, monkeypatch)
    (home / "AGENTS.md").write_text("global rule", encoding="utf-8")
    ws = _git_workspace(tmp_path)
    (ws / "AGENTS.md").write_text("root rule", encoding="utf-8")
    leaf = ws / "pkg" / "sub"
    leaf.mkdir(parents=True)
    (leaf / "AGENTS.override.md").write_text("leaf override", encoding="utf-8")

    chain = load_agents_chain(str(ws), cwd=str(leaf))

    assert [content for _, content in chain] == ["global rule", "root rule", "leaf override"]
    assert [Path(path) for path, _ in chain] == [
        home / "AGENTS.md",
        ws / "AGENTS.md",
        leaf / "AGENTS.override.md",
    ]


def test_load_agents_chain_resolves_relative_cwd_against_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    _codex_home(tmp_path, monkeypatch)
    ws = _git_workspace(tmp_path)
    leaf = ws / "pkg" / "sub"
    leaf.mkdir(parents=True)
    (leaf / "AGENTS.md").write_text("leaf rule", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    chain = load_agents_chain(str(ws), cwd="pkg/sub")

    assert [content for _, content in chain] == ["leaf rule"]


def test_load_agents_chain_ignores_cwd_outside_workspace(tmp_path: Path, monkeypatch) -> None:
    _codex_home(tmp_path, monkeypatch)
    ws = _git_workspace(tmp_path)
    (ws / "AGENTS.md").write_text("root rule", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "AGENTS.md").write_text("outside rule", encoding="utf-8")

    chain = load_agents_chain(str(ws), cwd=str(outside))

    assert [content for _, content in chain] == ["root rule"]


def test_load_agents_chain_fallback_and_max_bytes(tmp_path: Path, monkeypatch) -> None:
    _codex_home(tmp_path, monkeypatch)
    ws = _git_workspace(tmp_path)
    (ws / "GUIDE.md").write_text("fallback content", encoding="utf-8")

    chain = load_agents_chain(
        str(ws),
        fallback_filenames=["GUIDE.md"],
        max_bytes=8,
    )

    assert [content for _, content in chain] == ["fallback"]


def test_malformed_toml_is_ignored(tmp_path: Path, monkeypatch) -> None:
    home = _codex_home(tmp_path, monkeypatch)
    (home / "config.toml").write_text("not = [valid toml", encoding="utf-8")
    ws = _git_workspace(tmp_path)
    (ws / ".codex").mkdir()
    (ws / ".codex" / "config.toml").write_bytes(b"\xff\xfe\x00bad")

    assert load_user_config() == {}
    assert load_project_config(str(ws)) == {}
    assert load_project_config("") == {}


def test_build_codex_context_merges_config_and_labels_sources(
    tmp_path: Path, monkeypatch
) -> None:
    home = _codex_home(tmp_path, monkeypatch)
    (home / "config.toml").write_text(
        'project_doc_max_bytes = 7\n'
        'developer_instructions = "global developer"\n'
        '[agents.reviewer]\n'
        'description = "legacy dead entry"\n'
        '[skills.config]\n'
        'enabled = true\n',
        encoding="utf-8",
    )
    ws = _git_workspace(tmp_path)
    (ws / ".codex").mkdir()
    (ws / ".codex" / "config.toml").write_text(
        'model_instructions_file = "model.md"\n'
        '[mcp_servers.demo]\n'
        'command = "npx"\n',
        encoding="utf-8",
    )
    (ws / ".codex" / "model.md").write_text("model instruction", encoding="utf-8")

    ctx = build_codex_context(str(ws))

    # Project overrides the shared developer_instructions key and owns the
    # model_instructions_file relative to the project config directory.
    assert ctx.instructions == [
        (str(ws / ".codex" / "config.toml"), "global developer"),
        (str(ws / ".codex" / "model.md"), "model i"),
    ]
    assert ctx.max_bytes == 7
    assert ctx.mcp_servers == {"demo": {"command": "npx"}}
    assert ctx.source_paths == [str(home / "config.toml"), str(ws / ".codex" / "config.toml")]
    assert not hasattr(ctx, "agents")
    assert not hasattr(ctx, "skill_configs")


def test_build_codex_context_attributes_global_developer_instructions(
    tmp_path: Path, monkeypatch
) -> None:
    home = _codex_home(tmp_path, monkeypatch)
    user_cfg = home / "config.toml"
    user_cfg.write_text('developer_instructions = "from user config"\n', encoding="utf-8")
    ws = _git_workspace(tmp_path)

    ctx = build_codex_context(str(ws))

    assert ctx.instructions == [(str(user_cfg), "from user config")]


def test_build_codex_context_filters_internal_codex_mcp(tmp_path: Path, monkeypatch) -> None:
    _codex_home(tmp_path, monkeypatch)
    local = tmp_path / "LocalAppData"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    ws = _git_workspace(tmp_path)
    (ws / ".codex").mkdir()
    runtime_cmd = (local / "OpenAI" / "Codex" / "node_repl.exe").as_posix()
    (ws / ".codex" / "config.toml").write_text(
        f'[mcp_servers.runtime]\ncommand = "{runtime_cmd}"\n'
        '[mcp_servers.helper]\ncommand = "C:/tools/node_repl"\n'
        '[mcp_servers.git]\ncommand = "uvx"\n'
        'args = ["mcp-server-git"]\n',
        encoding="utf-8",
    )

    ctx = build_codex_context(str(ws))

    assert list(ctx.mcp_servers) == ["git"]
    assert ctx.mcp_servers["git"] == {"command": "uvx", "args": ["mcp-server-git"]}


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        (None, {}),
        ("never", {"__default__": "allow"}),
        ("on-request", {"__default__": "ask"}),
        ("UNTRUSTED", {"__default__": "deny"}),
        ("unknown-policy", {}),
        ({"granular": {"sandbox_approval": True, "rules": False}}, {"sandbox": "allow", "rules": "deny", "__default__": "ask"}),
        (
            {"granular": {
                "sandbox_approval": True, "rules": True, "mcp_elicitations": True,
                "request_permissions": True, "skill_approval": True,
            }},
            {"sandbox": "allow", "rules": "allow", "mcp": "allow", "request_permissions": "allow", "skill": "allow", "__default__": "allow"},
        ),
        (
            {"granular": {
                "sandbox_approval": False, "rules": False, "mcp_elicitations": False,
                "request_permissions": False, "skill_approval": False,
            }},
            {"sandbox": "deny", "rules": "deny", "mcp": "deny", "request_permissions": "deny", "skill": "deny", "__default__": "deny"},
        ),
        ({"granular": {"sandbox_approval": "yes"}}, {"__default__": "ask"}),
        ({"other": True}, {}),
    ],
)
def test_approval_policy_mapping(policy, expected) -> None:
    assert approval_policy_to_permission_settings(policy) == expected


def test_merge_mcp_servers_existing_entries_win_and_non_dicts_skipped() -> None:
    existing = [{"name": "a", "command": "keep"}, {"name": "b", "command": "mine"}]
    codex = {"a": {"command": "override"}, "c": {"command": "new"}, "bad": "ignored"}

    merged = merge_mcp_servers(existing, codex)

    assert merged == [
        {"name": "a", "command": "keep"},
        {"name": "b", "command": "mine"},
        {"name": "c", "command": "new"},
    ]
    assert merged is not existing


def test_apply_codex_config_updates_permissions_and_mcp(tmp_path: Path, monkeypatch) -> None:
    _codex_home(tmp_path, monkeypatch)
    ws = _git_workspace(tmp_path)
    (ws / ".codex").mkdir()
    (ws / ".codex" / "config.toml").write_text(
        'approval_policy = "untrusted"\n'
        '[mcp_servers.demo]\n'
        'command = "npx"\n',
        encoding="utf-8",
    )
    invalidated = {"count": 0}
    safety = SimpleNamespace(
        invalidate_policy_cache=lambda: invalidated.__setitem__("count", invalidated["count"] + 1)
    )
    agent = SimpleNamespace(
        config=SimpleNamespace(permission_settings={"__default__": "allow"}, mcp_servers=[{"name": "demo", "command": "keep"}]),
        safety=safety,
    )

    apply_codex_config(agent, str(ws))

    assert agent.config.permission_settings["__default__"] == "deny"
    assert agent.config.mcp_servers == [{"name": "demo", "command": "keep"}]
    assert invalidated["count"] == 1


def test_apply_codex_config_ignores_missing_workspace(tmp_path: Path, monkeypatch) -> None:
    _codex_home(tmp_path, monkeypatch)
    agent = SimpleNamespace(
        config=SimpleNamespace(permission_settings={}, mcp_servers=[]),
        safety=None,
    )

    apply_codex_config(agent, str(tmp_path / "missing"))
    apply_codex_config(agent, "")

    assert agent.config.permission_settings == {}
    assert agent.config.mcp_servers == []
    assert codex_compat.__all__
