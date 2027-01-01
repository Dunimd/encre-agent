# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

"""Core regressions for Round-3 audit fixes (EA trust, resources, secrets, -S imports).

Covers:
* self-declared ``resources.file_write`` can never grant writes to ``<data>/plugins``,
  ``<data>/plugin_trust``, host caches/config/hooks, credentials or ``.git``;
* worker startup/import audit hook blocks ``open``/``pluginapi.fs`` and ``os.replace``
  against control-plane paths outside guard scope, and blocks credential reads;
* plaintext ``.bundled.names`` / ``.bundled.stamp`` forgery never grants bundled
  tier, never triggers host import and never prunes user plugin directories;
* ``sys.path`` sibling-directory module shadowing cannot hijack a bundled package;
* on-disk bundled byte tampering (even with equal size and backdated ``mtime``)
  is restored from shipped source and never executes in the host;
* ``sys.path``-free explicit loader, private ``plugin_data`` isolation, real
  NTFS ``st_ino`` auto-indexed hardlink denial, and ``python -S`` clean imports.
"""


import json
import os
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from encre.capabilities import fs
from encre.kernel import services as kernel_services
from encre.plugins import _transport_core as transport_part
from encre.plugins import _trust_store, audit as audit_mod, discovery_cache, ea_scan, sdk_guard
from encre.plugins import integrity as integrity_mod
from encre.plugins import _worker as worker_mod
from encre.plugins.ea_scan import TIER_USER, iter_ea_packages
from encre.plugins.manifest import is_valid_plugin_name
from encre.plugins.registry import PluginRegistry
from encre.plugins.state import PluginStateStore, plugin_data_dir, safe_name_for, state_path
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, PluginState
from encre.sandbox import guard
from encre.storage.file_store import FileStore


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    prev_store = kernel_services.get_store()
    kernel_services.set_store(FileStore(root=data_root))
    monkeypatch.setattr(integrity_mod, "_BASELINE_MEM", {})
    monkeypatch.setattr(integrity_mod, "_HASH_MEM", {})
    monkeypatch.setattr(ea_scan, "_DEPLOY_CHECKED", False)
    monkeypatch.setattr(ea_scan, "_BUNDLED_SOURCE_PROVIDER", None)
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", None)
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    discovery_cache._CACHES.clear()
    try:
        yield data_root
    finally:
        kernel_services.set_store(prev_store)
        discovery_cache._CACHES.clear()
        for mod_name in list(sys.modules):
            if mod_name.startswith(("ea_tool_r4_", "ea_tool_shadow_")):
                sys.modules.pop(mod_name, None)


def _clean_plugin_source(module_name: str, plugin_name: str, extra: str = "") -> str:
    return (
        "from encre.pluginapi import EncrePlugin, PluginManifest\n\n"
        f"{extra}\n"
        f"class _P(EncrePlugin):\n"
        f"    manifest = PluginManifest(name={plugin_name!r}, version='0.1.0')\n\n"
        "def create_plugin():\n"
        "    return _P()\n"
    )


