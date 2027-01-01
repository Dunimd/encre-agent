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

__doc__ = """Primary tool-call preparation and gating for the tools phase.

Split out of :mod:`encre.loop.phases.tools` (which composes this mixin into ``PhaseToolsMixin``): spec approval gate, tool-call preparation, stage inference, sequential permission/hook gating and pre-executed (streaming) result delivery."""


from encre.logging_config import get_logger
import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator
from typing import Any
from encre.loop.state import LoopState as LoopRunState
from encre.loop.tool_execution import (
    complete_tool_call,
    gate_tool_call,
    handle_goal_complete,
    prepare_tool_buffer,
    record_tool_outputs,
    reject_tool_call,
)
from encre.loop.turn_ctx import TurnContext
from encre.tools.validation import _is_untrusted_source, _wrap_untrusted_result
from encre.utils.loop_helpers import _apply_result_budget
from encre.utils.types import create_question_request, create_system_message, create_tool_progress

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
        if t.run_mode.wire == "spec" and self.spec_engine is not None:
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
        async for _prep_ev in prepare_tool_buffer(
            self,
            t,
            t.tool_call_buffers,
            t.prepared,
            client_prefix=f"call_{t.tool_id_token}_",
            record_rejections=True,
        ):
            yield _prep_ev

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
            # Single authorization + hook gate shared with secondary tools and
            # streaming pre-execution (loop.tool_execution.gate_tool_call).
            gate = await gate_tool_call(self, p, t=t, interactive=True)
            for _gev in gate.events:
                yield _gev
            t.turn_events += len(gate.events)
            if not gate.ok:
                continue

            # ── goal_complete: the model's explicit end of goal mode ──
            if p["name"] == "goal_complete":
                async for _gc_ev in handle_goal_complete(self, t, p):
                    yield _gc_ev
                continue

            # ── submit_review: block until the user decides on a review ──
            if p["name"] == "submit_review":
                mode_now = t.run_mode.wire
                # Any mode may submit work for review at any time.  Spec mode
                # additionally registers the package with the spec engine (see
                # _build_review_from_args); normal and goal modes just show the
                # card so the user can approve or redirect artifacts without
                # first entering spec mode.
                review = self._build_review_from_args(p["args"], mode_now, p["client_id"])
                if review is None:
                    logger.warning(
                        "submit_review produced no card: mode=%s args=%r",
                        mode_now,
                        p["args"],
                    )
                    result = (
                        "Error: submit_review produced no review card because "
                        "none of the supplied files exist on disk. Write the "
                        "artifact files first with file_write, then call "
                        "submit_review again with their real paths."
                    )
                    async for _rej_ev in reject_tool_call(
                        self,
                        t,
                        tool_name=p["name"],
                        call_id=p["id"],
                        client_id=p["client_id"],
                        error=result,
                    ):
                        yield _rej_ev
                    p["skip"] = True
                    p["error"] = result
                    continue
                # Projected to the `review` WS frame by events.wire --
                # the desktop renders the review card from it.
                logger.info(
                    "card shown: review=%s call=%s mode=%s files=%d",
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
                review_event = asyncio.Event()
                self._review_event = review_event
                self._review_decision = None
                self._transition_loop(LoopRunState.WAITING_REVIEW, {"tool": "submit_review"})
                try:
                    await asyncio.wait_for(review_event.wait(), timeout=1800.0)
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
                    "resolved: review=%s approved=%s feedback=%r",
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
                    if feedback:
                        result = (
                            "Review rejected by the user. Feedback: "
                            f"{feedback} Revise the reviewed files yourself to "
                            "address this feedback, then call submit_review "
                            "again with the updated paths."
                        )
                    else:
                        result = (
                            "Review rejected by the user without feedback. Ask "
                            "the user what must change (the question tool), "
                            "revise the files, then call submit_review again."
                        )
                async for _done_ev in complete_tool_call(
                    self,
                    t,
                    tool_name=p["name"],
                    call_id=p["id"],
                    client_id=p["client_id"],
                    result=result,
                ):
                    yield _done_ev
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
                async for _done_ev in complete_tool_call(
                    self,
                    t,
                    tool_name=p["name"],
                    call_id=p["id"],
                    client_id=p["client_id"],
                    result=result,
                ):
                    yield _done_ev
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
            async for _pre_ev in complete_tool_call(
                self,
                t,
                tool_name=p["name"],
                call_id=p["id"],
                client_id=p["client_id"],
                result=_pre_result,
                is_error=pr["is_error"],
                latency_ms=pr["latency_ms"],
            ):
                yield _pre_ev
            if pr["is_error"]:
                self._error_tool_names.add(p["name"])
            else:
                self._error_tool_names.discard(p["name"])
            async for _out_ev in record_tool_outputs(
                self, t, p, _pre_result, is_error=pr["is_error"]
            ):
                yield _out_ev
            t.prepared.remove(p)
