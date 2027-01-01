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

"""Offline eval coverage and runner-contract tests for SPEC J.4."""


import asyncio
import importlib.util
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EVALS_DIR = REPO_ROOT / "harness" / "evals"
RUN_EVALS_PATH = EVALS_DIR / "run_evals.py"

SPEC_COVERAGE_KEYS = {
    "scoped_deny_bypass",
    "same_turn_duplicate_write",
    "ledger_fail_closed",
    "fence_invalidation",
    "hitl_resume_paired",
    "structured_output_correction",
    "parallel_read_serial_write",
    "timeout_cancel_pairing",
    "context_overflow_compact",
    "budget_exhaustion",
    "loop_detection",
    "model_fallback",
    "untrusted_wrap",
    "subagent_isolation",
    "stale_file_edit",
}


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _evals_mod() -> ModuleType:
    return _load_module("encre_evals_run_coverage_tests", RUN_EVALS_PATH)


def _run_cli(*args: str, timeout: float = 120.0) -> subprocess.CompletedProcess[str]:
    existing = os.environ.get("PYTHONPATH", "")
    parts = [str(REPO_ROOT / "harness"), str(REPO_ROOT / "core")]
    if existing:
        parts.append(existing)
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(parts),
        "ENCRE_DATA_DIR": str(Path(os.environ.get("TEMP", str(REPO_ROOT))) / "encre-evals-pytest-sub"),
    }
    return subprocess.run(
        [sys.executable, str(RUN_EVALS_PATH), *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def test_load_tasks_default_and_load_all_coverage() -> None:
    mod = _evals_mod()
    original = mod.load_tasks()
    assert len(original) == 20, "default load_tasks() must still read only tasks.jsonl (20 tasks)"

    tasks = mod.load_all_tasks()
    assert len(tasks) >= 106
    ids = [t["id"] for t in tasks]
    assert len(ids) == len(set(ids)), "task ids must be globally unique"

    cats = Counter(t["category"] for t in tasks)
    assert len(cats) >= 10, f"expected >=10 categories, got {sorted(cats)}"
    assert all(count >= 8 for count in cats.values()), f"category below minimum: {cats}"
    expected_cats = {
        "text", "tool", "compaction", "recovery", "security",
        "idempotency", "hitl", "structured", "concurrency", "modes",
    }
    assert expected_cats <= set(cats), f"missing core categories: {expected_cats - set(cats)}"

    cov: Counter[str] = Counter()
    for t in tasks:
        for key in t.get("covers") or []:
            cov[key] += 1
    missing = {k: cov[k] for k in SPEC_COVERAGE_KEYS if cov[k] < 2}
    assert not missing, f"coverage keys with fewer than 2 scenarios: {missing}"


def test_baseline_file_covers_all_tasks_and_all_passed() -> None:
    mod = _evals_mod()
    tasks = mod.load_all_tasks()
    baseline = mod.load_baseline()
    btasks = baseline.get("tasks") or {}
    missing = [t["id"] for t in tasks if t["id"] not in btasks]
    assert not missing, f"baseline.json missing task entries: {missing[:10]}"
    assert all(btasks[t["id"]].get("passed") for t in tasks)


def test_load_all_tasks_rejects_duplicate_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _evals_mod()
    (tmp_path / "tasks.jsonl").write_text(
        json.dumps({"id": "dup-id", "category": "text", "script": [{"text": "a"}]}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "tasks_more.jsonl").write_text(
        json.dumps({"id": "dup-id", "category": "text", "script": [{"text": "b"}]}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "EVALS_DIR", tmp_path)
    with pytest.raises(SystemExit, match="duplicate task id"):
        mod.load_all_tasks()


def test_save_baseline_merges_instead_of_clearing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _evals_mod()
    bpath = tmp_path / "baseline.json"
    bpath.write_text(
        json.dumps({"version": 1, "tasks": {"existing-task": {"passed": True, "backend_calls": 1, "text_len": 5, "elapsed_ms": 10}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "BASELINE_PATH", bpath)
    mod.save_baseline(
        [mod.Result(task_id="new-task", category="text", passed=True, backend_calls=2, text_len=9, elapsed_ms=15)]
    )
    saved = json.loads(bpath.read_text(encoding="utf-8"))["tasks"]
    assert "existing-task" in saved, "partial save_baseline must not wipe other tasks"
    assert saved["existing-task"]["backend_calls"] == 1
    assert saved["new-task"]["passed"] is True and saved["new-task"]["backend_calls"] == 2


def test_new_check_keys_enforced() -> None:
    mod = _evals_mod()
    good = {
        "events": ["Finish"],
        "text": "hello",
        "tool_results": ["alpha-ok", "beta-ok"],
        "finish_reason": "stop",
        "finish_error": None,
        "structured_output": {"answer": 7},
        "error_code": "structured_output_invalid",
    }
    ok_expect = {
        "tool_results_not_contain": ["never-here"],
        "min_tool_results": 2,
        "structured_equals": {"answer": 7},
        "error_code": "structured_output_invalid",
    }
    r_ok = mod.Result(task_id="t", category="structured", passed=False)
    mod._check({"expect": ok_expect}, r_ok, good)
    assert r_ok.failures == [], f"valid expectations failed: {r_ok.failures}"

    for bad_expect in (
        {"tool_results_not_contain": ["alpha-ok"]},
        {"min_tool_results": 3},
        {"structured_equals": {"answer": 8}},
        {"structured_is_none": True},
        {"error_code": "wrong_code"},
    ):
        r_bad = mod.Result(task_id="t", category="structured", passed=False)
        mod._check({"expect": bad_expect}, r_bad, good)
        assert r_bad.failures, f"expectation should have failed but passed: {bad_expect}"

    r_none = mod.Result(task_id="t", category="structured", passed=False)
    mod._check({"expect": {"structured_is_none": True}}, r_none, {**good, "structured_output": None})
    assert r_none.failures == []


def test_cli_flags_exit_codes_and_empty_stderr(tmp_path: Path) -> None:
    custom = tmp_path / "custom_tasks.jsonl"
    rows = [
        {
            "id": "custom-should-pass",
            "category": "text",
            "script": [{"text": "custom ok"}],
            "expect": {"final_text_contains": ["custom ok"], "finish_reason": "stop"},
        },
        {
            "id": "custom-must-fail",
            "category": "text",
            "script": [{"text": "actual output"}],
            "expect": {"final_text_contains": ["IMPOSSIBLE-EXPECTED-TEXT"]},
        },
    ]
    custom.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    p_pass = _run_cli("--tasks", str(custom), "--id", "custom-should-pass", "--verbose")
    assert p_pass.returncode == 0, p_pass.stdout
    assert p_pass.stderr == ""
    assert "custom-should-pass" in p_pass.stdout

    p_fail = _run_cli("--tasks", str(custom), "--id", "custom-must-fail")
    assert p_fail.returncode != 0
    assert p_fail.returncode == 1
    assert p_fail.stderr == "", f"stderr not empty on failure: {p_fail.stderr[:500]}"
    assert "custom-must-fail" in p_fail.stdout

    p_fail_verbose = _run_cli("--tasks", str(custom), "--id", "custom-must-fail", "--verbose", "--json")
    assert p_fail_verbose.returncode != 0
    assert p_fail_verbose.stderr == ""
    payload = json.loads(p_fail_verbose.stdout[p_fail_verbose.stdout.find("{"):])
    assert payload["passed"] == 0 and payload["total"] == 1

    p_none = _run_cli("--category", "no-such-category-xyz")
    assert p_none.returncode != 0
    assert p_none.stderr == ""


def test_scenarios_execute_and_restore_process_globals(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import encre.backend as backend_module
    import encre.kernel.services as kernel_services
    import encre.tools.validation as validation_module

    monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
    evals_dir_str = str(EVALS_DIR)
    if evals_dir_str not in sys.path:
        sys.path.insert(0, evals_dir_str)
    scenario_hooks = importlib.import_module("scenario_hooks")
    hooks_src = Path(scenario_hooks.__file__).read_text(encoding="utf-8")
    assert "import run_evals" not in hooks_src, "scenario_hooks.py must never import run_evals"

    mod = _evals_mod()
    by_id = {t["id"]: t for t in mod.load_all_tasks()}
    sample_ids = [
        "recovery-model-fallback-model-unavailable",
        "idempotency-ledger-fail-closed-read-failure",
        "concurrency-subagent-context-session-isolation",
    ]
    orig_create = backend_module.create_backend
    orig_get_store = kernel_services.get_store
    orig_plugin_names = set(validation_module._PLUGIN_TOOL_NAMES)

    for tid in sample_ids:
        r = asyncio.run(mod.run_task(by_id[tid]))
        assert r.passed, f"{tid} failed: {r.failures}"
        assert os.environ.get("ENCRE_DATA_DIR") == str(tmp_path), "ENCRE_DATA_DIR leaked"
        assert backend_module.create_backend is orig_create, "create_backend monkeypatch not restored"
        assert kernel_services.get_store is orig_get_store, "get_store monkeypatch not restored"
        assert set(validation_module._PLUGIN_TOOL_NAMES) == orig_plugin_names, "plugin tool names not restored"
