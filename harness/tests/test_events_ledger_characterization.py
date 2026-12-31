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

"""Characterization tests for event-ledger serialisation helpers.

Locks the CURRENT behavior of `_serialise` and `_payload_weight` in
`events/ledger.py` -- the pure helpers that make every event payload
persistable and size-estimable.
"""

import json

from encre.events.ledger import _payload_weight, _serialise


def test_serialise_passes_primitives_through():
    assert _serialise(None) is None
    assert _serialise("s") == "s"
    assert _serialise(3) == 3
    assert _serialise(1.5) == 1.5
    assert _serialise(True) is True


def test_serialise_dict_stringifies_keys():
    assert _serialise({1: "a"}) == {"1": "a"}


def test_serialise_tuple_becomes_list():
    assert _serialise((1, 2, 3)) == [1, 2, 3]


def test_serialise_nested_containers():
    assert _serialise({"a": [1, (2, 3)]}) == {"a": [1, [2, 3]]}


def test_serialise_degrades_unserialisable_to_repr():
    obj = object()
    out = _serialise({"obj": obj})
    assert isinstance(out["obj"], str)
    json.dumps(out)  # result is JSON-serialisable


def test_payload_weight_non_negative():
    assert _payload_weight({}) >= 0
    assert _payload_weight("hello") >= 0


def test_payload_weight_grows_with_size():
    small = _payload_weight({"k": "v"})
    big = _payload_weight({"k": "v" * 10_000})
    assert big > small


def test_payload_weight_handles_deep_nesting():
    deep = value = {}
    for _ in range(500):
        value["n"] = {}
        value = value["n"]
    assert _payload_weight(deep) >= 0  # bounded, does not hang