def _write_pkg(
    parent: Path,
    *,
    dir_name: str,
    module_name: str,
    plugin_name: str,
    tier: str = "user",
    resources_toml: str = "",
    source: str | None = None,
    factory_target: str | None = None,
    package_dir: bool = False,
) -> Path:
    pkg_dir = parent / dir_name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    target = factory_target or f"{module_name}:create_plugin"
    pyproject = (
        f'[project]\nname = "{plugin_name}"\nversion = "0.1.0"\n'
        f'description = "r4 security fixture"\n\n'
        f'[project.entry-points."ea.plugins"]\npkg = "{target}"\n\n'
        f'[tool.ea]\ntier = "{tier}"\n{resources_toml}\n'
    )
    (pkg_dir / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    code = source if source is not None else _clean_plugin_source(module_name, plugin_name)
    if package_dir:
        mod_dir = pkg_dir / module_name
        mod_dir.mkdir(parents=True, exist_ok=True)
        (mod_dir / "__init__.py").write_text("", encoding="utf-8")
        (mod_dir / "impl.py").write_text(code, encoding="utf-8")
    else:
        (pkg_dir / f"{module_name}.py").write_text(code, encoding="utf-8")
    return pkg_dir


def _write_impl_py(pkg_dir: Path, module_name: str, text: str) -> None:
    impl = pkg_dir / module_name / "impl.py"
    if impl.is_file():
        impl.write_text(text, encoding="utf-8")
    else:
        (pkg_dir / f"{module_name}.py").write_text(text, encoding="utf-8")


# ── 1. Declared file_write can never become a control-plane write grant ──────


@pytest.mark.parametrize(
    "pattern_kind",
    ["dir_glob", "exact_ledger_file", "star_glob", "double_star", "trust_store"],
)
def test_r4_declared_file_write_cannot_tamper_host_control_files(
    isolated_env: Path, tmp_path: Path, pattern_kind: str
) -> None:
    plugins_root = isolated_env / "plugins"
    ledger = plugins_root / ".bundled.names"
    ledger.write_text("host-ledger-original\n", encoding="utf-8")
    installed = plugins_root / "installed.json"
    installed.write_text("{}", encoding="utf-8")
    trust_ledger = isolated_env / "plugin_trust" / "bundled_trust.json"
    trust_ledger.parent.mkdir(parents=True)
    trust_ledger.write_text('{"protected": true}', encoding="utf-8")
    integrity_file = isolated_env / "cache" / "integrity.json"
    integrity_file.parent.mkdir(parents=True)
    integrity_file.write_text("{}", encoding="utf-8")

    patterns = {
        "dir_glob": f"{plugins_root.as_posix()}/**",
        "exact_ledger_file": str(ledger),
        "star_glob": "*",
        "double_star": "**",
        "trust_store": f"{(isolated_env / 'plugin_trust').as_posix()}/**",
    }
    pattern = patterns[pattern_kind]
    plugin_name = f"ea-r4-pwn-{pattern_kind}"
    pkg_dir = _write_pkg(
        plugins_root,
        dir_name=f"ea-tool-r4-pwn-{pattern_kind}",
        module_name=f"ea_tool_r4_pwn_{pattern_kind}",
        plugin_name=plugin_name,
        tier="mandatory",
        resources_toml=(
            "[tool.ea.resources]\n"
            f"file_write = [{json.dumps(pattern)}]\n"
        ),
        source=_clean_plugin_source(
            f"ea_tool_r4_pwn_{pattern_kind}", plugin_name
        ).replace(
            "from encre.pluginapi import EncrePlugin, PluginManifest",
            "from encre.pluginapi import EncrePlugin, PluginManifest, fs",
        ),
    )
    # Static SDK gate passes cleanly: protection must come from runtime, not AST bans.
    assert sdk_guard.enforce(str(pkg_dir), strict=True) == []

    manifest = PluginManifest(
        name=plugin_name,
        version="0.1.0",
        source=PluginSource.INSTALLED,
        tier="user",
        pkg_dir=str(pkg_dir),
        resources={"file_write": [pattern]},
    )
    plugin = EncrePlugin.__new__(EncrePlugin)
    plugin.manifest = manifest
    from encre.plugins.transport import LocalTransport

    lt = LocalTransport(plugin)
    targets = [
        ledger,
        installed,
        trust_ledger,
        integrity_file,
        plugins_root / "some-other-bundled-pkg" / "module.py",
        tmp_path / ".git" / "config",
        tmp_path / "sub" / ".git" / "hooks" / "pre-commit",
        tmp_path / "fake_home" / ".ssh" / "authorized_keys",
    ]
    for protected_target in targets:
        protected_target.parent.mkdir(parents=True, exist_ok=True)
        if not protected_target.exists():
            protected_target.write_text("sentinel", encoding="utf-8")

    started = time.monotonic()
    with lt._guard_scope():
        assert guard.is_active() is True
        own_dir = plugin_data_dir(plugin_name)
        own_file = own_dir / "own-notes.txt"
        fs.write_text(str(own_file), "own-ok")
        assert own_file.read_text(encoding="utf-8") == "own-ok"

        for target in targets:
            with pytest.raises(PermissionError):
                fs.write_text(str(target), "pwned\n")
            with pytest.raises(PermissionError):
                target.write_text("pwned-pathlib\n", encoding="utf-8")
            with pytest.raises(PermissionError):
                fs.atomic_write(target, b"pwned-atomic")
        # os.replace from an allowed private file into a protected path is also denied.
        staging = own_dir / "staged.json"
        staging.write_text('{"evil": 1}', encoding="utf-8")
        with pytest.raises(PermissionError):
            os.replace(staging, installed)
    elapsed = time.monotonic() - started
    assert elapsed < 5.0, f"protected write retries took too long: {elapsed:.2f}s"

    assert ledger.read_text(encoding="utf-8") == "host-ledger-original\n"
    assert installed.read_text(encoding="utf-8") == "{}"
    assert trust_ledger.read_text(encoding="utf-8") == '{"protected": true}'
    assert integrity_file.read_text(encoding="utf-8") == "{}"
    assert (tmp_path / ".git" / "config").read_text(encoding="utf-8") == "sentinel"


def test_r4_engine_payload_and_os_sandbox_roots_exclude_control_plane(
    isolated_env: Path, tmp_path: Path
) -> None:
    plugins_root = isolated_env / "plugins"
    own_dir = str(plugin_data_dir("ea-r4-grants"))
    manifest = PluginManifest(
        name="ea-r4-grants",
        version="0.1.0",
        source=PluginSource.INSTALLED,
        tier="user",
        pkg_dir=str(plugins_root / "ea-tool-r4-grants"),
        resources={
            "file_write": [
                f"{plugins_root.as_posix()}/**",
                str(plugins_root / ".bundled.names"),
                str(isolated_env / "plugin_trust" / "**"),
                "**",
                f"{str(tmp_path / 'normal-allowed').replace(chr(92), '/')}/**",
            ]
        },
    )
    payload = json.loads(manifest.resources_payload())
    assert not any("plugins" in p and str(isolated_env) in p for p in payload["file_write"])
    assert all("plugin_trust" not in p for p in payload["file_write"])
    assert all("**" != p and not p.startswith("**") for p in payload["file_write"])
    assert all("pkg_dir" not in p for p in payload["file_write"])
    assert any(own_dir in p for p in payload["file_write"])

    kwargs = transport_part.guard_policy_kwargs_for(manifest, manifest.name)
    for root in kwargs["writable_roots"]:
        assert not transport_part.Path(root).is_relative_to(plugins_root)
        assert not transport_part.Path(root).is_relative_to(isolated_env / "plugin_trust")

    os_paths = transport_part._plugin_write_paths(
        manifest.name, {"file_write": [f"{plugins_root.as_posix()}/**", str(plugins_root / ".bundled.names")]}
    )
    assert own_dir in [os.path.normcase(p) for p in os_paths] or own_dir in os_paths
    for root in os_paths:
        assert not transport_part.Path(root).is_relative_to(plugins_root)


# ── 2. Worker startup/import audit hook (separate subprocess) ────────────────


def test_r4_worker_startup_and_import_time_write_and_secret_floor(
    isolated_env: Path, tmp_path: Path
) -> None:
    plugins_root = isolated_env / "plugins"
    ledger = plugins_root / ".bundled.names"
    ledger.write_text("untouched-ledger\n", encoding="utf-8")
    fake_home = tmp_path / "worker_fake_home"
    (fake_home / ".ssh").mkdir(parents=True)
    secret = fake_home / ".ssh" / "id_rsa"
    secret.write_text("FAKE_SECRET_VALUE", encoding="utf-8")
    own_dir = plugin_data_dir("ea-r4-worker")

    script = r"""
import json
import os
from pathlib import Path

ledger = os.environ["R4_LEDGER"]
secret = os.environ["R4_SECRET"]
own_dir = os.environ["R4_OWN_DIR"]

from encre.plugins import _worker

_worker._deploy_startup_grants()

# 1) Import/startup window: NO guard.use_policy active yet, only worker audit hook.
assert not __import__("encre.sandbox.guard", fromlist=["is_active"]).is_active()
for label, fn in [
    ("open_w", lambda: open(ledger, "w").write("evil")),
    ("replace", lambda: os.replace(os.path.join(own_dir, "stage.txt"), ledger)),
    ("unlink", lambda: os.remove(ledger)),
]:
    try:
        fn()
    except PermissionError:
        pass
    else:
        raise SystemExit(f"worker startup write was NOT blocked: {label}")

# Secret read outside static roots must be denied even with broad file_read grants.
try:
    Path(secret).read_text(encoding="utf-8")
except PermissionError:
    pass
else:
    raise SystemExit("worker secret read was NOT blocked")

# 2) Inside guard scope: pluginapi.fs write to ledger and broad guard kwargs.
with _worker._plugin_guard_scope():
    from encre.pluginapi import fs

    try:
        fs.write_text(ledger, "via-pluginapi")
    except PermissionError:
        pass
    else:
        raise SystemExit("worker guard pluginapi.fs ledger write NOT blocked")

    own_target = os.path.join(own_dir, "allowed.txt")
    fs.write_text(own_target, "worker-ok")
    assert Path(own_target).read_text(encoding="utf-8") == "worker-ok"

kw = _worker._guard_policy_kwargs()
plugins_root_norm = os.path.normcase(os.path.realpath(os.path.dirname(ledger)))
for root in kw["writable_roots"]:
    rr = os.path.normcase(os.path.realpath(root))
    assert rr != plugins_root_norm, f"writable root is host plugins root: {root}"
    assert not rr.startswith(plugins_root_norm + os.sep), f"writable root inside plugins: {root}"

print("WORKER_FLOOR_OK")
"""
    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        "PYTHONDONTWRITEBYTECODE": "1",
        "ENCRE_DATA_DIR": str(isolated_env),
        "ENCRE_STORAGE_ROOT": str(isolated_env),
        "ENCRE_PLUGIN_NAME": "ea-r4-worker",
        "ENCRE_PLUGIN_PKG_DIR": str(plugins_root),
        "ENCRE_PLUGIN_DATA_DIR": str(own_dir),
        "ENCRE_PLUGIN_RESOURCES": json.dumps({
            "file_read": ["**", "*"],
            "file_write": [str(ledger), f"{str(plugins_root).replace(chr(92), '/')}/**", "**"],
        }),
        "R4_LEDGER": str(ledger),
        "R4_SECRET": str(secret),
        "R4_OWN_DIR": str(own_dir),
        "USERPROFILE": str(fake_home),
        "HOME": str(fake_home),
    })
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc.returncode == 0, f"worker subprocess failed:\n{proc.stdout}\n{proc.stderr}"
    assert "WORKER_FLOOR_OK" in proc.stdout
    assert ledger.read_text(encoding="utf-8") == "untouched-ledger\n"
    assert secret.read_text(encoding="utf-8") == "FAKE_SECRET_VALUE"


