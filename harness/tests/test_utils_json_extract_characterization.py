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

"""Characterization tests for JSON extraction from LLM text.

Locks the CURRENT behavior of `iter_json_objects` and
`extract_json_object` in `utils/text.py` -- the canonical recovery path
for LLM responses that wrapped JSON in prose or code fences.
"""

from encre.utils.text import extract_json_object, iter_json_objects


def test_extract_json_from_prose():
    assert extract_json_object('prefix {"a": 1} suffix') == {"a": 1}


def test_extract_json_from_code_fence():
    text = "here you go:\n```json\n{\"b\": 2}\n```"
    assert extract_json_object(text) == {"b": 2}


def test_extract_json_no_json_returns_none():
    assert extract_json_object("no json here at all") is None


def test_extract_json_array_is_not_dict():
    assert extract_json_object("[1, 2, 3]") is None


def test_extract_json_nested_object():
    assert extract_json_object('x {"a": {"b": 1}} y') == {"a": {"b": 1}}


def test_iter_yields_balanced_object():
    objs = list(iter_json_objects('a {"x": 1} b'))
    assert objs == ['{"x": 1}']


def test_iter_ignores_brace_inside_string():
    objs = list(iter_json_objects('{"a": "has } brace"}'))
    assert objs == ['{"a": "has } brace"}']


def test_iter_skips_unterminated():
    objs = list(iter_json_objects('{"a": 1'))
    assert objs == []


def test_iter_yields_multiple_objects():
    objs = list(iter_json_objects('{"a": 1} middle {"b": 2}'))
    assert len(objs) == 2
