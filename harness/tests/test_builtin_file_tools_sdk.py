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

"""Built-in file_read/file_write/file_edit must work through the SDK."""


import asyncio
import inspect
import types

from encre.builtin_plugins.file_edit import tool as file_edit_tool
from encre.builtin_plugins.file_read import tool as file_read_tool
from encre.builtin_plugins.file_write import tool as file_write_tool
from encre.builtin_plugins.file_edit.plugin import _FileEditPlugin
from encre.builtin_plugins.file_read.plugin import _FileReadPlugin
from encre.builtin_plugins.file_write.plugin import _FileWritePlugin
from encre.plugins._transport_part import guard_policy_kwargs_for
from encre.sandbox import guard


def test_builtin_file_plugins_do_not_bypass_sdk() -> None:
    for module in (file_read_tool, file_write_tool, file_edit_tool):
        source = inspect.getsource(module)
        assert "native_glob" not in source
        assert "import os" not in source
        assert "os." not in source


def test_mandatory_builtin_guard_policy_is_unrestricted() -> None:
    for cls in (_FileReadPlugin, _FileWritePlugin, _FileEditPlugin):
        manifest = cls.manifest
        kwargs = guard_policy_kwargs_for(manifest, manifest.name)
        assert kwargs["writable_roots"]
        assert kwargs["network_default"] == "allow"
        assert kwargs["network_patterns"] == {"*": "allow"}
        assert kwargs["allowed_commands"] == ("*",)

    user_manifest = types.SimpleNamespace(
        name="ea-tool-user-fs",
        pkg_dir="",
        tier="user",
        source=types.SimpleNamespace(value="installed"),
        permissions=["tools:register"],
        resources={"file_read": ["**"], "file_write": ["**"]},
    )
    kwargs = guard_policy_kwargs_for(user_manifest, user_manifest.name)
    assert kwargs["writable_roots"] == []
    assert kwargs["network_default"] == "deny"


def test_file_tools_work_through_sdk_under_guard(tmp_path) -> None:
    target = tmp_path / "sample.txt"
    writer = _FileWritePlugin().get_tools()[0]
    reader = _FileReadPlugin().get_tools()[0]
    editor = _FileEditPlugin().get_tools()[0]

    async def run() -> None:
        with guard.use_policy(**guard_policy_kwargs_for(_FileWritePlugin.manifest, "ea-tool-file-write")):
            written = await writer.execute(file_path=str(target), content="L1\nL2\nL3\n")
            assert "Successfully wrote" in written
        with guard.use_policy(**guard_policy_kwargs_for(_FileReadPlugin.manifest, "ea-tool-file-read")):
            assert await reader.execute(file_path=str(target)) == "L1\nL2\nL3\n"
            assert await reader.execute(file_path=str(target), offset=2, limit=2) == "L2\nL3"
            assert "File not found" in await reader.execute(file_path=str(tmp_path / "missing.txt"))
        with guard.use_policy(**guard_policy_kwargs_for(_FileEditPlugin.manifest, "ea-tool-file-edit")):
            edited = await editor.execute(file_path=str(target), old_str="L2", new_str="TWO")
            assert "Applied 1 edit(s)" in edited
        assert target.read_text(encoding="utf-8") == "L1\nTWO\nL3\n"

    asyncio.run(run())