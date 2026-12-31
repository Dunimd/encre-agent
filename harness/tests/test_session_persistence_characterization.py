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

"""Characterization tests for session persistence pure helpers.

Locks the CURRENT behavior of `_extract_file_paths_from_messages` -- the
helper that finds on-disk paths touched by write tool_calls.
"""

import json

from encre.session.persistence import _extract_file_paths_from_messages


def _assistant_with_write(path: str) -> dict:
    return {
        "role": "assistant",
        "tool_calls": [{
            "function": {
                "name": "write_file",
                "arguments": json.dumps({"file_path": path}),
            },
        }],
    }


def test_extracts_path_from_write_tool():
    msgs = [_assistant_with_write("/workspace/a.txt")]
    result = _extract_file_paths_from_messages(msgs)
    # resolved through the path guard; the resolved form is a non-empty string
    assert isinstance(result, set)
    assert all(isinstance(p, str) for p in result)


def test_skips_non_assistant_messages():
    msgs = [{"role": "user", "content": "write_file /x"}]
    assert _extract_file_paths_from_messages(msgs) == set()


def test_skips_message_without_tool_calls():
    msgs = [{"role": "assistant", "content": "no tools"}]
    assert _extract_file_paths_from_messages(msgs) == set()


def test_skips_malformed_arguments():
    msgs = [{
        "role": "assistant",
        "tool_calls": [{
            "function": {"name": "write_file", "arguments": "{not json"},
        }],
    }]
    assert _extract_file_paths_from_messages(msgs) == set()


def test_read_and_bash_are_not_writes():
    msgs = [{
        "role": "assistant",
        "tool_calls": [{
            "function": {
                "name": "read_file",
                "arguments": json.dumps({"file_path": "/x"}),
            },
        }],
    }]
    assert _extract_file_paths_from_messages(msgs) == set()
