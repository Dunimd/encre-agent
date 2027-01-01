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

from __future__ import annotations

import json

import pytest

import encre.builtin_plugins.content_watch.engine as cw_engine
from encre.builtin_plugins.content_watch.engine import ContentWatchEngine, _Watcher
from encre.events.ledger import EventSourcedBus
from encre.pluginapi.watch import WatchObservation, WatchProvider
from encre.triggers import get_shared_registry, reset_shared_registry
from encre.watch import reset_watch_provider_registry


@pytest.fixture(autouse=True)
def _reset_shared_registry():
    reset_shared_registry()
    reset_watch_provider_registry()
    try:
        yield
    finally:
        reset_shared_registry()
        reset_watch_provider_registry()


async def _no_poll(_watcher: _Watcher) -> None:
    return None


def _bind_store(monkeypatch, tmp_path) -> None:
    target = tmp_path / "watchers.json"

    def _exists(_key: str) -> bool:
        return target.exists()

    def _read(_key: str, default=None):
        if target.exists():
            return json.loads(target.read_text(encoding="utf-8"))
        return default

    def _write(_key: str, data) -> None:
        target.write_text(json.dumps(data), encoding="utf-8")

    monkeypatch.setattr(cw_engine, "key_exists", _exists)
    monkeypatch.setattr(cw_engine, "read_json", _read)
    monkeypatch.setattr(cw_engine, "write_json", _write)


@pytest.mark.asyncio
async def test_add_dedup_list_remove_persists(tmp_path, monkeypatch) -> None:
    reset_shared_registry()
    reset_watch_provider_registry()
    _bind_store(monkeypatch, tmp_path)
    engine = ContentWatchEngine(store_path="watchers.json")
    monkeypatch.setattr(engine, "_poll", _no_poll)

    first = await engine.add("url_diff", "https://example.test/page", interval=60)
    assert first["status"] == "added"
    dup = await engine.add("url_diff", "https://example.test/page", interval=60)
    assert dup["status"] == "exists" and dup["id"] == first["id"]
    assert [row["id"] for row in engine.list()] == [first["id"]]

    removed = await engine.remove(first["id"])
    assert removed == {
        "status": "removed",
        "id": first["id"],
        "target": "https://example.test/page",
    }
    assert engine.list() == []
    await engine.aclose()


@pytest.mark.asyncio
async def test_resume_starts_polling_persisted_watchers(tmp_path, monkeypatch) -> None:
    reset_shared_registry()
    reset_watch_provider_registry()
    _bind_store(monkeypatch, tmp_path)
    store = "watchers.json"
    first = ContentWatchEngine(store_path=store)
    monkeypatch.setattr(first, "_poll", _no_poll)
    await first.add("rss", "https://example.test/feed.xml", interval=60)
    await first.aclose()

    reset_shared_registry()
    reset_watch_provider_registry()
    second = ContentWatchEngine(store_path=store)
    monkeypatch.setattr(second, "_poll", _no_poll)
    second.resume()
    assert second._task is not None
    assert len(second.list()) == 1
    await second.aclose()


def test_emit_changed_publishes_event_to_attached_bus() -> None:
    reset_shared_registry()
    reset_watch_provider_registry()
    bus = EventSourcedBus(persist=False)
    registry = get_shared_registry()
    registry.attach_bus(bus)
    seen: list = []
    registry.subscribe_kinds(
        owner="test.content_watch",
        kinds="content_changed",
        handler=lambda event: seen.append(event),
        bus=bus,
    )
    engine = ContentWatchEngine(store_path=None)
    watcher = _Watcher(
        id="w1",
        kind="url_diff",
        target="https://example.test/page",
        interval=300.0,
        notify_policy="on_change",
        name="page",
    )
    engine._watchers[watcher.id] = watcher
    engine._emit_changed(watcher, "page content changed")
    assert len(seen) == 1
    assert seen[0].kind == "content_changed"
    assert seen[0].payload["watcher_id"] == "w1"
    assert seen[0].payload["target"] == "https://example.test/page"
    rows = engine.updates()
    assert [(r["watcher_id"], r["summary"]) for r in rows] == [("w1", "page content changed")]
    engine._emit_changed(watcher, "second change")
    assert [r["summary"] for r in engine.updates(limit=1)] == ["second change"]
    assert len(_Watcher.from_dict(watcher.to_dict()).changes) == 2


@pytest.mark.asyncio
async def test_tool_updates_action_surfaces_recorded_changes(monkeypatch) -> None:
    import encre.builtin_plugins.content_watch.tool as cw_tool

    reset_watch_provider_registry()
    engine = ContentWatchEngine(store_path=None)
    monkeypatch.setattr(engine, "_poll", _no_poll)
    watcher = _Watcher(
        id="w2",
        kind="rss",
        target="https://example.test/feed.xml",
        interval=300.0,
        notify_policy="on_change",
        name="feed",
    )
    engine._watchers[watcher.id] = watcher
    engine._emit_changed(watcher, "1 new item(s): hello")
    monkeypatch.setattr(cw_tool, "get_engine", lambda: engine)
    try:
        text = await cw_tool._content_watch_execute(action="updates", watcher_id="w2", limit=5)
        assert "Recent content updates:" in text
        assert "hello" in text
    finally:
        await engine.aclose()


class _CountingProvider(WatchProvider):
    kind = "test_counter"
    label = "Test counter"
    description = "Counting provider used by tests."

    def __init__(self) -> None:
        self.calls = 0

    async def poll(self, *, target, params, state):
        self.calls += 1
        return WatchObservation(
            fingerprint=str(self.calls),
            summary=f"seen {self.calls}",
            state={"calls": self.calls},
        )


