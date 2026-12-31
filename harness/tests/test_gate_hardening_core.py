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

"""Core tests for hardened architecture, concurrency and egress gates.

Covers P1-5 (raw Thread alias evasion, transitive package cycles), P2-4
(atomic-write capability carve-out/aliases, tokenization sole-owner seam),
P2-6 (IPv6 ``::1`` under ``allow_loopback``), P1-6 (``/skills/`` scanned through
``sdk_guard``) and the ``sub_agent.py`` async-blocking baseline shrink.
"""


import ast
import asyncio
import http.server
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HARNESS_ROOT = REPO_ROOT / "harness"
TOOLS_DIR = HARNESS_ROOT / "tools"

for _p in (str(TOOLS_DIR), str(HARNESS_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import arch_check
import async_block_check
import concurrency_audit
from encre.capabilities import net
from encre.capabilities.net import EgressDenied, check_url, use_egress_policy


def _legacy_thread_spawn_count(source: str) -> int:
    """Replicate the old predicate (only literal ``threading.Thread(...)``)."""
    tree = ast.parse(source)
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "Thread"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "threading"
    )


@pytest.mark.parametrize(
    ("source", "expected_lines"),
    [
        ("from threading import Thread as T\nT(target=lambda: None)\n", [2]),
        ("import threading as th\nth.Thread(target=lambda: None)\n", [2]),
        ("from threading import Thread\nThread(target=lambda: None)\n", [2]),
        (
            "import threading as th\nT = th.Thread\nfrom threading import Thread as T2\n"
            "T3 = T2\nT3(target=lambda: None)\n",
            [5],
        ),
        (
            "import threading\nthreading.Thread(target=lambda: None)\n",
            [2],
        ),
    ],
)
def test_thread_spawn_aliases_caught_while_legacy_missed(source: str, expected_lines: list[int]) -> None:
    lines = concurrency_audit._thread_calls(source)
    assert lines == expected_lines
    expected_legacy = 1 if "threading.Thread(" in source else 0
    assert _legacy_thread_spawn_count(source) == expected_legacy


def test_thread_spawn_non_thread_attribute_not_flagged() -> None:
    src = (
        "class Worker:\n"
        "    class Thread:\n"
        "        def __init__(self, **kw):\n"
        "            pass\n"
        "w = Worker()\n"
        "w.Thread(target=lambda: None)\n"
    )
    assert concurrency_audit._thread_calls(src) == []


def test_concurrency_audit_real_package_clean_and_provider_local_approved() -> None:
    problems, approved = concurrency_audit.audit()
    assert problems == []
    assert "encre/backends/provider_local.py" in approved
    assert "TextIteratorStreamer" in concurrency_audit.APPROVED_THREADS["encre/backends/provider_local.py"]


def test_concurrency_audit_flags_unapproved_spawn_in_temp_tree(tmp_path: Path) -> None:
    pkg = tmp_path / "encre" / "demo"
    pkg.mkdir(parents=True)
    (pkg / "worker.py").write_text(
        "from threading import Thread as T\nT(target=lambda: None)\n",
        encoding="utf-8",
    )
    problems, _ = concurrency_audit.audit(tmp_path / "encre")
    assert any("UNAPPROVED encre/demo/worker.py (1 spawn site(s))" in p for p in problems)


def _has_two_node_mutual_cycle(graph: dict[str, dict[str, int]]) -> bool:
    nodes = sorted(graph)
    return any(
        graph[a].get(b, 0) and graph[b].get(a, 0)
        for i, a in enumerate(nodes)
        for b in nodes[i + 1 :]
    )


def test_scc_catches_three_node_cycle_that_pairwise_check_misses() -> None:
    graph = {"A": {"B": 1}, "B": {"C": 1}, "C": {"A": 1}, "iso": {}}
    assert not _has_two_node_mutual_cycle(graph)
    sccs = [c for c in arch_check.strongly_connected_components(graph) if len(c) >= 2]
    assert sccs == [["A", "B", "C"]]


@pytest.mark.parametrize(
    ("a", "b", "bridge"),
    [
        ("loop", "session", "bridge_a"),
        ("tools", "capabilities", "bridge_b"),
        ("memdir", "improve", "bridge_c"),
        ("dag", "team", "bridge_d"),
    ],
)
def test_target_package_cycles_catches_indirect_pair_cycles(a: str, b: str, bridge: str) -> None:
    # a -> bridge -> b and b -> a: a and b have no direct a->b edge, so the
    # legacy `matrix[a][b] and matrix[b][a]` test missed this cycle entirely.
    graph = {
        a: {bridge: 1},
        bridge: {b: 1},
        b: {a: 1},
    }
    assert not _has_two_node_mutual_cycle(graph)
    violations = arch_check.target_package_cycles(graph)
    assert len(violations) == 1
    assert a in violations[0] and b in violations[0]
    assert bridge in violations[0]


def test_target_package_cycles_ignores_acyclic_and_non_target_scc() -> None:
    acyclic = {"loop": {"session": 1}, "session": {"utils": 1}}
    assert arch_check.target_package_cycles(acyclic) == []
    non_target_scc = {"x": {"y": 1}, "y": {"z": 1}, "z": {"x": 1}}
    assert arch_check.target_package_cycles(non_target_scc) == []
    sccs = [c for c in arch_check.strongly_connected_components(non_target_scc) if len(c) >= 2]
    assert sccs == [["x", "y", "z"]]


def test_imports_of_docstring_matches_behavior(tmp_path: Path) -> None:
    sample = tmp_path / "m.py"
    sample.write_text(
        "from typing import TYPE_CHECKING\n"
        "import encre.alpha\n"
        "if TYPE_CHECKING:\n"
        "    import encre.typing_only\n"
        "def f():\n"
        "    from encre.beta import thing\n"
        "    return thing\n",
        encoding="utf-8",
    )
    assert arch_check.imports_of(sample) == {"encre.alpha", "encre.beta"}
    assert arch_check.module_level_imports_of(sample) == {"encre.alpha"}
    assert "function-local" in (arch_check.imports_of.__doc__ or "")


def test_atomic_write_alias_detection_and_exact_seam_exemption(tmp_path: Path) -> None:
    (tmp_path / "mod_os.py").write_text(
        "import os as o\no.replace('a', 'b')\no.rename('b', 'c')\n",
        encoding="utf-8",
    )
    (tmp_path / "from_os.py").write_text(
        "from os import replace as r, rename\nr('a', 'b')\nrename('b', 'c')\n",
        encoding="utf-8",
    )
    (tmp_path / "io_alias.py").write_text(
        "import io as iom\niom.open('f.txt', 'w')\n",
        encoding="utf-8",
    )
    (tmp_path / "builtins_alias.py").write_text(
        "import builtins as bi\nbi.open('f.txt', mode='ab')\n",
        encoding="utf-8",
    )
    (tmp_path / "from_io_open.py").write_text(
        "from io import open as iopen\niopen('f.txt', 'x')\n",
        encoding="utf-8",
    )
    (tmp_path / "clean.py").write_text(
        "import os\nwith open('f.txt', 'r') as fh:\n    data = fh.read()\nos.path.exists('x')\n",
        encoding="utf-8",
    )

    cap_dir = tmp_path / "capabilities"
    cap_dir.mkdir()
    (cap_dir / "fs.py").write_text(
        "import msvcrt, fcntl\nopen('tmp', 'w')\n",
        encoding="utf-8",
    )
    (cap_dir / "fs_dir.py").write_text("open('tmp', 'a')\n", encoding="utf-8")
    (cap_dir / "sneaky.py").write_text(
        "import fcntl\nopen('tmp', 'w')\n",
        encoding="utf-8",
    )

    violations = arch_check.atomic_write_bypasses(tmp_path)
    joined = "\n".join(violations)
    assert joined.count("mod_os.py") == 2
    assert joined.count("from_os.py") == 2
    assert "io_alias.py:2 -> io.open(..., write mode)" in joined
    assert "builtins_alias.py:2 -> builtins.open(..., write mode)" in joined
    assert "from_io_open.py:2 -> io.open(..., write mode)" in joined
    assert "clean.py" not in joined
    assert "capabilities/fs.py" not in joined
    assert "capabilities/fs_dir.py" not in joined
    assert "capabilities/sneaky.py:1 -> file lock import fcntl" in joined
    assert "capabilities/sneaky.py:2 -> open(..., write mode)" in joined


def test_atomic_write_real_repo_has_zero_bypasses_and_empty_owners() -> None:
    assert arch_check.ATOMIC_WRITE_OWNERS == frozenset()
    assert arch_check.atomic_write_bypasses() == []


def test_tokenization_bypass_detection_and_scope_precision(tmp_path: Path) -> None:
    (tmp_path / "t_import.py").write_text("import tiktoken\n", encoding="utf-8")
    (tmp_path / "t_alias.py").write_text(
        "from tiktoken import get_encoding as ge\nge('cl100k_base')\n",
        encoding="utf-8",
    )
    (tmp_path / "t_mod_alias.py").write_text(
        "import tiktoken as tk\ntk.encoding_for_model('gpt-4')\n",
        encoding="utf-8",
    )
    (tmp_path / "t_div_assign.py").write_text(
        "token_budget = len(text) // 4\n",
        encoding="utf-8",
    )
    (tmp_path / "t_div_func.py").write_text(
        "def count_tokens(text):\n    return len(text) / 4\n",
        encoding="utf-8",
    )
    (tmp_path / "t_benign.py").write_text(
        "items = [1, 2, 3, 4, 5, 6, 7, 8]\nn = len(items) // 4\ncount = len(data) // 4\n",
        encoding="utf-8",
    )
    tok_pkg = tmp_path / "utils"
    tok_pkg.mkdir()
    (tok_pkg / "tokens.py").write_text(
        "import tiktoken\nest = len(text) // 4\n",
        encoding="utf-8",
    )

    violations = arch_check.tokenization_bypasses(tmp_path)
    files_flagged = {v.split(":")[0] for v in violations}
    assert "t_import.py" in files_flagged
    assert "t_alias.py" in files_flagged
    assert "t_mod_alias.py" in files_flagged
    assert "t_div_assign.py" in files_flagged
    assert "t_div_func.py" in files_flagged
    assert "t_benign.py" not in files_flagged
    assert "utils/tokens.py" not in files_flagged
    assert arch_check.tokenization_bypasses() == []


def test_allow_loopback_supports_ipv6_loopback_and_keeps_policy_guards() -> None:
    v6_urls = ["http://[::1]:8765/health", "http://[0:0:0:0:0:0:0:1]:8765/health"]
    for url in v6_urls:
        with pytest.raises(EgressDenied):
            check_url(url)
        with use_egress_policy(), pytest.raises(EgressDenied):
            check_url(url)

    with use_egress_policy({"localhost": "allow"}, "allow", allow_loopback=True):
        scope = net._active_scope()
        assert scope is not None and scope.allow_loopback is True
        assert "::1/128" in scope.guard._whitelist_v6
        for url in (*v6_urls, "http://127.0.0.1:8765/", "http://127.9.8.7:8765/", "http://localhost:8765/"):
            assert check_url(url) == url
        for url in (
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.10/",
            "http://10.0.0.5/",
            "http://172.16.0.9/",
            "http://[fe80::1]/",
            "http://[fc00::1]/",
            "ftp://[::1]/",
            "http:///nohost",
        ):
            with pytest.raises(EgressDenied):
                check_url(url)

    # Domain policy deny still wins on canonical literal loopback IPs.
    with use_egress_policy({"::1": "deny", "127.0.0.1": "deny"}, "allow", allow_loopback=True):
        for url in ["http://[::1]:8765/health", "http://127.0.0.1:8765/"]:
            with pytest.raises(EgressDenied):
                check_url(url)

    # Default-deny domain policy also applies to non-canonical loopback spellings.
    with use_egress_policy({}, "deny", allow_loopback=True):
        for url in v6_urls + ["http://127.0.0.1:8765/"]:
            with pytest.raises(EgressDenied):
                check_url(url)


def _ipv6_loopback_bindable() -> bool:
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock:
            sock.bind(("::1", 0))
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _ipv6_loopback_bindable(), reason="IPv6 loopback not available on host")
def test_allow_loopback_real_ipv6_http_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = b"ipv6-ok"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            return

    class _Server(http.server.HTTPServer):
        address_family = socket.AF_INET6

    srv = _Server(("::1", 0), _Handler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        with use_egress_policy({"localhost": "allow"}, "allow", allow_loopback=True):
            resp = net.request_sync("GET", f"http://[::1]:{port}/", timeout=5)
            assert resp.status == 200
            assert resp.body == b"ipv6-ok"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


class _FakeTextIteratorStreamer:
    """Minimal queue-backed stand-in for HF ``TextIteratorStreamer``."""

    def __init__(self, tokenizer: object, **kwargs: object) -> None:
        self._queue: queue.Queue[str | None] = queue.Queue()

    def put(self, text: str) -> None:
        self._queue.put(text)

    def end(self) -> None:
        self._queue.put(None)

    def __iter__(self):
        while True:
            item = self._queue.get()
            if item is None:
                break
            yield item


def test_provider_local_stream_generate_order_and_no_feed_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_transformers = types.ModuleType("transformers")
    fake_transformers.TextIteratorStreamer = _FakeTextIteratorStreamer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)

    from encre.backends.provider_local import LocalBackend

    class _FakeModel:
        device = None

        def generate(self, **kwargs: object) -> None:
            streamer = kwargs["streamer"]
            assert isinstance(streamer, _FakeTextIteratorStreamer)
            for piece in ("alpha", "beta", "gamma"):
                time.sleep(0.01)
                streamer.put(piece)
            streamer.end()

    def _tokenizer(prompt: str, return_tensors: str = "pt") -> dict[str, object]:
        return {}

    backend = LocalBackend()
    backend._tokenizer = _tokenizer
    backend._model = _FakeModel()

    async def _collect() -> list[object]:
        return [event async for event in backend._stream_generate("hi", 16, 0.0)]

    events = asyncio.run(asyncio.wait_for(_collect(), timeout=10))
    texts = [getattr(e, "text", None) for e in events[:-1]]
    assert texts == ["alpha", "beta", "gamma"]
    assert getattr(events[-1], "reason", None) == "stop"
    assert backend._last_full_output == "alphabetagamma"


