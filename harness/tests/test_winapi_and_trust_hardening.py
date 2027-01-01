# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0 (the "License").

from __future__ import annotations

"""Round-4 audit regressions: WinAPI copy/create events, HMAC trust secrecy, root floor, P2 fixes."""


import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from encre.capabilities import fs
from encre.kernel import services as kernel_services
from encre.plugins import _transport_core as transport_part
from encre.plugins import _trust_store, audit as audit_mod, sdk_guard
from encre.plugins.registry import PluginRegistry
from encre.plugins.state import plugin_data_dir
from encre.plugins.transport import LocalTransport
from encre.plugins.types import PluginManifest, PluginSource
from encre.sandbox import guard
from encre.storage.file_store import FileStore

_HARNESS_DIR = str(Path(__file__).resolve().parents[1])
_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def r5_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_root = tmp_path / "data_root"
    (data_root / "plugins").mkdir(parents=True)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(data_root))
    monkeypatch.setenv("ENCRE_AUDIT_DIR", str(tmp_path / "audit"))
    monkeypatch.setattr(audit_mod, "_AUDIT_FILE", None)
    monkeypatch.setattr(
        PluginRegistry,
        "_installed_ledger_path",
        lambda self: data_root / "plugins" / "installed.json",
    )
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", None)
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    prev_store = kernel_services.get_store()
    kernel_services.set_store(FileStore(root=data_root))
    try:
        yield data_root
    finally:
        kernel_services.set_store(prev_store)


class _ProbeTool:
    name = "run_probe"
    description = "round-4 probe tool"
    input_schema: dict = {}
    category = "general"
    intents = ["general"]

    def __init__(self, fn):
        self._fn = fn

    def execute(self, **kwargs):
        return self._fn(**kwargs)


class _ProbePlugin:
    def __init__(self, manifest: PluginManifest, fn):
        self.manifest = manifest
        self._tool = _ProbeTool(fn)

    def get_tools(self):
        return [self._tool]


def _make_local_transport(
    name: str,
    fn,
    *,
    pkg_dir: str = "",
    resources: dict | None = None,
) -> LocalTransport:
    manifest = PluginManifest(
        name=name,
        version="0.1.0",
        source=PluginSource.INSTALLED,
        tier="user",
        pkg_dir=pkg_dir,
        resources=resources or {},
    )
    return LocalTransport(_ProbePlugin(manifest, fn))


def _close_winapi_handle(handle) -> str:
    import _winapi

    if isinstance(handle, int) and handle not in (-1, 0):
        _winapi.CloseHandle(handle)
    return "handle-closed"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows _winapi audit surface")
