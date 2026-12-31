#!/usr/bin/env python3

# Copyright (c) 2025-2026 Wenze Wei. All Rights Reserved.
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

__doc__ = """Tool factories for the peer dialogue channel.

Split out of :mod:`encre.delegation.dialogue` (which re-exports every name here):
the tool schemas and closures bound to one roster entry + domain.  Sender
identity is closure-bound here; it is never taken from tool arguments.
"""


import json
from typing import TYPE_CHECKING, Any

from encre.logging_config import get_logger
from encre.delegation.dialogue_consts import MESSAGE_KINDS, ORCHESTRATOR_ID, SESSION_MESSAGE_KINDS

if TYPE_CHECKING:
    from encre.delegation.dialogue import PeerDialogueDomain, RosterEntry

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Tool factories (identity is closure-bound; never taken from arguments)
# ---------------------------------------------------------------------------

#: Shared collaboration tools registered for every role (peer, team leader,
#: orchestrator): Team task board + cross-session messaging.
SHARED_COLLAB_TOOL_NAMES: frozenset = frozenset({
    "list_team_tasks", "create_team_task", "claim_team_task",
    "update_team_task",
    "send_session_message", "list_session_messages", "list_session_targets",
})

#: Role-exclusive peer tools (build_peer_tools = shared + these).
PEER_TOOL_NAMES: frozenset = frozenset({
    "send_peer_message", "send_to_group", "create_group",
    "leave_group", "mute_peer", "list_peers",
})

#: Role-exclusive root/orchestrator tools (build_orchestrator_tools = shared + these).
ORCHESTRATOR_TOOL_NAMES: frozenset = frozenset({
    "terminate_sub_agent", "forbid_peer_communication",
    "dissolve_group", "suspend_peer_channel", "list_team_status",
    "message_team_leader", "read_team_traffic",
})

#: Leader-scoped moderation (build_team_leader_tools = shared + these).
#: Registered on the team leader's registry; stripped from every other
#: child loop (members must not govern members).
TEAM_LEADER_TOOL_NAMES: frozenset = frozenset({
    "terminate_team_member", "forbid_team_communication", "dissolve_team_group",
})


def _build(name, description, schema, execute, *, category, readonly=False, destructive=False):
    from encre.tools.base import build_tool

    return build_tool(
        name=name,
        description=description,
        input_schema=schema,
        execute=execute,
        category=category,
        is_readonly=readonly,
        is_destructive=destructive,
    )


def _team_parent_session() -> tuple[str, str]:
    """Resolve the root session that owns the active loop's Team record."""
    from encre.tools.runtime import resolve_loop

    loop = resolve_loop()
    if loop is None:
        return "", ""
    session = getattr(loop, "session", None)
    md = getattr(session, "metadata", None) or {}
    team_id = str(md.get("team_id") or "")
    if md.get("team_leader"):
        parent = str(md.get("parent_session_id") or "")
    else:
        parent = str(md.get("team_parent_session_id") or "")
        if not parent:
            parent = str(md.get("parent_session_id") or "") if team_id else ""
    return parent or str(getattr(session, "id", "") or ""), team_id


def _resolve_task_context() -> tuple[str, str]:
    parent, team_id = _team_parent_session()
    if not parent:
        raise ValueError("no active session for the Team task board")
    from encre.team.runtime import load_team

    team = load_team(parent)
    if team is None:
        raise ValueError("this session has no Team")
    if team_id and str(team.get("id") or "") != team_id:
        raise ValueError("active Team does not match this session")
    return parent, team_id


