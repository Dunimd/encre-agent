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

__doc__ = """Module: ea_tool_agent.workflow.light

Workflow mode of the ``agent`` tool: decompose the goal into a dependency-aware
DAG through the shared ``EncreTaskPlanner`` and execute it over
``DagExecutor`` (retries, dependency-output injection, bounded parallelism).
Every node runs through the SDK delegation entry and carries a peer role
identity so it joins the host's peer-dialogue channel.
"""


import asyncio
import uuid
from typing import Any

from encre.pluginapi.orchestration import (
    DagExecutor,
    DelegationRequest,
    EncreTaskPlanner,
    NodeResult,
    TaskNode,
    submit_delegation,
)
from encre.pluginapi.system import get_logger

from ea_tool_agent.constants import (
    DEFAULT_LIGHT_TIMEOUT_SECONDS,
    MAX_PARALLEL_SUB_AGENTS,
    NODE_MAX_TURNS,
)
from ea_tool_agent.workflow.progress import WorkflowProgress

logger = get_logger(__name__)


async def run_light_workflow(
    goal: str,
    timeout_seconds: float,
    tracker: WorkflowProgress,
    workflow_id: str = "",
) -> dict[str, Any]:
    """Execute ``goal`` as a dependency-aware DAG of sub-agent nodes."""
    planner = EncreTaskPlanner()
    tree = planner.plan(goal)

    workflow_id = workflow_id or f"wf_{uuid.uuid4().hex[:10]}"
    all_messages: list[dict[str, Any]] = []

    await tracker.emit(
        [
            {
                "role": "workflow",
                "type": "workflow_started",
                "workflow_id": workflow_id,
                "goal": tree.goal,
                "total_tasks": len(tree.nodes),
                "task_ids": list(tree.nodes.keys()),
            }
        ]
    )

    async def _run_task_node(node: TaskNode, context: dict[str, Any]) -> str:
        """Execute one DAG node through the SDK delegation entry.

        Injects dependency outputs into the prompt, attaches a peer role
        identity, and fails the node (so the DAG retries or skips dependents)
        when delegation reports an error.
        """
        await tracker.emit(
            [
                {
                    "role": "workflow",
                    "type": "workflow_task",
                    "workflow_id": workflow_id,
                    "task_id": node.id,
                    "task_name": node.name,
                    "status": "started",
                }
            ]
        )
        node_cb = tracker.node_callback_factory(node)

        dep_parts: list[str] = []
        for dep_id in node.dependencies:
            dep = tree.nodes.get(dep_id)
            if dep is not None and dep.result:
                # Truncate to 3000 chars to avoid overwhelming the prompt.
                dep_parts.append(f"Dependency [{dep.name}] output:\n{dep.result[:3000]}")
        dep_context = "\n\n".join(dep_parts)

        prompt = f"## Task: {node.name}\n\n{node.description}\n\n"
        if dep_context:
            prompt += f"{dep_context}\n\n"
        prompt += (
            "You are executing one subtask of a larger workflow. Do NOT "
            "restate the plan. Work ONLY on this task, produce the "
            "concrete deliverable, and report the result with an "
            "explicit completion status. Reference files with "
            "file:line format."
        )

        role_label = (str(node.name or "").strip() or "workflow")[:40]
        result = await submit_delegation(
            DelegationRequest(
                prompt=prompt,
                max_turns=NODE_MAX_TURNS,
                progress_callback=node_cb,
                origin_metadata={
                    "surface": "agent",
                    "workflow_mode": "workflow",
                    "role": f"{role_label}-{uuid.uuid4().hex[:8]}",
                    "agent_name": role_label,
                    "description": node.name,
                },
            )
        )
        sub_result = result.as_mapping()
        content = sub_result.get("content", "")
        all_messages.extend(sub_result.get("messages", []))
        context[node.id] = content

        # The SDK delegation result marks failure with ``error`` (or
        # ``cancelled``); the legacy in-band ``FAILED:`` prefix is still
        # honoured. Either way the node fails so the DAG retries and skips
        # dependents.
        if content.startswith("FAILED:"):
            raise RuntimeError(content[7:])
        if sub_result.get("error") or sub_result.get("cancelled"):
            raise RuntimeError(content or "sub-agent delegation failed")
        return content

    async def _on_progress(nid: str, node_result: NodeResult) -> None:
        """Update node status and emit a workflow_task event."""
        if node_result.status in ("completed", "failed", "skipped"):
            tracker.set_status(nid, node_result.status)
        await tracker.emit(
            [
                {
                    "role": "workflow",
                    "type": "workflow_task",
                    "workflow_id": workflow_id,
                    "task_id": nid,
                    "task_name": node_result.node_name,
                    "status": node_result.status,
                }
            ]
        )

    def _status_lines(title: str, subtitle: str = "") -> str:
        """Format the per-node status summary with [x]/[!]/[>] icons."""
        lines = [f"## {title}", "", f"Workflow ID: `{workflow_id}` (pass as workflow_id to resume unfinished nodes).", ""]
        if subtitle:
            lines += [subtitle, ""]
        for _nid, node in tree.nodes.items():
            icon = "[x]" if node.status == "completed" else "[!]" if node.status == "failed" else "[>]"
            lines.append(f"- {icon} **{node.name}**: {node.result[:200] if node.result else node.status}")
        return "\n".join(lines)

    executor = DagExecutor(
        runner=_run_task_node,
        max_retries=2,
        retry_delay=1.0,
        max_concurrent=MAX_PARALLEL_SUB_AGENTS,
    )
    overall_timeout = timeout_seconds if timeout_seconds > 0 else DEFAULT_LIGHT_TIMEOUT_SECONDS
    try:
        await asyncio.wait_for(
            executor.run(
                tree,
                context={"workflow_id": workflow_id},
                progress_cb=_on_progress,
            ),
            timeout=overall_timeout,
        )
    except asyncio.TimeoutError:
        executor.cancel()
        logger.warning("workflow timed out after %.0fs", overall_timeout)
        await tracker.emit(
            [
                {
                    "role": "workflow",
                    "type": "workflow_completed",
                    "workflow_id": workflow_id,
                    "goal": tree.goal,
                    "success": False,
                    "error": f"timed out after {int(overall_timeout)}s",
                    "completed_count": sum(1 for n in tree.nodes.values() if n.status == "completed"),
                    "failed_count": sum(1 for n in tree.nodes.values() if n.status == "failed"),
                    "skipped_count": sum(1 for n in tree.nodes.values() if n.status == "skipped"),
                }
            ]
        )
        return {
            "content": _status_lines(
                f"Workflow timed out: {tree.goal}",
                f"Stopped after {int(overall_timeout)}s; partial results below.",
            ),
            "messages": tracker.merged_messages() or all_messages,
        }
    except asyncio.CancelledError:
        logger.info(
            "workflow interrupted by user; %d nodes had started",
            len(tracker.node_meta),
        )
        return {
            "content": _status_lines(
                f"Workflow interrupted: {tree.goal}",
                "Stopped by user before completion.",
            ),
            "messages": tracker.merged_messages() or all_messages,
        }
    except Exception as exc:
        executor.cancel()
        logger.exception("workflow execution failed")
        return {
            "content": (f"Workflow failed: {exc}\n\n{_status_lines(f'Partial status: {tree.goal}')}"),
            "messages": tracker.merged_messages() or all_messages,
        }

    success = all(n.status == "completed" for n in tree.nodes.values())
    await tracker.emit(
        [
            {
                "role": "workflow",
                "type": "workflow_completed",
                "workflow_id": workflow_id,
                "goal": tree.goal,
                "success": success,
                "completed_count": sum(1 for n in tree.nodes.values() if n.status == "completed"),
                "failed_count": sum(1 for n in tree.nodes.values() if n.status == "failed"),
                "skipped_count": sum(1 for n in tree.nodes.values() if n.status == "skipped"),
            }
        ]
    )

    return {
        "content": _status_lines(f"Workflow Results: {tree.goal}"),
        "messages": tracker.merged_messages() or all_messages,
    }
