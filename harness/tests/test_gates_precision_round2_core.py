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

"""Round-2 gate precision core tests (atomic write, relative imports, seams, threads, async I/O, CI)."""


import ast
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = REPO_ROOT / "harness" / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import arch_check  # E402 ignored project-wide
import async_block_check
import concurrency_audit


@pytest.mark.parametrize(
    ("name", "source", "min_count", "expected_labels"),
    [
        (
            "io_builtins_pos_index",
            "import builtins\n"
            "import io\n\n"
            "with io.open('notes.md', 'w') as fh:\n"
            "    fh.write('a')\n"
            "with builtins.open('notes2.md', mode='x') as fh:\n"
            "    fh.write('b')\n",
            2,
            ("io.open(..., write mode)", "builtins.open(..., write mode)"),
        ),
        (
            "plus_update_modes",
            "with open('notes.md', 'r+') as fh:\n"
            "    fh.read()\n"
            "with open('notes2.md', mode='r+b') as fh:\n"
            "    fh.read()\n",
            2,
            ("open(..., write mode)",),
        ),
        (
            "pathlib_aliases",
            "from pathlib import Path as P\n"
            "import pathlib as pl\n\n"
            "P('one.md').write_text('x')\n"
            "pl.Path('two.md').open('w').close()\n",
            2,
            ("Path.write_text", "Path.open(..., write mode)"),
        ),
        (
            "path_div_binop_var",
            "from pathlib import Path\n\n"
            "base = Path('root')\n"
            "p = base / 'sub' / 'notes.md'\n"
            "p.write_text('hi')\n"
            "with open(p, 'w') as fh:\n"
            "    fh.write('x')\n",
            2,
            ("Path.write_text", "open(..., write mode)"),
        ),
        (
            "unannotated_param_write_text",
            "def save(dest):\n"
            "    dest.write_text('payload')\n",
            1,
            ("Path.write_text",),
        ),
        (
            "nonliteral_modes",
            "def dump(target, m):\n"
            "    with open(target, m) as fh:\n"
            "        fh.write('x')\n"
            "mode = 'a'\n"
            "open('notes.md', mode).close()\n",
            2,
            ("open(..., write mode)",),
        ),
    ],
)
def test_atomic_write_six_bypass_samples_all_flagged(
    tmp_path: Path,
    name: str,
    source: str,
    min_count: int,
    expected_labels: tuple[str, ...],
) -> None:
    (tmp_path / f"{name}.py").write_text(source, encoding="utf-8")
    violations = arch_check.atomic_write_bypasses(tmp_path)
    assert len(violations) >= min_count, violations
    assert all(v.startswith(f"{name}.py:") for v in violations)
    joined = "\n".join(violations)
    for label in expected_labels:
        assert label in joined, (label, violations)


def test_atomic_write_read_only_controls_not_flagged(tmp_path: Path) -> None:
    src = (
        "import io\n"
        "import builtins\n"
        "from pathlib import Path\n"
        "from encre.capabilities import fs as _fs\n\n"
        "mode = 'rb'\n"
        "with open('notes.md', mode) as fh:\n"
        "    data = fh.read()\n"
        "with io.open('wax_named.txt', 'r') as fh:\n"
        "    data += fh.read()\n"
        "with builtins.open('a_write_name.bin', 'rb') as fh:\n"
        "    data += fh.read()\n"
        "p = Path('notes.md') / 'child.txt'\n"
        "Path('notes.md').read_text(encoding='utf-8')\n"
        "_fs.write_text('notes.md', 'ok')\n"
        "def read_only(q):\n"
        "    return open(q, 'r').read()\n"
    )
    (tmp_path / "clean_mod.py").write_text(src, encoding="utf-8")
    assert arch_check.atomic_write_bypasses(tmp_path) == []


def test_real_repo_atomic_write_and_seam_bypasses_are_zero() -> None:
    assert arch_check.atomic_write_bypasses() == []
    assert arch_check.seam_bypasses() == []


