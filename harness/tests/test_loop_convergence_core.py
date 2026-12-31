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

"""Loop convergence invariants: turn tail, bounded post-stream retries."""

from unittest.mock import patch

import pytest

from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre.kernel.services import set_store
from encre.loop import EncreLoop
from encre.recovery import PostStreamAction
from encre.recovery.engine import RecoveryEngine
from encre.session import EncreSession
from encre.storage.file_store import FileStore
from encre.utils.types import BackendFinish, BackendText


class _TextBackend(BaseBackend):
    def __init__(self, text: str) -> None:
        self._text = text
        self.calls = 0

    async def chat(
        self,
        messages,
        tools=None,
        tool_choice="auto",
        temperature=0.0,
        max_tokens=4096,
        stream=True,
        enable_caching=False,
        cache_edits_state=None,
    ):
        self.calls += 1
        if self._text:
            yield BackendText(text=self._text)
        yield BackendFinish(reason="stop", usage={"input_tokens": 10, "output_tokens": 20})

    def supports_tool_calling(self) -> bool:
        return True

    def context_window_size(self) -> int:
        return 128000

    def supports_prompt_caching(self) -> bool:
        return False


def _make_loop(tmp_path, backend: BaseBackend) -> EncreLoop:
    set_store(FileStore(root=tmp_path))
    cfg = EncreConfig(
        model="scripted-model",
        backend_type="openai",
        permission_mode="default",
        max_turns=0,
        max_tokens=4096,
        log_level="ERROR",
        enable_prompt_caching=False,
    )
    session = EncreSession(cfg)
    with patch("encre.loop.create_backend") as mock_create:
        mock_create.return_value = backend
        return EncreLoop(config=cfg, session=session)


async def test_text_only_finish_runs_turn_tail(tmp_path):
    backend = _TextBackend("answer " * 80)
    loop = _make_loop(tmp_path, backend)
    events = []
    async for event in loop.run("Please provide a detailed answer."):
        events.append(event)
    assert backend.calls == 1
    assert loop.session.turn_count == 1
    assert any(type(event).__name__ == "Finish" for event in events)


async def test_empty_response_retries_are_bounded(tmp_path):
    backend = _TextBackend("")
    loop = _make_loop(tmp_path, backend)
    events = []
    async for event in loop.run("Please provide a detailed answer."):
        events.append(event)
    # One initial call plus the shared model retry budget (6) -- never unbounded.
    assert backend.calls == 7
    assert loop.session.turn_count == 1
    assert any(type(event).__name__ == "Finish" for event in events)


def test_post_stream_retry_charges_shared_budget():
    engine = RecoveryEngine()
    decisions = []
    for _ in range(10):
        engine.reset_for_new_turn()
        decisions.append(
            engine.decide_post_stream(
                finish_reason="stop", is_empty=True, is_truncated=False,
            )
        )
    assert all(d.action == PostStreamAction.CONTINUE for d in decisions[:6])
    assert decisions[6].action == PostStreamAction.STOP
    assert decisions[6].detail == "model retry budget exhausted"
