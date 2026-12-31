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

__doc__ = """Module: ea_tool_agent.workflow.team

Persistent team dispatch for ``agent(mode="team")``. The SDK owns the
session's single Team and its Team Leader; the plugin only submits the task
and formats the leader's result plus recorded member runs for the desktop.
"""


from typing import Any

from encre.pluginapi.orchestration import run_team_task
from encre.pluginapi.system import get_logger

from ea_tool_agent.workflow.progress import WorkflowProgress

logger = get_logger(__name__)


def _preview(text: Any, limit: int = 360) -> str:
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1].rstrip() + "…"


async def run_team_session(
    goal: str,
    timeout_seconds: float,
    tracker: WorkflowProgress,
    leader_role: str = "",
) -> dict[str, Any]:
    """Send ``goal`` to the session's persistent Team Leader and format the result."""
    del tracker  # leader/member events flow through the orchestration service
    budget = timeout_seconds if timeout_seconds and timeout_seconds > 0 else 3600.0
    result = await run_team_task(
        goal,
        leader_role=leader_role,
        timeout_seconds=budget,
    )
    if not isinstance(result, dict):
        result = {"content": str(result), "messages": []}
    content = str(result.get("content", "") or "").strip()
    failed = bool(result.get("failed") or result.get("error"))
    if not content:
        content = "Error: team task produced no result" if failed else "(no output)"
    members = result.get("members") if isinstance(result.get("members"), list) else []
    leader_role_name = str(result.get("leader_role") or leader_role or "general")
    elapsed = result.get("elapsed")
    elapsed_s = f"{float(elapsed):.1f}" if isinstance(elapsed, int | float) else "0.0"

    rows: list[str] = []
    leader_detail = _preview(content)
    if failed:
        leader_detail = f"Failed: {leader_detail}"
    rows.append(f"- [Team Leader · {leader_role_name}] {leader_detail}")
    done = 0 if failed else 1
    failed_count = 1 if failed else 0
    for member in members:
        if not isinstance(member, dict):
            continue
        role = str(member.get("role") or member.get("agent_name") or "member")
        member_status = str(member.get("status") or "completed").lower()
        member_failed = member_status in ("failed", "error", "cancelled")
        detail = _preview(member.get("result") or member.get("prompt") or "")
        if member_failed:
            failed_count += 1
            rows.append(f"- [{role}] Failed: {detail}")
        else:
            done += 1
            rows.append(f"- [{role}] {detail}")
    total = done + failed_count
    header = f"\n\n## Workflow Result (team mode): {goal}\n"
    counts = f"Tasks: {done}/{total} succeeded, {failed_count} failed in {elapsed_s}s\n"
    body = "### Per-task results:\n" + "\n".join(rows)
    # Quote the leader's report so its own markdown bullets can never be
    # mistaken for the task rows parsed by the desktop overview.
    quoted_report = "\n".join(f"> {line}" if line.strip() else ">" for line in content.splitlines())
    output = f"{quoted_report}{header}{counts}{body}"
    out: dict[str, Any] = {
        "content": output,
        "messages": result.get("messages") if isinstance(result.get("messages"), list) else [],
        "session_id": result.get("leader_session_id") or result.get("session_id") or "",
        "team_id": result.get("team_id") or "",
        "leader_role": leader_role_name,
    }
    if failed:
        out["failed"] = True
    return out
