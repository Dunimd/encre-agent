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

"""Product-layer consumption of PromptCacheReported: frame + session metadata."""

import asyncio
from types import SimpleNamespace

from encre.events.lifecycle import PromptCacheReported
from encre_agent.protocol.handlers.events import EventDispatchMixin


class _FakeManager:
    def __init__(self) -> None:
        self.marked: list[str | None] = []
        self.saved: list[object] = []

    def mark_session_event(self, sid: str | None) -> None:
        self.marked.append(sid)

    def _schedule_save(self, info: object) -> None:
        self.saved.append(info)


class _Handler(EventDispatchMixin):
    def __init__(self) -> None:
        self._manager = _FakeManager()
        self.sent: list[tuple[str, dict]] = []

    async def _send(self, ws, name: str, **payload) -> None:
        self.sent.append((name, payload))


def _report() -> PromptCacheReported:
    return PromptCacheReported(
        session_id="session-pc",
        turn=4,
        model="claude-sonnet",
        prompt_tokens_total=53000,
        cache_read_tokens=50000,
        cache_creation_tokens=2000,
        hit_rate=0.9434,
        prefix_hash="deadbeef",
        first_changed_index=1,
        changed_kind="message",
        tools_changed=False,
        source_fields=(
            "input_tokens",
            "input_tokens_total",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        ),
        first_changed_label="message[0]",
        first_changed_section="## Current Date",
        first_changed_block_index=1,
        cache_invalidated=True,
        cache_boundary_breached=True,
        stable_segments=1,
        segment_count=3,
        total_bytes=4096,
        cache_read_source="cache_read_input_tokens",
        cache_write_source="cache_creation_input_tokens",
        cumulative_hit_rate=0.9,
        cumulative_requests=4,
        cumulative_prompt_tokens_total=200000,
        cumulative_cache_read_tokens=180000,
        cumulative_cache_creation_tokens=8000,
    )


def test_prompt_cache_report_sends_frame_and_persists_session_metadata():
    handler = _Handler()
    session = SimpleNamespace(id="session-pc", metadata={})
    info = SimpleNamespace(
        session_id="session-pc",
        agent=SimpleNamespace(session=session),
    )
    asyncio.run(handler._dispatch_event(object(), info, _report()))
    assert handler._manager.marked == ["session-pc"]
    assert handler.sent and handler.sent[0][0] == "prompt_cache"
    payload = handler.sent[0][1]
    assert payload["session_id"] == "session-pc"
    assert payload["first_changed_section"] == "## Current Date"
    assert payload["cache_boundary_breached"] is True
    assert payload["hit_rate"] == 0.9434
    persisted = session.metadata["prompt_cache"]
    assert persisted["first_changed_section"] == "## Current Date"
    assert persisted["cache_read_source"] == "cache_read_input_tokens"
    assert handler._manager.saved == [info]
    hydrated = handler.prompt_cache_payload(info)
    assert hydrated is not None
    assert hydrated["hit_rate"] == 0.9434
    assert hydrated["cumulative_requests"] == 4
    assert hydrated is not persisted
    assert handler.prompt_cache_payload(None) is None
