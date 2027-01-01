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

"""Tests for the unified Firmiana content-watch interface."""

import asyncio
import json
import time
from types import SimpleNamespace
from typing import Any

import pytest

import encre_agent.firmiana.actions as actions_mod
import encre_agent.firmiana.watch as watch_mod


class _FakeWatchService:
    def __init__(self) -> None:
        self.watchers: list[dict[str, Any]] = []
        self.update_rows: list[dict[str, Any]] = []
        self.resumed = 0
        self.add_calls: list[dict[str, Any]] = []
        self.removed: list[str] = []

    def resume(self) -> None:
        self.resumed += 1

    def providers(self) -> list[dict[str, Any]]:
        return [
            {
                "kind": "url_diff",
                "label": "Webpage diff",
                "description": "page change",
                "target_label": "url",
                "params_schema": {},
                "source": "builtin",
                "builtin": True,
            }
        ]

    def templates(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "rss-huggingface-blog",
                "kind": "rss",
                "label": "Hugging Face Blog",
                "category": "ai",
                "description": "blog feed",
                "target": "https://huggingface.co/blog/feed.xml",
                "interval": 1800.0,
                "notify_policy": "on_change",
            },
            {
                "id": "github-releases",
                "kind": "github_repo",
                "label": "GitHub releases",
                "category": "open-source",
                "description": "repo releases",
                "target": "",
                "interval": 1800.0,
                "notify_policy": "on_change",
            },
        ]

    def list(self) -> list[dict[str, Any]]:
        return [dict(w) for w in self.watchers]

    def updates(self, watcher_id: str = "", limit: int = 20) -> list[dict[str, Any]]:
        rows = [row for row in self.update_rows if not watcher_id or row.get("watcher_id") == watcher_id]
        return rows[:limit]

    async def add(
        self,
        kind: str,
        target: str,
        params: dict[str, Any] | None = None,
        *,
        template_id: str = "",
        name: str = "",
        interval: float | None = None,
        notify_policy: str = "",
    ) -> dict[str, Any]:
        self.add_calls.append(
            {
                "kind": kind,
                "target": target,
                "params": dict(params or {}),
                "template_id": template_id,
                "name": name,
                "interval": interval,
                "notify_policy": notify_policy,
            }
        )
        policy = notify_policy or "on_change"
        resolved_interval = float(interval) if interval is not None else 300.0
        row = {
            "id": "w-1",
            "kind": kind,
            "target": target,
            "params": dict(params or {}),
            "name": name or target[:80],
            "interval": resolved_interval,
            "notify_policy": policy,
            "template_id": template_id,
            "last_success": 0.0,
            "last_error": "",
            "failures": 0,
            "provider_available": True,
            "provider_source": "builtin",
        }
        self.watchers = [row]
        return {
            "status": "added",
            "id": "w-1",
            "kind": kind,
            "target": target,
            "name": row["name"],
            "template_id": template_id,
            "notify_policy": policy,
            "interval": resolved_interval,
        }

    async def remove(self, watcher_id: str) -> dict[str, Any]:
        self.removed.append(watcher_id)
        if not any(w.get("id") == watcher_id for w in self.watchers):
            return {"status": "not_found", "id": watcher_id}
        self.watchers = [w for w in self.watchers if w.get("id") != watcher_id]
        return {"status": "removed", "id": watcher_id, "target": "https://example.com"}

    async def check(self, watcher_id: str = "") -> list[dict[str, Any]]:
        return [{"id": watcher_id or "w-1", "status": "baseline"}]


