#!/usr/bin/env python3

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

__doc__ = """Persistent session-owned teams.

Each parent session owns exactly one team.  The main agent talks only to the
team leader; the leader is a persistent sub-agent session that manages its own
members through the ordinary ``agent`` tool.  Member runs are recorded into
the team's JSON record so status survives reconnects and restarts.
"""


import asyncio
import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from encre.contracts.delegation import DelegationRequest
from encre.logging_config import get_logger
from encre.prompts.loader import PromptLoader
from encre.storage.io import delete_stored, get_store, key_exists, read_json, write_json
from encre.team.roles import RoleRegistry
from encre.utils.loop_helpers import loop_session_id

logger = get_logger(__name__)

# Product-layer observers (e.g. the WS handler) subscribe here so Team records
# reach the renderer by push the moment they change, matching the rest of the
# snapshot-push data plane instead of polling team.json on a timer.
_team_listeners: list[Callable[[str, dict[str, Any] | None], None]] = []


def add_team_listener(callback: Callable[[str, dict[str, Any] | None], None]) -> None:
    """Register a synchronous callback notified on every Team record change."""
    if callback not in _team_listeners:
        _team_listeners.append(callback)


def _notify_team_changed(parent_session_id: str, team: dict[str, Any] | None) -> None:
    if not parent_session_id:
        return
    snapshot: dict[str, Any] | None = None
    if team is not None:
        try:
            snapshot = json.loads(json.dumps(team, ensure_ascii=False))
        except (TypeError, ValueError):
            snapshot = None
    for callback in list(_team_listeners):
        try:
            callback(parent_session_id, snapshot)
        except Exception as exc:
            logger.debug("listener failed: %s", exc)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def team_path(parent_session_id: str) -> str:
    """Return the logical key ``<session root>/<session_id>/team.json``.

    The Team is a per-session record, so it lives inside its session
    namespace next to ``files/`` instead of a separate top-level ``teams``
    tree.
    """
    key = str(parent_session_id or "").strip()
    if not key or key in (".", "..") or "/" in key or "\\" in key:
        raise ValueError("valid parent_session_id is required for team_path")
    from encre.storage.session_store import session_storage_key

    return session_storage_key(key, "team.json")


def _host_io():
    """Run team-record persistence under the host guard scope.

    The team store lives under the session directory in the data root, not
    the user's workspace. When the SDK team entry is invoked from a plugin
    tool, the plugin's guard policy narrows writable roots to the workspace
    (empty in a no-workspace general session), so host-owned team writes must
    suspend that policy first.
    """
    from encre.sandbox.guard import host_scope

    return host_scope()


def load_team(parent_session_id: str) -> dict[str, Any] | None:
    with _host_io():
        path = team_path(parent_session_id)
        if not key_exists(path):
            return None
        try:
            data = read_json(path, default=None)
            return data if isinstance(data, dict) and data.get("id") else None
        except (OSError, ValueError):
            return None


def list_teams() -> list[tuple[str, dict[str, Any]]]:
    """Return every persisted Team record keyed by its parent session id.

    Scans the canonical ``sessions/<id>/team.json`` logical locations instead
    of keeping a second registry, so cross-session views (the desktop task
    center) read the same single source that the runtime writes.
    """
    out: list[tuple[str, dict[str, Any]]] = []
    with _host_io():
        from encre.storage.session_store import iter_session_store_roots

        store = get_store()
        seen: set[str] = set()
        for root in iter_session_store_roots():
            for entry in sorted(store.list(root), key=lambda item: item.name):
                if not entry.is_dir or entry.name in seen:
                    continue
                seen.add(entry.name)
                key = entry.name
                team = load_team(key)
                if team is not None:
                    out.append((key, team))
    return out


def save_team(parent_session_id: str, team: dict[str, Any]) -> None:
    with _host_io():
        write_json(team_path(parent_session_id), team)
    _notify_team_changed(parent_session_id, team)


def _new_team_record(parent_session_id: str, workspace: str) -> dict[str, Any]:
    now = _utc_now()
    return {
        "id": f"team_{uuid.uuid4().hex[:10]}",
        "parent_session_id": parent_session_id,
        "workspace": workspace,
        "leader_role": "",
        "leader_session_id": "",
        "started": False,
        "created_at": now,
        "updated_at": now,
        "members": [],
        "tasks": [],
    }


