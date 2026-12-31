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

"""Characterization tests for memdir judgment content fingerprints.

Locks the CURRENT behavior of `_fingerprint` and `_canonical_content` in
`memdir/judgment.py` -- the stable content identity used for repetition
detection.
"""

from encre.memdir.judgment import _canonical_content, _fingerprint


def test_fingerprint_deterministic():
    assert _fingerprint("hello world") == _fingerprint("hello world")


def test_fingerprint_case_insensitive():
    assert _fingerprint("Hello World") == _fingerprint("hello world")


def test_fingerprint_collapses_whitespace():
    assert _fingerprint("a   b") == _fingerprint("a b")


def test_fingerprint_respects_size():
    assert len(_fingerprint("some content", size=8)) == 8
    assert len(_fingerprint("some content", size=16)) == 16


def test_fingerprint_default_size_16():
    assert len(_fingerprint("x")) == 16


def test_canonical_content_collapses_whitespace():
    assert _canonical_content("  a   b  ") == "a b"


def test_canonical_content_none_safe():
    assert _canonical_content("") == ""
    assert _canonical_content("text") == "text"


def test_fingerprint_distinguishes_different_content():
    assert _fingerprint("alpha") != _fingerprint("beta")
