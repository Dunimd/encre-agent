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

"""Product projection over the single durable delegation engine.

The task tool creates, lists, observes and stops agent delegations. It owns
no task registry and no execution path; durable records and ownership come
from :class:`encre.execution.kernel.ExecutionKernel`.
"""

import asyncio
import json
from typing import Any

from encre.contracts.delegation import DelegationRequest
from encre.execution import ExecutionStatus, get_execution_kernel
from encre.pluginapi.tools import build_tool
from encre.tools.runtime import get_session_id, resolve_loop

_TASK_SURFACE = "task"
_DELEGATION_KIND = "delegation:agent"

_STATUS_LABELS = {
    ExecutionStatus.QUEUED: "pending",
    ExecutionStatus.RUNNING: "running",
    ExecutionStatus.WAITING: "running",
    ExecutionStatus.COMPLETED: "completed",
    ExecutionStatus.FAILED: "failed",
    ExecutionStatus.QUARANTINED: "failed",
    ExecutionStatus.CANCELLED: "cancelled",
}


def _status(record: Any) -> str:
    return _STATUS_LABELS.get(record.status, "failed")


def _is_task_record(record: Any) -> bool:
    return (
        record.kind == _DELEGATION_KIND
        and record.payload.get("surface") == _TASK_SURFACE
    )


async def _task_create(**kwargs: Any) -> str:
    name = str(kwargs.get("name") or "").strip()
    prompt = str(kwargs.get("prompt") or "").strip()
    if not name or not prompt:
        return "Error: both 'name' and 'prompt' are required."

    loop = resolve_loop()
    delegation = getattr(loop, "delegation", None)
    if delegation is None:
        return "Error: no active agent loop is available for delegation."

    handle = delegation.spawn(
        DelegationRequest(
            prompt=prompt,
            name=name,
            session_id=get_session_id() or None,
            origin_metadata={
                "surface": _TASK_SURFACE,
                "description": str(kwargs.get("description") or ""),
                "parent_id": str(kwargs.get("parent_id") or ""),
            },
        )
    )
    return f"Task created: {handle.id}"


async def _task_list(**kwargs: Any) -> str:
    status = str(kwargs.get("status") or "").strip()
    records = [
        record
        for record in get_execution_kernel().list_records()
        if _is_task_record(record)
    ]
    if status:
        records = [record for record in records if _status(record) == status]
    if not records:
        return "No tasks found."

    icons = {
        "pending": "[ ]",
        "running": "[>]",
        "completed": "[x]",
        "failed": "[!]",
        "cancelled": "[-]",
    }
    lines = [
        f"{icons.get(_status(record), '[?]')} {record.execution_id}: "
        f"{record.payload.get('name', '')} ({_status(record)})"
        for record in records
    ]
    return "\n".join(lines)


async def _task_get(**kwargs: Any) -> str:
    task_id = str(kwargs.get("task_id") or "").strip()
    record = get_execution_kernel().get(task_id)
    if record is None or not _is_task_record(record):
        return f"Error: Task not found: {task_id}"

    lines = [
        f"ID: {record.execution_id}",
        f"Name: {record.payload.get('name', '')}",
        f"Status: {_status(record)}",
        f"Description: {record.payload.get('description', '')}",
    ]
    if record.payload.get("parent_id"):
        lines.append(f"Parent: {record.payload['parent_id']}")
    if record.result.get("content"):
        lines.append(f"Result: {str(record.result['content'])[:500]}")
    if record.error:
        lines.append(f"Error: {record.error}")
    return "\n".join(lines)


async def _task_output(**kwargs: Any) -> str:
    task_id = str(kwargs.get("task_id") or "").strip()
    if not task_id:
        return "Error: task_id is required."

    kernel = get_execution_kernel()
    record = kernel.get(task_id)
    if record is None or not _is_task_record(record):
        return f"Error: Task not found: {task_id}"

    if bool(kwargs.get("block", True)):
        deadline = asyncio.get_running_loop().time() + (
            int(kwargs.get("timeout", 30000)) / 1000.0
        )
        while record.status.active:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                break
            await asyncio.sleep(min(0.2, remaining))
            record = kernel.get(task_id)
            if record is None:
                return f"Error: Task '{task_id}' disappeared."

    payload = {
        "id": record.execution_id,
        "name": record.payload.get("name", ""),
        "status": _status(record),
        "result": str(record.result.get("content", ""))[:5000],
        "error": record.error[:2000],
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


async def _task_stop(**kwargs: Any) -> str:
    task_id = str(kwargs.get("task_id") or "").strip()
    if not task_id:
        return "Error: task_id is required."

    kernel = get_execution_kernel()
    record = kernel.get(task_id)
    if record is None or not _is_task_record(record):
        return f"Error: Task not found: {task_id}"
    if not record.status.active:
        return f"Task '{task_id}' already {_status(record)}."

    loop = resolve_loop()
    delegation = getattr(loop, "delegation", None)
    if delegation is not None:
        status = delegation.cancel_by_id(task_id)
    else:
        cancelled = kernel.cancel(task_id, reason="Stopped by user request")
        status = _status(cancelled) if cancelled is not None else "failed"
    return f"Task '{task_id}' {status}."


async def _task_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action") or "").strip()
    dispatch = {
        "create": _task_create,
        "list": _task_list,
        "get": _task_get,
        "output": _task_output,
        "stop": _task_stop,
    }
    if not action:
        return f"Error: 'action' is required. Valid actions: {', '.join(dispatch)}."
    handler = dispatch.get(action)
    if handler is None:
        return f"Error: unknown action '{action}'. Valid actions: {', '.join(dispatch)}."
    return await handler(**kwargs)


task_tool = build_tool(
    name="task",
    description=(
        "Create and manage durable agent delegations. One tool handles create, "
        "list, get, output and stop; execution ownership is provided by the "
        "single Encre execution kernel."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "list", "get", "output", "stop"],
                "description": "Task operation.",
            },
            "task_id": {
                "type": "string",
                "description": "Durable task/delegation id.",
            },
            "name": {
                "type": "string",
                "description": "[create] Human-readable task name. Required.",
            },
            "description": {
                "type": "string",
                "description": "[create] Optional task detail.",
            },
            "prompt": {
                "type": "string",
                "description": "[create] Agent instructions. Required.",
            },
            "parent_id": {
                "type": "string",
                "description": "[create] Optional parent task id.",
            },
            "status": {
                "type": "string",
                "enum": ["pending", "running", "completed", "failed", "cancelled"],
                "description": "[list] Status filter.",
            },
            "block": {
                "type": "boolean",
                "default": True,
                "description": "[output] Wait for a terminal state.",
            },
            "timeout": {
                "type": "integer",
                "default": 30000,
                "description": "[output] Maximum wait in milliseconds.",
            },
        },
        "required": ["action"],
    },
    execute=_task_execute,
    intents=["general", "coding", "data", "research"],
    category="task",
    semantic_type="write",
    is_destructive=True,
    is_readonly=lambda args: args.get("action") in ("list", "get", "output"),
    is_concurrency_safe=lambda args: args.get("action") in ("list", "get", "output"),
)
