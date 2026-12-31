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

"""Characterization tests for thinking-config resolution.

Locks the CURRENT behavior of `resolve_thinking_config` and
`get_thinking_budget_tokens` in `thinking/config.py`.
"""

from encre.thinking.config import (
    AdaptiveThinking,
    DisabledThinking,
    get_thinking_budget_tokens,
    resolve_thinking_config,
)


def test_explicit_config_used_as_is():
    explicit = AdaptiveThinking(enabled=True, min_tokens=512, max_tokens=2048)
    resolved = resolve_thinking_config(explicit, "random-model", "")
    assert resolved is explicit


def test_no_config_disables_regardless_of_backend():
    # The base owns no model/vendor table (thinking/config.py docstring):
    # without an explicit user config, thinking is disabled -- even for a
    # known backend type.  No capability guessing happens by name.
    resolved = resolve_thinking_config(None, "random-model", "anthropic")
    assert isinstance(resolved, DisabledThinking)
    assert resolved.enabled is False


def test_unknown_model_and_backend_disables():
    resolved = resolve_thinking_config(None, "random-model", "")
    assert isinstance(resolved, DisabledThinking)
    assert resolved.enabled is False


def test_budget_adaptive_is_max_tokens():
    at = AdaptiveThinking(enabled=True, min_tokens=1024, max_tokens=4096)
    assert get_thinking_budget_tokens(at) == 4096


def test_budget_disabled_is_zero():
    assert get_thinking_budget_tokens(DisabledThinking(enabled=False)) == 0