def ensure_team(parent_session_id: str, workspace: str = "") -> dict[str, Any]:
    """Return this session's single Team, creating its unbound record on first use.

    Session startup calls this so the Team exists before the first ``agent``
    tool call.  ``leader_role`` stays empty until the first team task supplies
    it (or falls back to ``general``); the leader session is created when that
    task runs.  Subsequent calls are idempotent and preserve the existing team.
    """
    key = str(parent_session_id or "").strip()
    if not key:
        raise ValueError("parent_session_id is required to initialise a team")
    existing = load_team(key)
    if existing is not None:
        return existing
    team = _new_team_record(key, workspace)
    save_team(key, team)
    return team


def delete_team(parent_session_id: str) -> None:
    with _host_io():
        try:
            delete_stored(team_path(parent_session_id))
        except OSError as exc:
            logger.debug("failed to delete team record: %s", exc)
            return
    _notify_team_changed(parent_session_id, None)


def _leader_system_prompt(leader_role: str) -> str:
    role = RoleRegistry().get(leader_role)
    role_prompt = role.resolve_system_prompt()
    try:
        lead_rules = PromptLoader().load("team_leader", category="skills")
    except Exception:
        lead_rules = ""
    parts = [p for p in (role_prompt.strip(), lead_rules.strip()) if p]
    return "\n\n---\n\n".join(parts)


def _active_loop() -> Any:
    from encre.tools.runtime import resolve_loop

    return resolve_loop()


def _workspace(loop: Any) -> str:
    metadata = getattr(getattr(loop, "session", None), "metadata", None) or {}
    return str(metadata.get("workspace") or "") or os.getcwd()


async def run_team_task(
    prompt: str,
    leader_role: str = "",
    timeout_seconds: float = 0.0,
    progress_callback: Any = None,
) -> dict[str, Any]:
    """Send one task to this session's persistent Team Leader.

    The first call creates the team and chooses ``leader_role`` (default
    ``general``).  Later calls reuse the same team and leader session; passing
    a different leader role is rejected instead of silently replacing the
    leader.
    """
    loop = _active_loop()
    if loop is None:
        return {"content": "Error: No active agent loop found", "messages": [], "failed": True}
    root_session_id = loop_session_id(loop)
    if not root_session_id:
        return {
            "content": "Error: No active session found for team",
            "messages": [],
            "failed": True,
        }

    registry = RoleRegistry()
    requested_role = str(leader_role or "").strip().lower()
    team = load_team(root_session_id)
    changed = False
    if team is None:
        team = _new_team_record(root_session_id, _workspace(loop))
        changed = True
    current_role = str(team.get("leader_role") or "").strip().lower()
    if not current_role:
        role_name = requested_role or "general"
        if role_name not in registry.list_roles():
            return {
                "content": (
                    f"Error: unknown team leader role '{role_name}'. "
                    f"Available roles: {', '.join(registry.list_roles())}"
                ),
                "messages": [],
                "failed": True,
            }
        team["leader_role"] = role_name
        current_role = role_name
        changed = True
    elif requested_role and requested_role != current_role:
        return {
            "content": (
                f"Error: this session already has a team led by '{current_role}'; "
                f"a session has only one team and its leader cannot be changed."
            ),
            "messages": [],
            "failed": True,
        }

    leader_role_name = current_role
    leader_session_id = str(team.get("leader_session_id") or uuid.uuid4())
    if team.get("leader_session_id") != leader_session_id:
        team["leader_session_id"] = leader_session_id
        changed = True
    if changed:
        team["updated_at"] = _utc_now()
        save_team(root_session_id, team)
    leader_role_obj = registry.get(leader_role_name)
    system_prompt = _leader_system_prompt(leader_role_name)
    started_at = time.monotonic()
    origin = {
        "surface": "agent",
        "workflow_mode": "team",
        "team_id": team["id"],
        "team_leader": True,
        "role": f"TeamLead-{leader_role_name}-{leader_session_id[:8]}",
        "agent_name": leader_role_name,
        "description": prompt[:200],
    }

    async def _delegate(resume: bool) -> dict[str, Any]:
        request_kwargs: dict[str, Any] = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "origin_metadata": origin,
            "progress_callback": progress_callback,
            "tool_policy": getattr(leader_role_obj, "tool_policy", "all") or "all",
            "permission_mode": getattr(leader_role_obj, "permission_mode", "") or "",
        }
        if resume:
            request_kwargs["resume_session_id"] = leader_session_id
        else:
            request_kwargs["session_id"] = leader_session_id
        try:
            result = await loop.submit_delegation(DelegationRequest(**request_kwargs))
        except Exception as exc:
            return {
                "content": f"Error: team leader delegation failed: {type(exc).__name__}: {exc}",
                "messages": [],
                "error": str(exc),
                "failed": True,
            }
        return result.as_mapping()

    try:
        if team.get("started"):
            result = await asyncio.wait_for(
                _delegate(True),
                timeout=timeout_seconds if timeout_seconds and timeout_seconds > 0 else None,
            )
            if str(result.get("content") or "").startswith(
                "Error: cannot resume sub-agent session"
            ):
                # The persisted leader session is gone (data cleaned or run on
                # another machine); keep the same team identity and start a
                # fresh leader session rather than failing forever.
                leader_session_id = str(uuid.uuid4())
                team["leader_session_id"] = leader_session_id
                team["started"] = False
                save_team(root_session_id, team)
                result = await asyncio.wait_for(
                    _delegate(False),
                    timeout=timeout_seconds if timeout_seconds and timeout_seconds > 0 else None,
                )
        else:
            result = await asyncio.wait_for(
                _delegate(False),
                timeout=timeout_seconds if timeout_seconds and timeout_seconds > 0 else None,
            )
    except asyncio.TimeoutError:
        elapsed = time.monotonic() - started_at
        return {
            "content": f"Error: team task timed out after {int(timeout_seconds)}s",
            "messages": [],
            "failed": True,
            "team_id": team["id"],
            "leader_role": leader_role_name,
            "leader_session_id": leader_session_id,
            "members": list(team.get("members") or []),
            "elapsed": elapsed,
        }

    failed = bool(result.get("error") or result.get("failed"))
    team["started"] = not str(result.get("content") or "").startswith(
        "Error: cannot resume sub-agent session"
    )
    team["updated_at"] = _utc_now()
    team["last_task"] = prompt[:500]
    team["last_status"] = "failed" if failed else "completed"
    save_team(root_session_id, team)
    out = dict(result)
    out.update(
        {
            "team_id": team["id"],
            "leader_role": leader_role_name,
            "leader_session_id": leader_session_id,
            "members": list(team.get("members") or []),
            "elapsed": time.monotonic() - started_at,
            "failed": failed or bool(out.get("failed")),
        }
    )
    return out