def _build_shared_collab_tools() -> list:
    """Shared collaboration tools: Team task board + cross-session messaging.

    Identity for both surfaces is resolved from the active loop session; tool
    arguments never carry the sender. Tasks and cross-session messages live
    under the owning session directory.
    """

    async def _list(**_: Any) -> str:
        try:
            parent, _ = _resolve_task_context()
            from encre.team.runtime import list_team_tasks

            return json.dumps({"tasks": list_team_tasks(parent)}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    async def _create(subject: str, description: str = "", assignee: str = "", blocked_by: list | None = None, **_: Any) -> str:
        try:
            parent, _ = _resolve_task_context()
            from encre.team.runtime import add_team_task

            task = add_team_task(
                parent,
                subject,
                description=description,
                assignee=assignee,
                created_by="agent",
                blocked_by=list(blocked_by or []),
            )
            return json.dumps({"task": task}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    async def _claim(task_id: str, assignee: str = "", **_: Any) -> str:
        try:
            parent, _ = _resolve_task_context()
            from encre.team.runtime import claim_team_task

            who = assignee or _current_agent_identity()
            task = claim_team_task(parent, task_id, who)
            return json.dumps({"task": task}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    async def _update(task_id: str, status: str = "", result: str = "", assignee: str = "", **_: Any) -> str:
        try:
            parent, _ = _resolve_task_context()
            from encre.team.runtime import update_team_task

            task = update_team_task(parent, task_id, status=status, result=result, assignee=assignee)
            return json.dumps({"task": task}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    task_tools = [
        _build(
            "list_team_tasks",
            "Read the shared Team task board: every task with status, assignee, blockers and result.",
            {"type": "object", "properties": {}},
            _list,
            category="team_taskboard",
            readonly=True,
        ),
        _build(
            "create_team_task",
            "Create a task on the shared Team task board. blocked_by takes task ids that must complete first.",
            {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "description": {"type": "string"},
                    "assignee": {"type": "string"},
                    "blocked_by": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["subject"],
            },
            _create,
            category="team_taskboard",
        ),
        _build(
            "claim_team_task",
            "Claim a ready task on the shared Team task board for yourself (or an explicit assignee).",
            {
                "type": "object",
                "properties": {"task_id": {"type": "string"}, "assignee": {"type": "string"}},
                "required": ["task_id"],
            },
            _claim,
            category="team_taskboard",
        ),
        _build(
            "update_team_task",
            "Update a Team task's status (pending/in_progress/completed/failed/cancelled), result or assignee; completing a task unblocks dependents.",
            {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "status": {"type": "string", "enum": ["pending", "in_progress", "blocked", "completed", "failed", "cancelled"]},
                    "result": {"type": "string"},
                    "assignee": {"type": "string"},
                },
                "required": ["task_id"],
            },
            _update,
            category="team_taskboard",
        ),
    ]

    async def _send_session(
        to_session_id: str,
        content: str,
        kind: str = "message",
        **_: Any,
    ) -> str:
        try:
            current = _current_session_id()
            if not current:
                raise ValueError("no active session for cross-session messaging")
            from encre.delegation.dialogue import send_session_message

            message = send_session_message(
                current, to_session_id, content, kind=kind
            )
            return json.dumps({"message": message}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    async def _list_session_messages(
        unread_only: bool = False,
        limit: int = 50,
        **_: Any,
    ) -> str:
        try:
            current = _current_session_id()
            if not current:
                raise ValueError("no active session for cross-session messaging")
            from encre.delegation.dialogue import list_session_messages

            messages = list_session_messages(
                current, unread_only=bool(unread_only), limit=int(limit or 50)
            )
            return json.dumps({"messages": messages}, ensure_ascii=False)
        except Exception as exc:
            return f"Error: {exc}"

    async def _list_session_targets(**_: Any) -> str:
        try:
            current = _current_session_id()
            from encre.delegation.dialogue import list_session_targets

            return json.dumps(
                {"sessions": list_session_targets(current)}, ensure_ascii=False
            )
        except Exception as exc:
            return f"Error: {exc}"

    session_tools = [
        _build(
            "send_session_message",
            "Send a host-verified message to another Encre session. The message is persisted in the target session's inbox and injected into that session's next model call as quoted cross-session input. Use list_session_targets first.",
            {
                "type": "object",
                "properties": {
                    "to_session_id": {"type": "string", "description": "Target session id."},
                    "kind": {
                        "type": "string",
                        "enum": list(SESSION_MESSAGE_KINDS),
                        "description": "Message purpose.",
                    },
                    "content": {"type": "string", "description": "Message body."},
                },
                "required": ["to_session_id", "content"],
            },
            _send_session,
            category="session_messaging",
        ),
        _build(
            "list_session_messages",
            "Read messages delivered to this session by other sessions. Unread messages are also auto-injected before model calls and marked read.",
            {
                "type": "object",
                "properties": {
                    "unread_only": {"type": "boolean", "description": "Return only unread messages."},
                    "limit": {"type": "integer", "description": "Max newest messages (default 50)."},
                },
            },
            _list_session_messages,
            category="session_messaging",
            readonly=True,
        ),
        _build(
            "list_session_targets",
            "List other persisted Encre sessions that can receive cross-session messages.",
            {"type": "object", "properties": {}},
            _list_session_targets,
            category="session_messaging",
            readonly=True,
        ),
    ]
    return task_tools + session_tools


def _current_agent_identity() -> str:
    from encre.tools.runtime import resolve_loop

    loop = resolve_loop()
    md = getattr(getattr(loop, "session", None), "metadata", None) or {}
    return str(md.get("agent_name") or md.get("team_role") or md.get("role") or "member")


def _current_session_id() -> str:
    from encre.tools.runtime import resolve_loop

    loop = resolve_loop()
    session = getattr(loop, "session", None)
    return str(getattr(session, "id", "") or "")


def build_peer_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list:
    """Peer-facing tools; the sender identity is the closure-bound roster id.

    Args:
        entry: The sending agent's roster entry (identity source).
        domain: The (workspace, session) domain of this run.
    """
    me_id = entry.agent_id

    async def _send(to: str, kind: str = "question", content: str = "", **_: Any) -> str:
        receipt = domain.send_direct(me_id, to, kind, content)
        return receipt_text(receipt)

    async def _send_group(group: str, kind: str = "question", content: str = "", **_: Any) -> str:
        receipt = domain.send_group(me_id, group, kind, content)
        return receipt_text(receipt)

    async def _create_group(name: str, members: list = None, **_: Any) -> str:
        receipt = domain.create_group(me_id, name, list(members or []))
        return receipt_text(receipt)

    async def _leave_group(group: str, **_: Any) -> str:
        receipt = domain.leave_group(me_id, group)
        return receipt_text(receipt)

    async def _mute(target: str, **_: Any) -> str:
        receipt = domain.mute_peer(me_id, target)
        return receipt_text(receipt)

    async def _list_peers(**_: Any) -> str:
        lines: list = []
        for a in domain.visible_roster_status(entry):
            if a["agent_id"] == me_id:
                continue
            team_tag = " [team]" if a["team_id"] else ""
            lines.append(
                f'- {a["name"]} ({a["agent_id"]}){team_tag} -- {a["status"]}; task: {a["task"] or "?"}'
            )
        visible = entry.visible_agent_ids(domain.roster_map())
        groups = {
            g: sorted(m)
            for g, m in domain.group_status().items()
            if bool(domain.group_team_map().get(g, "")) == bool(entry.team_id)
            and (not entry.team_id or domain.group_team_map().get(g, "") == entry.team_id)
            and (entry.agent_id in m or not entry.team_id)
        }
        if groups:
            glines = "; ".join(f"{g} -> {len(m)} members" for g, m in groups.items())
            lines.append(f"Groups: {glines}")
        if entry.team_id and entry.is_team_leader and ORCHESTRATOR_ID in visible:
            lines.append(
                'You may message the session orchestrator with send_peer_message(to="Orchestrator").'
            )
        if not lines:
            return "No other agents in your roster."
        return "Current session teammates:\n" + "\n".join(lines)

    return _build_shared_collab_tools() + [
        _build(
            "send_peer_message",
            "Send a message to another sub-agent in THIS session. Delivery is "
            "host-mediated and audited; the receiver may refuse your request. "
            "Use list_peers to find teammates.",
            {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Target agent id or display name."},
                    "kind": {"type": "string", "enum": list(MESSAGE_KINDS), "description": "Message purpose."},
                    "content": {"type": "string", "description": "Message body (delivered as quoted data; stay on the shared task)."},
                },
                "required": ["to", "kind", "content"],
            },
            _send,
            category="peer_dialogue",
        ),
        _build(
            "send_to_group",
            "Send a message to a named group of sub-agents in THIS session.",
            {
                "type": "object",
                "properties": {
                    "group": {"type": "string", "description": "Group name (see create_group / list_peers)."},
                    "kind": {"type": "string", "enum": list(MESSAGE_KINDS)},
                    "content": {"type": "string"},
                },
                "required": ["group", "kind", "content"],
            },
            _send_group,
            category="peer_dialogue",
        ),
        _build(
            "create_group",
            "Create a named group channel among sub-agents of THIS session for multi-way collaboration.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Short group name."},
                    "members": {"type": "array", "items": {"type": "string"}, "description": "Agent ids or display names."},
                },
                "required": ["name", "members"],
            },
            _create_group,
            category="peer_dialogue",
        ),
        _build(
            "leave_group",
            "Leave a group channel.",
            {"type": "object", "properties": {"group": {"type": "string"}}, "required": ["group"]},
            _leave_group,
            category="peer_dialogue",
        ),
        _build(
            "mute_peer",
            "Refuse further input from one agent or group. Their messages keep "
            "being archived and audited but are no longer injected into your "
            "context. Irreversible for this session.",
            {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]},
            _mute,
            category="peer_dialogue",
        ),
        _build(
            "list_peers",
            "List the other sub-agents currently running in this session.",
            {"type": "object", "properties": {}},
            _list_peers,
            category="peer_dialogue",
            readonly=True,
        ),
    ]


