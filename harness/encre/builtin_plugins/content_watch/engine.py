#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """Content-watch subscriptions: let the agent (or any embedder) watch an
external source and fire when it changes.

Kinds:

* ``url_diff``   -- poll a URL; fire when the normalised text hash changes.
* ``rss``        -- poll an RSS/Atom feed; fire when a new item appears.

Every watcher is a :class:`encre.triggers.Subscription` (source CONTENT,
action WAKE_AGENT) registered through the shared registry — one logical
watcher per ``(owner, url, kind)`` key, never wired twice.  Change events
are published as ``content_changed`` with the watcher's notify policy, so
"tell me only when it actually changed" is the default behaviour, not a
special case.
"""


import asyncio
import contextlib
import hashlib
import re
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from encre.pluginapi.system import get_logger
from encre.pluginapi.storage import key_exists, read_json, storage_key, write_json
from encre.pluginapi.triggers import (
    Action,
    NotifyPolicy,
    Subscription,
    TriggerSource,
    get_shared_registry,
)
from encre.pluginapi.web import request

logger = get_logger(__name__)

DEFAULT_INTERVAL = 300.0
MIN_INTERVAL = 30.0
_MAX_SNIPPET = 600
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _normalise(html: str) -> str:
    """Strip tags/whitespace so cosmetic markup churn is not a 'change'."""
    text = _TAG_RE.sub(" ", html)
    return _WS_RE.sub(" ", text).strip()


@dataclass
class _Watcher:
    """One content subscription, persisted across restarts."""

    id: str
    kind: str          # url_diff | rss
    url: str
    interval: float
    notify_policy: str
    name: str
    last_hash: str = ""
    last_poll: float = 0.0
    last_seen_ids: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "url": self.url,
            "interval": self.interval,
            "notify_policy": self.notify_policy,
            "name": self.name,
            "last_hash": self.last_hash,
            "last_seen_ids": self.last_seen_ids[-20:],
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "_Watcher":
        return cls(
            id=data["id"],
            kind=data["kind"],
            url=data["url"],
            interval=data.get("interval", DEFAULT_INTERVAL),
            notify_policy=data.get("notify_policy", "on_change"),
            name=data.get("name", ""),
            last_hash=data.get("last_hash", ""),
            last_seen_ids=list(data.get("last_seen_ids", [])),
            created_at=data.get("created_at", time.time()),
        )


class ContentWatchEngine:
    """Registry-backed poller for external content subscriptions."""

    def __init__(self, store_path: str | None = None) -> None:
        self._watchers: dict[str, _Watcher] = {}
        self._store_path = str(store_path) if store_path else None
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        if self._store_path is not None and key_exists(self._store_path):
            self._load()

    # ---- persistence -----------------------------------------------------

    def _load(self) -> None:
        try:
            data = read_json(self._store_path, default=None)
            if not isinstance(data, dict):
                return
            for item in data.get("watchers", []):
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

    # ---- CRUD ------------------------------------------------------------

    async def add(
        self,
        kind: str,
        url: str,
        *,
        name: str = "",
        interval: float = DEFAULT_INTERVAL,
        notify_policy: str = "on_change",
    ) -> dict[str, Any]:
        if kind not in ("url_diff", "rss"):
            raise ValueError(f"unsupported watch kind: {kind}")
        interval = max(float(interval), MIN_INTERVAL)
        try:
            NotifyPolicy(notify_policy)
        except ValueError:
            notify_policy = "on_change"
        async with self._lock:
            for existing in self._watchers.values():
                if existing.url == url and existing.kind == kind:
                    return {"status": "exists", "id": existing.id,
                            "name": existing.name, "url": existing.url}
            w = _Watcher(
                id=uuid.uuid4().hex[:10],
                kind=kind,
                url=url,
                interval=interval,
                notify_policy=notify_policy,
                name=name or url[:80],
            )
            self._watchers[w.id] = w
            self._register_subscription(w)
            self._save()
        self._ensure_loop()
        return {"status": "added", "id": w.id, "name": w.name, "url": w.url}

    async def remove(self, watcher_id: str) -> dict[str, Any]:
        async with self._lock:
            w = self._watchers.pop(watcher_id, None)
            if w is None:
                return {"status": "not_found", "id": watcher_id}
            self._save()
        return {"status": "removed", "id": watcher_id, "url": w.url}

    def list(self) -> list[dict[str, Any]]:
        return [
            {**w.to_dict(), "last_hash": w.last_hash[:12]}
            for w in self._watchers.values()
        ]

    def _register_subscription(self, w: _Watcher) -> None:
        get_shared_registry().register(
            Subscription(
                owner="builtin.content_watch",
                source=TriggerSource.CONTENT,
                kinds=("content_changed",),
                action=Action.WAKE_AGENT,
                name=w.name or w.url[:80],
                notify_policy=NotifyPolicy(w.notify_policy),
                metadata={"watcher_id": w.id, "kind": w.kind, "url": w.url},
            ),
            lambda event: None,  # publisher-side marker; routing is by event kind
        )

    # ---- polling ---------------------------------------------------------

    def _ensure_loop(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        while self._watchers:
            now = time.monotonic()
            for w in list(self._watchers.values()):
                if now - w.last_poll >= w.interval:
                    with contextlib.suppress(Exception):
                        await self._poll(w)
            await asyncio.sleep(min(MIN_INTERVAL, max(
                (min(w.interval for w in self._watchers.values()) if self._watchers
                 else MIN_INTERVAL), 1.0)))

    async def _poll(self, w: _Watcher) -> None:
        try:
            resp = await request(
                "GET",
                w.url,
                timeout=20.0,
                headers={"User-Agent": "EncreAgent-ContentWatch/0.5"},
            )
            if resp.status >= 400:
                raise RuntimeError(f"HTTP {resp.status}")
        except Exception as exc:
            logger.debug("fetch failed for {}: {}", w.url, exc)
            w.last_poll = time.monotonic()
            return
        w.last_poll = time.monotonic()
        if w.kind == "url_diff":
            await self._poll_url_diff(w, resp.text)
        else:
            await self._poll_rss(w, resp.text)

    async def _poll_url_diff(self, w: _Watcher, body: str) -> None:
        digest = hashlib.sha256(_normalise(body).encode("utf-8")).hexdigest()
        prev = w.last_hash
        w.last_hash = digest
        if prev and digest != prev:
            self._emit_changed(w, "page content changed")
        elif not prev:
            w.last_hash = digest  # baseline; first observation is not a change
        self._save()

    async def _poll_rss(self, w: _Watcher, body: str) -> None:
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            return
        items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        ids: list[str] = []
        titles: dict[str, str] = {}
        for item in items:
            guid_el = item.find("guid") or item.find("{http://www.w3.org/2005/Atom}id")
            title_el = item.find("title") or item.find("{http://www.w3.org/2005/Atom}title")
            item_id = (guid_el.text or "") if guid_el is not None else ""
            if not item_id and title_el is not None and title_el.text:
                item_id = title_el.text.strip()
            if item_id:
                ids.append(item_id)
                titles[item_id] = (title_el.text or "").strip() if title_el is not None else ""
        fresh = [i for i in ids if i not in w.last_seen_ids]
        if w.last_seen_ids and fresh:
            new_titles = [titles.get(i, i) for i in fresh[:3]]
            self._emit_changed(w, f"{len(fresh)} new item(s): " + "; ".join(new_titles))
        w.last_seen_ids = ids[:20]
        self._save()

    def _emit_changed(self, w: _Watcher, summary: str) -> None:
        snippet = summary[:_MAX_SNIPPET]
        logger.info("{} changed: {}", w.name or w.url, snippet)
        get_shared_registry().publish(
            "content_changed",
            {
                "watcher_id": w.id,
                "kind": w.kind,
                "url": w.url,
                "name": w.name,
                "summary": snippet,
                "notify_policy": w.notify_policy,
            },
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
    if _ENGINE is None:
        store = storage_key("content_watch", "watchers.json")
        _ENGINE = ContentWatchEngine(store_path=store)
    return _ENGINE
