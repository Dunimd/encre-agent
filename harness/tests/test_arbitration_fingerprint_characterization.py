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

"""Characterization tests for arbitration subject fingerprints.

Locks the CURRENT behavior of `_subject_fingerprint` in
`memdir/arbitration.py` -- the stable dedupe identity for tasks.
"""

from encre.memdir.arbitration import _subject_fingerprint


def test_fingerprint_deterministic():
    subject = {"entry_id": "e1", "content": "hello"}
    assert _subject_fingerprint(subject) == _subject_fingerprint(subject)


def test_fingerprint_key_order_independent():
    a = _subject_fingerprint({"entry_id": "e1", "content": "hi"})
    b = _subject_fingerprint({"content": "hi", "entry_id": "e1"})
    assert a == b


def test_fingerprint_ignores_empty_fields():
    # empty-valued identity fields do not participate in the fingerprint
    a = _subject_fingerprint({"entry_id": "e1", "old_id": ""})
    b = _subject_fingerprint({"entry_id": "e1"})
    assert a == b


def test_fingerprint_distinguishes_different_ids():
    assert _subject_fingerprint({"entry_id": "e1"}) != _subject_fingerprint(
        {"entry_id": "e2"}
    )


def test_fingerprint_length_16():
    assert len(_subject_fingerprint({"entry_id": "e1"})) == 16


def test_fingerprint_empty_subject_is_stable():
    assert _subject_fingerprint({}) == _subject_fingerprint({})
