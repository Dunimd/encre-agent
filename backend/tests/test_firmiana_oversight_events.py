#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Event-driven Firmiana oversight: session activity feed, dedup and wake."""

from types import SimpleNamespace
from typing import Any

import pytest

import encre_agent.firmiana.oversight as oversight_mod
from encre_agent.server.session_manager import SessionManager, SessionState


def _reset_oversight() -> None:
    oversight_mod.set_session_snapshot_provider(None)
    oversight_mod.set_wake_callback(None)
    with oversight_mod._provider_lock:
        oversight_mod._latest_event_seq = 0
        oversight_mod._latest_event_reason = ""
        oversight_mod._latest_event_at = 0.0
        oversight_mod._event_journal.clear()
        oversight_mod._session_signatures.clear()


@pytest.fixture(autouse=True)
def _clean_oversight():
    _reset_oversight()
    try:
        yield
    finally:
        _reset_oversight()


def test_session_activity_records_journal_dedups_and_wakes() -> None:
    row: dict[str, Any] = {
        "session_id": "s-1",
        "name": "Build task",
        "state": "running",
        "message_count": 2,
        "goal": None,
    }
    oversight_mod.set_session_snapshot_provider(lambda: [dict(row)])
    wakes: list[int] = []
    oversight_mod.set_wake_callback(lambda: wakes.append(1))

    seq = oversight_mod.notify_session_activity("s-1", "state:running")
    assert seq > 0
    assert wakes == [1]
    events = oversight_mod.recent_session_events(limit=5)
    assert len(events) == 1
    assert events[0]["session_id"] == "s-1"
    assert events[0]["reason"] == "state:running"
    assert events[0]["state"] == "running"

    # The same state/message/goal signature is not a new signal.
    assert oversight_mod.notify_session_activity("s-1", "duplicate") == seq
    assert wakes == [1]

    # A state change and a goal update are new signals.
    row["state"] = "awaiting_approval"
    seq2 = oversight_mod.notify_session_activity("s-1", "permission_request")
    assert seq2 > seq
    row["state"] = "running"
    row["goal"] = {
        "kind": "goal",
        "title": "Ship release",
        "total": 3,
        "done": 1,
        "pending_count": 2,
        "updated_at": 123.0,
        "complete": False,
        "pending": ["test"],
        "files": [],
    }
    seq3 = oversight_mod.notify_session_activity("s-1", "plan_update")
    assert seq3 > seq2
    assert len(oversight_mod.recent_session_events(limit=10)) == 3

    # Firmiana-owned sessions never enter the other-session journal.
    assert oversight_mod.notify_session_activity("firmiana-main", "state:running") == seq3
    assert oversight_mod.notify_session_activity("firmiana-task-abc", "completed") == seq3
    assert len(oversight_mod.recent_session_events(limit=10)) == 3


def test_watch_due_carries_fresh_event_sequence() -> None:
    row = {
        "session_id": "s-1",
        "name": "Task",
        "state": "running",
        "message_count": 1,
        "goal": None,
    }
    oversight_mod.set_session_snapshot_provider(lambda: [dict(row)])
    due_running = oversight_mod.watch_due()
    assert due_running is not None and "running" in due_running["reason"]
    assert "event_seq" not in due_running
    seq = oversight_mod.notify_session_activity("s-1", "state:running")
    due = oversight_mod.watch_due()
    assert due is not None and due["due"] is True
    assert due["event_seq"] == seq
    assert "session event" in due["reason"]

    # Once the session finishes and no active work remains, a fresh completion
    # event still makes the watch due so Firmiana can react to the result.
    row["state"] = "idle"
    row["message_count"] = 3
    done_seq = oversight_mod.notify_session_activity("s-1", "completed")
    assert done_seq > seq
    due_done = oversight_mod.watch_due()
    assert due_done is not None and due_done["event_seq"] == done_seq
    assert "session event" in due_done["reason"]


class _FakeInfo:
    def __init__(self, session_id: str, state: SessionState) -> None:
        self.session_id = session_id
        self.state = state
        self.agent = SimpleNamespace(session=SimpleNamespace(metadata={}))


def test_session_manager_emits_activity_on_state_change_and_completion() -> None:
    manager = SessionManager.__new__(SessionManager)
    manager._sessions_changed_callbacks = []
    manager._session_activity_callbacks = []
    manager._dir_sessions = {}
    info = _FakeInfo("s-9", SessionState.IDLE)
    manager._sessions = {"s-9": info}
    seen: list[tuple[str, str]] = []
    manager.on_session_activity(lambda sid, reason: seen.append((sid, reason)))

    manager.set_session_state("s-9", SessionState.RUNNING)
    manager.set_session_state("s-9", SessionState.RUNNING)
    manager.set_session_state("s-9", SessionState.AWAITING_APPROVAL)
    manager.set_session_state("s-9", SessionState.IDLE)
    manager.notify_session_completed("s-9")

    assert seen == [
        ("s-9", "state:running"),
        ("s-9", "state:awaiting_approval"),
        ("s-9", "state:idle"),
        ("s-9", "completed"),
    ]


def test_briefing_includes_recent_session_events(monkeypatch) -> None:
    import encre_agent.firmiana.briefing as briefing_mod

    oversight_mod.set_session_snapshot_provider(
        lambda: [
            {
                "session_id": "s-1",
                "name": "Build task",
                "state": "running",
                "message_count": 2,
                "goal": None,
            }
        ]
    )
    oversight_mod.notify_session_activity("s-1", "state:running")
    monkeypatch.setattr(
        briefing_mod,
        "get_firmiana_goal_store",
        lambda: SimpleNamespace(list_goals=lambda status="active": []),
    )
    # Briefing is composed from real product stores; no pause flag exists.
    monkeypatch.setattr(briefing_mod, "recent_activity", lambda limit=6: [])
    monkeypatch.setattr(
        briefing_mod,
        "briefing_snapshot",
        lambda **_kwargs: {"watchers": [], "updates": []},
    )

    digest = briefing_mod.build_briefing(now=1_700_000_000.0, limit=12)
    assert digest["summary"]["session_events_recent"] == 1
    assert digest["session_events"][0]["reason"] == "state:running"
    text = briefing_mod.briefing_brief(limit=5)
    assert "Recent agent session events" in text
    assert "Build task: state:running" in text
