#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.

from __future__ import annotations

"""Fixture-driven SSE replay corpus for the shared stream driver.

The corpus lives in ``backend/tests/fixtures/sse_replay_cases.json`` and is
provider-agnostic: each case feeds raw SSE lines through the real
:class:`SSEStreamAdapter` and asserts the mapped frames, resource cleanup and
end-of-stream hook behaviour.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from encre.backends.stream_adapter import SSEStreamAdapter, StopStream

_FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "tests"
    / "fixtures"
    / "sse_replay_cases.json"
)
_CASES = json.loads(_FIXTURE.read_text(encoding="utf-8"))


class _FakeResponse:
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.closed = 0

    async def aiter_lines(self):
        for line in self._lines:
            yield line

    async def aclose(self) -> None:
        self.closed += 1


def _run(case: dict[str, Any], map_frame=None):
    response = _FakeResponse(case["lines"])
    ended = {"count": 0}
    first_line = {"count": 0}

    def _mapper(event_type: str, frame: dict[str, Any]):
        if map_frame is not None:
            return map_frame(event_type, frame)
        return [frame]

    def _on_end():
        ended["count"] += 1
        return ["END"]

    adapter = SSEStreamAdapter(
        response,
        _mapper,
        _on_end,
        paired_events=bool(case.get("paired_events")),
        on_first_line=lambda: first_line.__setitem__("count", first_line["count"] + 1),
    )

    async def _drain():
        return [item async for item in adapter.events()]

    frames = asyncio.run(_drain())
    return frames, response, ended, first_line


@pytest.mark.parametrize("case_name", sorted(_CASES))
def test_sse_replay_cases(case_name: str):
    case = _CASES[case_name]
    frames, response, ended, first_line = _run(case)

    expected = case.get("expected")
    if expected is not None:
        assert frames == expected + ["END"]
    else:
        assert [f for f in frames[:-1]] == case["expected_frames"]
        assert frames[-1] == "END"
    assert response.closed == 1, "the streaming response is closed exactly once"
    assert ended["count"] == 1
    assert first_line["count"] == 1


def test_strict_json_raises_on_malformed_frame():
    case = {"lines": ["data: {not-json", "data: [DONE]"], "paired_events": False}
    response = _FakeResponse(case["lines"])
    adapter = SSEStreamAdapter(
        response,
        lambda _t, f: [f],
        lambda: [],
        strict_json=True,
    )

    async def _drain():
        return [item async for item in adapter.events()]

    with pytest.raises(json.JSONDecodeError):
        asyncio.run(_drain())
    assert response.closed == 1


def test_truncated_paired_event_raises_and_closes():
    case = {"lines": ["event: content_block_delta"], "paired_events": True}
    response = _FakeResponse(case["lines"])
    ended = {"count": 0}
    adapter = SSEStreamAdapter(
        response,
        lambda _t, f: [f],
        lambda: ended.__setitem__("count", ended["count"] + 1) or [],
        paired_events=True,
    )

    async def _drain():
        return [item async for item in adapter.events()]

    with pytest.raises(RuntimeError, match="truncated"):
        asyncio.run(_drain())
    assert ended["count"] == 0, "on_stream_end must not run for a truncated stream"
    assert response.closed == 1


def test_stop_stream_ends_early_without_end_hook():
    from encre.utils.types import BackendText

    case = {"lines": ["data: {\"stop\":true}", "data: {\"late\":1}", "data: [DONE]"]}
    response = _FakeResponse(case["lines"])
    ended = {"count": 0}

    def _mapper(_event_type, frame):
        if frame.get("stop"):
            raise StopStream([BackendText(text="stopped")])
        return [BackendText(text="unexpected")]

    adapter = SSEStreamAdapter(
        response, _mapper, lambda: ended.__setitem__("count", 1) or []
    )

    async def _drain():
        return [item async for item in adapter.events()]

    frames = asyncio.run(_drain())
    assert [f.text for f in frames] == ["stopped"]
    assert ended["count"] == 0
    assert response.closed == 1
