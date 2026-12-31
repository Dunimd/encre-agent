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

"""Characterization tests for telemetry cost helpers and shared redaction.

Locks the CURRENT behavior of `_compute_cost_usd` in
`telemetry/recorder.py` plus the canonical `redact_text` / `_shannon_entropy`
implementations in `safety/_safety_rules_part.py`.
"""


from encre.safety import redact_text
from encre.safety._safety_rules_part import _shannon_entropy
from encre.telemetry.recorder import _compute_cost_usd


def test_shannon_entropy_empty_is_zero():
    assert _shannon_entropy("") == 0.0


def test_shannon_entropy_single_char_is_zero():
    assert _shannon_entropy("aaaa") == 0.0


def test_shannon_entropy_varied_is_positive():
    assert _shannon_entropy("abcdefgh") > 0.0


def test_compute_cost_empty_model_is_zero():
    assert _compute_cost_usd("", 1000, 1000) == 0.0


def test_compute_cost_unknown_model_is_zero():
    assert _compute_cost_usd("totally-unknown-xyz", 1000, 1000) == 0.0


def test_compute_cost_zero_tokens_is_zero():
    assert _compute_cost_usd("claude-sonnet-4", 0, 0) == 0.0


def test_redact_empty_text():
    assert redact_text("") == ("", 0)


def test_redact_aws_access_key():
    out, count = redact_text("AKIAIOSFODNN7EXAMPLE")
    assert "<redacted>" in out
    assert count == 1


def test_redact_no_secret_unchanged():
    assert redact_text("no secrets here") == ("no secrets here", 0)


def test_redact_aws_key_embedded():
    out, _ = redact_text("using key AKIAIOSFODNN7EXAMPLE now")
    assert "AKIAIOSFODNN7EXAMPLE" not in out
    assert "<redacted>" in out


def test_redact_json_quoted_secret_preserves_json():
    out, count = redact_text('{"api_key": "supersecretvalue123"}')
    assert out == '{"api_key": "<redacted>"}'
    assert count == 1


def test_redact_prefixed_env_secret_key():
    out, count = redact_text("OPENAI_API_KEY=abc123")
    assert out == "OPENAI_API_KEY=<redacted>"
    assert count == 1


def test_redact_quoted_value_has_no_duplicate_quote():
    out, count = redact_text('api_key="supersecretvalue123"')
    assert out == 'api_key="<redacted>"'
    assert count == 1


def test_redact_leaves_similar_json_keys_alone():
    for text in ('{"token_count": 42}', '{"api_key_hint": "not secret"}'):
        assert redact_text(text) == (text, 0)
