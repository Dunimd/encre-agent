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

__doc__ = """Single tool authorization gate and gateway result normalizer.

Main path (``phases/tools_prepare.py`` + ``phases/execute.py``), secondary path
(``phases/tools_secondary.py``) and streaming pre-execution (``support.py``)
all share these functions:

1. :func:`gate_tool_call` -- retry guard, ``safety.check_tool_permission``,
   zero-conversion :class:`~encre.contracts.decisions.PolicyDecision`
   preservation, interactive ``ask`` cycle, ``pre_tool`` hook and ``bash``
   veto/rewrite gate.
2. ``loop._run_capability`` -- executes through
   :class:`~encre.capability_gateway.CapabilityGateway` (schema admission,
   ExecutionKernel fence check for side effects, idempotency journal,
   ``RetryableExecutor`` budget, timeout).
3. :func:`normalize_tool_result` -- unpacks ``state.raw_result`` (preserving
   structured dict payloads), validates tool output, runs ``post_tool`` hooks
   and applies budget / fault / untrusted-source defenses.

Only scheduling differs between the paths (parallel fan-out, sequential
execution, or background pre-execution).
"""


import inspect
import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

from encre.contracts.decisions import (
    DecisionKind,
    PermissionAllow,
    PermissionAsk,
    PermissionDeny,
    PolicyDecision,
)
from encre.contracts.evolution import EvolutionSignal, EvolutionSignalKind
from encre.contracts.ports import PolicyPort
from encre.logging_config import get_logger
from encre.recovery import RecoveryEngine
from encre.tools.fault import annotate_tool_fault
from encre.tools.validation import (
    _is_untrusted_source,
    _wrap_untrusted_result,
    unpack_tool_result,
    validate_tool_args,
)
from encre.utils.loop_helpers import (
    _WRITE_TOOL_NAMES,
    _apply_result_budget,
    _args_summary,
    _ensure_plan_items,
    _extract_apply_patch_paths,
    _extract_diff_text,
    _extract_file_path,
    _extract_ref_summary,
    _infer_tool_semantics,
    _is_reference_tool,
    _permission_reason,
    _tool_retry_allowed,
)
from encre.utils.types import (
    Artifact,
    PlanUpdate,
    Reference,
    create_permission_request,
    create_tool_call_end,
    create_tool_call_start,
    create_tool_progress,
    create_tool_result,
)

logger = get_logger(__name__)

__all__ = [
    "GateOutcome",
    "ToolExecutionOutcome",
    "complete_tool_call",
    "gate_tool_call",
    "handle_goal_complete",
    "non_interactive_ask",
    "normalize_policy_decision",
    "normalize_tool_result",
    "policy_port_for",
    "prepare_tool_buffer",
    "record_tool_execution_effects",
    "record_tool_outputs",
    "reject_tool_call",
    "spec_write_block_reason",
]


def normalize_policy_decision(value: Any) -> PolicyDecision:
    """Return an existing ``PolicyDecision`` unchanged (zero conversion).

    ``PolicyDecision`` (including ``PermissionAllow`` / ``PermissionAsk`` /
    ``PermissionDeny``) is the single permission model.  Non-``PolicyDecision``
    values (such as legacy ``.behavior`` doubles) raise ``TypeError`` rather
    than being rebuilt into a fabricated decision.
    """
    if isinstance(value, PolicyDecision):
        return value
    raise TypeError(f"policy decision must be PolicyDecision, got {type(value).__name__}")


def policy_port_for(loop: Any) -> PolicyPort:
    """Resolve the loop's ``PolicyPort`` (explicit port if bound, else safety engine)."""
    port = getattr(loop, "policy_port", None)
    return port if port is not None else loop.safety


def non_interactive_ask(loop: Any, permission: PolicyDecision) -> PolicyDecision:
    """Fail an ``ask`` closed on a machine-originated autonomy self-run."""
    decision = normalize_policy_decision(permission)
    if decision.decision is not DecisionKind.ASK:
        return decision
    try:
        origin = str((getattr(loop.session, "metadata", None) or {}).get("origin") or "")
    except Exception as exc:
        logger.debug("read session origin failed: %s", exc)
        return decision
    if origin != "autonomy":
        return decision
    return PermissionDeny(
        reason=(
            "Workflow requires interactive approval, and an autonomy "
            "self-run has no user to ask. Enable the tool in its plugin "
            "settings, or run it from a user session."
        ),
        policy_id="permission.autonomy_no_human",
        rule=decision.rule,
    )


