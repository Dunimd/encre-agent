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

__doc__ = """SWE-bench rollout runner backed by the real Encre agent loop.

Produces SWE-bench ``predictions.jsonl`` (``instance_id``,
``model_name_or_path``, ``patch``) plus a ``manifest.json`` recording the model,
harness git SHA, budget, seed, per-instance duration / tokens / errors.

Execution isolation modes (never silently faked):
  * ``--docker`` (with ``docker`` binary on PATH): clones each repo at
    ``base_commit`` in a fresh temp dir bind-mounted into a Docker container;
    shell tool calls execute inside that container via ``docker exec``.
  * ``--local-allow``: explicit opt-in to run without Docker in clean local
    temp directories (NOT Docker-isolated; labelled as such in the manifest).
  * ``--fixture-mode`` (aliases ``--offline``, ``--scripted``): offline pipeline
    verification using ``ScriptedBackend`` driving real bash/file tools to fix a
    small bug in a locally generated ``calc.py`` git repository.  Output is NOT
    an official SWE-bench score and is explicitly labelled as fixture data.
  * Otherwise fails closed with exit code 2 (no predictions written).

Neither gold ``patch`` nor ``test_patch`` from the dataset is ever applied during
agent rollout.  Official resolution rates must be computed by the official
SWE-bench evaluator (see ``BENCHMARKS.md``), never inferred from non-empty
patches.
"""


