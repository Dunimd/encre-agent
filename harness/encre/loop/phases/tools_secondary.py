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

"""Secondary intra-turn tool execution for the tools phase.

Split out of :mod:`encre.loop.phases.tools` (which composes this mixin into ``PhaseToolsMixin``): intra-turn split (merge post-tool content into the assistant message) and the secondary tool-call prepare/gate/execute loop."""

from __future__ import annotations

from encre.logging_config import get_logger
import asyncio
import contextlib
import json
import time
from collections.abc import AsyncGenerator
from typing import Any
from encre.contracts.decisions import PolicyDecision
from encre.contracts.evolution import EvolutionSignal, EvolutionSignalKind
from encre.loop.turn_ctx import TurnContext
from encre.recovery import RecoveryEngine
from encre.tools.executor import _is_untrusted_source, _wrap_untrusted_result, validate_tool_args
from encre.tools.fault import annotate_tool_fault
from encre.tools.runtime import pop_pending_tool_images, reset_current_tool_call_id, reset_progress_emitter, set_current_tool_call_id, set_progress_emitter
from encre.utils.loop_helpers import _ERROR_CASCADE_TOOLS, _PROGRESS_POLL_INTERVAL, _WRITE_TOOL_NAMES, _apply_result_budget, _args_summary, _ensure_plan_items, _extract_apply_patch_paths, _extract_diff_text, _extract_file_path, _infer_tool_semantics, _is_write_tool_name, _permission_reason, _tool_retry_allowed
from encre.utils.types import Artifact, PermissionAsk, PermissionDeny, PlanUpdate, create_permission_request, create_tool_call_end, create_tool_call_start, create_tool_progress, create_tool_result

logger = get_logger(__name__)


