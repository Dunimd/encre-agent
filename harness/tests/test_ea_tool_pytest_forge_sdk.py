#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""SDK-only checks and CLI smoke tests for the bundled ``ea-tool-pytest-forge`` plugin."""


import subprocess
import sys
from pathlib import Path

from encre.plugins import sdk_guard

_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-pytest-forge"
_PACKAGE_DIR = _PLUGIN_DIR / "ea_tool_pytest_forge"
_SCRIPTS_DIR = _PACKAGE_DIR / "skills" / "pytest-forge" / "scripts"


def _load_plugin():
    if str(_PLUGIN_DIR) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_DIR))
    import ea_tool_pytest_forge.plugin as plugin

    return plugin


def test_pytest_forge_is_sdk_only_with_clean_scripts() -> None:
    modules = sorted(_PACKAGE_DIR.rglob("*.py"))
    assert modules
    for path in modules:
        assert sdk_guard.scan_source(path, strict=True) == [], path
    src = (_SCRIPTS_DIR / "analyze_coverage.py").read_text(encoding="utf-8")
    assert "importlib.util" not in src
    assert "Placeholder:" not in src


def test_pytest_forge_manifest_and_skill() -> None:
    plugin = _load_plugin()
    plugin_obj = plugin.create_plugin()
    manifest = plugin_obj.manifest
    assert manifest.name == "ea-tool-pytest-forge"
    assert manifest.version == "0.5.1"
    assert manifest.tier == "system-default"
    assert list(manifest.provides_skills) == ["pytest-forge"]
    assert list(manifest.provides_tools) == []
    assert (_PACKAGE_DIR / "skills" / "pytest-forge" / "SKILL.md").is_file()


def test_generate_tests_cli_generates_and_runs(tmp_path: Path) -> None:
    source = tmp_path / "sample_mod.py"
    source.write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n\n\n"
        "class Counter:\n"
        "    def __init__(self, start: int = 0):\n"
        "        self.value = start\n\n"
        "    def inc(self) -> int:\n"
        "        self.value += 1\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "ut_output"
    proc = subprocess.run(
        [sys.executable, str(_SCRIPTS_DIR / "generate_tests.py"), "-i", str(source), "-o", str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    test_file = out_dir / "test_sample_mod.py"
    report = out_dir / "report.md"
    assert test_file.is_file()
    assert report.is_file()
    report_text = report.read_text(encoding="utf-8")
    assert "pytest run" in report_text
    assert "passed" in report_text
    assert "pytest not installed" not in report_text
    assert "test_add_happy" in test_file.read_text(encoding="utf-8")


def test_analyze_coverage_cli_reports_and_emits_gaps(tmp_path: Path) -> None:
    source = tmp_path / "covered_mod.py"
    source.write_text(
        "def covered() -> int:\n"
        "    return 1\n\n\n"
        "def blind() -> int:\n"
        "    return 2\n",
        encoding="utf-8",
    )
    tests = tmp_path / "test_covered_mod.py"
    tests.write_text(
        "import covered_mod\n\n"
        "def test_covered():\n"
        "    assert covered_mod.covered() == 1\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "coverage_report"
    proc = subprocess.run(
        [
            sys.executable,
            str(_SCRIPTS_DIR / "analyze_coverage.py"),
            "-i", str(source),
            "-t", str(tests),
            "-o", str(out_dir),
            "--mode", "static",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    report = (out_dir / "report.md").read_text(encoding="utf-8")
    assert "blind" in report
    assert "Placeholder:" not in report
    gap_test = out_dir / "test_covered_mod_gaps.py"
    assert gap_test.is_file()
    assert "test_blind_happy" in gap_test.read_text(encoding="utf-8")
