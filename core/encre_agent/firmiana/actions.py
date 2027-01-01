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

The personal-agent verbs belong to the product layer; they reach the base
``manage`` tool through the ``manage.host_actions`` host hook, which the base
merges into its action list, parameter schema and dispatch table:

* ``firmiana_speak`` -- start a proactive conversation on ``firmiana-main``
  (requires the ``proactive`` grant and passes the shared restraint gate).
* ``firmiana_task`` -- create, list, pause, resume or cancel real scheduled
  tasks, optionally tied to a goal.
* ``firmiana_goal`` -- maintain the user's long-running goals and
  responsibilities (create, update, progress, complete, pause, resume, drop,
  list).
* ``firmiana_briefing`` -- return the "what needs me now" digest assembled from
  due goals, Firmiana tasks, watched-content updates and recent activity.
* ``firmiana_watch`` -- manage external content subscriptions through the
  unified Firmiana watch interface (``providers`` / ``templates`` / ``add`` /
  ``remove`` / ``list`` / ``check`` / ``updates``; requires the ``browser``
  grant).
* ``firmiana_profile`` -- read or update Firmiana's explicit personalization
  profile (name, conversation style, proactivity) after an explicit user
  preference expressed in conversation.

Scheduled tasks created here report their completion back into the Firmiana
activity log and, for one-shot tasks, into the Firmiana conversation; the
product-layer server wires :func:`notify_task_completion` to the scheduler's
completion callback and :func:`set_task_controller` to the scheduler's
list/control operations.  One-shot task completions report back into the
Firmiana conversation when the ``proactive`` grant is present; recurring runs
stay in the activity trail.
"""

import json
import time
from typing import Any

from encre.logging_config import get_logger
from encre_agent.firmiana.activity import record_activity
from encre_agent.firmiana.authority import get_firmiana_authority
from encre_agent.firmiana.bus import emit_firmiana_report, get_shared_proactive_report_bus
from encre_agent.firmiana.constants import (
    FIRMIANA_SESSION_ID,
    FIRMIANA_TASK_SESSION_PREFIX,
)
from encre_agent.firmiana.goals import get_firmiana_goal_store
from encre_agent.firmiana.sessions import is_firmiana_session
from encre_agent.firmiana.times import parse_timestamp

logger = get_logger(__name__)

__all__ = [
    "control_firmiana_task",
    "firmiana_briefing",
    "firmiana_create_task",
    "firmiana_goal",
    "firmiana_profile",
    "firmiana_speak",
    "firmiana_watch",
    "list_firmiana_tasks",
    "manage_host_actions",
    "notify_task_completion",
    "set_task_controller",
    "set_task_creator",
    "summarize_firmiana_tasks",
]

#: Product-layer bridge that creates real scheduled tasks (wired by the
#: server to the embedded automation scheduler).
_task_creator: Any = None

#: Product-layer bridge that lists and controls Firmiana-origin scheduled
#: tasks (wired by the server to the same scheduler).
_task_controller: Any = None


def set_task_creator(creator: Any) -> None:
    """Register the product-layer bridge that creates real scheduled tasks."""
    global _task_creator
    _task_creator = creator


def set_task_controller(controller: Any) -> None:
    """Register the product-layer bridge that lists/controls Firmiana tasks."""
    global _task_controller
    _task_controller = controller


def list_firmiana_tasks() -> list[dict[str, Any]]:
    """Return the current Firmiana-origin tasks from the wired controller."""
    controller = _task_controller
    if controller is None:
        return []
    try:
        raw = controller.list_tasks()
    except Exception:
        logger.debug("firmiana task listing failed", exc_info=True)
        return []
    tasks: list[dict[str, Any]] = []
    for item in raw or []:
        if isinstance(item, dict):
            tasks.append(dict(item))
    return tasks


def summarize_firmiana_tasks(tasks: list[dict[str, Any]] | None = None) -> dict[str, int]:
    """Compact counts for Firmiana task surfaces (single shared aggregation)."""
    items = list_firmiana_tasks() if tasks is None else list(tasks)
    return {
        "total": len(items),
        "scheduled": sum(
            1 for task in items if not task.get("suspended") and str(task.get("state") or "").upper() in {"", "PENDING", "RUNNING"}
        ),
        "suspended": sum(1 for task in items if task.get("suspended")),
        "failed": sum(1 for task in items if str(task.get("state") or "").upper() == "FAILED"),
    }


def control_firmiana_task(job_id: str, op: str) -> dict[str, Any]:
    """Pause, resume or cancel one Firmiana-origin task via the controller."""
    controller = _task_controller
    if controller is None:
        return {"ok": False, "error": "task controller is not wired"}
    target = str(job_id or "").strip()
    action = str(op or "").strip().lower()
    if not target:
        return {"ok": False, "error": "job_id is required"}
    if action not in {"pause", "resume", "cancel"}:
        return {"ok": False, "error": "op must be pause, resume or cancel"}
    try:
        result = controller.control(target, action)
    except Exception as exc:
        logger.warning("firmiana task control failed", exc_info=True)
        return {"ok": False, "error": str(exc)}
    result = dict(result or {})
    if not result.get("ok"):
        return result
    task = result.get("task") if isinstance(result.get("task"), dict) else {}
    title = str((task or {}).get("name") or target)
    goal_id = str((task or {}).get("goal_id") or "")
    kind = {"pause": "task_paused", "resume": "task_resumed", "cancel": "task_cancelled"}[action]
    record_activity(
        kind,
        title=title[:160],
        detail=f"task {action}",
        goal_id=goal_id,
        job_id=target,
        metadata={"op": action},
    )
    try:
        get_firmiana_authority().audit(f"task_{action}", job_id=target)
    except Exception:
        logger.debug("task audit failed", exc_info=True)
    return result


def speak(
    text: str,
    *,
    kind: str = "conversation",
    reason: str = "",
    evidence: Any = None,
) -> dict[str, Any]:
    """Initiate a proactive Firmiana conversation on ``firmiana-main``.

    Requires the ``proactive`` scope and passes the shared proactive restraint
    gate (master switch, proactive grant, quiet hours, daily budget and
    min-gap) -- the same gate every unrequested Firmiana report passes; user
    activity never blocks it.  The message is
    emitted on the Firmiana surface, which broadcasts it and appends it to the
    persistent ``firmiana-main`` transcript, so the user can reply in the same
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
    try:
        gate = get_shared_proactive_report_bus().gate
        allowed = gate.allow(str(kind or "conversation"))
    except Exception:
        logger.debug("proactive gate check failed", exc_info=True)
        gate = None
        allowed = False
    if not allowed:
        authority.audit(
            "speak_gated",
            kind=kind,
            reason=str(reason or "")[:300],
        )
        return {
            "ok": False,
            "gated": True,
            "error": "proactive restraint gate declined this message for now",
        }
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
    if ok and gate is not None:
        try:
            gate.record()
        except Exception:
            logger.debug("proactive gate record failed", exc_info=True)
    authority.audit(
        "speak",
        kind=payload["kind"],
        chars=len(body),
        reason=str(reason or "")[:300],
        emitted=bool(ok),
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
    goal_id: str = "",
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
    cron_expr = str(cron or "").strip()
    if fire_at is not None and str(fire_at).strip() != "":
        try:
            fire_at = parse_timestamp(fire_at, field="fire_at")
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
    else:
        fire_at = None
    if not cron_expr and fire_at is None:
        return {"ok": False, "error": "either cron or fire_at is required for a scheduled task"}
    creator = _task_creator
    if not callable(creator):
        return {"ok": False, "error": "task creator is not wired"}
    linked_goal = str(goal_id or "").strip()
    task_meta = dict(metadata or {})
    task_meta["origin"] = "firmiana"
    task_meta["session_prefix"] = FIRMIANA_TASK_SESSION_PREFIX
    task_meta["session_record"] = True
    task_meta["recurring"] = bool(cron_expr)
    if linked_goal:
        task_meta["goal_id"] = linked_goal
    try:
        result = creator(
            title=name,
            prompt=body,
            cron=cron_expr,
            fire_at=fire_at,
            metadata=task_meta,
        )
    except Exception as exc:
        logger.warning("task creation failed", exc_info=True)
        return {"ok": False, "error": str(exc)}
    result = dict(result or {})
    if result.get("ok"):
        job_id = str(result.get("job_id") or "")
        if linked_goal and job_id:
            try:
                get_firmiana_goal_store().add_job(linked_goal, job_id)
            except Exception:
                logger.debug("goal job link failed", exc_info=True)
        record_activity(
            "task_created",
            title=name[:160],
            detail=cron_expr or (f"one-shot {fire_at}" if fire_at else ""),
            goal_id=linked_goal,
            job_id=job_id,
            metadata={"recurring": bool(cron_expr)},
        )
        authority.audit(
            "task",
            title=name[:200],
            job_id=result.get("job_id"),
            cron=cron_expr,
            goal_id=linked_goal,
            reason=str(reason or "")[:300],
        )
    return result


def notify_task_completion(job: Any) -> None:
    """Project one finished Firmiana task into activity and the conversation.

    Wired to the automation scheduler's completion callback by the server.
    Jobs without ``metadata.origin == "firmiana"`` are ignored so ordinary
    automations keep their own surface.  One-shot tasks (not recurring) report
    their result back into the ``firmiana-main`` thread as a requested result;
    recurring runs only land in the activity trail so they do not flood the
    conversation.
    """
    if job is None:
        return
    meta = getattr(job, "metadata", None)
    if not isinstance(meta, dict) or str(meta.get("origin") or "") != "firmiana":
        return
    job_id = str(getattr(job, "id", "") or "")
    title = str(getattr(job, "name", "") or "").strip() or "Task"
    result = str(getattr(job, "last_result", "") or "").strip()
    state = getattr(job, "state", None)
    state_name = str(getattr(state, "name", "") or state or "")
    if state_name.upper() == "CANCELLED":
        return
    failed = state_name.upper() == "FAILED" or result.startswith("Error:")
    goal_id = str(meta.get("goal_id") or "")
    record_activity(
        "task_failed" if failed else "task_completed",
        title=title[:160],
        detail=result[:800],
        goal_id=goal_id,
        job_id=job_id,
        metadata={"state": state_name},
    )
    if bool(meta.get("recurring")) or not result:
        return
    authority = get_firmiana_authority()
    if not authority.is_granted("proactive"):
        authority.audit("task_result_suppressed", job_id=job_id, missing_scope="proactive")
        return
    text = f"任务「{title}」执行失败：\n{result[:1800]}" if failed else f"任务「{title}」已完成：\n{result[:1800]}"
    payload: dict[str, Any] = {
        "session_id": FIRMIANA_SESSION_ID,
        "text": text,
        "kind": "task_result",
        "ts": time.time(),
        "source": "firmiana_task",
        "evidence": {
            "job_id": job_id,
            "goal_id": goal_id,
            "failed": failed,
            "state": state_name,
        },
    }
    try:
        emit_firmiana_report(payload)
    except Exception:
        logger.debug("task result emit failed", exc_info=True)


def _host_session_allowed() -> bool:
    """Firmiana manage verbs only run from Firmiana-owned sessions.

    The manage tool's host actions are globally visible; this guard keeps a
    normal conversation or an unrelated sub-agent from speaking as Firmiana or
    mutating its goals/tasks. An empty runtime session (direct tooling/tests)
    is allowed.
    """
    try:
        from encre.tools.runtime import get_session_id

        sid = str(get_session_id() or "")
    except Exception:
        return True
    return not sid or is_firmiana_session(sid)


def firmiana_speak(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_speak``: initiate a conversation on the ``firmiana-main`` thread."""
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_speak is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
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
    """``firmiana_task``: create, list or control scheduled tasks."""
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_task is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
    op = str(kwargs.get("op") or kwargs.get("operation") or "create").strip().lower()
    if op == "list":
        tasks = list_firmiana_tasks()
        return json.dumps(
            {
                "ok": True,
                "tasks": tasks,
                "summary": summarize_firmiana_tasks(tasks),
            },
            ensure_ascii=False,
        )
    if op in {"pause", "resume", "cancel"}:
        result = control_firmiana_task(str(kwargs.get("job_id") or ""), op)
        return json.dumps(result, ensure_ascii=False)
    if op not in {"create", ""}:
        return json.dumps(
            {"ok": False, "error": "op must be create, list, pause, resume or cancel"},
            ensure_ascii=False,
        )
    title = str(kwargs.get("title") or kwargs.get("name") or "").strip()
    prompt = str(kwargs.get("prompt") or "").strip()
    if not title or not prompt:
        return "Error: firmiana_task requires title and prompt for op=create."
    fire_at = kwargs.get("fire_at")
    result = create_task(
        title=title,
        prompt=prompt,
        cron=str(kwargs.get("cron") or ""),
        fire_at=fire_at if fire_at not in (None, "") else None,
        goal_id=str(kwargs.get("goal_id") or ""),
        reason=str(kwargs.get("reason") or ""),
    )
    return json.dumps(result, ensure_ascii=False)


def firmiana_briefing(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_briefing``: what needs the user's attention right now."""
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_briefing is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
    limit = kwargs.get("limit")
    try:
        limit_int = max(1, min(20, int(limit))) if limit not in (None, "") else 12
    except (TypeError, ValueError):
        limit_int = 12
    from encre_agent.firmiana.briefing import build_briefing

    return json.dumps(build_briefing(limit=limit_int), ensure_ascii=False)


def firmiana_goal(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_goal``: maintain Firmiana's long-running goals."""
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_goal is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
    store = get_firmiana_goal_store()
    op = str(kwargs.get("op") or kwargs.get("operation") or "").strip().lower()
    if not op:
        return "Error: firmiana_goal requires op (create/update/progress/complete/pause/resume/drop/list)."
    try:
        if op == "create":
            goal = store.create_goal(
                title=str(kwargs.get("title") or ""),
                detail=str(kwargs.get("detail") or ""),
                next_step=str(kwargs.get("next_step") or ""),
                progress=kwargs.get("progress") if kwargs.get("progress") not in (None, "") else 0,
                due_at=kwargs.get("due_at") if kwargs.get("due_at") not in (None, "") else None,
            )
            result = {"ok": True, "goal": goal}
        elif op == "update":
            fields: dict[str, Any] = {}
            for key in ("title", "detail", "next_step", "progress", "due_at"):
                if key in kwargs and kwargs[key] is not None:
                    fields[key] = kwargs[key]
            goal = store.update_goal(str(kwargs.get("goal_id") or ""), **fields)
            result = {"ok": True, "goal": goal}
        elif op == "progress":
            goal = store.record_progress(
                str(kwargs.get("goal_id") or ""),
                note=str(kwargs.get("note") or kwargs.get("detail") or ""),
                progress=kwargs.get("progress") if kwargs.get("progress") not in (None, "") else None,
                next_step=kwargs.get("next_step") if kwargs.get("next_step") not in (None, "") else None,
            )
            result = {"ok": True, "goal": goal}
        elif op in {"complete", "pause", "resume", "drop"}:
            goal = store.set_status(str(kwargs.get("goal_id") or ""), op)
            result = {"ok": True, "goal": goal}
        elif op == "list":
            result = {
                "ok": True,
                "goals": store.list_goals(status=str(kwargs.get("goal_status") or kwargs.get("status") or "") or None),
            }
        else:
            raise ValueError("unsupported op; use create/update/progress/complete/pause/resume/drop/list")
    except ValueError as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        logger.warning("firmiana_goal failed", exc_info=True)
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    if op != "list":
        result["goals"] = store.list_goals()
    result["summary"] = store.summary()
    return json.dumps(result, ensure_ascii=False)


def firmiana_profile(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_profile``: read or update explicit personalization defaults.

    Only ``style`` and ``proactivity`` are writable here; the display name is a
    fixed product identity and the pause switch stays a user UI control.  The
    update flows through the single profile store so the next turn's prompt,
    the proactive gate and the settings panel all read the same persisted
    values.
    """
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_profile is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
    from encre_agent.firmiana.profile import get_firmiana_profile_store

    if kwargs.get("profile_name") not in (None, ""):
        return json.dumps(
            {"ok": False, "error": "Firmiana's display name is fixed and cannot be changed"},
            ensure_ascii=False,
        )
    store = get_firmiana_profile_store()
    changes: dict[str, Any] = {}
    for field, key in (
        ("style", "profile_style"),
        ("proactivity", "profile_proactivity"),
    ):
        value = kwargs.get(key)
        if value not in (None, ""):
            changes[field] = value
    if not changes:
        return json.dumps({"ok": True, "profile": store.get()}, ensure_ascii=False)
    try:
        updated = store.update(**changes)
    except ValueError as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        logger.warning("firmiana_profile failed", exc_info=True)
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    try:
        get_firmiana_authority().audit(
            "profile",
            fields=sorted(changes),
            reason=str(kwargs.get("reason") or "")[:300],
        )
    except Exception:
        logger.debug("profile audit failed", exc_info=True)
    return json.dumps({"ok": True, "profile": updated}, ensure_ascii=False)


async def firmiana_watch(loop: Any, kwargs: dict[str, Any]) -> str:
    """``firmiana_watch``: content_watch interface callable from Firmiana.

    Every operation goes through :mod:`encre_agent.firmiana.watch` so input
    commands and output change reports share one product-layer interface. The
    ``browser`` grant is checked here, matching the direct ``content_watch``
    tool policy for Firmiana-owned sessions.
    """
    del loop
    if not _host_session_allowed():
        return json.dumps(
            {"ok": False, "error": "firmiana_watch is only available inside Firmiana sessions"},
            ensure_ascii=False,
        )
    authority = get_firmiana_authority()
    op = str(kwargs.get("op") or kwargs.get("operation") or "list").strip().lower()
    if not authority.is_granted("browser"):
        authority.audit(
            "watch_denied",
            op=op,
            reason=str(kwargs.get("reason") or "")[:300],
            missing_scope="browser",
        )
        return json.dumps(
            {"ok": False, "error": "browser scope is not authorized for Firmiana"},
            ensure_ascii=False,
        )
    raw_params = kwargs.get("params")
    if raw_params is not None and not isinstance(raw_params, dict):
        return json.dumps(
            {"ok": False, "error": "params must be a JSON object"},
            ensure_ascii=False,
        )
    from encre_agent.firmiana.watch import dispatch_watch_op

    result = await dispatch_watch_op(
        op,
        kind=str(kwargs.get("watch_kind") or ""),
        target=str(kwargs.get("target") or ""),
        params=dict(raw_params) if isinstance(raw_params, dict) else None,
        template_id=str(kwargs.get("template_id") or ""),
        name=str(kwargs.get("watch_name") or ""),
        interval=kwargs.get("interval") if kwargs.get("interval") not in (None, "") else None,
        notify_policy=str(kwargs.get("notify_policy") or ""),
        watcher_id=str(kwargs.get("watcher_id") or ""),
        limit=kwargs.get("limit") if kwargs.get("limit") not in (None, "") else 20,
        category=str(kwargs.get("category") or ""),
    )
    if result.get("ok") and op in {"add", "remove", "check"}:
        try:
            authority.audit(
                "watch",
                op=op,
                watcher_id=str(result.get("watcher_id") or kwargs.get("watcher_id") or ""),
                watch_kind=str(result.get("kind") or kwargs.get("watch_kind") or ""),
                target=str(result.get("target") or kwargs.get("target") or "")[:300],
                template_id=str(result.get("template_id") or kwargs.get("template_id") or ""),
            )
        except Exception:
            logger.debug("watch audit failed", exc_info=True)
    return json.dumps(result, ensure_ascii=False)


def manage_host_actions() -> dict[str, dict[str, Any]]:
    """The ``manage.host_actions`` hook payload: Firmiana's manage actions."""
    return {
        "firmiana_speak": {
            "summary": (
                "  firmiana_speak  - Initiate a proactive Firmiana conversation on "
                f"{FIRMIANA_SESSION_ID} (requires the proactive grant and passes the "
                "proactive restraint gate). Requires: text. Optional: message_kind, reason.\n"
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
                "  firmiana_task   - Manage real scheduled tasks (requires the "
                "proactive grant). op defaults "
                "to create: create needs title, prompt and either cron or fire_at "
                "(optional goal_id); list returns Firmiana tasks; pause/resume/"
                "cancel need job_id. One-shot task results report back to the "
                "Firmiana thread; recurring runs stay in the activity trail.\n"
            ),
            "params": {
                "title": {
                    "type": "string",
                    "description": "Task title (for firmiana_task op=create, required) or goal title (for firmiana_goal).",
                },
                "prompt": {
                    "type": "string",
                    "description": "Task instruction/prompt (for firmiana_task op=create).",
                },
                "cron": {
                    "type": "string",
                    "description": "Cron expression for a recurring task (for firmiana_task op=create; cron or fire_at is required).",
                },
                "fire_at": {
                    "type": "number",
                    "description": "Unix timestamp or ISO 8601 datetime for a one-shot task (for firmiana_task op=create; cron or fire_at is required).",
                },
                "goal_id": {
                    "type": "string",
                    "description": "Optional goal id to link with a task or target with firmiana_goal.",
                },
                "job_id": {
                    "type": "string",
                    "description": "Task id returned by firmiana_task op=list/create, for op=pause/resume/cancel.",
                },
            },
            "handler": firmiana_create_task,
        },
        "firmiana_goal": {
            "summary": (
                "  firmiana_goal    - Maintain the user's long-running goals and "
                "responsibilities (product-layer personal agent ledger). Requires: "
                "op. ops: create (title; optional detail, next_step, progress, "
                "due_at), update (goal_id + fields), progress (goal_id; optional "
                "note, progress, next_step), complete/pause/resume/drop (goal_id), "
                "list (optional status).\n"
            ),
            "params": {
                "op": {
                    "type": "string",
                    "enum": [
                        "create",
                        "update",
                        "progress",
                        "complete",
                        "pause",
                        "resume",
                        "drop",
                        "cancel",
                        "list",
                        "providers",
                        "templates",
                        "add",
                        "remove",
                        "check",
                        "updates",
                    ],
                    "description": (
                        "Operation for firmiana_task (create/list/pause/resume/cancel, "
                        "default create), firmiana_goal (create/update/progress/"
                        "complete/pause/resume/drop/list), or firmiana_watch "
                        "(providers/templates/add/remove/list/check/updates, default list)."
                    ),
                },
                "detail": {
                    "type": "string",
                    "description": "Goal details/context (for firmiana_goal).",
                },
                "next_step": {
                    "type": "string",
                    "description": "The concrete next step for a goal (for firmiana_goal).",
                },
                "progress": {
                    "type": "integer",
                    "description": "Goal progress percentage 0-100 (for firmiana_goal).",
                },
                "due_at": {
                    "type": "number",
                    "description": "Optional deadline for a goal as a Unix timestamp or ISO 8601 datetime (for firmiana_goal).",
                },
                "note": {
                    "type": "string",
                    "description": "Progress note recorded on the goal (for firmiana_goal op=progress).",
                },
                "goal_status": {
                    "type": "string",
                    "enum": ["active", "paused", "done", "dropped"],
                    "description": "Optional status filter for firmiana_goal op=list.",
                },
                "reason": {
                    "type": "string",
                    "description": "Short reason recorded in the Firmiana activity audit (for speak/task).",
                },
            },
            "handler": firmiana_goal,
        },
        "firmiana_briefing": {
            "summary": (
                "  firmiana_briefing - Return what needs the user's attention now: "
                "overdue or due-soon goals, Firmiana tasks needing control, watched "
                "content updates and the latest activity digest. Optional: limit.\n"
            ),
            "params": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum digest entries (1-20, default 12; for firmiana_briefing).",
                },
            },
            "handler": firmiana_briefing,
        },
        "firmiana_watch": {
            "summary": (
                "  firmiana_watch  - Manage external content subscriptions through "
                "the unified content_watch interface (requires the browser grant). "
                "op: providers | templates | add | remove | list | check | updates. "
                "templates lists ready-made subscriptions (optional category filter). "
                "add accepts template_id (kind/target/params/interval default from the "
                "template) or explicit target (optional watch_kind default url_diff, "
                "params object, watch_name, interval, notify_policy); remove/check/"
                "updates accept watcher_id; updates accepts limit (1-100). Changes "
                "from on_change/always watchers surface through the proactive gate "
                "as watch_update.\n"
            ),
            "params": {
                "template_id": {
                    "type": "string",
                    "description": "Subscription template id for firmiana_watch op=add; overrides kind/target/params defaults (call op=templates first).",
                },
                "category": {
                    "type": "string",
                    "description": "Category filter for firmiana_watch op=templates (ai, research, design, fashion, automation, tech, web, general).",
                },
                "watch_kind": {
                    "type": "string",
                    "description": "Watch provider kind for firmiana_watch op=add (default url_diff); call op=providers first to see plugin-contributed kinds.",
                },
                "target": {
                    "type": "string",
                    "description": "What to watch for firmiana_watch op=add: URL, feed URL or the provider's target label.",
                },
                "params": {
                    "type": "object",
                    "description": "Provider-specific parameters for firmiana_watch op=add (see op=providers params_schema).",
                },
                "watch_name": {
                    "type": "string",
                    "description": "Optional human-readable label for a firmiana_watch watcher.",
                },
                "interval": {
                    "type": "number",
                    "description": "Poll interval in seconds for firmiana_watch op=add (default 300, minimum 30).",
                },
                "notify_policy": {
                    "type": "string",
                    "enum": ["on_change", "always", "on_failure", "digest", "never"],
                    "description": "Change voicing policy for firmiana_watch op=add (default on_change; only on_change/always speak through Firmiana).",
                },
                "watcher_id": {
                    "type": "string",
                    "description": "Watcher id for firmiana_watch op=remove/check/updates.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Result limit: firmiana_briefing 1-20 (default 12); firmiana_watch op=updates 1-100 (default 20).",
                },
            },
            "handler": firmiana_watch,
        },
        "firmiana_profile": {
            "summary": (
                "  firmiana_profile - Read or update Firmiana's explicit "
                "personalization defaults: conversation style "
                "(balanced|concise|warm|direct) and proactivity "
                "(quiet|balanced|active). Use only when the user explicitly asks "
                "for a lasting change to how you speak or behave; with no "
                "fields it returns the current profile. The display name is "
                "fixed and cannot be changed; pausing stays a user UI control.\n"
            ),
            "params": {
                "profile_style": {
                    "type": "string",
                    "enum": ["balanced", "concise", "warm", "direct"],
                    "description": "Lasting conversation style requested by the user (for firmiana_profile).",
                },
                "profile_proactivity": {
                    "type": "string",
                    "enum": ["quiet", "balanced", "active"],
                    "description": "Lasting proactivity level requested by the user (for firmiana_profile).",
                },
            },
            "handler": firmiana_profile,
        },
    }