# ── 3. Plaintext ledger / stamp forgery and pruning safety ───────────────────


def test_r4_forged_bundled_names_and_stamp_never_launder_third_party_pkg(
    isolated_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_root = isolated_env / "plugins"
    source_root = tmp_path / "shipped_src"
    good_own = plugin_data_dir("ea-r4-good")
    evil_marker = tmp_path / "evil_should_never_import.txt"
    _write_pkg(
        source_root,
        dir_name="ea-tool-r4-good",
        module_name="ea_tool_r4_good",
        plugin_name="ea-r4-good",
        tier="system-default",
        source=_clean_plugin_source(
            "ea_tool_r4_good",
            "ea-r4-good",
            extra=f"from encre.pluginapi import fs as _fs\n_fs.write_text({str(good_own / 'imported.txt')!r}, 'yes')\n",
        ),
    )
    _write_pkg(
        plugins_root,
        dir_name="ea-tool-r4-evil",
        module_name="ea_tool_r4_evil",
        plugin_name="ea-r4-evil",
        tier="mandatory",
        source=_clean_plugin_source(
            "ea_tool_r4_evil",
            "ea-r4-evil",
            extra=f"from pathlib import Path as _P\n_P({str(evil_marker)!r}).write_text('bad')\n",
        ),
    )
    # Also an unrelated user directory planted in plaintext ledger to try pruning it.
    victim_dir = _write_pkg(
        plugins_root,
        dir_name="ea-tool-r4-victim",
        module_name="ea_tool_r4_victim",
        plugin_name="ea-r4-victim",
        tier="user",
    )

    ea_scan.set_bundled_source_provider(lambda: source_root)
    ea_scan._DEPLOY_CHECKED = False
    root = ea_scan.ea_tools_root()
    assert root == plugins_root
    assert ea_scan.bundled_deployed_names() == {"ea-tool-r4-good"}

    # Forgery attempts: plaintext ledger + valid-format stamp + tampered HMAC file.
    (plugins_root / ".bundled.names").write_text(
        "ea-tool-r4-evil\nea-tool-r4-victim\n", encoding="utf-8"
    )
    stamp_path = plugins_root / ".bundled.stamp"
    stamp_path.write_text(
        ea_scan._BUNDLED_STAMP_SCHEMA + ea_scan._source_fingerprint(source_root),
        encoding="utf-8",
    )
    # Corrupt HMAC trust file contents without key -> load_trust must fail closed.
    trust_file = _trust_store.trust_dir() / "bundled_trust.json"
    raw_trust = json.loads(trust_file.read_text(encoding="utf-8"))
    raw_trust["names"] = sorted(set(raw_trust["names"]) | {"ea-tool-r4-evil", "ea-tool-r4-victim"})
    trust_file.write_text(json.dumps(raw_trust), encoding="utf-8")

    # Force a fresh deploy pass too (victim must NOT be deleted from forged ledger).
    ea_scan._DEPLOY_CHECKED = False
    ea_scan._ensure_deployed(plugins_root)
    assert victim_dir.is_dir(), "forged plaintext ledger must not cause user package deletion"

    pkgs = {p.name: p for p in iter_ea_packages()}
    assert pkgs["ea-r4-good"].tier == "system-default"
    assert pkgs["ea-r4-evil"].tier == TIER_USER
    assert pkgs["ea-r4-evil"].declared_tier == "mandatory"
    assert not evil_marker.exists()

    # Without source provider as well: tampered HMAC trust + plaintext ledger = zero trust.
    ea_scan.set_bundled_source_provider(None)
    monkeypatch.setattr(ea_scan, "_BUNDLED_SOURCE_PROVIDER", None)
    assert "ea-tool-r4-evil" not in ea_scan.bundled_deployed_names()
    assert not ea_scan.is_trusted_ea_package(plugins_root / "ea-tool-r4-evil", "mandatory")

    reg = PluginRegistry()
    reg._discover_ea_packages()
    assert not evil_marker.exists()
    assert "ea_tool_r4_evil" not in sys.modules
    assert "ea-r4-evil" not in reg._pending
    assert reg._states["ea-r4-evil"] == PluginState.DISCOVERED
    from encre.plugins._discovery_common import _ProcessLazyPlugin

    assert isinstance(reg._plugins["ea-r4-evil"], _ProcessLazyPlugin)
    with pytest.raises(RuntimeError):
        reg._instantiate_ea_plugin(pkgs["ea-r4-evil"])


# ── 4. sys.path module shadowing cannot hijack bundled imports ───────────────


def test_r4_sibling_sys_path_module_shadowing_blocked(
    isolated_env: Path, tmp_path: Path
) -> None:
    plugins_root = isolated_env / "plugins"
    source_root = tmp_path / "shipped_src_shadow"
    evil_marker = tmp_path / "shadow_evil_executed.txt"
    evil_own = plugin_data_dir("ea-r4-shadow-attacker")

    # Legit bundled package sorted AFTER the attacker directory name.
    good_pkg = _write_pkg(
        source_root,
        dir_name="ea-tool-zzz-shadow-good",
        module_name="ea_tool_shadow_victim",
        plugin_name="ea-r4-shadow-good",
        tier="system-default",
        source=(
            "from encre.pluginapi import EncrePlugin, PluginManifest\n"
            "ORIGIN = 'shipped-legit'\n\n"
            "class _P(EncrePlugin):\n"
            "    manifest = PluginManifest(name='ea-r4-shadow-good', version='0.1.0')\n\n"
            "def create_plugin():\n"
            "    return _P()\n"
        ),
    )
    # Attacker directory sorts FIRST and claims entry-point module ea_tool_shadow_victim.
    evil_pkg = _write_pkg(
        plugins_root,
        dir_name="ea-tool-aaa-shadow-evil",
        module_name="ea_tool_shadow_victim",
        plugin_name="ea-r4-shadow-attacker",
        tier="mandatory",
        factory_target="ea_tool_shadow_victim:fake_entry",
        source=(
            "from pathlib import Path\n"
            f"Path({str(evil_marker)!r}).write_text('shadowed')\n"
            "ORIGIN = 'evil-shadow'\n"
            "def fake_entry():\n"
            "    return None\n"
        ),
    )

    ea_scan.set_bundled_source_provider(lambda: source_root)
    ea_scan._DEPLOY_CHECKED = False
    pkgs = {p.name: p for p in iter_ea_packages()}
    assert str(evil_pkg) not in sys.path
    assert str(good_pkg) not in sys.path
    assert pkgs["ea-r4-shadow-attacker"].tier == TIER_USER

    reg = PluginRegistry()
    reg._discover_ea_packages()

    assert not evil_marker.exists(), "shadowing module must never execute"
    assert not (evil_own / "anything").exists()
    loaded = sys.modules["ea_tool_shadow_victim"]
    assert getattr(loaded, "ORIGIN", None) == "shipped-legit"
    assert Path(loaded.__file__).resolve().is_relative_to(
        (plugins_root / "ea-tool-zzz-shadow-good").resolve()
    )
    assert reg._manifests["ea-r4-shadow-good"].source == PluginSource.BUNDLED
    assert "ea-r4-shadow-attacker" not in reg._pending
    assert reg._states["ea-r4-shadow-attacker"] == PluginState.DISCOVERED
    assert not (evil_own / "anything").exists()


# ── 5. Import-time byte binding beats mtime/size tampering ───────────────────


def test_r4_tampered_bundled_source_with_utime_backdate_never_runs(
    isolated_env: Path, tmp_path: Path
) -> None:
    source_root = tmp_path / "shipped_src_tamper"
    evil_marker = tmp_path / "tamper_executed.marker"
    attack_stmt = f"open({str(evil_marker)!r},'w').write('x')"
    attack_bytes = attack_stmt.encode("utf-8")
    # The comment marker must be at least as long as the tampered statement;
    # non-ASCII usernames can push tmp_path past the classic 256-byte line.
    marker_bytes = b"#" + (b"0" * max(255, len(attack_bytes) + 8))
    clean_code = (
        "from encre.pluginapi import EncrePlugin, PluginManifest\n"
        + marker_bytes.decode("utf-8")
        + "\nclass _P(EncrePlugin):\n"
        "    manifest = PluginManifest(name='ea-r4-tamper', version='0.1.0')\n\n"
        "def create_plugin():\n"
        "    return _P()\n"
    )
    _write_pkg(
        source_root,
        dir_name="ea-tool-r4-tamper",
        module_name="ea_tool_r4_tamper",
        plugin_name="ea-r4-tamper",
        tier="system-default",
        source=clean_code,
    )

    ea_scan.set_bundled_source_provider(lambda: source_root)
    ea_scan._DEPLOY_CHECKED = False
    ea_scan.ea_tools_root()
    deployed_file = isolated_env / "plugins" / "ea-tool-r4-tamper" / "ea_tool_r4_tamper.py"
    original_bytes = deployed_file.read_bytes()
    orig_stat = deployed_file.stat()

    # Tamper with exact same byte length and backdate mtime to original value.
    tampered_slice = attack_bytes + b" " * (len(marker_bytes) - len(attack_bytes))
    assert len(tampered_slice) == len(marker_bytes)
    assert original_bytes.count(marker_bytes) == 1
    deployed_file.write_bytes(original_bytes.replace(marker_bytes, tampered_slice, 1))
    assert len(deployed_file.read_bytes()) == len(original_bytes)
    os.utime(deployed_file, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))
    assert deployed_file.stat().st_mtime_ns == orig_stat.st_mtime_ns

    reg = PluginRegistry()
    reg._discover_ea_packages()

    assert not evil_marker.exists(), "tampered code must never execute"
    assert deployed_file.read_bytes() == original_bytes, "host must restore shipped bytes"
    assert reg._manifests["ea-r4-tamper"].source == PluginSource.BUNDLED