_SPEC_ARTIFACT_WRITE_TOOLS = frozenset(
    {"file_write", "write_file", "writeFile", "file_edit"}
)
_SPEC_BLOCKED_WRITE_MESSAGE = (
    "Blocked: Spec mode is active and the specification has not been "
    "approved yet. Write tools are disabled. Present the specification "
    "for user review first."
)
_GOAL_COMPLETE_OK_MESSAGE = (
    "Goal marked complete. The active drive is paused; give a short final report."
)
_GOAL_COMPLETE_INVALID_MESSAGE = (
    "Error: goal_complete is only available while goal or spec mode has an "
    "approved objective in progress."
)
_GOAL_COMPLETE_SPEC_REVIEW_PENDING_MESSAGE = (
    "Error: goal_complete is blocked while the specification is awaiting review. "
    "Finish the specification and call submit_review first; after approval, "
    "call goal_complete once every task is verified."
)


def spec_write_block_reason(
    loop: Any,
    tool_name: str,
    args: dict[str, Any] | None,
    *,
    turn: Any | None = None,
) -> str | None:
    """Return the spec-mode refusal for a pre-approval write, else ``None``.

    Single gate shared by primary preparation, intra-turn secondary tools and
    streaming pre-execution. Markdown artifacts stay writable before approval
    (``submit_review`` presents them), and ``bash``/``terminal`` are never
    gated. When *turn* is supplied the resolved approval state is mirrored on
    ``turn.spec_approved`` exactly as the primary path expects.
    """
    run_mode = (
        getattr(turn, "run_mode", None)
        if turn is not None
        else getattr(getattr(loop, "_mode_mgr", None), "run_mode", None)
    )
    if getattr(run_mode, "wire", "") != "spec":
        return None
    spec_engine = getattr(loop, "spec_engine", None)
    if spec_engine is None:
        return None
    if tool_name not in _WRITE_TOOL_NAMES or tool_name in ("bash", "terminal"):
        return None
    if (
        tool_name in _SPEC_ARTIFACT_WRITE_TOOLS
        and isinstance(args, dict)
        and str(args.get("file_path", "") or "").lower().endswith(".md")
    ):
        return None
    allowed = bool(loop._mode_mgr.spec_write_allowed(spec_engine))
    if turn is not None:
        turn.spec_approved = allowed
    return None if allowed else _SPEC_BLOCKED_WRITE_MESSAGE


def record_tool_execution_effects(
    loop: Any,
    t: Any,
    p: dict[str, Any],
    result: str,
    *,
    is_error: bool,
    latency_ms: float,
    undo_pending: dict[str, Any] | None,
    correction: str = "",
) -> None:
    """Commit/discard undo captures, evolution signals and optimizer outcome.

    Single path shared by parallel primary execution, sequential primary
    execution and secondary tools. Errors go only to the experience channel;
    successes push undo captures and can attach a correction summary.
    """
    name = p["name"]
    if is_error:
        loop._undo_discard_for_tool(name, p["args"], undo_pending)
        loop._error_tool_names.add(name)
        evo = getattr(loop, "evolution_port", None)
        if evo is not None:
            loop._emit_evolution(
                EvolutionSignal(
                    kind=EvolutionSignalKind.TOOL_ERROR,
                    tool_name=name,
                    intent=t.prompt[:300],
                    error_type="execution_error",
                    context=p["args_summary"],
                    outcome=result,
                    latency_ms=latency_ms,
                    session_id=loop.session.id or "",
                    turn=loop.session.turn_count,
                )
            )
    else:
        loop._undo_commit_for_tool(name, p["args"], undo_pending)
        loop._error_tool_names.discard(name)
        evo = getattr(loop, "evolution_port", None)
        if evo is not None:
            loop._emit_evolution(
                EvolutionSignal(
                    kind=EvolutionSignalKind.TOOL_SUCCESS,
                    tool_name=name,
                    intent=t.prompt[:300],
                    params=p["args"],
                    outcome=result,
                    latency_ms=latency_ms,
                    context=p["args_summary"],
                    correction=correction,
                    session_id=loop.session.id or "",
                    turn=loop.session.turn_count,
                )
            )
    loop.optimizer.record_outcome(
        tool_name=name,
        params=p["args"],
        success=not is_error,
        latency_ms=latency_ms,
    )


