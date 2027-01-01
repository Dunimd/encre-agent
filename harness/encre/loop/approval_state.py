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

"""Pure permission-decision validation and approval RunState builders.

Kept outside ``loop/control.py`` so the state transition behind HITL approval
suspension can be unit-tested without constructing an ``EncreLoop``.  The
control mixin gathers live-loop state and passes plain values here.
"""

import time
import uuid
from collections.abc import Callable
from typing import Any

from encre.session.run_state import RunState

__all__ = ["build_approval_run_state", "resolve_permission_decision"]


def resolve_permission_decision(
    decision: bool | None,
    remember: bool,
    approve: bool | None,
) -> tuple[bool, bool]:
    """Validate the public ``resolve_permission`` arguments.

    Returns ``(decision, remember)`` after rejecting missing or non-boolean
    values, matching the loop's canonical resolver contract.
    """
    if decision is None and approve is None:
        raise TypeError("resolve_permission requires a decision (or approve=)")
    effective = approve if decision is None else decision
    if not isinstance(effective, bool) or not isinstance(remember, bool):
        raise TypeError("resolve_permission requires boolean decision and remember values")
    return effective, remember


def _new_hitl_id() -> str:
    return f"hitl_{uuid.uuid4().hex[:12]}"


def build_approval_run_state(
    *,
    run_id_prefix: str,
    session_id: str,
    active_branch_id: str,
    session_messages: list[dict[str, Any]],
    tool_name: str,
    args: dict[str, Any],
    tool_call_id: str,
    reason: str,
    batch: list[dict[str, Any]] | None,
    mode: str,
    budget_state: dict[str, Any],
    permission_mode: str,
    workspace: str,
    now_ms: int | None = None,
    new_id: Callable[[], str] | None = None,
) -> RunState:
    """Construct a JSON-safe ``RunState`` for a suspended approval.

    Pure relative to the caller: deduplicates completed tool results already
    present in *session_messages*, orders the current approval first, folds
    already-finished batch entries into ``completed_tool_results``, and keeps
    unresolved entries in ``pending_tool_calls``.
    """
    id_factory = new_id or _new_hitl_id
    done_ids = {
        str(m.get("tool_call_id"))
        for m in session_messages
        if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id")
    }
    completed: list[dict[str, Any]] = []
    seen_completed: set[str] = set()
    for m in session_messages:
        if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id"):
            tid = str(m["tool_call_id"])
            if tid not in seen_completed:
                seen_completed.add(tid)
                completed.append({
                    "tool_call_id": tid,
                    "name": str(m.get("name") or ""),
                    "content": str(m.get("content") or "")[:8000],
                    "is_error": bool(m.get("is_error", False)),
                })

    pending: list[dict[str, Any]] = []
    seen_pending: set[str] = set()
    cur_id = str(tool_call_id or id_factory())
    ordered_items: list[dict[str, Any]] = [
        it for it in (batch or []) if isinstance(it, dict)
    ]
    if not any(str(it.get("id") or "") == cur_id for it in ordered_items):
        ordered_items.insert(0, {"id": cur_id, "name": tool_name, "args": dict(args)})
    ordered_items.sort(key=lambda it: 0 if str(it.get("id") or "") == cur_id else 1)
    for item in ordered_items:
        iid = str(item.get("id") or "") or id_factory()
        if iid in seen_pending:
            continue
        if iid in done_ids or isinstance(item.get("result"), str):
            res_text = item.get("result")
            if (
                isinstance(res_text, str)
                and iid not in seen_completed
                and iid not in done_ids
            ):
                seen_completed.add(iid)
                completed.append({
                    "tool_call_id": iid,
                    "name": str(item.get("name") or ""),
                    "content": res_text[:8000],
                    "is_error": bool(item.get("is_error", False)),
                })
            continue
        seen_pending.add(iid)
        item_reason = reason if iid == cur_id else str(item.get("reason") or reason)
        pending.append({
            "id": iid,
            "name": str(item.get("name") or tool_name),
            "args": (
                dict(item.get("args") or {})
                if isinstance(item.get("args"), dict)
                else {}
            ),
            "reason": item_reason,
            "policy_decision": {"behavior": "ask", "reason": item_reason},
        })

    timestamp_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    return RunState(
        run_id=f"{run_id_prefix}:{timestamp_ms}",
        session_id=session_id,
        active_branch_id=active_branch_id,
        status="waiting_permission",
        pending_tool_calls=pending,
        completed_tool_results=completed,
        messages_snapshot=session_messages,
        mode=mode,
        budget_state=budget_state,
        permission_mode=permission_mode,
        workspace=workspace,
    )
