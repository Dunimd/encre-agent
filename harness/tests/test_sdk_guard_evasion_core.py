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

"""Core static-bypass tests for P0-4 (subscript callees, __builtins__, attrgetter).

Every test operates purely on source strings or pytest ``tmp_path`` files and
never executes scanned code, touches the network, or imports ``encre_agent``.
"""


import sys
import sysconfig
from pathlib import Path

import pytest

from encre.plugins import _sdk_guard_ast, sdk_guard
from encre.plugins.sdk_guard import PluginRejected


# PoCs that must be rejected under BOTH strict plugin rules and strict
# standalone (/skills/) rules. Never executed -- scanned as text only.
EVASION_POCS: list[tuple[str, str]] = [
    ("subscript_dunder_import", '[__import__][0]("subprocess")'),
    ("subscript_import_internal", '[__import__][0]("encre.plugins.transport")'),
    ("subscript_eval_list", '[eval][0]("x = 1")'),
    ("builtins_subscript_compile", '[__builtins__][0]["compile"]("x=1", "<s>", "exec")'),
    ("join_key_builtins_subscript", 'k = "".join(["__im", "port__"]); [__builtins__][0][k]("os")'),
    ("bare_builtins_assign", "ns = __builtins__"),
    ("builtins_subscript_get", 'imp = __builtins__["__import__"]\nm = imp("subprocess")'),
    ("builtins_name_concat", 'x = __builtins__["__im" + "port__"]'),
    ("operator_attrgetter_closure_direct", 'import operator\noperator.attrgetter("__closure__")(fn)[0]'),
    ("operator_attrgetter_cell", 'from operator import attrgetter\nattrgetter("cell_contents")(cell)'),
    ("operator_attrgetter_globals", 'from operator import attrgetter as ag\nag("__globals__")(orig_fn)'),
    ("operator_alias_attrgetter", 'import operator as op\nop.attrgetter("__globals__")(fn)'),
    ("operator_methodcaller", 'import operator\noperator.methodcaller("__subclasses__")(type)'),
    ("operator_from_methodcaller_alias", 'from operator import methodcaller as mc\nmc("__globals__")'),
    ("getattr_operator_attrgetter", 'import operator\ngetattr(operator, "attrgetter")("__closure__")'),
    ("tuple_subscript_import", '(1, __import__)[1]("subprocess")'),
    ("dict_subscript_import", "{'m': __import__}['m']('subprocess')"),
    ("ternary_eval_callee", '(eval if flag else print)("x = 1")'),
    ("boolop_exec_callee", '(flag and exec or print)("x = 1")'),
    ("lambda_returning_import", '(lambda: __import__)()("subprocess")'),
    ("bare_eval_binding", 'f = eval\nf("x = 1")'),
    ("bare_compile_binding", 'f = compile\nf("x=1", "<s>", "exec")'),
    ("bare_import_binding", 'imp = __import__\nimp("subprocess")'),
    ("bare_globals_binding", "g = globals\ng()"),
    ("getattr_map_callback", 'list(map(getattr, objs, ["__globals__"]))'),
    ("getattr_bound_value", "g = getattr\ng(obj, name)"),
    ("subclasses_chain_full", "().__class__.__base__.__subclasses__()"),
    ("type_subclasses_call", "type(1).__subclasses__()"),
    ("base_attr_reference", "base = int.__base__"),
    ("traceback_tb_frame", "try:\n    pass\nexcept Exception as e:\n    fr = e.__traceback__.tb_frame"),
    ("traceback_tb_next", "try:\n    pass\nexcept Exception as e:\n    fr = e.__traceback__.tb_next"),
    ("closure_attr_direct", "cells = fn.__closure__"),
    ("code_attr_direct", "code_obj = fn.__code__"),
    ("builtins_import_alias_eval", 'import builtins as b\nb.eval("x = 1")'),
    ("builtins_import_eval_subscript", 'import builtins\nb = builtins\nb["eval"]("x = 1")'),
    ("getattr_builtins_eval_literal", 'import builtins\ngetattr(builtins, "eval")("x = 1")'),
    ("from_builtins_import_eval", 'from builtins import eval as e\ne("x = 1")'),
    ("from_builtins_import_import", 'from builtins import __import__ as imp\nm = imp("subprocess")'),
    ("legacy_builtin_module_import", 'from __builtin__ import eval as e\ne("1")'),
    ("dynamic_import_builtins_literal", '__import__("builtins")'),
    ("importlib_import_builtins_literal", 'import importlib\nimportlib.import_module("builtins")'),
    ("getattr_unknown_base_eval", 'getattr(obj, "eval")("x = 1")'),
    ("getattr_concat_eval", 'getattr(obj, "ev" + "al")("x = 1")'),
    ("getattr_join_closure_key", 'getattr(fn, "".join(["__closure", "__"]))'),
    ("dunder_subscript_globals", 'g = obj["__globals__"]'),
    ("folded_var_dunder_subscript", 'key = "__closure__"\nx = d[key]'),
]