def record_team_member(
    *,
    parent_session_id: str,
    team_id: str,
    role: str,
    prompt: str,
    session_id: str,
    content: str,
    failed: bool,
) -> None:
    """Record one leader-spawned member run on the parent session's team."""
    if not parent_session_id or not team_id:
        return
    team = load_team(parent_session_id)
    if team is None or team.get("id") != team_id:
        return
    members = list(team.get("members") or [])
    now = _utc_now()
    entry = {
        "session_id": session_id or "",
        "role": role or "member",
        "prompt": prompt[:300],
        "status": "failed" if failed else "completed",
        "result": content[:400],
        "updated_at": now,
    }
    replaced = False
    if session_id:
        for idx, member in enumerate(members):
            if member.get("session_id") == session_id:
                entry["created_at"] = member.get("created_at") or now
                members[idx] = entry
                replaced = True
                break
    if not replaced:
        entry["created_at"] = now
        members.append(entry)
    team["members"] = members
    team["updated_at"] = now
    save_team(parent_session_id, team)


def record_team_member_attempt(
    *,
    role: str,
    prompt: str,
    content: str,
    failed: bool = True,
    session_id: str = "",
) -> None:
    """Record a pre-spawn member attempt made by the active Team Leader.

    The ``agent`` tool can fail before a member session exists (unknown
    role name, launch failure) -- exactly the runs that used to vanish from
    the Team history entirely and made the member count stick at 0 even
    though the leader was delegating.  The active loop must be the Team
    Leader; any other caller is a silent no-op.
    """
    loop = _active_loop()
    if loop is None:
        return
    metadata = getattr(getattr(loop, "session", None), "metadata", None) or {}
    team_id = str(metadata.get("team_id") or "")
    if not (metadata.get("team_leader") and team_id):
        return
    record_team_member(
        parent_session_id=str(metadata.get("parent_session_id") or ""),
        team_id=team_id,
        role=role or "member",
        prompt=prompt,
        session_id=session_id,
        content=content,
        failed=failed,
    )



def _task_team(parent_session_id: str) -> tuple[str, dict[str, Any] | None]:
    key = str(parent_session_id or "").strip()
    if not key:
        return "", None
    return key, load_team(key)




