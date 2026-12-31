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

__doc__ = """Terminal-Bench / Harbor compatible external agent for Encre.

Real Harbor / Terminal-Bench container invocation
--------------------------------------------------
1. Install Encre into the task container image (alongside Python >= 3.11 and
   git), either by copying/mounting this repository and running::

       pip install -e /path/to/repo/core -e /path/to/repo/harness

   or by setting ``PYTHONPATH=/path/to/repo/harness:/path/to/repo/core``.
2. Inject credentials via container environment variables (never on argv):
   ``OPENAI_API_KEY`` / ``ANTHROPIC_API_KEY`` / ``ENCRE_API_KEY`` and optionally
   ``ENCRE_BENCHMARK_MODEL`` / ``ENCRE_BACKEND_TYPE`` / ``OPENAI_BASE_URL``.
3. Run inside the task container (e.g. ``/app`` workdir)::

       python /path/to/terminal_bench_agent.py \
           --instruction "<task instruction>" \
           --workdir /app \
           --output /logs/encre-trajectory.json \
           --model "$ENCRE_BENCHMARK_MODEL" \
           --timeout 900

   Exit code is ``0`` when the agent loop finishes normally and non-zero on
   exception, timeout, or fail-closed credential/configuration refusal.  The
   full per-event trajectory (messages, tool calls, tool results, finish) is
   written to ``--output`` (``.json`` object or ``.jsonl`` JSON Lines).

Programmatic / Harbor ``BaseAgent`` integration
-----------------------------------------------
* ``EncreTerminalBenchAgent().name()`` / ``.version()`` return the agent
  identifier and version.
* Generic entry point: ``await agent.run(instruction, workdir="/app",
  output="/logs/encre-trajectory.json")`` returns the integer exit code and
  stores an :class:`EncreAgentResult` on ``agent.last_result``.
* Terminal-Bench classic ``BaseAgent`` entry point:
  ``await agent.perform_task(instruction, session, logging_dir)`` returns an
  :class:`EncreAgentResult` and writes the trajectory under ``logging_dir``.
* To plug into Harbor's ``harbor.agents.base.BaseAgent`` subclass contract,
  subclass ``BaseAgent`` and delegate ``async def run(self, instruction,
  context, environment)`` to ``EncreTerminalBenchAgent().run(instruction,
  workdir=getattr(environment, 'workdir', '/app'),
  output='/logs/encre-trajectory.json')``.  Only the official Harbor /
  Terminal-Bench evaluator run in its own container counts as an official
  Terminal-Bench score.
"""


import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

try:
    from .swebench_runner import (
        BenchmarkGateError,
        _read_text_sync,
        _write_text_sync,
        repo_git_sha,
        run_encre_turn,
    )
except ImportError:  # script execution: python terminal_bench_agent.py
    from swebench_runner import (  # type: ignore[no-redef]
        BenchmarkGateError,
        _read_text_sync,
        _write_text_sync,
        repo_git_sha,
        run_encre_turn,
    )


@dataclass
class EncreAgentResult:
    """Outcome of a Terminal-Bench agent run."""

    exit_code: int = 0
    trajectory_path: str = ""
    tokens_used: int | None = None
    error: str | None = None
    duration_s: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