def test_async_block_baseline_shrunk_and_gate_clean() -> None:
    assert ("encre/loop/sub_agent.py", "os.getcwd") not in async_block_check.BASELINE
    assert async_block_check.main(["async_block_check"]) == 0


def test_plugin_sdk_bypasses_real_repo_zero() -> None:
    assert arch_check.plugin_sdk_bypasses() == []


@pytest.mark.timeout(180)
@pytest.mark.parametrize(
    "script_name",
    ["arch_check.py", "async_block_check.py", "concurrency_audit.py", "api_snapshot.py"],
)
def test_gate_scripts_exit_zero(tmp_path: Path, script_name: str) -> None:
    script = TOOLS_DIR / script_name
    env = dict(os.environ)
    env["ENCRE_DATA_DIR"] = str(tmp_path / script_name.replace(".py", ""))
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    detail = (proc.stdout or "")[-3000:] + "\n" + (proc.stderr or "")[-2000:]
    assert proc.returncode == 0, detail


@pytest.mark.timeout(180)
def test_arch_check_json_output_backward_compatible_keys(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["ENCRE_DATA_DIR"] = str(tmp_path / "json")
    proc = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "arch_check.py"), "--json", "--report"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    expected_keys = {
        "matrix",
        "loop_to_agent",
        "feature_violations",
        "contract_violations",
        "surface_violations",
        "product_kernel",
        "seam_bypasses",
        "plugin_sdk_bypasses",
        "forbidden_package_edges",
        "package_cycles",
        "native_entry_bypasses",
        "atomic_write_bypasses",
        "silent_excepts",
        "oversized",
        "duplicates",
        "counts",
    }
    assert expected_keys <= set(data)
    counts = data["counts"]
    assert counts["silent_excepts"] == 0
    assert counts["duplicate_class_names"] == 0
    assert counts["package_cycles"] == 0
    assert counts["atomic_write_bypasses"] == 0
    assert counts["tokenization_bypasses"] == 0
