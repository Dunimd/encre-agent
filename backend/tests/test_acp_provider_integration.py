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

import os
import sys
from pathlib import Path

import pytest

from encre.contracts.delegation import (
    DelegationKind,
    DelegationRequest,
    DelegationStatus,
)
from encre.delegation.acp_provider import AcpProvider

_AGENT_SCRIPT = """
import asyncio
import sys

from encre.utils.types import Finish, TextDelta
from encre_agent.acp import AcpServer


class _FakeSDK:
    async def run(self, prompt):
        yield TextDelta("echo:")
        yield TextDelta(prompt)
        yield Finish(reason="stop")

    async def aclose(self):
        return None


server = AcpServer(sdk_factory=lambda _config: _FakeSDK())
raise SystemExit(asyncio.run(server.serve()))
"""


@pytest.mark.asyncio
async def test_acp_provider_talks_to_product_acp_server(tmp_path: Path) -> None:
    script = tmp_path / "acp_echo_agent.py"
    script.write_text(_AGENT_SCRIPT, encoding="utf-8")
    repo = Path(__file__).resolve().parents[2]
    pythonpath = os.pathsep.join([str(repo / "harness"), str(repo / "core")])
    result = await AcpProvider().run(
        DelegationRequest(
            prompt="hello-acp",
            kind=DelegationKind.PROVIDER,
            provider="acp",
            provider_options={
                "command": [sys.executable, str(script)],
                "cwd": str(tmp_path),
                "env": {"PYTHONPATH": pythonpath, "PYTHONUTF8": "1"},
                "timeout": 30.0,
            },
        )
    )
    assert result.status is DelegationStatus.COMPLETED
    assert result.content == "echo:hello-acp"
