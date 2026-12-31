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

"""Characterization tests for plugin dependency-satisfaction primitives.

Locks the CURRENT behavior of the pure helpers in `plugins/_deps.py` -- the
shared leaf that registry / activation / discovery all consult.  These are
the single source of truth for "is plugin X's dependency satisfied?".
"""

from encre.plugins._deps import (
    _dependency_satisfied,
    _engine_satisfied,
    _parse_dependency,
    _version_tuple,
)


def test_version_tuple_parses_segments():
    assert _version_tuple("0.5.0") == (0, 5, 0)
    assert _version_tuple("1.10.2") == (1, 10, 2)


def test_version_tuple_stops_at_non_digit():
    # A pre-release suffix is ignored ("1.2rc1" -> (1, 2)).
    assert _version_tuple("1.2rc1") == (1, 2)


def test_version_tuple_empty_is_zero():
    assert _version_tuple("") == (0,)


def test_parse_dependency_bare_name_has_no_constraint():
    assert _parse_dependency("foo") == ("foo", "", "")


def test_parse_dependency_with_operator():
    assert _parse_dependency("foo>=1.2") == ("foo", ">=", "1.2")
    assert _parse_dependency("bar==2.0") == ("bar", "==", "2.0")


def test_parse_dependency_empty_is_none():
    assert _parse_dependency("") is None
    assert _parse_dependency(None) is None


def test_parse_dependency_operator_without_version_is_none():
    assert _parse_dependency("foo>=") is None


def test_dependency_satisfied_operators():
    assert _dependency_satisfied(">=", "1.2", "1.3") is True
    assert _dependency_satisfied(">=", "1.2", "1.2") is True
    assert _dependency_satisfied(">=", "1.2", "1.1") is False
    assert _dependency_satisfied("==", "1.2", "1.3") is False
    assert _dependency_satisfied("!=", "1.2", "1.3") is True


def test_dependency_satisfied_empty_op_always_true():
    assert _dependency_satisfied("", "1.0", "0.1") is True


def test_engine_satisfied_operators():
    assert _engine_satisfied(">=0.4", "0.5") is True
    assert _engine_satisfied(">0.5", "0.5") is False
    assert _engine_satisfied("==0.5", "0.5") is True


def test_engine_satisfied_bare_spec_defaults_to_gte():
    assert _engine_satisfied("0.4", "0.5") is True
    assert _engine_satisfied("0.6", "0.5") is False


def test_engine_satisfied_empty_and_malformed_fail_open():
    assert _engine_satisfied("", "0.5") is True
    assert _engine_satisfied("banana", "0.5") is True
