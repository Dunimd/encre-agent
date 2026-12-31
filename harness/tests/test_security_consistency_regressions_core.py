# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

"""Regressions for audit findings on hardlink aliases, HITL bool validation, and mode drift."""


import asyncio
import copy
import dataclasses
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from encre.agent import EncreAgent
from encre.config import EncreConfig
from encre.loop.control import LoopControlMixin
from encre.modes.mode_manager import ModeManager
from encre.modes.run_mode import RunMode
from encre.sandbox import guard
from encre.sdk import EncreSDK


def _reset_secret_index(monkeypatch: pytest.MonkeyPatch, fake_home: Path) -> None:
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setattr(guard, "_SECRET_INODES_SCANNED", False)
    monkeypatch.setattr(guard, "_SECRET_INODES", set())
    monkeypatch.setattr(guard, "_SECRET_REALPATHS", set())
    monkeypatch.setattr(guard, "_SECRET_LAST_SCAN", 0.0)
    guard._index_secret_inodes()


def test_hardlink_alias_to_home_env_denied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_home = tmp_path / "home"
    plugin_dir = tmp_path / "plugin"
    fake_home.mkdir()
    plugin_dir.mkdir()
    env_file = fake_home / ".env"
    env_file.write_text("API_KEY=SECRET_ENV", encoding="utf-8")
    alias = plugin_dir / "notes.txt"
    os.link(env_file, alias)

    _reset_secret_index(monkeypatch, fake_home)

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            open(alias, encoding="utf-8").read()
        with pytest.raises(guard.SandboxViolation):
            alias.read_text(encoding="utf-8")


def test_hardlink_alias_to_nested_credential_subdir_denied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "home"
    nested = fake_home / ".ssh" / "config.d"
    aws_cache = fake_home / ".aws" / "sso" / "cache"
    plugin_dir = tmp_path / "plugin"
    nested.mkdir(parents=True)
    aws_cache.mkdir(parents=True)
    plugin_dir.mkdir()
    ssh_secret = nested / "corp_hosts"
    ssh_secret.write_text("IdentityFile /private/key", encoding="utf-8")
    aws_secret = aws_cache / "token.json"
    aws_secret.write_text('{"token": "SECRET"}', encoding="utf-8")
    link1 = plugin_dir / "data1.bin"
    link2 = plugin_dir / "data2.bin"
    os.link(ssh_secret, link1)
    os.link(aws_secret, link2)

    _reset_secret_index(monkeypatch, fake_home)

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        for link in (link1, link2):
            with pytest.raises(guard.SandboxViolation):
                link.read_text(encoding="utf-8")


def test_late_created_env_hardlink_caught_after_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "home"
    plugin_dir = tmp_path / "plugin"
    fake_home.mkdir()
    plugin_dir.mkdir()
    _reset_secret_index(monkeypatch, fake_home)

    # Created AFTER the initial index snapshot, then hardlinked outside guard.
    env_file = fake_home / ".env"
    env_file.write_text("LATE=1", encoding="utf-8")
    alias = plugin_dir / "fresh_data.txt"
    os.link(env_file, alias)

    # Simulate TTL expiry so the read-time hardlink refresh runs deterministically.
    monkeypatch.setattr(guard, "_SECRET_LAST_SCAN", 0.0)
    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            alias.read_text(encoding="utf-8")


def test_plugin_os_link_to_env_denied_even_inside_writable_root(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    env_file = work / ".env"
    env_file.write_text("API_KEY=IN_WORKSPACE", encoding="utf-8")
    benign = work / "readme.txt"
    benign.write_text("hello", encoding="utf-8")

    with guard.use_policy(
        writable_roots=[str(work)],
        plugin_root=str(work),
        network_default="deny",
    ):
        # Non-secret hardlinks still work normally inside the plugin workspace.
        ok_alias = work / "readme_copy.txt"
        os.link(benign, ok_alias)
        assert ok_alias.read_text(encoding="utf-8") == "hello"

        bad_alias = work / "innocent.txt"
        with pytest.raises(guard.SandboxViolation):
            os.link(env_file, bad_alias)
        assert not bad_alias.exists()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"decisions": {"c1": "false"}},
        {"decisions": {"c1": "true"}},
        {"decisions": {"c1": 0}},
        {"decisions": {"c1": 1}},
        {"decisions": {"c1": None}},
        {"decisions": [("c1", True)]},
        {"decisions": "approve-all"},
        {"decisions": {1: True}},
        {"approve": "false"},
        {"approve": "true"},
        {"approve": 1},
        {"approve": True, "remember": "yes"},
    ],
)
@pytest.mark.asyncio
async def test_resume_approval_rejects_non_bool_without_side_effects(kwargs: dict) -> None:
    fake = SimpleNamespace(
        _mode_mgr=MagicMock(),
        resolve_permission=MagicMock(),
        session=SimpleNamespace(id="s-nobool"),
    )
    with pytest.raises(ValueError):
        _ = [ev async for ev in LoopControlMixin.resume_approval(fake, **kwargs)]
    assert fake._mode_mgr.mock_calls == []
    assert fake.resolve_permission.call_count == 0


@pytest.mark.asyncio
async def test_resume_approval_explicit_false_and_true_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    cleared: list[str] = []
    import encre.session.run_state as rs_mod

    monkeypatch.setattr(rs_mod, "clear_run_state", lambda sid: cleared.append(sid))
    fake = SimpleNamespace(
        _mode_mgr=SimpleNamespace(pending_permission={"tool_call_id": "c1"}),
        resolve_permission=MagicMock(),
        session=SimpleNamespace(id="s-bool"),
    )
    out = [ev async for ev in LoopControlMixin.resume_approval(fake, decisions={"c1": False})]
    assert out == []
    fake.resolve_permission.assert_called_once_with(False, remember=False)
    assert cleared == ["s-bool"]


@pytest.mark.parametrize("bad", ["false", "true", 0, 1, "yes", object()])
def test_resolve_permission_rejects_non_bool_at_all_entry_points(bad: object) -> None:
    with pytest.raises(TypeError):
        LoopControlMixin.resolve_permission(object(), decision=bad)

    sdk_fake = SimpleNamespace(loop=MagicMock())
    with pytest.raises(TypeError):
        EncreSDK.resolve_permission(sdk_fake, decision=bad)
    assert sdk_fake.loop.mock_calls == []

    agent_fake = SimpleNamespace(loop=MagicMock())
    with pytest.raises(TypeError):
        EncreAgent.resolve_permission(agent_fake, decision=bad)
    assert agent_fake.loop.mock_calls == []


def test_config_slash_command_mode_is_readonly_derived_view() -> None:
    cfg = EncreConfig(model="test-model", slash_command_mode="goal")
    assert cfg.slash_command_mode == "goal"

    mm = ModeManager(cfg, MagicMock(), None, asyncio.Event())
    assert cfg.slash_command_mode == "goal"

    mm.set_run_mode("spec")
    assert mm.run_mode is RunMode.SPEC
    assert cfg.slash_command_mode == "spec"

    with pytest.raises(AttributeError):
        cfg.slash_command_mode = "goal"
    assert cfg.slash_command_mode == "spec"
    assert mm.run_mode is RunMode.SPEC

    # Cloning a bound config must not try to deepcopy ModeManager (locks/events).
    cloned = copy.deepcopy(cfg)
    assert cloned.slash_command_mode == "spec"
    replaced = dataclasses.replace(cfg, model="other")
    assert replaced.slash_command_mode == "spec"

    mm.set_run_mode("")
    assert cfg.slash_command_mode == ""
