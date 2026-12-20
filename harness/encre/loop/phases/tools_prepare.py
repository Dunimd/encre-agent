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

"""Primary tool-call preparation and gating for the tools phase.

Split out of :mod:`encre.loop.phases.tools` (which composes this mixin into ``PhaseToolsMixin``): spec approval gate, tool-call preparation, stage inference, sequential permission/hook gating and pre-executed (streaming) result delivery."""

from __future__ import annotations

from encre.logging_config import get_logger
import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator
from typing import Any
from encre.contracts.decisions import PolicyDecision
from encre.loop.state import LoopState as LoopRunState
from encre.loop.turn_ctx import TurnContext
from encre.tools.executor import _is_untrusted_source, _wrap_untrusted_result, validate_tool_args
from encre.utils.loop_helpers import _WRITE_TOOL_NAMES, _apply_result_budget, _args_summary, _ensure_plan_items, _extract_diff_text, _extract_file_path, _extract_ref_summary, _infer_tool_semantics, _is_reference_tool, _permission_reason, _tool_retry_allowed
from encre.utils.types import Artifact, PermissionAsk, PlanUpdate, Reference, create_permission_request, create_question_request, create_system_message, create_tool_call_end, create_tool_call_start, create_tool_progress, create_tool_result

logger = get_logger(__name__)


