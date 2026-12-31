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

"""Outcome-based grading for the benchmark runner.

A task's ``verify`` command is the authoritative success signal: the runner
checks the real exit code / stdout of the verification process instead of
relying on the agent's prose.  These tests drive the real subprocess path.
"""

import importlib.util
import sys
import time
from pathlib import Path

import pytest

_RUNNER = Path(__file__).resolve().parents[1] / "benchmarks" / "runner.py"
_SPEC = importlib.util.spec_from_file_location("encre_benchmark_runner", _RUNNER)
assert _SPEC and _SPEC.loader
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_verifier_absent_is_not_configured(tmp_path: Path):
    result = runner._run_verifier({}, str(tmp_path))
    assert result == {"configured": False}


def test_verifier_success_checks_exit_code_and_stdout(tmp_path: Path):
    task = {
        "verify": {
            "cmd": _python("print('3 passed')"),
            "stdout_contains": ["3 passed"],
        }
    }
    result = runner._run_verifier(task, str(tmp_path))
    assert result["configured"] is True
    assert result["passed"] is True
    assert result["returncode"] == 0
    assert result["missing_stdout"] == []
    assert result["timed_out"] is False


def test_verifier_nonzero_exit_fails_even_when_agent_claims_success(tmp_path: Path):
    task = {"verify": {"cmd": _python("raise SystemExit(1)")}}
    result = runner._run_verifier(task, str(tmp_path))
    assert result["passed"] is False
    assert result["returncode"] == 1
    assert "exit code 1" in result["error"]

    # Even a "completed" turn and a matching text score cannot override a
    # failed real verification.
    ok_text = runner.score_task_output({"must_include": ["done"]}, "all done")
    attribution = {"reason": "completed", "detail": ""}
    assert runner._determine_success(
        task, ok_text, attribution, [], result
    ) is False
    assert runner._determine_success(
        {"verify": {"cmd": _python("print('ok')")}},
        {"passed": True},
        attribution,
        [],
        {"configured": True, "passed": True},
    ) is True


def test_verifier_missing_stdout_token_fails(tmp_path: Path):
    task = {
        "verify": {
            "cmd": _python("print('1 failed')"),
            "stdout_contains": ["1 passed"],
        }
    }
    result = runner._run_verifier(task, str(tmp_path))
    assert result["passed"] is False
    assert result["missing_stdout"] == ["1 passed"]


def test_verifier_timeout_fails_closed(tmp_path: Path):
    task = {
        "verify": {
            "cmd": _python("import time; time.sleep(10)"),
            "timeout_seconds": 0.3,
        }
    }
    started = time.time()
    result = runner._run_verifier(task, str(tmp_path))
    assert result["passed"] is False
    assert result["timed_out"] is True
    assert time.time() - started < 5


@pytest.mark.parametrize(
    "spec",
    [
        "python -c pass",  # not an object
        {"cmd": ""},  # empty command
        {"cmd": []},
        {"cmd": 123},
    ],
)
def test_malformed_verifier_spec_fails_closed(tmp_path: Path, spec):
    result = runner._run_verifier({"verify": spec}, str(tmp_path))
    assert result["configured"] is True
    assert result["passed"] is False
    assert result["error"]


def test_verifier_cwd_is_resolved_against_workspace(tmp_path: Path):
    sub = tmp_path / "sub"
    sub.mkdir()
    task = {
        "verify": {
            "cmd": _python("import os; print(os.path.basename(os.getcwd()))"),
            "cwd": "sub",
            "stdout_contains": ["sub"],
        }
    }
    result = runner._run_verifier(task, str(tmp_path))
    assert result["passed"] is True


def test_legacy_success_rules_still_work():
    attribution = {"reason": "completed", "detail": ""}
    passed_text = {"passed": True}
    # No declared signals: completion attribution decides.
    assert runner._determine_success({}, passed_text, attribution, []) is True
    assert runner._determine_success({}, passed_text, {"reason": "error", "detail": ""}, []) is False
    # Files + text remain a conjunction.
    assert runner._determine_success(
        {"expected_files": ["a.txt"], "must_include": ["x"]}, passed_text, attribution, []
    ) is True
    assert runner._determine_success(
        {"expected_files": ["a.txt"], "must_include": ["x"]}, passed_text, attribution, ["a.txt"]
    ) is False
