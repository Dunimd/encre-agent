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

__doc__ = """Team snapshot query handlers.

The Team roster in the right-hand Sub-agents tab is owned by the Team runtime,
not by the tool-call transcript: member transcripts only arrive once the whole
Team call finishes, while the persisted Team record already carries the leader
and each completed member. ``get_team`` is a pure read of that single record so
the renderer can show live membership without inspecting session storage or
inventing a second data source.
"""

from typing import Any

from encre_agent.server.protocol import ClientGetAgentTasks, ClientGetTeam


class TeamHandlers:
    """Team-domain mixin: snapshot query plus change pushes."""

    def _ensure_team_listener(self) -> None:
        """Bind the Team runtime's change callback once per handler instance."""
        if getattr(self, "_team_listener_bound", False):
            return
        try:
            from encre.team.runtime import add_team_listener

            add_team_listener(self._on_team_changed)
            self._team_listener_bound = True
        except Exception:
            self._team_listener_bound = False

    def _on_team_changed(self, session_id: str, team: dict[str, Any] | None) -> None:
        """Fan a changed Team record out to every connected client."""
        try:
            self._fanout(
                "team_state",
                on_error=self._drop_connection,
                session_id=session_id,
                team=team,
            )
        except Exception:
            pass

    async def _h_get_agent_tasks(self, ws: Any, msg: ClientGetAgentTasks) -> None:
        """Push the cross-session agent task-center snapshot to one client."""
        rows: list[dict[str, Any]] = []
        teams: list[tuple[str, dict[str, Any]]] = []
        try:
            sessions = list(self._manager.list_sessions())
            sessions.extend(self._manager.query_index())
            rows = sessions
        except Exception:
            rows = []
        try:
            from encre.team.runtime import list_teams

            teams = list_teams()
        except Exception:
            teams = []
        snapshot = build_agent_tasks(rows, teams)
        await self._send(ws, "agent_tasks", **snapshot)

    async def _h_get_team(self, ws: Any, msg: ClientGetTeam) -> None:
        """Reply with the asked session's persisted Team record (or ``None``)."""
        self._ensure_team_listener()
        sid = msg.session_id or self._current_session_id or ""
        team: dict[str, Any] | None = None
        if sid:
            try:
                from encre.team.runtime import load_team

                team = load_team(sid)
            except Exception:
                team = None
        await self._send(ws, "team_state", session_id=sid, team=team)

def build_agent_tasks(
    sessions: list[dict[str, Any]],
    teams: list[tuple[str, dict[str, Any]]],
) -> dict[str, Any]:
    """Project runtime sessions and Team records into the task-center payload.

    Sub-agent sessions are the live execution units; Team records contribute
    the shared task board plus persisted members/leader that may no longer be
    resident. Both inputs come from their existing canonical stores, so the
    task center keeps no registry of its own.
    """
    agents: dict[str, dict[str, Any]] = {}
    for row in sessions:
        if not isinstance(row, dict):
            continue
        meta = row.get("metadata") or {}
        if not isinstance(meta, dict):
            meta = {}
        sid = str(row.get("session_id") or "")
        is_sub = (
            str(meta.get("channel") or "") == "sub_agent"
            or bool(meta.get("parent_session_id"))
            or bool(meta.get("team_member"))
        )
        if not sid or not is_sub:
            continue
        state = str(row.get("state") or "idle")
        agents[sid] = {
            "session_id": sid,
            "name": str(
                meta.get("name")
                or meta.get("subagent_name")
                or meta.get("role")
                or row.get("name")
                or sid
            ),
            "role": str(meta.get("role") or meta.get("subagent_name") or ""),
            "status": state,
            "parent_session_id": str(
                meta.get("team_parent_session_id") or meta.get("parent_session_id") or ""
            ),
            "team_id": str(meta.get("team_id") or ""),
            "workspace": str(meta.get("workspace") or meta.get("workspace_path") or ""),
            "kind": "member" if meta.get("team_member") else "subagent",
        }

    tasks: list[dict[str, Any]] = []
    for parent_sid, team in teams:
        if not isinstance(team, dict):
            continue
        team_id = str(team.get("id") or "")
        workspace = str(team.get("workspace") or "")
        for task in team.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            item = dict(task)
            item["team_id"] = team_id
            item["parent_session_id"] = str(parent_sid)
            item["workspace"] = workspace
            tasks.append(item)

        leader_sid = str(team.get("leader_session_id") or "")
        if leader_sid and leader_sid not in agents:
            agents[leader_sid] = {
                "session_id": leader_sid,
                "name": str(team.get("leader_role") or "leader"),
                "role": str(team.get("leader_role") or "leader"),
                "status": "active" if team.get("started") else "idle",
                "parent_session_id": str(parent_sid),
                "team_id": team_id,
                "workspace": workspace,
                "kind": "leader",
            }
        for member in team.get("members") or []:
            if not isinstance(member, dict):
                continue
            sid = str(member.get("session_id") or "")
            if not sid or sid in agents:
                continue
            role = str(member.get("role") or "member")
            agents[sid] = {
                "session_id": sid,
                "name": role,
                "role": role,
                "status": str(member.get("status") or "completed"),
                "parent_session_id": str(parent_sid),
                "team_id": team_id,
                "workspace": workspace,
                "kind": "member",
                "updated_at": str(member.get("updated_at") or ""),
            }

    agent_list = list(agents.values())
    priority = {"running": 0, "awaiting_approval": 1, "permission": 1, "active": 2}
    agent_list.sort(key=lambda a: (priority.get(str(a.get("status") or ""), 3), a.get("name") or ""))
    tasks.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return {"agents": agent_list, "tasks": tasks}