class PrepareToolsMixin:
    """Primary tool preparation and permission gating."""

    async def _phase_prepare_tools(self, t: TurnContext) -> AsyncGenerator[Any]:
        """Prepare and gate the turn's primary tool calls.

        Args:
            t: The shared turn context.

        Yields:
            Tool start/progress/result/end events, permission and question
            requests, and spec-block system messages.
        """
        # ── Prepare tool calls: parse args, resolve tools, categorize ──
        # NOTE: client-facing events use a per-run synthetic id
        # ("call_{t.tool_id_token}_{idx}") so they match the ids already
        # emitted on tool_call_delta events.  The token is opaque and unique
        # per run (see TurnContext), so ids never repeat across turns the way
        # the old session.turn_count base did once it was reset by a reload or
        # recomputed by a message edit.  Internal session/history/telemetry
        # continues to use the real backend id (tc["id"]). Without this split,
        # the UI would create one stub entry from the deltas (call_x) and a
        # second entry from tool_call_start (real id), rendering each tool call
        # twice.

        # --- Spec approval gate -------------------------------------------------
        # In spec mode, block write tools until the spec is approved.
        # Read-only tools (file_read, grep, glob, etc.) are allowed.
        t.spec_approved = True
        if t.slash_command_mode == "spec" and self.spec_engine is not None:
            _current = self.spec_engine.current_spec
            t.spec_approved = _current is not None and (
                hasattr(_current, "status")
                and getattr(_current.status, "value", None) == "approved"
            )
            if not t.spec_approved:
                # Override the spec mode instruction so the model knows to
                # wait for approval before implementing.
                yield create_system_message(
                    "Specification is pending approval. Write tools are blocked. "
                    "Wait for user to approve the spec before implementing.",
                    kind="spec",
                )
        t.prepared = []
        for idx in sorted(t.tool_call_buffers.keys()):
            tc = t.tool_call_buffers[idx]
            client_id = f"call_{t.tool_id_token}_{idx}"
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
                    self._emit_tool_call(
                        tool_name=tc["name"],
                        latency_ms=0,
                        success=False,
                        error_message=err_msg,
                    )
                    yield create_tool_call_end(id=client_id)
                    t.turn_events += 1
                    t.prepared.append(
                        {
                            "id": tc["id"],
                            "client_id": client_id,
                            "name": tc["name"],
                            "args": args,
                            "tool": None,
                            "skip": True,
                            "error": err_msg,
                        }
                    )
                    continue
            else:
                args = {}

            tool = self.tool_registry.get(tc["name"])
            if tool is None:
                err_msg = f"Error: Unknown tool: {tc['name']}"
                if self._model_profile().is_light:
                    # Weak models keep re-emitting the invented call; spell
                    # out the single allowed next action in one short line.
                    err_msg += (
                        ". STOP calling this tool -- it does not exist. Choose "
                        "one tool from the tool payload, or answer in text."
                    )
                yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                self.session.add_tool_result(tc["id"], err_msg, is_error=True, client_id=client_id)
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=tc["name"],
                    latency_ms=0,
                    success=False,
                    error_message=err_msg,
                )
                yield create_tool_call_end(id=client_id)
                t.turn_events += 1
                t.prepared.append(
                    {
                        "id": tc["id"],
                        "client_id": client_id,
                        "name": tc["name"],
                        "args": args,
                        "tool": None,
                        "skip": True,
                        "error": err_msg,
                    }
                )
                continue

            if not self.discovery.is_tool_visible(self.session.id, tc["name"]):
                err_msg = (
                    f"Error: Tool '{tc['name']}' is not active in this session. "
                    "Use manage(action='discover', query=...) to find the capability, "
                    "then manage(action='activate', name=...) before calling it."
                )
                yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                self.session.add_tool_result(tc["id"], err_msg, is_error=True, client_id=client_id)
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=tc["name"],
                    latency_ms=0,
                    success=False,
                    error_message=err_msg,
                )
                yield create_tool_call_end(id=client_id)
                t.turn_events += 1
                t.prepared.append(
                    {
                        "id": tc["id"],
                        "client_id": client_id,
                        "name": tc["name"],
                        "args": args,
                        "tool": tool,
                        "skip": True,
                        "error": err_msg,
                    }
                )
                continue

            # --- Argument schema validation (pre-execution) -----------------
            # Validate the model-emitted arguments against the registry's
            # JSON Schema before gating/execution.  Failures return a
            # structured error immediately -- no LLM repair, no retry.
            _schema_err = validate_tool_args(getattr(tool, "input_schema", None), args)
            if _schema_err:
                err_msg = f"Error: invalid arguments for tool '{tc['name']}': {_schema_err}"
                if self._model_profile().is_light:
                    err_msg += (
                        f". Fix the arguments for `{tc['name']}` and call it again "
                        "with ONLY the fields shown in its schema."
                    )
                yield create_tool_result(id=client_id, content=err_msg, is_error=True)
                self.session.add_tool_result(tc["id"], err_msg, is_error=True, client_id=client_id)
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=tc["name"],
                    latency_ms=0,
                    success=False,
                    error_message=err_msg,
                )
                yield create_tool_call_end(id=client_id)
                t.turn_events += 1
                t.prepared.append(
                    {
                        "id": tc["id"],
                        "client_id": client_id,
                        "name": tc["name"],
                        "args": args,
                        "tool": tool,
                        "skip": True,
                        "error": err_msg,
                    }
                )
                continue

            # ── Spec approval gate: block write tools ───────────
            # In spec mode, if the spec hasn't been approved yet,
            # block file-writing tools (file_write, file_edit,
            # apply_patch).  Commands (bash/terminal) are NEVER gated:
            # the model must be able to run them to produce results,
            # exactly like normal mode.  Read-only tools are always
            # allowed so the model can still gather context.
            _spec_block = False
            if (
                t.slash_command_mode == "spec"
                and self.spec_engine is not None
                and tc["name"] in _WRITE_TOOL_NAMES
                and tc["name"] not in ("bash", "terminal")
            ):
                # Markdown artifacts are the spec phase's deliverable: writing
                # them stays allowed pre-approval (submit_review presents them).
                _md_artifact = tc["name"] in (
                    "file_write",
                    "write_file",
                    "writeFile",
                    "file_edit",
                ) and str(args.get("file_path", "") or "").lower().endswith(".md")
                if not _md_artifact:
                    # An approved standing spec goal also opens the gate: the
                    # spec engine's status is in-memory and is lost on reload,
                    # so without it a resumed objective would block itself.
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
                t.prepared.append(
                    {
                        "id": tc["id"],
                        "client_id": client_id,
                        "name": tc["name"],
                        "args": args,
                        "tool": tool,
                        "skip": True,
                        "error": _spec_msg,
                    }
                )
                continue

            _safety = getattr(tool, "is_concurrency_safe", None)
            # Third-party plugin tools may not implement the full protocol;
            # default to NOT concurrency-safe (serial execution) so a
            # missing method can never produce a data race.
            is_safe = _safety(args) if callable(_safety) else False
            semantics = _infer_tool_semantics(tc["name"], tool)
            _ts = dict(self._state_mgr.tool_semantics)
            _ts[tc["name"]] = semantics
            self._state_mgr.tool_semantics = _ts
            t.prepared.append(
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

        # A tool pre-executed during streaming is consumed below and never
        # reaches the execute phase, so it would otherwise never receive a
        # "running" progress frame -- the client's strip sat on "pending" for
        # the whole (possibly long) command and only the terminal stop control
        # exposed it.  Announce "running" here, before the drain below blocks
        # for the entire execution, so the control appears as soon as the tool
        # starts instead of only after a session reload forces the status.
        for _pre_p in t.prepared:
            _pre_cid = _pre_p.get("client_id", "")
            if (
                _pre_cid
                and _pre_cid in self._streaming_tool_clients
                and _pre_cid not in self._streaming_tool_results
            ):
                yield create_tool_progress(id=_pre_cid, tool_name=_pre_p["name"], status="running")

        # Tag tools that were pre-executed during streaming so the permission
        # and execution phases can skip re-execution.  Drain the background
        # pre-execution tasks first: without this a still-running task and
        # the sequential path below could both execute the same tool.
        if self._streaming_tool_tasks:
            _pre_tasks = list(self._streaming_tool_tasks)
            try:
                with contextlib.suppress(Exception):
                    await asyncio.gather(*_pre_tasks, return_exceptions=True)
            finally:
                # Cancelled while waiting (user Stop): cancel the still-running
                # pre-executions too, so a long bash command cannot outlive
                # the turn it was started for.
                for _task in _pre_tasks:
                    if not _task.done():
                        _task.cancel()
            self._streaming_tool_tasks.clear()
        if self._streaming_tool_results:
            for _pre_p in t.prepared:
                if _pre_p["client_id"] in self._streaming_tool_results:
                    _pre_p["pre_executed"] = True

        next_stage = self._infer_task_stage(t.prompt, t.prepared)
        self._set_task_stage(next_stage, reason="tool preparation")
        self._refresh_working_set(t.prompt, t.prepared)

        # Permission & hooks for all tools (sequential -- may need user input)
        if self._cancelled():
            # Tombstone: the user cancelled mid-turn after the model
            # issued tool_calls but before they were executed.  Synthesize
            # error tool_results so the API does not reject the *next*
            # request with an orphan tool_use / tool_result mismatch.
            for _prep in t.prepared:
                if not _prep.get("skip") and not _prep.get("pre_executed"):
                    self.session.add_tool_result(
                        _prep["id"],
                        "[Cancelled by user]",
                        is_error=True,
                        client_id=_prep.get("client_id", ""),
                    )
            t.do_break = True
            return
        for p in t.prepared:
            if self._cancelled():
                break
            if p.get("skip") or p.get("pre_executed"):
                continue
            if not _tool_retry_allowed(p, self._recent_tool_names):
                retry_msg = "Blocked repeated high-risk tool retry. " + p.get("semantics", {}).get(
                    "safe_fallback", "Gather more context before retrying."
                )
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="blocked")
                yield create_tool_result(id=p["client_id"], content=retry_msg, is_error=True)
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
            # Single authorization entry: the Rust permission engine owns
            # every layer (structured rules, immune paths, dangerous-command
            # blacklist, learned policies, tool danger level), so the loop only
            # asks for a decision and reports the outcome.  No Python rule
            # engine runs before it any more -- a pre-check could previously
            # allow a call the engine would have refused.
            try:
                permission = await self.safety.check_tool_permission(p["name"], p["args"])
            except Exception as _perm_exc:
                # Degrade to ask: a crashed permission check must never
                # translate into silent approval.
                logger.error("Permission check failed for tool %s: %s", p["name"], _perm_exc)
                permission = PermissionAsk(
                    reason="Permission check unavailable; confirm to proceed."
                )
            permission = self._non_interactive_ask(permission)
            perm_source = "engine"
            perm_matched = str(getattr(permission, "rule", "") or "")
            # Decision-source audit: telemetry + loop event stream.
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
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="denied")
                yield create_tool_result(id=p["client_id"], content=deny_reason, is_error=True)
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
                # Prefer the reason supplied by the Rust permission
                # engine (e.g. "Command matches dangerous pattern:
                # \brm\s+.*-(?:[a-z]*r[a-z]*f|rf)\b").  Fall back
                # to a generic message if the engine didn't supply
                # one.
                permission_reason = getattr(permission, "reason", "") or _permission_reason(
                    p["name"]
                )
                await self.hook_system.emit_permission_request(p["name"], permission_reason)
                yield create_permission_request(
                    tool_name=p["name"],
                    reason=permission_reason,
                )
                permission_granted = await self._request_permission(p["name"])
                await self.hook_system.emit_permission_response(p["name"], permission_granted)
                if not permission_granted:
                    err_msg = "Permission denied by user."
                    yield create_tool_result(id=p["client_id"], content=err_msg, is_error=True)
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
                block_reason = pre_hook.get("block_reason") or f"Blocked by hook: {p['name']}"
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="blocked")
                yield create_tool_result(id=p["client_id"], content=block_reason, is_error=True)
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
                # Partial-override semantics: merge the handler's keys on
                # top of the original args -- a handler that only tweaks
                # one field must not erase the rest of the tool input.
                p["args"] = {**p["args"], **pre_hook["modified_input"]}

            # Bash gate: a dedicated veto/rewrite point for shell commands.
            # Plugins may block a raw command outright or rewrite it before
            # execution -- deeper than generic pre_tool_exec because the
            # guarded surface is the command STRING, not the arg dict.
            if p["name"] == "bash" and not p.get("skip"):
                _bash_cmd = p["args"].get("command", "") if isinstance(p["args"], dict) else ""
                _pre_bash = await self.hook_system.emit_pre_bash(_bash_cmd)
                if _pre_bash and _pre_bash.get("block"):
                    _bash_reason = _pre_bash.get("block_reason") or "Blocked by hook: bash"
                    yield create_tool_progress(
                        id=p["client_id"], tool_name=p["name"], status="blocked"
                    )
                    yield create_tool_result(id=p["client_id"], content=_bash_reason, is_error=True)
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

            # ── goal_complete: the model's explicit end of goal mode ──
            if p["name"] == "goal_complete":
                if t.slash_command_mode != "goal":
                    _gc_err = (
                        "Error: goal_complete is only available in goal mode. "
                        "In spec mode the review decides when implementation may proceed."
                    )
                    yield create_tool_result(id=p["client_id"], content=_gc_err, is_error=True)
                    self.session.add_tool_result(
                        p["id"], _gc_err, is_error=True, client_id=p["client_id"]
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=p["name"],
                        latency_ms=0,
                        success=False,
                        error_message=_gc_err,
                    )
                    yield create_tool_call_end(id=p["client_id"])
                    t.turn_events += 1
                    p["skip"] = True
                    p["error"] = _gc_err
                    continue
                self._mode_mgr.complete_goal_mode()
                _gc_ok = "Goal marked complete. Goal mode has ended; give a short final report."
                yield create_tool_result(id=p["client_id"], content=_gc_ok)
                self.session.add_tool_result(p["id"], _gc_ok, client_id=p["client_id"])
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=p["name"],
                    latency_ms=0,
                    success=True,
                )
                yield create_tool_call_end(id=p["client_id"])
                t.turn_events += 1
                p["skip"] = True
                p["result"] = _gc_ok
                continue

            # ── submit_review: block until the user decides on a review ──
            if p["name"] == "submit_review":
                mode_now = t.slash_command_mode
                # Review-first guard: a review card presents work product
                # (research results + artifact files).  When not a single
                # other tool call exists in the session, the model is
                # demanding approval before doing any work -- reject it and
                # send it back to the tools, exactly like normal mode.
                if not _session_has_tool_work(self.session.messages):
                    result = (
                        "Error: submit_review was called before any tool work. "
                        "A review presents research results and artifact files, "
                        "and none exist yet. Use your tools exactly like normal "
                        "mode first (file_read / glob / grep / read-only bash / "
                        "web_search) to gather context, write the artifact files "
                        "with file_write, then call submit_review again with "
                        "their real paths."
                    )
                    logger.warning(
                        "[review] submit_review rejected: no tool work in session (mode=%s)",
                        mode_now,
                    )
                    yield create_tool_result(id=p["client_id"], content=result, is_error=True)
                    self.session.add_tool_result(
                        p["id"], result, is_error=True, client_id=p["client_id"]
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=p["name"],
                        latency_ms=0,
                        success=False,
                        error_message=result,
                    )
                    yield create_tool_call_end(id=p["client_id"])
                    t.turn_events += 1
                    p["skip"] = True
                    p["error"] = result
                    continue
                # Any mode may submit work for review.  Spec mode additionally
                # registers the package with the spec engine (see
                # _build_review_from_args); normal and goal modes just show the
                # card so the user can approve or redirect the finished work
                # without first entering spec mode.
                review = self._build_review_from_args(p["args"], mode_now, p["client_id"])
                if review is None:
                    logger.warning(
                        "[review] submit_review produced no card: mode=%s args=%r",
                        mode_now,
                        p["args"],
                    )
                    result = (
                        "Error: submit_review produced no review card because "
                        "none of the supplied files exist on disk. Write the "
                        "artifact files first with file_write, then call "
                        "submit_review again with their real paths."
                    )
                    yield create_tool_result(id=p["client_id"], content=result, is_error=True)
                    self.session.add_tool_result(
                        p["id"], result, is_error=True, client_id=p["client_id"]
                    )
                    t.turn_events += 1
                    self._emit_tool_call(
                        tool_name=p["name"],
                        latency_ms=0,
                        success=False,
                        error_message=result,
                    )
                    yield create_tool_call_end(id=p["client_id"])
                    t.turn_events += 1
                    p["skip"] = True
                    p["error"] = result
                    continue
                # Projected to the `review` WS frame by events.wire --
                # the desktop renders the review card from it.
                logger.info(
                    "[review] card shown: review=%s call=%s mode=%s files=%d",
                    review.review_id,
                    p["client_id"],
                    mode_now,
                    len(review.files),
                )
                yield create_system_message(
                    f"__review__:{json.dumps(review.__dict__, ensure_ascii=False)}",
                    kind="review",
                )
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="running")
                self._review_event = asyncio.Event()
                self._review_decision = None
                self._transition_loop(LoopRunState.WAITING_REVIEW, {"tool": "submit_review"})
                try:
                    await asyncio.wait_for(self._review_event.wait(), timeout=1800.0)
                except TimeoutError:
                    self._review_decision = (
                        False,
                        "The review request timed out; the user has not decided yet.",
                    )
                    # Nothing waits on the card any more -- retire it, or it
                    # keeps offering a decision that goes nowhere.
                    _dead = self._cancel_pending_review()
                    if _dead is not None:
                        yield create_system_message(
                            f"__review__:{json.dumps(_dead, ensure_ascii=False)}",
                            kind="review",
                        )
                finally:
                    self._transition_loop(LoopRunState.RUNNING, {"tool": "submit_review"})
                self._review_event = None
                approved, feedback = self._review_decision or (False, "")
                logger.info(
                    "[review] resolved: review=%s approved=%s feedback=%r",
                    review.review_id,
                    approved,
                    feedback[:80],
                )
                if approved:
                    result = (
                        "Review approved by the user. Proceed with "
                        "implementation exactly as specified in the reviewed files."
                    )
                else:
                    # The card's 取消 carries no free text: the model is told
                    # the review was rejected and must go ask the user what has
                    # to change, so the follow-up lands in the transcript as
                    # a question instead of a silent guess-and-resubmit.
                    result = (
                        "Review rejected by the user."
                        + (f" Feedback: {feedback}" if feedback else "")
                        + " Do NOT revise the artifacts on your own: ask the "
                        "user what must change so the work matches their "
                        "requirements (the question tool), then update the "
                        "files and call submit_review again."
                    )
                yield create_tool_result(id=p["client_id"], content=result)
                self.session.add_tool_result(p["id"], result, client_id=p["client_id"])
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=p["name"],
                    latency_ms=0,
                    success=True,
                )
                yield create_tool_call_end(id=p["client_id"])
                t.turn_events += 1
                p["skip"] = True
                p["result"] = result
                continue

            # ── Question tool: block until user answers ──
            if p["name"] == "question":
                args = p["args"]
                questions_list: list[dict[str, Any]] = []
                questions_raw = args.get("questions")
                if isinstance(questions_raw, str):
                    # Narrow suppress: a malformed JSON string is recoverable
                    # (the raw text is kept), but KeyboardInterrupt and other
                    # BaseExceptions must propagate.
                    with contextlib.suppress(json.JSONDecodeError, TypeError, ValueError):
                        questions_raw = json.loads(questions_raw)
                if questions_raw and isinstance(questions_raw, list):
                    for q in questions_raw:
                        if isinstance(q, dict):
                            text = (q.get("question") or "").strip()
                            if text:
                                item: dict[str, Any] = {"question": text}
                                if q.get("details"):
                                    item["details"] = str(q["details"]).strip()
                                if q.get("options") and isinstance(q["options"], list):
                                    item["options"] = [str(o) for o in q["options"]]
                                questions_list.append(item)
                q_text = (args.get("question") or "").strip()
                if q_text:
                    item: dict[str, Any] = {"question": q_text}
                    if args.get("details"):
                        item["details"] = str(args["details"]).strip()
                    if args.get("options") and isinstance(args["options"], list):
                        item["options"] = [str(o) for o in args["options"]]
                    questions_list.append(item)
                yield create_question_request(
                    tool_call_id=p["client_id"],
                    questions=questions_list,
                )
                yield create_tool_progress(id=p["client_id"], tool_name=p["name"], status="running")
                self._question_event = asyncio.Event()
                self._question_answers = ""
                # Loop runtime state: the question tool blocks the turn on
                # user input -- track that window explicitly.
                self._transition_loop(LoopRunState.WAITING_QUESTION, {"tool": "question"})
                try:
                    await asyncio.wait_for(self._question_event.wait(), timeout=300.0)
                except TimeoutError:
                    self._question_answers = "Error: Question timed out."
                finally:
                    self._transition_loop(LoopRunState.RUNNING, {"tool": "question"})
                self._question_event = None
                _qa = self._question_answers
                # Batched ask: the client returned one answer per question (in
                # ask order).  Flatten to one Q-block per question — the
                # question text on the Q-line and the indented answer beneath —
                # so both the model and the collapsed UI strip can align each
                # answer with the question it belongs to.
                if isinstance(_qa, list):
                    result = "\n".join(
                        f"Q{i + 1}: {q.get('question', '')}\n    {a}"
                        for i, (q, a) in enumerate(zip(questions_list, _qa, strict=False))
                    )
                elif _qa.startswith("Error"):
                    # Timeout / failure text stays as-is; wrapping an error into
                    # a Q-block would imply the user answered.
                    result = _qa
                elif questions_list:
                    # Single ask: same Q-block shape as batched asks so the
                    # collapsed strip and the expandable body stay uniform.
                    result = f"Q1: {questions_list[0].get('question', '')}\n    {_qa}"
                else:
                    result = _qa
                yield create_tool_result(id=p["client_id"], content=result)
                self.session.add_tool_result(p["id"], result, client_id=p["client_id"])
                t.turn_events += 1
                self._emit_tool_call(
                    tool_name=p["name"],
                    latency_ms=0,
                    success=True,
                )
                yield create_tool_call_end(id=p["client_id"])
                t.turn_events += 1
                p["skip"] = True
                p["result"] = result
                continue

        # ── Yield results for pre-executed (streaming) tools ─────────
        for p in list(t.prepared):
            if not p.get("pre_executed"):
                continue
            pr = self._streaming_tool_results[p["client_id"]]
            _pre_result = _apply_result_budget(
                pr["result"],
                p["tool"],
                session_id=self.session.id or "",
                tool_name=p.get("name", ""),
            )
            # Prompt-injection defense: wrap untrusted-source results
            # (web, MCP family, plugins, ...) in delimiters on the live path.
            if not pr["is_error"] and _is_untrusted_source(p["name"]):
                _pre_result = _wrap_untrusted_result(p["name"], _pre_result)
            yield create_tool_result(
                id=p["client_id"],
                content=_pre_result,
                is_error=pr["is_error"],
            )
            self.session.add_tool_result(
                p["id"],
                _pre_result,
                is_error=pr["is_error"],
                client_id=p["client_id"],
            )
            t.turn_events += 1
            self._emit_tool_call(
                tool_name=p["name"],
                latency_ms=pr["latency_ms"],
                success=not pr["is_error"],
            )
            if pr["is_error"]:
                self._error_tool_names.add(p["name"])
            else:
                self._error_tool_names.discard(p["name"])
            yield create_tool_call_end(id=p["client_id"])
            t.turn_events += 1
            if not pr["is_error"]:
                _fp = _extract_file_path(p["name"], _pre_result)
                if _fp:
                    _dt = _extract_diff_text(p["name"], _pre_result)
                    _entry = self.session.add_artifact(_fp, p["name"], diff_text=_dt)
                    if _entry:
                        yield Artifact(artifact=_entry)
                elif _is_reference_tool(p["name"]):
                    _summary = _extract_ref_summary(p["name"], p.get("args", {}), _pre_result)
                    if _summary is not None:
                        _entry = self.session.add_reference(p["name"], _summary)
                        yield Reference(reference=_entry)
                _plan_items = _ensure_plan_items(p["name"], p["args"])
                if _plan_items:
                    yield PlanUpdate(plan_items=_plan_items)
            t.prepared.remove(p)

def _session_has_tool_work(messages: list[dict[str, Any]]) -> bool:
    """True when the transcript holds at least one non-``submit_review`` tool call.

    Review presents work product -- research results and artifact
    files produced with tools.  A ``submit_review`` call from a session that
    never executed any other tool call is a review-first demand: the model
    asks the user to approve work that does not exist yet.  The current
    turn's assistant message (carrying this batch's ``tool_calls``) is
    persisted by the post-stream phase before tools execute, so artifact
    writes batched in the same turn count as tool work.
    """
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            name = str(fn.get("name", "") or "")
            if name and name != "submit_review":
                return True
    return False