def test_relative_imports_resolved_and_forbidden_edge_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pkg_root = tmp_path / "encre"
    (pkg_root / "session").mkdir(parents=True)
    (pkg_root / "loop").mkdir()
    (pkg_root / "contracts").mkdir()
    checkpoints = pkg_root / "session" / "checkpoints.py"
    checkpoints.write_text(
        "from ..loop.runner import EncreLoop\nfrom . import helpers\n",
        encoding="utf-8",
    )
    (pkg_root / "loop" / "runner.py").write_text("class EncreLoop:\n    pass\n", encoding="utf-8")
    init_file = pkg_root / "session" / "__init__.py"
    init_file.write_text("from .models import SessionState\n", encoding="utf-8")
    contracts_file = pkg_root / "contracts" / "bad.py"
    contracts_file.write_text(
        "from ..loop.runner import EncreLoop\nfrom .base import ContractBase\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(arch_check, "PACKAGE_ROOT", pkg_root)

    expected = {"encre.loop.runner", "encre.session"}
    assert expected <= arch_check.imports_of(checkpoints)
    assert expected <= arch_check.module_level_imports_of(checkpoints)
    assert "encre.session.models" in arch_check.module_level_imports_of(init_file)
    assert "encre.session.models" in arch_check.imports_of(init_file)

    edges = arch_check.forbidden_package_edges()
    assert "session/checkpoints.py -> encre.loop.runner" in edges

    contracts_imports = arch_check.imports_of(contracts_file)
    assert "encre.loop.runner" in contracts_imports
    assert "encre.contracts.base" in contracts_imports
    outside_contracts = [
        m for m in contracts_imports
        if not (m == "encre.contracts" or m.startswith("encre.contracts."))
    ]
    assert outside_contracts == ["encre.loop.runner"]

    node = ast.parse("from ..loop.runner import EncreLoop\n").body[0]
    assert isinstance(node, ast.ImportFrom)
    assert arch_check._absolute_from_module(checkpoints, node) == "encre.loop.runner"


def test_seam_owner_extra_has_no_directory_prefixes_and_enforces_exact_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert arch_check.SEAM_OWNER_EXTRA
    assert all(item.endswith(".py") and not item.endswith("/") for item in arch_check.SEAM_OWNER_EXTRA)
    # Business modules delegate ctypes probes to encre.capabilities.os_probe;
    # they are no longer blanket seam-owner exemptions.
    assert "encre/memdir/observe.py" not in arch_check.SEAM_OWNER_EXTRA
    assert "encre/improve/evolution/tool_host.py" not in arch_check.SEAM_OWNER_EXTRA

    pkg_root = tmp_path / "encre"
    (pkg_root / "sandbox").mkdir(parents=True)
    (pkg_root / "sandbox" / "container.py").write_text("import subprocess\n", encoding="utf-8")
    (pkg_root / "sandbox" / "new_unlisted_helper.py").write_text("import subprocess\n", encoding="utf-8")

    monkeypatch.setattr(arch_check, "PACKAGE_ROOT", pkg_root)
    assert arch_check.seam_bypasses() == ["encre/sandbox/container.py -> subprocess", "encre/sandbox/new_unlisted_helper.py -> subprocess"]


def test_concurrency_thread_getattr_and_subclass_detected() -> None:
    getattr_src = (
        "import threading\n"
        "import threading as th\n"
        "getattr(threading, 'Thread')(target=lambda: None)\n"
        "getattr(th, 'Thread')(target=lambda: None)\n"
    )
    assert concurrency_audit._thread_calls(getattr_src) == [3, 4]

    assigned_getattr = (
        "import threading\n"
        "T = getattr(threading, 'Thread')\n"
        "t = T(target=lambda: None)\n"
    )
    assert concurrency_audit._thread_calls(assigned_getattr) == [3]

    subclass_src = (
        "import threading\n"
        "class MyT(threading.Thread):\n"
        "    pass\n"
        "\n"
        "class SubT(MyT):\n"
        "    pass\n"
        "\n"
        "a = MyT(target=lambda: None)\n"
        "b = SubT(target=lambda: None)\n"
    )
    assert concurrency_audit._thread_calls(subclass_src) == [8, 9]

    direct_base_src = (
        "from threading import Thread\n"
        "class Worker(Thread):\n"
        "    pass\n"
        "w = Worker()\n"
    )
    assert concurrency_audit._thread_calls(direct_base_src) == [4]

    plain_class_src = "class MyT:\n    pass\nm = MyT()\n"
    assert concurrency_audit._thread_calls(plain_class_src) == []


def test_concurrency_audit_flags_unapproved_thread_subclass(tmp_path: Path) -> None:
    pkg_root = tmp_path / "encre"
    pkg_root.mkdir()
    (pkg_root / "biz_worker.py").write_text(
        "import threading\n"
        "class Worker(threading.Thread):\n"
        "    pass\n"
        "t = Worker()\n",
        encoding="utf-8",
    )
    problems, approved = concurrency_audit.audit(pkg_root)
    assert any(p.startswith("UNAPPROVED encre/biz_worker.py") for p in problems), problems
    assert len(approved) == len(concurrency_audit.APPROVED_THREADS)


def _write_async_sample(tmp_path: Path, source: str) -> Path:
    f = tmp_path / "sample.py"
    f.write_text(source, encoding="utf-8")
    return f


def test_async_block_flags_await_wrapper_and_eager_offload_args(tmp_path: Path) -> None:
    src = (
        "import asyncio\n"
        "import time\n\n"
        "async def run(loop, wrapper):\n"
        "    await wrapper(time.sleep(5))\n"
        "    await asyncio.to_thread(time.sleep(6))\n"
        "    loop.run_in_executor(None, time.sleep(7))\n"
    )
    found = async_block_check.check_file(_write_async_sample(tmp_path, src), tmp_path)
    assert found == [(5, "time.sleep"), (6, "time.sleep"), (7, "time.sleep")], found


def test_async_block_allows_genuine_offload(tmp_path: Path) -> None:
    src = (
        "import asyncio\n"
        "import time\n\n"
        "async def run(loop):\n"
        "    await asyncio.to_thread(time.sleep, 5)\n"
        "    await loop.run_in_executor(None, time.sleep, 5)\n"
        "    await asyncio.sleep(0)\n"
    )
    assert async_block_check.check_file(_write_async_sample(tmp_path, src), tmp_path) == []


def test_async_block_flags_chained_path_methods(tmp_path: Path) -> None:
    src = (
        "from pathlib import Path\n\n"
        "async def run():\n"
        "    Path('a.txt').resolve().read_text()\n"
        "    Path('b.txt').resolve().parent.open('rb')\n"
    )
    found = async_block_check.check_file(_write_async_sample(tmp_path, src), tmp_path)
    assert found == [(4, "pathlib.Path().read_text"), (5, "pathlib.Path().open")], found


def test_ci_yml_ruff_scope_and_backend_test_paths() -> None:
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    data = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    on_block = data.get("on", data.get(True))
    assert isinstance(on_block, dict)
    for event in ("push", "pull_request"):
        paths = on_block[event]["paths"]
        assert "backend/tests/**" in paths

    steps = data["jobs"]["harness"]["steps"]
    ruff_steps = [s for s in steps if isinstance(s, dict) and s.get("name") == "Lint (ruff)"]
    assert len(ruff_steps) == 1
    run_cmd = ruff_steps[0]["run"]
    assert "--config pyproject.toml" in run_cmd
    assert "harness/tests" in run_cmd
    assert "build.py" in run_cmd
    assert not ruff_steps[0].get("continue-on-error", False)


def test_readme_gateway_launch_command_points_to_real_module() -> None:
    for name in ("README.md", "README.zh.md"):
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        assert "python -m encre.server.app" not in text
        assert "python -m encre_agent.server.app --port 7110" in text


@pytest.mark.timeout(180)
def test_package_cycles_hard_gate_uses_full_lazy_graph(monkeypatch, capsys) -> None:
    report = arch_check.audit()
    assert report["package_cycles"] == []
    assert report["package_cycles"] == arch_check.target_package_cycles(report["matrix"])
    full_refs = sum(sum(v.values()) for v in report["matrix"].values())
    mod_refs = sum(sum(v.values()) for v in report["module_matrix"].values())
    assert full_refs > mod_refs, "matrix must include function-level lazy imports"

    # Multi-hop lazy-only bridges for every SPEC target pair must be detected.
    bridges = {
        ("loop", "session"): ("plugins", "tools"),
        ("tools", "capabilities"): ("search", "storage"),
        ("memdir", "improve"): ("kernel", "events"),
        ("dag", "team"): ("plugins", "kernel"),
    }
    for (a, b), chain in bridges.items():
        graph: dict[str, dict[str, int]] = {}
        nodes = [a, *chain, b, a]
        for src, dst in zip(nodes, nodes[1:]):
            graph.setdefault(src, {})[dst] = 1
        assert arch_check.target_package_cycles(graph), (a, b)

    # End-to-end hard block: non-empty package_cycles must exit 1 and name the rule.
    bad = dict(report)
    bad["package_cycles"] = ["synthetic lazy cycle"]
    counts = dict(report["counts"])
    counts["package_cycles"] = 1
    bad["counts"] = counts
    monkeypatch.setattr(arch_check, "audit", lambda: bad)
    rc = arch_check.main([])
    captured = capsys.readouterr()
    assert rc == 1
    assert "package_cycles" in captured.err
    assert "target package cycles (full graph)" in captured.out
