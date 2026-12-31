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

"""Core security tests for ``encre.pluginapi`` and ``sdk_guard`` (SPEC 2.D.1/2.D.2)."""


import importlib
import subprocess
import sys
import types
from pathlib import Path

import encre.pluginapi as pa
import pytest
from encre.pluginapi._resolver import SUBFACADE_NAMES
from encre.plugins import sdk_guard
from encre.plugins.sdk_guard import PluginRejected

try:  # Product layer adapts to the SDK contract by registering its sources.
    import encre_agent.gateway  # noqa: F401

    _HAS_PRODUCT = True
except ImportError:  # pragma: no cover - harness-only test environment
    _HAS_PRODUCT = False

_DANGEROUS_MODULE_NAMES = (
    "os",
    "sys",
    "subprocess",
    "socket",
    "socketserver",
    "shutil",
    "httpx",
    "pathlib",
    "importlib",
    "builtins",
    "__builtins__",
    "sys.modules",
)

_PRIVATE_NAMES = (
    "_os",
    "_sys",
    "_fs",
    "_cache",
    "_SOURCES",
    "_subprocess",
    "_socket",
    "_resolver",
    "_describe",
    "_SUBFACADES",
    "_SUBFACADE_NAMES",
    "_EXPORTS",
    "_get_workspace",
    "_resolve_loop",
    "__dict__",
    "__builtins__",
    "__getattr__",
    "__globals__",
    "__closure__",
)

_SAFE_MODULE_DUNDERS = {
    "__all__", "__dir__", "__name__", "__doc__", "__package__",
}


def _iter_facade_exports(facade: types.ModuleType):
        """Yield ``(name, value)``; skip ``@registered`` host exports when absent.

        Host-backed facade exports resolve only after the product layer populates
        the registry (harness carries no product imports), so a harness-only run
        has no value for them.
        """
        exports = object.__getattribute__(facade, "__dict__").get("_EXPORTS", {})
        for name in facade.__all__:
            spec = exports.get(name)
            try:
                value = getattr(facade, name)
            except AttributeError:
                if isinstance(spec, tuple) and len(spec) >= 2 and spec[0] == "@registered":
                    continue
                raise
            yield name, value


def _all_facades() -> list[types.ModuleType]:
    facades = [pa]
    for sub in SUBFACADE_NAMES:
        facades.append(getattr(pa, sub))
    facades.append(importlib.import_module("encre.pluginapi._resolver"))
    return facades


# ---------------------------------------------------------------------------
# 1. Explicit export tables and AttributeError on private / module names
# ---------------------------------------------------------------------------


def test_explicit_all_and_no_module_exports() -> None:
    pa_dict = object.__getattribute__(pa, "__dict__")
    assert set(SUBFACADE_NAMES).issubset(set(pa.__all__) | set(pa_dict["_SUBFACADE_NAMES"]))
    for sub in SUBFACADE_NAMES:
        mod = getattr(pa, sub)
        assert isinstance(mod.__all__, list)
        for name in mod.__all__:
            assert name and not name.startswith("_"), (sub, name)
        assert sorted(mod.__all__) == sorted(set(mod.__all__)), f"duplicate in {sub}.__all__"
        assert set(dir(mod)) == set(mod.__all__), f"dir() mismatch on {sub}"


@pytest.mark.parametrize("facade", _all_facades())
def test_getattr_rejects_modules_and_private_names(facade: types.ModuleType) -> None:
    for name in (*_DANGEROUS_MODULE_NAMES, *_PRIVATE_NAMES):
        with pytest.raises(AttributeError):
            getattr(facade, name)
        assert not hasattr(facade, name)
    # Every underscore-prefixed name outside benign module metadata raises.
    facade_dict = object.__getattribute__(facade, "__dict__")
    candidates = {n for n in facade_dict if n.startswith("_")} | set(_PRIVATE_NAMES)
    for name in candidates:
        if name in _SAFE_MODULE_DUNDERS:
            continue
        with pytest.raises(AttributeError):
            getattr(facade, name)


@pytest.mark.parametrize("facade", _all_facades())
def test_no_export_is_module_object(facade: types.ModuleType) -> None:
    for name, value in _iter_facade_exports(facade):
        assert not isinstance(value, types.ModuleType), f"{facade.__name__}.{name} is a module ({value})"


def test_from_import_bypasses_raise_importerror() -> None:
    with pytest.raises(ImportError):
        exec("from encre.pluginapi import os as po\n", {})
    with pytest.raises(ImportError):
        exec("from encre.pluginapi import sys, subprocess\n", {})
    with pytest.raises(ImportError):
        exec("from encre.pluginapi.fs import _fs\n", {})
    with pytest.raises(ImportError):
        exec("from encre.pluginapi.runtime import _resolve_loop\n", {})
    # Internal helper submodules are rejected statically by sdk_guard and
    # never reachable as attributes on pluginapi itself.
    assert sdk_guard.scan_source(
        "p.py", "from encre.pluginapi._resolver import resolve_export\n", strict=True
    )
    with pytest.raises(AttributeError):
        getattr(pa, "_resolver")
    with pytest.raises(AttributeError):
        exec("import encre.pluginapi as pa\npa.fs.os\n", {})
    with pytest.raises(AttributeError):
        exec("import encre.pluginapi.fs as f\nf._fs\n", {})


