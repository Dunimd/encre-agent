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

"""Offline tests for the external benchmark runners (SPEC J.5)."""


import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from benchmarks import swebench_runner as swe_mod
from benchmarks.terminal_bench_agent import (
    EncreTerminalBenchAgent,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SWE_SCRIPT = REPO_ROOT / "harness" / "benchmarks" / "swebench_runner.py"
TB_SCRIPT = REPO_ROOT / "harness" / "benchmarks" / "terminal_bench_agent.py"
WORKFLOW_FILE = REPO_ROOT / ".github" / "workflows" / "benchmark-core.yml"
BENCHMARKS_MD = REPO_ROOT / "harness" / "benchmarks" / "BENCHMARKS.md"

_API_KEY_VARS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "ENCRE_API_KEY",
)


def _child_env(tmp_path: Path, *, strip_keys: bool = False) -> dict[str, str]:
    env = dict(os.environ)
    harness_dir = str(REPO_ROOT / "harness")
    core_dir = str(REPO_ROOT / "core")
    parts = [harness_dir, core_dir]
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    env["ENCRE_DATA_DIR"] = str(tmp_path / "encre-data")
    if strip_keys:
        for key in _API_KEY_VARS:
            env.pop(key, None)
    return env


def _write_dataset(tmp_path: Path, count: int = 3) -> tuple[Path, list[str]]:
    ids = [f"local__calc-{i:03d}" for i in range(1, count + 1)]
    lines = [
        json.dumps(
            {
                "instance_id": iid,
                "repo": "local/fixture-calc",
                "base_commit": "deadbeef",
                "problem_statement": (
                    f"Issue {iid}: calc.py add(a, b) returns a - b; make it add."
                ),
            }
        )
        for iid in ids
    ]
    ds = tmp_path / "dataset.jsonl"
    ds.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ds, ids


def _run_cli(
    script: Path,
    args: list[str],
    env: dict[str, str],
    timeout: float = 120.0,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(REPO_ROOT),
        env=env,
    )


