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

"""Offline evals must pass and emit zero stderr tracebacks / exceptions (SPEC C.4/J.2)."""


import os
import subprocess
import sys
from pathlib import Path


def _pythonpath(repo_root: Path) -> str:
    existing = os.environ.get("PYTHONPATH", "")
    parts = [str(repo_root / "harness"), str(repo_root / "core")]
    if existing:
        parts.append(existing)
    return os.pathsep.join(parts)


def test_offline_evals_pass_with_empty_stderr() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    script = repo_root / "harness" / "evals" / "run_evals.py"
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=180,
        env={
            **os.environ,
            "PYTHONPATH": _pythonpath(repo_root),
        },
    )
    assert proc.returncode == 0, f"run_evals failed: {proc.stdout}\n{proc.stderr}"
    assert proc.stderr == "", f"stderr must be empty, got {len(proc.stderr)} bytes:\n{proc.stderr[:2000]}"