# Raw filesystem primitives forbidden only for non-standalone strict plugins.
STRICT_ONLY_FS_POCS: list[tuple[str, str]] = [
    ("os_open_flags", 'import os\nfd = os.open("out.bin", os.O_WRONLY | os.O_CREAT)'),
    ("os_alias_open", 'import os as operating\nfd = operating.open("out.bin", 1)'),
    ("from_os_open_alias", 'from os import open as raw_open\nraw_open("out.bin", 1)'),
    ("os_symlink", 'import os\nos.symlink("a", "b")'),
    ("from_os_symlink", 'from os import symlink\nsymlink("a", "b")'),
    ("os_hard_link", 'import os\nos.link("a", "b")'),
    ("os_mknod", 'import os\nos.mknod("node")'),
    ("posix_open", 'import posix\nposix.open("out.bin", 1)'),
    ("nt_open_module", 'import nt\nnt.open("out.bin", 1)'),
    ("map_os_open_callback", 'import os\nlist(map(os.open, paths, flags))'),
    ("os_system_callback_map", 'import os\nlist(map(os.system, ["calc"]))'),
    ("os_popen_bare_ref", "import os\nfactory = os.popen"),
]

BENIGN_PLUGIN_SOURCES: list[tuple[str, str]] = [
    (
        "pluginapi_tool_pattern",
        "import json\n"
        "from encre.pluginapi import fs, web\n"
        "from encre.pluginapi.fs import read_text\n"
        "import importlib\n"
        "JSON = importlib.import_module('json')\n"
        "handlers = {'read': read_text}\n"
        "def handle(name, arg):\n"
        "    d = {'key': 'value'}\n"
        "    default = d.get('missing', 'fallback')\n"
        "    data = json.loads('{\"a\": 1}')\n"
        "    result = handlers[name](arg)\n"
        "    return result, default, data, d['key']\n"
        "async def run_async(fs, web):\n"
        "    text = fs.read_text('a.txt')\n"
        "    resp = await web.request('https://example.invalid')\n"
        "    return text, resp\n",
    ),
    (
        "class_dunder_name_and_attr_read",
        "class Box:\n"
        "    def __init__(self):\n"
        "        self.modules = {}\n"
        "    def label(self):\n"
        "        builtins_x = 1\n"
        "        name = self.__name__\n"
        "        return builtins_x, name, self.modules\n"
        "def public_get(obj):\n"
        "    return getattr(obj, 'name', None), getattr(getattr(obj, 'inner'), 'value')\n",
    ),
    (
        "dynamic_json_import_and_dispatch",
        "import importlib\n"
        "mod = importlib.import_module('json')\n"
        "registry = {'loads': mod.loads}\n"
        "def decode(name, payload):\n"
        "    return registry[name](payload)\n",
    ),
]

STANDALONE_BENIGN_SOURCES: list[tuple[str, str]] = [
    (
        "subprocess_run_cli",
        "import subprocess\nsubprocess.run(['echo', 'hello'], check=True)\n",
    ),
    (
        "urllib_urlopen_cli",
        "import urllib.request\nreq = urllib.request.urlopen('https://example.invalid', timeout=5)\n",
    ),
    (
        "skill_fs_and_action_map",
        "import os\n"
        "def run_a(arg):\n"
        "    fd = os.open('out.log', os.O_WRONLY | os.O_CREAT)\n"
        "    return fd, arg\n"
        "action_map = {'a': run_a}\n"
        "def main(name, arg):\n"
        "    return action_map[name](arg)\n",
    ),
]