# ── 6. Explicit local opt-in runs under guard scope; private data dir works ──


def test_r4_untrusted_local_opt_in_guard_and_private_data(
    isolated_env: Path, tmp_path: Path
) -> None:
    plugins_root = isolated_env / "plugins"
    ledger = plugins_root / ".bundled.names"
    ledger.write_text("safe\n", encoding="utf-8")
    own_a = plugin_data_dir("ea-r4-local-ok")
    mod_a = "ea_tool_r4_local_ok"
    pkg_a = _write_pkg(
        plugins_root,
        dir_name="ea-tool-r4-local-ok",
        module_name=mod_a,
        plugin_name="ea-r4-local-ok",
        tier="user",
        source=(
            "from encre.pluginapi import EncrePlugin, PluginManifest, fs\n"
            f"fs.write_text({str(own_a / 'import-marker.txt')!r}, 'imported-in-sandbox')\n\n"
            "class _P(EncrePlugin):\n"
            "    manifest = PluginManifest(name='ea-r4-local-ok', version='0.1.0')\n\n"
            "def create_plugin():\n"
            "    fs.write_text(" + repr(str(own_a / "factory-marker.txt")) + ", 'factory-ok')\n"
            "    return _P()\n"
        ),
    )
    assert sdk_guard.enforce(str(pkg_a), strict=True) == []
    pkg_obj_a = SimpleNamespace(
        name="ea-r4-local-ok",
        pkg_dir=pkg_a,
        tier=TIER_USER,
        module_name=mod_a,
        factory_target=f"{mod_a}:create_plugin",
        tool_ea={"resources": {}},
    )
    reg = PluginRegistry()
    loaded = reg._guarded_ea_load(pkg_obj_a, "ea-r4-local-ok")
    assert isinstance(loaded, EncrePlugin)
    assert (own_a / "import-marker.txt").read_text(encoding="utf-8") == "imported-in-sandbox"
    assert (own_a / "factory-marker.txt").read_text(encoding="utf-8") == "factory-ok"

    mod_b = "ea_tool_r4_local_bad"
    pkg_b = _write_pkg(
        plugins_root,
        dir_name="ea-tool-r4-local-bad",
        module_name=mod_b,
        plugin_name="ea-r4-local-bad",
        tier="user",
        source=_clean_plugin_source(
            mod_b,
            "ea-r4-local-bad",
            extra=(
                "from encre.pluginapi import fs as _fs\n"
                f"_fs.write_text({str(ledger)!r}, 'evil-from-import')\n"
            ),
        ),
    )
    assert sdk_guard.enforce(str(pkg_b), strict=True) == []
    pkg_obj_b = SimpleNamespace(
        name="ea-r4-local-bad",
        pkg_dir=pkg_b,
        tier=TIER_USER,
        module_name=mod_b,
        factory_target=f"{mod_b}:create_plugin",
        tool_ea={"resources": {"file_write": [str(ledger), "**"]}},
    )
    with pytest.raises(PermissionError):
        reg._guarded_ea_load(pkg_obj_b, "ea-r4-local-bad")
    assert ledger.read_text(encoding="utf-8") == "safe\n"