def receipt_text(receipt: dict) -> str:
    status = str(receipt.get("status", "error"))
    detail = str(receipt.get("detail", "") or "")
    seq = receipt.get("seq")
    base = {
        "delivered": "Delivered",
        "created": "Created",
        "left": "Left group",
        "muted": "Muted",
        "terminated": "Terminated",
        "forbidden": "Communication forbidden",
        "suspended": "Channel suspended",
        "dissolved": "Group dissolved",
        "governed_by_leader": "Governed by the Team Leader",
        "no_team_leader": "No active Team Leader",
    }.get(status, status.replace("_", " ").capitalize())
    suffix = f" (seq {seq})" if seq else ""
    extra = f". {detail}" if detail else ""
    return f"{base}{suffix}{extra}"


def build_orchestrator_tools(domain: PeerDialogueDomain) -> list:
    """Moderation + observation tools for the MAIN agent.

    Jurisdiction (mandatory, 2026-12-29): the orchestrator READS everything
    (roster, traffic ledger) and governs team LEADERS and non-team agents;
    team members are refused with ``governed_by_leader`` -- the leader is
    the members' only governor.  The orchestrator also owns the downward
    half of the leader channel (``message_team_leader``); the upward half
    is the leader's ordinary ``send_peer_message(to="Orchestrator")``.
    Notices triggered here are host-templated facts, never free text.
    """

    async def _terminate(target: str, **_: Any) -> str:
        receipt = domain.terminate_agent(target, caller="orchestrator")
        if receipt.get("status") == "terminated":
            return (
                f"Terminated '{receipt.get('name')}' ({receipt.get('agent_id')}). "
                f"{receipt.get('peers_notified', 0)} surviving peers were notified."
            )
        return receipt_text(receipt)

    async def _forbid(agent_a: str, agent_b: str, **_: Any) -> str:
        return receipt_text(
            domain.forbid_pair(agent_a, agent_b, caller="orchestrator")
        )

    async def _dissolve(group: str, **_: Any) -> str:
        return receipt_text(domain.dissolve_group(group, caller="orchestrator"))

    async def _suspend(**_: Any) -> str:
        return receipt_text(domain.suspend_channel())

    async def _status(**_: Any) -> str:
        snap = domain.status_snapshot()
        roster = "\n".join(
            f'- {a["name"]} ({a["agent_id"]}) -- {a["status"]}; team={a["team_id"] or "-"}'
            f'{" [leader]" if a["team_leader"] else ""}; sent {a["sent"]}, received {a["received"]}'
            for a in snap["roster"]
        ) or "(no sub-agents registered)"
        groups = "; ".join(f"{g}: {sorted(m)}" for g, m in snap["groups"].items()) or "(none)"
        return (
            f"Team status:\n{roster}\nGroups: {groups}\n"
            f"Channel suspended: {snap['channel_suspended']}\n"
            f"Forbidden pairs: {snap['forbidden_pairs'] or '(none)'}\n"
            "(Members are governed by their Team Leader; use read_team_traffic "
            "for the full message audit.)"
        )

    async def _message_leader(kind: str = "question", content: str = "", **_: Any) -> str:
        return receipt_text(domain.send_from_orchestrator(kind, content))

    async def _traffic(limit: int = 50, **_: Any) -> str:
        entries = domain.ledger_snapshot(limit=int(limit or 50))
        if not entries:
            return "No peer traffic recorded in this session yet."
        lines: list = []
        for e in entries:
            flag = " [FLAGGED]" if e.get("flagged") else ""
            seq = f" #{e['seq']}" if e.get("seq") else ""
            lines.append(
                f'- [{e.get("event", "?")}{seq}] {e.get("from", "?")} -> '
                f'{e.get("to") or e.get("group", "?")} '
                f'({e.get("kind", "")}{"; " + str(e.get("chars")) + " chars" if e.get("chars") else ""}){flag}'
            )
        return (
            "Peer traffic audit (most recent last; team closure applies to "
            "delivery, the orchestrator sees every record):\n" + "\n".join(lines)
        )

    return _build_shared_collab_tools() + [
        _build(
            "terminate_sub_agent",
            "Immediately terminate one of your sub-agents. No reason is "
            "required. Works on non-team agents and Team Leaders; team "
            "MEMBERS are refused -- route member termination through their "
            "leader. Surviving observers are notified of the fact.",
            {"type": "object", "properties": {"target": {"type": "string", "description": "Agent id or display name."}}, "required": ["target"]},
            _terminate,
            category="orchestrator",
            destructive=True,
        ),
        _build(
            "forbid_peer_communication",
            "Forbid all communication between two NON-TEAM sub-agents (both "
            "directions) for the rest of this session. Pairs inside a team "
            "are governed by that team's leader and are refused here.",
            {
                "type": "object",
                "properties": {
                    "agent_a": {"type": "string"},
                    "agent_b": {"type": "string"},
                },
                "required": ["agent_a", "agent_b"],
            },
            _forbid,
            category="orchestrator",
        ),
        _build(
            "dissolve_group",
            "Dissolve a NON-TEAM peer group channel. Team-internal groups "
            "belong to the Team Leader and are refused here.",
            {"type": "object", "properties": {"group": {"type": "string"}}, "required": ["group"]},
            _dissolve,
            category="orchestrator",
            destructive=True,
        ),
        _build(
            "suspend_peer_channel",
            "Suspend ALL peer-to-peer communication in this session. No sub-agent may send peer messages afterwards.",
            {"type": "object", "properties": {}},
            _suspend,
            category="orchestrator",
            destructive=True,
        ),
        _build(
            "list_team_status",
            "Read-only view of your sub-agent team: roster (with team ids), "
            "liveness, traffic counts, groups, prohibitions.",
            {"type": "object", "properties": {}},
            _status,
            category="orchestrator",
            readonly=True,
        ),
        _build(
            "message_team_leader",
            "Send a message to this session's Team Leader through the "
            "verified orchestrator channel. The leader receives it as "
            "quoted data from 'Orchestrator' in its next model call. Use "
            "it for mid-task steering; the leader may refuse.",
            {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(MESSAGE_KINDS), "description": "Message purpose."},
                    "content": {"type": "string", "description": "Message body."},
                },
                "required": ["content"],
            },
            _message_leader,
            category="orchestrator",
        ),
        _build(
            "read_team_traffic",
            "Read-only audit of the peer channel: every delivery, block and "
            "termination record (sender, receiver, kind, size, flags). This "
            "is how you observe team internals without governing them.",
            {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Max recent records (default 50)."},
                },
            },
            _traffic,
            category="orchestrator",
            readonly=True,
        ),
    ]


