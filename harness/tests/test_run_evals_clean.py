"""Offline evals must pass and emit zero stderr tracebacks / exceptions (SPEC C.4/J.2)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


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
            **__import__("os").environ,
            "PYTHONPATH": f"{repo_root / 'harness'};{repo_root / 'core'}"
            if sys.platform == "win32"
            else f"{repo_root / 'harness'}:{repo_root / 'core'}",
        },
    )
    assert proc.returncode == 0, f"run_evals failed: {proc.stdout}\n{proc.stderr}"
    assert proc.stderr == "", f"stderr must be empty, got {len(proc.stderr)} bytes:\n{proc.stderr[:2000]}"
