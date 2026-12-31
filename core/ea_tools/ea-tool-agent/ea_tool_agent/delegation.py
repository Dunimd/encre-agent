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

__doc__ = """Module: ea_tool_agent.delegation

Execution engine for the ``agent`` tool: single task, parallel ``tasks``
batch, detached background run, and dispatch into the orchestration modes.

Every host capability is reached through ``encre.pluginapi`` only
(``submit_delegation``, ``spawn_background_sub_agent``,
``get_parent_cache_context``, ``create_sub_agent_task_divider``, ...). Role
profiles carry the role's policy/system prompt/model pins, and every run
carries a role identity in ``origin_metadata`` so it joins the host's
peer-dialogue channel.
"""


import asyncio
import contextlib
import uuid
from typing import Any

from encre.pluginapi.orchestration import (
    CacheContext,
    DelegationRequest,
    create_sub_agent_task_divider,
    get_parent_cache_context,
    get_sub_agent_depth,
    is_team_leader,
    record_team_member_attempt,
    spawn_background_sub_agent,
    submit_delegation,
)
from encre.pluginapi.runtime import MAX_SUB_AGENT_DEPTH, get_session_id, get_workspace
from encre.pluginapi.system import (
    get_logger,
    is_contract_role,
    save_architecture_contract,
)

from ea_tool_agent.constants import MAX_PARALLEL_SUB_AGENTS
from ea_tool_agent.roles import resolve_agent_role, role_display_name, role_error
from ea_tool_agent.workflow import run_workflow_goal

logger = get_logger(__name__)


