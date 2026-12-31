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

__doc__ = """Environment, repository and tool helpers for the SWE-bench runner.

Imported and re-exported by :mod:`benchmarks.swebench_runner` so existing
callers of ``swe_mod.<helper>`` continue to resolve every helper.
"""


import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_ROOT = REPO_ROOT / "core"
for _p in (str(HARNESS_ROOT), str(CORE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from encre.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_REAL_DATASET_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=princeton-nlp%2FSWE-bench_Verified&config=default&split=test"
    "&offset=0&length=100"
)

DEFAULT_FIXTURE_BUGGY = "return a - b"
DEFAULT_FIXTURE_FIXED = "return a + b"
DEFAULT_FIXTURE_FILE = "calc.py"
DEFAULT_FIXTURE_CONTENT = (
    '"""Tiny calculator fixture module."""\n'
    "\n"
    "\n"
    "def add(a, b):\n"
    "    return a - b\n"
)



class BenchmarkGateError(RuntimeError):
    """Raised when fail-closed execution policy refuses to run."""


# --------------------------------------------------------------------------- #
# Pure sync helpers (safe to call directly from sync main or via to_thread)
# --------------------------------------------------------------------------- #
def _run_subprocess(
    args: list[str] | str,
    *,
    cwd: str | Path | None = None,
    timeout: float = 120.0,
    shell: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        shell=shell,
        env=env,
    )


def _git(args: list[str], cwd: str | Path, timeout: float = 120.0) -> str:
    proc = _run_subprocess(
        ["git", *args], cwd=cwd, timeout=timeout
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:500]
        raise RuntimeError(f"git {args[0]} failed ({proc.returncode}): {detail}")
    return proc.stdout or ""


def repo_git_sha() -> str:
    """Return the repository's ``HEAD`` SHA, or ``'unknown'`` on failure."""
    try:
        proc = _run_subprocess(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, timeout=15.0
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception as exc:
        logger.debug("git rev-parse HEAD failed: %s", exc)
    return "unknown"


def _read_text_sync(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def _write_text_sync(path: str | Path, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _append_jsonl_sync(path: str | Path, record: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_json_sync(path: str | Path, payload: dict[str, Any]) -> None:
    _write_text_sync(
        path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )


def _rmtree_sync(path: str | Path) -> None:
    shutil.rmtree(str(path), ignore_errors=True)


def _ensure_data_dir_sync() -> str:
    root = os.environ.get("ENCRE_DATA_DIR")
    if root:
        return root
    new_dir = tempfile.mkdtemp(prefix="encre-bench-data-")
    os.environ["ENCRE_DATA_DIR"] = new_dir
    return new_dir


# --------------------------------------------------------------------------- #
# Dataset loading
# --------------------------------------------------------------------------- #
def _parse_dataset_text(text: str) -> list[dict[str, Any]]:
    stripped = text.strip()
    if not stripped:
        return []
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        data = None
    if data is not None:
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
        if isinstance(data, dict):
            if isinstance(data.get("rows"), list):
                out: list[dict[str, Any]] = []
                for entry in data["rows"]:
                    if isinstance(entry, dict):
                        row = entry.get("row", entry)
                        if isinstance(row, dict):
                            out.append(row)
                return out
            for key in ("instances", "data", "items"):
                if isinstance(data.get(key), list):
                    return [d for d in data[key] if isinstance(d, dict)]
            if "instance_id" in data:
                return [data]
    instances: list[dict[str, Any]] = []
    for line_no, line in enumerate(stripped.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON on dataset line {line_no}: {exc}") from exc
        if isinstance(obj, dict):
            instances.append(obj)
    return instances


def default_fixture_instances() -> list[dict[str, Any]]:
    """Two deterministic offline fixture instances (no network needed)."""
    return [
        {
            "instance_id": "fixture-calc-001",
            "repo": "local/fixture-calc",
            "base_commit": "",
            "problem_statement": (
                "The add(a, b) function in calc.py subtracts b from a instead "
                "of adding them. Fix add() so that add(2, 3) == 5."
            ),
        },
        {
            "instance_id": "fixture-calc-002",
            "repo": "local/fixture-calc",
            "base_commit": "",
            "problem_statement": (
                "calc.py has a broken add() implementation using subtraction "
                "rather than addition. Make add(a, b) return a + b."
            ),
        },
    ]


def load_dataset_sync(
    dataset_arg: str | None, *, fixture_mode: bool = False
) -> tuple[list[dict[str, Any]], str]:
    """Load SWE-bench instances from JSONL / JSON path or HTTP(S) URL."""
    if not dataset_arg:
        if fixture_mode:
            return default_fixture_instances(), "<builtin-fixture-dataset>"
        text = _fetch_url_text_sync(DEFAULT_REAL_DATASET_URL)
        instances = _parse_dataset_text(text)
        return instances, DEFAULT_REAL_DATASET_URL

    if dataset_arg.startswith(("http://", "https://")):
        text = _fetch_url_text_sync(dataset_arg)
        return _parse_dataset_text(text), dataset_arg

    text = _read_text_sync(dataset_arg)
    return _parse_dataset_text(text), str(dataset_arg)


def _fetch_url_text_sync(url: str, timeout: float = 60.0) -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": "encre-benchmark-runner/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def filter_instances(
    instances: list[dict[str, Any]],
    *,
    instance_ids: str | list[str] | None = None,
    limit: int | None = None,
    seed: int = 0,
) -> list[dict[str, Any]]:
    """Filter dataset instances by explicit id list (in given order) and limit."""
    out = list(instances)
    if instance_ids:
        if isinstance(instance_ids, str):
            wanted = [x.strip() for x in instance_ids.split(",") if x.strip()]
        else:
            wanted = [str(x).strip() for x in instance_ids if str(x).strip()]
        by_id = {
            str(inst.get("instance_id")): inst for inst in out
        }
        out = [by_id[i] for i in wanted if i in by_id]
    if limit is not None and limit >= 0:
        out = out[: int(limit)]
    return out


# --------------------------------------------------------------------------- #
# Workspace + Docker lifecycle (sync functions)
# --------------------------------------------------------------------------- #
def prepare_fixture_repo_sync(inst: dict[str, Any], workdir: Path) -> str:
    """Create a clean local git repo with a small ``calc.py`` bug and commit it."""
    workdir.mkdir(parents=True, exist_ok=True)
    files = inst.get("fixture_files")
    target_file = str(inst.get("fixture_file") or DEFAULT_FIXTURE_FILE)
    if isinstance(files, dict) and files:
        for rel, content in files.items():
            dest = workdir / str(rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(str(content), encoding="utf-8", newline="\n")
    else:
        buggy = str(inst.get("fixture_buggy", DEFAULT_FIXTURE_BUGGY))
        default_src = DEFAULT_FIXTURE_CONTENT.replace(DEFAULT_FIXTURE_BUGGY, buggy)
        dest = workdir / target_file
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(default_src, encoding="utf-8", newline="\n")

    _git(["init"], workdir)
    _git(["config", "core.autocrlf", "false"], workdir)
    _exclude_pycache_sync(workdir)
    _git(["add", "-A"], workdir)
    _git(
        [
            "-c",
            "user.name=encre-benchmark",
            "-c",
            "user.email=encre-benchmark@localhost",
            "commit",
            "-m",
            "base commit",
        ],
        workdir,
    )
    return _git(["rev-parse", "HEAD"], workdir).strip()


def prepare_real_repo_sync(inst: dict[str, Any], workdir: Path) -> None:
    """Clone ``repo`` and checkout ``base_commit`` without applying gold patches."""
    workdir.parent.mkdir(parents=True, exist_ok=True)
    repo_ref = str(inst.get("repo") or "").strip()
    if not repo_ref:
        raise ValueError(f"instance {inst.get('instance_id')!r} missing 'repo'")

    if repo_ref.startswith(("http://", "https://", "git@", "ssh://")) or "://" in repo_ref:
        url = repo_ref
    elif os.path.isdir(repo_ref):
        url = str(Path(repo_ref).resolve())
    elif "/" in repo_ref:
        url = f"https://github.com/{repo_ref}.git"
    else:
        raise ValueError(f"cannot resolve repo {repo_ref!r}")

    _git(["clone", "--no-tags", url, str(workdir)], workdir.parent, timeout=600.0)
    base_commit = str(inst.get("base_commit") or "").strip()
    if base_commit:
        _git(["checkout", base_commit], workdir, timeout=120.0)
    _git(["config", "core.autocrlf", "false"], workdir)
    _exclude_pycache_sync(workdir)


def _exclude_pycache_sync(workdir: Path) -> None:
    """Keep bytecode caches out of the patch without touching tracked files."""
    exclude_file = workdir / ".git" / "info" / "exclude"
    existing = (
        exclude_file.read_text(encoding="utf-8", errors="ignore")
        if exclude_file.exists()
        else ""
    )
    additions = [line for line in ("__pycache__/", "*.pyc") if line not in existing]
    if additions:
        exclude_file.parent.mkdir(parents=True, exist_ok=True)
        with exclude_file.open("a", encoding="utf-8", newline="\n") as fh:
            for line in additions:
                fh.write(line + "\n")


def git_diff_sync(workdir: Path) -> str:
    """Collect ``git diff`` (with intent-to-add so new files are included)."""
    if not (workdir / ".git").exists():
        return ""
    try:
        _git(["add", "-N", "--", "."], workdir, timeout=60.0)
        return _git(["-c", "core.quotepath=false", "diff", "--no-color"], workdir, timeout=60.0)
    except Exception:
        try:
            proc = _run_subprocess(["git", "diff"], cwd=workdir, timeout=30.0)
            return proc.stdout or ""
        except Exception:
            return ""


def _run_local_shell(command: str, cwd: str, timeout_s: float) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
        return {
            "success": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": (proc.stdout or "")[-20000:],
            "stderr": (proc.stderr or "")[-10000:],
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "exit_code": 124,
            "stdout": "",
            "stderr": f"command timed out after {timeout_s}s",
        }
    except Exception as exc:
        return {
            "success": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": f"{type(exc).__name__}: {exc}",
        }


def _run_container_shell(
    container_id: str, workdir_in_container: str, command: str, timeout_s: float
) -> dict[str, Any]:
    try:
        proc = _run_subprocess(
            ["docker", "exec", "-w", workdir_in_container, container_id, "sh", "-c", command],
            timeout=timeout_s + 5.0,
        )
        return {
            "success": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": (proc.stdout or "")[-20000:],
            "stderr": (proc.stderr or "")[-10000:],
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "exit_code": 124,
            "stdout": "",
            "stderr": f"container command timed out after {timeout_s}s",
        }
    except Exception as exc:
        return {
            "success": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": f"{type(exc).__name__}: {exc}",
        }


def start_docker_container_sync(
    workdir: Path,
    image: str,
    *,
    workdir_in_container: str = "/testbed",
    pass_env_names: tuple[str, ...] = (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "ENCRE_API_KEY",
        "OPENAI_BASE_URL",
        "ENCRE_BASE_URL",
    ),
) -> str:
    """Start an isolated container with ``workdir`` mounted, returning its id.

    Environment variables are forwarded by *name only* (``-e NAME``), so secret
    values never appear on the command line.
    """
    args = ["docker", "run", "-d", "--rm"]
    for name in pass_env_names:
        if os.environ.get(name):
            args.extend(["-e", name])
    args.extend(
        [
            "-v",
            f"{workdir.resolve()}:{workdir_in_container}",
            "-w",
            workdir_in_container,
            image,
            "sh",
            "-c",
            "while true; do sleep 3600; done",
        ]
    )
    proc = _run_subprocess(args, timeout=180.0)
    if proc.returncode != 0:
        raise RuntimeError(
            f"failed to start docker container for image {image!r}: "
            f"{(proc.stderr or '').strip()[:400]}"
        )
    return proc.stdout.strip()


def stop_docker_container_sync(container_id: str) -> None:
    if not container_id:
        return
    try:
        _run_subprocess(["docker", "rm", "-f", container_id], timeout=30.0)
    except Exception as exc:
        logger.debug("docker container cleanup failed: %s", exc)


# --------------------------------------------------------------------------- #
# Model credentials / backend resolution (keys read ONLY from env)
# --------------------------------------------------------------------------- #
def infer_backend_type(model: str, explicit: str = "") -> str:
    bt = (explicit or os.environ.get("ENCRE_BACKEND_TYPE") or "").strip().lower()
    if bt:
        return bt
    m = model.lower()
    if "claude" in m or "anthropic" in m:
        return "anthropic"
    if "gemini" in m:
        return "google"
    base_url = os.environ.get("OPENAI_BASE_URL") or os.environ.get("ENCRE_BASE_URL")
    if base_url:
        return "openai_compatible"
    return "openai"


def resolve_api_credentials(
    model: str, backend_type: str = ""
) -> tuple[str, str, str, str]:
    """Return ``(backend_type, api_key, base_url, missing_hint)`` from env only."""
    bt = infer_backend_type(model, backend_type)
    api_key = os.environ.get("ENCRE_API_KEY") or ""
    if bt == "anthropic":
        api_key = api_key or os.environ.get("ANTHROPIC_API_KEY") or ""
        hint = "ANTHROPIC_API_KEY or ENCRE_API_KEY"
        base_url = os.environ.get("ANTHROPIC_BASE_URL") or os.environ.get("ENCRE_BASE_URL") or ""
    elif bt == "google":
        api_key = api_key or os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY") or ""
        hint = "GOOGLE_API_KEY / GEMINI_API_KEY or ENCRE_API_KEY"
        base_url = os.environ.get("GOOGLE_BASE_URL") or os.environ.get("ENCRE_BASE_URL") or ""
    else:
        api_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        hint = "OPENAI_API_KEY or ENCRE_API_KEY"
        base_url = os.environ.get("OPENAI_BASE_URL") or os.environ.get("ENCRE_BASE_URL") or ""
    return bt, api_key, base_url, hint


# --------------------------------------------------------------------------- #
# Tools & ScriptedBackend driving the real EncreLoop
# --------------------------------------------------------------------------- #
def make_bash_tool(
    workdir: str,
    *,
    docker_container: str | None = None,
    workdir_in_container: str = "/testbed",
) -> Any:
    """Build an async ``bash`` tool bound to local cwd or a Docker container."""
    from encre.tools.base import build_tool

    async def _bash_execute(**kwargs: Any) -> str:
        command = str(kwargs.get("command") or "")
        if not command.strip():
            return json.dumps(
                {"success": False, "exit_code": 2, "stdout": "", "stderr": "empty command"}
            )
        try:
            timeout_s = float(kwargs.get("timeout") or 120.0)
        except (TypeError, ValueError):
            timeout_s = 120.0
        timeout_s = max(1.0, min(timeout_s, 600.0))
        if docker_container:
            out = await asyncio.to_thread(
                _run_container_shell,
                docker_container,
                workdir_in_container,
                command,
                timeout_s,
            )
        else:
            cwd = str(kwargs.get("cwd") or workdir)
            out = await asyncio.to_thread(_run_local_shell, command, cwd, timeout_s)
        return json.dumps(out, ensure_ascii=False)

    return build_tool(
        name="bash",
        description=(
            "Execute a shell command and return JSON {success, exit_code, stdout, stderr}. "
            "Use this to inspect files, run tests, and check git diff."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to run."},
                "timeout": {"type": "integer", "description": "Timeout in seconds (default 120)."},
            },
            "required": ["command"],
        },
        execute=_bash_execute,
        intents=["general", "coding"],
        category="shell",
        is_destructive=True,
    )


def _read_workspace_file_sync(workdir: str, file_path: str) -> str:
    root = Path(workdir).resolve()
    raw = Path(file_path)
    resolved = (raw if raw.is_absolute() else root / raw).resolve()
    if not resolved.is_relative_to(root):
        return f"Error: path {file_path!r} is outside workspace {str(root)!r}"
    try:
        text = resolved.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return f"Error: file not found: {resolved}"
    except Exception as exc:
        return f"Error: cannot read {resolved}: {exc}"
    if len(text) > 50000:
        text = text[:50000] + "\n...(truncated at 50000 chars)"
    return text


def make_file_read_tool(workdir: str) -> Any:
    """Build a workspace-confined async ``file_read`` tool (self-contained)."""
    from encre.tools.base import build_tool

    async def _read_execute(**kwargs: Any) -> str:
        file_path = str(kwargs.get("file_path") or kwargs.get("path") or "")
        if not file_path:
            return "Error: file_path is required"
        return await asyncio.to_thread(
            _read_workspace_file_sync, workdir, file_path
        )

    return build_tool(
        name="file_read",
        description="Read a UTF-8 text file inside the workspace and return its content.",
        input_schema={
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Relative path inside workspace or absolute path within it.",
                }
            },
            "required": ["file_path"],
        },
        execute=_read_execute,
        intents=["general", "coding"],
        category="filesystem",
        is_readonly=True,
    )
