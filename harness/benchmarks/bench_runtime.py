#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """Runtime performance benchmarks for the agent harness.

These are the *control group* for every optimisation batch: run them before
and after a change, compare, and only claim a win when the numbers move.

Benchmarks (each degrades to SKIPPED when its dependency is absent so the
suite always produces a comparable record):

    import_cold    fresh-interpreter ``import encre`` wall time
    import_leaf    fresh-interpreter import of a leaf module (contracts)
    ledger_append  EventSourcedBus/LedgerEvent append throughput (JSONL off)
    tokens_est     shared token-estimation throughput (Rust → tiktoken →
                   heuristic), counted through encre.utils.tokens

Usage::

    python benchmarks/bench_runtime.py               # human-readable
    python benchmarks/bench_runtime.py --json out    # machine record
    python benchmarks/bench_runtime.py --compare a.json b.json
    python benchmarks/bench_runtime.py --check       # threshold gate (CI)

Without ``--check`` the exit code is always 0 (a measurement tool).  With
``--check`` it exits 1 when any benchmark is missing/skipped/errored or
crosses its threshold in ``THRESHOLDS`` (generous regression guards, not
micro-optimisation targets).
"""


import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[1]
if str(HARNESS_ROOT) not in sys.path:
    sys.path.insert(0, str(HARNESS_ROOT))

_BENCH_SOURCE = (
    "import time as _t; _s = _t.perf_counter(); import {mod}; "
    "print(_t.perf_counter() - _s)"
)


def _fresh_import(mod: str, runs: int = 3) -> float:
    """Median wall time (s) of importing ``mod`` in a fresh interpreter."""
    samples = []
    for _ in range(runs):
        out = subprocess.run(
            [sys.executable, "-c", _BENCH_SOURCE.format(mod=mod)],
            capture_output=True, text=True, cwd=str(HARNESS_ROOT),
        )
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip()[:400])
        samples.append(float(out.stdout.strip()))
    return statistics.median(samples)


def _bench_import_cold() -> dict[str, object]:
    t = _fresh_import("encre")
    return {"metric": "s", "value": round(t, 4), "runs": 3}


def _bench_import_leaf() -> dict[str, object]:
    t = _fresh_import("encre.contracts")
    return {"metric": "s", "value": round(t, 4), "runs": 3}


def _bench_ledger_append(iterations: int = 5000) -> dict[str, object]:
    try:
        import asyncio

        from encre.events import EventSourcedBus
    except Exception as exc:  # deps missing
        return {"metric": "ops/s", "value": None, "skipped": str(exc)[:120]}
    bus = EventSourcedBus()
    try:
        payload = {"role": "assistant", "content": "x" * 512, "turn": 1}

        async def _run() -> float:
            t0 = time.perf_counter()
            for i in range(iterations):
                await bus.emit("bench.phase", **{**payload, "i": i})
            return time.perf_counter() - t0

        dt = asyncio.run(_run())
    finally:
        bus.close()
    return {"metric": "ops/s", "value": round(iterations / dt, 1)}


def _bench_tokens_est(iterations: int = 20000) -> dict[str, object]:
    try:
        from encre.utils.tokens import estimate_tokens
        sample = ("def example_function(arg_one, arg_two):\n"
                  '    """Docstring."""\n'
                  "    return arg_one + arg_two\n") * 20
        estimate_tokens(sample)  # warm up encodings
        t0 = time.perf_counter()
        for _ in range(iterations):
            estimate_tokens(sample)
        dt = time.perf_counter() - t0
    except Exception as exc:
        return {"metric": "ops/s", "value": None, "skipped": str(exc)[:120]}
    return {"metric": "ops/s", "value": round(iterations / dt, 1)}


def _bench_session_roundtrip() -> dict[str, object]:
    try:
        from encre.config import EncreConfig
        from encre.session import EncreSession
    except Exception as exc:
        return {"metric": "ms", "value": None, "skipped": str(exc)[:120]}
    with tempfile.TemporaryDirectory() as tmp:
        session = EncreSession(EncreConfig(model="bench", backend_type="openai"))
        session.add_message("user", "bench " * 200)
        session.add_message("assistant", "reply " * 200)
        t0 = time.perf_counter()
        session.save_to_dir(tmp)
        dt_save = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        EncreSession.load_from_dir(tmp, EncreConfig(model="bench", backend_type="openai"))
        dt_load = (time.perf_counter() - t0) * 1000
    return {"metric": "ms", "value": {"save": round(dt_save, 2), "load": round(dt_load, 2)}}


# Regression-guard thresholds.  Deliberately generous so slow shared CI
# runners do not flake; they catch order-of-magnitude regressions only.
THRESHOLDS: dict[str, dict[str, object]] = {
    "import_cold": {"max": 2.0},
    "import_leaf": {"max": 2.0},
    "ledger_append": {"min": 1_000.0},
    "tokens_est": {"min": 500.0},
    "session_roundtrip": {
        "fields": {
            "save": {"max": 5_000.0},
            "load": {"max": 5_000.0},
        }
    },
}


def _threshold_violation(label: str, value: object, rule: dict[str, object]) -> str | None:
    """Return a human-readable violation for one numeric value, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"{label}: non-numeric value {value!r}"
    if "min" in rule and value < float(rule["min"]):  # type: ignore[arg-type]
        return f"{label}: {value} < min {rule['min']}"
    if "max" in rule and value > float(rule["max"]):  # type: ignore[arg-type]
        return f"{label}: {value} > max {rule['max']}"
    return None


