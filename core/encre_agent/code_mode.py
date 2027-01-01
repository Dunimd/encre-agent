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

__doc__ = """Product-layer Code Mode: sandboxed ``run_code`` tool and runtime.

Models submit a Python or JavaScript program; the program runs in the loop's
confined subprocess workspace (``spawn_confined``) and can call registered
non-control tools through the synchronous ``tools.call`` bridge.  Nested calls
are dispatched in this process through ``EncreLoop.invoke_scoped_tool`` under
the enclosing ``run_code`` tool-call token, so they pass the same canonical
authorization gate and Capability Gateway as model-issued calls without
entering the parent conversation transcript.  Recursive ``run_code`` calls
are refused by the product dispatcher; timeouts kill the process tree, tool
calls are capped and output is truncated to budget.
"""

import asyncio
import json
import os
import shutil
import sys
from typing import Any

from encre.capabilities.fs import makedirs
from encre.capabilities.process import (
    get_session_files_dir,
    spawn_confined,
)
from encre.logging_config import get_logger
from encre.tools.base import build_tool
from encre.tools.runtime import (
    get_current_tool_call_id,
    get_session_id,
    get_workspace,
    resolve_loop,
)

logger = get_logger(__name__)

_RUN_CODE_NAME = "run_code"

_DEFAULT_TIMEOUT_S = 30.0
_MAX_TIMEOUT_S = 120.0
_DEFAULT_OUTPUT_CHARS = 12000
_MAX_OUTPUT_CHARS = 50000
_MAX_TOOL_CALLS = 100

_PYTHON_RUNNER = r"""
import ast
import contextlib
import io
import json
import sys
import traceback

_proto_out = sys.stdout


def _send(obj):
    _proto_out.write(json.dumps(obj, ensure_ascii=False) + "\n")
    _proto_out.flush()


def _recv():
    line = sys.stdin.readline()
    if not line:
        raise RuntimeError("host bridge closed")
    return json.loads(line)


class _Tools:
    def call(self, name, arguments=None):
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise TypeError("arguments must be a dict")
        _send({"type": "tool_call", "name": str(name), "arguments": arguments})
        response = _recv()
        if not response.get("ok"):
            raise RuntimeError(str(response.get("content") or "tool call failed"))
        return response.get("content", "")


def main():
    init = _recv()
    code = str(init.get("code") or "")
    out = io.StringIO()
    err = io.StringIO()
    ok = True
    value = None
    result = {"type": "result", "ok": True}
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            namespace = {"__name__": "__encre_code__", "tools": _Tools()}
            tree = ast.parse(code, "<run_code>", "exec")
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                body = ast.Module(body=tree.body[:-1], type_ignores=[])
                exec(compile(body, "<run_code>", "exec"), namespace, namespace)
                value = eval(
                    compile(ast.Expression(tree.body[-1].value), "<run_code>", "eval"),
                    namespace,
                    namespace,
                )
            else:
                exec(compile(tree, "<run_code>", "exec"), namespace, namespace)
    except BaseException as exc:
        ok = False
        err.write("".join(traceback.format_exception_only(type(exc), exc)).strip())
    result["ok"] = ok
    result["stdout"] = out.getvalue()
    result["stderr"] = err.getvalue()
    if ok and value is not None:
        try:
            json.dumps(value)
            result["value"] = value
        except Exception:
            result["value"] = repr(value)
    if not ok:
        lines = [line for line in result["stderr"].splitlines() if line.strip()]
        result["error"] = lines[-1] if lines else "execution failed"
    _send(result)


if __name__ == "__main__":
    main()
"""

