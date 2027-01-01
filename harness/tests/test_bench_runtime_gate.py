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

"""Tests for the runtime benchmark threshold gate (P1-8)."""

import json
from pathlib import Path

from benchmarks import bench_runtime


def _record() -> dict[str, object]:
    return {
        "timestamp": "2027-01-01T00:00:00",
        "python": "3.14.0",
        "platform": "win32",
        "results": {
            "import_cold": {"value": 0.05},
            "import_leaf": {"value": 0.1},
            "ledger_append": {"value": 50000.0},
            "tokens_est": {"value": 10000.0},
            "session_roundtrip": {"value": {"save": 100.0, "load": 0.5}},
        }
    }


def test_gate_accepts_record_within_thresholds() -> None:
    assert bench_runtime.evaluate_gate(_record()) == []


def test_gate_rejects_min_and_max_violations() -> None:
    record = _record()
    results = record["results"]  # type: ignore[assignment]
    results["import_cold"]["value"] = 9.0  # type: ignore[index]
    results["ledger_append"]["value"] = 10.0  # type: ignore[index]
    failures = bench_runtime.evaluate_gate(record)
    assert any(f.startswith("import_cold:") and "> max" in f for f in failures)
    assert any(f.startswith("ledger_append:") and "< min" in f for f in failures)


def test_gate_rejects_nested_session_roundtrip_violation() -> None:
    record = _record()
    results = record["results"]  # type: ignore[assignment]
    results["session_roundtrip"]["value"]["save"] = 6000.0  # type: ignore[index]
    failures = bench_runtime.evaluate_gate(record)
    assert failures == ["session_roundtrip.save: 6000.0 > max 5000.0"]


def test_gate_fails_closed_for_missing_skipped_or_errored_benchmarks() -> None:
    record = _record()
    results = record["results"]  # type: ignore[assignment]
    results["import_cold"] = {"value": None, "skipped": "missing dependency"}
    results["tokens_est"] = {"value": None, "error": "boom"}
    del results["ledger_append"]
    failures = bench_runtime.evaluate_gate(record)
    assert any(f.startswith("import_cold:") and "missing dependency" in f for f in failures)
    assert any(f.startswith("tokens_est:") and "boom" in f for f in failures)
    assert "ledger_append: missing result" in failures


def test_cli_check_exit_code_and_record(monkeypatch, tmp_path: Path, capsys) -> None:
    record = _record()
    results = record["results"]  # type: ignore[assignment]
    results["tokens_est"]["value"] = 1.0  # type: ignore[index]
    monkeypatch.setattr(bench_runtime, "run_all", lambda: record)
    out = tmp_path / "bench.json"
    code = bench_runtime.main(["--check", "--json", str(out)])
    assert code == 1
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["gate"]["enabled"] is True
    assert payload["gate"]["passed"] is False
    assert any("tokens_est" in f for f in payload["gate"]["failures"])
    assert "benchmark gate FAILED" in capsys.readouterr().out


def test_cli_without_check_remains_measurement_only(monkeypatch, tmp_path: Path) -> None:
    record = _record()
    results = record["results"]  # type: ignore[assignment]
    results["import_cold"]["value"] = 99.0  # type: ignore[index]
    monkeypatch.setattr(bench_runtime, "run_all", lambda: record)
    out = tmp_path / "bench.json"
    assert bench_runtime.main(["--json", str(out)]) == 0
    assert "gate" not in json.loads(out.read_text(encoding="utf-8"))
