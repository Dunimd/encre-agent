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

"""Characterization tests for memdir judgment text helpers.

Locks the CURRENT behavior of `_matches` and `_extract_content` in
`memdir/judgment.py`.
"""

from encre.memdir.judgment import _extract_content, _matches


def test_matches_true():
    assert _matches("hello world", (r"world",)) is True


def test_matches_false():
    assert _matches("hello there", (r"world",)) is False


def test_matches_case_insensitive():
    assert _matches("HELLO", (r"hello",)) is True


def test_matches_any_of_patterns():
    assert _matches("abcdef", (r"xyz", r"def")) is True


def test_extract_content_primary_key():
    assert _extract_content({"content": "hello"}) == "hello"


def test_extract_content_fallback_keys():
    assert _extract_content({"text": "world"}) == "world"
    assert _extract_content({"summary": "sum"}) == "sum"


def test_extract_content_prefers_earlier_key():
    assert _extract_content({"content": "first", "text": "second"}) == "first"


def test_extract_content_nested_experience():
    assert _extract_content({"experience": {"content": "deep"}}) == "deep"


def test_extract_content_empty_returns_empty():
    assert _extract_content({}) == ""
    assert _extract_content({"content": "   "}) == ""