def evaluate_gate(
    record: dict[str, object],
    thresholds: dict[str, dict[str, object]] | None = None,
) -> list[str]:
    """Evaluate a benchmark record against *thresholds*.

    Returns the list of gate failures (empty means pass).  Missing, skipped
    or errored benchmarks count as failures: a gate must not silently pass
    when a required measurement did not run.
    """
    rules = THRESHOLDS if thresholds is None else thresholds
    results = record.get("results")
    results = results if isinstance(results, dict) else {}
    failures: list[str] = []
    for name, rule in rules.items():
        entry = results.get(name)
        if not isinstance(entry, dict):
            failures.append(f"{name}: missing result")
            continue
        value = entry.get("value")
        if value is None:
            detail = entry.get("skipped") or entry.get("error") or "no value"
            failures.append(f"{name}: measurement unavailable ({detail})")
            continue
        if "fields" in rule:
            fields = rule["fields"]
            if not isinstance(value, dict):
                failures.append(f"{name}: expected per-field metrics, got {value!r}")
                continue
            for field, subrule in fields.items():  # type: ignore[union-attr]
                if field not in value:
                    failures.append(f"{name}.{field}: missing metric")
                    continue
                problem = _threshold_violation(f"{name}.{field}", value[field], subrule)  # type: ignore[index]
                if problem:
                    failures.append(problem)
            continue
        problem = _threshold_violation(name, value, rule)
        if problem:
            failures.append(problem)
    return failures


BENCHES = {
    "import_cold": _bench_import_cold,
    "import_leaf": _bench_import_leaf,
    "ledger_append": _bench_ledger_append,
    "tokens_est": _bench_tokens_est,
    "session_roundtrip": _bench_session_roundtrip,
}


def run_all() -> dict[str, object]:
    record: dict[str, object] = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "results": {},
    }
    for name, fn in BENCHES.items():
        try:
            record["results"][name] = fn()  # type: ignore[call-arg]
        except Exception as exc:
            record["results"][name] = {"value": None, "error": str(exc)[:200]}
    return record


def _fmt(record: dict[str, object]) -> str:
    lines = [f"harness runtime benchmarks — {record['timestamp']} "
             f"(py {record['python']}, {record['platform']})"]
    for name, r in record["results"].items():  # type: ignore[union-attr]
        v = r.get("value")
        if v is None:
            lines.append(f"  {name:<18} SKIPPED  {r.get('skipped') or r.get('error', '')}")
        else:
            unit = r.get("metric", "?")
            lines.append(f"  {name:<18} {v} {unit}")
    return "\n".join(lines)


def _compare(a: dict, b: dict) -> str:
    lines = [f"{'bench':<18} {'A':>12} {'B':>12} {'delta':>10}"]
    for name in BENCHES:
        va, vb = a["results"].get(name, {}).get("value"), b["results"].get(name, {}).get("value")
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and va and vb:
            delta = (vb - va) / va * 100
            lines.append(f"{name:<18} {va:>12.2f} {vb:>12.2f} {delta:>+9.1f}%")
        else:
            lines.append(f"{name:<18} {str(va):>12} {str(vb):>12} {'—':>10}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", metavar="PATH", help="write the machine record here")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"),
                    help="compare two previously saved JSON records")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 when any benchmark misses its threshold")
    args = ap.parse_args(argv)

    if args.compare:
        a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare)
        print(_compare(a, b))
        return 0

    record = run_all()
    print(_fmt(record))
    exit_code = 0
    if args.check:
        failures = evaluate_gate(record)
        record["gate"] = {
            "enabled": True,
            "passed": not failures,
            "failures": failures,
            "thresholds": THRESHOLDS,
        }
        if failures:
            exit_code = 1
            print("\nbenchmark gate FAILED:")
            for failure in failures:
                print(f"  - {failure}")
        else:
            print("\nbenchmark gate OK")
    if args.json:
        Path(args.json).write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nrecord written: {args.json}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