class SecondaryToolsMixin:
    """Secondary tool calls requested by executed tools."""

    def _non_interactive_ask(self, permission: Any) -> Any:
        """Fail an ``ask`` closed on a machine-originated self-run.

        Tool availability is owned by the plugin system: a tool a plugin
        allows never reaches ``ask``.  When the safety engine still asks, it
        wants a human decision, and an autonomy self-run has no human to
        answer -- so the call fails closed instead of hanging the run.  This
        is not a per-Firmiana allow-list; plugin configuration remains the single
        source of which tools exist.

        Returns:
            The original decision, or a ``deny`` for autonomy sessions only.
        """
        if getattr(permission, "behavior", "") != "ask":
            return permission
        try:
            origin = str((getattr(self.session, "metadata", None) or {}).get("origin") or "")
        except Exception:
            return permission
        if origin != "autonomy":
            return permission
        return PermissionDeny(
            reason=(
                "Workflow requires interactive approval, and an autonomy "
                "self-run has no user to ask. Enable the tool in its plugin "
                "settings, or run it from a user session."
            )
        )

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

                if not self.discovery.is_tool_visible(self.session.id, tc["name"]):
                    err_msg = (
                        f"Error: Tool '{tc['name']}' is not active in this session. "
                        "Activate it through manage before calling it."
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
                    t.slash_command_mode == "spec"
                    and self.spec_engine is not None
                    and tc["name"] in _WRITE_TOOL_NAMES
                    and tc["name"] not in ("bash", "terminal")
                ):
                    _current = self.spec_engine.current_spec
                    t.spec_approved = _current is not None and (
                        hasattr(_current, "status")
                        and getattr(_current.status, "value", None) == "approved"
                    )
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

            # Permission & hooks for secondary tools
            if not self._cancelled():
                for p in extra_prepared:
                    if self._cancelled():
                        break
                    if not _tool_retry_allowed(p, self._recent_tool_names):
                        retry_msg = "Blocked repeated high-risk tool retry. " + p.get(
                            "semantics", {}
                        ).get("safe_fallback", "Gather more context before retrying.")
                        yield create_tool_result(
                            id=p["client_id"], content=retry_msg, is_error=True
                        )
                        self.session.add_tool_result(
                            p["id"], retry_msg, is_error=True, client_id=p["client_id"]
                        )
                        t.turn_events += 1
                        self._emit_tool_call(
                            tool_name=p["name"],
                            latency_ms=0,
                            success=False,
                            error_message=retry_msg,
                        )
                        yield create_tool_call_end(id=p["client_id"])
                        t.turn_events += 1
                        p["skip"] = True
                        p["error"] = retry_msg
                        continue
                    # Single authorization entry -- identical to the primary
                    # tool path: the Rust engine decides, the loop reports.
                    try:
                        permission = await self.safety.check_tool_permission(p["name"], p["args"])
                    except Exception as _perm_exc:
                        # Degrade to ask: a crashed permission check must
                        # never translate into silent approval.
                        logger.error(
                            "Permission check failed for tool %s: %s", p["name"], _perm_exc
                        )
                        permission = PermissionAsk(
                            reason="Permission check unavailable; confirm to proceed."
                        )
                    permission = self._non_interactive_ask(permission)
                    perm_source = "engine"
                    perm_matched = str(getattr(permission, "rule", "") or "")
                    self._emit_permission_decision(
                        p["name"],
                        effect=str(permission.behavior),
                        source=perm_source,
                        matched_rule=perm_matched,
                    )
                    self._state_mgr.record(
                        "permission_decision",
                        {
                            "tool": p["name"],
                            "source": perm_source,
                            "effect": str(permission.behavior),
                            "rule_index": -1,
                        },
                    )
                    if permission.behavior == "deny":
                        deny_reason = (
                            getattr(permission, "reason", "")
                            or _permission_reason(p["name"])
                            or "Permission denied by policy."
                        )
                        yield create_tool_result(
                            id=p["client_id"], content=deny_reason, is_error=True
                        )
                        self.session.add_tool_result(
                            p["id"], deny_reason, is_error=True, client_id=p["client_id"]
                        )
                        t.turn_events += 1
                        self._emit_tool_call(
                            tool_name=p["name"],
                            latency_ms=0,
                            success=False,
                            error_message=deny_reason,
                        )
                        yield create_tool_call_end(id=p["client_id"])
                        t.turn_events += 1
                        p["skip"] = True
                        p["error"] = deny_reason
                        continue

                    if permission.behavior == "ask":
                        permission_reason = getattr(permission, "reason", "") or _permission_reason(
                            p["name"]
                        )
                        await self.hook_system.emit_permission_request(p["name"], permission_reason)
                        yield create_permission_request(
                            tool_name=p["name"],
                            reason=permission_reason,
                        )
                        permission_granted = await self._request_permission(p["name"])
                        await self.hook_system.emit_permission_response(
                            p["name"], permission_granted
                        )
                        if not permission_granted:
                            err_msg = "Permission denied by user."
                            yield create_tool_result(
                                id=p["client_id"], content=err_msg, is_error=True
                            )
                            self.session.add_tool_result(
                                p["id"], err_msg, is_error=True, client_id=p["client_id"]
                            )
                            t.turn_events += 1
                            self._emit_tool_call(
                                tool_name=p["name"],
                                latency_ms=0,
                                success=False,
                                error_message=err_msg,
                            )
                            yield create_tool_call_end(id=p["client_id"])
                            t.turn_events += 1
                            p["skip"] = True
                            p["error"] = err_msg
                            continue

                    p["policy_decision"] = PolicyDecision.allow(
                        "tool execution authorized by permission engine",
                        policy_id="permission.engine",
                        metadata={"tool": p["name"], "rule": perm_matched, "source": perm_source},
                    )
                    pre_hook = await self.hook_system.emit_pre_tool(p["name"], p["args"])
                    if pre_hook and pre_hook.get("block"):
                        block_reason = (
                            pre_hook.get("block_reason") or f"Blocked by hook: {p['name']}"
                        )
                        yield create_tool_result(
                            id=p["client_id"], content=block_reason, is_error=True
                        )
                        self.session.add_tool_result(
                            p["id"], block_reason, is_error=True, client_id=p["client_id"]
                        )
                        t.turn_events += 1
                        self._emit_tool_call(
                            tool_name=p["name"],
                            latency_ms=0,
                            success=False,
                            error_message=block_reason,
                        )
                        yield create_tool_call_end(id=p["client_id"])
                        t.turn_events += 1
                        p["skip"] = True
                        p["error"] = block_reason
                        continue
                    if pre_hook and pre_hook.get("modified_input"):
                        # Partial-override semantics: merge on top of the
                        # original args (see the primary path above).
                        p["args"] = {**p["args"], **pre_hook["modified_input"]}

                    # Bash gate for secondary tools (same contract as the
                    # primary path above).
                    if p["name"] == "bash" and not p.get("skip"):
                        _bash_cmd = (
                            p["args"].get("command", "") if isinstance(p["args"], dict) else ""
                        )
                        _pre_bash = await self.hook_system.emit_pre_bash(_bash_cmd)
                        if _pre_bash and _pre_bash.get("block"):
                            _bash_reason = _pre_bash.get("block_reason") or "Blocked by hook: bash"
                            yield create_tool_progress(
                                id=p["client_id"], tool_name=p["name"], status="blocked"
                            )
                            yield create_tool_result(
                                id=p["client_id"], content=_bash_reason, is_error=True
                            )
                            self.session.add_tool_result(
                                p["id"], _bash_reason, is_error=True, client_id=p["client_id"]
                            )
                            t.turn_events += 1
                            self._emit_tool_call(
                                tool_name=p["name"],
                                latency_ms=0,
                                success=False,
                                error_message=_bash_reason,
                            )
                            yield create_tool_call_end(id=p["client_id"])
                            t.turn_events += 1
                            p["skip"] = True
                            p["error"] = _bash_reason
                            continue
                        _bash_mi = (_pre_bash or {}).get("modified_input") or {}
                        if (
                            isinstance(p["args"], dict)
                            and isinstance(_bash_mi.get("command"), str)
                            and _bash_mi["command"]
                        ):
                            p["args"]["command"] = _bash_mi["command"]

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
                    if t.slash_command_mode != "goal":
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
                    self._tool_stop_event.clear()
                    stop_task = asyncio.create_task(self._tool_stop_event.wait())
                    done: set[asyncio.Future[Any]] = set()
                    try:
                        while True:
                            done, _pending = await asyncio.wait(
                                {exec_task, stop_task},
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
                    finally:
                        reset_progress_emitter(_emitter_token)
                        reset_current_tool_call_id(_tcid_token)
                        stop_task.cancel()
                        if not exec_task.done():
                            # Turn cancelled or pipeline torn down mid-tool:
                            # cancel the tool so its own teardown runs instead
                            # of leaving it executing detached.
                            exec_task.cancel()
                    stopped = exec_task not in done
                    # Screenshot payloads written by the tool into the runtime
                    # bypass slot (see encre.tools.runtime).  Popped BEFORE the
                    # str pipeline so safety/hooks/budget/wrapping only ever see
                    # the text part; the images ride along to the session as a
                    # side key and are projected into the model context at
                    # request-build time (backends/adaptive.py).
                    pending_images = pop_pending_tool_images(self.session.id or "", p["id"])
                    if stopped:
                        exec_task.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await exec_task
                        result = "Tool stopped by user."
                        tool_error = True
                    else:
                        execution = exec_task.result()
                        state = execution.state
                        if state.succeeded:
                            result = state.final_result
                            result = self.safety.validate_tool_output(p["name"], result)
                            if state.recovery_history:
                                _recovery_correction = RecoveryEngine.infer_correction(state)
                        else:
                            result = state.final_result
                            tool_error = True
                    extra = await self.hook_system.emit_post_tool(p["name"], p["args"], result)
                    if extra:
                        result = result + "\n" + extra
                    await self._collect_tool_skill(p["name"])
                    await self._collect_doc_skills(p["args"])
                except Exception as exc:
                    result = f"Tool execution crashed: {type(exc).__name__}: {exc}"
                    tool_error = True
                result = _apply_result_budget(
                    result,
                    p["tool"],
                    session_id=self.session.id or "",
                    tool_name=p.get("name", ""),
                )
                # Plugin faults grow a model-facing tail: the full error stays
                # verbatim, plus the identities and the manage() recovery path.
                if tool_error:
                    result = annotate_tool_fault(result, tool_name=p.get("name", ""), is_error=True)
                # Prompt-injection defense: wrap untrusted-source results
                # (web, MCP family, plugins, ...) in delimiters on the live path.
                if not tool_error and _is_untrusted_source(p["name"]):
                    result = _wrap_untrusted_result(p["name"], result)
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
                tool_latency = (time.time() - tool_start) * 1000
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