async def run_one_sub_agent(
    prompt: str,
    agent_name: str,
    progress_callback: Any = None,
    isolated: bool = False,
    cache_context: CacheContext | None = None,
    timeout_seconds: float | None = None,
    resume_session_id: str | None = None,
) -> dict[str, Any]:
    """Run one sub-agent through the SDK delegation entry (``submit_delegation``).

    Used by both the single-task path and the parallel ``tasks`` path. The
    role profile (tool policy, system prompt, approval mode, pinned model) is
    resolved from the session's sub-agent roster and forwarded to the host.
    Provenance (surface, role identity, role name, description) travels in
    ``DelegationRequest.origin_metadata`` so the host's peer-dialogue roster
    and the persisted sub-agent session both carry the role identity.
    """
    logger.info(
        "agent_name=%s | prompt_len=%d | isolated=%s",
        agent_name,
        len(prompt),
        isolated,
    )
    logger.info("prompt=%.300s", prompt)

    _role_error = role_error(agent_name)
    if _role_error:
        # Pre-spawn failure: no member session will exist, so without this
        # record the Team history shows zero members even though the leader
        # tried to delegate.
        record_team_member_attempt(
            role=agent_name or "member",
            prompt=prompt,
            content=_role_error,
            failed=True,
        )
        return {"content": _role_error, "messages": [], "failed": True}
    profile = resolve_agent_role(agent_name)
    if cache_context is None:
        cache_context = get_parent_cache_context()

    role_label = role_display_name(agent_name)
    # Peer-dialogue identity: the host registers every sub-agent in its
    # (workspace, parent-session) domain using ``origin_metadata["role"]`` as
    # the roster display name. The per-run suffix keeps same-role siblings
    # individually addressable by name (the host resolves the first match).
    origin_metadata = {
        "surface": "agent",
        "role": f"{role_label}-{uuid.uuid4().hex[:8]}",
        "agent_name": role_label,
        "description": prompt[:200],
    }

    try:
        # Capture the latest streamed transcript so a timeout can return the
        # partial work instead of an empty placeholder.
        captured: list[dict[str, Any]] = []

        async def _capture_cb(messages: list[dict[str, Any]]) -> None:
            """Capture the sub-agent's latest transcript and forward it upstream.

            Maintains ``captured`` as a shallow copy of the most recent
            snapshot so a timeout can return the partial work instead of an
            empty placeholder. The captured list is intentionally cleared
            before extending so a peer callback can never interleave stale
            messages into the current snapshot.
            """
            if isinstance(messages, list):
                captured.clear()
                captured.extend(messages)
            if progress_callback is not None:
                await progress_callback(messages)

        run_coro = submit_delegation(
            DelegationRequest(
                prompt=prompt,
                max_turns=0,
                progress_callback=_capture_cb,
                cache_context=cache_context,
                resume_session_id=resume_session_id,
                isolated=isolated,
                origin_metadata=origin_metadata,
                **profile,
            )
        )
        if timeout_seconds and timeout_seconds > 0:
            result = await asyncio.wait_for(run_coro, timeout=timeout_seconds)
        else:
            result = await run_coro
        sub_result = result.as_mapping()
        if isinstance(sub_result, dict) and (sub_result.get("error") or sub_result.get("failed")):
            reason = str(
                sub_result.get("error_message")
                or (sub_result.get("error") if isinstance(sub_result.get("error"), str) else "")
                or ""
            ).strip()
            if not str(sub_result.get("content", "") or "").strip():
                sub_result["content"] = f"Error: sub-agent failed{': ' + reason if reason else ''}"
            sub_result["error"] = True
            sub_result["failed"] = True
        # Persist architect sub-agent output as a binding architecture
        # contract artifact so the parent stays anchored to the agreed design.
        if isinstance(sub_result, dict):
            content = str(sub_result.get("content", "") or "")
            failed = bool(sub_result.get("error") or sub_result.get("failed"))
            if agent_name and content.strip() and not failed:
                try:
                    if is_contract_role(agent_name):
                        ws = get_workspace() or ""
                        _saved = save_architecture_contract(
                            ws,
                            agent_name,
                            content,
                            parent_task=prompt,
                        )
                        if _saved:
                            logger.info(
                                "saved %s contract artifact: %s",
                                agent_name,
                                _saved,
                            )
                except Exception:
                    logger.warning(
                        "failed to persist %s contract artifact",
                        agent_name,
                        exc_info=True,
                    )
            return sub_result
        return {"content": str(sub_result), "messages": []}
    except asyncio.TimeoutError:
        # Wall-clock budget exhausted. Stop the sub-agent and return the
        # partial work it already streamed, mirroring the interrupt path.
        text_parts: list[str] = []
        for m in captured:
            if isinstance(m, dict):
                c = m.get("content", "")
                if c and isinstance(c, str):
                    text_parts.append(c)
        content = "\n".join(text_parts) or f"(timed out after {timeout_seconds}s)"
        logger.info(
            "sub-agent timed out after %ss; returning partial result",
            timeout_seconds,
        )
        return {"content": content, "messages": list(captured), "timed_out": True}
    except asyncio.CancelledError:
        # The parent run was stopped: keep whatever the sub-agent already
        # streamed instead of propagating a bare cancellation into the parent.
        raise
    except BaseException as exc:
        # A failure AFTER the sub-agent streamed real work (e.g. contract
        # persistence or worktree teardown) must not discard that work: the
        # UI already showed the transcript, so returning the exception alone
        # makes the parent report a crash for a run that visibly succeeded.
        text_parts: list[str] = []
        for m in captured:
            if isinstance(m, dict):
                c = m.get("content", "")
                if c and isinstance(c, str):
                    text_parts.append(c)
        content = "\n".join(text_parts)
        logger.warning(
            "sub-agent raised %s: %s",
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        if not content:
            # Nothing usable was produced -- report the failure honestly.
            return {
                "content": f"Sub-agent failed: {type(exc).__name__}: {exc}",
                "messages": [],
                "failed": True,
            }
        # Partial success: lead with the real output, note the failure after it.
        return {
            "content": f"{content}\n\n[sub-agent raised {type(exc).__name__} after producing this output: {exc}]",
            "messages": list(captured),
            "timed_out": False,
        }


async def execute_agent(**kwargs: Any) -> Any:
    """Spawn one or more sub-agents, or orchestrate a complex goal.

    Two calling shapes are supported for delegation:

    1. **Single task**: pass ``prompt`` and optionally ``agent_name``. A
       single sub-agent runs and its result is returned as
       ``{"content": ..., "messages": [...]}``.

    2. **Parallel tasks**: pass ``tasks`` as a list of
       ``{"prompt": ..., "agent_name": ...}`` objects. Each task runs
       concurrently via ``asyncio.gather`` and the results are returned in
       submission order. The parent sees a single tool result that
       aggregates the outcomes, with the sub-agent transcripts joined by
       ``task_divider`` markers so the desktop sub-agent view can focus each
       task independently.

    3. **Orchestration**: pass the complete goal as ``prompt`` with
       ``mode="workflow"`` or ``mode="team"``. ``workflow`` plans a one-shot
       task DAG (``EncreTaskPlanner``) and executes it over ``DagExecutor``
       with dependency-aware parallelism and retries; ``team`` sends the
       task to this session's single persistent Team Leader (``agent_name``
       chooses the leader role when the team is first created) and returns
       the leader's result. ``tasks`` must not be combined with these modes.

    **Mode parameter** controls the sub-agent lifecycle or orchestration:

    - ``"sync"`` (default): the parent awaits the sub-agent inline.
    - ``"async"``: detached run owned by the active session's background
      sub-agent manager; returns immediately with a session ID.
    - ``"isolated"``: runs the sub-agent in a temporary worktree so it
      cannot affect the parent's working directory.
    - ``"workflow"``: plan and execute a dependency-aware sub-agent DAG.
    - ``"team"``: send the task to the session's persistent Team Leader, who
      owns and manages the team's members across tasks.

    In workflow/team modes ``resume_session_id`` and ``isolated`` are ignored;
    ``timeout_seconds`` is the overall budget. For ``team``, ``agent_name``
    selects the leader role when the team is first created.
    """
    progress_callback = kwargs.get("progress_callback")
    leader = is_team_leader()
    if get_sub_agent_depth() >= MAX_SUB_AGENT_DEPTH and not leader:
        return {
            "content": "Error: Maximum sub-agent recursion depth reached",
            "messages": [],
        }
    # Resolve lifecycle/worktree flags once so the single path, the ``tasks``
    # batch, and the detached path all observe the same values: "isolated"
    # requests a worktree, not a lifecycle.
    mode = str(kwargs.get("mode", "sync") or "sync").strip().lower()
    isolated = bool(kwargs.get("isolated", False))
    if mode == "isolated":
        isolated = True
        mode = "sync"

    if mode in ("workflow", "team"):
        if leader:
            return {
                "content": "Error: the Team Leader cannot start another workflow or team; delegate to members with mode='sync' or tasks.",
                "messages": [],
            }
        if kwargs.get("tasks"):
            return {
                "content": (f"Error: mode '{mode}' cannot be combined with 'tasks'; pass the complete goal in 'prompt'."),
                "messages": [],
            }
        goal = str(kwargs.get("prompt", "") or "").strip()
        if not goal:
            return {
                "content": f"Error: 'prompt' is required as the goal for mode '{mode}'.",
                "messages": [],
            }
        if not get_session_id():
            return {"content": "Error: No active agent loop found", "messages": []}
        try:
            timeout_seconds = float(kwargs.get("timeout_seconds") or 0)
        except (TypeError, ValueError):
            timeout_seconds = 0.0
        return await run_workflow_goal(
            goal,
            mode,
            timeout_seconds,
            progress_callback,
            agent_name=str(kwargs.get("agent_name", "") or "").strip(),
            workflow_id=str(kwargs.get("workflow_id", "") or "").strip(),
        )

    tasks = kwargs.get("tasks")
    if tasks:
        if not isinstance(tasks, list):
            return {
                "content": "Error: 'tasks' must be an array of {prompt, agent_name} objects.",
                "messages": [],
            }

        def _task_label(idx: int) -> str:
            """Human-readable name for the parallel task at ``idx``."""
            t = tasks[idx] if idx < len(tasks) and isinstance(tasks[idx], dict) else {}
            return t.get("agent_name", "") or "default"

        # Track the latest streamed snapshot per task so the parent's single
        # progress callback can render a combined, live transcript of every
        # parallel sub-agent. Each sub-agent streams into its own slot; we
        # rebuild the merged view on each update so nothing clobbers a peer.
        latest: dict[int, list[dict[str, Any]]] = {}

        async def _emit_combined() -> None:
            """Emit the merged transcript of all parallel sub-agents.

            Iterates every task slot and emits one divider-plus-transcript
            block per task so the frontend can render a stable card grid.
            Failures of the progress callback are swallowed because progress
            reporting is strictly best-effort -- a broken UI sink must never
            fail the actual sub-agent work.
            """
            if progress_callback is None:
                return
            combined: list[dict[str, Any]] = []
            for i in range(len(tasks)):
                ms = latest.get(i) or []
                # Always include a divider so the frontend can create one agent
                # card per task immediately, before any task produces output.
                # An empty slot has not produced anything yet -> ``queued``.
                combined.append(
                    create_sub_agent_task_divider(
                        i,
                        _task_label(i),
                        "running" if ms else "queued",
                    )
                )
                combined.extend(ms)
            with contextlib.suppress(Exception):
                await progress_callback(combined)

        # Pre-initialise every task slot with an empty list and emit the
        # dividers immediately so the frontend creates one agent card per task.
        # Tasks only start streaming once they acquire the semaphore; the
        # initial emit gives the user a visual placeholder for every planned
        # sub-agent before any real work begins.
        for i in range(len(tasks)):
            latest[i] = []
        await _emit_combined()

        # Cap concurrency so at most MAX_PARALLEL_SUB_AGENTS tasks run at
        # once; the rest queue until a slot frees. We deliberately avoid
        # `asyncio.Semaphore`/`asyncio.Condition`: on Python 3.11+ they bind
        # their internal loop lazily via get_event_loop(), which under
        # pytest-asyncio / embedded loops can point at a stale loop and
        # silently disable the cap. asyncio is single-threaded and
        # cooperative, so a synchronous check-and-decrement of a shared int
        # is race-free; `asyncio.sleep(0)` (which always uses the *running*
        # loop) yields control so a finished task can free a slot.
        _slots: list[int] = [MAX_PARALLEL_SUB_AGENTS]

        @contextlib.asynccontextmanager
        async def _acquire_slot():
            """Async semaphore replacement that stays bound to the running loop.

            We deliberately avoid ``asyncio.Semaphore`` / ``asyncio.Condition``:
            on Python 3.11+ they bind their internal loop lazily via
            ``get_event_loop()``, which under pytest-asyncio / embedded loops
            can point at a stale loop and silently disable the cap. ``asyncio``
            is single-threaded and cooperative, so a synchronous check-and-
            decrement of a shared int is race-free; ``asyncio.sleep(0)`` (which
            always uses the *running* loop) yields control so a finished task
            can free a slot.
            """
            nonlocal _slots
            while _slots[0] <= 0:
                await asyncio.sleep(0)
            _slots[0] -= 1
            try:
                yield
            finally:
                _slots[0] += 1

        # Build coroutines for each task
        async def _runner(idx: int, t: dict[str, Any]) -> dict[str, Any]:
            """Run one parallel sub-agent task."""
            if not isinstance(t, dict):
                return {"content": "Error: each task must be a dict", "messages": []}

            async def _cb(messages: list[dict[str, Any]], _idx: int = idx) -> None:
                """Stream this sub-agent's snapshot into its slot.

                Forward this sub-agent's live snapshot into its slot and
                re-emit the merged transcript so the UI creates and keeps
                the card populated during the parallel run. The default
                ``_idx`` binds the loop variable at definition time, which
                prevents late-binding capture across the gather.
                """
                latest[_idx] = messages
                await _emit_combined()

            # Queue here when all slots are busy -- the sub-agent only starts
            # (and streams) once it holds a free concurrency slot.
            async with _acquire_slot():
                return await run_one_sub_agent(
                    t.get("prompt", ""),
                    t.get("agent_name", ""),
                    progress_callback=_cb,
                    isolated=isolated,
                    timeout_seconds=t.get("timeout_seconds"),
                )

        coros = [_runner(i, t) for i, t in enumerate(tasks)]
        try:
            results = await asyncio.gather(*coros, return_exceptions=True)
        except asyncio.CancelledError:
            # Parent run was interrupted (user stopped). The gather is
            # cancelled before every task finishes, so build partial
            # results from whatever each task streamed into ``latest``
            # via the progress callback. This preserves the already-
            # delivered content instead of silently dropping it.
            results = []
            for i in range(len(tasks)):
                msgs = latest.get(i) or []
                text_parts: list[str] = []
                for m in msgs:
                    if isinstance(m, dict):
                        c = m.get("content", "")
                        if c and isinstance(c, str):
                            text_parts.append(c)
                content = "\n".join(text_parts) or "(interrupted)"
                results.append({"content": content, "messages": list(msgs) if msgs else []})
        # Normalize exceptions and derive a per-task status for the UI.
        out: list[dict[str, Any]] = []
        statuses: list[str] = []
        for idx, r in enumerate(results):
            if isinstance(r, BaseException):
                out.append(
                    {
                        "content": f"Sub-agent {idx} failed: {type(r).__name__}: {r}",
                        "messages": [],
                    }
                )
                statuses.append("error")
            else:
                out.append(r)
                if isinstance(r, dict) and (r.get("timed_out") or r.get("failed") or r.get("error")):
                    statuses.append("error")
                else:
                    c = str(r.get("content", "")) if isinstance(r, dict) else str(r)
                    statuses.append("error" if c.startswith("Error:") else "done")
        # Format the aggregated result so the parent can read each
        # sub-agent's outcome cleanly, and aggregate the real transcripts so
        # the tool card renders what actually happened instead of an empty
        # "succeeded" placeholder. References and structured handoff
        # follow-ups from every task are merged so the host's shared
        # consumers treat a batch exactly like a single sub-agent.
        lines = [f"Parallel sub-agent results ({len(out)} tasks):"]
        agg_messages: list[dict[str, Any]] = []
        all_references: list[Any] = []
        next_actions: list[str] = []
        for idx, r in enumerate(out):
            content = r.get("content", "") if isinstance(r, dict) else str(r)
            name = _task_label(idx)
            lines.append(f"\n--- Task {idx + 1} ({name}) ---\n{content}")
            agg_messages.append(create_sub_agent_task_divider(idx, name, statuses[idx]))
            if isinstance(r, dict):
                msgs = r.get("messages") or []
                if isinstance(msgs, list):
                    agg_messages.extend(msgs)
                refs = r.get("references")
                if isinstance(refs, list):
                    all_references.extend(refs)
                handoff = r.get("handoff")
                if isinstance(handoff, dict):
                    next_actions.extend(str(a) for a in (handoff.get("next_actions") or []) if str(a).strip())
        payload: dict[str, Any] = {
            "content": "\n".join(lines),
            "messages": agg_messages,
            "references": all_references,
        }
        if next_actions:
            payload["handoff"] = {"next_actions": next_actions}
        return payload

    if mode == "async":
        agent_name = kwargs.get("agent_name", "")
        prompt_text = kwargs.get("prompt", "")

        resume_sid = str(kwargs.get("resume_session_id", "") or "").strip()
        session_id = "" if resume_sid else str(uuid.uuid4())
        _role_error = role_error(agent_name)
        if _role_error:
            record_team_member_attempt(
                role=agent_name or "member",
                prompt=prompt_text,
                content=_role_error,
                failed=True,
            )
            return {"content": _role_error, "messages": [], "failed": True}
        profile = resolve_agent_role(agent_name)
        role_label = role_display_name(agent_name)
        origin_metadata = {
            "surface": "agent",
            "role": f"{role_label}-{uuid.uuid4().hex[:8]}",
            "agent_name": role_label,
            "description": prompt_text[:200],
        }
        try:
            record = spawn_background_sub_agent(
                prompt_text,
                system_prompt=profile.get("system_prompt", ""),
                tool_policy=profile.get("tool_policy", "all"),
                agent_name=agent_name,
                session_id=session_id or None,
                resume_session_id=resume_sid or None,
                cache_context=get_parent_cache_context(),
                isolated=isolated,
                timeout_seconds=kwargs.get("timeout_seconds"),
                permission_mode=profile.get("permission_mode", ""),
                model_index=profile.get("model_index"),
                origin_metadata=origin_metadata,
            )
        except Exception as exc:
            logger.warning("background sub-agent launch failed: %s", exc, exc_info=True)
            record_team_member_attempt(
                role=agent_name or "member",
                prompt=prompt_text,
                content=f"Error: failed to launch background sub-agent: {type(exc).__name__}: {exc}",
                failed=True,
            )
            return {
                "content": f"Error: failed to launch background sub-agent: {type(exc).__name__}: {exc}",
                "messages": [],
                "failed": True,
            }
        if record is None:
            return {
                "content": "Error: background sub-agents require an active session.",
                "messages": [],
                "failed": True,
            }
        if getattr(record, "status", "") == "failed":
            record_team_member_attempt(
                role=agent_name or "member",
                prompt=prompt_text,
                content=f"Error: failed to launch background sub-agent: {getattr(record, 'error', 'unknown error')}",
                failed=True,
            )
            return {
                "content": f"Error: failed to launch background sub-agent: {getattr(record, 'error', 'unknown error')}",
                "messages": [],
                "failed": True,
            }
        return {
            "content": (
                "[Background sub-agent launched]\n"
                f"Session ID: {getattr(record, 'session_id', session_id or resume_sid)}\n"
                f"Agent: {agent_name or 'default'}\n"
                f"Status: {getattr(record, 'status', 'running')}\n\n"
                "The main agent can continue working immediately. When it finishes, the result is "
                "delivered to the active turn's next model call, or wakes this conversation in a "
                "new turn if it is idle. The full transcript stays in the sub-agent session."
            ),
            "session_id": getattr(record, "session_id", session_id or resume_sid),
            "handle_id": getattr(record, "handle_id", ""),
            "messages": [],
            "mode": "async",
        }

    # Capture the latest streamed transcript so a user interrupt can return
    # the partial work instead of an empty placeholder. The wrapper forwards
    # every snapshot to the real progress callback unchanged.
    last_messages: list[dict[str, Any]] = []

    async def _capturing_cb(messages: list[dict[str, Any]]) -> None:
        """Capture the latest streamed snapshot and forward it to the real sink.

        The wrapper forwards every snapshot to the real progress callback
        unchanged while also stashing a shallow copy of the latest list so a
        user interrupt can return the partial work instead of an empty
        placeholder.
        """
        if isinstance(messages, list):
            last_messages.clear()
            last_messages.extend(messages)
        if progress_callback is not None:
            await progress_callback(messages)

    try:
        return await run_one_sub_agent(
            kwargs.get("prompt", ""),
            kwargs.get("agent_name", ""),
            progress_callback=_capturing_cb,
            isolated=isolated,
            timeout_seconds=kwargs.get("timeout_seconds"),
            resume_session_id=str(kwargs.get("resume_session_id", "") or "").strip() or None,
        )
    except asyncio.CancelledError:
        # User interrupted the single sub-agent. Return whatever the
        # progress callback last delivered so the frontend and the parent
        # model preserve the partial work instead of collapsing to an
        # empty "stopped" placeholder.
        text_parts: list[str] = []
        for m in last_messages:
            if isinstance(m, dict):
                c = m.get("content", "")
                if c and isinstance(c, str):
                    text_parts.append(c)
        content = "\n".join(text_parts) or "(interrupted)"
        return {"content": content, "messages": list(last_messages)}