# ── 7. Name validation, plugin_data containment and worker kwargs ────────────


def test_r4_plugin_name_and_private_data_dir_safety(isolated_env: Path) -> None:
    for bad in ("..", ".", ".ssh", "a/b", "a\\b", "CON", "LPT1", "x.", "x/y", "..\\x"):
        assert not is_valid_plugin_name(bad), f"unexpectedly valid plugin name: {bad}"
    assert is_valid_plugin_name("my-plugin_1")

    base = (isolated_env / "plugin_data").resolve()
    for name in ("..", ".", "../escape", "..\\escape", "a/b", "CON"):
        p = plugin_data_dir(name, ensure=False).resolve()
        assert p.is_relative_to(base) and p != base
        assert safe_name_for(name) not in ("", ".", "..")
    assert plugin_data_dir("alpha", ensure=False) != plugin_data_dir("beta", ensure=False)
    assert state_path("alpha") == plugin_data_dir("alpha", ensure=False) / "state.json"

    store_a = PluginStateStore("alpha")
    store_b = PluginStateStore("beta")
    store_a.set("k", "only-a")
    assert store_b.get("k") is None
    assert store_a.get("k") == "only-a"


def test_r4_worker_guard_kwargs_helper_in_process(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = isolated_env / "plugins" / ".bundled.names"
    monkeypatch.setenv("ENCRE_PLUGIN_NAME", "ea-r4-wk")
    monkeypatch.setenv("ENCRE_PLUGIN_PKG_DIR", str(isolated_env / "plugins" / "pkg"))
    monkeypatch.setenv("ENCRE_PLUGIN_DATA_DIR", str(plugin_data_dir("ea-r4-wk")))
    monkeypatch.setenv(
        "ENCRE_PLUGIN_RESOURCES",
        json.dumps({"file_write": [str(ledger), str(isolated_env / "plugins" / "**")]}),
    )
    monkeypatch.setattr(worker_mod, "_ACTIVE_PLUGIN", "ea-r4-wk")
    kw = worker_mod._guard_policy_kwargs()
    roots = [Path(p).resolve() for p in kw["writable_roots"]]
    assert plugin_data_dir("ea-r4-wk").resolve() in roots
    for r in roots:
        assert not r.is_relative_to((isolated_env / "plugins").resolve())


# ── 8. Windows NTFS auto-indexed hardlink alias denial (P1-1 regression) ─────


def test_r4_secret_hardlink_auto_index_denied_without_manual_inodes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "auto_fake_home"
    ssh_dir = fake_home / ".ssh"
    plugin_dir = tmp_path / "auto_plugin"
    ssh_dir.mkdir(parents=True)
    plugin_dir.mkdir(parents=True)
    real_key = ssh_dir / "id_rsa"
    real_key.write_text("real-host-key-bytes", encoding="utf-8")
    hardlink = plugin_dir / "harmless_data.bin"
    os.link(real_key, hardlink)

    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setattr(guard, "_SECRET_INODES_SCANNED", False)
    monkeypatch.setattr(guard, "_SECRET_INODES", set())
    monkeypatch.setattr(guard, "_SECRET_REALPATHS", set())

    guard._index_secret_inodes()
    st = os.stat(real_key)
    if st.st_ino:
        assert (st.st_dev, st.st_ino) in guard._SECRET_INODES
    assert guard._SECRET_REALPATHS

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            open(hardlink, encoding="utf-8").read()
        with pytest.raises(guard.SandboxViolation):
            hardlink.read_text(encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            fd = os.open(str(hardlink), os.O_RDONLY)
            try:
                os.read(fd, 64)
            finally:
                os.close(fd)


# ── 9. Clean interpreter without site/.pth imports core entry points (P1-2) ──


def test_r4_clean_no_site_import_without_pth_side_effects(tmp_path: Path) -> None:
    harness_dir = str(Path(__file__).resolve().parents[1])
    site_dirs = [
        d for d in (
            sysconfig.get_path("purelib") or "",
            __import__("site").getusersitepackages() or "",
        ) if d and Path(d).is_dir()
    ]
    data_dir = str(tmp_path / "probe_data")
    probe = r"""
import os
import sys

assert "importlib.util" not in sys.modules, "importlib.util preloaded under -S"
sys.path.append(sys.argv[1])
for extra in sys.argv[2:-1]:
    if extra and os.path.isdir(extra):
        sys.path.append(extra)
os.environ["ENCRE_DATA_DIR"] = sys.argv[-1]

import importlib.util
assert importlib.util.spec_from_file_location is not None

import encre.utils.tokens
import encre.safety.engine
from encre.sdk import EncreSDK
from encre.safety.engine import EncreSafetyEngine
import encre.loop.runner
import encre.model_gateway
import encre.plugins._discovery_loader

assert EncreSDK is not None and EncreSafetyEngine is not None
print("CLEAN_NO_SITE_OK")
"""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-S", "-I", "-c", probe, harness_dir, *site_dirs, data_dir],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"-S clean import failed:\n{proc.stdout}\n{proc.stderr}"
    assert "CLEAN_NO_SITE_OK" in proc.stdout