def list_team_tasks(parent_session_id: str) -> list[dict[str, Any]]:
    """Return the shared task board of this session's Team."""
    _, team = _task_team(parent_session_id)
    return list((team or {}).get("tasks") or [])


def add_team_task(
    parent_session_id: str,
    subject: str,
    *,
    description: str = "",
    assignee: str = "",
    created_by: str = "",
    blocked_by: list[str] | None = None,
) -> dict[str, Any]:
    """Create one task on the Team's shared board with optional blockers."""
    key, team = _task_team(parent_session_id)
    if team is None:
        raise ValueError("team does not exist for this session")
    subject_text = str(subject or "").strip()
    if not subject_text:
        raise ValueError("subject is required")
    tasks = list(team.get("tasks") or [])
    known = {str(task.get("id")) for task in tasks}
    blockers = [str(item) for item in (blocked_by or []) if str(item)]
    unknown = [item for item in blockers if item not in known]
    if unknown:
        raise ValueError(f"unknown blocker task id(s): {', '.join(unknown)}")
    now = _utc_now()
    task = {
        "id": f"task_{uuid.uuid4().hex[:10]}",
        "subject": subject_text,
        "description": str(description or "").strip(),
        "status": "blocked" if blockers else "pending",
        "assignee": str(assignee or "").strip(),
        "created_by": str(created_by or "").strip(),
        "blocked_by": blockers,
        "result": "",
        "created_at": now,
        "updated_at": now,
    }
    tasks.append(task)
    team["tasks"] = tasks
    team["updated_at"] = now
    save_team(key, team)
    return task


def claim_team_task(parent_session_id: str, task_id: str, assignee: str) -> dict[str, Any]:
    """Claim a ready task for *assignee*; blocked/done tasks are refused."""
    key, team = _task_team(parent_session_id)
    if team is None:
        raise ValueError("team does not exist for this session")
    tasks = list(team.get("tasks") or [])
    who = str(assignee or "").strip()
    if not who:
        raise ValueError("assignee is required")
    for task in tasks:
        if str(task.get("id")) != str(task_id):
            continue
        if task.get("status") in ("completed", "cancelled", "failed"):
            raise ValueError(f"task {task_id} is already {task.get('status')}")
        if task.get("status") == "blocked":
            raise ValueError(f"task {task_id} is blocked by {', '.join(task.get('blocked_by') or [])}")
        owner = str(task.get("assignee") or "")
        if owner and owner != who and task.get("status") == "in_progress":
            raise ValueError(f"task {task_id} is already claimed by {owner}")
        task["assignee"] = who
        task["status"] = "in_progress"
        task["updated_at"] = _utc_now()
        team["tasks"] = tasks
        team["updated_at"] = task["updated_at"]
        save_team(key, team)
        return task
    raise ValueError(f"unknown task id: {task_id}")


def update_team_task(
    parent_session_id: str,
    task_id: str,
    *,
    status: str = "",
    result: str = "",
    assignee: str = "",
) -> dict[str, Any]:
    """Update status/result/assignee and unblock tasks whose blockers finished."""
    key, team = _task_team(parent_session_id)
    if team is None:
        raise ValueError("team does not exist for this session")
    allowed = {"pending", "in_progress", "blocked", "completed", "failed", "cancelled"}
    tasks = list(team.get("tasks") or [])
    target: dict[str, Any] | None = None
    now = _utc_now()
    for task in tasks:
        if str(task.get("id")) == str(task_id):
            target = task
            break
    if target is None:
        raise ValueError(f"unknown task id: {task_id}")
    if status:
        if status not in allowed:
            raise ValueError(f"invalid task status: {status}")
        target["status"] = status
    if result:
        target["result"] = str(result)[:2000]
    if assignee:
        target["assignee"] = str(assignee).strip()
    target["updated_at"] = now
    done = {str(task.get("id")) for task in tasks if task.get("status") == "completed"}
    for task in tasks:
        if task.get("status") == "blocked" and all(str(b) in done for b in (task.get("blocked_by") or [])):
            task["status"] = "pending"
            task["updated_at"] = now
    team["tasks"] = tasks
    team["updated_at"] = now
    save_team(key, team)
    return target

__all__ = [
    "add_team_listener",
    "delete_team",
    "ensure_team",
    "list_teams",
    "load_team",
    "record_team_member",
    "add_team_task",
    "claim_team_task",
    "list_team_tasks",
    "record_team_member_attempt",
    "run_team_task",
    "update_team_task",
    "save_team",
    "team_path",
]