import argparse
import asyncio
import json
import os
import random
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_ROOT = REPO_ROOT / "core"
for _p in (str(HARNESS_ROOT), str(CORE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from benchmarks.swebench_env import (  # noqa: F401 -- re-exported helpers
    DEFAULT_REAL_DATASET_URL,
    DEFAULT_FIXTURE_BUGGY,
    DEFAULT_FIXTURE_FIXED,
    DEFAULT_FIXTURE_FILE,
    DEFAULT_FIXTURE_CONTENT,
    BenchmarkGateError,
    _run_subprocess,
    _git,
    repo_git_sha,
    _read_text_sync,
    _write_text_sync,
    _append_jsonl_sync,
    _write_json_sync,
    _rmtree_sync,
    _ensure_data_dir_sync,
    _parse_dataset_text,
    default_fixture_instances,
    load_dataset_sync,
    _fetch_url_text_sync,
    filter_instances,
    prepare_fixture_repo_sync,
    prepare_real_repo_sync,
    _exclude_pycache_sync,
    git_diff_sync,
    _run_local_shell,
    _run_container_shell,
    start_docker_container_sync,
    stop_docker_container_sync,
    infer_backend_type,
    resolve_api_credentials,
    make_bash_tool,
    _read_workspace_file_sync,
    make_file_read_tool,
)

from encre.logging_config import get_logger

logger = get_logger(__name__)

def make_scripted_backend(
    script: list[dict[str, Any]], *, default_text: str = "Done.", window: int = 200000
) -> Any:
    """Create a self-contained scripted ``BaseBackend`` (like harness evals)."""
    from encre.backends.base import BaseBackend
    from encre.utils.types import (
        BackendError,
        create_backend_finish,
        create_backend_text,
        create_backend_tool_call,
    )

    compact_markers = (
        "CRITICAL: Respond with TEXT ONLY",
        "summarising an AI agent conversation",
    )

    class _ScriptedBackend(BaseBackend):
        def __init__(self) -> None:
            self.script = list(script)
            self.calls = 0

        def __deepcopy__(self, memo: dict[Any, Any]) -> Any:
            return make_scripted_backend(
                [], default_text="0.0", window=window
            )

        @staticmethod
        def _matches(messages: list[dict[str, Any]], marker: str) -> bool:
            for message in messages:
                content = message.get("content")
                if isinstance(content, str) and marker in content:
                    return True
                if isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict):
                            text = block.get("text")
                            if isinstance(text, str) and marker in text:
                                return True
            return False

        async def chat(
            self, messages: list[dict[str, Any]], tools: Any = None, **kwargs: Any
        ):
            self.calls += 1
            if self._matches(messages, "PERSISTENT long-term memory"):
                yield create_backend_text("0.0")
                yield create_backend_finish("stop")
                return
            if any(self._matches(messages, m) for m in compact_markers):
                yield create_backend_text("<summary>fixture compaction</summary>")
                yield create_backend_finish("stop")
                return

            step = self.script.pop(0) if self.script else {"text": default_text}
            if "error" in step:
                yield BackendError(
                    error=str(step["error"]),
                    retryable=bool(step.get("retryable", False)),
                    code="server_error",
                )
                return
            if "tools" in step:
                for index, spec in enumerate(step["tools"]):
                    arguments = spec.get("arguments", {})
                    yield create_backend_tool_call(
                        spec.get("id", f"call_{self.calls}_{index}"),
                        spec["name"],
                        json.dumps(arguments),
                    )
                yield create_backend_finish("tool_calls")
                return
            text = str(step.get("text", ""))
            if text:
                yield create_backend_text(text)
            yield create_backend_finish(step.get("finish", "stop"))

        def supports_tool_calling(self) -> bool:
            return True

        def context_window_size(self) -> int:
            return window

    return _ScriptedBackend()


def extract_tokens_used(usage: Any, result: Any = None) -> int | None:
    """Extract reported ``total_tokens`` or ``None`` — never estimate/invent."""
    if result is not None:
        direct = getattr(result, "total_tokens", None)
        if isinstance(direct, (int, float)):
            return int(direct)
    if isinstance(usage, dict):
        total = usage.get("total_tokens")
        if isinstance(total, (int, float)):
            return int(total)
    return None


def _event_record(ev: Any) -> dict[str, Any]:
    name = type(ev).__name__
    if name == "TextDelta":
        return {"type": "text_delta", "text": ev.text}
    if name == "ThinkingDelta":
        return {"type": "thinking_delta", "text": ev.text}
    if name == "ToolCallStart":
        return {"type": "tool_call_start", "id": ev.id, "name": ev.name}
    if name == "ToolCallDelta":
        return {"type": "tool_call_delta", "id": ev.id, "key": ev.key, "value": ev.value}
    if name == "ToolCallEnd":
        return {"type": "tool_call_end", "id": ev.id}
    if name == "ToolResult":
        return {
            "type": "tool_result",
            "id": ev.id,
            "content": ev.content,
            "is_error": bool(getattr(ev, "is_error", False)),
        }
    if name == "Finish":
        return {
            "type": "finish",
            "reason": str(getattr(ev.reason, "value", ev.reason)),
            "usage": ev.usage,
            "error": getattr(ev, "error", None),
        }
    if name == "BackendError":
        return {"type": "backend_error", "error": str(getattr(ev, "error", ""))}
    return {"type": name}


async def run_encre_turn(
    prompt: str,
    *,
    workdir: str,
    model: str,
    timeout_s: float = 600.0,
    max_turns: int = 30,
    max_tokens: int = 8192,
    fixture_script: list[dict[str, Any]] | None = None,
    backend_type: str = "",
    docker_container: str | None = None,
    workdir_in_container: str = "/testbed",
    system_prompt: str | None = None,
    permission_mode: str = "bypass",
    seed: int = 0,
) -> dict[str, Any]:
    """Run one prompt through ``EncreSDK.run`` and return result + trajectory."""
    fixture = fixture_script is not None
    if fixture:
        resolved_bt = "openai"
        api_key = ""
        base_url = ""
    else:
        resolved_bt, api_key, base_url, hint = resolve_api_credentials(model, backend_type)
        if not api_key:
            raise BenchmarkGateError(
                f"no model API key found in environment for backend '{resolved_bt}' "
                f"(expected {hint}). Set the environment variable or explicitly run "
                f"with --fixture-mode / --offline for offline pipeline verification."
            )

    from encre.builtin_plugins.file_edit.tool import file_edit_tool
    from encre.builtin_plugins.file_write.tool import file_write_tool
    from encre.config import EncreConfig
    from encre.logging_config import setup_logging
    from encre.sdk import EncreSDK

    await asyncio.to_thread(_ensure_data_dir_sync)
    random.seed(seed)
    await asyncio.to_thread(setup_logging, level="WARNING")

    cfg = EncreConfig(
        model=model,
        backend_type=resolved_bt,
        api_key=api_key,
        base_url=base_url,
        max_tokens=max_tokens,
        max_turns=max_turns,
        permission_mode=permission_mode,  # type: ignore[arg-type]
        workspace=str(workdir),
        sandbox_enabled=False,
        enable_project_rules=False,
        enable_global_rules=False,
        telemetry_enabled=False,
        log_level="WARNING",
    )
    bash_tool = make_bash_tool(
        str(workdir),
        docker_container=docker_container,
        workdir_in_container=workdir_in_container,
    )
    tools = [
        make_file_read_tool(str(workdir)),
        file_write_tool,
        file_edit_tool,
        bash_tool,
    ]
    sdk = EncreSDK.from_config(
        cfg, tools=tools, register_builtins=False, mode="workspace"
    )

    if fixture:
        sdk.loop.backend = make_scripted_backend(fixture_script)
    else:
        backend = sdk.loop.backend
        if backend is None:
            raise RuntimeError(
                f"EncreLoop failed to construct a backend for type {resolved_bt!r}"
            )
        overrides = dict(getattr(backend, "sampling_overrides", None) or {})
        overrides["temperature"] = 0.0
        backend.sampling_overrides = overrides

    events: list[dict[str, Any]] = []
    text_parts: list[str] = []
    think_parts: list[str] = []
    tool_calls: list[str] = []
    finish_reason = ""
    usage: Any = None
    error: str | None = None
    timed_out = False
    started = time.perf_counter()

    async def _drain() -> None:
        nonlocal finish_reason, usage, error
        async for ev in sdk.run(prompt, system_prompt=system_prompt):
            kind = type(ev).__name__
            events.append(_event_record(ev))
            if kind == "TextDelta":
                text_parts.append(ev.text)
            elif kind == "ThinkingDelta":
                think_parts.append(ev.text)
            elif kind == "ToolCallStart":
                tool_calls.append(ev.name)
            elif kind == "BackendError":
                error = str(getattr(ev, "error", "backend error"))
            elif kind == "Finish":
                finish_reason = str(getattr(ev.reason, "value", ev.reason))
                usage = ev.usage
                if getattr(ev, "error", None):
                    error = str(ev.error)

    try:
        await asyncio.wait_for(_drain(), timeout=timeout_s)
    except TimeoutError:
        timed_out = True
        error = error or f"agent turn timed out after {timeout_s}s"
        sdk.cancel()
    finally:
        try:
            await asyncio.wait_for(sdk.aclose(), timeout=15.0)
        except Exception as exc:
            logger.debug("sdk.aclose failed during cleanup: %s", exc)

    duration_s = round(time.perf_counter() - started, 3)
    return {
        "text": "".join(text_parts),
        "thinking": "".join(think_parts),
        "finish_reason": finish_reason,
        "usage": usage,
        "tokens_used": extract_tokens_used(usage),
        "tool_calls": tool_calls,
        "error": error,
        "timed_out": timed_out,
        "events": events,
        "duration_s": duration_s,
        "model": model,
        "backend_type": resolved_bt,
        "temperature": 0.0,
    }


# --------------------------------------------------------------------------- #
# SWE-bench rollout orchestration
# --------------------------------------------------------------------------- #
def resolve_execution_mode(
    *,
    fixture_mode: bool = False,
    offline: bool = False,
    scripted: bool = False,
    docker: bool = False,
    local_allow: bool = False,
) -> str:
    """Resolve isolation mode or raise :class:`BenchmarkGateError` (fail-closed)."""
    if fixture_mode or offline or scripted:
        return "fixture"

    docker_available = shutil.which("docker") is not None
    if docker:
        if docker_available:
            return "docker"
        if local_allow:
            return "local-allow"
        raise BenchmarkGateError(
            "--docker was specified but the 'docker' executable was not found on PATH. "
            "Refusing to pretend to run inside Docker. Install/start Docker, or explicitly "
            "pass --local-allow for non-isolated local temp-dir execution, or --fixture-mode "
            "for offline fixture verification."
        )

    if local_allow:
        return "local-allow"

    raise BenchmarkGateError(
        "refusing to run SWE-bench without explicit isolation mode: no --docker and no "
        "--local-allow (and no --fixture-mode). Use --docker for container-isolated "
        "execution (requires Docker on PATH), --local-allow to explicitly opt into "
        "un-isolated local temp-dir runs, or --fixture-mode for offline pipeline checks."
    )


def build_fixture_script(inst: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Build the offline ScriptedBackend script that fixes the fixture bug."""
    target_file = str(inst.get("fixture_file") or DEFAULT_FIXTURE_FILE)
    buggy = str(inst.get("fixture_buggy", DEFAULT_FIXTURE_BUGGY))
    fixed = str(inst.get("fixture_fixed", DEFAULT_FIXTURE_FIXED))
    py = sys.executable if " " not in sys.executable else f'"{sys.executable}"'
    script = [
        {"tools": [{"name": "bash", "arguments": {"command": "git status --short"}}]},
        {
            "tools": [
                {
                    "name": "file_edit",
                    "arguments": {
                        "file_path": target_file,
                        "old_str": buggy,
                        "new_str": fixed,
                    },
                }
            ]
        },
        {
            "tools": [
                {
                    "name": "bash",
                    "arguments": {
                        "command": (
                            f'{py} -B -c "from calc import add; assert add(2, 3) == 5"'
                            if target_file == "calc.py" and fixed == "return a + b"
                            else "git diff --stat"
                        )
                    },
                }
            ]
        },
        {
            "text": (
                f"Fixed the arithmetic bug in {target_file} "
                f"({buggy!r} -> {fixed!r}) and verified the change."
            )
        },
    ]
    prompt = str(inst.get("problem_statement") or "Fix the bug in calc.py.")
    return prompt, script


def build_real_prompt(inst: dict[str, Any]) -> str:
    problem = str(inst.get("problem_statement") or "")
    hints = str(inst.get("hints_text") or "")
    parts = [
        "You are resolving a real software engineering issue in the repository "
        "located in your current workspace.",
        "Inspect the code, find the root cause, and edit files to fix it. You may "
        "run tests with the bash tool. Make minimal, correct changes. Do NOT run "
        "git commit and do NOT touch git history. When finished, reply briefly "
        "summarising your fix.",
        "\n## Problem statement\n" + problem,
    ]
    if hints.strip():
        parts.append("\n## Hints\n" + hints)
    return "\n".join(parts)


def resolve_execution_mode_for_args(args: argparse.Namespace) -> str:
    return resolve_execution_mode(
        fixture_mode=getattr(args, "fixture_mode", False),
        offline=getattr(args, "offline", False),
        scripted=getattr(args, "scripted", False),
        docker=getattr(args, "docker", False),
        local_allow=getattr(args, "local_allow", False),
    )


async def run_instances(
    instances: list[dict[str, Any]],
    *,
    output: str | Path,
    manifest_path: str | Path | None = None,
    model: str = "offline-scripted",
    limit: int | None = None,
    instance_ids: str | list[str] | None = None,
    local_allow: bool = False,
    docker: bool = False,
    fixture_mode: bool = False,
    offline: bool = False,
    scripted: bool = False,
    timeout: float = 600.0,
    max_turns: int = 30,
    max_tokens: int = 8192,
    seed: int = 0,
    keep_workdirs: bool = False,
    backend_type: str = "",
    docker_image: str = "python:3.11-slim",
    dataset_source: str = "",
    workdir_root: str | None = None,
) -> dict[str, Any]:
    """Run SWE-bench rollouts for ``instances`` and write predictions + manifest.

    Raises :class:`BenchmarkGateError` on policy/credential refusal before any
    predictions file is written.  Individual instance failures never abort the
    batch: they produce an empty (or partial) patch plus a manifest ``error``.
    """
    execution_mode = resolve_execution_mode(
        fixture_mode=fixture_mode,
        offline=offline,
        scripted=scripted,
        docker=docker,
        local_allow=local_allow,
    )
    selected = filter_instances(
        instances, instance_ids=instance_ids, limit=limit, seed=seed
    )

    if execution_mode != "fixture":
        _, api_key, _, hint = resolve_api_credentials(model, backend_type)
        if not api_key:
            raise BenchmarkGateError(
                f"no model API key found in environment (expected {hint}) for model "
                f"{model!r}. Set the environment variable, or pass --fixture-mode "
                f"explicitly for offline fixture verification (never an official score)."
            )

    if execution_mode == "fixture":
        print(
            "[swebench_runner] OFFLINE FIXTURE MODE: ScriptedBackend + local temp git "
            "repos. This verifies the pipeline only and is NOT an official SWE-bench score.",
            flush=True,
        )
    elif execution_mode == "local-allow":
        print(
            "[swebench_runner] LOCAL-ALLOW MODE: running in local temp directories "
            "WITHOUT Docker isolation (explicit --local-allow opt-in).",
            flush=True,
        )
    else:
        print("[swebench_runner] DOCKER MODE: container-isolated execution.", flush=True)

    out_path = Path(output).resolve()
    m_path = Path(manifest_path).resolve() if manifest_path else out_path.parent / "manifest.json"
    await asyncio.to_thread(_write_text_sync, out_path, "")

    git_sha = await asyncio.to_thread(repo_git_sha)
    results: list[dict[str, Any]] = []
    started_all = time.perf_counter()

    def _manifest_snapshot() -> dict[str, Any]:
        note = ""
        if execution_mode == "fixture":
            note = (
                "OFFLINE FIXTURE RUN (ScriptedBackend): pipeline verification only. "
                "Do NOT report these results as SWE-bench benchmark scores."
            )
        elif execution_mode == "local-allow":
            note = (
                "Local non-Docker execution (--local-allow); not equivalent to "
                "Docker-isolated official SWE-bench evaluation."
            )
        return {
            "benchmark": "swebench",
            "model": model,
            "backend_type": infer_backend_type(model, backend_type)
            if execution_mode != "fixture"
            else "scripted",
            "git_sha": git_sha,
            "budget": {
                "max_turns": max_turns,
                "max_tokens": max_tokens,
                "timeout_s": timeout,
                "temperature": 0.0,
            },
            "seed": seed,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "instance_count": len(results),
            "instance_ids": [r["instance_id"] for r in results],
            "selected_count": len(selected),
            "results": results,
            "dataset": dataset_source,
            "execution_mode": execution_mode,
            "fixture_mode": execution_mode == "fixture",
            "isolation": (
                "local-temp-offline-fixture"
                if execution_mode == "fixture"
                else "docker-container"
                if execution_mode == "docker"
                else "local-temp-no-docker"
            ),
            "elapsed_s": round(time.perf_counter() - started_all, 3),
            "note": note,
        }

    if workdir_root:
        await asyncio.to_thread(Path(workdir_root).mkdir, parents=True, exist_ok=True)

    for index, inst in enumerate(selected, 1):
        inst_id = str(inst.get("instance_id") or f"instance-{index}")
        t0 = time.perf_counter()
        work_parent = Path(
            tempfile.mkdtemp(prefix=f"encre-swe-{index}-", dir=workdir_root)
        )
        workdir = work_parent / "repo"
        container_id: str | None = None
        patch = ""
        tokens_used: int | None = None
        error: str | None = None

        try:
            if execution_mode == "fixture":
                await asyncio.to_thread(prepare_fixture_repo_sync, inst, workdir)
                prompt, script = build_fixture_script(inst)
                turn = await run_encre_turn(
                    prompt,
                    workdir=str(workdir),
                    model=model,
                    timeout_s=timeout,
                    max_turns=max_turns,
                    max_tokens=max_tokens,
                    fixture_script=script,
                    backend_type=backend_type,
                    seed=seed,
                )
            else:
                await asyncio.to_thread(prepare_real_repo_sync, inst, workdir)
                if execution_mode == "docker":
                    img = str(inst.get("docker_image") or docker_image)
                    container_id = await asyncio.to_thread(
                        start_docker_container_sync, workdir, img
                    )
                prompt = build_real_prompt(inst)
                turn = await run_encre_turn(
                    prompt,
                    workdir=str(workdir),
                    model=model,
                    timeout_s=timeout,
                    max_turns=max_turns,
                    max_tokens=max_tokens,
                    fixture_script=None,
                    backend_type=backend_type,
                    docker_container=container_id,
                    seed=seed,
                )
            tokens_used = turn.get("tokens_used")
            error = turn.get("error")
            patch = await asyncio.to_thread(git_diff_sync, workdir)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            try:
                patch = await asyncio.to_thread(git_diff_sync, workdir)
            except Exception:
                patch = ""
        finally:
            if container_id:
                await asyncio.to_thread(stop_docker_container_sync, container_id)
            if not keep_workdirs:
                await asyncio.to_thread(_rmtree_sync, work_parent)

        duration_s = round(time.perf_counter() - t0, 3)
        pred = {
            "instance_id": inst_id,
            "model_name_or_path": model,
            "patch": patch or "",
        }
        await asyncio.to_thread(_append_jsonl_sync, out_path, pred)
        entry = {
            "instance_id": inst_id,
            "duration_s": duration_s,
            "patch_nonempty": bool(patch and patch.strip()),
            "tokens_used": tokens_used,
            "error": error,
        }
        results.append(entry)
        await asyncio.to_thread(_write_json_sync, m_path, _manifest_snapshot())
        print(
            f"[swebench_runner] [{index}/{len(selected)}] {inst_id} "
            f"patch_nonempty={entry['patch_nonempty']} duration={duration_s:.2f}s "
            f"error={'yes' if error else 'no'}",
            flush=True,
        )

    manifest = _manifest_snapshot()
    await asyncio.to_thread(_write_json_sync, m_path, manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Encre on SWE-bench style instances -> predictions.jsonl + manifest.json"
    )
    parser.add_argument(
        "--dataset",
        default="",
        help="Path to dataset .jsonl/.json or HTTP(S) URL (optional in --fixture-mode)",
    )
    parser.add_argument("--output", default="predictions.jsonl", help="predictions.jsonl output path")
    parser.add_argument(
        "--manifest",
        default="",
        help="manifest.json path (default: manifest.json next to --output)",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("ENCRE_BENCHMARK_MODEL") or "offline-scripted",
        help="Model name (default: ENCRE_BENCHMARK_MODEL or 'offline-scripted')",
    )
    parser.add_argument("--limit", type=int, default=None, help="Run at most N instances")
    parser.add_argument(
        "--instance-ids", default="", help="Comma-separated subset of instance_id values"
    )
    parser.add_argument(
        "--local-allow",
        action="store_true",
        help="Explicitly allow non-Docker local temp-dir execution",
    )
    parser.add_argument(
        "--docker",
        action="store_true",
        help="Run shell tool calls inside Docker containers (requires docker on PATH)",
    )
    parser.add_argument("--docker-image", default="python:3.11-slim")
    parser.add_argument(
        "--fixture-mode",
        action="store_true",
        help="Offline ScriptedBackend fixture mode (pipeline verification only, not a score)",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Alias for --fixture-mode (explicit offline mode)"
    )
    parser.add_argument(
        "--scripted", action="store_true", help="Alias for --fixture-mode (explicit scripted mode)"
    )
    parser.add_argument("--timeout", type=float, default=600.0, help="Per-instance timeout seconds")
    parser.add_argument("--max-turns", type=int, default=30, help="Max agent turns per instance")
    parser.add_argument("--max-tokens", type=int, default=8192, help="Max output tokens per response")
    parser.add_argument("--seed", type=int, default=0, help="Deterministic seed recorded in manifest")
    parser.add_argument("--keep-workdirs", action="store_true", help="Keep temp workdirs for debugging")
    parser.add_argument("--backend-type", default="", help="Override backend type (openai/anthropic/...)")
    parser.add_argument("--workdir-root", default="", help="Parent dir for temp instance workdirs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fixture = bool(args.fixture_mode or args.offline or args.scripted)
    try:
        # Fail-closed mode check happens first, before dataset/network or outputs.
        execution_mode = resolve_execution_mode_for_args(args)
        del execution_mode
        instances, dataset_source = load_dataset_sync(
            args.dataset or None, fixture_mode=fixture
        )
        manifest = asyncio.run(
            run_instances(
                instances,
                output=args.output,
                manifest_path=args.manifest or None,
                model=args.model,
                limit=args.limit,
                instance_ids=args.instance_ids,
                local_allow=args.local_allow,
                docker=args.docker,
                fixture_mode=args.fixture_mode,
                offline=args.offline,
                scripted=args.scripted,
                timeout=args.timeout,
                max_turns=args.max_turns,
                max_tokens=args.max_tokens,
                seed=args.seed,
                keep_workdirs=args.keep_workdirs,
                backend_type=args.backend_type,
                docker_image=args.docker_image,
                dataset_source=dataset_source,
                workdir_root=args.workdir_root or None,
            )
        )
    except BenchmarkGateError as exc:
        print(f"[swebench_runner] REFUSED (fail-closed): {exc}", file=sys.stderr, flush=True)
        return 2
    except Exception as exc:
        print(
            f"[swebench_runner] FATAL: {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 1

    print(
        f"[swebench_runner] done: {manifest['instance_count']} instance(s) -> {args.output}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
