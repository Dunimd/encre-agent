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

"""Core sandbox / ProcessTransport / plugin install dedup tests (SPEC 2.D)."""


import base64
import hashlib
import inspect
import io
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from encre.plugins import packaging as pkg_mod
from encre.plugins import transport as transport_mod
from encre.plugins.transport import (
    LocalTransport,
    PluginIsolationError,
    ProcessTransport,
    create_transport,
)


def _minimal_plugin_module_source(name: str = "demo") -> str:
    return (
        "from encre.pluginapi import EncrePlugin, PluginManifest\n"
        f"class DemoPlugin(EncrePlugin):\n"
        f"    manifest = PluginManifest(name={name!r}, version='1.0.0')\n"
        "def create_plugin():\n"
        "    return DemoPlugin()\n"
    )


def _build_wheel_bytes(
    *,
    dist_name: str = "ea-plugin-demo",
    ep_key: str = "demo",
    version: str = "1.0.0",
    module: str = "ea_plugin_demo",
) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{module}/__init__.py", "")
        zf.writestr(f"{module}/plugin.py", _minimal_plugin_module_source(ep_key))
        zf.writestr(
            "ea_plugin_demo-1.0.0.dist-info/METADATA",
            f"Metadata-Version: 2.1\nName: {dist_name}\nVersion: {version}\n",
        )
        zf.writestr(
            "ea_plugin_demo-1.0.0.dist-info/entry_points.txt",
            f"[ea.plugins]\n{ep_key} = {module}.plugin:create_plugin\n",
        )
        zf.writestr(
            "ea_plugin_demo-1.0.0.dist-info/RECORD",
            "",
        )
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. ProcessTransport default fail-closed
# ---------------------------------------------------------------------------


def test_process_transport_default_signature_and_no_cooldown_state() -> None:
    sig = inspect.signature(ProcessTransport.__init__)
    assert sig.parameters["require_isolation"].default is True
    assert sig.parameters["allow_unisolated"].default is False

    src = inspect.getsource(transport_mod)
    assert "_native_spawn_unavailable" not in src
    assert "_native_spawn_allowed" not in src


def test_create_transport_defaults_to_isolated_process(tmp_path: Path) -> None:
    class _Manifest:
        name = "demo"
        transport = "process"
        resources_payload = staticmethod(lambda: "{}")
        factory = "ea_plugin_demo.plugin:create_plugin"
        pkg_dir = str(tmp_path)

    class _Plugin:
        manifest = _Manifest()

    t = create_transport(_Manifest(), plugin=_Plugin(), pkg_dir=tmp_path, mode="process")
    assert isinstance(t, ProcessTransport)
    assert t._require_isolation is True
    assert t._allow_unisolated is False


def test_process_transport_fail_closed_when_native_unavailable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *a, **k: None)
    bare_calls: list = []
    monkeypatch.setattr(transport_mod, "create_popen", lambda *a, **k: bare_calls.append((a, k)) or SimpleNamespace())

    # Default constructor -> require_isolation=True, allow_unisolated=False.
    t = ProcessTransport("ea_plugin_demo.plugin:create_plugin", tmp_path, plugin_name="demo")
    with pytest.raises(PluginIsolationError):
        t._ensure_process()
    assert bare_calls == []
    assert t._proc is None

    with pytest.raises(RuntimeError):
        t.activate()
    assert bare_calls == []

    res = t.execute_tool("demo_tool", {})
    assert res.ok is False
    assert bare_calls == []
    t.deactivate()


def test_process_transport_fail_closed_when_native_reports_unconfined(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class _UnconfinedProc:
        def __init__(self) -> None:
            self.isolation = "none"
            self.killed = False

        def kill(self) -> None:
            self.killed = True

    proc = _UnconfinedProc()
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *a, **k: proc)
    # Non-ASCII temp paths (e.g. a non-ASCII Windows user profile) legitimately
    # skip the native path before spawning; this test exercises the native
    # branch itself, so pin the path precondition independently of the host.
    monkeypatch.setattr(transport_mod, "_IS_WINDOWS", False)
    bare_calls: list = []
    monkeypatch.setattr(transport_mod, "create_popen", lambda *a, **k: bare_calls.append((a, k)) or SimpleNamespace())
    t = ProcessTransport("mod:create_plugin", tmp_path, plugin_name="demo", require_isolation=True)
    with pytest.raises(PluginIsolationError):
        t._ensure_process()
    assert proc.killed is True, "unconfined native child must be killed before refusal"
    assert bare_calls == []