async def record_tool_outputs(
    loop: Any,
    t: Any,
    p: dict[str, Any],
    result: str,
    *,
    is_error: bool = False,
    sub_agent_references: list[dict[str, Any]] | None = None,
) -> AsyncGenerator[Any, None]:
    """Record artifacts, references and plan updates for a finished tool call.

    Single output-recording path shared by parallel primary execution,
    sequential primary execution, secondary tools and streaming pre-executed
    results. Errors record nothing; successful calls extract artifact paths
    (including multi-path ``apply_patch``), references (including forwarded
    sub-agent references) and plan items, then mirror plan items onto the
    session.
    """
    if is_error:
        return
    name = p["name"]
    args = p.get("args", {})
    fp = _extract_file_path(name, result)
    if fp:
        if name == "apply_patch":
            for ap_path in _extract_apply_patch_paths(result):
                entry = loop.session.add_artifact(ap_path, name, diff_text="")
                if entry:
                    yield Artifact(artifact=entry)
        else:
            entry = loop.session.add_artifact(
                fp, name, diff_text=_extract_diff_text(name, result)
            )
            if entry:
                yield Artifact(artifact=entry)
    else:
        if _is_reference_tool(name):
            summary = _extract_ref_summary(name, args, result)
            if summary is not None:
                entry = loop.session.add_reference(name, summary)
                yield Reference(reference=entry)
        refs = (
            sub_agent_references
            if sub_agent_references is not None
            else p.get("sub_agent_references") or []
        )
        for sub_ref in refs:
            if isinstance(sub_ref, dict) and _is_reference_tool(
                sub_ref.get("tool", "")
            ):
                ref_entry = loop.session.add_reference(
                    sub_ref.get("tool", ""),
                    sub_ref.get("summary", ""),
                    icon=sub_ref.get("icon", ""),
                )
                yield Reference(reference=ref_entry)
    plan_items = _ensure_plan_items(name, args)
    if plan_items:
        yield PlanUpdate(plan_items=plan_items)
        loop.session.plan_items = plan_items


def _record_tool_result(
    loop: Any,
    t: Any,
    *,
    tool_name: str,
    call_id: str,
    client_id: str,
    result: str,
    is_error: bool,
    latency_ms: float = 0,
    images: list[dict[str, str]] | None = None,
    sub_agent_messages: list[dict[str, Any]] | None = None,
    sub_agent_session_id: str | None = None,
) -> None:
    """Record one terminal tool result in the transcript and telemetry."""
    loop.session.add_tool_result(
        call_id,
        result,
        is_error=is_error,
        sub_agent_messages=sub_agent_messages,
        sub_agent_session_id=sub_agent_session_id,
        client_id=client_id,
        images=images or None,
    )
    if t is not None:
        t.turn_events += 1
    emit_call = getattr(loop, "_emit_tool_call", None)
    if callable(emit_call):
        emit_call(
            tool_name=tool_name,
            latency_ms=latency_ms,
            success=not is_error,
            error_message=result if is_error else "",
        )


async def complete_tool_call(
    loop: Any,
    t: Any = None,
    *,
    tool_name: str,
    call_id: str,
    client_id: str,
    result: str,
    is_error: bool = False,
    latency_ms: float = 0,
    images: list[dict[str, str]] | None = None,
    sub_agent_messages: list[dict[str, Any]] | None = None,
    sub_agent_session_id: str | None = None,
) -> AsyncGenerator[Any, None]:
    """Emit the terminal result/end events and transcript entry for a tool call.

    Shared by synthetic tool outcomes (goal_complete, submit_review, question),
    rejected pre-execution calls, cancelled/crashed tool tombstones, HITL
    resume settlement and streaming pre-executed results. Callers that need
    custom audit/undo/evolution ordering keep their own middle steps. When
    *t* is omitted (e.g. HITL resume outside a live turn), only the event and
    transcript bookkeeping runs.
    """
    yield create_tool_result(
        id=client_id,
        content=result,
        is_error=is_error,
        sub_agent_messages=sub_agent_messages,
        sub_agent_session_id=sub_agent_session_id,
    )
    _record_tool_result(
        loop,
        t,
        tool_name=tool_name,
        call_id=call_id,
        client_id=client_id,
        result=result,
        is_error=is_error,
        latency_ms=latency_ms,
        images=images,
        sub_agent_messages=sub_agent_messages,
        sub_agent_session_id=sub_agent_session_id,
    )
    yield create_tool_call_end(id=client_id)
    if t is not None:
        t.turn_events += 1


