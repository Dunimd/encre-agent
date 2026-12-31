#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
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

__doc__ = """Secondary intra-turn tool execution for the tools phase.

Split out of :mod:`encre.loop.phases.tools` (which composes this mixin into ``PhaseToolsMixin``): intra-turn split (merge post-tool content into the assistant message) and the secondary tool-call prepare/gate/execute loop."""


from encre.logging_config import get_logger
import asyncio
import contextlib
import json
import time
from collections.abc import AsyncGenerator
from typing import Any
from encre.contracts.evolution import EvolutionSignal, EvolutionSignalKind
from encre.loop.tool_execution import (
    gate_tool_call,
    non_interactive_ask,
    normalize_tool_result,
)
from encre.loop.turn_ctx import TurnContext
from encre.recovery import RecoveryState
from encre.tools.validation import validate_tool_args
from encre.tools.runtime import pop_pending_tool_images, reset_current_tool_call_id, reset_progress_emitter, set_current_tool_call_id, set_progress_emitter
from encre.utils.loop_helpers import _ERROR_CASCADE_TOOLS, _PROGRESS_POLL_INTERVAL, _WRITE_TOOL_NAMES, _args_summary, _ensure_plan_items, _extract_apply_patch_paths, _extract_diff_text, _extract_file_path, _infer_tool_semantics, _is_write_tool_name
from encre.utils.types import Artifact, PlanUpdate, create_tool_call_end, create_tool_call_start, create_tool_progress, create_tool_result

logger = get_logger(__name__)