def test_process_transport_explicit_allow_unisolated_opt_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *a, **k: None)
    fake_proc = SimpleNamespace(killed=False, pid=12345, poll=lambda: None)
    bare_calls: list = []

    def _fake_popen(*args, **kwargs):
        bare_calls.append(kwargs)
        return fake_proc

    monkeypatch.setattr(transport_mod, "create_popen", _fake_popen)
    t = ProcessTransport(
        "mod:create_plugin",
        tmp_path,
        plugin_name="demo",
        require_isolation=False,
        allow_unisolated=True,
    )
    assert t._ensure_process() is True
    assert t._proc is fake_proc
    assert len(bare_calls) == 1
    assert t._isolation_level == "none"


# ---------------------------------------------------------------------------
# 2. Real OS AppContainer probe on this machine (fail-closed for real transport)
# ---------------------------------------------------------------------------


@pytest.mark.timeout(120)
def test_real_spawn_confined_python_print_ok(tmp_path: Path) -> None:
    from encre import native_api as native

    if not native.appcontainer_available():
        pytest.skip("AppContainer not available on this host")

    # Use a workspace outside C:\Users\... so unelevated DACL grants can succeed.
    drive_root = Path.cwd().anchor or "D:\\"
    workdir = Path(os.path.join(drive_root, f"encre_sandbox_test_{os.getpid()}_{int(time.time() * 1000)}"))
    workdir.mkdir(parents=True, exist_ok=True)
    session = None
    try:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
            "TEMP": str(workdir),
            "TMP": str(workdir),
        }
        session, level = native.SandboxSession.spawn_confined(
            [sys.executable, "-c", "print('ok')"],
            str(workdir),
            env,
            None,
            # A venv interpreter must also read its base installation.
            list(dict.fromkeys([sys.prefix, sys.base_prefix, str(workdir)])),
            [str(workdir)],
        )
        assert level and level != "none"
        out = b""
        deadline = time.time() + 25
        while time.time() < deadline:
            chunk = session.drain_stdout(65536, 200)
            if chunk:
                out += chunk
            if not session.is_running():
                out += session.drain_stdout(65536, 100)
                break
        code = session.wait(10000)
        if code in (103, -1073741515):
            # AppContainer itself works (system binaries run fine), but an
            # unelevated user cannot add an AppContainer ACE to an interpreter
            # installed under an admin-owned directory (e.g. C:\Python314):
            # the child then dies before entering Python.  Host limitation,
            # not a transport defect.
            pytest.skip(
                f"confined Python cannot start on this host (exit {code}): interpreter install-dir ACL is not grantable by this user"
            )
        assert code == 0, f"confined child exit code {code}, stdout={out!r}"
        assert b"ok" in out
    finally:
        if session is not None:
            try:
                if session.is_running():
                    session.terminate()
            except Exception:
                pass
        import shutil

        shutil.rmtree(workdir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 3. Wheel / market install dedup and canonical identity
# ---------------------------------------------------------------------------


@pytest.fixture
def isolated_data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "data_root"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", root)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(root))
    return root


def test_wheel_upload_dedups_disk_layout_and_uses_canonical_name(isolated_data_root: Path) -> None:
    from encre.plugins.ea_scan import iter_ea_packages

    root = pkg_mod.plugins_root()
    # Simulate stale layouts from older install routes:
    stale_alt = root / "demo"
    stale_alt.mkdir(parents=True)
    (stale_alt / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")

    wheel_bytes = _build_wheel_bytes(dist_name="ea-plugin-demo", ep_key="demo", version="1.2.3")
    b64 = base64.b64encode(wheel_bytes).decode("ascii")
    from encre.plugins.registry import PluginRegistry

    class _StubRegistry(PluginRegistry):
        def confirm_activation(self, name: str, host: dict | None = None) -> bool:
            return True

    registry = _StubRegistry()
    result = pkg_mod.install_uploaded_package(registry, b64, "ea_plugin_demo-1.2.3-py3-none-any.whl")
    assert result.ok, result.reason
    assert result.plugin_name == "demo"

    expected_dir = root / "ea-plugin-demo"
    assert expected_dir.is_dir()
    assert not stale_alt.exists(), "stale conflicting unpacked dir was not deduplicated"

    # Reinstalling / replacing an existing target is also clean (no .old leftovers).
    b64_again = base64.b64encode(wheel_bytes).decode("ascii")
    result2 = pkg_mod.install_uploaded_package(registry, b64_again, "ea_plugin_demo-1.2.3-py3-none-any.whl")
    assert result2.ok, result2.reason
    assert result2.plugin_name == "demo"
    assert not (root / "ea-plugin-demo.old").exists()

    import tomllib

    data = tomllib.loads((expected_dir / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "demo"
    ep_table = data["project"]["entry-points"]["ea.plugins"]
    assert list(ep_table) == ["demo"]
    assert ep_table["demo"] == "ea_plugin_demo.plugin:create_plugin"

    matches = [pkg for pkg in iter_ea_packages() if pkg.name == "demo"]
    assert len(matches) == 1
    assert Path(matches[0].pkg_dir).resolve() == expected_dir.resolve()
    assert matches[0].tier == "user"


def test_market_nonfrozen_pip_install_removes_unpacked_copy(isolated_data_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import encre_agent.market_catalog as mc

    root = pkg_mod.plugins_root()
    stale_dir = root / "ea-plugin-demo"
    stale_dir.mkdir(parents=True)
    (stale_dir / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0.9.0"\n', encoding="utf-8")

    wheel_bytes = _build_wheel_bytes(dist_name="ea-plugin-demo", ep_key="demo", version="1.2.3")
    digest = hashlib.sha256(wheel_bytes).hexdigest()
    entry = {
        "name": "demo",
        "pypi_package": "ea-plugin-demo",
        "version": "1.2.3",
        "artifacts": {"ea_plugin_demo-1.2.3-py3-none-any.whl": {"sha256": digest}},
    }

    monkeypatch.setattr(sys, "frozen", False, raising=False)

    def _fake_run(cmd, **kwargs):
        if "download" in cmd:
            target = Path(cmd[cmd.index("-d") + 1]) / "ea_plugin_demo-1.2.3-py3-none-any.whl"
            target.write_bytes(wheel_bytes)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(mc.subprocess, "run", _fake_run)
    mc.install_from_index(entry)
    assert not stale_dir.exists(), "pip install left stale unpacked directory alongside site-packages"


def test_market_frozen_unpack_dedups_old_layout(isolated_data_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import encre_agent.market_catalog as mc

    wheel_bytes = _build_wheel_bytes(dist_name="ea-plugin-demo", ep_key="demo", version="1.2.3")
    digest = hashlib.sha256(wheel_bytes).hexdigest()
    entry = {
        "name": "demo",
        "pypi_package": "ea-plugin-demo",
        "version": "1.2.3",
        "engines": {"encre": "0.5.0"},
        "provides_tools": ["demo_tool"],
        "artifacts": {"ea_plugin_demo-1.2.3-py3-none-any.whl": {"sha256": digest}},
    }
    root = isolated_data_root / "plugins"
    stale = root / "ea_plugin_demo_stale"
    stale.mkdir(parents=True)
    (stale / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0.9.0"\n', encoding="utf-8")

    monkeypatch.setattr(
        mc,
        "_http_get_json",
        lambda *a, **k: {
            "urls": [
                {
                    "filename": "ea_plugin_demo-1.2.3-py3-none-any.whl",
                    "digests": {"sha256": digest},
                    "url": "https://files.pythonhosted.org/packages/x.whl",
                }
            ]
        },
    )
    monkeypatch.setattr(mc, "_http_get_bytes", lambda *a, **k: wheel_bytes)
    mc._unpack_install_from_index(entry)

    dest = root / "ea-plugin-demo"
    assert dest.is_dir()
    assert not stale.exists()
    assert not list(root.glob(".*staging*"))


# ---------------------------------------------------------------------------
# 4. LocalTransport guard scope + coroutine support
# ---------------------------------------------------------------------------


class _LocalToolPlugin:
    def __init__(self, manifest: SimpleNamespace, tools: list) -> None:
        self.manifest = manifest
        self._tools = tools

    def get_tools(self):
        return self._tools


def test_local_transport_runs_inside_guard_policy(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "pkg"
    plugin_dir.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    class _FsProbeTool:
        name = "fs_probe"
        description = "probe"
        input_schema = {}

        def execute(self, target: str, content: str):
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(content)
            return "written"

    manifest = SimpleNamespace(
        name="local-guard-probe",
        pkg_dir=str(plugin_dir),
        permissions=[],
        resources={},
    )
    lt = LocalTransport(_LocalToolPlugin(manifest, [_FsProbeTool()]))
    assert lt.activate()

    inside = plugin_dir / "inside.txt"
    r_ok = lt.execute_tool("fs_probe", {"target": str(inside), "content": "ok"})
    assert r_ok.ok is True, r_ok.error
    assert inside.read_text(encoding="utf-8") == "ok"

    outside = outside_dir / "escape.txt"
    r_bad = lt.execute_tool("fs_probe", {"target": str(outside), "content": "no"})
    assert r_bad.ok is False
    assert not outside.exists()


def test_local_transport_awaits_async_tools(tmp_path: Path) -> None:
    import asyncio

    class _AsyncTool:
        name = "async_echo"

        async def execute(self, value: int):
            await asyncio.sleep(0.005)
            return value * 2

    manifest = SimpleNamespace(name="async-plugin", pkg_dir=str(tmp_path), permissions=[], resources={})
    lt = LocalTransport(_LocalToolPlugin(manifest, [_AsyncTool()]))
    lt.activate()

    r1 = lt.execute_tool("async_echo", {"value": 21})
    assert r1.ok is True and r1.data == 42

    async def _caller():
        return await lt.execute_tool("async_echo", {"value": 10})

    r2 = asyncio.run(_caller())
    assert r2.ok is True and r2.data == 20


def test_resource_options_drive_manifest_and_guard_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Disabling a plugin resource switch removes it from the canonical
    effective manifest and from the live Python guard policy."""
    from encre.plugins._transport_core import guard_policy_kwargs_for
    from encre.plugins.options import (
        manifest_with_resource_options,
        set_option_enabled,
    )

    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", None)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    manifest = SimpleNamespace(
        name="switch-demo",
        pkg_dir=str(tmp_path / "pkg"),
        permissions=["network:permission.example"],
        resources={
            "network": ["declared.example"],
            "process_spawn": ["gh"],
            "environment": ["GITHUB_TOKEN"],
        },
    )
    assert manifest_with_resource_options(manifest) is manifest

    # Idempotent write reports no change; a real flip reports True.
    assert set_option_enabled("switch-demo", "resource", "network", False) is True
    assert set_option_enabled("switch-demo", "resource", "network", False) is False
    assert set_option_enabled("switch-demo", "resource", "process_spawn", False) is True

    effective = manifest_with_resource_options(manifest)
    assert effective is not manifest
    assert effective.resources == {"environment": ["GITHUB_TOKEN"]}
    assert manifest.resources["network"] == ["declared.example"]

    kwargs = guard_policy_kwargs_for(manifest, "switch-demo")
    assert "declared.example" not in kwargs["network_patterns"]
    assert "permission.example" not in kwargs["network_patterns"]
    assert kwargs["allowed_commands"] == ()


def test_cli_grants_require_process_spawn_and_apply_manifest_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.plugins.cli_grants import resolve_cli_grants

    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", None)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))

    governed = SimpleNamespace(
        name="gh-plugin",
        tier="system-default",
        requires_bins=["gh"],
        env={"GH_PROMPT_DISABLED": "1"},
        resources={"process_spawn": ["gh"], "network": ["api.github.com"]},
    )
    undeclared = SimpleNamespace(
        name="legacy-plugin",
        tier="system-default",
        requires_bins=["legacy-cli"],
        env={"LEGACY_MODE": "1"},
        resources={"network": ["example.com"]},
    )
    user = SimpleNamespace(
        name="user-plugin",
        tier="user",
        requires_bins=["user-cli"],
        env={"LD_PRELOAD": "evil.so"},
        resources={"process_spawn": ["user-cli"]},
    )

    class _Registry:
        def __init__(self, manifests):
            self._manifests = manifests

        def list_all(self):
            return list(self._manifests)

        def is_plugin_disabled(self, name):
            return False

    manifests = [governed, undeclared, user]
    monkeypatch.setattr(
        "encre.plugins.registry.get_shared_plugin_registry",
        lambda: _Registry(manifests),
    )

    decision = resolve_cli_grants("gh pr list")
    assert decision is not None and decision.allowed is True
    assert decision.grants["process_spawn"] == ["gh"]
    assert decision.env == {"GH_PROMPT_DISABLED": "1"}

    undeclared_decision = resolve_cli_grants("legacy-cli run")
    assert undeclared_decision is not None and undeclared_decision.allowed is False
    assert undeclared_decision.grants == {}
    assert "does not declare" in undeclared_decision.reason

    user_decision = resolve_cli_grants("user-cli run")
    assert user_decision is not None and user_decision.allowed is True
    assert user_decision.env == {}

    from encre.plugins.options import set_option_enabled

    set_option_enabled("gh-plugin", "resource", "process_spawn", False)
    denied = resolve_cli_grants("gh pr list")
    assert denied is not None and denied.allowed is False
    assert "disabled" in denied.reason


def test_terminal_manager_passes_manifest_env_and_keys_sessions_by_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from encre.capabilities.process import terminal_manager as tm

    captured: dict = {}

    class _FakeProc:
        isolation = "appcontainer"
        capabilities: dict = {}

    async def _fake_spawn(argv, cwd=None, workspace=None, grants=None, env=None, posture=None):
        captured.update(argv=argv, cwd=cwd, workspace=workspace, grants=grants, env=env, posture=posture)
        return _FakeProc()

    monkeypatch.setattr(tm, "spawn_confined_shell", _fake_spawn)
    manager = tm.TerminalSessionManager()
    env = {"GH_PROMPT_DISABLED": "1"}
    grants = {"process_spawn": ["gh"]}
    record = asyncio.run(manager._spawn("auto", str(tmp_path), str(tmp_path), grants, env))
    assert captured["env"] == env
    assert captured["grants"] == grants
    assert record.isolation == "appcontainer"

    with_env = manager._session_key("auto", str(tmp_path), grants, env)
    without_env = manager._session_key("auto", str(tmp_path), grants, None)
    assert with_env != without_env


def test_bin_status_uses_custom_probe_and_general_bootstrap_runs_without_bins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import encre.plugins.bootstrap as bootstrap

    monkeypatch.setattr("encre_agent.paths._INJECTED_ROOT", None)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
    bootstrap.clear_bin_status_cache()

    pkg = tmp_path / "pkg"
    (pkg / "bin").mkdir(parents=True)
    fake_bin = pkg / "bin" / ("fakecli.exe" if os.name == "nt" else "fakecli")
    fake_bin.write_text("", encoding="utf-8")
    manifest = SimpleNamespace(
        name="fake-plugin",
        tier="system-default",
        pkg_dir=str(pkg),
        env={},
        requires_bins=["fakecli", "missing-cli"],
        binaries=[],
        bootstrap=[{"when": "always", "command": [sys.executable, "-c", "print('setup-ok')"]}],
        bin_probes={
            "fakecli": {
                "command": [sys.executable, "-c", "print('fakecli version=9.8.7')"],
                "pattern": r"version=(\d+\.\d+\.\d+)",
            }
        },
    )
    status = bootstrap.bin_status_map(manifest)
    assert status["fakecli"] == {"installed": True, "version": "9.8.7"}
    assert status["missing-cli"] == {"installed": False, "version": ""}

    setup_manifest = SimpleNamespace(
        name="env-setup-plugin",
        tier="system-default",
        pkg_dir="",
        env={},
        requires_bins=[],
        binaries=[],
        bootstrap=[{"when": "always", "command": [sys.executable, "-c", "print('setup-ok')"]}],
    )
    report = bootstrap.ensure_plugin_requirements(setup_manifest)
    assert report.ok is True
    assert any("-c" in " ".join(cmd) for cmd in report.ran)

    untrusted = SimpleNamespace(**{**setup_manifest.__dict__, "tier": "user"})
    untrusted_report = bootstrap.ensure_plugin_requirements(untrusted)
    assert untrusted_report.ran == []
