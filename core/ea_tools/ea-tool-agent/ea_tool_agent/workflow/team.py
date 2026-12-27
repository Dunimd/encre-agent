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

"""Module: ea_tool_agent.workflow.team

Team mode of the ``agent`` tool: execute the goal through the shared
``EncreSwarmSession`` -- role-specialised teammates, a reviewer gate, a shared
blackboard and proposal-vote consensus.

The swarm's synchronous ``on_event`` callback is bridged onto the host's async
progress callback through an ordered queue, so events reach the frontend while
the run is in flight.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Any

from encre.pluginapi.orchestration import (
    DelegationRequest,
    EncreSwarmSession,
    submit_delegation,
)
from encre.pluginapi.system import get_logger

from ea_tool_agent.constants import DEFAULT_TEAM_TIMEOUT_SECONDS, NODE_MAX_TURNS
from ea_tool_agent.workflow.progress import WorkflowProgress, consensus_to_dict

logger = get_logger(__name__)


async def run_team_workflow(
    goal: str,
    timeout_seconds: float,
    tracker: WorkflowProgress,
) -> dict[str, Any]:
    """Execute ``goal`` through ``EncreSwarmSession``."""
    workflow_id = f"swarm_{uuid.uuid4().hex[:10]}"

    async def _runner(
        prompt: str,
        *,
        system_prompt: str = "",
        max_turns: int = NODE_MAX_TURNS,
        progress_callback: Any = None,
    ) -> dict[str, Any]:
        """Delegate a swarm task through the SDK delegation entry."""
        role_label = (str(getattr(progress_callback, "node_role", "") or "").strip() or "teammate")[:40]
        result = await submit_delegation(
            DelegationRequest(
                prompt=prompt,
                system_prompt=system_prompt,
                max_turns=max_turns,
                progress_callback=progress_callback,
                origin_metadata={
                    "surface": "agent",
                    "workflow_mode": "team",
                    "role": f"{role_label}-{uuid.uuid4().hex[:8]}",
                    "agent_name": role_label,
                    "description": prompt[:200],
                },
            )
        )
        return result.as_mapping()

    # ``EncreSwarmSession.execute`` calls its ``on_event`` callback
    # synchronously while the host progress callback is async. Format payloads
    # into a queue and drain them in order so events actually reach the
    # frontend during the run.
    event_queue: asyncio.Queue[list[dict[str, Any]] | None] = asyncio.Queue()

    def _on_event(event: Any) -> None:
        """Map a ``SwarmEvent`` onto the frontend progress protocol (sync)."""
        msg: dict[str, Any] = {"role": "swarm", "workflow_id": workflow_id}
        et = event.type
        if et == "planning":
            msg.update(
                {
                    "type": "workflow_started",
                    "goal": goal,
                    "progress": event.progress,
                }
            )
        elif et == "task_started":
            tracker.set_status(event.task_id, "running")
            msg.update(
                {
                    "type": "workflow_task",
                    "task_id": event.task_id,
                    "task_name": event.task_name,
                    "role": event.role,
                    "status": "started",
                }
            )
        elif et == "task_completed":
            tracker.set_status(event.task_id, "completed")
            msg.update(
                {
                    "type": "workflow_task",
                    "task_id": event.task_id,
                    "task_name": event.task_name,
                    "role": event.role,
                    "status": "completed",
                    # Truncate result to 500 chars to keep events compact.
                    "result": (event.result or "")[:500],
                }
            )
        elif et == "task_failed":
            tracker.set_status(event.task_id, "failed")
            msg.update(
                {
                    "type": "workflow_task",
                    "task_id": event.task_id,
                    "task_name": event.task_name,
                    "status": "failed",
                    "error": event.error,
                }
            )
        elif et == "consensus":
            msg.update(
                {
                    "type": "swarm_consensus",
                    "consensus": consensus_to_dict(event.consensus),
                }
            )
        elif et == "team_finished":
            msg.update(
                {
                    "type": "workflow_completed",
                    "goal": goal,
                    "summary": event.result,
                    "progress": event.progress,
                    "success": True,
                }
            )
        elif et == "error":
            msg.update(
                {
                    "type": "workflow_completed",
                    "goal": goal,
                    "error": event.error,
                    "success": False,
                }
            )
        else:
            return
        event_queue.put_nowait([msg])
        # Task-terminal events change divider statuses -- refresh the merged
        # node view so completed/failed cards flip immediately.
        if et in ("task_started", "task_completed", "task_failed"):
            event_queue.put_nowait(tracker.merged_messages())

    async def _drain_events() -> None:
        """Emit queued swarm payloads through the async progress callback."""
        while True:
            payload = await event_queue.get()
            try:
                if payload is None:
                    return
                await tracker.emit(payload)
            finally:
                event_queue.task_done()

    session = EncreSwarmSession(
        agent=None,
        goal=goal,
        timeout_seconds=(timeout_seconds if timeout_seconds > 0 else DEFAULT_TEAM_TIMEOUT_SECONDS),
        delegate=_runner,
    )

    pump = asyncio.create_task(_drain_events())
    try:
        result = await session.execute(
            goal=goal,
            on_event=_on_event,
            node_progress_factory=tracker.node_callback_factory,
        )
    except asyncio.CancelledError:
        logger.info(
            "[agent] team interrupted by user; %d nodes had started",
            len(tracker.node_meta),
        )
        lines = [
            f"## Workflow interrupted: {goal}",
            "",
            "Stopped by user before completion.",
        ]
        for tid, meta in tracker.node_meta.items():
            lines.append(f"- [{meta.get('status', 'running')}] {meta.get('task_name', tid)}")
        return {"content": "\n".join(lines), "messages": tracker.merged_messages()}
    except Exception as exc:
        logger.exception("[agent] team execution failed")
        return {"content": f"Workflow failed: {exc}", "messages": tracker.merged_messages()}
    finally:
        event_queue.put_nowait(None)
        with contextlib.suppress(asyncio.CancelledError):
            await pump

    lines = [f"## Workflow Result (team mode): {goal}\n"]
    lines.append(result.summary)
    lines.append("")
    lines.append(
        f"Tasks: {result.completed_tasks}/{result.total_tasks} succeeded, {result.failed_tasks} failed in {result.elapsed_seconds:.1f}s"
    )
    if result.results:
        lines.append("\n### Per-task results:")
        for tid, res in result.results.items():
            lines.append(f"- [{tid}] {res[:300]}")
    if result.consensus is not None:
        cr = consensus_to_dict(result.consensus)
        lines.append(f"\n### Consensus: {cr.get('outcome', 'n/a')}")
        lines.append(f"Votes: {cr.get('vote_counts', {})}")
        if cr.get("selected_task_id"):
            lines.append(f"Selected proposal: [{cr['selected_task_id']}]")
        if cr.get("rationale"):
            lines.append(cr["rationale"])
    return {"content": "\n".join(lines), "messages": tracker.merged_messages()}