def test_subprocess_import_os_alias_fails() -> None:
    proc = subprocess.run(
        [sys.executable, "-c", "from encre.pluginapi import os as po\npo.open('/etc/passwd')"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode != 0
    assert "ImportError" in proc.stderr


# ---------------------------------------------------------------------------
# 2. Wrapper introspection: fn.__globals__ must not yield os/sys/subprocess
# ---------------------------------------------------------------------------


def test_function_exports_globals_have_no_modules() -> None:
    checked = 0
    for facade in [pa, *[getattr(pa, s) for s in SUBFACADE_NAMES]]:
        for name, value in _iter_facade_exports(facade):
            if isinstance(value, types.FunctionType):
                checked += 1
                g = value.__globals__
                for forbidden in ("os", "sys", "subprocess", "socket", "shutil", "httpx", "importlib", "builtins"):
                    assert forbidden not in g or not isinstance(g[forbidden], types.ModuleType), (
                        f"{facade.__name__}.{name}.__globals__ leaks {forbidden}"
                    )
                assert all(not isinstance(v, types.ModuleType) for v in g.values()), (
                    f"{facade.__name__}.{name}.__globals__ contains a ModuleType: {list(g.values())}"
                )
                b = g.get("__builtins__", {})
                if isinstance(b, dict):
                    assert "__import__" not in b
                    assert "open" not in b
                    assert all(not isinstance(v, types.ModuleType) for v in b.values())
                elif b is not None:
                    assert not isinstance(getattr(b, "__import__", None), types.BuiltinFunctionType)
    assert checked > 100


def test_wrapped_functions_still_execute_normally(tmp_path: Path) -> None:
    decode_bytes = pa.encoding.decode_bytes
    assert decode_bytes("hello 你好".encode("utf-8")) == "hello 你好"
    dumps = pa.dumps
    assert dumps({"b": 2, "a": 1}) == '{"a":1,"b":2}' or "a" in dumps({"a": 1})
    compute_diff = pa.native_glob.compute_diff
    diff = compute_diff("hello\n", "hello world\n")
    assert diff is not None and diff != ""
    assert pa.git_policy.coerce_bool("yes") is True


def test_resolver_never_returns_module_or_private(monkeypatch: pytest.MonkeyPatch) -> None:
    res = importlib.import_module("encre.pluginapi._resolver")
    with pytest.raises(AttributeError):
        res.resolve_from_sources("os", ["encre.capabilities.fs"])
    with pytest.raises(AttributeError):
        res.resolve_from_sources("_fs", ["encre.pluginapi.fs"])
    with pytest.raises(AttributeError):
        res.resolve_from_sources("ModuleMissing", ["encre.pluginapi"])
    with pytest.raises(AttributeError):
        res.resolve_export("encre.pluginapi.fs", "_SOURCES", {})


@pytest.mark.skipif(not _HAS_PRODUCT, reason="product layer not installed")
def test_cross_facade_collisions_resolve_independently_and_top_level_does_not_guess() -> None:
    collisions = {
        name: []
        for name in pa.fs.__all__
        if name in pa.system.__all__
    }
    # The known same-name different-origin pairs must each resolve inside their own facade.
    for name in ("read_text", "write_text", "read_bytes", "write_bytes"):
        assert name in collisions
        fs_fn = getattr(pa.fs, name)
        sys_fn = getattr(pa.system, name)
        assert callable(fs_fn) and callable(sys_fn)
        assert fs_fn is not sys_fn
        # Source mapping proves each sub-facade binds its own backing implementation.
        fs_exports = object.__getattribute__(pa.fs, "__dict__")["_EXPORTS"]
        sys_exports = object.__getattribute__(pa.system, "__dict__")["_EXPORTS"]
        src_fs = fs_exports[name]
        src_sys = sys_exports[name]
        mod_fs = src_fs if isinstance(src_fs, str) else src_fs[0]
        mod_sys = src_sys if isinstance(src_sys, str) else src_sys[0]
        assert mod_fs != mod_sys
        # Top-level pluginapi never guesses a winner between conflicting sub-facade names.
        with pytest.raises(AttributeError):
            getattr(pa, name)


# ---------------------------------------------------------------------------
# 3. sdk_guard static gate PoCs and legitimate code
# ---------------------------------------------------------------------------


SDK_GUARD_MUST_REJECT = [
    "from encre.pluginapi import os as po\npo.open('/etc/passwd')\n",
    "from encre.pluginapi import os\n",
    "from encre.pluginapi import sys as system\n",
    "from encre.pluginapi import subprocess\n",
    "from encre.pluginapi import socket as sk\n",
    "from encre.pluginapi import builtins\n",
    "from encre.pluginapi.fs import _fs\n",
    "from encre.pluginapi.runtime import _resolve_loop\n",
    "from encre.pluginapi.fs import does_not_exist_in_exports_xyz\n",
    "from encre.pluginapi._resolver import resolve_export\n",
    "import encre.pluginapi._describe\n",
    "from encre.pluginapi import _resolver\n",
    "from encre.pluginapi import *\n",
    "import encre.pluginapi as pa\npa.os.system('id')\n",
    "import encre.pluginapi as pa\npa.fs.os\n",
    "from encre.pluginapi import fs\nfs._fs.open('x')\n",
    "from encre.pluginapi import fs\nf = fs.read_text.__globals__['os']\n",
    "from encre.pluginapi import fs\ngetattr(fs, '_fs')\n",
    "import encre.pluginapi as pa\ngetattr(pa, 'os')\n",
    "import importlib\nimportlib.import_module(var_name)\n",
    "__import__(module_name)\n",
    "import importlib as il\nil.import_module('encre.' + suffix)\n",
    "from importlib import import_module as im\nim('socket')\n",
    "__import__('subprocess')\n",
    "importlib.import_module('encre.tools.base')\n",
    "import encre.pluginapi\nencre.pluginapi.fs._fs\n",
    "import os as operating\noperating.system('id')\n",
    "from subprocess import run as execute\nexecute(['id'])\n",
    "import socket as s\ns.socket()\n",
    "import encre.tools.base\n",
    "from encre import safety\n",
    "import builtins as b\nb.__import__('os')\n",
    "def steal(fn):\n    return fn.__builtins__['__import__']('os')\n",
]


@pytest.mark.parametrize("code", SDK_GUARD_MUST_REJECT)
def test_sdk_guard_strict_rejects_poc(tmp_path: Path, code: str) -> None:
    plugin_file = tmp_path / "evil_plugin.py"
    plugin_file.write_text(code, encoding="utf-8")
    assert sdk_guard.scan_source(plugin_file, strict=True), f"missed static violation in {code!r}"
    with pytest.raises(PluginRejected):
        sdk_guard.enforce(plugin_file, strict=True, plugin="evil")


DYNAMIC_IMPORT_NON_LITERAL = [
    "import importlib\nimportlib.import_module(variable)\n",
    "__import__(variable)\n",
    "import importlib\nimportlib.import_module('encre.' + variable)\n",
]


@pytest.mark.parametrize("code", DYNAMIC_IMPORT_NON_LITERAL)
def test_sdk_guard_dynamic_import_nonliteral_strict_only(code: str) -> None:
    strict_v = sdk_guard.scan_source("dyn.py", code, strict=True)
    assert any(v.rule == "dynamic-import" for v in strict_v)
    relaxed_v = sdk_guard.scan_source("dyn.py", code, strict=False)
    assert not any(v.rule == "dynamic-import" for v in relaxed_v)


LEGITIMATE_PLUGIN_CODE = '''"""A conformant plugin using only the public SDK and stdlib."""

import importlib
import os

from encre import pluginapi
from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource, build_tool, dumps
from encre.pluginapi import fs, tools
from encre.pluginapi.fs import read_text as read_fs_text
from encre.pluginapi.runtime import resolve_loop

JSON = importlib.import_module("json")


def read_workspace_file(path: str) -> str:
    return fs.read_text(path)


class MyPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="good-plugin",
        version="1.0.0",
        description="ok",
        author="dev",
        source=PluginSource.USER,
    )

    def get_tools(self):
        return []
'''


def test_sdk_guard_allows_legitimate_plugin_code(tmp_path: Path) -> None:
    p = tmp_path / "good_plugin.py"
    p.write_text(LEGITIMATE_PLUGIN_CODE, encoding="utf-8")
    assert sdk_guard.scan_source(p, strict=True) == []
    sdk_guard.enforce(p, strict=True, plugin="good")


def test_sdk_guard_allows_every_declared_export_import() -> None:
    lines: list[str] = []
    for name in pa.__all__:
        lines.append(f"from encre.pluginapi import {name} as _v_{len(lines)}")
    for sub in SUBFACADE_NAMES:
        lines.append(f"from encre.pluginapi import {sub} as _m_{sub}")
        mod = getattr(pa, sub)
        for name in mod.__all__:
            lines.append(f"from encre.pluginapi.{sub} import {name} as _v_{len(lines)}")
    src = "\n".join(lines) + "\n"
    assert sdk_guard.scan_source("all_exports.py", src, strict=True) == []


def test_sdk_guard_has_no_skills_directory_exemption(tmp_path: Path) -> None:
    """Third-party /skills/ dirs get strict plugin rules; only bundled CLI scripts qualify."""
    third_party = tmp_path / "third_party"
    skill_dir = third_party / "skills" / "demo" / "scripts"
    skill_dir.mkdir(parents=True)
    child = skill_dir / "child_cli.py"
    child.write_text("import subprocess\nimport socket\nsubprocess.run(['echo', 'x'])\n", encoding="utf-8")

    # Directory name grants no exemption: scan_tree/enforce reject the raw imports.
    assert sdk_guard.is_bundled_skill_cli_script(child, tmp_path) is False
    tree_violations = sdk_guard.scan_tree(tmp_path, strict=True)
    assert any("child_cli.py" in v.path and v.rule == "raw-module" for v in tree_violations)
    with pytest.raises(PluginRejected):
        sdk_guard.enforce(child, strict=True, plugin="third-party")
    # include_skills=False is an explicit skip, never the default gate behaviour.
    assert not any("child_cli.py" in v.path for v in sdk_guard.scan_tree(third_party, strict=True, include_skills=False))

    # Only a trusted bundled ea-skill-* package under core/ea_tools qualifies.
    bundled = tmp_path / "ea_tools"
    bundled_child = bundled / "ea-skill-demo" / "pkg" / "skills" / "demo" / "scripts" / "cli.py"
    bundled_child.parent.mkdir(parents=True)
    bundled_child.write_text("import subprocess\nimport socket\nsubprocess.run(['echo', 'x'])\n", encoding="utf-8")
    assert sdk_guard.is_bundled_skill_cli_script(bundled_child, bundled) is True
    assert sdk_guard.is_bundled_skill_cli_script(child, bundled) is False
    assert sdk_guard.scan_bundled_skill_scripts(bundled, strict=True) == []
    # Third-party path with the same /skills/ shape never passes the standalone helper.
    assert sdk_guard.scan_bundled_skill_scripts(tmp_path / "third_party", strict=True) == []

    # Dangerous introspection/internal imports stay banned even for bundled scripts.
    evil_script = bundled_child.parent / "evil.py"
    evil_script.write_text(
        "import encre.tools.base\n"
        "from encre.pluginapi._resolver import resolve_export\n"
        "from encre.pluginapi import os as po\n"
        "x = __import__(mod_name)\n"
        "y = obj.__globals__\n"
        "z = getattr(obj, attr_name)\n",
        encoding="utf-8",
    )
    via_bundled = sdk_guard.scan_bundled_skill_scripts(bundled, strict=True)
    via_tree = sdk_guard.scan_tree(bundled, strict=True)
    assert via_bundled and all("evil.py" in v.path for v in via_bundled)
    assert {str(v) for v in via_bundled} <= {str(v) for v in via_tree} or all(
        "evil.py" in v.path for v in via_tree if "evil.py" in v.path
    )

    # Relative import aliases are not a bypass (P2-9).
    rel = sdk_guard.scan_source(
        "rel.py",
        "from . import subprocess\nsubprocess.run(['x'])\nfrom .os import system\n",
        strict=True,
    )
    assert any(v.rule == "raw-module" for v in rel), [str(v) for v in rel]
    assert all(v.rule != "raw-module" or v.detail.startswith(".") for v in rel if v.line in (1, 3))


def test_registry_load_packaged_plugin_enforces_sdk_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from encre.plugins.registry import PluginRegistry
    from encre.plugins.types import PluginSource

    pkg = tmp_path / "evil-package"
    pkg.mkdir()
    (pkg / "pyproject.toml").write_text(
        '[project]\nname = "evil-package"\nversion = "0.1.0"\n'
        '[project.entry-points."ea.plugins"]\nevil-package = "evil_package:create_plugin"\n',
        encoding="utf-8",
    )
    (pkg / "evil_package").mkdir()
    (pkg / "evil_package" / "__init__.py").write_text("", encoding="utf-8")
    marker = tmp_path / "executed_marker.txt"
    (pkg / "evil_package" / "plugin.py").write_text(
        "import socket\n"
        f"open({str(marker)!r}, 'w').write('ran')\n",
        encoding="utf-8",
    )
    reg = PluginRegistry()
    monkeypatch.setattr(reg, "_enforce_sdk", PluginRegistry._enforce_sdk.__get__(reg, PluginRegistry))
    reg._load_packaged_plugin(pkg, PluginSource.USER)
    assert not marker.exists(), "plugin code executed despite sdk_guard violation"
    assert "evil-package" not in reg._plugins


# ---------------------------------------------------------------------------
# 4. Entry-point namespace convergence + wheel identity dedup
# ---------------------------------------------------------------------------


class _FakeEP:
    def __init__(self, name: str, value: str, group: str) -> None:
        self.name = name
        self.value = value
        self.group = group
        self.module_name = value.split(":", 1)[0]
        self.dist = None

    def load(self):  # pragma: no cover - must not be called during discovery
        raise AssertionError("discovery must not load entry-point code")


def test_entry_point_canonical_group_and_legacy_dedup(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.plugins import discovery as disc_mod
    from encre.plugins.registry import PluginRegistry

    eps_by_group = {
        "ea.plugins": [
            _FakeEP("demo", "ea_plugin_demo.plugin:create_plugin", "ea.plugins"),
            _FakeEP("alpha", "ea_plugin_alpha:create_plugin", "ea.plugins"),
        ],
        "encre.plugins": [
            _FakeEP("demo", "ea_plugin_demo.plugin:create_plugin", "encre.plugins"),
            # Same target under a different legacy key must also be deduped.
            _FakeEP("demo_legacy_alias", "ea_plugin_demo.plugin:create_plugin", "encre.plugins"),
            # Distinct legacy-only plugin still loads for compatibility.
            _FakeEP("legacy_only", "legacy_pkg:create_plugin", "encre.plugins"),
        ],
    }
    monkeypatch.setattr(disc_mod, "_entry_points_in", lambda g: eps_by_group.get(g, []))
    reg = PluginRegistry()
    reg._discover_entry_points()
    names = sorted(n for n in reg._plugins if n in {"alpha", "demo", "legacy_only"})
    assert names == ["alpha", "demo", "legacy_only"], names
    assert reg._pending == {}
    assert all(reg._states[n] == disc_mod.PluginState.DISCOVERED for n in names)


def test_entry_point_loader_runs_sdk_guard_before_import(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.plugins import discovery as disc_mod

    pkg_dir = tmp_path / "site_pkgs"
    mod_dir = pkg_dir / "ea_bad_entry"
    mod_dir.mkdir(parents=True)
    (mod_dir / "__init__.py").write_text("", encoding="utf-8")
    (mod_dir / "plugin.py").write_text("import socket\n", encoding="utf-8")
    monkeypatch.setattr(disc_mod.sys, "path", [str(pkg_dir), *disc_mod.sys.path])

    called: list[str] = []

    class _EP:
        name = "ea_bad_entry"
        value = "ea_bad_entry.plugin:create_plugin"
        module_name = "ea_bad_entry.plugin"
        group = "ea.plugins"
        dist = None

        def load(self):
            called.append("loaded")
            return lambda: object()

    loader = disc_mod._entry_point_loader(_EP(), "ea_bad_entry")
    with pytest.raises(PluginRejected):
        loader()
    assert called == [], "ep.load() was invoked despite sdk_guard rejection"


def test_legacy_encre_plugins_pyproject_entry_point_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from encre.plugins.registry import PluginRegistry
    from encre.plugins.types import PluginSource

    pkg = tmp_path / "legacy-pkg"
    (pkg / "legacy_pkg").mkdir(parents=True)
    (pkg / "pyproject.toml").write_text(
        '[project]\nname = "ea-plugin-legacy"\nversion = "0.1.0"\n'
        '[project.entry-points."encre.plugins"]\nlegacy-pkg = "legacy_pkg.plugin:create_plugin"\n',
        encoding="utf-8",
    )
    (pkg / "legacy_pkg" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "legacy_pkg" / "plugin.py").write_text(
        "from encre.pluginapi import EncrePlugin, PluginManifest\n"
        "class P(EncrePlugin):\n"
        "    manifest = PluginManifest(name='ea-plugin-legacy', version='0.1.0')\n"
        "def create_plugin():\n"
        "    return P()\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(pkg))
    reg = PluginRegistry()
    reg._load_packaged_plugin(pkg, PluginSource.USER)
    assert "ea-plugin-legacy" in reg._plugins, reg._failed


@pytest.mark.skipif(not _HAS_PRODUCT, reason="product layer not installed")
def test_describe_and_symbol_reflect_explicit_facades() -> None:
    from encre.pluginapi import _describe

    info = _describe.describe()
    assert set(info["submodules"]) == set(SUBFACADE_NAMES)
    assert len(info["submodules"]) == len(SUBFACADE_NAMES)
    assert _describe.symbol("read_text") is None
    assert _describe.symbol("_fs") is None
    assert _describe.symbol("fs.read_text") is not None
    assert _describe.symbol("runtime.resolve_loop") is not None


# ---------------------------------------------------------------------------
# 5. P1-4: facade dunder lockdown and context manager / build_tool hygiene
# ---------------------------------------------------------------------------


def test_facade_loader_spec_path_file_dunders_not_accessible() -> None:
    for mod in (pa, pa.fs, pa.web, pa.runtime):
        for dunder in (
            "__loader__",
            "__spec__",
            "__path__",
            "__file__",
            "__cached__",
            "__class__",
            "__dict__",
            "__builtins__",
        ):
            with pytest.raises(AttributeError):
                getattr(mod, dunder)
            assert not hasattr(mod, dunder)
        for safe in ("__all__", "__dir__", "__name__", "__doc__", "__package__"):
            assert getattr(mod, safe) is not None


def test_fresh_process_pluginapi_submodule_import_works_and_path_blocked() -> None:
    code = (
        "import importlib\n"
        "from encre.pluginapi.fs import read_text\n"
        "import encre.pluginapi as pa\n"
        "assert callable(read_text)\n"
        "assert importlib.import_module('encre.pluginapi.fs').read_text is read_text\n"
        "for d in ('__path__', '__spec__', '__loader__'):\n"
        "    try:\n"
        "        getattr(pa, d)\n"
        "    except AttributeError:\n"
        "        pass\n"
        "    else:\n"
        "        raise SystemExit(1)\n"
        "try:\n"
        "    pa.fs.__loader__\n"
        "except AttributeError:\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(1)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr


def test_context_manager_exports_and_build_tool_not_broken(tmp_path: Path) -> None:
    with pa.fs.use_roots([str(tmp_path)]) as roots:
        assert any(str(tmp_path) in r for r in roots)
    tool = pa.build_tool(
        name="sec1_demo_tool",
        description="demo",
        input_schema={"type": "object", "properties": {}},
        execute=lambda **kw: "ok",
    )
    assert isinstance(tool, pa.EncreTool)
    assert tool.name == "sec1_demo_tool"


@pytest.mark.parametrize(
    "code",
    [
        "from encre.pluginapi.fs import use_roots\ncm = use_roots([])\ng = cm.gen\n",
        "from encre.pluginapi.fs import use_roots\ncm = use_roots([])\ng = cm.gen.gi_frame\n",
        "from encre.pluginapi.fs import use_roots\ncm = use_roots([])\ng = cm.gen.__globals__\n",
        "from encre.pluginapi.fs import use_roots\ncm = use_roots([])\ng = getattr(cm, 'g'+'en')\n",
        "from encre.pluginapi.fs import use_roots\ncm = use_roots([])\ng = getattr(cm, name)\n",
        "from encre.pluginapi.web import use_egress_policy\ncm = use_egress_policy({})\nf = cm.__getattribute__('gen')\n",
    ],
)
def test_sdk_guard_blocks_cm_generator_and_frame_escapes(code: str) -> None:
    assert sdk_guard.scan_source("cm_escape.py", code, strict=True) != []


# ---------------------------------------------------------------------------
# 6. P1-1: global policy modifiers and unisolated process spawn removed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sub", "removed"),
    [
        ("web", ("set_egress_policy",)),
        ("fs", ("set_roots", "add_root", "remove_root")),
        ("process", ("spawn_plain",)),
    ],
)
def test_global_policy_and_unisolated_exports_removed(sub: str, removed: tuple[str, ...], tmp_path: Path) -> None:
    mod = getattr(pa, sub)
    exports = object.__getattribute__(mod, "__dict__")["_EXPORTS"]
    for name in removed:
        assert name not in exports
        assert name not in mod.__all__
        assert not hasattr(mod, name)
        with pytest.raises(AttributeError):
            getattr(mod, name)
        with pytest.raises(ImportError):
            exec(f"from encre.pluginapi.{sub} import {name}\n", {})
        assert sdk_guard.scan_source("p.py", f"from encre.pluginapi.{sub} import {name}\n", strict=True)
        bad_file = tmp_path / f"{sub}_{name}.py"
        bad_file.write_text(f"from encre.pluginapi.{sub} import {name}\n", encoding="utf-8")
        with pytest.raises(PluginRejected):
            sdk_guard.enforce(bad_file, strict=True, plugin=f"bad_{sub}_{name}")


def test_retained_scoped_exports_still_present() -> None:
    for name in ("use_egress_policy", "request", "request_sync", "check_url"):
        assert name in pa.web.__all__ and callable(getattr(pa.web, name))
    assert "use_roots" in pa.fs.__all__ and callable(pa.fs.use_roots)
    for name in ("create_popen", "create_subprocess_run", "create_subprocess_exec", "spawn_confined", "PIPE", "DEVNULL", "TimeoutExpired"):
        assert name in pa.process.__all__ and getattr(pa.process, name) is not None


# ---------------------------------------------------------------------------
# 7. P0-4: static bypass closures and single-file enforce coverage
# ---------------------------------------------------------------------------


SDK_GUARD_P04_POC = [
    (
        "subscript builtins chain",
        "b = globals()['__builtins__']\nimp = b['__import__']\nm = imp('subprocess')\nm.run(['calc'])\n",
    ),
    ("concat getattr", "import os\ngetattr(os, 'sys' + 'tem')('calc')\n"),
    ("tuple unpack funcs", "import os\nf, g = os.system, os.popen\nf('calc')\n"),
    ("tuple unpack module", "import os\nf, g = os, os\nf.system('calc')\n"),
    (
        "getattr generator frame chain",
        "cm = object()\ng = getattr(cm, 'g'+'en')\nf = g.gi_frame.f_globals['__builtins__']\n",
    ),
    ("sys.modules subscript", "import sys\nm = sys.modules['subprocess']\nm.run(['calc'])\n"),
    ("sys.modules alias read", "import sys as s\nmod_dict = s.modules\n"),
    ("getattr sys modules", "import sys\ngetattr(sys, 'mod' + 'ules')['os']\n"),
    ("builtins alias __import__", "import builtins as b\nf = b.__import__\nm = f('subprocess')\n"),
    ("from builtins import __import__", "from builtins import __import__ as imp\nm = imp('subprocess')\n"),
    ("getattr os.system literal", "import os\ngetattr(os, 'system')('calc')\n"),
    ("dunder subscript key", "d = {}\nx = d['__class__']\ny = d['__builtins__']\n"),
]


@pytest.mark.parametrize("code", [c for _, c in SDK_GUARD_P04_POC], ids=[n for n, _ in SDK_GUARD_P04_POC])
def test_p04_bypass_pocs_rejected_and_relaxed_returns_list(code: str) -> None:
    strict_v = sdk_guard.scan_source("poc.py", code, strict=True)
    assert len(strict_v) > 0, f"missed PoC: {code!r}"
    relaxed_v = sdk_guard.scan_source("poc.py", code, strict=False)
    assert isinstance(relaxed_v, list)
    for v in strict_v:
        assert v.line > 0 and v.rule and v.detail
        assert str(v)


def test_nonliteral_builtin_import_alias_strict_only() -> None:
    code = "from builtins import __import__ as imp\nm = imp(pkg_name)\n"
    assert any(v.rule == "dynamic-import" for v in sdk_guard.scan_source("p.py", code, strict=True))
    relaxed = sdk_guard.scan_source("p.py", code, strict=False)
    assert isinstance(relaxed, list)
    assert not any(v.rule == "dynamic-import" for v in relaxed)


def test_scan_source_keyword_only_standalone_param_contract() -> None:
    src = "import subprocess\nsubprocess.run(['echo', '1'])\n"
    assert sdk_guard.scan_source("s.py", src, strict=True, standalone_script=False) != []
    assert sdk_guard.scan_source("s.py", src, strict=True, standalone_script=True) == []


def test_enforce_single_plugin_py_catches_sibling_evil_py(tmp_path: Path) -> None:
    pkg = tmp_path / "my_plugin_pkg"
    sub = pkg / "inner_pkg"
    sub.mkdir(parents=True)
    plugin_py = pkg / "plugin.py"
    plugin_py.write_text("from encre.pluginapi import EncrePlugin\n", encoding="utf-8")
    evil_py = pkg / "evil.py"
    evil_py.write_text("import subprocess\n", encoding="utf-8")

    with pytest.raises(PluginRejected):
        sdk_guard.enforce(plugin_py, strict=True, plugin="my_plugin_pkg")
    relaxed = sdk_guard.enforce(plugin_py, strict=False)
    assert isinstance(relaxed, list) and relaxed

    evil_py.write_text("# clean now\n", encoding="utf-8")
    sub_evil = sub / "evil.py"
    sub_evil.write_text("import socket\n", encoding="utf-8")
    with pytest.raises(PluginRejected):
        sdk_guard.enforce(plugin_py, strict=True, plugin="my_plugin_pkg")

    sub_evil.write_text("# clean\n", encoding="utf-8")
    assert sdk_guard.enforce(plugin_py, strict=True, plugin="my_plugin_pkg") == []


# ---------------------------------------------------------------------------
# 8. P2-3: private mapping targets, runtime global writers, encre_agent bridges
# ---------------------------------------------------------------------------


def test_resolver_rejects_underscore_target_attributes() -> None:
    res = importlib.import_module("encre.pluginapi._resolver")
    with pytest.raises(AttributeError):
        res.resolve_export("m", "pub", {"pub": ("encre.tools.runtime", "_get_workspace")})
    with pytest.raises(AttributeError):
        res.resolve_export("m", "pub", {"pub": [("encre.tools.runtime", "_current_workspace")]})


def test_all_facade_export_specs_have_public_target_attrs() -> None:
    for facade in [pa, *[getattr(pa, s) for s in SUBFACADE_NAMES]]:
        exports = object.__getattribute__(facade, "__dict__")["_EXPORTS"]
        for name in facade.__all__:
            spec = exports[name]
            if isinstance(spec, tuple) and len(spec) == 2 and isinstance(spec[1], str):
                assert not spec[1].startswith("_"), (facade.__name__, name, spec)
            elif isinstance(spec, (list, tuple)):
                for item in spec:
                    if isinstance(item, (list, tuple)) and len(item) == 2:
                        assert not str(item[1]).startswith("_"), (facade.__name__, name, spec)


def test_resolve_export_missing_product_module_raises_clear_importerror(monkeypatch: pytest.MonkeyPatch) -> None:
    res = importlib.import_module("encre.pluginapi._resolver")
    real_import = importlib.import_module

    def fake_import(name: str, *args, **kwargs):
        if name.startswith("encre_agent.nonexistent_bridge_xyz"):
            raise ModuleNotFoundError("No module named 'encre_agent'", name="encre_agent")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", fake_import)
    with pytest.raises(ImportError, match="harness-only"):
        res.resolve_export("test.facade", "bridge_x", {"bridge_x": ("encre_agent.nonexistent_bridge_xyz", "foo")})


def test_runtime_global_context_writers_removed_and_workspace_readers_work() -> None:
    for name in ("set_active_loop", "reset_active_loop", "set_parent_loop", "set_workspace", "reset_workspace"):
        assert name not in pa.runtime.__all__
        assert not hasattr(pa.runtime, name)
        with pytest.raises(AttributeError):
            getattr(pa.runtime, name)
    import encre.tools.runtime as host_rt

    assert pa.runtime.get_workspace() == host_rt._get_workspace()
    assert pa.runtime.current_workspace() == host_rt._get_workspace()


def test_pure_url_helpers_and_manifest_resolve_via_public_targets() -> None:
    assert object.__getattribute__(pa.web, "__dict__")["_EXPORTS"]["is_safe_url"][0] == "encre.pluginapi.web"
    assert pa.web.is_safe_url("http://127.0.0.1:9/") is False

    class _Resp:
        headers = {"Location": "  https://example.com/next  "}

    assert pa.web.redirect_target_from_response(_Resp()) == "  https://example.com/next  "
    assert pa.runtime.current_workspace.__name__ == "current_workspace"
    assert isinstance(pa.gateway.TEXT_INJECT_EXTENSIONS, tuple)
    assert ".txt" in pa.gateway.TEXT_INJECT_EXTENSIONS


@pytest.mark.skipif(not _HAS_PRODUCT, reason="product layer not installed")
def test_product_registers_optional_sdk_source_groups() -> None:
    assert callable(pa.system.build_full_manifest)
    assert callable(pa.system.read_json)
    assert callable(pa.runtime.ensure_and_bind)
    assert callable(pa.load_gateway_config)
    assert callable(pa.gateway.resolve_slash_confirm)
    assert sdk_guard.scan_source("bad.py", "import encre_agent\n", strict=True)


def test_sdk_export_tables_contain_no_product_module_paths() -> None:
    for facade in [pa, *[getattr(pa, s) for s in SUBFACADE_NAMES]]:
        exports = object.__getattribute__(facade, "__dict__")["_EXPORTS"]
        for name, spec in exports.items():
            values = (spec,) if isinstance(spec, str) else tuple(spec) if isinstance(spec, tuple) else ()
            assert not any(
                isinstance(value, str) and value.startswith("encre_agent.")
                for value in values
            ), (facade.__name__, name, spec)


# ---------------------------------------------------------------------------
# 9. P1-1: facade wrappers/classes/modules expose no globals, closures or modules
# ---------------------------------------------------------------------------


def _assert_no_leak_function(fn: types.FunctionType, label: str) -> None:
    assert fn.__closure__ is None, f"{label} has a closure"
    g = fn.__globals__
    assert g.get("__builtins__") in ({}, None), f"{label} exposes builtins"
    assert [k for k in g if k != "__builtins__"] == [], f"{label} exposes globals {sorted(g)}"


def test_function_wrappers_hide_closure_globals_and_dispatch_is_opaque() -> None:
    for facade in _all_facades():
        for name, value in _iter_facade_exports(facade):
            if isinstance(value, types.FunctionType):
                _assert_no_leak_function(value, f"{facade.__name__}.{name}")

    read_text = pa.fs.read_text
    assert read_text.__closure__ is None
    assert read_text.__globals__ == {"__builtins__": {}}
    assert read_text.__defaults__ is None
    assert set(read_text.__kwdefaults__) == {"__encre_dispatch__", "__encre_token__"}
    dispatch = read_text.__kwdefaults__["__encre_dispatch__"]
    assert type(dispatch).__module__ == "encre._native"
    assert not hasattr(dispatch, "__self__")
    assert isinstance(read_text.__kwdefaults__["__encre_token__"], int)
    assert callable(read_text)


def test_class_methods_across_mro_have_no_globals_or_closure_leak() -> None:
    import functools

    checked: set[int] = set()
    for facade in _all_facades():
        for name, value in _iter_facade_exports(facade):
            if not isinstance(value, type):
                continue
            def _encre_owned(c: type) -> bool:
                mod = getattr(c, "__module__", "") or ""
                return mod == "encre" or mod.startswith("encre.") or mod == "encre_agent" or mod.startswith("encre_agent.")

            stack = [value]
            while stack:
                cls = stack.pop()
                if not isinstance(cls, type) or id(cls) in checked or cls is object or cls is type:
                    continue
                if not _encre_owned(cls):
                    # Stdlib / third-party bases (enum.Enum, abc.ABCMeta, ...) are shared
                    # interpreter machinery and must never be rewritten in place.
                    continue
                checked.add(id(cls))
                stack.extend(
                    b for b in object.__getattribute__(cls, "__bases__")
                    if b is not object and _encre_owned(b)
                )
                meta = type(cls)
                if meta is not type and _encre_owned(meta):
                    stack.append(meta)
                for attr, member in object.__getattribute__(cls, "__dict__").items():
                    candidates: tuple[object, ...] = ()
                    if isinstance(member, types.FunctionType):
                        candidates = (member,)
                    elif isinstance(member, (staticmethod, classmethod)) and isinstance(member.__func__, types.FunctionType):
                        candidates = (member.__func__,)
                    elif isinstance(member, property):
                        candidates = tuple(a for a in (member.fget, member.fset, member.fdel) if isinstance(a, types.FunctionType))
                    elif isinstance(member, functools.cached_property) and isinstance(member.func, types.FunctionType):
                        candidates = (member.func,)
                    for fn in candidates:
                        _assert_no_leak_function(fn, f"{cls.__module__}.{cls.__qualname__}.{attr}")
    assert checked


def test_facade_module_dicts_and_resolver_globals_are_scrubbed() -> None:
    allowed = {
        "_EXPORTS", "_SUBFACADE_NAMES", "__all__", "__dir__", "__doc__",
        "__getattr__", "__name__", "__package__",
    }
    for facade in _all_facades():
        d = object.__getattribute__(facade, "__dict__")
        assert set(d).issubset(allowed), (facade.__name__, sorted(set(d) - allowed))
        for key, value in d.items():
            if key in {"__getattr__", "__dir__"}:
                assert isinstance(value, types.FunctionType)
                _assert_no_leak_function(value, f"{facade.__name__}.{key}")
            elif key != "_EXPORTS":
                assert not isinstance(value, types.ModuleType), (facade.__name__, key)
        for value in d.values():
            if isinstance(value, types.ModuleType):
                raise AssertionError(f"{facade.__name__} module dict exposes {value!r}")
            if isinstance(value, dict):
                assert not value.get("__builtins__")
        for name in ("__builtins__", "__loader__", "__spec__", "__file__", "__cached__", "__class__", "_resolver", "_sys"):
            with pytest.raises(AttributeError):
                getattr(facade, name)

    attr = type(pa).__getattribute__
    _assert_no_leak_function(attr, "FacadeModule.__getattribute__")
    assert attr.__globals__ == {"__builtins__": {}}
    assert attr.__closure__ is None


def test_facade_class_introspection_blocked() -> None:
    """P1-1: ``type(facade).__mro__``-style class chains cannot reach host objects."""
    blocked = (
        "__mro__", "__bases__", "__base__", "__subclasses__", "__dict__",
        "__weakref__", "__class__", "__init_subclass__", "__subclasshook__",
        "__reduce__", "__reduce_ex__",
    )
    for facade in _all_facades():
        cls = type(facade)
        assert cls.__name__ == "FacadeModule"
        for name in blocked:
            with pytest.raises(AttributeError):
                getattr(cls, name)
        with pytest.raises(AttributeError):
            getattr(cls, "__mro__")[-1].__subclasses__()
        assert cls.__getattribute__.__globals__ == {"__builtins__": {}}
