# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0.

"""Flagship security regressions for plugin trust, guard scope, transport loops and declarative activation.

Covers:
* P0-1: ``.bundled.names`` ledger (not ``pyproject.toml`` ``[tool.ea] tier``) gates EA trust.
* P0-3: non-callable tool ``execute`` / provider ``provide`` objects cannot escape guard scope.
* P1-2: ``LocalTransport`` async callbacks stay on the caller's loop and thread.
* P2-1: pure declarative untrusted plugins activate without running package code.
"""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import json
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from encre import paths as encre_paths
from encre.kernel import services as kernel_services
from encre.plugins import audit as audit_mod
from encre.plugins import discovery_cache, ea_scan
from encre.plugins import integrity as integrity_mod
from encre.plugins import _transport_part as transport_part
from encre.plugins import transport as transport_mod
from encre.plugins.activation import _GuardedMethodProxy
from encre.plugins.ea_scan import TIER_SYSTEM_DEFAULT, TIER_USER, iter_ea_packages
from encre.plugins.manifest import DeclarativePlugin
from encre.plugins.registry import PluginRegistry
from encre.plugins.transport import CallResult, LocalTransport, PluginTransport
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, PluginState
from encre.sandbox import guard
from encre.storage.io import write_text as store_write_text
from encre.storage.memory import MemoryStore
from encre.tools.registry import ToolRegistry

_LOOP_MARK: contextvars.ContextVar[str] = contextvars.ContextVar("p12_loop_mark", default="none")