def test_dispatch_watch_ops_uniform_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    service = _FakeWatchService()
    monkeypatch.setattr(watch_mod, "watch_service", lambda: service)

    providers = asyncio.run(watch_mod.dispatch_watch_op("providers"))
    assert providers["ok"] is True
    assert providers["providers"][0]["kind"] == "url_diff"

    templates = asyncio.run(watch_mod.dispatch_watch_op("templates", category="ai"))
    assert templates["ok"] is True
    assert [row["id"] for row in templates["templates"]] == ["rss-huggingface-blog"]

    from_template = asyncio.run(
        watch_mod.dispatch_watch_op("add", template_id="rss-huggingface-blog", target="https://huggingface.co/blog/feed.xml")
    )
    assert from_template["ok"] is True
    assert from_template["template_id"] == "rss-huggingface-blog"
    assert service.add_calls[-1]["template_id"] == "rss-huggingface-blog"
    assert service.add_calls[-1]["interval"] is None
    assert service.add_calls[-1]["notify_policy"] == ""
    service.watchers = []

    added = asyncio.run(
        watch_mod.dispatch_watch_op(
            "add",
            kind="url_diff",
            target="https://example.com",
            name="Example",
            interval=120,
        )
    )
    assert added == {
        "ok": True,
        "status": "added",
        "watcher_id": "w-1",
        "kind": "url_diff",
        "target": "https://example.com",
        "name": "Example",
        "notify_policy": "on_change",
        "template_id": "",
    }
    assert service.add_calls[-1]["interval"] == 120.0

    listed = asyncio.run(watch_mod.dispatch_watch_op("list"))
    assert listed["ok"] is True
    assert listed["watchers"][0]["id"] == "w-1"

    service.update_rows = [
        {
            "watcher_id": "w-1",
            "name": "Example",
            "target": "https://example.com",
            "kind": "url_diff",
            "at": 100.0,
            "summary": "changed",
        }
    ]
    updates = asyncio.run(watch_mod.dispatch_watch_op("updates", watcher_id="w-1"))
    assert updates["updates"][0]["target"] == "https://example.com"

    checked = asyncio.run(watch_mod.dispatch_watch_op("check", watcher_id="w-1"))
    assert checked == {"ok": True, "results": [{"id": "w-1", "status": "baseline"}]}

    removed = asyncio.run(watch_mod.dispatch_watch_op("remove", watcher_id="w-1"))
    assert removed["ok"] is True and removed["status"] == "removed"
    assert service.removed == ["w-1"]

    missing = asyncio.run(watch_mod.dispatch_watch_op("remove", watcher_id="w-1"))
    assert missing["ok"] is False and "no watcher" in missing["error"]

    bad = asyncio.run(watch_mod.dispatch_watch_op("bogus"))
    assert bad["ok"] is False and "op must be one of" in bad["error"]


def test_dispatch_without_service_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_mod, "watch_service", lambda: None)
    result = asyncio.run(watch_mod.dispatch_watch_op("list"))
    assert result == {"ok": False, "error": "content watch service is not available"}
    assert watch_mod.resume_watches() is False


def test_build_watch_report_filters_and_normalizes() -> None:
    event = SimpleNamespace(
        kind="content_changed",
        payload={
            "watcher_id": "w-9",
            "kind": "rss",
            "target": "https://example.com/feed",
            "name": "Feed",
            "source": "builtin",
            "summary": "new item",
            "notify_policy": "on_change",
        },
    )
    report = watch_mod.build_watch_report(event)
    assert report is not None
    assert report["kind"] == "watch_update"
    assert report["session_id"] == "firmiana-main"
    assert "Feed" in report["text"] and "https://example.com/feed" in report["text"]
    assert report["evidence"] == {
        "source": "content_watch",
        "watcher_id": "w-9",
        "target": "https://example.com/feed",
        "watch_kind": "rss",
    }
    digest = SimpleNamespace(kind="content_changed", payload={"notify_policy": "digest", "summary": "x"})
    assert watch_mod.build_watch_report(digest) is None
    empty = SimpleNamespace(kind="content_changed", payload={"notify_policy": "always", "summary": ""})
    assert watch_mod.build_watch_report(empty) is None
    assert watch_mod.build_watch_report(SimpleNamespace(kind="other", payload={})) is None


