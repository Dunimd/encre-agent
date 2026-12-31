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

"""Anti-drift gate: sdk/backend/pluginapi.pyi is an exact mirror of runtime pluginapi.

A plugin author trusting the stubs must never hit:
* a name advertised in the .pyi that raises AttributeError / sdk_guard rejection
  at runtime (e.g. phantom PluginState / HomeChannel / fs.data_root), or
* a real public pluginapi name missing from the stubs, or
* wrong default values on ProcessTransport (isolation must default to True), or
* stale stubs shipped in sdk/dist/backend/.
"""


import ast
import inspect
from pathlib import Path

import pytest

import encre.pluginapi as pa
import encre.pluginapi.fs as pfs
from encre.pluginapi._resolver import SUBFACADE_NAMES

ROOT = Path(__file__).resolve().parents[2]
PYI_PATH = ROOT / "sdk" / "backend" / "pluginapi.pyi"
DIST_PYI = ROOT / "sdk" / "dist" / "backend" / "pluginapi.pyi"


def _parse_pyi() -> ast.Module:
    return ast.parse(PYI_PATH.read_text(encoding="utf-8"), filename=str(PYI_PATH))


def test_pyi_toplevel_exports_exactly_match_pluginapi_all() -> None:
    import encre_agent.gateway  # noqa: F401 - registers product gateway host sources
    import encre_agent.profile  # noqa: F401 - registers product profile host sources
    tree = _parse_pyi()
    subfacades = set(SUBFACADE_NAMES)
    public_defs: set[str] = set()
    declared_subs: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = node.name
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
            if name in subfacades:
                declared_subs.add(name)
                continue
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            for name in names:
                if name in subfacades:
                    declared_subs.add(name)
                elif not name.startswith("_"):
                    public_defs.add(name)
            continue
        else:
            continue
        if not name.startswith("_") and name not in subfacades:
            public_defs.add(name)

    expected = set(pa.__all__)
    assert not (public_defs - expected), f".pyi advertises phantom exports: {sorted(public_defs - expected)}"
    assert not (expected - public_defs), f".pyi missing real exports: {sorted(expected - public_defs)}"
    assert declared_subs == subfacades, (
        f"subfacade stubs mismatch: missing={sorted(subfacades - declared_subs)}, "
        f"extra={sorted(declared_subs - subfacades)}"
    )
    for name in pa.__all__:
        assert getattr(pa, name, None) is not None


def test_pyi_fs_facade_members_exactly_match_runtime_fs() -> None:
    tree = _parse_pyi()
    fs_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_FsApi")
    members: set[str] = set()
    for item in fs_cls.body:
        if isinstance(item, ast.FunctionDef) and not item.name.startswith("_"):
            members.add(item.name)
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            if not item.target.id.startswith("_"):
                members.add(item.target.id)
    expected = set(pfs.__all__)
    assert members == expected, f"_FsApi drift: extra={sorted(members - expected)}, missing={sorted(expected - members)}"

    # atomic_write only accepts bytes on runtime fs; stub must not claim str works.
    aw = next(n for n in fs_cls.body if isinstance(n, ast.FunctionDef) and n.name == "atomic_write")
    data_arg = next(a for a in aw.args.args if a.arg == "data")
    assert isinstance(data_arg.annotation, ast.Name) and data_arg.annotation.id == "bytes"
    # Every fs export must resolve on the runtime facade.
    for name in expected:
        assert getattr(pfs, name, None) is not None


def test_pyi_transport_signatures_and_defaults_match_runtime() -> None:
    tree = _parse_pyi()
    proc_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ProcessTransport")
    init_fn = next(n for n in proc_cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")

    pos_names = [a.arg for a in init_fn.args.args if a.arg != "self"]
    kw_names = [a.arg for a in init_fn.args.kwonlyargs]
    all_names = pos_names + kw_names
    assert "require_isolation" in all_names and "allow_unisolated" in all_names

    # Map arg name -> default AST node (non-Ellipsis literals).
    defaults: dict[str, ast.AST] = {}
    pos_no_self = pos_names
    pos_defs = [d for d in init_fn.args.defaults if d is not None]
    for a_name, d_node in zip(pos_no_self[-len(pos_defs):] if pos_defs else [], pos_defs):
        defaults[a_name] = d_node
    for a_name, d_node in zip(kw_names, init_fn.args.kw_defaults):
        if d_node is not None:
            defaults[a_name] = d_node

    def _lit(node: ast.AST):
        if isinstance(node, ast.Constant):
            return node.value
        return "ELLIPSIS"

    assert _lit(defaults["require_isolation"]) is True
    assert _lit(defaults["allow_unisolated"]) is False

    real_sig = inspect.signature(pa.ProcessTransport.__init__)
    assert real_sig.parameters["require_isolation"].default is True
    assert real_sig.parameters["allow_unisolated"].default is False


def test_dist_backend_pyi_in_sync_with_source() -> None:
    if DIST_PYI.exists():
        assert DIST_PYI.read_bytes() == PYI_PATH.read_bytes(), (
            "sdk/dist/backend/pluginapi.pyi is stale; sync sdk/backend -> sdk/dist/backend"
        )


@pytest.mark.parametrize("example", sorted((ROOT / "sdk" / "backend" / "examples").glob("*.py")))
def test_sdk_examples_pass_sdk_guard_and_resolve_runtime_exports(example: Path) -> None:
    from encre.plugins.sdk_guard import scan_source

    source = example.read_text(encoding="utf-8")
    assert scan_source(str(example), source) == []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("encre.pluginapi"):
            base = pa
            if node.module != "encre.pluginapi":
                sub = node.module.split(".", 2)[2]
                base = getattr(pa, sub)
            for alias in node.names:
                if alias.name.startswith("_"):
                    pytest.fail(f"example imports private symbol {alias.name} from {node.module}")
                assert getattr(base, alias.name, None) is not None, (
                    f"{example.name} imports {node.module}.{alias.name} which does not exist at runtime"
                )
