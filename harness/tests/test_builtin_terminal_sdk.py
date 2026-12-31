#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Built-in terminal tools must use the SDK only."""


import asyncio
import inspect
import json

from encre.builtin_plugins.terminal import plugin as terminal_plugin
from encre.builtin_plugins.terminal import tool as terminal_tool
from encre.pluginapi.process import list_processes, resolve_shell, terminate_process_tree
from encre.pluginapi.runtime import get_network_policy


def test_terminal_plugin_does_not_bypass_sdk() -> None:
    source = inspect.getsource(terminal_tool)
    for forbidden in (
        "import os",
        "import psutil",
        "import shutil",
        "resolve_loop",
        "psutil.",
        "shutil.",
        "os.",
    ):
        assert forbidden not in source
    assert terminal_plugin._TerminalPlugin.manifest.version == "0.5.1"


def test_terminal_sdk_capabilities() -> None:
    resolved = resolve_shell("auto")
    assert isinstance(resolved, str) and resolved

    listed = list_processes(limit=5)
    assert listed["count"] >= len(listed["processes"]) > 0
    assert {"pid", "ppid", "name", "status", "memory_percent"} <= set(
        listed["processes"][0]
    )

    refused = terminate_process_tree(0)
    assert "error" in refused
    assert get_network_policy()[0] in ("allow", "deny", "allowlist")


def test_terminal_tools_execute_through_sdk() -> None:
    tools = {t.name: t for t in terminal_plugin._TerminalPlugin().get_tools()}

    async def run() -> None:
        listed = json.loads(await tools["process_list"].execute(filter="python", limit=3))
        assert listed["count"] >= len(listed["processes"])
        refused = await tools["process_kill"].execute(pid=0)
        assert refused.startswith("Error:")
        shells = json.loads(await tools["bash_list"].execute())
        assert isinstance(shells, list)

    asyncio.run(run())
