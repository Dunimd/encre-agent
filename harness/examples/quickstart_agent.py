#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

from __future__ import annotations

"""Quickstart: run one agent turn and stream its events.

Prerequisites:
    pip install encre-harness
    export ANTHROPIC_API_KEY=sk-...   # or OPENAI_API_KEY / GOOGLE_API_KEY

Run:
    python examples/quickstart_agent.py
"""

import asyncio
import os

from encre.config import EncreConfig
from encre.session import EncreSession
from encre.sdk import EncreSDK
from encre.utils.types import TextDelta, ThinkingDelta, ToolCallStart


async def streaming_turn() -> None:
    """Stream every event of one agent turn as it happens."""
    config = EncreConfig(
        model=os.environ.get("ENCRE_MODEL", "claude-sonnet-5-5"),
        backend_type=os.environ.get("ENCRE_BACKEND", "anthropic"),
    )
    sdk = EncreSDK(EncreSession(config))
    try:
        async for event in sdk.run("Summarise what this repository does in two sentences."):
            if isinstance(event, TextDelta):
                print(event.text, end="", flush=True)
            elif isinstance(event, ThinkingDelta):
                pass  # reasoning stream; render however you like
            elif isinstance(event, ToolCallStart):
                print(f"\n[tool] {event.name}", file=os.sys.stderr)
    finally:
        await sdk.aclose()


async def batch_turn() -> None:
    """One-shot callers: drain the same stream into a single result."""
    config = EncreConfig(
        model=os.environ.get("ENCRE_MODEL", "claude-sonnet-5-5"),
        backend_type=os.environ.get("ENCRE_BACKEND", "anthropic"),
    )
    sdk = EncreSDK(EncreSession(config))
    try:
        result = await sdk.collect("What is 2 + 2? Answer with the number only.")
        print(result.text)
        print("finish:", result.finish_reason, "| usage:", result.usage)
    finally:
        await sdk.aclose()


if __name__ == "__main__":
    asyncio.run(streaming_turn())
