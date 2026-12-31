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

"""Regression: the INITIAL backend must honour the active model's wire protocol.

``EncreAgent.rebuild_backend()`` already forwarded ``ModelConfig.protocol``,
but ``loop/wiring.py`` built the first backend without it. A chat-only relay
therefore talked to ``/responses`` on turn 1 and only switched after a
settings rebuild. These tests lock both paths.
"""

import asyncio

from encre.agent import EncreAgent
from encre.config import EncreConfig, ModelConfig


def _agent(protocol: str) -> EncreAgent:
    cfg = EncreConfig(
        model="chat-only-model",
        backend_type="openai_compatible",
        api_key="sk-test",
        base_url="https://relay.test/v1",
    )
    cfg.models = [ModelConfig(
        name="chat-only-model",
        model_id="chat-only-model",
        backend_type="openai_compatible",
        api_key="sk-test",
        base_url="https://relay.test/v1",
        protocol=protocol,
    )]
    return EncreAgent(config=cfg)


def test_initial_backend_uses_explicit_chat_protocol():
    agent = _agent("openai-chat")
    try:
        assert agent.loop.backend.protocol == "openai-chat"
    finally:
        asyncio.run(agent.aclose())


def test_initial_backend_keeps_family_default_when_unset():
    agent = _agent("")
    try:
        assert agent.loop.backend.protocol == "openai-responses"
    finally:
        asyncio.run(agent.aclose())
