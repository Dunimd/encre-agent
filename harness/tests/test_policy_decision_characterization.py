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

"""Characterization tests for the policy decision contract.

Locks the CURRENT behavior of `DecisionKind` and `PolicyDecision` in
`contracts/decisions.py` -- the auditable allow/ask/deny gate.
"""

import pytest

from encre.contracts.decisions import DecisionKind, PolicyDecision


def test_decision_kind_values():
    assert DecisionKind.ALLOW.value == "allow"
    assert DecisionKind.ASK.value == "ask"
    assert DecisionKind.DENY.value == "deny"


def test_allow_is_allowed():
    d = PolicyDecision.allow("safe")
    assert d.is_allowed is True
    assert d.needs_confirmation is False


def test_ask_needs_confirmation_not_allowed():
    d = PolicyDecision.ask("ambiguous")
    assert d.needs_confirmation is True
    assert d.is_allowed is False


def test_empty_reason_raises():
    with pytest.raises(ValueError):
        PolicyDecision.allow("   ")


def test_risk_out_of_range_raises():
    with pytest.raises(ValueError):
        PolicyDecision.allow("ok", risk=1.5)


def test_string_decision_coerced():
    d = PolicyDecision("allow", "ok")
    assert d.decision is DecisionKind.ALLOW


def test_fail_closed_is_deny():
    d = PolicyDecision.fail_closed("")
    assert d.decision is DecisionKind.DENY


def test_to_dict_from_dict_roundtrip():
    d = PolicyDecision.allow("ok", policy_id="p1", risk=0.2)
    restored = PolicyDecision.from_dict(d.to_dict())
    assert restored.decision is DecisionKind.ALLOW
    assert restored.reason == "ok"
    assert restored.policy_id == "p1"


def test_from_dict_unknown_defaults_deny():
    d = PolicyDecision.from_dict({"decision": "bogus", "reason": "x"})
    assert d.decision is DecisionKind.DENY
