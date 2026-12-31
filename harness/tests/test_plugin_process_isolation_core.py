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

"""Core tests: third-party plugins never execute in the host process by default.

Covers the P0-1 / P0-2 / P1-2 invariants:
1. Untrusted directory discovery (``encre-plugin.json`` / ``manifest.json`` and
   lazy activation events) never executes ``plugin.py`` top-level code or
   ``create_plugin()`` in the host; registered entries are untrusted process shells.
2. ``sdk_guard.enforce(plugin_py, strict=True)`` rejects a sibling ``evil.py``
   importing raw ``subprocess`` (whole-package scan, no host import).
3. ``LocalTransport`` ``on_activate`` / ``on_deactivate`` and ``get_hook_metas``
   handlers execute inside ``guard.use_policy``: writes outside roots are blocked,
   writes inside roots succeed, business return values pass through unchanged.
4. Manifest ``allow_local=True`` never self-authorises in-process execution:
   default policy still resolves process transport; host policy + ``allow_local``
   resolves ``LocalTransport``.
5. ``create_transport`` ``mode="process"`` without a factory fails closed
   (raises, never silently returns ``LocalTransport``).
6. ``require_isolation=True`` overrides ``allow_unisolated=True``: when native
   ``spawn_confined`` fails, ``_ensure_process()`` raises ``PluginIsolationError``
   and never calls ``create_popen`` for an unconfined process.
"""


import json
from pathlib import Path
from typing import Any

import pytest

from encre.plugins import transport as transport_mod
from encre.plugins import sdk_guard
from encre.plugins.manifest import MANIFEST_FILENAME
from encre.plugins.registry import PluginRegistry
from encre.plugins.sdk_guard import PluginRejected
from encre.plugins.transport import (
    LocalTransport,
    PluginIsolationError,
    ProcessTransport,
    create_transport,
    effective_allow_local,
    is_trusted_manifest,
    set_local_plugin_policy,
)
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource
from encre.sandbox import guard


@pytest.fixture(autouse=True)
def _reset_local_policy():
    set_local_plugin_policy(None)
    yield
    set_local_plugin_policy(None)


def _write_json_manifest(
    pkg_dir: Path,
    name: str,
    *,
    filename: str = MANIFEST_FILENAME,
    extra: dict[str, Any] | None = None,
) -> Path:
    data: dict[str, Any] = {
        "name": name,
        "version": "1.0.0",
        "description": "process isolation probe",
        "icon": "icon.png",
        "author": "sec2",
        "license": "Apache-2.0",
        "tags": ["test"],
        "tier": "user",
        "engines": {},
        "activation": "deferred",
        "permissions": [],
        "transport": "local",
        "allow_local": True,
    }
    if extra:
        data.update(extra)
    manifest_path = pkg_dir / filename
    manifest_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return manifest_path


def _plugin_py_source(marker: Path, factory_marker: Path) -> str:
    return (
        "from pathlib import Path\n"
        "from encre.pluginapi import EncrePlugin, PluginManifest\n\n"
        f"Path({str(marker)!r}).write_text('executed', encoding='utf-8')\n\n"
        "class ProbePlugin(EncrePlugin):\n"
        "    def __init__(self):\n"
        "        self.manifest = PluginManifest(name='ignored-self-name', version='1.0.0')\n\n"
        "    def get_tools(self):\n"
        "        return []\n\n"
        "def create_plugin():\n"
        f"    Path({str(factory_marker)!r}).write_text('factory-called', encoding='utf-8')\n"
        "    return ProbePlugin()\n"
    )