def test_legacy_watcher_store_migrates_to_generic_fields() -> None:
    watcher = _Watcher.from_dict(
        {
            "id": "old1",
            "kind": "url_diff",
            "url": "https://example.test/old",
            "interval": 120,
            "notify_policy": "on_change",
            "name": "old",
            "last_hash": "abc123",
            "last_seen_ids": [],
        }
    )
    assert watcher.target == "https://example.test/old"
    assert watcher.provider_state == {"fingerprint": "abc123"}
    rss = _Watcher.from_dict(
        {
            "id": "old2",
            "kind": "rss",
            "url": "https://example.test/feed",
            "last_seen_ids": ["a", "b"],
        }
    )
    assert rss.provider_state == {"seen_ids": ["a", "b"]}


@pytest.mark.asyncio
async def test_plugin_provider_polls_and_removal_marks_unavailable() -> None:
    reset_shared_registry()
    reset_watch_provider_registry()
    provider = _CountingProvider()
    from encre.watch import get_watch_provider_registry

    undo = get_watch_provider_registry().register(provider, source="test-plugin")
    engine = ContentWatchEngine(store_path=None)
    added = await engine.add("test_counter", "anything", {"x": 1}, interval=60)
    assert added["status"] == "added"
    first = await engine.check(added["id"])
    assert first[0]["status"] == "baseline"
    second = await engine.check(added["id"])
    assert second[0]["status"] == "changed"
    assert engine.updates()[0]["target"] == "anything"
    assert engine.providers()
    assert any(
        p["kind"] == "test_counter" and p["source"] == "test-plugin" for p in engine.providers()
    )
    undo()
    after = await engine.check(added["id"])
    assert after[0]["status"] == "error"
    assert "provider unavailable" in after[0]["error"]
    row = engine.list()[0]
    assert row["provider_available"] is False
    await engine.aclose()


def test_context_watch_providers_registers_and_undoes() -> None:
    from types import SimpleNamespace

    from encre.plugins.context import build_context
    from encre.watch import get_watch_provider_registry

    reset_watch_provider_registry()

    class _Host:
        def plugin_register_watch_provider(self, provider, source=""):
            return get_watch_provider_registry().register(provider, source=source)

    ctx = build_context(
        "ea-tool-test",
        {"watch_providers": _Host()},
        manifest=SimpleNamespace(tier="mandatory", name="ea-tool-test"),
    )
    provider = _CountingProvider()
    undo = ctx.watch_providers.register(provider)
    assert get_watch_provider_registry().get("test_counter") is provider
    assert get_watch_provider_registry().source_of("test_counter") == "ea-tool-test"
    undo()
    assert get_watch_provider_registry().get("test_counter") is None


def test_builtin_templates_cover_categories_and_providers_contribute() -> None:
    from encre.watch import (
        WatchTemplate,
        get_watch_provider_registry,
    )

    reset_watch_provider_registry()

    class _TemplatedProvider(WatchProvider):
        kind = "test_tpl"
        label = "Templated"
        templates = (
            WatchTemplate(
                id="test-preset",
                label="Test preset",
                category="automation",
                target="https://example.test/feed",
                params={"scope": "all"},
                interval=1200.0,
                notify_policy="always",
                tags=("test",),
            ),
            WatchTemplate(id="test-preset", label="Duplicate"),
        )

    registry = get_watch_provider_registry()
    registry.register(_TemplatedProvider(), source="test-plugin")
    # Builtin providers register lazily when the engine initialises.
    engine = ContentWatchEngine(store_path=None)
    rows = engine.templates()
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))
    for expected in (
        "webpage-watch",
        "rss-huggingface-blog",
        "rss-arxiv-cs-ai",
        "rss-smashing-magazine",
        "rss-home-assistant",
        "rss-highsnobiety",
        "test-preset",
    ):
        assert expected in ids
    categories = {row["category"] for row in rows}
    assert {"ai", "research", "design", "fashion", "automation", "web"} <= categories
    preset = registry.template("test-preset")
    assert preset is not None
    assert preset["kind"] == "test_tpl"
    assert preset["target"] == "https://example.test/feed"
    assert preset["interval"] == 1200.0
    assert registry.template("missing-template") is None


@pytest.mark.asyncio
async def test_add_from_template_resolves_defaults_and_allows_overrides(
    tmp_path, monkeypatch
) -> None:
    reset_shared_registry()
    reset_watch_provider_registry()
    _bind_store(monkeypatch, tmp_path)
    engine = ContentWatchEngine(store_path=None)
    monkeypatch.setattr(engine, "_poll", _no_poll)

    added = await engine.add(template_id="rss-arxiv-cs-ai")
    assert added["status"] == "added"
    assert added["kind"] == "rss"
    assert added["target"] == "https://export.arxiv.org/rss/cs.AI"
    assert added["template_id"] == "rss-arxiv-cs-ai"
    assert added["name"] == "arXiv cs.AI"
    assert added["notify_policy"] == "on_change"
    assert added["interval"] == 3600.0

    overridden = await engine.add(
        template_id="webpage-watch",
        target="https://example.test/page",
        interval=90,
        notify_policy="always",
        name="My page",
    )
    assert overridden["kind"] == "url_diff"
    assert overridden["name"] == "My page"
    assert overridden["notify_policy"] == "always"
    assert overridden["interval"] == 90.0

    with pytest.raises(ValueError, match="unknown watch template"):
        await engine.add(template_id="no-such-template")

    # A target-less template still validates the provider's target requirement.
    with pytest.raises(ValueError, match="target is required"):
        await engine.add(
            "url_diff",
            "",
            template_id="webpage-watch",
        )
    await engine.aclose()
