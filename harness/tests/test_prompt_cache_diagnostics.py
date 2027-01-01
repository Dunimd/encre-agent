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

"""Prompt-cache diagnostics: system-block diagnosis, provider mapping, wire and telemetry."""

import pytest

from encre.events.ledger import EventSourcedBus
from encre.events.lifecycle import PromptCacheReported
from encre.events.wire import project_event
from encre.loop.context_cache import PromptPrefixDiagnostics
from encre.loop.phases.model_phase import ModelTurnMixin
from encre.telemetry import EncreTelemetry, TelemetrySubscriber

_SYSTEM_PROMPT = """## Identity
You are Encre Agent.

## Current Date
Today is 2026-12-30.

## Session Rules
Unknown old rules.

__PROMPT_CACHE_BOUNDARY__

## Frozen Append
appended instruction
"""


def test_system_prompt_dynamic_block_drift_is_located_to_its_section():
    diag = PromptPrefixDiagnostics()
    tools = [{"name": "read_file"}]
    first = diag.before_request([{"role": "system", "content": _SYSTEM_PROMPT}], tools)
    assert first["changed_kind"] == "initial"
    stable = diag.before_request([{"role": "system", "content": _SYSTEM_PROMPT}], tools)
    assert stable["changed_kind"] == "none"
    assert stable["first_changed_section"] == ""
    assert stable["cache_boundary_breached"] is False

    # A dynamic block drifting before the cache boundary breaks the cached prefix
    # and is reported at its own heading, not at the whole system message.
    drifted = _SYSTEM_PROMPT.replace(
        "__PROMPT_CACHE_BOUNDARY__",
        "## Dynamic Context\nstage=1\n\n__PROMPT_CACHE_BOUNDARY__",
    )
    breach = diag.before_request([{"role": "system", "content": drifted}], tools)
    assert breach["changed_kind"] == "message"
    assert breach["first_changed_label"] == "message[0]"
    assert breach["first_changed_section"] == "## Dynamic Context"
    assert breach["first_changed_block_index"] == 3
    assert breach["cache_invalidated"] is True
    assert breach["cache_boundary_breached"] is True

    # Blocks appended after the boundary do not break the cached prefix, but
    # still locate the changed system-prompt section precisely.
    appended = drifted.replace("appended instruction", "updated appended instruction")
    after = diag.before_request([{"role": "system", "content": appended}], tools)
    assert after["changed_kind"] == "message"
    assert after["first_changed_section"] == "## Frozen Append"
    assert after["cache_invalidated"] is True
    assert after["cache_boundary_breached"] is False


@pytest.mark.parametrize(
    ("provider", "raw_usage", "expected_rate", "read_source", "write_source"),
    [
        (
            "anthropic",
            {
                "input_tokens": 1000,
                "output_tokens": 200,
                "cache_read_input_tokens": 50000,
                "cache_creation_input_tokens": 2000,
            },
            0.9434,
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        ),
        (
            "openai",
            {
                "prompt_tokens": 10000,
                "completion_tokens": 500,
                "total_tokens": 10500,
                "prompt_tokens_details": {
                    "cached_tokens": 8000,
                    "cache_write_tokens": 300,
                },
            },
            0.8,
            "prompt_tokens_details.cached_tokens",
            "prompt_tokens_details.cache_write_tokens",
        ),
        (
            "deepseek",
            {
                "prompt_tokens": 10000,
                "completion_tokens": 100,
                "prompt_cache_hit_tokens": 7000,
                "prompt_cache_miss_tokens": 3000,
                "prompt_tokens_details": {"cached_tokens": 7000},
            },
            0.7,
            "prompt_cache_hit_tokens",
            "",
        ),
        (
            "google",
            {
                "input_tokens": 4000,
                "output_tokens": 50,
                "cachedContentTokenCount": 3000,
            },
            0.75,
            "cachedContentTokenCount",
            "",
        ),
    ],
)
def test_provider_usage_cache_fields_produce_real_hit_rates(
    provider, raw_usage, expected_rate, read_source, write_source
):
    diag = PromptPrefixDiagnostics()
    report = diag.record_usage(raw_usage, model=f"{provider}-model", turn=1)
    assert report["hit_rate"] == pytest.approx(expected_rate, abs=1e-4)
    assert report["model"] == f"{provider}-model"
    assert report["cache_read_source"] == read_source
    assert report["cache_write_source"] == write_source
    assert "cache_read_input_tokens" in report["source_fields"]
    assert "input_tokens_total" in report["source_fields"]


