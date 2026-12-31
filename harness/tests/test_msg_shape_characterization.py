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

"""Characterization tests for message-shape predicates.

Locks the CURRENT behavior of `is_synthetic_user_message` in
`utils/msg_shape.py` -- the shared predicate that keeps compaction and
session index arithmetic in agreement.
"""

from encre.utils.msg_shape import is_synthetic_user_message


def test_plain_user_message_is_not_synthetic():
    assert is_synthetic_user_message({"role": "user", "content": "hi"}) is False


def test_empty_message_is_not_synthetic():
    assert is_synthetic_user_message({}) is False


def test_is_synthetic_flag():
    assert is_synthetic_user_message({"is_synthetic": True}) is True


def test_compact_summary_flag():
    assert is_synthetic_user_message({"is_compact_summary": True}) is True


def test_compact_active_archive_flag():
    assert is_synthetic_user_message({"is_compact_active_archive": True}) is True


def test_compact_archive_hint_flag():
    assert is_synthetic_user_message({"is_compact_archive_hint": True}) is True


def test_compact_context_flag():
    assert is_synthetic_user_message({"is_compact_context": True}) is True


def test_compact_boundary_flag():
    assert is_synthetic_user_message({"is_compact_boundary": True}) is True


def test_falsey_flags_are_not_synthetic():
    assert is_synthetic_user_message({"is_synthetic": False, "is_compact_context": 0}) is False