_JAVASCRIPT_RUNNER = r"""
const readline = require("readline");
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
const pendingLines = [];
let waiter = null;

rl.on("line", (line) => {
  if (waiter) {
    const resolve = waiter;
    waiter = null;
    resolve(line);
  } else {
    pendingLines.push(line);
  }
});

function recv() {
  return new Promise((resolve) => {
    if (pendingLines.length) resolve(pendingLines.shift());
    else waiter = resolve;
  });
}

function send(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

const capturedOut = [];
const capturedErr = [];
const sandboxConsole = {
  log: (...args) => capturedOut.push(args.map(String).join(" ")),
  info: (...args) => capturedOut.push(args.map(String).join(" ")),
  warn: (...args) => capturedErr.push(args.map(String).join(" ")),
  error: (...args) => capturedErr.push(args.map(String).join(" ")),
};

async function main() {
  const init = JSON.parse(await recv());
  const code = String(init.code || "");
  const tools = {
    async call(name, args) {
      send({ type: "tool_call", name: String(name), arguments: args ?? {} });
      const response = JSON.parse(await recv());
      if (!response.ok) throw new Error(String(response.content || "tool call failed"));
      return response.content ?? "";
    },
  };
  let ok = true;
  let value;
  const result = { type: "result", ok: true };
  try {
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
    const fn = new AsyncFunction("tools", "console", code);
    value = await fn(tools, sandboxConsole);
  } catch (error) {
    ok = false;
    const message = error && error.stack ? String(error.stack) : String(error);
    capturedErr.push(message);
  }
  result.ok = ok;
  result.stdout = capturedOut.join("\n");
  result.stderr = capturedErr.join("\n");
  if (ok && value !== undefined) {
    try {
      JSON.stringify(value);
      result.value = value;
    } catch (error) {
      result.value = String(value);
    }
  }
  if (!ok) {
    const lines = capturedErr.join("\n").split("\n").filter((line) => line.trim());
    result.error = lines.length ? lines[lines.length - 1] : "execution failed";
  }
  rl.close();
  send(result);
  process.stdout.write("", () => process.exit(0));
}

main().catch((error) => {
  try {
    rl.close();
  } catch (_error) {}
  send({ type: "result", ok: false, error: String(error), stdout: "", stderr: "" });
  process.exit(1);
});
"""


