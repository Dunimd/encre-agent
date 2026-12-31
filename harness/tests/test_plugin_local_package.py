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

"""A scaffolded package copied into the user plugin directory must load.

This covers the no-shell install path documented by the plugin-development
skill: ``plugin_api(template)`` -> write files -> copy the package under
``<data_root>/plugins`` -> ``manage(plugin_restart)``.  Discovery previously
only looked for ``plugin.py`` at the package root, so a standard
``pyproject.toml`` + ``<module>/plugin.py`` layout was ignored.
"""


import asyncio
import time
from pathlib import Path

import pytest

from encre.pluginapi import template
from encre.plugins.registry import PluginRegistry
from encre.plugins.types import PluginSource


def _materialize(tmp_path: Path, kind: str) -> tuple[str, Path]:
    package = template("localdemo", kind)
    root = tmp_path / package["dist"]
    for relative, content in package["files"].items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
    return str(package["dist"]), root


def test_packaged_full_plugin_loads_from_directory(tmp_path: Path) -> None:
    name, root = _materialize(tmp_path, "full")
    registry = PluginRegistry()
    registry._load_packaged_plugin(root, PluginSource.USER)
    assert name in registry._plugins
    plugin = registry._plugins[name]
    assert plugin.manifest.pkg_dir == str(root)
    assert plugin.manifest.source is PluginSource.USER


def test_directory_scan_finds_packaged_plugin(tmp_path: Path) -> None:
    name, _root = _materialize(tmp_path, "full")
    registry = PluginRegistry()
    registry._discover_directory(str(tmp_path), PluginSource.USER)
    assert name in registry._plugins


def test_packaged_tool_plugin_loads_from_directory(tmp_path: Path) -> None:
    name, root = _materialize(tmp_path, "tool")
    registry = PluginRegistry()
    registry._load_packaged_plugin(root, PluginSource.USER)
    assert name in registry._plugins
    assert registry._plugins[name].get_tools()


def test_install_local_package_copies_discovers_and_activates(tmp_path: Path, monkeypatch, disk_store) -> None:
    from encre.plugins._packaging_write_part import install_local_package

    name, source = _materialize(tmp_path / "session", "tool")
    plugins_dir = tmp_path / "plugins"
    plugins_dir.mkdir()
    registry = PluginRegistry()

    def _discover() -> int:
        registry._discover_directory(str(plugins_dir), PluginSource.USER)
        return 1

    monkeypatch.setattr(registry, "discover_all", _discover)
    confirmed: list[str] = []
    monkeypatch.setattr(
        registry,
        "confirm_activation",
        lambda name, host=None: confirmed.append(name) or True,
    )
    result = install_local_package(registry, source, root=plugins_dir)
    assert result.ok, result.reason
    assert result.plugin_name == name
    assert (plugins_dir / name / "pyproject.toml").is_file()
    assert registry.get_manifest(name) is not None
    assert confirmed == [name]


def test_install_local_package_rejects_invalid_source(tmp_path: Path) -> None:
    from encre.plugins._packaging_write_part import install_local_package

    bad = tmp_path / "not-a-package"
    bad.mkdir()
    result = install_local_package(PluginRegistry(), bad, root=tmp_path / "plugins")
    assert not result.ok
    assert "pyproject.toml" in result.reason


def test_manage_local_install_works_under_active_guard(tmp_path: Path, monkeypatch, disk_store) -> None:
    """The agent calls manage(plugin_install) while its sandbox guard is active.

    The host-owned install must run under the host guard boundary (otherwise
    Windows tempfile.mkdtemp retries PermissionError up to TMP_MAX=10,000 and
    the install never completes), while the guard must remain active afterwards.
    """
    from encre.builtin_plugins.manage import tool as manage_mod
    from encre.plugins import _packaging_write_part as pw
    from encre.sandbox import guard

    _name, source = _materialize(tmp_path / "session", "tool")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    plugins_dir = tmp_path / "plugins"
    plugins_dir.mkdir()
    registry = PluginRegistry()
    monkeypatch.setattr(manage_mod, "_plugin_registry", lambda: registry)
    monkeypatch.setattr(manage_mod, "_resolve_local_plugin_path", lambda _loop, _raw: str(source))
    monkeypatch.setattr(pw, "plugins_root", lambda: plugins_dir)
    monkeypatch.setattr(registry, "confirm_activation", lambda name, host=None: True)

    async def _install() -> str:
        with guard.use_policy(writable_roots=[str(workspace)], network_default="deny", allowed_commands=()):
            out = await manage_mod._plugin_install(None, {"path": str(source)})
            assert guard.guard.policy is not None
            return out

    out = asyncio.run(_install())
    assert '"status": "installed"' in out
    assert any(plugins_dir.iterdir())


def test_temp_paths_fail_fast_and_respect_plugin_timeout(tmp_path: Path, monkeypatch, disk_store) -> None:
    from encre.capabilities import fs_dir
    from encre.plugins.guard import plugin_operation_timeout, run_plugin_operation

    attempts: list[str] = []

    def _denied(path: str, mode: int = 0o777) -> None:
        attempts.append(path)
        raise PermissionError("denied")

    monkeypatch.setattr(fs_dir.os, "mkdir", _denied)
    with pytest.raises(PermissionError):
        fs_dir.temp_dir(prefix="slow.", directory=str(tmp_path))
    assert len(attempts) <= 1

    handle = fs_dir.temp_file(prefix="ok.", directory=str(tmp_path), mode="w", encoding="utf-8")
    handle.write("ok")
    handle.close()
    assert Path(handle.name).read_text(encoding="utf-8") == "ok"

    monkeypatch.setenv("ENCRE_PLUGIN_OP_TIMEOUT", "0.05")
    assert plugin_operation_timeout() == 0.05
    with pytest.raises(TimeoutError, match="slow operation timed out"):
        asyncio.run(run_plugin_operation("slow operation", time.sleep, 0.2))
    monkeypatch.setenv("ENCRE_PLUGIN_OP_TIMEOUT", "2.5")
    assert plugin_operation_timeout() == 2.5
    monkeypatch.setenv("ENCRE_PLUGIN_OP_TIMEOUT", "0")
    assert plugin_operation_timeout() == 180.0


def test_manage_schema_documents_local_plugin_install_path() -> None:
    from encre.builtin_plugins.manage.tool import manage_tool

    props = manage_tool.input_schema["properties"]
    assert "path" in props
    assert "plugin_install(path=" in manage_tool.description
