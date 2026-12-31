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

import asyncio
from types import SimpleNamespace

import pytest

from encre.plugins import cli_readiness
from encre.plugins.cli_readiness import (
    CliReadiness,
    ensure_cli_ready,
    manifest_for_plugin,
    manifest_for_skill,
    read_cli_readiness,
)


def _manifest(**overrides):
    data = {
        "name": "ea-tool-demo",
        "display_name": "Demo",
        "requires_bins": ["demo"],
        "auth": {"kind": "cli", "status": {"command": ["demo", "status"]}},
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_readiness_missing_bin_then_login(monkeypatch):
    manifest = _manifest()
    monkeypatch.setattr(cli_readiness, "bin_status_map", lambda m: {"demo": {"installed": False}})
    state = read_cli_readiness(manifest)
    assert state.stage == "install"
    assert state.missing_bins == ["demo"]
    assert not state.ready

    monkeypatch.setattr(cli_readiness, "bin_status_map", lambda m: {"demo": {"installed": True}})
    monkeypatch.setattr(
        cli_readiness,
        "auth_status",
        lambda m, refresh=False: {"authenticated": False, "configured": False, "error": "no login"},
    )
    state = read_cli_readiness(manifest)
    assert state.stage == "login"
    assert state.auth_declared
    assert not state.ready

    monkeypatch.setattr(
        cli_readiness,
        "auth_status",
        lambda m, refresh=False: {"authenticated": True, "configured": True},
    )
    state = read_cli_readiness(manifest)
    assert state.ready
    assert state.stage == ""


def test_ensure_installs_then_prompts_login_and_resumes(monkeypatch):
    manifest = _manifest()
    calls = {"install": 0, "notify": 0}
    states = iter(
        [
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", missing_bins=["demo"], stage="install", ready=False),
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", stage="login", ready=False),
            CliReadiness(plugin="ea-tool-demo", display_name="Demo", ready=True),
        ]
    )

    def fake_read(m, *, refresh=False):
        return next(states)

    def fake_install(m):
        calls["install"] += 1
        return SimpleNamespace(errors=[])

    async def fake_notify(m, state):
        calls["notify"] += 1
        return True

    monkeypatch.setattr(cli_readiness, "read_cli_readiness", fake_read)
    monkeypatch.setattr(cli_readiness, "ensure_plugin_requirements", fake_install)
    monkeypatch.setattr(cli_readiness, "clear_bin_status_cache", lambda: None)
    monkeypatch.setattr(cli_readiness, "notify_auth_required", fake_notify)

    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=1.0, poll_interval=0.01))
    assert result.ready
    assert calls == {"install": 1, "notify": 1}


def test_ensure_reports_install_failure_to_agent(monkeypatch):
    manifest = _manifest()
    missing = CliReadiness(
        plugin="ea-tool-demo",
        display_name="Demo",
        missing_bins=["demo"],
        stage="install",
        ready=False,
    )
    monkeypatch.setattr(cli_readiness, "read_cli_readiness", lambda m, *, refresh=False: missing)
    monkeypatch.setattr(
        cli_readiness,
        "ensure_plugin_requirements",
        lambda m: SimpleNamespace(errors=["winget unavailable"]),
    )
    monkeypatch.setattr(cli_readiness, "clear_bin_status_cache", lambda: None)

    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=0.01))
    assert not result.ready
    assert result.stage == "install"
    assert result.install_errors == ["winget unavailable"]
    assert "automatic install failed" in result.message


def test_ensure_login_timeout_returns_not_ready(monkeypatch):
    manifest = _manifest()
    login = CliReadiness(plugin="ea-tool-demo", display_name="Demo", stage="login", ready=False)
    monkeypatch.setattr(cli_readiness, "read_cli_readiness", lambda m, *, refresh=False: login)

    async def noop_notify(m, state):
        return True

    monkeypatch.setattr(cli_readiness, "notify_auth_required", noop_notify)
    result = asyncio.run(ensure_cli_ready(manifest, login_timeout=0.05, poll_interval=0.01))
    assert not result.ready
    assert result.stage == "login"
    assert "login not completed" in result.message


def test_manifest_resolvers_use_explicit_registry():
    manifest = SimpleNamespace(name="ea-tool-demo", provides_skills=["Demo_Skill"])
    registry = SimpleNamespace(list_all=lambda: [manifest])
    assert manifest_for_skill("demo-skill", registry=registry) is manifest
    assert manifest_for_plugin("ea-tool-demo", registry=registry) is manifest
    assert manifest_for_skill("missing", registry=registry) is None