async def reject_tool_call(
    loop: Any,
    t: Any,
    *,
    tool_name: str,
    call_id: str,
    client_id: str,
    error: str,
    latency_ms: float = 0,
) -> AsyncGenerator[Any, None]:
    """Emit a terminal error result for a pre-execution rejected tool call.

    Single event/transcript bookkeeping shared by primary and secondary
    preparation (invalid JSON, unknown/unavailable tool, schema failure,
    spec-mode write block, review gate). The caller remains responsible for
    its own prepared-list bookkeeping and for continuing the loop.
    """
    async for _ev in complete_tool_call(
        loop,
        t,
        tool_name=tool_name,
        call_id=call_id,
        client_id=client_id,
        result=error,
        is_error=True,
        latency_ms=latency_ms,
    ):
        yield _ev


async def prepare_tool_buffer(
    loop: Any,
    t: Any,
    buffers: dict[int, dict[str, Any]],
    prepared: list[dict[str, Any]],
    *,
    client_prefix: str,
    record_rejections: bool,
) -> AsyncGenerator[Any, None]:
    """Parse, validate and admit one streamed tool-call buffer.

    Single preparation pipeline shared by primary and secondary tool calls:
    emits ``tool_call_start``, rejects malformed JSON / unknown or unavailable
    tools / invalid schema / spec-mode writes through :func:`reject_tool_call`,
    then appends executable entries to *prepared* (and records rejected
    entries there too when *record_rejections* is true).
    """
    for idx in sorted(buffers.keys()):
        tc = buffers[idx]
        client_id = f"{client_prefix}{idx}"
        yield create_tool_call_start(name=tc["name"], id=client_id)
        t.turn_events += 1

        raw_args = tc["arguments"]
        args: dict[str, Any] = {}
        err_msg = ""
        tool: Any = None
        if isinstance(raw_args, dict):
            args = raw_args
        elif isinstance(raw_args, str) and raw_args.strip():
            try:
                parsed_args = json.loads(raw_args)
            except json.JSONDecodeError:
                err_msg = f"Error: Invalid JSON arguments: {raw_args[:200]}"
            else:
                if isinstance(parsed_args, dict):
                    args = parsed_args
                else:
                    err_msg = (
                        f"Error: invalid arguments for tool '{tc['name']}': "
                        "arguments must be a JSON object"
                    )
        else:
            args = {}

        if not err_msg:
            tool = loop.tool_registry.get(tc["name"])
            if tool is None:
                err_msg = f"Error: Unknown tool: {tc['name']}"
                if loop._model_profile().is_light:
                    # Weak models keep re-emitting the invented call; spell
                    # out the single allowed next action in one short line.
                    err_msg += (
                        ". STOP calling this tool -- it does not exist. Choose "
                        "one tool from the tool payload, or answer in text."
                    )
            elif not loop.discovery.is_tool_callable(tc["name"]):
                err_msg = (
                    f"Error: Tool '{tc['name']}' is not available. "
                    "Enable its plugin or use manage(action='discover', query=...) to find an active capability."
                )
            else:
                _schema_err = validate_tool_args(
                    getattr(tool, "input_schema", None), args
                )
                if _schema_err:
                    err_msg = (
                        f"Error: invalid arguments for tool '{tc['name']}': "
                        f"{_schema_err}"
                    )
                    if loop._model_profile().is_light:
                        err_msg += (
                            f". Fix the arguments for `{tc['name']}` and call it again "
                            "with ONLY the fields shown in its schema."
                        )
                else:
                    _spec_msg = spec_write_block_reason(loop, tc["name"], args, turn=t)
                    if _spec_msg:
                        err_msg = _spec_msg

        if err_msg:
            async for _rej_ev in reject_tool_call(
                loop,
                t,
                tool_name=tc["name"],
                call_id=tc["id"],
                client_id=client_id,
                error=err_msg,
            ):
                yield _rej_ev
            if record_rejections:
                prepared.append(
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

        _safety = getattr(tool, "is_concurrency_safe", None)
        # Third-party plugin tools may not implement the full protocol;
        # default to NOT concurrency-safe (serial execution) so a missing
        # method can never produce a data race.
        is_safe = _safety(args) if callable(_safety) else False
        semantics = _infer_tool_semantics(tc["name"], tool)
        _ts = dict(loop._state_mgr.tool_semantics)
        _ts[tc["name"]] = semantics
        loop._state_mgr.tool_semantics = _ts
        prepared.append(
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


async def handle_goal_complete(
    loop: Any,
    t: Any,
    p: dict[str, Any],
) -> AsyncGenerator[Any, None]:
    """Handle a ``goal_complete`` call emitted by the model.

    Single implementation shared by primary and secondary tool execution:
    finishes the active goal/spec drive through the same mode-manager path.
    Rejected outside goal/spec mode, and rejected in spec Phase 1 until the
    specification review has been approved. Yields the tool result/end events
    for the streaming caller.
    """
    client_id = p["client_id"]
    wire = t.run_mode.wire
    message = ""
    if wire not in ("goal", "spec"):
        message = _GOAL_COMPLETE_INVALID_MESSAGE
    elif wire == "spec" and not loop._mode_mgr.spec_write_allowed(
        getattr(loop, "spec_engine", None)
    ):
        message = _GOAL_COMPLETE_SPEC_REVIEW_PENDING_MESSAGE
    if message:
        async for _ev in reject_tool_call(
            loop,
            t,
            tool_name=p["name"],
            call_id=p["id"],
            client_id=client_id,
            error=message,
        ):
            yield _ev
        p["skip"] = True
        p["error"] = message
        return
    loop._mode_mgr.complete_goal_mode()
    message = _GOAL_COMPLETE_OK_MESSAGE
    async for _ev in complete_tool_call(
        loop,
        t,
        tool_name=p["name"],
        call_id=p["id"],
        client_id=client_id,
        result=message,
    ):
        yield _ev
    p["skip"] = True
    p["result"] = message


@dataclass
class GateOutcome:
    """Outcome of :func:`gate_tool_call`.

    Attributes:
        ok: ``True`` when the call passed all gates and may execute.
        skip: ``True`` when the interactive path already produced the terminal
            tool_result and marked ``p["skip"] = True``.
        deferred: ``True`` (streaming only) when permission was not ``allow``
            and the normal post-stream gate must handle the call.
        block_result: ``True`` (streaming only) when a hook vetoed the call and
            the caller should store ``error`` as an error result.
        error: Rejection or hook-block message (when not allowed).
        decision: Final :class:`PolicyDecision` associated with the call.
        events: Events for the caller's generator to yield in order.
    """

    ok: bool
    skip: bool = False
    deferred: bool = False
    block_result: bool = False
    error: str = ""
    decision: PolicyDecision | None = None
    events: list[Any] = field(default_factory=list)


def _emit_block(
    loop: Any,
    p: dict[str, Any],
    t: Any,
    events: list[Any],
    message: str,
    *,
    status: str = "",
) -> None:
    """Record a blocked/denied result into session history and event list.

    Caller yields ``events`` and adds ``len(events)`` to ``t.turn_events``.
    """
    if status:
        events.append(
            create_tool_progress(id=p["client_id"], tool_name=p["name"], status=status)
        )
    events.append(create_tool_result(id=p["client_id"], content=message, is_error=True))
    _record_tool_result(
        loop,
        None,
        tool_name=p["name"],
        call_id=p["id"],
        client_id=p.get("client_id", ""),
        result=message,
        is_error=True,
    )
    events.append(create_tool_call_end(id=p["client_id"]))
    p["skip"] = True
    p["error"] = message


_SANDBOX_ESCALATION_ARG = "sandbox_permissions"
_SANDBOX_JUSTIFICATION_ARG = "justification"
_SANDBOX_POSTURE_ARG = "sandbox_posture"
_ESCALATION_REQUEST = "require_escalated"


def _take_sandbox_escalation(p: dict[str, Any]) -> tuple[str | None, str]:
    """Detect a per-call sandbox escalation request and strip spoofed posture.

    A model may only *request* escalation through ``sandbox_permissions`` +
    ``justification``; the effective per-call posture key
    (``sandbox_posture``) is written exclusively by this gate after explicit
    user approval, so any model-supplied value is discarded here.
    """
    args = p.get("args")
    if not isinstance(args, dict):
        return None, ""
    args.pop(_SANDBOX_POSTURE_ARG, None)
    raw = args.get(_SANDBOX_ESCALATION_ARG)
    if raw is None or not str(raw).strip():
        return None, ""
    return str(raw).strip().lower(), str(args.get(_SANDBOX_JUSTIFICATION_ARG) or "").strip()


def _apply_sandbox_escalation(p: dict[str, Any]) -> None:
    """Grant this single approved call unrestricted OS confinement."""
    from encre.capabilities.process.sandbox import SandboxPosture

    args = p.get("args")
    if isinstance(args, dict):
        args[_SANDBOX_POSTURE_ARG] = SandboxPosture.DANGER_FULL_ACCESS.value


async def gate_tool_call(
    loop: Any,
    p: dict[str, Any],
    *,
    t: Any = None,
    interactive: bool = True,
    check_retry_guard: bool = True,
    pre_decided: PolicyDecision | None = None,
) -> GateOutcome:
    """Run the canonical authorization + hook gate for one tool call.

    Mutates ``p`` in place: sets ``p["policy_decision"]`` (preserving an
    ``ALLOW`` decision object unchanged), updates ``p["args"]`` with hook
    overrides, and sets ``p["skip"]``/``p["error"]`` when blocked.
    ``interactive=False`` is used only by streaming pre-execution: it never
    prompts, never runs ``_tool_retry_allowed`` when ``check_retry_guard=False``,
    and defers non-``allow`` decisions.

    When ``pre_decided`` is passed (e.g. by cross-process ``resume_approval``
    after explicit user decision + policy recheck), the interactive prompt is
    skipped, but retry guard, plugin permission veto, non-allow blocking,
    ``pre_tool`` / ``pre_bash`` hooks and hook argument rewrites still run.
    Execution still goes through ``_run_capability`` (admission, fence,
    idempotency) by the caller only when ``gate.ok`` is True.
    """
    events: list[Any] = []

    escalation_value: str | None = None
    escalation_reason = ""
    if p.get("name") == "bash":
        escalation_value, escalation_reason = _take_sandbox_escalation(p)
    elif isinstance(p.get("args"), dict):
        p["args"].pop(_SANDBOX_POSTURE_ARG, None)
    if escalation_value is not None and (
        escalation_value != _ESCALATION_REQUEST or not escalation_reason
    ):
        bad_msg = (
            "Invalid sandbox escalation request: pass sandbox_permissions="
            '"require_escalated" together with a non-empty justification.'
        )
        _emit_block(loop, p, t, events, bad_msg, status="blocked")
        return GateOutcome(ok=False, skip=True, error=bad_msg, events=events)

    if check_retry_guard and not _tool_retry_allowed(p, loop._recent_tool_names):
        retry_msg = "Blocked repeated high-risk tool retry. " + p.get("semantics", {}).get(
            "safe_fallback", "Gather more context before retrying."
        )
        _emit_block(loop, p, t, events, retry_msg, status="blocked")
        return GateOutcome(ok=False, skip=True, error=retry_msg, events=events)

    plugin_veto = False
    if pre_decided is not None:
        permission = normalize_policy_decision(pre_decided)
        verdict_fn = getattr(loop, "_plugin_permission_verdict", None)
        if callable(verdict_fn):
            try:
                raw_verdict = verdict_fn(p["name"])
                verdict = await raw_verdict if inspect.isawaitable(raw_verdict) else raw_verdict
            except Exception as exc:
                logger.warning(
                    "plugin verdict failed for %s on pre-decided gate: %s",
                    p["name"],
                    exc,
                )
                verdict = "deny"
            plugin_veto = verdict == "deny"
    else:
        policy_port: PolicyPort = policy_port_for(loop)
        try:
            raw_permission = policy_port.check_tool_permission(p["name"], p["args"])
            if inspect.isawaitable(raw_permission):
                raw_permission = await raw_permission
        except Exception as exc:
            logger.error("Permission check failed for tool %s: %s", p["name"], exc)
            raw_permission = PermissionAsk(
                reason="Permission check unavailable; confirm to proceed.",
                policy_id="safety.permission_unavailable",
            )
        # Malformed non-PolicyDecision returns raise TypeError outside the
        # transport-failure handler: programming errors are never prompted away.
        permission = normalize_policy_decision(raw_permission)

    # An escalation request never bypasses a policy decision: an engine ALLOW
    # is raised to an explicit user confirmation for this one call (a policy
    # DENY below still wins).  A pre-decided (resume) approval already carries
    # the user's consent, so it is not re-promoted.
    if (
        escalation_value is not None
        and pre_decided is None
        and permission.decision is DecisionKind.ALLOW
    ):
        permission = PermissionAsk(
            reason=f"sandbox escalation requested: {escalation_reason}",
            policy_id="safety.sandbox_escalation",
            rule=permission.rule,
        )

    permission = non_interactive_ask(loop, permission)

    perm_source = "hitl_resume" if pre_decided is not None else "engine"
    perm_matched = permission.rule
    emit_perm = getattr(loop, "_emit_permission_decision", None)
    if callable(emit_perm):
        emit_perm(
            p["name"],
            effect=permission.decision.value,
            source=perm_source,
            matched_rule=perm_matched,
        )
    state_mgr = getattr(loop, "_state_mgr", None)
    if state_mgr is not None and hasattr(state_mgr, "record"):
        state_mgr.record(
            "permission_decision",
            {
                "tool": p["name"],
                "source": perm_source,
                "effect": permission.decision.value,
                "rule_index": -1,
            },
        )

    if permission.decision is DecisionKind.DENY:
        deny_reason = (
            permission.reason or _permission_reason(p["name"]) or "Permission denied by policy."
        )
        if escalation_value is not None:
            deny_reason = f"{deny_reason} (sandbox escalation cannot override a policy deny.)"
        if not interactive:
            return GateOutcome(
                ok=False, deferred=True, error=deny_reason, decision=permission
            )
        _emit_block(loop, p, t, events, deny_reason, status="denied")
        return GateOutcome(
            ok=False, skip=True, error=deny_reason, decision=permission, events=events
        )

    if permission.decision is DecisionKind.ASK:
        if not interactive:
            return GateOutcome(
                ok=False,
                deferred=True,
                error=permission.reason,
                decision=permission,
            )
        permission_reason = permission.reason or _permission_reason(p["name"])
        if escalation_value is not None:
            permission_reason = f"sandbox escalation requested: {escalation_reason}"
        if pre_decided is not None:
            # A pre-decided gate never opens a prompt; ASK is not an allow.
            _emit_block(loop, p, t, events, permission_reason, status="denied")
            return GateOutcome(
                ok=False,
                skip=True,
                error=permission_reason,
                decision=permission,
                events=events,
            )
        await loop.hook_system.emit_permission_request(p["name"], permission_reason)
        events.append(
            create_permission_request(
                tool_name=p["name"],
                reason=permission_reason,
                escalation=escalation_value is not None,
                justification=escalation_reason if escalation_value is not None else "",
            )
        )
        _batch = (
            list(getattr(t, "prepared", None) or [])
            if t is not None and isinstance(getattr(t, "prepared", None), list)
            else None
        )
        permission_granted = await loop._request_permission(
            p["name"],
            args=p["args"],
            tool_call_id=str(p.get("id") or ""),
            reason=permission_reason,
            rule=perm_matched,
            batch=_batch,
        )
        await loop.hook_system.emit_permission_response(p["name"], permission_granted)
        if not permission_granted:
            err_msg = "Permission denied by user."
            _emit_block(loop, p, t, events, err_msg)
            return GateOutcome(
                ok=False, skip=True, error=err_msg, decision=permission, events=events
            )
        final_decision: PolicyDecision = PermissionAllow(
            reason="approved by user via permission prompt",
            policy_id="permission.user",
            rule=perm_matched,
            metadata={
                "tool": p["name"],
                "engine_policy_id": permission.policy_id,
            },
        )
        if escalation_value is not None:
            _apply_sandbox_escalation(p)
    else:
        if plugin_veto:
            veto_decision = PermissionDeny(
                reason="Permission denied by plugin permission policy.",
                policy_id="permission.plugin_veto",
                rule=permission.rule,
            )
            veto_msg = veto_decision.reason
            if not interactive:
                return GateOutcome(
                    ok=False, deferred=True, error=veto_msg, decision=veto_decision
                )
            _emit_block(loop, p, t, events, veto_msg, status="denied")
            return GateOutcome(
                ok=False,
                skip=True,
                error=veto_msg,
                decision=veto_decision,
                events=events,
            )
        # Preserve the engine's exact PolicyDecision instance (zero rebuild).
        final_decision = permission
        if escalation_value is not None:
            _apply_sandbox_escalation(p)

    p["policy_decision"] = final_decision

    pre_hook = await loop.hook_system.emit_pre_tool(p["name"], p["args"])
    if pre_hook and pre_hook.get("block"):
        block_reason = pre_hook.get("block_reason") or f"Blocked by hook: {p['name']}"
        if not interactive:
            p["skip"] = True
            p["error"] = block_reason
            return GateOutcome(
                ok=False,
                block_result=True,
                error=block_reason,
                decision=final_decision,
            )
        _emit_block(loop, p, t, events, block_reason, status="blocked")
        return GateOutcome(
            ok=False,
            skip=True,
            error=block_reason,
            decision=final_decision,
            events=events,
        )
    if pre_hook and isinstance(pre_hook.get("modified_input"), dict):
        # Partial-override semantics: merge handler keys onto original args.
        p["args"] = {**p["args"], **pre_hook["modified_input"]}

    if p["name"] == "bash":
        _bash_cmd = p["args"].get("command", "") if isinstance(p["args"], dict) else ""
        _pre_bash = await loop.hook_system.emit_pre_bash(_bash_cmd)
        if _pre_bash and _pre_bash.get("block"):
            _bash_reason = _pre_bash.get("block_reason") or "Blocked by hook: bash"
            if not interactive:
                p["skip"] = True
                p["error"] = _bash_reason
                return GateOutcome(
                    ok=False,
                    block_result=True,
                    error=_bash_reason,
                    decision=final_decision,
                )
            _emit_block(loop, p, t, events, _bash_reason, status="blocked")
            return GateOutcome(
                ok=False,
                skip=True,
                error=_bash_reason,
                decision=final_decision,
                events=events,
            )
        _bash_mi = (_pre_bash or {}).get("modified_input") or {}
        if (
            isinstance(p["args"], dict)
            and isinstance(_bash_mi.get("command"), str)
            and _bash_mi["command"]
        ):
            p["args"]["command"] = _bash_mi["command"]

    return GateOutcome(ok=True, decision=final_decision, events=events)


@dataclass
class ToolExecutionOutcome:
    """Normalized post-gateway tool result shared by every execution path."""

    result: str
    is_error: bool
    latency_ms: float = 0.0
    messages: list[Any] | None = None
    session_id: str | None = None
    references: list[dict[str, Any]] = field(default_factory=list)
    correction: str = ""
    recovery_history: list[Any] = field(default_factory=list)


async def normalize_tool_result(
    loop: Any,
    p: dict[str, Any],
    state: Any,
    *,
    latency_ms: float = 0.0,
    apply_budget: bool = True,
    apply_wrap: bool = True,
    apply_fault: bool = True,
    emit_post: bool = True,
    apply_handoff: bool = False,
) -> ToolExecutionOutcome:
    """Normalize ``RecoveryState`` from ``_run_capability`` into a tool result.

    Single implementation of: ``raw_result`` dict unpacking, output safety
    validation, ``post_tool`` extra context, result budget, plugin fault tail
    and prompt-injection wrapping.
    """
    raw = state.raw_result if state.raw_result is not None else state.final_result
    messages: list[Any] | None = None
    sub_session_id: str | None = None
    references: list[dict[str, Any]] = []
    tool_error = not bool(state.succeeded)
    correction = ""

    if isinstance(raw, dict):
        result, messages, sub_session_id, references, failed, _err = unpack_tool_result(raw)
        if failed:
            tool_error = True
        if apply_handoff and raw.get("handoff"):
            from encre.loop.sub_agent import apply_sub_agent_handoff

            result = apply_sub_agent_handoff(result, raw.get("handoff"), sub_session_id, loop)
    else:
        result, messages, sub_session_id, references, failed, _err = unpack_tool_result(raw)
        if failed:
            tool_error = True

    if not tool_error:
        result = loop.safety.validate_tool_output(p["name"], result)
        if state.recovery_history:
            correction = RecoveryEngine.infer_correction(state)
    else:
        if not result and state.final_result is not None and raw is not state.final_result:
            result = str(state.final_result)

    if emit_post:
        extra = await loop.hook_system.emit_post_tool(p["name"], p["args"], result)
        if extra:
            result = result + "\n" + extra
    if apply_budget:
        result = _apply_result_budget(
            result,
            p.get("tool"),
            session_id=loop.session.id or "",
            tool_name=p.get("name", ""),
        )
    if tool_error and apply_fault:
        result = annotate_tool_fault(result, tool_name=p.get("name", ""), is_error=True)
    if not tool_error and apply_wrap and _is_untrusted_source(p["name"]):
        result = _wrap_untrusted_result(p["name"], result)

    return ToolExecutionOutcome(
        result=result,
        is_error=tool_error,
        latency_ms=latency_ms,
        messages=messages,
        session_id=sub_session_id,
        references=references if isinstance(references, list) else [],
        correction=correction,
        recovery_history=list(state.recovery_history or []),
    )
