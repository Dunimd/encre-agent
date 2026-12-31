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

"""Byte-level snapshot gate for every bundled ``.prompt`` template.

Run ``python harness/tools/prompt_snapshot.py --check`` to verify that prompt
bytes match the committed manifest, or ``--update`` to intentionally refresh
the manifest after a reviewed prompt change.
"""


import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_ROOT = ROOT / "harness" / "encre" / "prompts"
SNAPSHOT_PATH = ROOT / "harness" / "tools" / "prompt_snapshot.json"
PROMPT_VERSION = "0.5.1"


def build_snapshot() -> dict[str, dict[str, object]]:
    entries: dict[str, dict[str, object]] = {}
    for path in sorted(PROMPTS_ROOT.rglob("*.prompt")):
        rel = path.relative_to(ROOT).as_posix()
        data = path.read_bytes()
        entries[rel] = {
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    return entries


def check_snapshot() -> list[str]:
    if not SNAPSHOT_PATH.exists():
        return [f"snapshot manifest missing: {SNAPSHOT_PATH}"]
    payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    expected = payload.get("prompts", payload) if isinstance(payload, dict) else {}
    actual = build_snapshot()
    problems: list[str] = []
    for rel, meta in expected.items():
        if rel not in actual:
            problems.append(f"prompt removed: {rel}")
        elif actual[rel]["sha256"] != meta.get("sha256"):
            problems.append(
                f"prompt bytes changed: {rel} "
                f"(expected {meta.get('sha256')}, got {actual[rel]['sha256']})"
            )
    for rel in actual:
        if rel not in expected:
            problems.append(f"prompt added without snapshot: {rel}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--update", action="store_true")
    args = parser.parse_args()
    if args.update:
        snapshot = build_snapshot()
        payload = {
            "version": PROMPT_VERSION,
            "count": len(snapshot),
            "prompts": snapshot,
        }
        SNAPSHOT_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"prompt snapshot updated: {len(snapshot)} files")
        return 0
    problems = check_snapshot()
    for problem in problems:
        print(problem)
    if problems:
        print(f"prompt snapshot check FAILED: {len(problems)} problem(s)")
        return 1
    print(f"prompt snapshot OK: {len(build_snapshot())} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())