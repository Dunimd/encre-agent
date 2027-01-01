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

"""Tests for the G4 Ruff complexity ratchet gate."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = REPO_ROOT / "harness" / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import complexity_check as cc


def _ruff_available() -> bool:
    first = cc.ruff_command()[0]
    if Path(first).exists() or shutil.which(first):
        return True
    return (
        subprocess.run(
            [sys.executable, "-m", "ruff", "--version"],
            capture_output=True,
            text=True,
        ).returncode
        == 0
    )


def test_compare_flags_new_worsened_and_stale() -> None:
    baseline = {"a.py:C901:keep": 26, "a.py:PLR0912:gone": 30}
    regressions, stale = cc.compare(
        {"a.py:C901:keep": 26, "b.py:C901:new": 29},
        baseline,
    )
    assert any("new offender b.py:C901:new" in item for item in regressions)
    assert any("gone" in item for item in stale)
    assert not any("keep" in item for item in regressions)

    regressions, stale = cc.compare({"a.py:C901:keep": 27}, baseline)
    assert any("worsened a.py:C901:keep (metric 27 > baseline 26)" in item for item in regressions)
    assert "a.py:PLR0912:gone" in stale


def test_compare_allows_reduced_metric() -> None:
    regressions, stale = cc.compare({"a.py:C901:keep": 25}, {"a.py:C901:keep": 26})
    assert regressions == []
    assert stale == []


def test_current_tree_is_green_against_frozen_baseline() -> None:
    if not _ruff_available():
        pytest.skip("ruff is not installed in this environment")
    assert cc.main([]) == 0


def test_collect_reports_symbols_and_metrics(tmp_path: Path) -> None:
    if not _ruff_available():
        pytest.skip("ruff is not installed in this environment")
    source = tmp_path / "pkg" / "demo.py"
    source.parent.mkdir(parents=True)
    lines = ["def messy(x):", "    total = 0"]
    for i in range(28):
        lines.append(f"    if x == {i}:")
        lines.append(f"        total += {i}")
    for _ in range(130):
        lines.append("    total += 1")
    lines.extend(["    return total", ""])
    source.write_text("\n".join(lines), encoding="utf-8")

    violations = cc.collect_violations(
        tmp_path,
        root=tmp_path,
        pyproject=REPO_ROOT / "pyproject.toml",
    )
    assert any(k.endswith(":C901:messy") for k in violations["C901"])
    assert any(k.endswith(":PLR0912:messy") for k in violations["PLR0912"])
    assert any(k.endswith(":PLR0915:messy") for k in violations["PLR0915"])


def test_write_baseline_and_cli_round_trip(tmp_path: Path) -> None:
    if not _ruff_available():
        pytest.skip("ruff is not installed in this environment")
    baseline = tmp_path / "baseline.json"
    assert cc.main(["--write-baseline", "--baseline", str(baseline)]) == 0
    assert baseline.is_file()
    assert cc.main(["--baseline", str(baseline)]) == 0