def test_subscribe_watch_changes_normalizes_events(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class _Registry:
        def subscribe_kinds(self, **kwargs: Any) -> str:
            captured.update(kwargs)
            return "token"

    import encre.triggers as triggers_mod

    monkeypatch.setattr(triggers_mod, "get_shared_registry", lambda: _Registry())
    received: list[dict[str, Any]] = []
    token = watch_mod.subscribe_watch_changes(received.append)
    assert token == "token"
    assert captured["owner"] == "firmiana.watch"
    assert captured["kinds"] == "content_changed"
    event = SimpleNamespace(
        kind="content_changed",
        payload={
            "watcher_id": "w-1",
            "target": "https://example.com",
            "summary": "changed",
            "notify_policy": "always",
        },
    )
    captured["handler"](event)
    assert len(received) == 1
    assert received[0]["kind"] == "watch_update"
    assert received[0]["evidence"]["watcher_id"] == "w-1"


def test_firmiana_watch_action_checks_authority_and_dispatches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = _FakeWatchService()
    monkeypatch.setattr(watch_mod, "watch_service", lambda: service)
    monkeypatch.setattr(actions_mod, "_host_session_allowed", lambda: True)
    grants = {"browser": False}
    audits: list[tuple[str, dict[str, Any]]] = []

    class _Authority:
        def is_granted(self, scope: str) -> bool:
            return bool(grants.get(scope))

        def audit(self, kind: str, **fields: Any) -> None:
            audits.append((kind, fields))

    monkeypatch.setattr(actions_mod, "get_firmiana_authority", lambda: _Authority())
    denied = json.loads(
        asyncio.run(actions_mod.firmiana_watch(None, {"op": "add", "watch_kind": "url_diff", "target": "https://example.com"}))
    )
    assert denied["ok"] is False and "browser" in denied["error"]
    assert audits[-1][0] == "watch_denied"

    grants["browser"] = True
    allowed = json.loads(
        asyncio.run(
            actions_mod.firmiana_watch(
                None,
                {
                    "op": "add",
                    "watch_kind": "url_diff",
                    "target": "https://example.com",
                    "watch_name": "Example",
                    "interval": "60",
                },
            )
        )
    )
    assert allowed["ok"] is True
    assert allowed["watcher_id"] == "w-1"
    assert audits[-1][0] == "watch"
    assert service.add_calls[0]["interval"] == 60.0


def test_firmiana_sessions_redirect_raw_content_watch() -> None:
    from encre_agent.firmiana.authority import session_tool_policy

    reason = session_tool_policy("firmiana-main", "content_watch")
    assert "firmiana_watch" in reason
    assert session_tool_policy("regular-session", "content_watch") == ""


def test_firmiana_watch_registered_as_manage_host_action() -> None:
    actions = actions_mod.manage_host_actions()
    assert "firmiana_watch" in actions
    spec = actions["firmiana_watch"]
    assert callable(spec["handler"])
    assert "firmiana_watch" in spec["summary"]
    assert "watch_kind" in spec["params"]
    assert "template_id" in spec["params"]
    assert "category" in spec["params"]
    op_enum = actions["firmiana_goal"]["params"]["op"]["enum"]
    for op in ("providers", "templates", "add", "remove", "check", "updates"):
        assert op in op_enum


def test_manage_dispatch_awaits_async_host_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import encre.builtin_plugins.manage.tool as manage_mod

    async def _async_handler(loop: Any, kwargs: dict[str, Any]) -> str:
        del loop, kwargs
        return "async-host-ok"

    monkeypatch.setattr(
        manage_mod,
        "_host_manage_actions",
        lambda: {"async_probe": {"handler": _async_handler}},
    )
    result = asyncio.run(manage_mod._dispatch_manage_action(SimpleNamespace(), "async_probe", {}))
    assert result == "async-host-ok"


def test_github_plugin_exposes_watch_templates(monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path

    plugin_root = Path(__file__).resolve().parents[2] / "core" / "ea_tools" / "ea-tool-github"
    monkeypatch.syspath_prepend(str(plugin_root))
    import ea_tool_github.watch as github_watch

    provider = github_watch.GitHubRepoWatchProvider()
    templates = {row.id: row for row in provider.templates}
    assert set(templates) == {"github-releases", "github-issues", "github-pulls"}
    assert {row.category for row in templates.values()} == {"open-source"}
    assert {row.params.get("scope") for row in templates.values()} == {
        "releases",
        "issues",
        "pulls",
    }
    assert all(row.target_label == "owner/repo" for row in templates.values())


def test_briefing_reads_watch_state_via_interface(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import encre_agent.firmiana.briefing as briefing_mod

    now = time.time()
    service = _FakeWatchService()
    service.watchers = [
        {
            "id": "w-1",
            "kind": "url_diff",
            "target": "https://example.com",
            "name": "Example",
            "notify_policy": "on_change",
        }
    ]
    service.update_rows = [
        {
            "watcher_id": "w-1",
            "name": "Example",
            "target": "https://example.com",
            "kind": "url_diff",
            "at": now - 10,
            "summary": "page changed",
        }
    ]
    monkeypatch.setattr(watch_mod, "watch_service", lambda: service)
    monkeypatch.setattr(
        briefing_mod,
        "get_firmiana_goal_store",
        lambda: SimpleNamespace(list_goals=lambda status="active": []),
    )
    monkeypatch.setattr(briefing_mod, "active_sessions", lambda limit=10: [])
    # Briefing is composed from real product stores; no pause flag exists.
    monkeypatch.setattr(briefing_mod, "recent_activity", lambda limit=6: [])

    digest = briefing_mod.build_briefing(now=now, limit=12)
    assert digest["summary"]["watches_active"] == 1
    assert digest["summary"]["watches_updated"] == 1
    watch_items = [item for item in digest["items"] if item["kind"] == "watch_update"]
    assert watch_items and watch_items[0]["target"] == "https://example.com"
    assert watch_items[0]["detail"] == "page changed"


def test_client_firmiana_watch_protocol_roundtrip() -> None:
    from encre_agent.server.protocol import (
        ClientFirmianaWatch,
        parse_client_message,
        serialize_server_message,
    )

    parsed = parse_client_message(
        json.dumps(
            {
                "type": "firmiana_watch",
                "op": " ADD ",
                "template_id": "RSS-HF",
                "target": " https://example.com/feed ",
                "interval": "600",
            }
        )
    )
    assert isinstance(parsed, ClientFirmianaWatch)
    assert parsed.op == "add"
    assert parsed.template_id == "rss-hf"
    assert parsed.target == "https://example.com/feed"
    assert parsed.interval == "600"

    encoded = json.loads(serialize_server_message("firmiana_watch", result={"ok": True, "watchers": []}, error=""))
    assert encoded["type"] == "firmiana_watch"
    assert encoded["result"] == {"ok": True, "watchers": []}


def test_firmiana_watch_handler_dispatches_and_audits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from encre_agent.firmiana import authority as authority_mod
    from encre_agent.protocol.handlers.firmiana import FirmianaHandlers
    from encre_agent.server.protocol import ClientFirmianaWatch

    service = _FakeWatchService()
    monkeypatch.setattr(watch_mod, "watch_service", lambda: service)
    audits: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        authority_mod,
        "get_firmiana_authority",
        lambda: SimpleNamespace(audit=lambda *args, **kwargs: audits.append((args, kwargs))),
    )
    sent: list[dict[str, Any]] = []

    async def fake_send(ws: Any, kind: str, **kwargs: Any) -> None:
        sent.append({"kind": kind, "ws": ws, **kwargs})

    handler = SimpleNamespace(_send=fake_send)
    ws = object()
    asyncio.run(
        FirmianaHandlers._h_firmiana_watch(
            handler,
            ws,
            ClientFirmianaWatch(op="add", template_id="rss-hf", target="https://x.test/feed"),
        )
    )
    assert sent and sent[-1]["kind"] == "firmiana_watch"
    assert sent[-1]["error"] == ""
    assert sent[-1]["result"]["ok"] is True
    assert "watchers" in sent[-1]["result"]
    assert "updates" in sent[-1]["result"]
    assert audits and audits[-1][0][0] == "watch_ui"
    assert audits[-1][1]["op"] == "add"
    assert audits[-1][1]["template_id"] == "rss-hf"

    asyncio.run(FirmianaHandlers._h_firmiana_watch(handler, ws, ClientFirmianaWatch(op="bogus")))
    assert sent[-1]["result"]["ok"] is False
    assert sent[-1]["error"]