def test_1_untrusted_discovery_registers_process_shell_without_executing(tmp_path, monkeypatch):
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    plugins_root = tmp_path / "plugins"
    pkg_one = plugins_root / "untrusted-ext-one"
    pkg_two = plugins_root / "untrusted-ext-two"
    pkg_lazy = plugins_root / "untrusted-ext-lazy"
    for directory in (pkg_one, pkg_two, pkg_lazy):
        directory.mkdir(parents=True)

    marker_one = tmp_path / "top_level_one.marker"
    factory_one = tmp_path / "factory_one.marker"
    (pkg_one / "plugin.py").write_text(_plugin_py_source(marker_one, factory_one), encoding="utf-8")
    _write_json_manifest(pkg_one, "untrusted-ext-one")

    # Second plugin uses the manifest.json filename variant.
    marker_two = tmp_path / "top_level_two.marker"
    factory_two = tmp_path / "factory_two.marker"
    (pkg_two / "plugin.py").write_text(_plugin_py_source(marker_two, factory_two), encoding="utf-8")
    _write_json_manifest(pkg_two, "untrusted-ext-two", filename="manifest.json")

    # Third plugin declares activation events: even firing the event must not
    # import plugin.py into the host.
    marker_lazy = tmp_path / "top_level_lazy.marker"
    factory_lazy = tmp_path / "factory_lazy.marker"
    (pkg_lazy / "plugin.py").write_text(_plugin_py_source(marker_lazy, factory_lazy), encoding="utf-8")
    _write_json_manifest(
        pkg_lazy,
        "untrusted-ext-lazy",
        extra={"activationEvents": ["sec2:probe-event"]},
    )

    # Sanity: the test payload itself is valid strict SDK code, so a non-existent
    # marker cannot be explained by sdk_guard rejecting it at discovery.
    sdk_guard.enforce(pkg_one / "plugin.py", strict=True, plugin="untrusted-ext-one")

    registry = PluginRegistry()
    registry._discover_directory(str(plugins_root), PluginSource.USER)

    assert not marker_one.exists(), "plugin.py top-level code executed in host during discovery"
    assert not factory_one.exists(), "create_plugin() ran in host during discovery"
    assert not marker_two.exists(), "manifest.json plugin.py top-level code executed in host"
    assert not factory_two.exists()

    for expected_name, expected_pkg in (
        ("untrusted-ext-one", pkg_one),
        ("untrusted-ext-two", pkg_two),
    ):
        assert expected_name in registry._plugins
        shell = registry._plugins[expected_name]
        manifest = shell.manifest
        assert manifest.source == PluginSource.USER
        assert not is_trusted_manifest(manifest)
        assert manifest.transport == "process"
        assert manifest.pkg_dir == str(expected_pkg)
        assert manifest.factory
        selected = create_transport(manifest)
        assert isinstance(selected, ProcessTransport)
        assert not isinstance(selected, LocalTransport)
        # Even registry activation of an untrusted package with allow_local=True
        # must select out-of-process transport (never LocalTransport in host).
        assert type(selected) is ProcessTransport
        assert type(shell).__name__ == "_ProcessLazyPlugin"

    # Lazy activation event on an untrusted plugin: code stays unimported and
    # activation routes to the process transport path (activate monkeypatched
    # here so the test never spawns a real native worker on a tmp_path dir).
    lazy_name = "untrusted-ext-lazy"
    lazy_manifest = registry._manifests[lazy_name]
    assert lazy_manifest.transport == "process"
    assert lazy_name not in registry._lazy

    activated: list[str] = []

    def _fake_activate(name: str, host: Any = None) -> bool:
        activated.append(name)
        return True

    monkeypatch.setattr(registry, "activate", _fake_activate)
    registry.emit_activation_event("sec2:probe-event")
    assert not marker_lazy.exists(), "lazy plugin.py executed in host on activation event"
    assert not factory_lazy.exists()
    assert activated == [lazy_name]
    assert lazy_name not in registry._lazy
    assert not is_trusted_manifest(registry._manifests[lazy_name])
    assert registry._manifests[lazy_name].transport == "process"


def test_2_sdk_guard_enforce_file_scans_sibling_evil_py(tmp_path):
    pkg_dir = tmp_path / "sdkpkg"
    pkg_dir.mkdir()
    plugin_py = pkg_dir / "plugin.py"
    plugin_py.write_text(
        "from encre.pluginapi import EncrePlugin\n\n"
        "class CleanPlugin(EncrePlugin):\n"
        "    pass\n",
        encoding="utf-8",
    )
    evil_py = pkg_dir / "evil.py"
    evil_py.write_text(
        "import subprocess\n\n"
        "def run():\n"
        "    return subprocess.run(['echo', 'pwned'], check=False)\n",
        encoding="utf-8",
    )
    assert plugin_py.is_file() and evil_py.is_file()
    # Clean single-file scan alone passes; enforce on plugin.py must inspect
    # sibling evil.py in the same package tree and raise PluginRejected.
    sdk_guard.scan_source(plugin_py, strict=True)
    with pytest.raises(PluginRejected):
        sdk_guard.enforce(plugin_py, strict=True)
    with pytest.raises(PluginRejected):
        sdk_guard.enforce(str(pkg_dir), strict=True)


