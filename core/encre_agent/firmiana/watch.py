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

__doc__ = """Firmiana's unified content-watch interface (commands + change events).

Both directions of the external content-watch capability pass through this
module:

* **Commands (inbound)** -- ``providers`` / ``templates`` / ``add`` / ``remove``
  / ``list`` / ``check`` / ``updates``, exposed to Firmiana as the
  ``firmiana_watch`` manage verb and reused by the briefing aggregator.
* **Events (outbound)** -- ``content_changed`` trigger events are normalized
  into ``watch_update`` Firmiana report payloads by
  :func:`build_watch_report` and delivered through
  :func:`subscribe_watch_changes` to the proactive bus.

The module talks only to the generic harness watch service
(``encre.watch.get_watch_service``) and never imports the content-watch
builtin plugin; a missing service degrades to an explicit error or empty read.
"""

import time
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger

from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID

logger = get_logger(__name__)

__all__ = [
    "WATCH_OPS",
    "add_watch",
    "briefing_snapshot",
    "build_watch_report",
    "check_watch",
    "dispatch_watch_op",
    "list_watches",
    "providers",
    "recent_updates",
    "remove_watch",
    "resume_watches",
    "subscribe_watch_changes",
    "templates",
    "watch_service",
]

#: Canonical command verbs of the Firmiana watch interface.
WATCH_OPS: tuple[str, ...] = (
    "providers",
    "templates",
    "add",
    "remove",
    "list",
    "check",
    "updates",
)

_WATCH_RECENT_SECONDS = 24 * 3600
_UNAVAILABLE = {"ok": False, "error": "content watch service is not available"}


def watch_service() -> Any | None:
    """Return the process-wide harness watch service, or ``None`` when absent."""
    try:
        from encre.watch import get_watch_service

        return get_watch_service()
    except Exception:
        logger.debug("watch service lookup failed", exc_info=True)
        return None


def _resume(service: Any) -> bool:
    """Resume polling for persisted watchers when a loop is running."""
    resume = getattr(service, "resume", None)
    if not callable(resume):
        return False
    try:
        resume()
    except Exception:
        logger.debug("watch service resume failed", exc_info=True)
        return False
    return True


def resume_watches() -> bool:
    """Resume the process-wide watch service (server startup entry point)."""
    service = watch_service()
    if service is None:
        return False
    return _resume(service)


def _watcher_row(row: dict[str, Any]) -> dict[str, Any]:
    params = row.get("params")
    return {
        "id": str(row.get("id") or ""),
        "kind": str(row.get("kind") or ""),
        "target": str(row.get("target") or ""),
        "params": dict(params) if isinstance(params, dict) else {},
        "name": str(row.get("name") or ""),
        "interval": float(row.get("interval") or 0.0),
        "notify_policy": str(row.get("notify_policy") or "on_change"),
        "last_success": float(row.get("last_success") or 0.0),
        "last_error": str(row.get("last_error") or ""),
        "failures": int(row.get("failures") or 0),
        "provider_available": bool(row.get("provider_available", True)),
        "provider_source": str(row.get("provider_source") or ""),
        "template_id": str(row.get("template_id") or ""),
    }


def _update_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "watcher_id": str(row.get("watcher_id") or ""),
        "name": str(row.get("name") or ""),
        "target": str(row.get("target") or ""),
        "kind": str(row.get("kind") or ""),
        "at": float(row.get("at") or 0.0),
        "summary": str(row.get("summary") or ""),
    }


def providers() -> dict[str, Any]:
    """List watch provider kinds (builtin and plugin-contributed)."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    try:
        raw = service.providers() or []
    except Exception as exc:
        logger.warning("watch providers read failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    rows = [dict(spec) for spec in raw if isinstance(spec, dict)]
    return {"ok": True, "providers": rows}


def templates(category: str = "") -> dict[str, Any]:
    """List one-call subscription templates, optionally by category."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    reader = getattr(service, "templates", None)
    if not callable(reader):
        return {"ok": False, "error": "watch templates are not supported by the service"}
    try:
        raw = reader() or []
    except Exception as exc:
        logger.warning("watch templates read failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    wanted = str(category or "").strip().lower()
    rows: list[dict[str, Any]] = []
    for spec in raw:
        if not isinstance(spec, dict):
            continue
        if wanted and str(spec.get("category") or "general").lower() != wanted:
            continue
        rows.append(dict(spec))
    return {"ok": True, "templates": rows}


def list_watches() -> dict[str, Any]:
    """List active watchers through the unified watch interface."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    _resume(service)
    try:
        raw = service.list() or []
    except Exception as exc:
        logger.warning("watch list failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    rows = [_watcher_row(row) for row in raw if isinstance(row, dict)]
    return {"ok": True, "watchers": rows}


def recent_updates(watcher_id: str = "", limit: Any = 20) -> dict[str, Any]:
    """Read recent detected changes (newest first)."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    _resume(service)
    try:
        cap = max(1, min(100, int(limit))) if limit not in (None, "") else 20
    except (TypeError, ValueError):
        cap = 20
    try:
        raw = service.updates(watcher_id=str(watcher_id or ""), limit=cap) or []
    except Exception as exc:
        logger.warning("watch updates read failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    rows = [_update_row(row) for row in raw if isinstance(row, dict)]
    return {"ok": True, "updates": rows}


def briefing_snapshot(
    *,
    now: float | None = None,
    recent_seconds: float = _WATCH_RECENT_SECONDS,
) -> dict[str, Any]:
    """Watcher list plus recent update rows for the briefing aggregator."""
    current = float(now if now is not None else time.time())
    watchers_result = list_watches()
    updates_result = recent_updates(limit=20)
    watchers = watchers_result.get("watchers", []) if watchers_result.get("ok") else []
    updates = updates_result.get("updates", []) if updates_result.get("ok") else []
    fresh = [update for update in updates if float(update.get("at") or 0.0) and current - float(update.get("at") or 0.0) <= recent_seconds]
    return {"watchers": watchers, "updates": fresh}


async def add_watch(
    *,
    kind: str = "",
    target: str = "",
    params: dict[str, Any] | None = None,
    template_id: str = "",
    name: str = "",
    interval: float | None = None,
    notify_policy: str = "",
) -> dict[str, Any]:
    """Add one content watcher from a template or explicit kind/target."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    template_key = str(template_id or "").strip().lower()
    kind_text = str(kind or "").strip().lower() or ("" if template_key else "url_diff")
    target_text = str(target or "").strip()
    if not target_text and not template_key:
        return {"ok": False, "error": "target is required"}
    params_dict = dict(params) if isinstance(params, dict) else {}
    try:
        result = await service.add(
            kind_text,
            target_text,
            params_dict,
            template_id=template_key,
            name=str(name or ""),
            interval=interval,
            notify_policy=str(notify_policy or ""),
        )
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        logger.warning("watch add failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    result = dict(result or {})
    watcher_id = str(result.get("id") or "")
    policy = str(result.get("notify_policy") or notify_policy or "on_change")
    if watcher_id and callable(getattr(service, "list", None)):
        try:
            for row in service.list() or []:
                if isinstance(row, dict) and str(row.get("id") or "") == watcher_id:
                    policy = str(row.get("notify_policy") or policy)
                    break
        except Exception:
            logger.debug("watch add policy lookup failed", exc_info=True)
    row_template = str(result.get("template_id") or template_key)
    return {
        "ok": True,
        "status": str(result.get("status") or "added"),
        "watcher_id": watcher_id,
        "kind": str(result.get("kind") or kind_text),
        "target": str(result.get("target") or target_text),
        "name": str(result.get("name") or name or target_text[:80]),
        "notify_policy": policy,
        "template_id": row_template,
    }


async def remove_watch(watcher_id: str) -> dict[str, Any]:
    """Remove one watcher by id."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    target = str(watcher_id or "").strip()
    if not target:
        return {"ok": False, "error": "watcher_id is required"}
    try:
        result = dict(await service.remove(target) or {})
    except Exception as exc:
        logger.warning("watch remove failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    status = str(result.get("status") or "")
    if status == "not_found":
        return {"ok": False, "error": f"no watcher with id {target}"}
    return {
        "ok": True,
        "status": status or "removed",
        "watcher_id": str(result.get("id") or target),
        "target": str(result.get("target") or ""),
    }


async def check_watch(watcher_id: str = "") -> dict[str, Any]:
    """Poll one watcher (or all watchers) immediately."""
    service = watch_service()
    if service is None:
        return dict(_UNAVAILABLE)
    target = str(watcher_id or "").strip()
    _resume(service)
    if target and callable(getattr(service, "list", None)):
        try:
            rows = [row for row in (service.list() or []) if isinstance(row, dict)]
        except Exception:
            rows = None
        if rows is not None and not any(str(row.get("id") or "") == target for row in rows):
            return {"ok": False, "error": f"no watcher with id {target}"}
    try:
        raw = await service.check(target)
    except Exception as exc:
        logger.warning("watch check failed", exc_info=True)
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}
    rows_out: list[dict[str, Any]] = []
    for row in raw or []:
        if not isinstance(row, dict):
            continue
        item = {
            "id": str(row.get("id") or ""),
            "status": str(row.get("status") or ""),
        }
        if row.get("error"):
            item["error"] = str(row["error"])
        rows_out.append(item)
    return {"ok": True, "results": rows_out}


async def dispatch_watch_op(
    op: str,
    *,
    kind: str = "",
    target: str = "",
    params: Any = None,
    template_id: str = "",
    name: str = "",
    interval: Any = None,
    notify_policy: str = "",
    watcher_id: str = "",
    limit: Any = 20,
    category: str = "",
) -> dict[str, Any]:
    """Run one watch verb and return a uniform result dict."""
    action = str(op or "list").strip().lower()
    if action not in WATCH_OPS:
        return {
            "ok": False,
            "error": f"op must be one of: {', '.join(WATCH_OPS)}",
        }
    if action == "providers":
        return providers()
    if action == "templates":
        return templates(category=category)
    if action == "list":
        return list_watches()
    if action == "updates":
        return recent_updates(watcher_id=watcher_id, limit=limit)
    if action == "remove":
        return await remove_watch(watcher_id)
    if action == "check":
        return await check_watch(watcher_id)
    if params is not None and not isinstance(params, dict):
        return {"ok": False, "error": "params must be a JSON object"}
    try:
        interval_f = float(interval) if interval not in (None, "") else None
    except (TypeError, ValueError):
        return {"ok": False, "error": "interval must be a number"}
    return await add_watch(
        kind=kind,
        target=target,
        params=dict(params) if isinstance(params, dict) else None,
        template_id=template_id,
        name=name,
        interval=interval_f,
        notify_policy=notify_policy,
    )


def build_watch_report(event: Any) -> dict[str, Any] | None:
    """Normalize one ``content_changed`` event into a Firmiana report payload.

    ``digest`` / ``never`` watchers and malformed or summary-less events are
    ignored; ``on_change`` and ``always`` produce a gated-ready ``watch_update``.
    """
    if isinstance(event, dict):
        kind = str(event.get("kind") or "")
        payload = event.get("payload")
    else:
        kind = str(getattr(event, "kind", "") or "")
        payload = getattr(event, "payload", None)
    if kind != "content_changed" or not isinstance(payload, dict):
        return None
    policy = str(payload.get("notify_policy") or "on_change").strip().lower()
    if policy not in {"on_change", "always"}:
        return None
    target = str(payload.get("target") or "").strip()
    name = str(payload.get("name") or "").strip() or target or "watched content"
    summary = " ".join(str(payload.get("summary") or "").split())
    source = str(payload.get("source") or "").strip()
    if source in ("", "builtin"):
        source = "content_watch"
    if not summary:
        return None
    text = f"你让我盯着的内容有更新：「{name}」\n{summary[:600]}"
    if target:
        text += f"\n{target}"
    return {
        "session_id": FIRMIANA_SESSION_ID,
        "text": text[:2000],
        "kind": "watch_update",
        "evidence": {
            "source": source,
            "watcher_id": str(payload.get("watcher_id") or ""),
            "target": target,
            "watch_kind": str(payload.get("kind") or ""),
        },
        "ts": time.time(),
    }


def subscribe_watch_changes(
    listener: Callable[[dict[str, Any]], Any],
) -> Any:
    """Subscribe *listener* to normalized ``watch_update`` reports.

    One trigger-registry subscription is created per call so every
    :class:`~encre_agent.firmiana.bus.ProactiveReportBus` instance observes
    content changes through the same interface; errors never escape into the
    publisher.
    """
    if not callable(listener):
        raise TypeError("watch change listener must be callable")
    from encre.triggers import get_shared_registry

    def _on_event(event: Any) -> None:
        report = build_watch_report(event)
        if report is None:
            return
        try:
            listener(report)
        except Exception:
            logger.debug("watch report listener failed", exc_info=True)

    return get_shared_registry().subscribe_kinds(
        owner="firmiana.watch",
        kinds="content_changed",
        handler=_on_event,
    )
