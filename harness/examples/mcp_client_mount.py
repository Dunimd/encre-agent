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

"""Mount external MCP servers onto an agent run.

``EncreConfig.mcp_servers`` accepts entries in the standard ``.mcp.json``
format — the same dicts you already use with Claude Desktop / other MCP
clients. stdio and remote (URL) servers both work; tools discovered from
the servers join the agent's tool registry for the run.

Prerequisites:
    node/npx available on PATH (for the stdio server below)

Run:
    python examples/mcp_client_mount.py
"""

import asyncio
import os

from encre.config import EncreConfig
from encre.session import EncreSession
from encre.sdk import EncreSDK
from encre.utils.types import ToolCallStart, ToolCallEnd, TextDelta


MCP_SERVERS = [
    # stdio server: the canonical filesystem MCP server
    {
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-filesystem", "/tmp"],
    },
    # remote server: uncomment and point at any streamable-HTTP endpoint
    # {
    #     "url": "https://mcp.example.com/sse",
    #     "headers": {"Authorization": "Bearer ..."},
    # },
]


async def main() -> None:
    config = EncreConfig(
        model=os.environ.get("ENCRE_MODEL", "claude-sonnet-5-5"),
        backend_type=os.environ.get("ENCRE_BACKEND", "anthropic"),
        mcp_servers=MCP_SERVERS,
    )
    sdk = EncreSDK(EncreSession(config))
    try:
        async for event in sdk.run(
            "List the files in the mounted directory, then tell me how many there are."
        ):
            if isinstance(event, ToolCallStart):
                print(f"[mcp tool start] {event.name}", file=os.sys.stderr)
            elif isinstance(event, ToolCallEnd):
                print(f"[mcp tool end]   {event.id}", file=os.sys.stderr)
            elif isinstance(event, TextDelta):
                print(event.text, end="", flush=True)
    finally:
        await sdk.aclose()


if __name__ == "__main__":
    asyncio.run(main())