def test_module_invocation_help(tmp_path):
    env = _child_env(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-m", "benchmarks.swebench_runner", "--help"],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(REPO_ROOT),
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    assert "--fixture-mode" in proc.stdout
    assert "--instance-ids" in proc.stdout


def test_swebench_fixture_cli_full_pipeline(tmp_path):
    ds, ids = _write_dataset(tmp_path, count=2)
    out = tmp_path / "out" / "predictions.jsonl"
    manifest_path = tmp_path / "out" / "manifest.json"
    env = _child_env(tmp_path)

    proc = _run_cli(
        SWE_SCRIPT,
        [
            "--dataset",
            str(ds),
            "--output",
            str(out),
            "--manifest",
            str(manifest_path),
            "--fixture-mode",
            "--model",
            "fixture-test-model",
            "--seed",
            "11",
            "--max-turns",
            "8",
        ],
        env,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    assert "OFFLINE FIXTURE MODE" in proc.stdout

    lines = [
        line
        for line in out.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 2
    preds = [json.loads(line) for line in lines]
    assert [p["instance_id"] for p in preds] == ids
    for pred in preds:
        assert set(pred) == {"instance_id", "model_name_or_path", "patch"}
        assert pred["instance_id"] in ids
        assert pred["model_name_or_path"] == "fixture-test-model"
        assert isinstance(pred["patch"], str) and pred["patch"].strip()
        assert "diff --git" in pred["patch"]
        assert "calc.py" in pred["patch"]
        assert "-    return a - b" in pred["patch"]
        assert "+    return a + b" in pred["patch"]
        assert "__pycache__" not in pred["patch"]

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["benchmark"] == "swebench"
    assert manifest["model"] == "fixture-test-model"
    assert isinstance(manifest["git_sha"], str) and manifest["git_sha"]
    assert manifest["seed"] == 11
    assert isinstance(manifest["timestamp"], str) and manifest["timestamp"]
    assert manifest["instance_count"] == 2
    assert manifest["instance_ids"] == ids
    assert manifest["fixture_mode"] is True
    assert "budget" in manifest and isinstance(manifest["budget"], dict)
    assert manifest["budget"]["max_turns"] == 8
    assert "timeout_s" in manifest["budget"]

    results = manifest["results"]
    assert len(results) == 2
    assert [r["instance_id"] for r in results] == ids
    for r in results:
        assert r["patch_nonempty"] is True
        assert isinstance(r["duration_s"], (int, float)) and r["duration_s"] >= 0
        assert r["tokens_used"] is None or isinstance(r["tokens_used"], int)
        assert r["error"] is None


def test_swebench_limit_and_instance_ids_filters(tmp_path):
    ds, ids = _write_dataset(tmp_path, count=3)
    env = _child_env(tmp_path)

    out_limit = tmp_path / "limit" / "predictions.jsonl"
    proc = _run_cli(
        SWE_SCRIPT,
        [
            "--dataset",
            str(ds),
            "--fixture-mode",
            "--limit",
            "1",
            "--output",
            str(out_limit),
        ],
        env,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in out_limit.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    assert json.loads(lines[0])["instance_id"] == ids[0]
    manifest = json.loads(
        (out_limit.parent / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["instance_count"] == 1
    assert manifest["instance_ids"] == [ids[0]]

    out_ids = tmp_path / "ids" / "predictions.jsonl"
    wanted = [ids[2], ids[0]]
    proc2 = _run_cli(
        SWE_SCRIPT,
        [
            "--dataset",
            str(ds),
            "--fixture-mode",
            "--instance-ids",
            ",".join(wanted),
            "--output",
            str(out_ids),
        ],
        env,
    )
    assert proc2.returncode == 0, proc2.stderr
    lines2 = [
        line for line in out_ids.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    assert len(lines2) == 2
    assert [json.loads(line)["instance_id"] for line in lines2] == wanted
    manifest2 = json.loads(
        (out_ids.parent / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest2["instance_count"] == 2
    assert manifest2["instance_ids"] == wanted


def test_swebench_fail_closed_gates(tmp_path, monkeypatch):
    ds, _ = _write_dataset(tmp_path, count=2)
    out = tmp_path / "refused" / "predictions.jsonl"
    env = _child_env(tmp_path, strip_keys=True)

    # 1. Neither --docker, --local-allow nor --fixture-mode -> non-zero exit, no output.
    proc = _run_cli(
        SWE_SCRIPT,
        ["--dataset", str(ds), "--output", str(out)],
        env,
        timeout=30,
    )
    assert proc.returncode != 0
    assert proc.returncode == 2
    assert not out.exists()
    assert "fail-closed" in proc.stderr

    # 2. Fail-closed fires even before attempting to read a nonexistent dataset.
    proc_missing = _run_cli(
        SWE_SCRIPT,
        [
            "--dataset",
            str(tmp_path / "does-not-exist.jsonl"),
            "--output",
            str(out),
        ],
        env,
        timeout=30,
    )
    assert proc_missing.returncode != 0
    assert not out.exists()

    # 3. Unit check: --docker requested but docker binary missing -> fail closed.
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(swe_mod.BenchmarkGateError):
        swe_mod.resolve_execution_mode(docker=True, local_allow=False)
    # --local-allow explicitly opts into local mode; fixture mode is offline.
    assert (
        swe_mod.resolve_execution_mode(docker=True, local_allow=True)
        == "local-allow"
    )
    assert swe_mod.resolve_execution_mode(fixture_mode=True) == "fixture"

    # 4. Real mode without API key in env fails closed before cloning/writing.
    for key in _API_KEY_VARS:
        monkeypatch.delenv(key, raising=False)

    async def _no_key_run() -> None:
        await swe_mod.run_instances(
            [{"instance_id": "x", "repo": "owner/repo", "problem_statement": "bug"}],
            output=out,
            local_allow=True,
            model="gpt-4o",
        )

    with pytest.raises(swe_mod.BenchmarkGateError):
        asyncio.run(_no_key_run())
    assert not out.exists()


def test_terminal_bench_fixture_cli(tmp_path):
    workdir = tmp_path / "container" / "app"
    output = tmp_path / "container" / "logs" / "trajectory.json"
    env = _child_env(tmp_path, strip_keys=True)

    proc = _run_cli(
        TB_SCRIPT,
        [
            "--fixture-mode",
            "--workdir",
            str(workdir),
            "--output",
            str(output),
            "--timeout",
            "120",
            "--instruction",
            "Write answer.txt containing 42",
        ],
        env,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    assert "OFFLINE FIXTURE MODE" in proc.stdout

    answer = workdir / "answer.txt"
    assert answer.exists()
    assert answer.read_text(encoding="utf-8").strip() == "42"

    assert output.exists() and output.stat().st_size > 0
    traj = json.loads(output.read_text(encoding="utf-8"))
    assert traj["exit_code"] == 0
    assert traj["fixture_mode"] is True
    assert traj["error"] is None
    assert traj["steps"], "trajectory steps must not be empty"
    tool_call_names = [
        s["name"] for s in traj["steps"] if s.get("type") == "tool_call_start"
    ]
    assert "bash" in tool_call_names
    assert "file_write" in tool_call_names
    assert any(s.get("type") == "tool_result" for s in traj["steps"])
    assert any(s.get("type") == "finish" for s in traj["steps"])


def test_terminal_bench_agent_class_interfaces(tmp_path):
    agent = EncreTerminalBenchAgent(fixture_mode=True, timeout=120.0)
    assert agent.name() == "encre"
    assert agent.version()

    workdir = tmp_path / "agent-work"
    output = tmp_path / "agent-logs" / "traj.jsonl"
    rc = asyncio.run(
        agent.run("Create answer.txt", workdir=str(workdir), output=str(output))
    )
    assert rc == 0
    assert agent.last_result.exit_code == 0
    assert (workdir / "answer.txt").read_text(encoding="utf-8") == "42"
    jsonl_lines = [
        json.loads(line)
        for line in output.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(jsonl_lines) > 2
    assert jsonl_lines[0]["type"] == "meta"

    logging_dir = tmp_path / "tb-logging"
    workdir2 = tmp_path / "tb-work2"
    result = asyncio.run(
        agent.perform_task(
            "Create answer.txt", None, logging_dir, workdir=str(workdir2)
        )
    )
    assert result.exit_code == 0
    assert Path(result.trajectory_path).exists()
    assert (workdir2 / "answer.txt").read_text(encoding="utf-8") == "42"


def test_terminal_bench_real_mode_requires_api_key(tmp_path):
    env = _child_env(tmp_path, strip_keys=True)
    workdir = tmp_path / "real-work"
    output = tmp_path / "real-logs" / "traj.json"
    proc = _run_cli(
        TB_SCRIPT,
        [
            "--workdir",
            str(workdir),
            "--output",
            str(output),
            "--instruction",
            "Do something",
            "--model",
            "gpt-4o",
        ],
        env,
        timeout=60,
    )
    assert proc.returncode != 0
    assert proc.returncode == 2
    assert not output.exists()
    assert "fixture-mode" in proc.stderr


def test_benchmark_workflow_yaml_and_docs():
    text = WORKFLOW_FILE.read_text(encoding="utf-8")
    wf = yaml.safe_load(text)
    assert wf["name"] == "Benchmark Core"

    on_block = wf.get("on", wf.get(True))
    assert on_block is not None
    inputs = on_block["workflow_dispatch"]["inputs"]
    assert set(
        [
            "benchmark",
            "model",
            "swe_limit",
            "instance_ids",
            "tb_version",
            "fixture_mode",
        ]
    ).issubset(inputs.keys())

    bench_in = inputs["benchmark"]
    assert bench_in["type"] == "choice"
    assert set(bench_in["options"]) == {"swebench", "terminal-bench"}

    assert inputs["model"]["type"] == "string"
    assert inputs["swe_limit"]["type"] == "string"
    assert inputs["swe_limit"]["default"] == "5"
    assert inputs["instance_ids"]["type"] == "string"
    assert inputs["instance_ids"]["default"] == ""
    assert inputs["tb_version"]["type"] == "string"
    assert inputs["tb_version"]["default"] == ""
    assert inputs["fixture_mode"]["type"] == "boolean"
    assert inputs["fixture_mode"]["default"] is False

    assert wf["permissions"] == {"contents": "read"}
    jobs = wf["jobs"]
    assert jobs
    job = next(iter(jobs.values()))
    assert job["runs-on"] == "ubuntu-latest"

    steps = job["steps"]
    uses = [s.get("uses", "") for s in steps]
    assert any(u.startswith("actions/checkout@") for u in uses)
    assert "actions/setup-python@v5" in uses
    assert any(u.startswith("actions/upload-artifact@v4") for u in uses)
    upload_step = next(
        s for s in steps if s.get("uses", "").startswith("actions/upload-artifact@v4")
    )
    assert upload_step.get("if") == "always()"

    # Secrets come only from secrets context via env, never echoed or hardcoded.
    assert "secrets.OPENAI_API_KEY" in text
    assert "secrets.ANTHROPIC_API_KEY" in text
    for line in text.splitlines():
        if "echo" in line.lower():
            assert "$OPENAI_API_KEY" not in line
            assert "$ANTHROPIC_API_KEY" not in line
            assert "${OPENAI_API_KEY}" not in line
            assert "${ANTHROPIC_API_KEY}" not in line
    assert not re.search(r"sk-[A-Za-z0-9]{16,}", text)
    assert not re.search(r"ghp_[A-Za-z0-9]{16,}", text)

    doc = BENCHMARKS_MD.read_text(encoding="utf-8")
    assert "# Harness Runtime Benchmarks" in doc  # original section preserved
    assert "同模型对照协议" in doc
    for needle in (
        "git_sha",
        "temperature",
        "seed",
        "instance_ids",
        "SWE-bench Verified",
        "Terminal-Bench",
        "不得" if "不得" in doc else "no online leaderboard",
    ):
        assert needle in doc
