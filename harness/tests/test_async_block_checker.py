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

"""Tests for the strengthened async_block_check gate (SPEC C.4)."""


import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "harness" / "tools" / "async_block_check.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("async_block_check", MODULE_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(tmp_path: Path, source: str) -> list[tuple[int, str]]:
    mod = _load_checker()
    f = tmp_path / "sample.py"
    f.write_text(source, encoding="utf-8")
    # Override PACKAGE_ROOT-relative key by pointing harness root at tmp_path
    # so BASELINE never suppresses test lines (tmp path won't equal baseline).
    return mod.check_file(f, tmp_path)


def test_flags_import_aliases_path_chain_fs_and_thread_join(tmp_path: Path) -> None:
    src = """
import time as t
import pathlib as pl
from pathlib import Path as P
from threading import Thread as Th
from encre.capabilities import fs as cap_fs

async def run():
    t.sleep(0.1)
    P("a.txt").read_text()
    pl.Path("b.txt").write_text("hi")
    p = Path("c.txt")
    p.read_text()
    cap_fs.read_text("d.txt")
    th = Th(target=run)
    th.join(1)
"""
    found = _run(tmp_path, src)
    reasons = [r for _, r in found]
    assert "time.sleep" in reasons
    assert sum(1 for r in reasons if r.startswith("pathlib.") and "read_text" in r) == 2
    assert sum(1 for r in reasons if r.startswith("pathlib.") and "write_text" in r) == 1
    assert "encre.capabilities.fs.read_text" in reasons
    assert "threading.Thread.join" in reasons


def test_no_false_positives_on_to_thread_await_nested_defs_or_nonpath_write_bytes(
    tmp_path: Path,
) -> None:
    src = """
import asyncio
import time
from pathlib import Path

async def run(writer, data):
    await asyncio.to_thread(Path("a").read_text)
    await asyncio.to_thread(time.sleep, 0.1)
    await asyncio.sleep(0)
    writer.write_bytes(data)  # in-memory buffer API (e.g. WinRT DataWriter)
    x = {"a": 1}.get("b")
    y = "".join(["a", "b"])

    def sync_helper():
        open("sync.py").read()
        time.sleep(1)

    async def nested_async():
        await asyncio.sleep(0)
    return sync_helper
"""
    assert _run(tmp_path, src) == []


def test_real_main_chain_has_zero_unapproved_blocking_calls() -> None:
    import subprocess
    import sys

    repo = Path(__file__).resolve().parents[2]
    checker = repo / "harness" / "tools" / "async_block_check.py"
    proc = subprocess.run(
        [sys.executable, str(checker)],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout
