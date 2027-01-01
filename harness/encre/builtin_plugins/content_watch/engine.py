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

__doc__ = """Content-watch engine: schedule, persist and report watched sources.

The engine owns generic scheduling, persistence and change detection. Each
watcher carries an opaque ``kind``, a ``target``, JSON-safe ``params`` and the
provider's persisted ``state`` (including the last fingerprint). Watch kinds
come from the shared watch provider registry: builtin ``url_diff`` / ``rss``
plus any provider contributed by a plugin through ``context.watch_providers``.

Change events are published as ``content_changed`` through the shared trigger
registry and recorded on the watcher (last 20) for the ``updates`` action.
"""

import asyncio
import contextlib
import json
import time
import uuid
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from encre.builtin_plugins.content_watch.providers import ensure_builtin_watch_providers
from encre.pluginapi.system import get_logger
from encre.pluginapi.storage import key_exists, read_json, storage_key, write_json
from encre.pluginapi.triggers import NotifyPolicy, get_shared_registry
from encre.pluginapi.watch import get_watch_provider_registry, register_watch_service

logger = get_logger(__name__)

DEFAULT_INTERVAL = 300.0
MIN_INTERVAL = 30.0
_MAX_SNIPPET = 600


@dataclass
class _Watcher:
    """One content subscription, persisted across restarts."""

    id: str
    kind: str
    target: str
    interval: float
    notify_policy: str
    name: str
    params: dict[str, Any] = field(default_factory=dict)
    provider_state: dict[str, Any] = field(default_factory=dict)
    last_poll: float = 0.0
    last_success: float = 0.0
    last_error: str = ""
    failures: int = 0
    changes: list[dict[str, Any]] = field(default_factory=list)
    template_id: str = ""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "target": self.target,
            "params": dict(self.params),
            "interval": self.interval,
            "notify_policy": self.notify_policy,
            "name": self.name,
            "template_id": self.template_id,
            "provider_state": dict(self.provider_state),
            "last_success": self.last_success,
            "last_error": self.last_error,
            "failures": self.failures,
            "changes": self.changes[-20:],
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "_Watcher":
        state = data.get("provider_state")
        if not isinstance(state, dict):
            # Legacy fields (pre-generic-provider store) migrate in place.
            state = {}
            if data.get("last_hash"):
                state["fingerprint"] = str(data["last_hash"])
            if data.get("last_seen_ids"):
                state["seen_ids"] = list(data["last_seen_ids"])
        params = data.get("params")
        return cls(
            id=str(data["id"]),
            kind=str(data["kind"]),
            target=str(data.get("target") or data.get("url") or ""),
            params=dict(params) if isinstance(params, dict) else {},
            interval=float(data.get("interval", DEFAULT_INTERVAL)),
            notify_policy=str(data.get("notify_policy", "on_change")),
            name=str(data.get("name", "")),
            provider_state=dict(state),
            last_success=float(data.get("last_success", 0.0) or 0.0),
            last_error=str(data.get("last_error", "") or ""),
            failures=int(data.get("failures", 0) or 0),
            changes=[dict(entry) for entry in data.get("changes", []) if isinstance(entry, dict)][
                -20:
            ],
            template_id=str(data.get("template_id") or ""),
            created_at=float(data.get("created_at", time.time())),
        )


class ContentWatchEngine:
    """Registry-backed poller for external content subscriptions."""

    def __init__(self, store_path: str | None = None) -> None:
        self._watchers: dict[str, _Watcher] = {}
        self._store_path = str(store_path) if store_path else None
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        ensure_builtin_watch_providers()
        register_watch_service(self)
        if self._store_path is not None and key_exists(self._store_path):
            self._load()

    # ---- persistence -----------------------------------------------------

    def _load(self) -> None:
        try:
            data = read_json(self._store_path, default=None)
            if not isinstance(data, dict):
                return
            for item in data.get("watchers", []):
                if not isinstance(item, dict):
                    continue
                w = _Watcher.from_dict(item)
                self._watchers[w.id] = w
        except Exception:
            logger.warning("failed to load store", exc_info=True)

    def _save(self) -> None:
        if self._store_path is None:
            return
        try:
            payload = {"watchers": [w.to_dict() for w in self._watchers.values()]}
            write_json(self._store_path, payload)
        except Exception:
            logger.warning("failed to save store", exc_info=True)

    # ---- provider metadata ----------------------------------------------

    def providers(self) -> list[dict[str, Any]]:
        """List registered watch providers (builtin and plugin-contributed)."""
        ensure_builtin_watch_providers()
        return get_watch_provider_registry().specs()

    def templates(self) -> list[dict[str, Any]]:
        """List one-call subscription templates contributed by providers."""
        ensure_builtin_watch_providers()
        return get_watch_provider_registry().templates()

    @staticmethod
    def _params_key(params: dict[str, Any]) -> str:
        return json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)

    # ---- CRUD ------------------------------------------------------------

    async def add(
        self,
        kind: str = "",
        target: str = "",
        params: dict[str, Any] | None = None,
        *,
        template_id: str = "",
        name: str = "",
        interval: float | None = None,
        notify_policy: str = "",
    ) -> dict[str, Any]:
        registry = get_watch_provider_registry()
        kind = str(kind or "").strip().lower()
        target = str(target or "").strip()
        params = dict(params or {})
        template_key = str(template_id or "").strip().lower()
        if template_key:
            template = registry.template(template_key)
            if template is None:
                available = ", ".join(row["id"] for row in registry.templates()) or "none"
                raise ValueError(
                    f"unknown watch template: {template_key!r} (available: {available})"
                )
            kind = kind or str(template.get("kind") or "")
            target = target or str(template.get("target") or "")
            merged = dict(template.get("params") or {})
            merged.update(params)
            params = merged
            if not name:
                name = str(template.get("label") or "")
            if interval is None:
                try:
                    interval = float(template.get("interval") or DEFAULT_INTERVAL)
                except (TypeError, ValueError):
                    interval = DEFAULT_INTERVAL
            if not notify_policy:
                notify_policy = str(template.get("notify_policy") or "on_change")
        provider = registry.get(kind)
        if provider is None:
            available = ", ".join(registry.kinds()) or "none"
            raise ValueError(f"unsupported watch kind: {kind!r} (available: {available})")
        provider.validate(target, params)
        try:
            interval_value = float(interval if interval is not None else DEFAULT_INTERVAL)
        except (TypeError, ValueError):
            interval_value = DEFAULT_INTERVAL
        interval_value = max(interval_value, MIN_INTERVAL)
        policy = str(notify_policy or "on_change")
        try:
            NotifyPolicy(policy)
        except ValueError:
            policy = "on_change"
        async with self._lock:
            for existing in self._watchers.values():
                if (
                    existing.kind == kind
                    and existing.target == target
                    and self._params_key(existing.params) == self._params_key(params)
                ):
                    return {
                        "status": "exists",
                        "id": existing.id,
                        "name": existing.name,
                        "target": existing.target,
                        "kind": existing.kind,
                        "template_id": existing.template_id,
                        "notify_policy": existing.notify_policy,
                        "interval": existing.interval,
                    }
            w = _Watcher(
                id=uuid.uuid4().hex[:10],
                kind=kind,
                target=target,
                params=params,
                interval=interval_value,
                notify_policy=policy,
                name=name or target[:80],
                template_id=template_key,
            )
            self._watchers[w.id] = w
            self._save()
        self.resume()
        return {
            "status": "added",
            "id": w.id,
            "name": w.name,
            "target": w.target,
            "kind": w.kind,
            "template_id": w.template_id,
            "notify_policy": w.notify_policy,
            "interval": w.interval,
        }

    async def remove(self, watcher_id: str) -> dict[str, Any]:
        async with self._lock:
            w = self._watchers.pop(watcher_id, None)
            if w is None:
                return {"status": "not_found", "id": watcher_id}
            self._save()
        return {"status": "removed", "id": watcher_id, "target": w.target}

    def list(self) -> list[dict[str, Any]]:
        registry = get_watch_provider_registry()
        rows = []
        for w in self._watchers.values():
            data = w.to_dict()
            data["provider_available"] = registry.get(w.kind) is not None
            data["provider_source"] = registry.source_of(w.kind)
            data["fingerprint"] = str(w.provider_state.get("fingerprint", ""))[:12]
            data["last_poll"] = w.last_poll
            rows.append(data)
        return rows

    def updates(self, watcher_id: str = "", limit: int = 20) -> list[dict[str, Any]]:
        """Recent detected changes, newest first, optionally filtered by watcher."""
        limit = max(1, min(int(limit), 100))
        watchers = (
            [self._watchers[watcher_id]]
            if watcher_id and watcher_id in self._watchers
            else []
            if watcher_id
            else list(self._watchers.values())
        )
        rows: list[dict[str, Any]] = []
        for w in watchers:
            for entry in w.changes:
                rows.append(
                    {
                        "watcher_id": w.id,
                        "name": w.name,
                        "target": w.target,
                        "kind": w.kind,
                        "at": float(entry.get("at", 0.0)),
                        "summary": str(entry.get("summary", "")),
                    }
                )
        rows.sort(key=lambda row: row["at"], reverse=True)
        return rows[:limit]

    # ---- polling ---------------------------------------------------------

    def resume(self) -> None:
        """Start polling persisted watchers when not already running."""
        if not self._watchers or (self._task is not None and not self._task.done()):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._task = loop.create_task(self._run())

    async def check(self, watcher_id: str = "") -> list[dict[str, Any]]:
        """Poll one watcher (or every watcher) now, bypassing the interval."""
        targets = (
            [self._watchers[watcher_id]]
            if watcher_id and watcher_id in self._watchers
            else []
            if watcher_id
            else list(self._watchers.values())
        )
        results = []
        for w in targets:
            results.append(await self._poll(w))
        return results

    async def _run(self) -> None:
        while self._watchers:
            now = time.monotonic()
            for w in list(self._watchers.values()):
                if now - w.last_poll >= w.interval:
                    with contextlib.suppress(Exception):
                        await self._poll(w)
            await asyncio.sleep(
                min(
                    MIN_INTERVAL,
                    max(
                        (
                            min(w.interval for w in self._watchers.values())
                            if self._watchers
                            else MIN_INTERVAL
                        ),
                        1.0,
                    ),
                )
            )

    def _record_failure(self, w: _Watcher, message: str) -> dict[str, Any]:
        w.last_poll = time.monotonic()
        w.last_error = str(message)[:500]
        w.failures += 1
        self._save()
        logger.debug("watch poll failed for {} ({}): {}", w.kind, w.target, w.last_error)
        return {"id": w.id, "status": "error", "error": w.last_error}

    async def _poll(self, w: _Watcher) -> dict[str, Any]:
        provider = get_watch_provider_registry().get(w.kind)
        if provider is None:
            return self._record_failure(w, f"provider unavailable: {w.kind}")
        try:
            observation = await provider.poll(
                target=w.target,
                params=dict(w.params),
                state=dict(w.provider_state),
            )
            if not observation or not str(observation.fingerprint or ""):
                raise RuntimeError("provider returned no fingerprint")
        except Exception as exc:
            return self._record_failure(w, str(exc) or exc.__class__.__name__)
        w.last_poll = time.monotonic()
        w.last_success = time.time()
        w.last_error = ""
        w.failures = 0
        previous = str(w.provider_state.get("fingerprint") or "")
        next_state = dict(observation.state or {})
        next_state["fingerprint"] = str(observation.fingerprint)
        w.provider_state = next_state
        status = "ok"
        if previous and next_state["fingerprint"] != previous:
            self._emit_changed(w, str(observation.summary or "content changed"))
            status = "changed"
        elif not previous:
            status = "baseline"
        self._save()
        return {"id": w.id, "status": status}

    def _emit_changed(self, w: _Watcher, summary: str) -> None:
        snippet = summary[:_MAX_SNIPPET]
        logger.info("{} changed: {}", w.name or w.target, snippet)
        w.changes.append({"at": time.time(), "summary": snippet})
        del w.changes[:-20]
        registry = get_watch_provider_registry()
        source = registry.source_of(w.kind) or "content_watch"
        get_shared_registry().publish(
            SimpleNamespace(
                kind="content_changed",
                payload={
                    "watcher_id": w.id,
                    "kind": w.kind,
                    "target": w.target,
                    "name": w.name,
                    "source": source,
                    "summary": snippet,
                    "notify_policy": w.notify_policy,
                },
            )
        )

    async def aclose(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


_ENGINE: ContentWatchEngine | None = None


def get_engine() -> ContentWatchEngine:
    """Process-wide engine; store lives under the logical ``content_watch`` namespace."""
    global _ENGINE
    ensure_builtin_watch_providers()
    if _ENGINE is None:
        store = storage_key("content_watch", "watchers.json")
        _ENGINE = ContentWatchEngine(store_path=store)
    else:
        register_watch_service(_ENGINE)
    return _ENGINE