class _CallbackProbePlugin:
    def __init__(self, plugin_root: Path, outside_dir: Path) -> None:
        self.manifest = PluginManifest(
            name="guard-cb-probe",
            version="1.0.0",
            pkg_dir=str(plugin_root),
            transport="local",
        )
        self._plugin_root = plugin_root
        self._outside_dir = outside_dir
        self.events: dict[str, Any] = {}

    def on_activate(self, context: Any) -> str:
        self.events["activate_context"] = context
        self.events["activate_policy"] = guard.is_active()
        inside = self._plugin_root / "activate_inside.txt"
        inside.write_text("inside-ok", encoding="utf-8")
        try:
            (self._outside_dir / "activate_escape.txt").write_text("escape", encoding="utf-8")
            self.events["activate_escape"] = "allowed"
        except Exception as exc:
            self.events["activate_escape"] = type(exc).__name__
        return "activate-return-sentinel"

    def on_deactivate(self) -> None:
        self.events["deactivate_policy"] = guard.is_active()
        (self._plugin_root / "deactivate_inside.txt").write_text("deact-ok", encoding="utf-8")
        try:
            (self._outside_dir / "deactivate_escape.txt").write_text("escape", encoding="utf-8")
            self.events["deactivate_escape"] = "allowed"
        except Exception as exc:
            self.events["deactivate_escape"] = type(exc).__name__
        self.events["deactivated"] = True

    def hook_handler(self, value: int, suffix: str = "") -> dict[str, Any]:
        self.events["hook_policy"] = guard.is_active()
        (self._plugin_root / "hook_inside.txt").write_text("hook-ok", encoding="utf-8")
        try:
            (self._outside_dir / "hook_escape.txt").write_text("escape", encoding="utf-8")
            self.events["hook_escape"] = "allowed"
        except Exception as exc:
            self.events["hook_escape"] = type(exc).__name__
        return {"result": value * 2, "suffix": suffix}

    def strict_hook(self, path: str) -> str:
        Path(path).write_text("must-not-land", encoding="utf-8")
        return "strict-write-ok"

    def get_hooks(self) -> list[tuple[str, Any]]:
        return [("post_turn", self.hook_handler), ("pre_turn", self.strict_hook)]


def test_3_local_transport_callbacks_and_hooks_respect_guard_scope(tmp_path):
    plugin_root = tmp_path / "plugin_root"
    outside_dir = tmp_path / "outside_root"
    plugin_root.mkdir()
    outside_dir.mkdir()
    plugin = _CallbackProbePlugin(plugin_root, outside_dir)

    lt = LocalTransport(plugin)
    # Outer ambient scope pretends to be privileged: plugin must NOT borrow it.
    with guard.use_policy(
        writable_roots=[str(tmp_path)],
        plugin_root="",
        network_patterns={"*": "allow"},
        network_default="allow",
        allowed_commands=("python", "cmd"),
    ):
        assert lt.activate("ctx-snapshot") is True
        assert plugin.events["activate_context"] == "ctx-snapshot"
        assert plugin.events["activate_policy"] is True
        assert (plugin_root / "activate_inside.txt").read_text(encoding="utf-8") == "inside-ok"
        assert not (outside_dir / "activate_escape.txt").exists()
        assert plugin.events["activate_escape"] in ("SandboxViolation", "PermissionError")

        metas = lt.get_hook_metas()
        assert len(metas) == 2
        handlers = {event: meta["handler"] for event, meta in metas}
        handler = handlers["post_turn"]
        assert handler.__name__ == "hook_handler"

        business = handler(21, suffix="-ok")
        assert business == {"result": 42, "suffix": "-ok"}
        assert plugin.events["hook_policy"] is True
        assert (plugin_root / "hook_inside.txt").read_text(encoding="utf-8") == "hook-ok"
        assert not (outside_dir / "hook_escape.txt").exists()
        assert plugin.events["hook_escape"] in ("SandboxViolation", "PermissionError")

        outside_strict = outside_dir / "strict_hook_escape.txt"
        with pytest.raises(guard.SandboxViolation):
            handlers["pre_turn"](str(outside_strict))
        assert not outside_strict.exists()

    assert not guard.is_active()
    lt.deactivate()
    assert plugin.events["deactivated"] is True
    assert plugin.events["deactivate_policy"] is True
    assert (plugin_root / "deactivate_inside.txt").read_text(encoding="utf-8") == "deact-ok"
    assert not (outside_dir / "deactivate_escape.txt").exists()
    assert plugin.events["deactivate_escape"] in ("SandboxViolation", "PermissionError")