def _clamp(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    if number != number:  # NaN
        number = default
    return max(low, min(high, number))


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    omitted = len(text) - limit
    suffix = f"\n... [truncated {omitted} chars]"
    keep = max(0, limit - len(suffix))
    return text[:keep] + suffix


def _normalize_scope(value: Any) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise ValueError("allowed_tools must be an array of tool names")
    names: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("allowed_tools entries must be non-empty strings")
        name = item.strip()
        if name not in names:
            names.append(name)
    return names or None


def _format_result(
    result: dict[str, Any],
    *,
    stderr_text: str,
    stray_text: str,
    max_output_chars: int,
) -> str:
    ok = bool(result.get("ok"))
    stdout = str(result.get("stdout") or "")
    stderr = str(result.get("stderr") or "")
    combined_err = "\n".join(
        part.strip() for part in (stderr, stderr_text) if part and part.strip()
    )
    sections: list[str] = []
    if ok:
        if "value" in result:
            value = result.get("value")
            rendered = value if isinstance(value, str) else json.dumps(
                value, ensure_ascii=False, indent=2
            )
            sections.append(f"result:\n{rendered}")
        if stdout.strip():
            sections.append(f"stdout:\n{stdout.rstrip()}")
        if stray_text.strip():
            sections.append(f"output:\n{stray_text.rstrip()}")
        if combined_err.strip():
            sections.append(f"stderr:\n{combined_err}")
        if not sections:
            return "Code executed successfully (no output)."
        return _clip("\n".join(sections), max_output_chars)
    error = str(result.get("error") or "").strip() or combined_err.strip() or "execution failed"
    sections.append(f"Error: {error}")
    if stdout.strip():
        sections.append(f"stdout:\n{stdout.rstrip()}")
    if stray_text.strip():
        sections.append(f"output:\n{stray_text.rstrip()}")
    if combined_err.strip() and combined_err.strip() not in error:
        sections.append(f"stderr:\n{combined_err}")
    return _clip("\n".join(sections), max_output_chars)


def _workspace_root() -> str:
    workspace = str(get_workspace() or "").strip()
    if not workspace:
        workspace = str(get_session_files_dir(get_session_id() or ""))
    makedirs(workspace)
    return workspace


_STARTUP_FAILURE_CODES = frozenset({0xC000007B, 0xC0000135, 0xC0000139, 0xC0000142})


class _RuntimeStartupFailure(RuntimeError):
    """The interpreter itself could not start inside the sandbox."""


def _runtime_candidates(language: str) -> list[tuple[list[str], dict[str, Any] | None]]:
    if language == "python":
        discovered: list[str] = []
        if os.environ.get("ENCRE_PYTHON"):
            discovered.append(str(os.environ["ENCRE_PYTHON"]))
        if os.name == "nt":
            for candidate in (shutil.which("python"), sys.executable, shutil.which("python3")):
                if candidate:
                    discovered.append(candidate)
        else:
            for candidate in (sys.executable, shutil.which("python3"), shutil.which("python")):
                if candidate:
                    discovered.append(candidate)
        candidates: list[tuple[list[str], dict[str, Any] | None]] = []
        seen: set[str] = set()
        for candidate in discovered:
            resolved = os.path.realpath(candidate)
            if resolved in seen:
                continue
            seen.add(resolved)
            candidates.append(([candidate, "-u", "-c", _PYTHON_RUNNER], None))
        return candidates
    if language == "javascript":
        node = shutil.which("node")
        if not node:
            raise RuntimeError("JavaScript runtime (node) is not available on PATH")
        node_root = os.path.dirname(os.path.realpath(node))
        grants = {"file_read": [node_root + "/**"]}
        return [([node, "-e", _JAVASCRIPT_RUNNER], grants)]
    raise ValueError(f"unsupported language: {language!r}")


async def _write_all(proc: Any, data: bytes) -> None:
    offset = 0
    while offset < len(data):
        written = await proc.write_stdin(data[offset:])
        if not written or written <= 0:
            raise RuntimeError("failed to write to code-mode subprocess")
        offset += int(written)


async def _dispatch_nested_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    allowed_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Dispatch one nested tool call under the active parent tool-call token.

    Product policy: recursive ``run_code`` calls are refused here; the base
    ``EncreLoop.invoke_scoped_tool`` enforces loop-control blocking, the
    ``allowed_tools`` scope, argument schemas, the canonical authorization
    gate and the Capability Gateway.
    """
    parent = get_current_tool_call_id()
    if not parent:
        return {
            "content": "Error: nested tool dispatch requires an active tool call token.",
            "is_error": True,
        }
    if name == _RUN_CODE_NAME:
        return {
            "content": f"Error: tool {_RUN_CODE_NAME!r} is not available inside run_code.",
            "is_error": True,
        }
    loop = resolve_loop()
    if loop is None:
        return {
            "content": "Error: no active loop for nested tool dispatch.",
            "is_error": True,
        }
    invoke = getattr(loop, "invoke_scoped_tool", None)
    if not callable(invoke):
        return {
            "content": "Error: active loop cannot execute nested tools.",
            "is_error": True,
        }
    return await invoke(
        name,
        arguments,
        allowed_tools=allowed_tools,
        parent_call_id=parent,
    )


async def _run_candidate(
    argv: list[str],
    grants: dict[str, Any] | None,
    *,
    workspace: str,
    code: str,
    scope: list[str] | None,
    timeout_s: float,
    output_limit: int,
) -> str:
    try:
        proc = await spawn_confined(
            argv,
            cwd=workspace,
            workspace=workspace,
            grants=grants,
            env={"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        )
    except Exception as exc:
        raise _RuntimeStartupFailure(f"{type(exc).__name__}: {exc}") from exc

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    stdout_buffer = bytearray()
    stderr_parts: list[str] = []
    stray_parts: list[str] = []
    tool_calls = 0
    final: dict[str, Any] | None = None
    try:
        await _write_all(
            proc,
            (json.dumps({"code": code}, ensure_ascii=False) + "\n").encode("utf-8"),
        )
        while final is None:
            remaining = deadline - loop.time()
            if remaining <= 0:
                await proc.kill_tree()
                return f"Error: run_code timed out after {timeout_s:g}s."
            wait_ms = max(1, min(100, int(remaining * 1000)))
            chunk = await proc.drain_stdout(65536, wait_ms)
            if chunk:
                stdout_buffer.extend(chunk)
            lines: list[str] = []
            while True:
                index = stdout_buffer.find(b"\n")
                if index < 0:
                    break
                lines.append(bytes(stdout_buffer[:index]).decode("utf-8", errors="replace"))
                del stdout_buffer[: index + 1]
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    frame = json.loads(stripped)
                except json.JSONDecodeError:
                    stray_parts.append(stripped)
                    continue
                if not isinstance(frame, dict):
                    stray_parts.append(stripped)
                    continue
                frame_type = frame.get("type")
                if frame_type == "tool_call":
                    tool_calls += 1
                    if tool_calls > _MAX_TOOL_CALLS:
                        await proc.kill_tree()
                        return f"Error: run_code exceeded the nested tool-call limit ({_MAX_TOOL_CALLS})."
                    tool_name = str(frame.get("name") or "").strip()
                    arguments = frame.get("arguments")
                    response: dict[str, Any]
                    if not tool_name:
                        response = {"ok": False, "content": "Error: nested tool name must be non-empty."}
                    elif not isinstance(arguments, dict):
                        response = {
                            "ok": False,
                            "content": "Error: nested tool arguments must be a JSON object.",
                        }
                    else:
                        try:
                            outcome = await _dispatch_nested_tool(
                                tool_name,
                                arguments,
                                allowed_tools=scope,
                            )
                            response = {
                                "ok": not bool(outcome.get("is_error")),
                                "content": str(outcome.get("content") or ""),
                            }
                        except Exception as exc:
                            response = {
                                "ok": False,
                                "content": f"Error: nested tool bridge failed: {type(exc).__name__}: {exc}",
                            }
                    await _write_all(
                        proc,
                        (json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"),
                    )
                elif frame_type == "result":
                    final = frame
                    break
                else:
                    stray_parts.append(stripped)
            if final is not None:
                break
            if stdout_buffer and not proc.running():
                stray_parts.append(stdout_buffer.decode("utf-8", errors="replace"))
                stdout_buffer.clear()
            err_chunk = await proc.drain_stderr(8192, 0)
            if err_chunk:
                stderr_parts.append(err_chunk.decode("utf-8", errors="replace"))
            if not proc.running():
                exit_code = await proc.wait(100)
                if final is None:
                    extra = await proc.drain_stdout(65536, 0)
                    if extra:
                        stdout_buffer.extend(extra)
                    stderr_text = "".join(stderr_parts)
                    stray_text = "\n".join(stray_parts) + stdout_buffer.decode(
                        "utf-8", errors="replace"
                    )
                    if (
                        not stderr_text.strip()
                        and not stray_text.strip()
                        and (exit_code & 0xFFFFFFFF) in _STARTUP_FAILURE_CODES
                    ):
                        raise _RuntimeStartupFailure(
                            f"runtime exited during startup (exit code {exit_code})"
                        )
                    detail = stderr_text.strip() or stray_text.strip()
                    message = f"code runtime exited without a result (exit code {exit_code})"
                    if detail:
                        message += f": {_clip(detail, output_limit)}"
                    return _clip(f"Error: {message}", output_limit)
        for _ in range(4):
            err_chunk = await proc.drain_stderr(8192, 0)
            if not err_chunk:
                break
            stderr_parts.append(err_chunk.decode("utf-8", errors="replace"))
        stderr_text = "".join(stderr_parts)
        if final is None:
            return "Error: code runtime returned no result."
        return _format_result(
            final,
            stderr_text=stderr_text,
            stray_text="\n".join(stray_parts),
            max_output_chars=output_limit,
        )
    except asyncio.CancelledError:
        try:
            await proc.kill_tree()
        except Exception:
            logger.debug("kill_tree after cancel failed", exc_info=True)
        raise
    except _RuntimeStartupFailure:
        raise
    except Exception as exc:
        try:
            await proc.kill_tree()
        except Exception:
            logger.debug("kill_tree after failure failed", exc_info=True)
        return f"Error: run_code failed: {type(exc).__name__}: {exc}"
    finally:
        try:
            if proc.running():
                await proc.kill_tree()
        except Exception:
            logger.debug("kill_tree cleanup failed", exc_info=True)
        try:
            proc.close()
        except Exception:
            logger.debug("proc.close cleanup failed", exc_info=True)


async def execute_run_code(
    code: str,
    language: str = "python",
    timeout_seconds: float | None = None,
    allowed_tools: list[str] | None = None,
    max_output_chars: int | None = None,
) -> str:
    """Execute one program in the confined sandbox and bridge nested tool calls.

    Args:
        code: Program source text.
        language: ``"python"`` (default) or ``"javascript"``.
        timeout_seconds: Wall-clock budget (default 30s, clamped to 1..120).
        allowed_tools: Optional whitelist of nested tool names.
        max_output_chars: Output character budget (default 12000, clamped to
            500..50000).

    Returns:
        Formatted program result string; failures return ``"Error: ..."``.
    """
    if not isinstance(code, str) or not code.strip():
        return "Error: code must be a non-empty string."
    normalized_language = str(language or "python").strip().lower()
    if normalized_language not in {"python", "javascript"}:
        return "Error: language must be 'python' or 'javascript'."
    timeout_s = _clamp(timeout_seconds, _DEFAULT_TIMEOUT_S, 1.0, _MAX_TIMEOUT_S)
    output_limit = int(_clamp(max_output_chars, _DEFAULT_OUTPUT_CHARS, 500, _MAX_OUTPUT_CHARS))
    try:
        scope = _normalize_scope(allowed_tools)
    except ValueError as exc:
        return f"Error: {exc}"
    try:
        candidates = _runtime_candidates(normalized_language)
    except (RuntimeError, ValueError) as exc:
        return f"Error: {exc}"
    if not candidates:
        return f"Error: no {normalized_language} runtime is available."
    try:
        workspace = _workspace_root()
    except Exception as exc:
        return f"Error: unable to prepare workspace for run_code: {type(exc).__name__}: {exc}"

    failures: list[str] = []
    for argv, grants in candidates:
        try:
            return await _run_candidate(
                argv,
                grants,
                workspace=workspace,
                code=code,
                scope=scope,
                timeout_s=timeout_s,
                output_limit=output_limit,
            )
        except _RuntimeStartupFailure as exc:
            failures.append(f"{os.path.basename(argv[0])}: {exc}")
            continue
    detail = "; ".join(failures) if failures else "unknown startup error"
    return f"Error: unable to start confined code runtime: {detail}"


async def _run_code_execute(**kwargs: Any) -> str:
    return await execute_run_code(**kwargs)


run_code_tool = build_tool(
    name=_RUN_CODE_NAME,
    description=(
        "Run a sandboxed Python or JavaScript program. Call registered tools from the "
        "program with tools.call(name, arguments) in Python or await tools.call(name, "
        "arguments) in JavaScript; the final value and print/console output are returned."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Program source to execute.",
            },
            "language": {
                "type": "string",
                "enum": ["python", "javascript"],
                "description": "Program language (default: python).",
            },
            "timeout_seconds": {
                "type": "number",
                "description": "Wall-clock limit in seconds (default 30, max 120).",
            },
            "allowed_tools": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional list of tool names the program may call.",
            },
            "max_output_chars": {
                "type": "integer",
                "description": "Output character budget (default 12000, max 50000).",
            },
        },
        "required": ["code"],
    },
    execute=_run_code_execute,
    category="code",
    intents=["execute code", "programmatic tool calling", "batch tools"],
    triggers=["run code", "python script", "javascript", "code mode"],
    semantic_type="exec",
    cost_level="high",
    retryability="guarded",
    is_readonly=False,
    is_destructive=False,
    is_concurrency_safe=lambda _args: False,
    max_result_size_chars=50000,
    ui={"icon": "code", "label": "Run Code"},
)


def install_code_mode_tool(registry: Any) -> None:
    """Register the product-layer ``run_code`` tool in *registry* (idempotent)."""
    getter = getattr(registry, "get", None)
    existing = getter(run_code_tool.name) if callable(getter) else None
    if existing is None:
        registry.register(run_code_tool)


__all__ = ["execute_run_code", "install_code_mode_tool", "run_code_tool"]