class _CollectingStream:
    def __init__(self) -> None:
        self.events: list[PromptCacheReported] = []

    def publish(self, event: PromptCacheReported) -> None:
        self.events.append(event)


class _FakeSession:
    id = "session-pc"
    turn_count = 3
    metadata: dict = {}


class _FakeBackend:
    model = "claude-sonnet"


class _FakeConfig:
    model = "claude-sonnet"


class _PhaseSubject(ModelTurnMixin):
    def __init__(self, diag: PromptPrefixDiagnostics, stream: _CollectingStream) -> None:
        self._prompt_cache_diag = diag
        self.event_stream = stream
        self.backend = _FakeBackend()
        self.config = _FakeConfig()
        self.session = _FakeSession()


def test_phase_emits_cache_report_to_stream_and_wire():
    diag = PromptPrefixDiagnostics()
    diag.before_request([{"role": "system", "content": _SYSTEM_PROMPT}], [])
    changed = _SYSTEM_PROMPT.replace("Today is 2026-12-30.", "Today is 2026-12-31.")
    diag.before_request([{"role": "system", "content": changed}], [])
    stream = _CollectingStream()
    subject = _PhaseSubject(diag, stream)
    report = subject._emit_prompt_cache_report(
        {
            "input_tokens": 1000,
            "output_tokens": 200,
            "cache_read_input_tokens": 50000,
            "cache_creation_input_tokens": 2000,
        },
        estimated_tokens=1200,
    )
    assert report is not None
    assert stream.events == [report]
    assert report.session_id == "session-pc"
    assert report.turn == 3
    assert report.first_changed_section == "## Current Date"
    assert report.cache_boundary_breached is True
    assert report.cache_read_source == "cache_read_input_tokens"
    assert report.cumulative_requests == 1
    assert report.cumulative_hit_rate == pytest.approx(0.9434, abs=1e-4)

    frame = project_event(report, session_id="session-pc")
    assert frame is not None
    assert frame.name == "prompt_cache"
    assert frame.payload["session_id"] == "session-pc"
    assert frame.payload["first_changed_section"] == "## Current Date"
    assert frame.payload["cache_boundary_breached"] is True
    assert frame.payload["cache_read_source"] == "cache_read_input_tokens"
    assert frame.payload["hit_rate"] == pytest.approx(0.9434, abs=1e-4)


def test_prompt_cache_lifecycle_event_reaches_telemetry(monkeypatch):
    recorder = EncreTelemetry(enabled=True, session_id="session-pc")
    monkeypatch.setattr(recorder, "_write_jsonl", lambda record: None)
    bus = EventSourcedBus("prompt-cache-bus", persist=False)
    subscriber = TelemetrySubscriber(recorder)
    subscriber.attach(bus)
    report = PromptCacheReported(
        session_id="session-pc",
        turn=2,
        model="claude-sonnet",
        prompt_tokens_total=53000,
        cache_read_tokens=50000,
        cache_creation_tokens=2000,
        hit_rate=0.9434,
        prefix_hash="abc123",
        first_changed_index=1,
        changed_kind="message",
        tools_changed=False,
        first_changed_section="## Current Date",
        cache_boundary_breached=True,
        cache_read_source="cache_read_input_tokens",
        cumulative_hit_rate=0.9,
        cumulative_requests=2,
    )
    bus.publish(
        f"lifecycle:{PromptCacheReported.__name__}",
        session_id="session-pc",
        payload={"event": report},
    )
    assert len(recorder.prompt_cache_reports) == 1
    entry = recorder.prompt_cache_reports[0]
    assert entry["event"] == "prompt_cache"
    assert entry["hit_rate"] == pytest.approx(0.9434)
    assert entry["first_changed_section"] == "## Current Date"
    assert entry["cache_read_source"] == "cache_read_input_tokens"
    summary = recorder.get_summary()
    assert summary["prompt_cache_requests"] == 1
    assert summary["prompt_cache"]["hit_rate"] == pytest.approx(0.9434)
    subscriber.detach()
    bus.publish(
        f"lifecycle:{PromptCacheReported.__name__}",
        session_id="session-pc",
        payload={"event": report},
    )
    assert len(recorder.prompt_cache_reports) == 1