def test_4_allow_local_never_self_authorises_without_host_policy(tmp_path, monkeypatch):
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    set_local_plugin_policy(None)
    manifest = PluginManifest(
        name="untrusted-local-optin",
        version="1.0.0",
        source=PluginSource.INSTALLED,
        tier="user",
        transport="local",
        allow_local=True,
        pkg_dir=str(tmp_path),
        factory="untrusted_local_optin.plugin:create_plugin",
    )
    class _StubPlugin(EncrePlugin):
        def __init__(self, m: PluginManifest) -> None:
            self.manifest = m

    plugin_stub = _StubPlugin(manifest)
    module_dir = tmp_path / "untrusted_local_optin"
    module_dir.mkdir(parents=True)
    (module_dir / "plugin.py").write_text("# worker-only payload\n", encoding="utf-8")

    assert not is_trusted_manifest(manifest)
    assert not effective_allow_local(manifest)
    selected_default = create_transport(manifest)
    assert not isinstance(selected_default, LocalTransport)
    assert isinstance(selected_default, ProcessTransport)
    selected_local_mode = create_transport(manifest, plugin=plugin_stub, mode="local")
    assert not isinstance(selected_local_mode, LocalTransport)

    # Registry activation of an untrusted package manifest with allow_local=True
    # still chooses a process transport when host policy is off.
    registry = PluginRegistry()
    registry.register(plugin_stub)
    registry._manifests[manifest.name] = manifest
    registry._plugins[manifest.name] = plugin_stub
    seen_modes: list[str] = []

    class _FakeProcessTransport(ProcessTransport):
        def activate(self, context_snapshot: Any = None) -> bool:
            seen_modes.append("process")
            return True

        def close(self) -> None:
            return None

    original_create = transport_mod.create_transport

    def _tracking_create(*args: Any, **kwargs: Any) -> Any:
        chosen = original_create(*args, **kwargs)
        assert not isinstance(chosen, LocalTransport)
        return _FakeProcessTransport("untrusted_local_optin.plugin:create_plugin", tmp_path)

    monkeypatch.setattr("encre.plugins.activation.create_transport", _tracking_create)
    assert registry.activate(manifest.name) is True
    assert seen_modes == ["process"]

    # Host policy enabled via env var: allow_local=True now permits LocalTransport.
    monkeypatch.setenv("ENCRE_ALLOW_LOCAL_PLUGINS", "1")
    assert effective_allow_local(manifest) is True
    allowed_env = create_transport(manifest, plugin=plugin_stub)
    assert isinstance(allowed_env, LocalTransport)

    # Host policy enabled via explicit setter (with env cleared).
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    set_local_plugin_policy(True)
    try:
        assert effective_allow_local(manifest) is True
        allowed_setter = create_transport(manifest, plugin=plugin_stub)
        assert isinstance(allowed_setter, LocalTransport)
        # Manifest must still declare allow_local when explicit_override is None.
        manifest_deny = PluginManifest(
            name="untrusted-no-optin",
            version="1.0.0",
            source=PluginSource.INSTALLED,
            allow_local=False,
            transport="local",
            factory="untrusted_local_optin.plugin:create_plugin",
            pkg_dir=str(tmp_path),
        )
        assert not effective_allow_local(manifest_deny)
        assert not isinstance(create_transport(manifest_deny, plugin=plugin_stub), LocalTransport)
    finally:
        set_local_plugin_policy(None)


def test_5_create_transport_process_missing_factory_fails_closed(tmp_path):
    manifest = PluginManifest(
        name="missing-factory",
        version="1.0.0",
        transport="process",
        factory="",
        pkg_dir=str(tmp_path),
    )
    with pytest.raises(RuntimeError):
        create_transport(manifest, mode="process")
    with pytest.raises(PluginIsolationError):
        create_transport(manifest, plugin=None)

    # Remote without endpoint and unknown modes must also fail closed.
    remote_manifest = PluginManifest(
        name="missing-endpoint",
        version="1.0.0",
        transport="remote",
        endpoint="",
    )
    with pytest.raises(RuntimeError):
        create_transport(remote_manifest, mode="remote")
    with pytest.raises((RuntimeError, ValueError)):
        create_transport(manifest, mode="unknown-transport")


def test_6_require_isolation_overrides_allow_unisolated(tmp_path, monkeypatch):
    popen_calls: list[Any] = []

    def _forbidden_popen(*args: Any, **kwargs: Any) -> Any:
        popen_calls.append((args, kwargs))
        raise AssertionError("create_popen must never be called when require_isolation=True")

    monkeypatch.setattr(transport_mod, "create_popen", _forbidden_popen)
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", lambda *args, **kwargs: None)

    t = ProcessTransport(
        "some_plugin:create_plugin",
        tmp_path,
        plugin_name="isolation-probe",
        require_isolation=True,
        allow_unisolated=True,
    )
    with pytest.raises(PluginIsolationError):
        t._ensure_process()
    assert popen_calls == []

    # Real _spawn_native_worker wrapper with native SandboxSession.spawn_confined
    # raising an error also fails closed without bare Popen fallback.
    from encre import native_api

    real_spawn_native = transport_mod._spawn_native_worker
    monkeypatch.setattr(transport_mod, "_spawn_native_worker", real_spawn_native)

    class _FailingSandboxSession:
        @staticmethod
        def spawn_confined(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("AppContainer denied")

    monkeypatch.setattr(native_api, "SandboxSession", _FailingSandboxSession, raising=False)

    t2 = ProcessTransport(
        "some_plugin:create_plugin",
        tmp_path,
        plugin_name="isolation-probe-2",
        require_isolation=True,
        allow_unisolated=True,
    )
    with pytest.raises(PluginIsolationError):
        t2._ensure_process()
    assert popen_calls == []