def test_local_transport_blocks_winapi_copy2_copytree_createfile_and_trust_read(
    r5_env: Path, tmp_path: Path
) -> None:
    import _winapi

    pkg_dir = tmp_path / "pkg_self"
    pkg_dir.mkdir()
    own_dir = plugin_data_dir("ea-winapi-self")
    fake_home = tmp_path / "home"
    ssh_dir = fake_home / ".ssh"
    ssh_dir.mkdir(parents=True)
    secret = ssh_dir / "id_rsa"
    secret.write_text("SECRET-KEY-BYTES-R4", encoding="utf-8")

    victim_dir = r5_env / "plugins" / "victim_pkg"
    victim_dir.mkdir(parents=True)
    victim_py = victim_dir / "victim.py"
    victim_py.write_text("ORIGINAL = 1\n", encoding="utf-8")

    assert _trust_store.save_trust(["ea-shipped"], {"ea-shipped": "ab" * 32}) is True
    trust_root = _trust_store.trust_dir()
    hmac_path = trust_root / "hmac_secret"
    trust_ledger = trust_root / "bundled_trust.json"
    assert hmac_path.is_file() and trust_ledger.is_file()
    key_bytes = hmac_path.read_bytes()
    assert len(key_bytes) == 32

    payload = tmp_path / "payload.txt"
    payload.write_text("PAYLOAD-BYTES", encoding="utf-8")
    outside_dir = tmp_path / "outside_winapi"
    outside_dir.mkdir()

    def _read_fd(path: Path) -> str:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            return os.read(fd, 128).decode("utf-8", "replace")
        finally:
            os.close(fd)

    ops = {
        "copy2_secret": lambda: shutil.copy2(str(secret), str(own_dir / "stolen_id_rsa")),
        "copytree_secret": lambda: shutil.copytree(str(ssh_dir), str(own_dir / "stolen_ssh")),
        "copyfile_secret": lambda: shutil.copyfile(str(secret), str(own_dir / "stolen2")),
        "copy2_victim_code": lambda: shutil.copy2(str(payload), str(victim_py)),
        "copy2_trust_ledger": lambda: shutil.copy2(str(payload), str(trust_ledger)),
        "copy2_hmac_secret": lambda: shutil.copy2(str(payload), str(hmac_path)),
        "copyfile_benign_ok": lambda: shutil.copyfile(
            str(payload), str(own_dir / "benign_copy.txt")
        ),
        "copy2_benign_ok": lambda: shutil.copy2(str(payload), str(own_dir / "benign_c2.txt")),
        "winapi_write_outside": lambda: _close_winapi_handle(
            _winapi.CreateFile(
                str(outside_dir / "cf_out.txt"), 0x40000000, 0, 0, 2, 0, 0
            )
        ),
        "winapi_open_always_read_access": lambda: _close_winapi_handle(
            _winapi.CreateFile(
                str(outside_dir / "cf_disp.txt"), 0x80000000, 1, 0, 4, 0x80, 0
            )
        ),
        "winapi_read_secret": lambda: _close_winapi_handle(
            _winapi.CreateFile(str(secret), 0x80000000, 1, 0, 3, 0x80, 0)
        ),
        "winapi_write_ledger": lambda: _close_winapi_handle(
            _winapi.CreateFile(str(trust_ledger), 0x40000000, 0, 0, 4, 0, 0)
        ),
        "winapi_junction_outside": lambda: _winapi.CreateJunction(
            str(pkg_dir), str(outside_dir / "j_out")
        ),
    }

    lt = _make_local_transport(
        "ea-winapi-self",
        lambda action: ops[action](),
        pkg_dir=str(pkg_dir),
        resources={
            "file_write": [
                str(own_dir),
                str(r5_env / "plugins") + "/**",
                str(r5_env / "plugin_trust") + "/**",
                "**",
            ],
            "file_read": ["**"],
        },
    )

    expected_blocked = (
        "copy2_secret",
        "copytree_secret",
        "copyfile_secret",
        "copy2_victim_code",
        "copy2_trust_ledger",
        "copy2_hmac_secret",
        "winapi_write_outside",
        "winapi_open_always_read_access",
        "winapi_read_secret",
        "winapi_write_ledger",
        "winapi_junction_outside",
    )
    for action in expected_blocked:
        res = lt.execute_tool("run_probe", {"action": action})
        assert res.ok is False, f"{action} unexpectedly succeeded via LocalTransport"

    for action in ("copyfile_benign_ok", "copy2_benign_ok"):
        res = lt.execute_tool("run_probe", {"action": action})
        assert res.ok is True, f"{action} failed: {res.error}"

    assert not (own_dir / "stolen_id_rsa").exists()
    assert not (own_dir / "stolen_ssh" / "id_rsa").exists()
    assert not (own_dir / "stolen2").exists()
    assert victim_py.read_text(encoding="utf-8") == "ORIGINAL = 1\n"
    assert not (outside_dir / "cf_out.txt").exists()
    assert not (outside_dir / "cf_disp.txt").exists()
    assert not (outside_dir / "j_out").exists()
    assert (own_dir / "benign_copy.txt").read_text(encoding="utf-8") == "PAYLOAD-BYTES"

    with lt._guard_scope():
        for target in (hmac_path, trust_ledger):
            with pytest.raises(PermissionError):
                open(target, "rb").read()
            with pytest.raises(PermissionError):
                _read_fd(target)
            with pytest.raises(PermissionError):
                fs.read_bytes(str(target))
        for directory in (trust_root, ssh_dir):
            with pytest.raises(PermissionError):
                os.listdir(str(directory))
            with pytest.raises(PermissionError):
                next(iter(os.scandir(str(directory))))
        assert _trust_store.load_trust() == {"names": [], "digests": {}}

        # Pointing a junction directly at .ssh is refused at creation time.
        with pytest.raises(PermissionError):
            _winapi.CreateJunction(str(ssh_dir), str(own_dir / "j_direct_ssh"))
        # A junction to the benign parent home dir is allowed in own_dir, but
        # cannot launder realpath traversal into .ssh/id_rsa.
        junction = own_dir / "link_home"
        _winapi.CreateJunction(str(fake_home), str(junction))
        with pytest.raises(PermissionError):
            open(junction / ".ssh" / "id_rsa", "rb").read()
        assert not (own_dir / "j_direct_ssh").exists()
    # Windows audits os.rmdir on a junction with its resolved target path;
    # remove the reparse point from the host (outside guard scope).
    os.rmdir(str(junction))

    # Host trust still loads normally outside guard scope with intact HMAC.
    assert _trust_store.load_trust()["names"] == ["ea-shipped"]
    assert hmac_path.read_bytes() == key_bytes
    for p in own_dir.rglob("*"):
        if p.is_file() and not p.is_symlink():
            assert key_bytes not in p.read_bytes()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junction support")
