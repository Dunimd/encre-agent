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

"""Characterization tests for skill verification pure helpers.

Locks the CURRENT behavior of `_yaml_scalar`, `_extract_tools_from_body`
and `_parse_aliases` in `improve/verification.py` -- the pure helpers that
parse and render skill-artifact metadata.
"""

from encre.improve.verification import (
    _extract_tools_from_body,
    _parse_aliases,
    _yaml_scalar,
)


def test_yaml_scalar_quotes_strings():
    assert _yaml_scalar("hello") == '"hello"'
    assert _yaml_scalar("say \"hi\"") == '"say \\"hi\\""'


def test_yaml_scalar_renders_non_strings():
    assert _yaml_scalar(42) == "42"
    assert _yaml_scalar(True) == "True"


def test_extract_tools_from_tools_section():
    body = "## Tools\n- `tool_a` (used 3 times)\n- `tool_b` (used 1 times)\n"
    assert _extract_tools_from_body(body) == ["tool_a", "tool_b"]


def test_extract_tools_ignores_other_sections():
    body = "## Notes\n- `not_a_tool` (used 2 times)\n"
    assert _extract_tools_from_body(body) == []


def test_extract_tools_dedupes():
    body = "## Tools\n- `tool_a` (used 3 times)\n- `tool_a` (used 1 times)\n"
    assert _extract_tools_from_body(body) == ["tool_a"]


def test_parse_aliases_from_list():
    assert _parse_aliases(["a", " b ", ""]) == ["a", "b"]


def test_parse_aliases_from_comma_string():
    assert _parse_aliases("a, b, c") == ["a", "b", "c"]


def test_parse_aliases_empty_returns_empty():
    assert _parse_aliases(None) == []
    assert _parse_aliases("") == []