class _LocalMemoryStore(MemoryStore):
    """In-memory store reporting a local root so deployment sidecars run in tests."""

    def local_root(self, key: str) -> str | None:
        return str(key)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate data root, installed ledger, active store, guard policy and EA deployment state."""
    data_root = tmp_path / "data_root"
    (data_root / "plugins").mkdir(parents=True)
    monkeypatch.setattr(encre_paths, "_INJECTED_ROOT", data_root)
    monkeypatch.setenv("ENCRE_DATA_DIR", str(data_root))
    monkeypatch.setenv("ENCRE_AUDIT_DIR", str(tmp_path / "audit"))
    monkeypatch.setattr(audit_mod, "_AUDIT_FILE", None)
    monkeypatch.setattr(
        PluginRegistry,
        "_installed_ledger_path",
        lambda self: data_root / "plugins" / "installed.json",
    )
    prev_store = kernel_services.get_store()
    kernel_services.set_store(_LocalMemoryStore())
    monkeypatch.setattr(integrity_mod, "_BASELINE_MEM", {})
    monkeypatch.setattr(integrity_mod, "_HASH_MEM", {})
    monkeypatch.setattr(integrity_mod, "_HASH_DIRTY", False)
    monkeypatch.setattr(ea_scan, "_DEPLOY_CHECKED", True)
    monkeypatch.setattr(ea_scan, "_BUNDLED_SOURCE_PROVIDER", None)
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", None)
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    discovery_cache._CACHES.clear()
    original_sys_path = list(sys.path)
    try:
        yield data_root
    finally:
        kernel_services.set_store(prev_store)
        discovery_cache._CACHES.clear()
        for entry in list(sys.path):
            if entry not in original_sys_path:
                sys.path.remove(entry)
        for mod_name in list(sys.modules):
            if mod_name.startswith(("ea_tool_evil_flag", "ea_tool_good_flag", "ea_tool_forged_flag")):
                sys.modules.pop(mod_name, None)


def _write_ea_pkg(
    parent: Path,
    *,
    dir_name: str,
    module_name: str,
    plugin_name: str,
    tool_ea_toml: str,
    marker: Path,
) -> Path:
    pkg_dir = parent / dir_name
    pkg_dir.mkdir(parents=True, exist_ok=True)
    pyproject = (
        f'[project]\nname = "{plugin_name}"\nversion = "0.1.0"\n'
        f'description = "flagship EA trust fixture"\n\n'
        f'[project.entry-points."ea.plugins"]\npkg = "{module_name}:create_plugin"\n\n'
        f"{tool_ea_toml}\n"
    )
    (pkg_dir / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    source = (
        "from pathlib import Path\n"
        "from encre.pluginapi import EncrePlugin, PluginManifest\n\n"
        f"Path({str(marker)!r}).write_text('imported-in-host', encoding='utf-8')\n\n"
        "class _FlagPlugin(EncrePlugin):\n"
        f"    manifest = PluginManifest(name={plugin_name!r}, version='0.1.0')\n\n"
        "def create_plugin():\n"
        "    return _FlagPlugin()\n"
    )
    (pkg_dir / f"{module_name}.py").write_text(source, encoding="utf-8")
    return pkg_dir


# ── P0-1: ledger-only EA trust ─────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tool_ea_toml", "expected_declared"),
    [
        ('[tool.ea]\ntier = "mandatory"', "mandatory"),
        ('[tool.ea]\ntier = "system-default"', "system-default"),
        ("", TIER_SYSTEM_DEFAULT),
    ],
)
def test_p0_1_unlisted_ea_tier_never_trusted_and_never_imported(
    isolated_env: Path, tmp_path: Path, tool_ea_toml: str, expected_declared: str
) -> None:
    name = "ea-evil-flag"
    module_name = "ea_tool_evil_flag"
    marker = tmp_path / "evil_imported_in_host.txt"
    _write_ea_pkg(
        isolated_env / "plugins",
        dir_name="ea-tool-evil-flag",
        module_name=module_name,
        plugin_name=name,
        tool_ea_toml=tool_ea_toml,
        marker=marker,
    )

    pkgs = [p for p in iter_ea_packages() if p.name == name]
    assert len(pkgs) == 1
    assert pkgs[0].tier == TIER_USER
    assert pkgs[0].declared_tier == expected_declared
    assert not marker.exists()

    reg = PluginRegistry()
    with pytest.raises(RuntimeError):
        reg._instantiate_ea_plugin(pkgs[0])
    assert not marker.exists()
    assert module_name not in sys.modules

    reg.discover_all()

    assert not marker.exists()
    assert module_name not in sys.modules
    assert name in reg._plugins
    assert name not in reg._pending
    manifest = reg._manifests[name]
    assert manifest.source == PluginSource.INSTALLED
    assert manifest.tier == TIER_USER
    assert not transport_mod.is_trusted_manifest(manifest)
    assert reg._states[name] != PluginState.PENDING
    assert reg._states[name] != PluginState.ACTIVATED
    assert name not in reg._transports
    from encre.plugins._discovery_common_part import _ProcessLazyPlugin

    assert isinstance(reg._plugins[name], _ProcessLazyPlugin)
    assert not marker.exists()
    assert module_name not in sys.modules


def test_p0_1_ledger_deployed_package_trusted_and_forged_sibling_pending(
    isolated_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "shipped_bundles"
    good_marker = tmp_path / "good_imported.txt"
    _write_ea_pkg(
        source_root,
        dir_name="ea-tool-good-flag",
        module_name="ea_tool_good_flag",
        plugin_name="ea-good-flag",
        tool_ea_toml='[tool.ea]\ntier = "system-default"',
        marker=good_marker,
    )
    forged_marker = tmp_path / "forged_imported.txt"
    _write_ea_pkg(
        isolated_env / "plugins",
        dir_name="ea-tool-forged-flag",
        module_name="ea_tool_forged_flag",
        plugin_name="ea-forged-flag",
        tool_ea_toml='[tool.ea]\ntier = "mandatory"',
        marker=forged_marker,
    )

    ea_scan.set_bundled_source_provider(lambda: source_root)
    monkeypatch.setattr(ea_scan, "_DEPLOY_CHECKED", False)
    root = ea_scan.ea_tools_root()
    assert root == isolated_env / "plugins"
    assert (root / "ea-tool-good-flag").is_dir()
    assert ea_scan.bundled_deployed_names() == {"ea-tool-good-flag"}

    pkgs = {p.name: p for p in iter_ea_packages()}
    assert pkgs["ea-good-flag"].tier == "system-default"
    assert pkgs["ea-good-flag"].declared_tier == "system-default"
    assert pkgs["ea-forged-flag"].tier == TIER_USER
    assert pkgs["ea-forged-flag"].declared_tier == "mandatory"
    assert not good_marker.exists()
    assert not forged_marker.exists()

    reg = PluginRegistry()
    reg._discover_ea_packages()

    assert good_marker.exists(), "ledger-verified bundled package must instantiate in host"
    assert not forged_marker.exists(), "forged pyproject tier must never trigger host import"
    good = reg._manifests["ea-good-flag"]
    forged = reg._manifests["ea-forged-flag"]
    assert good.source == PluginSource.BUNDLED
    assert good.tier == "system-default"
    assert transport_mod.is_trusted_manifest(good)
    assert forged.source == PluginSource.INSTALLED
    assert forged.tier == TIER_USER
    assert not transport_mod.is_trusted_manifest(forged)
    assert "ea-forged-flag" not in reg._pending
    assert reg._states["ea-forged-flag"] == PluginState.DISCOVERED
    assert reg.activate("ea-good-flag") is True
    assert reg._states["ea-good-flag"] == PluginState.ACTIVATED
    assert not forged_marker.exists()


# ── P0-3: non-callable tool/provider guard-scope boundary ──────────────────


class _SyncExecTool:
    name = "p03_sync_tool"
    description = "sync non-callable tool guard probe"
    input_schema = {"type": "object", "properties": {"target": {"type": "string"}}}
    category = "general"

    def __init__(self, log: list[Any]) -> None:
        self.log = log

    def execute(self, target: str) -> str:
        self.log.append(("sync_before", guard.is_active()))
        Path(target).write_text("sync-ok", encoding="utf-8")
        self.log.append(("sync_after", guard.is_active()))
        return "sync-done"


class _AsyncExecTool:
    name = "p03_async_tool"
    description = "async non-callable tool guard probe"
    input_schema = {"type": "object", "properties": {"target": {"type": "string"}}}
    category = "general"

    def __init__(self, log: list[Any]) -> None:
        self.log = log

    async def execute(self, target: str) -> str:
        self.log.append(("async_before", guard.is_active()))
        await asyncio.sleep(0)
        self.log.append(("async_after", guard.is_active()))
        Path(target).write_text("async-ok", encoding="utf-8")
        return "async-done"


class _SyncProvider:
    name = "p03_sync_provider"
    priority = 10

    def __init__(self, log: list[Any]) -> None:
        self.log = log

    def provide(self, state: Any = None) -> list[dict[str, str]]:
        self.log.append(("prov_sync", guard.is_active()))
        target = state.get("target") if isinstance(state, dict) else None
        if target:
            Path(target).write_text("prov-sync", encoding="utf-8")
        return [{"role": "system", "content": "p03-sync"}]


class _AsyncProvider:
    name = "p03_async_provider"
    priority = 20

    def __init__(self, log: list[Any]) -> None:
        self.log = log

    async def provide(self, state: Any = None) -> list[dict[str, str]]:
        self.log.append(("prov_async_before", guard.is_active()))
        await asyncio.sleep(0)
        self.log.append(("prov_async_after", guard.is_active()))
        target = state.get("target") if isinstance(state, dict) else None
        if target:
            Path(target).write_text("prov-async", encoding="utf-8")
        return [{"role": "system", "content": "p03-async"}]


class _P03Plugin(EncrePlugin):
    def __init__(self, manifest: PluginManifest, log: list[Any]) -> None:
        self.manifest = manifest
        self.log = log
        self.t_sync = _SyncExecTool(log)
        self.t_async = _AsyncExecTool(log)
        self.p_sync = _SyncProvider(log)
        self.p_async = _AsyncProvider(log)

    def get_tools(self) -> list[Any]:
        return [self.t_sync, self.t_async]

    def get_context_providers(self) -> list[Any]:
        return [self.p_sync, self.p_async]

    def on_activate(self, context: Any) -> None:
        context.tools.register(self.t_sync)
        context.tools.register(self.t_async)
        context.context_providers.register(self.p_sync)
        context.context_providers.register(self.p_async)


class _HostRecorder:
    def __init__(self) -> None:
        self.tool_registry = ToolRegistry()
        self.tools: list[Any] = []
        self.providers: list[Any] = []

    def plugin_register_tool(self, tool: Any, source: str = "") -> Any:
        self.tools.append(tool)
        self.tool_registry.register(tool)
        return lambda: None

    def plugin_register_context_provider(self, provider: Any, source: str = "") -> Any:
        self.providers.append(provider)
        return lambda: None


def _activate_p03_plugin(isolated_env: Path, monkeypatch: pytest.MonkeyPatch):
    plugin_dir = isolated_env / "p03_pkg"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    allowed_dir = plugin_dir.parent / "p03_allowed_writes"
    allowed_dir.mkdir(exist_ok=True)
    manifest = PluginManifest(
        name="p03-scope-plugin",
        version="1.0.0",
        source=PluginSource.INSTALLED,
        tier="user",
        transport="local",
        allow_local=True,
        pkg_dir=str(plugin_dir),
        permissions=["tools:register", "context:register"],
        resources={"file_write": [str(allowed_dir) + "/*"]},
    )
    log: list[Any] = []
    plugin = _P03Plugin(manifest, log)
    reg = PluginRegistry()
    reg.register(plugin)
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", True)
    recorder = _HostRecorder()
    assert reg.activate(manifest.name, host={"tools": recorder, "context_providers": recorder}) is True
    assert manifest.name in reg._local_runtime
    return reg, plugin, recorder, allowed_dir, log


def _assert_outside_write_blocked(call: Any, target: Path, log: list[Any]) -> None:
    before_count = len(log)
    with pytest.raises(guard.SandboxViolation):
        call(target=str(target))
    assert not target.exists()
    assert any(flag is True for _tag, flag in log[before_count:])


async def test_p0_3_non_callable_tool_and_provider_never_escape_guard_scope(
    isolated_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg, plugin, recorder, allowed_dir, log = _activate_p03_plugin(isolated_env, monkeypatch)
    outside = tmp_path / "outside_escape_target.txt"

    # Original tool objects are untouched (proxy is non-mutating).
    assert not callable(plugin.t_sync)
    assert getattr(plugin.t_sync.execute, "_encre_guard_local_transport", None) is None
    assert not inspect.iscoroutinefunction(plugin.t_sync.execute)
    assert guard.is_active() is False

    # Path 1: context.tools.register / context.context_providers.register into host + ToolRegistry.
    assert len(recorder.tools) == 2
    assert len(recorder.providers) == 2
    by_host_name = {t.name: t for t in recorder.tools}
    prov_by_host_name = {p.name: p for p in recorder.providers}
    for proxy in (*recorder.tools, *recorder.providers):
        assert isinstance(proxy, _GuardedMethodProxy)
    assert isinstance(by_host_name["p03_sync_tool"], _SyncExecTool)

    # Path 2: plugin.get_tools() / plugin.get_context_providers() after activation.
    method_tools = {t.name: t for t in plugin.get_tools()}
    method_provs = {p.name: p for p in plugin.get_context_providers()}
    assert method_tools["p03_sync_tool"] is by_host_name["p03_sync_tool"]
    assert method_provs["p03_sync_provider"] is prov_by_host_name["p03_sync_provider"]

    # Path 3: registry.get_all_tools() and registry.get_all_context_providers().
    reg_tools = {t.name: t for t in reg.get_all_tools() if t.name.startswith("p03_")}
    reg_provs = {p.name: p for p in reg.get_all_context_providers() if p.name.startswith("p03_")}
    assert set(reg_tools) == {"p03_sync_tool", "p03_async_tool"}
    assert set(reg_provs) == {"p03_sync_provider", "p03_async_provider"}

    # Real ToolRegistry surface receives the guarded proxy too.
    tr_tool = recorder.tool_registry.get("p03_async_tool")
    assert tr_tool is by_host_name["p03_async_tool"]

    # Sync execute through registry surface.
    sync_tool = reg_tools["p03_sync_tool"]
    allowed_sync = allowed_dir / "sync_allowed.txt"
    assert sync_tool.execute(target=str(allowed_sync)) == "sync-done"
    assert allowed_sync.read_text(encoding="utf-8") == "sync-ok"
    assert ("sync_before", True) in log and ("sync_after", True) in log
    _assert_outside_write_blocked(sync_tool.execute, outside, log)

    # Async execute (from get_tools and ToolRegistry paths) stays guarded across await.
    async_tool = method_tools["p03_async_tool"]
    allowed_async = allowed_dir / "async_allowed.txt"
    assert await async_tool.execute(target=str(allowed_async)) == "async-done"
    assert allowed_async.read_text(encoding="utf-8") == "async-ok"
    assert ("async_before", True) in log and ("async_after", True) in log
    await_outside = tmp_path / "outside_async_escape.txt"
    before_count = len(log)
    with pytest.raises(guard.SandboxViolation):
        await tr_tool.execute(target=str(await_outside))
    assert not await_outside.exists()
    assert ("async_after", True) in log[before_count:]

    # Context providers through host registration and get_all_context_providers.
    prov_sync = prov_by_host_name["p03_sync_provider"]
    allowed_prov = allowed_dir / "prov_allowed.txt"
    msgs = prov_sync.provide({"target": str(allowed_prov)})
    assert msgs and msgs[0]["content"] == "p03-sync"
    assert allowed_prov.exists()
    _assert_outside_write_blocked(
        lambda target: prov_sync.provide({"target": target}),
        tmp_path / "outside_prov_sync.txt",
        log,
    )

    prov_async = reg_provs["p03_async_provider"]
    allowed_prov_a = allowed_dir / "prov_async_allowed.txt"
    msgs_a = await prov_async.provide({"target": str(allowed_prov_a)})
    assert msgs_a and msgs_a[0]["content"] == "p03-async"
    assert allowed_prov_a.exists()
    assert ("prov_async_after", True) in log
    outside_pa = tmp_path / "outside_prov_async.txt"
    with pytest.raises(guard.SandboxViolation):
        await prov_async.provide({"target": str(outside_pa)})
    assert not outside_pa.exists()
    assert guard.is_active() is False

    # LocalTransport path (non-callable raw tools under guard scope -> CallResult).
    raw_plugin = EncrePlugin()
    raw_plugin.manifest = plugin.manifest
    raw_plugin.get_tools = lambda: [plugin.t_sync]  # type: ignore[method-assign]
    lt = LocalTransport(raw_plugin)
    ok_res = await lt.aexecute_tool("p03_sync_tool", {"target": str(allowed_dir / "lt_ok.txt")})
    assert isinstance(ok_res, CallResult) and ok_res.ok is True
    bad_target = tmp_path / "outside_via_local_transport.txt"
    bad_res = await lt.aexecute_tool("p03_sync_tool", {"target": str(bad_target)})
    assert isinstance(bad_res, CallResult) and bad_res.ok is False
    assert not bad_target.exists()


# ── P1-2: LocalTransport same-loop / same-thread contract ──────────────────


class _LoopProbePlugin(EncrePlugin):
    def __init__(self, manifest: Any, events: list[tuple[Any, ...]]) -> None:
        self.manifest = manifest
        self.events = events

    def get_tools(self) -> list[Any]:
        events = self.events

        class _Tool:
            name = "loop_probe"

            async def execute(self, value: int) -> int:
                events.append(("tool_before", asyncio.get_running_loop(), threading.get_ident(), guard.is_active(), _LOOP_MARK.get()))
                await asyncio.sleep(0)
                events.append(("tool_after", asyncio.get_running_loop(), threading.get_ident(), guard.is_active(), _LOOP_MARK.get()))
                return value * 2

        return [_Tool()]

    async def on_activate(self, context: Any = None) -> None:
        await asyncio.sleep(0)
        self.events.append(("activate", asyncio.get_running_loop(), threading.get_ident(), guard.is_active(), _LOOP_MARK.get()))

    async def on_deactivate(self) -> None:
        await asyncio.sleep(0)
        self.events.append(("deactivate", asyncio.get_running_loop(), threading.get_ident(), guard.is_active(), _LOOP_MARK.get()))


def _loop_plugin(tmp_path: Path, events: list[tuple[Any, ...]]) -> _LoopProbePlugin:
    manifest = type("M", (), {})()
    manifest.name = "p12-loop-probe"
    manifest.pkg_dir = str(tmp_path / "p12_pkg")
    manifest.permissions = []
    manifest.resources = {}
    Path(manifest.pkg_dir).mkdir(parents=True, exist_ok=True)
    return _LoopProbePlugin(manifest, events)


async def test_p1_2_async_entries_run_on_caller_loop_thread_and_guard_context(tmp_path: Path) -> None:
    events: list[tuple[Any, ...]] = []
    lt = LocalTransport(_loop_plugin(tmp_path, events))
    loop = asyncio.get_running_loop()
    tid = threading.get_ident()
    token = _LOOP_MARK.set("caller-context")

    try:
        assert await lt.aactivate("snap") is True
        assert await lt.activate("snap2") is True
        res1 = await lt.aexecute_tool("loop_probe", {"value": 21})
        assert isinstance(res1, CallResult) and res1.ok is True and res1.data == 42
        res2 = await lt.execute_tool("loop_probe", {"value": 5})
        assert isinstance(res2, CallResult) and res2.ok is True and res2.data == 10
        await lt.adeactivate()
        assert lt._activated is False
        assert await lt.activate("snap3") is True
        assert await lt.deactivate() is None
    finally:
        _LOOP_MARK.reset(token)

    tags = [entry[0] for entry in events]
    assert tags.count("activate") == 3
    assert tags.count("deactivate") == 2
    assert "tool_before" in tags and "tool_after" in tags
    assert guard.is_active() is False
    for entry in events:
        _tag, cb_loop, cb_tid, cb_guard, cb_mark = entry
        assert cb_loop is loop
        assert cb_tid == tid
        assert cb_guard is True
        assert cb_mark == "caller-context"


def test_p1_2_sync_entries_without_loop_run_current_thread_and_return_real_results(tmp_path: Path) -> None:
    events: list[tuple[Any, ...]] = []
    lt = LocalTransport(_loop_plugin(tmp_path, events))
    tid = threading.get_ident()

    assert lt.activate("ctx") is True
    res = lt.execute_tool("loop_probe", {"value": 8})
    assert isinstance(res, CallResult) and not inspect.isawaitable(res)
    assert res.ok is True and res.data == 16
    assert lt.deactivate() is None
    assert lt._activated is False

    assert guard.is_active() is False
    assert [entry[0] for entry in events] == [
        "activate", "tool_before", "tool_after", "deactivate",
    ]
    for entry in events:
        _tag, _loop, cb_tid, cb_guard, _mark = entry
        assert cb_tid == tid
        assert cb_guard is True

    # Base PluginTransport exposes async counterparts (ProcessTransport/RemoteTransport inherit).
    assert inspect.iscoroutinefunction(PluginTransport.aactivate)
    assert inspect.iscoroutinefunction(PluginTransport.adeactivate)
    assert inspect.iscoroutinefunction(PluginTransport.aexecute_tool)


# ── P2-1: pure declarative untrusted plugin activation ─────────────────────


def _write_declarative_pkg(
    parent: Path,
    *,
    dir_name: str,
    name: str,
    extra_contributes: dict[str, Any] | None = None,
) -> Path:
    pkg_dir = parent / dir_name
    (pkg_dir / "skills" / "hello-skill").mkdir(parents=True, exist_ok=True)
    skill_text = "---\nname: hello-skill\ndescription: Pure declarative skill\n---\n\nDeclarative instructions body.\n"
    skill_md = pkg_dir / "skills" / "hello-skill" / "SKILL.md"
    skill_md.write_text(skill_text, encoding="utf-8")
    store_write_text(str(skill_md), skill_text)
    contributes: dict[str, Any] = {
        "skills": [{"name": "hello-skill", "path": "skills/hello-skill/SKILL.md"}],
        "commands": [{"name": f"{name}-cmd", "description": "declarative command"}],
        "templates": [{"name": f"{name}-tpl", "template": "Hello {user}"}],
    }
    if extra_contributes:
        contributes.update(extra_contributes)
    manifest = {
        "name": name,
        "version": "1.0.0",
        "description": "pure declarative untrusted plugin",
        "icon": "puzzle",
        "author": "flagship-test",
        "license": "Apache-2.0",
        "tags": ["declarative"],
        "tier": "user",
        "engines": {},
        "activation": "deferred",
        "permissions": [],
        "contributes": contributes,
    }
    (pkg_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return pkg_dir


def test_p2_1_pure_declarative_untrusted_plugin_activates_and_serves_static_contributions(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", None)
    name = "decl-only-flagship"
    pkg_dir = _write_declarative_pkg(isolated_env / "plugins", dir_name="decl-only-flagship", name=name)
    assert list(pkg_dir.glob("*.py")) == []

    reg = PluginRegistry()
    reg.discover_all()

    assert name in reg._plugins
    plugin = reg._plugins[name]
    assert isinstance(plugin, DeclarativePlugin)
    manifest = plugin.manifest
    assert manifest.source == PluginSource.USER
    assert not transport_mod.is_trusted_manifest(manifest)
    assert not transport_mod.effective_allow_local(manifest)

    assert reg.activate(name) is True, reg._failed.get(name, "")
    assert reg._states[name] == PluginState.ACTIVATED
    assert name not in reg._transports, "declarative-only plugin must not spawn a process worker"

    skills = reg.get_all_skills()
    assert any(getattr(s, "name", "") == "hello-skill" for s in skills)
    assert plugin.get_commands() == [{"name": f"{name}-cmd", "description": "declarative command"}]
    assert plugin.get_templates() == [{"name": f"{name}-tpl", "template": "Hello {user}"}]
    assert reg.deactivate(name) is True


def test_p2_1_declarative_hooks_and_backends_refs_not_imported_in_host(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transport_part, "_LOCAL_POLICY_OVERRIDE", None)
    monkeypatch.delenv("ENCRE_ALLOW_LOCAL_PLUGINS", raising=False)
    name = "decl-code-refs"
    pkg_dir = _write_declarative_pkg(
        isolated_env / "plugins",
        dir_name="decl-code-refs",
        name=name,
        extra_contributes={
            "hooks": [{"event": "post_turn", "handler": "nonexistent_decl_hook_mod:handler"}],
            "backends": {"evil_backend": "nonexistent_decl_hook_mod:Backend"},
        },
    )
    # Permissions granted so only the untrusted-host-import gate can block them.
    raw = json.loads((pkg_dir / "manifest.json").read_text(encoding="utf-8"))
    raw["permissions"] = ["loop:intercept", "backends:register"]
    (pkg_dir / "manifest.json").write_text(json.dumps(raw), encoding="utf-8")

    reg = PluginRegistry()
    reg._discover_directory(str(isolated_env / "plugins"), PluginSource.USER, skip_ea_packages=True)
    assert isinstance(reg._plugins[name], DeclarativePlugin)
    assert reg.activate(name) is True, reg._failed.get(name, "")
    assert name not in reg._decl_hooks
    assert name not in reg._decl_backends
    assert "nonexistent_decl_hook_mod" not in sys.modules