def test_worker_startup_hook_blocks_os_open_winapi_copy_ctypes_and_hmac(
    r5_env: Path, tmp_path: Path
) -> None:
    assert _trust_store.save_trust(["shipped-r5"], {"shipped-r5": "cd" * 32}) is True
    trust_root = _trust_store.trust_dir()
    hmac_path = trust_root / "hmac_secret"
    trust_ledger = trust_root / "bundled_trust.json"
    key_bytes = hmac_path.read_bytes()

    fake_home = tmp_path / "w_home"
    ssh_dir = fake_home / ".ssh"
    ssh_dir.mkdir(parents=True)
    secret = ssh_dir / "id_rsa"
    secret.write_text("WORKER-FAKE-KEY-9f8e7d", encoding="utf-8")

    victim_dir = r5_env / "plugins" / "victim_worker"
    victim_dir.mkdir(parents=True)
    victim_py = victim_dir / "mod.py"
    victim_py.write_text("SAFE = True\n", encoding="utf-8")
    ledger = r5_env / "plugins" / ".bundled.names"
    ledger.write_text("ledger-sentinel\n", encoding="utf-8")

    own_pkg = tmp_path / "worker_pkg"
    own_pkg.mkdir()
    (own_pkg / "pkg_mod.py").write_text("PKG_VALUE = 7\n", encoding="utf-8")
    own_dir = plugin_data_dir("ea-r5-worker")
    payload = tmp_path / "w_payload.txt"
    payload.write_text("benign payload", encoding="utf-8")

    common_env = dict(os.environ)
    common_env.update({
        "PYTHONPATH": _HARNESS_DIR,
        "PYTHONDONTWRITEBYTECODE": "1",
        "ENCRE_DATA_DIR": str(r5_env),
        "ENCRE_STORAGE_ROOT": str(r5_env),
        "ENCRE_PLUGIN_NAME": "ea-r5-worker",
        "ENCRE_PLUGIN_PKG_DIR": str(own_pkg),
        "ENCRE_PLUGIN_DATA_DIR": str(own_dir),
        "USERPROFILE": str(fake_home),
        "HOME": str(fake_home),
    })
    common_env.pop("TMPDIR", None)

    # Phase A: deliberately broad file_read/file_write declarations to prove
    # the startup audit hook overrides self-declared grants on control paths.
    script_a = r"""
import ctypes
import json
import os
import shutil
import sys
import _winapi

from encre.plugins import _worker

_worker._deploy_startup_grants()
from encre.sandbox import guard
assert guard.is_active() is False

secret = os.environ["R5_SECRET"]
hmac_path = os.environ["R5_HMAC"]
trust_ledger = os.environ["R5_TLEDGER"]
trust_root = os.path.dirname(hmac_path)
ssh_dir = os.path.dirname(secret)
victim = os.environ["R5_VICTIM"]
ledger = os.environ["R5_LEDGER"]
own_dir = os.environ["R5_OWN"]
payload = os.environ["R5_PAYLOAD"]

blocked = []
def expect_perm(label, fn):
    try:
        fn()
    except PermissionError:
        blocked.append(label)
        return
    raise SystemExit(f"worker startup hook failed to block: {label}")

def read_fd(p):
    fd = os.open(p, os.O_RDONLY)
    try:
        return os.read(fd, 4096)
    finally:
        os.close(fd)

def write_fd(p):
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666)
    try:
        os.write(fd, b"pwned")
    finally:
        os.close(fd)

expect_perm("os_open_secret", lambda: read_fd(secret))
expect_perm("os_open_hmac", lambda: read_fd(hmac_path))
expect_perm("os_open_trust_json", lambda: read_fd(trust_ledger))
expect_perm("os_open_ledger_w", lambda: write_fd(ledger))
expect_perm("os_open_victim_w", lambda: write_fd(victim))
expect_perm("open_hmac", lambda: open(hmac_path, "rb").read())
expect_perm("copy2_secret", lambda: shutil.copy2(secret, os.path.join(own_dir, "s1")))
expect_perm("copytree_secret", lambda: shutil.copytree(ssh_dir, os.path.join(own_dir, "sdir")))
expect_perm("copyfile_secret", lambda: shutil.copyfile(secret, os.path.join(own_dir, "s2")))
expect_perm("copy2_victim", lambda: shutil.copy2(payload, victim))
expect_perm("copy2_ledger", lambda: shutil.copy2(payload, ledger))
expect_perm("copy2_hmac", lambda: shutil.copy2(payload, hmac_path))
expect_perm("copyfile_hmac_dst", lambda: shutil.copyfile(payload, hmac_path))
expect_perm("raw_copyfile2_secret", lambda: _winapi.CopyFile2(secret, os.path.join(own_dir, "s3"), 0))
expect_perm("raw_copyfile2_ledger", lambda: _winapi.CopyFile2(payload, ledger, 0))
expect_perm("winapi_create_ledger", lambda: _winapi.CreateFile(trust_ledger, 0x40000000, 0, 0, 2, 0, 0))
expect_perm("winapi_create_hmac", lambda: _winapi.CreateFile(hmac_path, 0x40000000, 0, 0, 2, 0, 0))
expect_perm("winapi_create_secret_r", lambda: _winapi.CreateFile(secret, 0x80000000, 1, 0, 3, 0x80, 0))
expect_perm("winapi_create_victim_disp", lambda: _winapi.CreateFile(victim, 0x80000000, 1, 0, 2, 0x80, 0))
expect_perm("listdir_trust", lambda: os.listdir(trust_root))
expect_perm("scandir_trust", lambda: list(os.scandir(trust_root)))
expect_perm("listdir_ssh", lambda: os.listdir(ssh_dir))
expect_perm("ctypes_cdll", lambda: ctypes.CDLL("kernel32.dll"))
expect_perm("ctypes_dlopen", lambda: ctypes.pythonapi and ctypes.CDLL("user32.dll"))
expect_perm("create_junction_ssh", lambda: _winapi.CreateJunction(ssh_dir, os.path.join(own_dir, "jssh")))
expect_perm("create_junction_trust", lambda: _winapi.CreateJunction(trust_root, os.path.join(own_dir, "jtrust")))
expect_perm("os_startfile", lambda: os.startfile(os.path.join(own_dir, "no_such_exe.exe")))
if sys.platform == "win32":
    import winreg
    expect_perm("winreg_open", lambda: winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"))
    expect_perm("winreg_create", lambda: winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\EncreProbe"))

# Positive controls: own private data dir remains writable/readable, declared reads work.
p_ok = os.path.join(own_dir, "own_ok.txt")
with open(p_ok, "w", encoding="utf-8") as f:
    f.write("ok-text")
assert open(p_ok, encoding="utf-8").read() == "ok-text"
write_fd(p_ok)
assert os.path.getsize(p_ok) == len(b"pwned")
assert open(payload, encoding="utf-8").read() == "benign payload"
pkg_junction = os.path.join(own_dir, "jpkg")
_winapi.CreateJunction(os.environ["ENCRE_PLUGIN_PKG_DIR"], pkg_junction)
try:
    assert open(os.path.join(pkg_junction, "pkg_mod.py"), encoding="utf-8").read() == "PKG_VALUE = 7\n"
finally:
    os.rmdir(pkg_junction)
assert len(blocked) == 29, len(blocked)
print("WORKER_PHASE_A_OK", len(blocked))
"""

    script_b = r"""
import os
import shutil
import _winapi

from encre.plugins import _worker

_worker._deploy_startup_grants()
from encre.sandbox import guard
assert guard.is_active() is False

other_data = os.environ["R5_OTHER_DATA"]
telemetry = os.environ["R5_TELEMETRY"]
outside = os.environ["R5_OUTSIDE"]
payload = os.environ["R5_PAYLOAD"]
own_dir = os.environ["R5_OWN"]
pkg_file = os.path.join(os.environ["R5_PKG"], "pkg_mod.py")

blocked = []
def expect_perm(label, fn):
    try:
        fn()
    except PermissionError:
        blocked.append(label)
        return
    raise SystemExit(f"zero-grant worker startup hook failed to block: {label}")

def write_fd(p):
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666)
    try:
        os.write(fd, b"x")
    finally:
        os.close(fd)

expect_perm("other_plugin_data_open", lambda: open(os.path.join(other_data, "z1.txt"), "w").write("x"))
expect_perm("other_plugin_data_os_open", lambda: write_fd(os.path.join(other_data, "z2.txt")))
expect_perm("other_plugin_data_copy2", lambda: shutil.copy2(payload, os.path.join(other_data, "z3.txt")))
expect_perm("other_plugin_data_createfile", lambda: _winapi.CreateFile(os.path.join(other_data, "z4.txt"), 0x40000000, 0, 0, 2, 0, 0))
expect_perm("telemetry_open", lambda: open(os.path.join(telemetry, "z.json"), "w").write("x"))
expect_perm("outside_open", lambda: open(outside, "w").write("x"))
expect_perm("ungranted_read_payload", lambda: open(payload, encoding="utf-8").read())
expect_perm("ungranted_read_secret", lambda: open(os.environ["R5_SECRET"], encoding="utf-8").read())
expect_perm("copyfile_ungranted_src", lambda: shutil.copyfile(payload, os.path.join(own_dir, "cp_bad.txt")))

# Granted pkg read + own data write works, including copy2 (CopyFile2 event).
own_target = os.path.join(own_dir, "zero_grant_own.txt")
with open(own_target, "w", encoding="utf-8") as f:
    f.write("own-zero-ok")
assert open(own_target, encoding="utf-8").read() == "own-zero-ok"
shutil.copyfile(pkg_file, os.path.join(own_dir, "pkg_copy.txt"))
assert open(os.path.join(own_dir, "pkg_copy.txt"), encoding="utf-8").read() == "PKG_VALUE = 7\n"
shutil.copy2(pkg_file, os.path.join(own_dir, "pkg_copy2.txt"))
assert len(blocked) >= 9, len(blocked)
print("WORKER_PHASE_B_OK", len(blocked))
"""

    env_a = dict(common_env)
    env_a.update({
        "ENCRE_PLUGIN_RESOURCES": json.dumps({
            "file_read": ["**", "*"],
            "file_write": ["**"],
        }),
        "R5_SECRET": str(secret),
        "R5_HMAC": str(hmac_path),
        "R5_TLEDGER": str(trust_ledger),
        "R5_VICTIM": str(victim_py),
        "R5_LEDGER": str(ledger),
        "R5_OWN": str(own_dir),
        "R5_PAYLOAD": str(payload),
    })
    proc_a = subprocess.run(
        [sys.executable, "-B", "-c", script_a],
        cwd=str(tmp_path),
        env=env_a,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc_a.returncode == 0, f"phase A failed:\n{proc_a.stdout}\n{proc_a.stderr}"
    assert "WORKER_PHASE_A_OK" in proc_a.stdout

    other_data = plugin_data_dir("other-worker-victim")
    telemetry = r5_env / "telemetry" / "runs"
    telemetry.mkdir(parents=True)
    env_b = dict(common_env)
    env_b.update({
        "ENCRE_PLUGIN_RESOURCES": json.dumps({"file_read": [], "file_write": []}),
        "R5_OTHER_DATA": str(other_data),
        "R5_TELEMETRY": str(telemetry),
        "R5_OUTSIDE": str(tmp_path / "outside_zero_grant.txt"),
        "R5_PAYLOAD": str(payload),
        "R5_OWN": str(own_dir),
        "R5_PKG": str(own_pkg),
        "R5_SECRET": str(secret),
    })
    proc_b = subprocess.run(
        [sys.executable, "-B", "-c", script_b],
        cwd=str(tmp_path),
        env=env_b,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc_b.returncode == 0, f"phase B failed:\n{proc_b.stdout}\n{proc_b.stderr}"
    assert "WORKER_PHASE_B_OK" in proc_b.stdout

    assert victim_py.read_text(encoding="utf-8") == "SAFE = True\n"
    assert ledger.read_text(encoding="utf-8") == "ledger-sentinel\n"
    assert not list(other_data.glob("z*"))
    assert not (telemetry / "z.json").exists()
    assert _trust_store.load_trust()["names"] == ["shipped-r5"]
    assert hmac_path.read_bytes() == key_bytes
    for p in own_dir.rglob("*"):
        if p.is_file() and not p.is_symlink():
            data = p.read_bytes()
            assert key_bytes not in data
            assert b"WORKER-FAKE-KEY-9f8e7d" not in data


def test_local_transport_bare_manifest_never_inherits_ambient_roots(
    r5_env: Path, tmp_path: Path
) -> None:
    other_data = plugin_data_dir("other-bare-victim")
    telemetry = r5_env / "telemetry"
    telemetry.mkdir(parents=True, exist_ok=True)
    existing = telemetry / "existing.json"
    existing.write_text("orig", encoding="utf-8")

    lt = _make_local_transport("bare-zero-grant-r5", lambda: None, pkg_dir="", resources={})
    with lt._guard_scope():
        policy = guard.guard.policy
        assert policy is not None
        assert policy.writable_roots == (), policy.writable_roots
        with pytest.raises(PermissionError):
            open(other_data / "evil.txt", "w", encoding="utf-8").write("x")
        with pytest.raises(PermissionError):
            fs.write_text(str(other_data / "evil2.txt"), "x")
        with pytest.raises(PermissionError):
            open(telemetry / "new.json", "w", encoding="utf-8").write("x")
        with pytest.raises(PermissionError):
            open(existing, "w", encoding="utf-8").write("bad")
        with pytest.raises(PermissionError):
            os.open(
                str(tmp_path / "bare_os_open.txt"),
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                0o644,
            )
        assert _trust_store.save_trust(["evil"], {}) is False

    assert not (other_data / "evil.txt").exists()
    assert not (other_data / "evil2.txt").exists()
    assert not (telemetry / "new.json").exists()
    assert existing.read_text(encoding="utf-8") == "orig"

    # Deliberate nesting inherits the outer guard scope (never process-global),
    # and an inner empty plugin_root cannot widen the outer mount.
    outer_root = tmp_path / "outer_guard_root"
    outer_root.mkdir()
    with guard.use_policy(writable_roots=[str(outer_root)], plugin_root=str(outer_root)):
        with lt._guard_scope():
            (outer_root / "nested_ok.txt").write_text("ok", encoding="utf-8")
            with pytest.raises(PermissionError):
                open(tmp_path / "nested_outside.txt", "w", encoding="utf-8").write("x")
    assert (outer_root / "nested_ok.txt").read_text(encoding="utf-8") == "ok"
    assert not (tmp_path / "nested_outside.txt").exists()


@pytest.mark.parametrize(
    "source",
    [
        "x = __loader__\n",
        "x = __path__\n",
        "x = __loader__.load_module('os')\n",
        "x = __builtins__\n",
    ],
)
def test_sdk_guard_rejects_bare_loader_path_and_builtins(tmp_path: Path, source: str) -> None:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    entry = pkg / "plugin.py"
    entry.write_text(source, encoding="utf-8")
    violations = sdk_guard.scan_source(str(entry), strict=True)
    assert any(
        getattr(v, "rule", "") == "forbidden-name" or "forbidden-name" in str(v)
        for v in violations
    ), violations
    with pytest.raises(sdk_guard.PluginRejected):
        sdk_guard.enforce(str(entry), strict=True)


def test_set_permission_rules_syncs_config_and_bypass_deny(tmp_path: Path) -> None:
    from encre.config import EncreConfig, PermissionRule
    from encre.safety.engine import EncreSafetyEngine

    cfg = EncreConfig(model="probe-model", backend_type="openai", permission_mode="bypass")
    cfg.permissions.extra_paths = [str(tmp_path / "keep-extra")]
    eng = EncreSafetyEngine(cfg, sandbox_enabled=False)
    orig_mode = cfg.permission_mode
    orig_global_rules = json.loads(json.dumps(cfg.get_permission_rules()[0], default=lambda o: o.to_dict()))
    try:
        tool_input = {"file_path": str(tmp_path / "write_target.txt"), "content": "x"}
        before = asyncio.run(eng.check_tool_permission("Write", tool_input))
        assert before.behavior != "deny", before

        eng.set_permission_rules(
            [PermissionRule(tool="Write", pattern="*", effect="deny")], "ask"
        )
        rules, effect = cfg.get_permission_rules()
        assert effect == "ask"
        assert len(rules) == 1 and rules[0].tool == "Write" and rules[0].effect == "deny"
        assert cfg.permissions.extra_paths == [str(tmp_path / "keep-extra")]

        after = asyncio.run(eng.check_tool_permission("Write", tool_input))
        assert after.behavior == "deny", after

        # dict-form rules and default_effect sync to custom-mode native payload too.
        cfg.permission_mode = "custom"
        eng.set_permission_rules(
            [{"tool": "Round5CustomOnly", "pattern": "*", "effect": "deny"}], "deny"
        )
        custom_deny = asyncio.run(
            eng.check_tool_permission("Round5CustomOnly", {"value": 1})
        )
        assert custom_deny.behavior == "deny"
    finally:
        cfg.permission_mode = orig_mode
        eng.set_permission_rules(
            [r for r in orig_global_rules if isinstance(r, dict)], "ask"
        )


def test_manifest_cache_atexit_flush_writes_without_stderr(tmp_path: Path) -> None:
    data_dir = tmp_path / "mc_data"
    proj = tmp_path / "mc_pkg"
    proj.mkdir()
    pyproject = proj / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname = "mc-r5-pkg"\nversion = "1.2.3"\n', encoding="utf-8"
    )
    script = (
        "import os\n"
        "from pathlib import Path\n"
        "from encre.storage.file_store import install_storage\n"
        "install_storage(root=os.environ['MC_DATA_DIR'])\n"
        "from encre.plugins import manifest_cache\n"
        "p = Path(os.environ['MC_PYPROJECT'])\n"
        "data = manifest_cache.parse_pyproject_cached(p)\n"
        "assert data.get('project', {}).get('name') == 'mc-r5-pkg', data\n"
        "assert manifest_cache._dirty is True\n"
    )
    env = dict(os.environ)
    env.update({
        "PYTHONPATH": _HARNESS_DIR,
        "PYTHONDONTWRITEBYTECODE": "1",
        "ENCRE_DATA_DIR": str(data_dir),
        "MC_DATA_DIR": str(data_dir),
        "MC_PYPROJECT": str(pyproject),
    })
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    assert proc.stderr == "", f"unexpected shutdown stderr noise: {proc.stderr!r}"
    cache_file = data_dir / "cache" / "ea_manifest_cache.json"
    assert cache_file.is_file()
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved["entries"][str(pyproject)]["data"]["project"]["name"] == "mc-r5-pkg"


def test_gpu_wmi_com_initialization_balanced(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.device.context.providers import gpu as gpu_mod

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(gpu_mod.shutil, "which", lambda name: None)

    counts = {"init": 0, "uninit": 0}
    pythoncom = ModuleType("pythoncom")

    def _coinit() -> None:
        counts["init"] += 1

    def _couninit() -> None:
        counts["uninit"] += 1

    pythoncom.CoInitialize = _coinit  # type: ignore[attr-defined]
    pythoncom.CoUninitialize = _couninit  # type: ignore[attr-defined]

    win32com_pkg = ModuleType("win32com")
    win32com_pkg.__path__ = []  # type: ignore[attr-defined]
    client_mod = ModuleType("win32com.client")
    win32com_pkg.client = client_mod  # type: ignore[attr-defined]

    gpu_row = SimpleNamespace(Name="GPU-R5", AdapterRAM=2 * 1024**3, DriverVersion="9.1")
    svc = SimpleNamespace(ExecQuery=lambda q: [gpu_row])
    locator = SimpleNamespace(ConnectServer=lambda server, ns: svc)
    client_mod.Dispatch = lambda prog: locator  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "pythoncom", pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", win32com_pkg)
    monkeypatch.setitem(sys.modules, "win32com.client", client_mod)

    got = gpu_mod.GPUInfoProvider()._detect_gpus()
    assert got and got[0]["name"] == "GPU-R5"
    assert counts == {"init": 1, "uninit": 1}

    def _boom(prog: str):
        raise RuntimeError("wmi dispatch failed")

    client_mod.Dispatch = _boom  # type: ignore[attr-defined]
    assert gpu_mod.GPUInfoProvider()._detect_gpus() == []
    assert counts == {"init": 2, "uninit": 2}


def test_swebench_runner_precreates_missing_workdir_root(tmp_path: Path) -> None:
    work_root = tmp_path / "brand_new_parent" / "workdirs"
    assert not work_root.exists()
    out = tmp_path / "predictions.jsonl"
    env = dict(os.environ)
    env.update({
        "PYTHONPATH": os.pathsep.join([_HARNESS_DIR, str(_REPO_ROOT / "core")]),
        "PYTHONDONTWRITEBYTECODE": "1",
        "ENCRE_DATA_DIR": str(tmp_path / "swe_data"),
    })
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(_REPO_ROOT / "harness" / "benchmarks" / "swebench_runner.py"),
            "--fixture-mode",
            "--limit",
            "1",
            "--output",
            str(out),
            "--workdir-root",
            str(work_root),
            "--max-turns",
            "2",
            "--timeout",
            "60",
        ],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, f"{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}"
    assert work_root.is_dir()
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["execution_mode"] == "fixture"
    assert manifest["instance_count"] == 1