class SecondaryToolsMixin:
    """Secondary tool calls requested by executed tools."""

    def _non_interactive_ask(self, permission: Any) -> Any:
        """Fail an ``ask`` closed on a machine-originated autonomy self-run."""
        return non_interactive_ask(self, permission)

    async def _phase_secondary_tools(self, t: TurnContext) -> AsyncGenerator[Any]:
        """Merge intra-turn extra content and run secondary tool calls.

        Args:
            t: The shared turn context.

        Yields:
            Tool start/progress/result/end events for the secondary
            (post-first-tool) tool calls.
        """
        # ── Intra-turn split: merge post-tool content into existing assistant message ──
        # When the model produces thinking/text -> tool_calls -> more thinking/text
        # within the same backend.chat() call, the post-tool content is
        # buffered in _extra_* variables. Merge it into the existing assistant
        # message so the session doesn't get split into two messages for a
        # single model response.
        if t.in_extra and (t.extra_text or t.extra_thinking or t.extra_buffers):
            for i in range(len(self.session.messages) - 1, -1, -1):
                if self.session.messages[i].get("role") == "assistant":
                    msg = self.session.messages[i]
                    if t.extra_text:
                        existing = msg.get("content") or ""
                        extra = "".join(t.extra_text)
                        msg["content"] = (existing + "\n\n" + extra) if existing else extra
                    if t.extra_buffers:
                        extra_tc = []
                        for idx in sorted(t.extra_buffers.keys()):
                            tc = t.extra_buffers[idx]
                            extra_client_id = f"call_{t.tool_id_token}_extra_{idx}"
                            extra_tc_entry = {
                                "id": tc["id"] or extra_client_id,
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": tc["arguments"],
                                },
                            }
                            if extra_tc_entry["id"] != extra_client_id:
                                extra_tc_entry["_client_id"] = extra_client_id
                            extra_tc.append(extra_tc_entry)
                        existing_tc = msg.get("tool_calls", [])
                        msg["tool_calls"] = existing_tc + extra_tc
                    if t.extra_thinking:
                        existing_r = msg.get("reasoning_content", "") or ""
                        extra_r = "".join(t.extra_thinking)
                        msg["reasoning_content"] = existing_r + extra_r
                    # Preserve segment ordering for intra-turn extra content
                    extra_segs = []
                    if t.extra_thinking:
                        extra_segs.append({"kind": "thinking", "text": "".join(t.extra_thinking)})
                    if t.extra_text:
                        extra_segs.append({"kind": "text", "text": "".join(t.extra_text)})
                    for etc in extra_tc if t.extra_buffers else []:
                        extra_segs.append({"kind": "tool", "tool_id": etc["id"]})
                    if extra_segs:
                        existing_segs = msg.get("segments", [])
                        msg["segments"] = existing_segs + extra_segs
                    self.session.mark_messages_dirty()
                    # The extra content is now committed to the transcript --
                    # drop the streaming mirror so a later
                    # ``_finalize_cancelled_turn`` cannot append it a second
                    # time.
                    self._clear_pending_stream()
                    break

            # Prepare secondary tool calls
            extra_prepared: list[dict[str, Any]] = []
            for idx in sorted(t.extra_buffers.keys()):
                tc = t.extra_buffers[idx]
                client_id = f"call_{t.tool_id_token}_extra_{idx}"
                yield create_tool_call_start(name=tc["name"], id=client_id)
                t.turn_events += 1

                raw_args = tc["arguments"]
                if isinstance(raw_args, dict):
                    args = raw_args
                elif isinstance(raw_args, str) and raw_args.strip():
                    try:
                        args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        args = {}
                        err_msg = f"Error: Invalid JSON arguments: {raw_args[:200]}"
                        yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                        self.session.add_tool_result(
                            tc["id"], err_msg, is_error=True, client_id=client_id
                        )
                        t.turn_events += 1
                        yield create_tool_call_end(id=client_id)
                        t.turn_events += 1
                        continue
                else:
                    args = {}

                tool = self.tool_registry.get(tc["name"])
                if tool is None:
                    err_msg = f"Error: Unknown tool: {tc['name']}"
                    yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                    self.session.add_tool_result(
                        tc["id"], err_msg, is_error=True, client_id=client_id
                    )
                    t.turn_events += 1
                    yield create_tool_call_end(id=client_id)
                    t.turn_events += 1
                    continue

                if not self.discovery.is_tool_callable(tc["name"]):
                    err_msg = (
                        f"Error: Tool '{tc['name']}' is not available. "
                        "Enable its plugin or use manage(action='discover', query=...) to find an active capability."
                    )
                    yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                    self.session.add_tool_result(
                        tc["id"], err_msg, is_error=True, client_id=client_id
                    )
                    t.turn_events += 1
                    yield create_tool_call_end(id=client_id)
                    t.turn_events += 1
                    continue

                _schema_err = validate_tool_args(getattr(tool, "input_schema", None), args)
                if _schema_err:
                    err_msg = f"Error: invalid arguments for tool '{tc['name']}': {_schema_err}"
                    yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                    self.session.add_tool_result(
                        tc["id"], err_msg, is_error=True, client_id=client_id
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=tc["name"],
                        latency_ms=0,
                        success=False,
                        error_message=err_msg,
                    )
                    yield create_tool_call_end(id=client_id)
                    t.turn_events += 1
                    continue

                # ── Spec approval gate for secondary tools ──────────
                # Commands (bash/terminal) are never gated; only file writes.
                _spec_block = False
                if (
                    t.run_mode.wire == "spec"
                    and self.spec_engine is not None
                    and tc["name"] in _WRITE_TOOL_NAMES
                    and tc["name"] not in ("bash", "terminal")
                ):
                    # Same gate as primary: .md deliverables stay writable
                    # pre-approval and an approved standing spec goal also
                    # opens the gate on resumed sessions.
                    _md_artifact = tc["name"] in (
                        "file_write",
                        "write_file",
                        "writeFile",
                        "file_edit",
                    ) and str(args.get("file_path", "") or "").lower().endswith(".md")
                    if not _md_artifact:
                        t.spec_approved = self._mode_mgr.spec_write_allowed(self.spec_engine)
                        _spec_block = not t.spec_approved
                if _spec_block:
                    _spec_msg = (
                        "Blocked: Spec mode is active and the specification has not been "
                        "approved yet. Write tools are disabled. Present the specification "
                        "for user review first."
                    )
                    yield create_tool_result(id=client_id, content=_spec_msg, is_error=True)
                    self.session.add_tool_result(
                        tc["id"], _spec_msg, is_error=True, client_id=client_id
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=tc["name"],
                        latency_ms=0,
                        success=False,
                        error_message=_spec_msg,
                    )
                    yield create_tool_call_end(id=client_id)
                    t.turn_events += 1
                    continue

                _safety = getattr(tool, "is_concurrency_safe", None)
                is_safe = _safety(args) if callable(_safety) else False
                semantics = _infer_tool_semantics(tc["name"], tool)
                _ts = dict(self._state_mgr.tool_semantics)
                _ts[tc["name"]] = semantics
                self._state_mgr.tool_semantics = _ts
                extra_prepared.append(
                    {
                        "id": tc["id"],
                        "client_id": client_id,
                        "name": tc["name"],
                        "args": args,
                        "tool": tool,
                        "skip": False,
                        "safe": is_safe,
                        "args_summary": _args_summary(args),
                        "semantics": semantics,
                    }
                )

            # Permission & hooks for secondary tools -- same canonical gate as
            # primary tools (loop.tool_execution.gate_tool_call).
            if not self._cancelled():
                for p in extra_prepared:
                    if self._cancelled():
                        break
                    gate = await gate_tool_call(self, p, t=t, interactive=True)
                    for _gev in gate.events:
                        yield _gev
                    t.turn_events += len(gate.events)

            # Execute secondary tools sequentially
            #
            # These calls bypass the execute phase's pre-write snapshot pass,
            # so capture here: without it a gated write (the common case for
            # permission-ask tools) left no snapshot and the rollback silently
            # kept the modified file.  The undo stack is paired the same way as
            # there -- commit on success, discard on error or stop.
            _undo_stack = self.session.ensure_undo_stack()
            _undo_pending: dict[str, dict[str, Any]] = {}
            for p in extra_prepared:
                if p.get("skip") or not _is_write_tool_name(p["name"]):
                    continue
                for fp in self._write_tool_paths(p["name"], p["args"]):
                    self.session.capture_file_snapshot(fp)
                    pend = _undo_stack.capture(p["name"], fp)
                    if pend is not None:
                        _undo_pending[fp] = pend
            _cascade_reason: str | None = None
            _turn_key = (
                f"{getattr(self.session, 'id', '') or ''}|"
                f"{getattr(self.session, 'active_branch_id', '') or ''}|{self.session.turn_count}"
            )
            for p in extra_prepared:
                if p.get("skip"):
                    continue
                if _cascade_reason is not None:
                    # Sibling error cascade (converged from the retired
                    # ToolPipeline): a failed bash-family command invalidates
                    # the context of the remaining calls; tombstone them so
                    # every tool_use still receives a tool_result.
                    _cascade_err = f"Tool execution was cancelled: {_cascade_reason}"
                    yield create_tool_result(id=p["client_id"], content=_cascade_err, is_error=True)
                    self.session.add_tool_result(
                        p["id"], _cascade_err, is_error=True, client_id=p["client_id"]
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=p["name"],
                        latency_ms=0.0,
                        success=False,
                        error_message=_cascade_err,
                    )
                    yield create_tool_call_end(id=p["client_id"])
                    t.turn_events += 1
                    self._undo_discard_for_tool(p["name"], p["args"], _undo_pending)
                    continue
                # Goal completion can also arrive in the intra-turn extra
                # batch; end the mode here instead of executing the stub.
                if p["name"] == "goal_complete":
                    if t.run_mode.wire != "goal":
                        _gc2 = (
                            "Error: goal_complete is only available in goal mode. "
                            "In spec mode the review decides when implementation may proceed."
                        )
                        yield create_tool_result(id=p["client_id"], content=_gc2, is_error=True)
                        self.session.add_tool_result(
                            p["id"], _gc2, is_error=True, client_id=p["client_id"]
                        )
                        t.turn_events += 1
                        self._emit_tool_call(
                            tool_name=p["name"],
                            latency_ms=0,
                            success=False,
                            error_message=_gc2,
                        )
                    else:
                        self._mode_mgr.complete_goal_mode()
                        _gc2 = (
                            "Goal marked complete. Goal mode has ended; give a short final report."
                        )
                        yield create_tool_result(id=p["client_id"], content=_gc2)
                        self.session.add_tool_result(p["id"], _gc2, client_id=p["client_id"])
                        t.turn_events += 1
                        self._emit_tool_call(
                            tool_name=p["name"],
                            latency_ms=0,
                            success=True,
                        )
                        p["result"] = _gc2
                    yield create_tool_call_end(id=p["client_id"])
                    t.turn_events += 1
                    p["skip"] = True
                    continue
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="running")
                tool_start = time.time()
                tool_error = False
                # Recovery correction inferred by the retry executor; folded
                # into the turn-end experience signal below.
                _recovery_correction = ""
                pending_images: list[dict[str, str]] = []
                # Clear before any setup await; clearing after exec_task is
                # spawned would swallow a Stop clicked during tool setup.
                self._tool_stop_event.clear()
                try:
                    # Load this tool's usage guide before the call (see the
                    # safe path in ``_execute_safe`` for the rationale).
                    await self._collect_tool_skill(p["name"])
                    # Wire the tool-progress emitter before creating the task
                    # so the contextvar propagates into it: long-running tools
                    # (persistent terminal sessions) push incremental output
                    # chunks that are drained below and forwarded as progress
                    # events (converged from the retired ToolPipeline).
                    _progress_chunks: list[str] = []

                    def _on_tool_progress(
                        chunk: str, _chunks: list[str] = _progress_chunks
                    ) -> None:
                        _chunks.append(chunk)

                    _emitter_token = set_progress_emitter(_on_tool_progress)
                    _tcid_token = set_current_tool_call_id(p["id"])
                    exec_task = asyncio.create_task(
                        self._run_capability(p, turn_key=_turn_key)
                    )
                    stop_task = asyncio.create_task(self._tool_stop_event.wait())
                    cancel_task = asyncio.create_task(self._cancel_event.wait())
                    done: set[asyncio.Future[Any]] = set()
                    try:
                        while True:
                            done, _pending = await asyncio.wait(
                                {exec_task, stop_task, cancel_task},
                                timeout=_PROGRESS_POLL_INTERVAL,
                                return_when=asyncio.FIRST_COMPLETED,
                            )
                            if _progress_chunks:
                                yield create_tool_progress(
                                    id=p["client_id"],
                                    tool_name=p["name"],
                                    status="running",
                                    content="".join(_progress_chunks),
                                )
                                _progress_chunks.clear()
                            if done:
                                break
                    except GeneratorExit:
                        # The progress generator was closed (pipeline torn
                        # down or turn aborted mid-tool): cancel the tool and
                        # wait for its teardown so it cannot keep running
                        # detached after the generator is gone.
                        if not exec_task.done():
                            exec_task.cancel()
                            with contextlib.suppress(asyncio.CancelledError):
                                await exec_task
                        raise
                    finally:
                        reset_progress_emitter(_emitter_token)
                        reset_current_tool_call_id(_tcid_token)
                        stop_task.cancel()
                        cancel_task.cancel()
                        if not exec_task.done():
                            # Turn cancelled or pipeline torn down mid-tool:
                            # cancel the tool so its own teardown runs instead
                            # of leaving it executing detached.
                            exec_task.cancel()
                    stopped_reason = ""
                    if exec_task not in done:
                        if stop_task in done:
                            stopped_reason = "Tool stopped by user."
                        elif cancel_task in done or self._cancelled():
                            stopped_reason = "[Cancelled by user]"
                    # Screenshot payloads written by the tool into the runtime
                    # bypass slot (see encre.tools.runtime).  Popped BEFORE the
                    # str pipeline so safety/hooks/budget/wrapping only ever see
                    # the text part; the images ride along to the session as a
                    # side key and are projected into the model context at
                    # request-build time (backends/adaptive.py).
                    if stopped_reason:
                        exec_task.cancel()
                        # A tool that raises while being cancelled must not
                        # turn a user-requested stop into a crash result.
                        with contextlib.suppress(asyncio.CancelledError, Exception):
                            await exec_task
                        norm_state: RecoveryState = RecoveryState(
                            tool_name=p["name"], tool_args=dict(p["args"])
                        )
                        norm_state.succeeded = False
                        norm_state.final_result = stopped_reason
                        norm_state.raw_result = stopped_reason
                    else:
                        execution = exec_task.result()
                        norm_state = execution.state
                    tool_latency = (time.time() - tool_start) * 1000
                    outcome = await normalize_tool_result(
                        self, p, norm_state, latency_ms=tool_latency
                    )
                    result = outcome.result
                    tool_error = outcome.is_error
                    _recovery_correction = outcome.correction
                    await self._collect_tool_skill(p["name"])
                    await self._collect_doc_skills(p["args"])
                except Exception as exc:
                    err_state = RecoveryState(tool_name=p["name"], tool_args=dict(p["args"]))
                    err_state.succeeded = False
                    err_state.final_result = f"Tool execution crashed: {type(exc).__name__}: {exc}"
                    err_state.raw_result = err_state.final_result
                    outcome = await normalize_tool_result(self, p, err_state)
                    result = outcome.result
                    tool_error = True
                finally:
                    pending_images = pop_pending_tool_images(self.session.id or "", p["id"])
                if pending_images and "attached" not in result[-200:]:
                    result = result + "\n[screenshot attached]"
                yield create_tool_result(id=p["client_id"], content=result, is_error=tool_error)
                self.session.add_tool_result(
                    p["id"],
                    result,
                    is_error=tool_error,
                    client_id=p["client_id"],
                    images=pending_images or None,
                )
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=p["name"],
                    latency_ms=tool_latency,
                    success=not tool_error,
                    error_message=result if tool_error else "",
                )
                if tool_error:
                    self._error_tool_names.add(p["name"])
                    # A tool execution error is NOT a user correction: it goes
                    # to the experience channel only.
                    _evo = getattr(self, "evolution_port", None)
                    if _evo is not None:
                        self._emit_evolution(
                            EvolutionSignal(
                                kind=EvolutionSignalKind.TOOL_ERROR,
                                tool_name=p["name"],
                                intent=t.prompt[:300],
                                error_type="execution_error",
                                context=p["args_summary"],
                                outcome=result,
                                latency_ms=tool_latency,
                                session_id=self.session.id or "",
                                turn=self.session.turn_count,
                            )
                        )
                else:
                    self._error_tool_names.discard(p["name"])
                    _evo = getattr(self, "evolution_port", None)
                    if _evo is not None:
                        self._emit_evolution(
                            EvolutionSignal(
                                kind=EvolutionSignalKind.TOOL_SUCCESS,
                                tool_name=p["name"],
                                intent=t.prompt[:300],
                                params=p["args"],
                                outcome=result,
                                latency_ms=tool_latency,
                                context=p["args_summary"],
                                correction=_recovery_correction,
                                session_id=self.session.id or "",
                                turn=self.session.turn_count,
                            )
                        )
                self.optimizer.record_outcome(
                    tool_name=p["name"],
                    params=p["args"],
                    success=not tool_error,
                    latency_ms=tool_latency,
                )
                yield create_tool_call_end(id=p["client_id"])
                t.turn_events += 1
                if tool_error:
                    self._undo_discard_for_tool(p["name"], p["args"], _undo_pending)
                else:
                    self._undo_commit_for_tool(p["name"], p["args"], _undo_pending)
                if tool_error and p["name"] in _ERROR_CASCADE_TOOLS:
                    # Trigger the sibling cascade for the remaining tools.
                    _cascade_reason = f"sibling error: {p['name']} failed"
                if not tool_error:
                    fp = _extract_file_path(p["name"], result)
                    if fp:
                        if p["name"] == "apply_patch":
                            for ap_path in _extract_apply_patch_paths(result):
                                entry = self.session.add_artifact(ap_path, p["name"], diff_text="")
                                if entry:
                                    yield Artifact(artifact=entry)
                        else:
                            diff_text = _extract_diff_text(p["name"], result)
                            entry = self.session.add_artifact(fp, p["name"], diff_text=diff_text)
                            if entry:
                                yield Artifact(artifact=entry)
                    plan_items = _ensure_plan_items(p["name"], p["args"])
                    if plan_items:
                        yield PlanUpdate(plan_items=plan_items)
                        self.session.plan_items = plan_items
