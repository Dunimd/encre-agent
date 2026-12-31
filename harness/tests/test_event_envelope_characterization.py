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

"""Characterization tests for the event envelope contract.

Locks the CURRENT behavior of `_json_safe` and `new_envelope` in
`contracts/events.py`.
"""

import json

from encre.contracts.events import _json_safe, new_envelope


def test_json_safe_primitives_pass_through():
    assert _json_safe(None) is None
    assert _json_safe("s") == "s"
    assert _json_safe(3) == 3
    assert _json_safe(1.5) == 1.5
    assert _json_safe(True) is True


def test_json_safe_dict_stringifies_keys():
    assert _json_safe({1: "a"}) == {"1": "a"}


def test_json_safe_tuple_becomes_list():
    assert _json_safe((1, 2, 3)) == [1, 2, 3]


def test_json_safe_unserializable_becomes_repr():
    out = _json_safe({"obj": object()})
    assert isinstance(out["obj"], str)
    json.dumps(out)


def test_json_safe_nested():
    assert _json_safe({"a": [1, (2, 3)]}) == {"a": [1, [2, 3]]}


def test_new_envelope_defaults():
    e = new_envelope("test.kind")
    assert e.kind == "test.kind"
    assert e.payload == {}
    assert e.refs == []


def test_new_envelope_with_payload_and_refs():
    e = new_envelope("k", payload={"a": 1}, refs=["r1"], turn=3)
    assert e.payload == {"a": 1}
    assert e.refs == ["r1"]
    assert e.turn == 3