def _ids(pairs: list[tuple[str, str]]) -> list[str]:
    return [item[0] for item in pairs]


def test_poc_corpus_is_nonempty_and_unique() -> None:
    codes = [code for _, code in EVASION_POCS]
    assert len(EVASION_POCS) >= 40
    assert len(set(codes)) == len(codes)
    assert all(code.strip() for code in codes)
    assert len(STRICT_ONLY_FS_POCS) >= 10


@pytest.mark.parametrize("code", [c for _, c in EVASION_POCS], ids=_ids(EVASION_POCS))
def test_evasion_pocs_rejected_in_strict_and_standalone(code: str) -> None:
    strict_v = sdk_guard.scan_source("plugin.py", code, strict=True)
    standalone_v = sdk_guard.scan_source("skill.py", code, strict=True, standalone_script=True)
    assert len(strict_v) > 0, f"missed in strict=True: {code!r}"
    assert len(standalone_v) > 0, f"missed in standalone_script=True: {code!r}"
    for item in (*strict_v, *standalone_v):
        assert item.line > 0 and item.rule and item.detail
        assert str(item)


@pytest.mark.parametrize("code", [c for _, c in EVASION_POCS + STRICT_ONLY_FS_POCS], ids=_ids(EVASION_POCS + STRICT_ONLY_FS_POCS))
def test_evasion_pocs_relaxed_returns_list(code: str) -> None:
    relaxed_v = sdk_guard.scan_source("relaxed.py", code, strict=False)
    assert isinstance(relaxed_v, list)
    for item in relaxed_v:
        assert isinstance(item, sdk_guard.SdkViolation)


@pytest.mark.parametrize("code", [c for _, c in STRICT_ONLY_FS_POCS], ids=_ids(STRICT_ONLY_FS_POCS))
def test_fs_and_raw_callback_pocs_strict_only(code: str) -> None:
    strict_v = sdk_guard.scan_source("plugin.py", code, strict=True)
    standalone_v = sdk_guard.scan_source("skill.py", code, strict=True, standalone_script=True)
    assert len(strict_v) > 0, f"strict plugin fs bypass missed: {code!r}"
    assert standalone_v == [], f"standalone script unexpectedly rejected: {standalone_v}"


@pytest.mark.parametrize("code", [c for _, c in BENIGN_PLUGIN_SOURCES], ids=_ids(BENIGN_PLUGIN_SOURCES))
def test_benign_plugin_sources_have_zero_strict_violations(code: str) -> None:
    assert sdk_guard.scan_source("good.py", code, strict=True) == []


@pytest.mark.parametrize("code", [c for _, c in STANDALONE_BENIGN_SOURCES], ids=_ids(STANDALONE_BENIGN_SOURCES))
def test_benign_skill_scripts_have_zero_standalone_violations(code: str) -> None:
    assert sdk_guard.scan_source("skills/run.py", code, strict=True, standalone_script=True) == []


@pytest.mark.parametrize(
    "attr",
    [
        "__closure__",
        "cell_contents",
        "__code__",
        "tb_frame",
        "__traceback__",
        "tb_next",
        "attrgetter",
        "methodcaller",
        "__base__",
        "__class__",
        "__subclasses__",
    ],
)
def test_forbidden_attrs_cover_introspection_and_operator_helpers(attr: str) -> None:
    assert attr in _sdk_guard_ast.FORBIDDEN_ATTRS
    assert sdk_guard.scan_source("p.py", f"v = obj.{attr}\n", strict=True) != []
    assert sdk_guard.scan_source("s.py", f"v = obj.{attr}\n", strict=True, standalone_script=True) != []


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ('"".join(["__im", "port__"])', "__import__"),
        ("'__clo' + 'sure__'", "__closure__"),
        ('"_".join(["a", "b"])', "a_b"),
        ("sep.join(['a', 'b'])", None),
    ],
)
def test_fold_str_join_and_concat(expr: str, expected: str | None) -> None:
    import ast

    node = ast.parse(expr, mode="eval").body
    assert _sdk_guard_ast._fold_str(node) == expected


