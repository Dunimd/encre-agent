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

"""Characterization tests for significance-judgment pure helpers.

Locks the CURRENT behavior of the pure helpers in `memdir/judgment.py`:
`_fingerprint` (stable repetition-detection hash), `_canonical_content`
(whitespace normalisation) and `_matches` (regex-list matching).
"""

from encre.memdir.judgment import _canonical_content, _fingerprint, _matches


def test_fingerprint_is_deterministic():
    assert _fingerprint("hello world") == _fingerprint("hello world")


def test_fingerprint_normalises_case_and_whitespace():
    assert _fingerprint("Hello   World") == _fingerprint("hello world")


def test_fingerprint_size_truncates():
    full = _fingerprint("some content", size=64)
    short = _fingerprint("some content", size=8)
    assert short == full[:8]
    assert len(short) == 8


def test_fingerprint_empty_string_is_stable():
    assert _fingerprint("") == _fingerprint("")


def test_canonical_content_collapses_whitespace():
    assert _canonical_content("a\n\n  b\t c") == "a b c"


def test_matches_any_pattern_case_insensitive():
    assert _matches("Hello World", (r"world",)) is True
    assert _matches("Hello World", (r"nomatch", r"hello")) is True


def test_matches_no_pattern_is_false():
    assert _matches("Hello World", (r"nomatch", r"nope")) is False


def test_matches_empty_patterns_is_false():
    assert _matches("anything", ()) is False