def _mkdir_sync(path: str | Path) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def _write_trajectory_sync(
    path: str | Path, payload: dict[str, Any]
) -> None:
    p = Path(path)
    if p.suffix.lower() == ".jsonl":
        lines = [
            json.dumps({"type": "meta", **{k: v for k, v in payload.items() if k != "steps"}},
                       ensure_ascii=False, default=str)
        ]
        for step in payload.get("steps", []):
            lines.append(json.dumps(step, ensure_ascii=False, default=str))
        _write_text_sync(p, "\n".join(lines) + "\n")
    else:
        _write_text_sync(p, json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n")


def _candidate_workdir(source: Any) -> str | None:
    if source is None:
        return None
    if isinstance(source, (str, os.PathLike)):
        text = str(source)
        return text if os.path.isdir(text) else None
    for attr in ("workdir", "working_dir", "default_workdir", "cwd"):
        val = getattr(source, attr, None)
        if isinstance(val, (str, os.PathLike)) and str(val):
            return str(val)
    return None


def build_fixture_task() -> tuple[str, list[dict[str, Any]]]:
    """Offline script writing ``answer.txt`` with ``42`` via real loop tools."""
    py = sys.executable if " " not in sys.executable else f'"{sys.executable}"'
    script = [
        {
            "tools": [
                {
                    "name": "bash",
                    "arguments": {
                        "command": f'{py} -c "import os; print(os.getcwd())"',
                    },
                }
            ]
        },
        {
            "tools": [
                {
                    "name": "file_write",
                    "arguments": {"file_path": "answer.txt", "content": "42"},
                }
            ]
        },
        {
            "tools": [
                {
                    "name": "bash",
                    "arguments": {
                        "command": (
                            f'{py} -c "import sys,pathlib; '
                            'd=pathlib.Path(sys.argv[1]).read_bytes().decode(); '
                            'assert d.strip()==sys.argv[2]; print(d)" answer.txt 42'
                        )
                    },
                }
            ]
        },
        {
            "text": (
                "Created answer.txt in the working directory containing 42 "
                "and verified its contents."
            )
        },
    ]
    instruction = "Create a file named answer.txt in the working directory containing 42."
    return instruction, script


class EncreTerminalBenchAgent:
    """Terminal-Bench / Harbor external agent running the Encre loop."""

    def __init__(
        self,
        *,
        model: str | None = None,
        timeout: float = 900.0,
        max_turns: int = 50,
        max_tokens: int = 8192,
        seed: int = 0,
        fixture_mode: bool = False,
        offline: bool = False,
        backend_type: str = "",
        permission_mode: str = "bypass",
        tb_version: str = "",
    ) -> None:
        self.model = model or os.environ.get("ENCRE_BENCHMARK_MODEL") or "offline-scripted"
        self.timeout = float(timeout)
        self.max_turns = int(max_turns)
        self.max_tokens = int(max_tokens)
        self.seed = int(seed)
        self.fixture_mode = bool(fixture_mode or offline)
        self.backend_type = backend_type
        self.permission_mode = permission_mode
        self.tb_version = str(tb_version or os.environ.get("ENCRE_TB_VERSION") or "")
        self.last_result = EncreAgentResult()

    def name(self) -> str:
        return "encre"

    def version(self) -> str:
        return "0.5.1"

    async def run(
        self,
        instruction: str,
        *args: Any,
        workdir: str | None = None,
        output: str | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> int:
        """Run the agent on ``instruction`` in ``workdir`` and write trajectory.

        Returns exit code ``0`` when the agent loop completes normally,
        non-zero on crash, timeout, or credential/policy refusal.
        """
        process_cwd = await asyncio.to_thread(os.getcwd)
        resolved_workdir = (
            workdir
            or kwargs.get("workdir")
            or _candidate_workdir(kwargs.get("environment"))
            or _candidate_workdir(args[1] if len(args) > 1 else None)
            or _candidate_workdir(args[0] if args else None)
            or ("/app" if os.path.isdir("/app") else process_cwd)
        )
        resolved_workdir = str(Path(resolved_workdir).resolve())

        if output is None:
            env_obj = kwargs.get("environment")
            logs_dir = getattr(env_obj, "logs_dir", None) or getattr(
                env_obj, "output_dir", None
            )
            if logs_dir:
                output = str(Path(str(logs_dir)) / "encre-trajectory.json")
            else:
                output = str(Path(resolved_workdir) / "encre-trajectory.json")
        output_path = str(Path(output).resolve())

        await asyncio.to_thread(_mkdir_sync, resolved_workdir)
        await asyncio.to_thread(_mkdir_sync, str(Path(output_path).parent))

        fixture = self.fixture_mode
        script: list[dict[str, Any]] | None = None
        if fixture:
            print(
                "[terminal_bench_agent] OFFLINE FIXTURE MODE: ScriptedBackend driving "
                "real tools. Pipeline verification only, NOT a Terminal-Bench score.",
                flush=True,
            )
            _, script = build_fixture_task()

        timeout_s = float(timeout if timeout is not None else self.timeout)
        git_sha = await asyncio.to_thread(repo_git_sha)
        turn: dict[str, Any] | None = None
        error: str | None = None
        exit_code = 0
        refused = False

        try:
            turn = await run_encre_turn(
                instruction,
                workdir=resolved_workdir,
                model=self.model,
                timeout_s=timeout_s,
                max_turns=self.max_turns,
                max_tokens=self.max_tokens,
                fixture_script=script,
                backend_type=self.backend_type,
                permission_mode=self.permission_mode,
                seed=self.seed,
            )
            error = turn.get("error")
            exit_code = 0 if not error else 1
        except BenchmarkGateError as exc:
            error = str(exc)
            exit_code = 2
            refused = True
            print(
                f"[terminal_bench_agent] REFUSED (fail-closed): {error}",
                file=sys.stderr,
                flush=True,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            exit_code = 1

        payload = {
            "benchmark": "terminal-bench",
            "agent": self.name(),
            "agent_version": self.version(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git_sha": git_sha,
            "model": self.model,
            "tb_version": self.tb_version,
            "temperature": 0.0,
            "fixture_mode": fixture,
            "execution_mode": "fixture" if fixture else "real-model",
            "instruction": instruction,
            "workdir": resolved_workdir,
            "budget": {
                "max_turns": self.max_turns,
                "max_tokens": self.max_tokens,
                "timeout_s": timeout_s,
            },
            "seed": self.seed,
            "exit_code": exit_code,
            "error": error,
            "final_text": turn.get("text", "") if turn else "",
            "thinking": turn.get("thinking", "") if turn else "",
            "finish_reason": turn.get("finish_reason", "") if turn else "",
            "tool_calls": turn.get("tool_calls", []) if turn else [],
            "usage": turn.get("usage") if turn else None,
            "tokens_used": turn.get("tokens_used") if turn else None,
            "duration_s": turn.get("duration_s", 0.0) if turn else 0.0,
            "steps": turn.get("events", []) if turn else [],
            "note": (
                "OFFLINE FIXTURE RUN — not an official Terminal-Bench score."
                if fixture
                else "Raw agent trajectory; official scores come only from the Harbor/TB evaluator."
            ),
        }
        if not refused:
            await asyncio.to_thread(_write_trajectory_sync, output_path, payload)

        self.last_result = EncreAgentResult(
            exit_code=exit_code,
            trajectory_path=output_path,
            tokens_used=payload["tokens_used"],
            error=error,
            duration_s=float(payload["duration_s"]),
            metadata={
                "tool_calls": len(payload["tool_calls"]),
                "finish_reason": payload["finish_reason"],
                "fixture_mode": fixture,
            },
        )
        return exit_code

    async def perform_task(
        self,
        instruction: str,
        session: Any = None,
        logging_dir: Any = None,
        **kwargs: Any,
    ) -> EncreAgentResult:
        """Terminal-Bench ``BaseAgent``-style entry point."""
        process_cwd = await asyncio.to_thread(os.getcwd)
        workdir = (
            kwargs.get("workdir")
            or _candidate_workdir(session)
            or ("/app" if os.path.isdir("/app") else process_cwd)
        )
        output: str | None = kwargs.get("output")
        if output is None and logging_dir is not None:
            output = str(Path(str(logging_dir)) / "encre-trajectory.json")
        await self.run(
            instruction,
            workdir=str(workdir),
            output=output,
            timeout=kwargs.get("timeout"),
        )
        return self.last_result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Encre as an external Terminal-Bench / Harbor agent."
    )
    parser.add_argument("--instruction", default="", help="Task instruction text")
    parser.add_argument("--instruction-file", default="", help="Path to task instruction file")
    parser.add_argument(
        "--workdir",
        default="",
        help="Working directory inside container (default: /app if present else cwd)",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Trajectory output path (.json or .jsonl; default: <workdir>/encre-trajectory.json)",
    )
    parser.add_argument(
        "--fixture-mode",
        action="store_true",
        help="Offline ScriptedBackend mode writing answer.txt (not an official score)",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Alias for --fixture-mode"
    )
    parser.add_argument(
        "--scripted", action="store_true", help="Alias for --fixture-mode"
    )
    parser.add_argument("--timeout", type=float, default=900.0, help="Timeout in seconds")
    parser.add_argument(
        "--model",
        default=os.environ.get("ENCRE_BENCHMARK_MODEL") or "offline-scripted",
        help="Model name (default: ENCRE_BENCHMARK_MODEL or 'offline-scripted')",
    )
    parser.add_argument("--max-turns", type=int, default=50)
    parser.add_argument("--max-tokens", type=int, default=8192)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--backend-type", default="", help="Override backend type")
    parser.add_argument(
        "--tb-version",
        default=os.environ.get("ENCRE_TB_VERSION", ""),
        help="Terminal-Bench release tag/version pin recorded in trajectory metadata",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fixture = bool(args.fixture_mode or args.offline or args.scripted)
    instruction = args.instruction
    try:
        if args.instruction_file:
            file_text = _read_text_sync(args.instruction_file)
            if not instruction:
                instruction = file_text
    except Exception as exc:
        print(
            f"[terminal_bench_agent] failed to read --instruction-file: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 2

    if not instruction.strip():
        if fixture:
            instruction, _ = build_fixture_task()
        else:
            print(
                "[terminal_bench_agent] --instruction or --instruction-file is required "
                "outside --fixture-mode.",
                file=sys.stderr,
                flush=True,
            )
            return 2

    workdir = args.workdir or ("/app" if os.path.isdir("/app") else os.getcwd())
    agent = EncreTerminalBenchAgent(
        model=args.model,
        timeout=args.timeout,
        max_turns=args.max_turns,
        max_tokens=args.max_tokens,
        seed=args.seed,
        fixture_mode=fixture,
        backend_type=args.backend_type,
        permission_mode="bypass",
        tb_version=args.tb_version,
    )
    return asyncio.run(
        agent.run(
            instruction,
            workdir=workdir,
            output=args.output or None,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
