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


"""Tool factories for the peer dialogue channel.

Split out of :mod:`encre.swarm.dialogue` (which re-exports every name here):
the tool schemas and closures bound to one roster entry + domain.  Sender
identity is closure-bound here; it is never taken from tool arguments.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from encre.logging_config import get_logger
from encre.swarm.dialogue_consts import MESSAGE_KINDS

if TYPE_CHECKING:
    from encre.swarm.dialogue import PeerDialogueDomain, RosterEntry

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Tool factories (identity is closure-bound; never taken from arguments)
# ---------------------------------------------------------------------------

PEER_TOOL_NAMES: frozenset = frozenset({
    "send_peer_message", "send_to_group", "create_group",
    "leave_group", "mute_peer", "list_peers",
})

ORCHESTRATOR_TOOL_NAMES: frozenset = frozenset({
    "terminate_sub_agent", "forbid_peer_communication",
    "dissolve_group", "suspend_peer_channel", "list_team_status",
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
        for a in domain.roster_status():
            if a["agent_id"] == me_id:
                continue
            lines.append(f'- {a["name"]} ({a["agent_id"]}) -- {a["status"]}; task: {a["task"] or "?"}')
        groups = domain.group_status()
        if groups:
            glines = "; ".join(f"{g} -> {len(m)} members" for g, m in groups.items())
            lines.append(f"Groups: {glines}")
        if not lines:
            return "No other agents in this session."
        return "Current session teammates:\n" + "\n".join(lines)

    return [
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
    }.get(status, status.replace("_", " ").capitalize())
    suffix = f" (seq {seq})" if seq else ""
    extra = f". {detail}" if detail else ""
    return f"{base}{suffix}{extra}"


def build_orchestrator_tools(domain: PeerDialogueDomain) -> list:
    """Moderation tools for the MAIN agent.  They hold no message-reading and
    no message-sending capability -- moderation only touches lifecycles and
    channel policy, and the notices it triggers are host-templated facts."""

    async def _terminate(target: str, **_: Any) -> str:
        receipt = domain.terminate_agent(target)
        if receipt.get("status") == "terminated":
            return (
                f"Terminated '{receipt.get('name')}' ({receipt.get('agent_id')}). "
                f"{receipt.get('peers_notified', 0)} surviving peers were notified."
            )
        return receipt_text(receipt)

    async def _forbid(agent_a: str, agent_b: str, **_: Any) -> str:
        return receipt_text(domain.forbid_pair(agent_a, agent_b))

    async def _dissolve(group: str, **_: Any) -> str:
        return receipt_text(domain.dissolve_group(group))

    async def _suspend(**_: Any) -> str:
        return receipt_text(domain.suspend_channel())

    async def _status(**_: Any) -> str:
        snap = domain.status_snapshot()
        roster = "\n".join(
            f'- {a["name"]} ({a["agent_id"]}) -- {a["status"]}; sent {a["sent"]}, received {a["received"]}'
            for a in snap["roster"]
        ) or "(no sub-agents registered)"
        groups = "; ".join(f"{g}: {sorted(m)}" for g, m in snap["groups"].items()) or "(none)"
        return (
            f"Team status:\n{roster}\nGroups: {groups}\n"
            f"Channel suspended: {snap['channel_suspended']}\n"
            f"Forbidden pairs: {snap['forbidden_pairs'] or '(none)'}"
        )

    return [
        _build(
            "terminate_sub_agent",
            "Immediately terminate one of your sub-agents. No reason is "
            "required. The terminated agent's surviving peers are notified "
            "of the fact. This is a moderation action, not a message.",
            {"type": "object", "properties": {"target": {"type": "string", "description": "Agent id or display name."}}, "required": ["target"]},
            _terminate,
            category="orchestrator",
            destructive=True,
        ),
        _build(
            "forbid_peer_communication",
            "Forbid all communication between two sub-agents (both directions) for the rest of this session.",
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
            "Dissolve a peer group channel; remaining members are notified.",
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
            "Read-only view of your sub-agent team: roster, liveness, traffic counts, groups, prohibitions.",
            {"type": "object", "properties": {}},
            _status,
            category="orchestrator",
            readonly=True,
        ),
    ]


def ensure_orchestrator_tools(registry: Any, domain: PeerDialogueDomain) -> list:
    """Idempotently register the moderation tools on the MAIN agent's registry."""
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
