#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""SDK-only checks and CLI smoke tests for the bundled ``ea-tool-data-analysis`` plugin."""


import json
import os
import subprocess
import sys
from pathlib import Path

from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-data-analysis"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_data_analysis"
_SKILL_DIR = _PACKAGE_DIR / "skills" / "data-analysis"
_SCRIPT = _SKILL_DIR / "scripts" / "analyze.py"


def _run(*args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONNOUSERSITE"] = "0"
    return subprocess.run(
        [sys.executable, str(_SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        env=env,
    )


def _load_plugin():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_data_analysis.plugin as plugin

    return plugin


def test_data_analysis_is_sdk_only_and_offline() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    assert modules
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
    src = _SCRIPT.read_text(encoding="utf-8")
    assert "subprocess" not in src
    assert "pip install" not in src
    assert "INSTALL spatial" not in src
    skill_text = (_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
    assert "auto-install" not in skill_text
    assert "spatial" not in skill_text


def test_data_analysis_manifest_and_dependencies() -> None:
    plugin = _load_plugin()
    plugin_obj = plugin.create_plugin()
    manifest = plugin_obj.manifest
    assert manifest.name == "ea-tool-data-analysis"
    assert manifest.version == "0.5.1"
    assert manifest.tier == "system-default"
    assert list(manifest.provides_skills) == ["data-analysis"]
    assert list(manifest.provides_tools) == []
    pyproject = (_PLUGIN_DIR / "pyproject.toml").read_text(encoding="utf-8")
    for dep in ("duckdb", "openpyxl", "xlrd"):
        assert dep in pyproject


def test_inspect_query_summary_and_export(tmp_path: Path) -> None:
    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Orders"
    sheet.append(["category", "amount", "order_date"])
    sheet.append(["A", 10.5, "2024-01-01"])
    sheet.append(["B", 20.0, "2024-02-01"])
    sheet.append(["A", 5.5, "2024-03-01"])
    xlsx = tmp_path / "sales.xlsx"
    workbook.save(xlsx)

    csv_path = tmp_path / "customers.csv"
    csv_path.write_text("id,name\n1,Alice\n2,Bob\n", encoding="utf-8")

    proc = _run("--files", str(xlsx), str(csv_path), "--action", "inspect")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Orders" in proc.stdout
    assert "customers" in proc.stdout
    assert "amount" in proc.stdout

    proc = _run(
        "--files", str(xlsx), str(csv_path),
        "--action", "query",
        "--sql", "SELECT category, SUM(amount) AS total FROM Orders GROUP BY category ORDER BY total DESC",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "A" in proc.stdout and "16.0" in proc.stdout and "B" in proc.stdout

    proc = _run("--files", str(xlsx), "--action", "summary", "--table", "Orders")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Total rows: 3" in proc.stdout
    assert "Statistical Summary: Orders" in proc.stdout

    out_json = tmp_path / "nested" / "result.json"
    proc = _run(
        "--files", str(xlsx),
        "--action", "query",
        "--sql", "SELECT category, amount FROM Orders ORDER BY amount",
        "--output-file", str(out_json),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out_json.is_file()
    rows = json.loads(out_json.read_text(encoding="utf-8"))
    assert [row["category"] for row in rows] == ["A", "A", "B"]

    out_md = tmp_path / "result.md"
    proc = _run(
        "--files", str(xlsx),
        "--action", "query",
        "--sql", "SELECT category FROM Orders LIMIT 1",
        "--output-file", str(out_md),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "| category |" in out_md.read_text(encoding="utf-8")

    # SQL errors should be reported cleanly with available table hints.
    proc = _run(
        "--files", str(xlsx),
        "--action", "query",
        "--sql", "SELECT * FROM MissingTable",
    )
    assert proc.returncode == 0
    assert "SQL Error" in proc.stdout and "Orders" in proc.stdout
