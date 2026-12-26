"""Flagship sandbox / ProcessTransport / plugin install dedup tests (SPEC 2.D)."""

from __future__ import annotations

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


def test_process_transport_fail_closed_when_native_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *a, **k: None)
    bare_calls: list = []
    monkeypatch.setattr(
        transport_mod, "create_popen", lambda *a, **k: bare_calls.append((a, k)) or SimpleNamespace()
    )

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


def test_process_transport_fail_closed_when_native_reports_unconfined(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class _UnconfinedProc:
        def __init__(self) -> None:
            self.isolation = "none"
            self.killed = False

        def kill(self) -> None:
            self.killed = True

    proc = _UnconfinedProc()
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *a, **k: proc)
    bare_calls: list = []
    monkeypatch.setattr(
        transport_mod, "create_popen", lambda *a, **k: bare_calls.append((a, k)) or SimpleNamespace()
    )
    t = ProcessTransport("mod:create_plugin", tmp_path, plugin_name="demo", require_isolation=True)
    with pytest.raises(PluginIsolationError):
        t._ensure_process()
    assert proc.killed is True, "unconfined native child must be killed before refusal"
    assert bare_calls == []


def test_process_transport_explicit_allow_unisolated_opt_in(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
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
            [sys.prefix, str(workdir)],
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
    monkeypatch.setattr("encre.paths._INJECTED_ROOT", root)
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
    _target, plugin_name, _ver, _digest = pkg_mod.install_uploaded_package(
        b64, "ea_plugin_demo-1.2.3-py3-none-any.whl"
    )
    assert plugin_name == "demo"

    expected_dir = root / "ea-plugin-demo"
    assert expected_dir.is_dir()
    assert not stale_alt.exists(), "stale conflicting unpacked dir was not deduplicated"

    # Reinstalling / replacing an existing target is also clean (no .old leftovers).
    b64_again = base64.b64encode(wheel_bytes).decode("ascii")
    result2 = pkg_mod.install_uploaded_package(b64_again, "ea_plugin_demo-1.2.3-py3-none-any.whl")
    assert result2[1] == "demo"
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


def test_market_nonfrozen_pip_install_removes_unpacked_copy(
    isolated_data_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import encre_agent.market_catalog as mc

    root = pkg_mod.plugins_root()
    stale_dir = root / "ea-plugin-demo"
    stale_dir.mkdir(parents=True)
    (stale_dir / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.9.0"\n', encoding="utf-8"
    )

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
    (stale / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.9.0"\n', encoding="utf-8"
    )

    monkeypatch.setattr(
        mc,
        "_http_get_json",
        lambda *a, **k: {
            "urls": [{
                "filename": "ea_plugin_demo-1.2.3-py3-none-any.whl",
                "digests": {"sha256": digest},
                "url": "https://files.pythonhosted.org/packages/x.whl",
            }]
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