def test_bare_getattr_value_reference_banned_but_direct_call_allowed() -> None:
    assert sdk_guard.scan_source("p.py", "f = getattr\nf(obj, 'x')", strict=True) != []
    assert sdk_guard.scan_source("p.py", "v = getattr(obj, 'name', None)\n", strict=True) == []


def test_enforce_sys_path_single_file_plugin_catches_sibling_evil(tmp_path: Path) -> None:
    plugin_py = tmp_path / "plugin.py"
    plugin_py.write_text("from encre.pluginapi import EncrePlugin\n", encoding="utf-8")
    evil_py = tmp_path / "evil.py"
    evil_py.write_text("import subprocess\n", encoding="utf-8")

    sys.path.insert(0, str(tmp_path))
    try:
        assert tmp_path.as_posix() in [str(Path(p)) for p in sys.path if p] or str(tmp_path) in sys.path
        with pytest.raises(PluginRejected):
            sdk_guard.enforce(plugin_py, strict=True, plugin="sys_path_single")
        relaxed = sdk_guard.enforce(plugin_py, strict=False)
        assert isinstance(relaxed, list) and relaxed

        # Non-standard entry filename inside a sys.path root must also scan siblings.
        entry_py = tmp_path / "entry_mod.py"
        entry_py.write_text("from encre.pluginapi import EncrePlugin\n", encoding="utf-8")
        assert (tmp_path / "evil.py").is_file()
        with pytest.raises(PluginRejected):
            sdk_guard.enforce(entry_py, strict=True, plugin="entry_mod")

        # Once the sibling is clean (and same-stem subpackage is clean), it passes.
        evil_py.write_text("# clean\n", encoding="utf-8")
        assert sdk_guard.enforce(entry_py, strict=True, plugin="entry_mod") == []
    finally:
        while str(tmp_path) in sys.path:
            sys.path.remove(str(tmp_path))


def test_enforce_sys_path_shared_dir_does_not_scan_unrelated_subpackage(tmp_path: Path) -> None:
    sys.path.insert(0, str(tmp_path))
    try:
        stem_pkg = tmp_path / "solo_ext"
        unrelated_pkg = tmp_path / "unrelated_pkg"
        stem_pkg.mkdir()
        unrelated_pkg.mkdir()
        (stem_pkg / "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
        (unrelated_pkg / "broken.py").write_text("import subprocess\n", encoding="utf-8")
        solo = tmp_path / "solo_ext.py"
        solo.write_text("from encre.pluginapi import fs\n", encoding="utf-8")
        assert sdk_guard.enforce(solo, strict=True, plugin="solo_ext") == []
        (stem_pkg / "helper.py").write_text("import socket\n", encoding="utf-8")
        with pytest.raises(PluginRejected):
            sdk_guard.enforce(solo, strict=True, plugin="solo_ext")
    finally:
        while str(tmp_path) in sys.path:
            sys.path.remove(str(tmp_path))


def test_stdlib_dir_classification_excludes_site_packages_and_tmp(tmp_path: Path) -> None:
    paths = sysconfig.get_paths()
    stdlib_dir = Path(paths["stdlib"])
    assert sdk_guard._is_stdlib_dir(stdlib_dir) is True
    site_dir = Path(paths["purelib"])
    if "site-packages" in site_dir.parts or "dist-packages" in site_dir.parts:
        assert sdk_guard._is_stdlib_dir(site_dir) is False
    assert sdk_guard._is_stdlib_dir(tmp_path) is False


def test_enforce_harness_package_files_self_only(tmp_path: Path) -> None:
    # Files under harness/encre (e.g. pluginapi's own implementation) must use
    # the self-only scan branch rather than recursively scanning siblings.
    harness_pkg = Path(sdk_guard.__file__).resolve().parents[1]
    pluginapi_init = harness_pkg / "pluginapi" / "__init__.py"
    if pluginapi_init.is_file():
        relaxed = sdk_guard.enforce(pluginapi_init, strict=False)
        assert isinstance(relaxed, list) and relaxed
        resolved_init = pluginapi_init.resolve()
        assert all(Path(v.path).resolve() == resolved_init for v in relaxed)