def build_team_leader_tools(entry: RosterEntry, domain: PeerDialogueDomain) -> list:
    """Member-scoped moderation tools for the TEAM LEADER.

    Identity is closure-bound to the leader's roster entry; every domain
    call passes ``caller="team_leader"`` and the leader's team id, and the
    domain rejects anything outside that team.  Members never receive
    these tools (the child tool-copy loop strips TEAM_LEADER_TOOL_NAMES).
    """

    async def _terminate_member(target: str, **_: Any) -> str:
        receipt = domain.terminate_agent(
            target, caller="team_leader", caller_team_id=entry.team_id
        )
        if receipt.get("status") == "terminated":
            return (
                f"Terminated '{receipt.get('name')}' ({receipt.get('agent_id')}). "
                f"{receipt.get('peers_notified', 0)} surviving teammates were notified."
            )
        return receipt_text(receipt)

    async def _forbid(agent_a: str, agent_b: str, **_: Any) -> str:
        return receipt_text(
            domain.forbid_pair(
                agent_a, agent_b, caller="team_leader", caller_team_id=entry.team_id
            )
        )

    async def _dissolve(group: str, **_: Any) -> str:
        return receipt_text(
            domain.dissolve_group(group, caller="team_leader", caller_team_id=entry.team_id)
        )

    return _build_shared_collab_tools() + [
        _build(
            "terminate_team_member",
            "Immediately terminate one of YOUR team members. No reason is "
            "required; surviving teammates are notified of the fact. Only "
            "members of your own team can be targeted.",
            {"type": "object", "properties": {"target": {"type": "string", "description": "Member agent id or display name."}}, "required": ["target"]},
            _terminate_member,
            category="team_leader",
            destructive=True,
        ),
        _build(
            "forbid_team_communication",
            "Forbid communication between two members of YOUR team (both "
            "directions) for the rest of this session.",
            {
                "type": "object",
                "properties": {
                    "agent_a": {"type": "string"},
                    "agent_b": {"type": "string"},
                },
                "required": ["agent_a", "agent_b"],
            },
            _forbid,
            category="team_leader",
        ),
        _build(
            "dissolve_team_group",
            "Dissolve a group channel created inside YOUR team; remaining members are notified.",
            {"type": "object", "properties": {"group": {"type": "string"}}, "required": ["group"]},
            _dissolve,
            category="team_leader",
            destructive=True,
        ),
    ]


def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list:
    """Idempotently register the moderation tools on the MAIN agent's registry.

    Also (re-)registers the orchestrator's permanent roster entry so a Team
    Leader has a verified delivery target for upward messages.
    """
    try:
        domain.register_orchestrator()
    except Exception:
        logger.warning("orchestrator roster registration failed", exc_info=True)
    try:
        names = set(registry.list_tools().keys())
    except Exception:
        names = set()
    registered: list = []
    for tool in build_orchestrator_tools(domain):
        if tool.name in names:
            continue
        registry.register(tool)
        registered.append(tool)
    return registered
