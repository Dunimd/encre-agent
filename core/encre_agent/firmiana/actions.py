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

__doc__ = """Firmiana's product-layer actions and their ``manage`` tool verbs.

The personal-agent verbs (starting a proactive Firmiana conversation, creating
a scheduled task on the user's behalf) belong to the product layer; they reach
the base ``manage`` tool through the ``manage.host_actions`` host hook, which
the base merges into its action list, parameter schema and dispatch table.
Both verbs require the ``proactive`` grant and are audited.
"""

import json
import time
from typing import Any

from encre.logging_config import get_logger
from encre_agent.firmiana.authority import get_firmiana_authority
from encre_agent.firmiana.bus import emit_firmiana_report
from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID

logger = get_logger(__name__)

__all__ = [
    "firmiana_create_task",
    "firmiana_speak",
    "manage_host_actions",
    "set_task_creator",
]

#: Product-layer bridge that creates real scheduled tasks (wired by the
#: server to the embedded automation scheduler).
_task_creator: Any = None


def set_task_creator(creator: Any) -> None:
    """Register the product-layer bridge that creates real scheduled tasks."""
    global _task_creator
    _task_creator = creator


def speak(
    text: str,
    *,
    kind: str = "conversation",
    reason: str = "",
    evidence: Any = None,
) -> dict[str, Any]:
    """Initiate a proactive Firmiana conversation on ``firmiana-main``.

    Requires the ``proactive`` scope.  The message is emitted on the Firmiana
    surface (the gateway broadcasts it and appends it to the persistent
    ``firmiana-main`` transcript), so the user can reply in the same
    conversation instead of receiving a one-off notification.
    """
    authority = get_firmiana_authority()
    if not authority.is_granted("proactive"):
        authority.audit(
            "speak_denied",
            kind=kind,
            reason=str(reason or "")[:300],
            missing_scope="proactive",
        )
        return {"ok": False, "error": "proactive scope is not authorized for Firmiana"}
    body = str(text or "").strip()
    if not body:
        return {"ok": False, "error": "text is required"}
    payload: dict[str, Any] = {
        "session_id": FIRMIANA_SESSION_ID,
        "text": body[:8000],
        "kind": str(kind or "conversation"),
        "ts": time.time(),
        "source": "firmiana",
    }
    if evidence is not None:
        payload["evidence"] = evidence
    ok = emit_firmiana_report(payload)
    authority.audit(
        "speak",
        kind=payload["kind"],
        chars=len(body),
        reason=str(reason or "")[:300],
    )
    if not ok:
        return {"ok": False, "error": "Firmiana surface emit failed"}
    return {"ok": True, "payload": payload}


def create_task(
    *,
    title: str,
    prompt: str,
    cron: str = "",
    fire_at: float | None = None,
    reason: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a real task on the user's behalf (requires the ``proactive`` scope)."""
    authority = get_firmiana_authority()
    if not authority.is_granted("proactive"):
        authority.audit(
            "task_denied",
            title=str(title or "")[:200],
            reason=str(reason or "")[:300],
            missing_scope="proactive",
        )
        return {"ok": False, "error": "proactive scope is not authorized for Firmiana"}
    name = str(title or "").strip()
    body = str(prompt or "").strip()
    if not name or not body:
        return {"ok": False, "error": "title and prompt are required"}
    creator = _task_creator
    if not callable(creator):
        return {"ok": False, "error": "task creator is not wired"}
    try:
        result = creator(
            title=name,
            prompt=body,
            cron=str(cron or ""),
            fire_at=fire_at,
            metadata=dict(metadata or {}),
        )
    except Exception as exc:
        logger.warning("task creation failed", exc_info=True)
        return {"ok": False, "error": str(exc)}
    result = dict(result or {})
    if result.get("ok"):
        authority.audit(
            "task",
            title=name[:200],
            job_id=result.get("job_id"),
            cron=str(cron or ""),
            reason=str(reason or "")[:300],
        )
    return result


def firmiana_speak(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_speak``: initiate a conversation on the ``firmiana-main`` thread."""
    del loop
    text = str(kwargs.get("text") or kwargs.get("prompt") or "").strip()
    if not text:
        return "Error: firmiana_speak requires text."
    result = speak(
        text,
        kind=str(kwargs.get("message_kind") or "conversation"),
        reason=str(kwargs.get("reason") or ""),
    )
    return json.dumps(result, ensure_ascii=False)


def firmiana_create_task(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_task``: create a real scheduled task on the user's behalf."""
    del loop
    title = str(kwargs.get("title") or kwargs.get("name") or "").strip()
    prompt = str(kwargs.get("prompt") or "").strip()
    if not title or not prompt:
        return "Error: firmiana_task requires title and prompt."
    fire_at = kwargs.get("fire_at")
    try:
        fire_at = float(fire_at) if fire_at not in (None, "") else None
    except (TypeError, ValueError):
        fire_at = None
    result = create_task(
        title=title,
        prompt=prompt,
        cron=str(kwargs.get("cron") or ""),
        fire_at=fire_at,
        reason=str(kwargs.get("reason") or ""),
    )
    return json.dumps(result, ensure_ascii=False)


def manage_host_actions() -> dict[str, dict[str, Any]]:
    """The ``manage.host_actions`` hook payload: Firmiana's manage actions."""
    return {
        "firmiana_speak": {
            "summary": (
                "  firmiana_speak  - Initiate a proactive Firmiana conversation on "
                f"{FIRMIANA_SESSION_ID} (requires the proactive grant). Requires: "
                "text. Optional: message_kind, reason.\n"
            ),
            "params": {
                "text": {
                    "type": "string",
                    "description": "Message text Firmiana proactively sends (for firmiana_speak).",
                },
                "message_kind": {
                    "type": "string",
                    "description": "Firmiana proactive message kind (for firmiana_speak; default conversation).",
                },
            },
            "handler": firmiana_speak,
        },
        "firmiana_task": {
            "summary": (
                "  firmiana_task   - Create a real scheduled task (requires the "
                "proactive grant). Requires: title, prompt. Optional: cron, "
                "fire_at, reason.\n"
            ),
            "params": {
                "title": {
                    "type": "string",
                    "description": "Task title (for firmiana_task).",
                },
                "prompt": {
                    "type": "string",
                    "description": "Task instruction/prompt (for firmiana_task).",
                },
                "cron": {
                    "type": "string",
                    "description": "Optional cron expression for a recurring task (for firmiana_task).",
                },
                "fire_at": {
                    "type": "number",
                    "description": "Optional Unix timestamp for a one-shot task (for firmiana_task).",
                },
            },
            "handler": firmiana_create_task,
        },
    }
