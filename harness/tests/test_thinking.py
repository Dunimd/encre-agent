#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Tests for the extended-thinking helpers in encre.thinking.config.

resolve_thinking_config maps a caller-supplied config plus a model name onto
one of the three ThinkingConfig subtypes, and get_thinking_budget_tokens
collapses any of those subtypes to the single token budget the LLM provider
receives. The suite also inspects the resolver's signature to pin the public
parameter contract.
"""

import inspect

from encre.thinking.config import get_thinking_budget_tokens, resolve_thinking_config
from encre.utils.types import (
    AdaptiveThinking,
    DisabledThinking,
    EnabledThinking,
)


class TestResolveThinkingConfig:
    """Validate the thinking-config resolution contract.

    The harness owns no model or vendor capability table: an explicit
    ThinkingConfig is always returned unchanged, and ``None`` resolves to
    DisabledThinking regardless of the model or backend name.  Provider
    profiles supply the provider-native thinking parameter separately, so the
    resolver must never guess from a model name.
    """

    def test_verify_explicit_config_is_returned_unmodified(self):
        """Validate that an explicitly provided EnabledThinking config is returned unchanged."""
        explicit = EnabledThinking(enabled=True, budget_tokens=5000)
        result = resolve_thinking_config(explicit, "any-model")
        assert result is explicit
        assert result.enabled is True
        assert result.budget_tokens == 5000

    def test_verify_none_config_with_claude_model_resolves_to_disabled(self):
        """Validate that a model name alone never enables thinking."""
        result = resolve_thinking_config(None, "claude-sonnet-5")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_none_config_with_sonnet_substring_resolves_to_disabled(self):
        """Validate that substring matching is not performed on model names."""
        result = resolve_thinking_config(None, "sonnet-20240229")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_none_config_with_opus_substring_resolves_to_disabled(self):
        """Validate that Claude-family names do not receive adaptive defaults."""
        result = resolve_thinking_config(None, "claude-fable-5")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_none_config_with_non_supporting_model_resolves_to_disabled(self):
        """Validate that None config resolves to DisabledThinking."""
        result = resolve_thinking_config(None, "gpt-4.1")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_none_config_with_deepseek_model_resolves_to_disabled(self):
        """Validate that DeepSeek model names do not enable thinking implicitly."""
        result = resolve_thinking_config(None, "deepseek-v3")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_none_config_with_gemini_model_resolves_to_disabled(self):
        """Validate that Gemini model names do not enable thinking implicitly."""
        result = resolve_thinking_config(None, "gemini-2.5-pro")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_backend_type_does_not_enable_thinking(self):
        """Validate that backend_type is accepted for symmetry but never inferred."""
        result = resolve_thinking_config(None, "any-model", backend_type="anthropic")
        assert isinstance(result, DisabledThinking)
        assert result.enabled is False

    def test_verify_disabled_config_is_passed_through_unmodified(self):
        """Validate that an explicit DisabledThinking config is returned unchanged."""
        disabled = DisabledThinking()
        result = resolve_thinking_config(disabled, "claude-sonnet-5")
        assert result is disabled
        assert result.enabled is False

    def test_verify_adaptive_config_is_passed_through_unmodified(self):
        """Validate that an explicit AdaptiveThinking config is returned unchanged."""
        adaptive = AdaptiveThinking(enabled=True, budget_ratio=0.75)
        result = resolve_thinking_config(adaptive, "gpt-5.6")
        assert result is adaptive
        assert result.budget_ratio == 0.75


class TestGetThinkingBudget:
    """Validate the thinking-budget token calculation for each ThinkingConfig subtype.

    This class exercises AdaptiveThinking, EnabledThinking, and DisabledThinking
    across 5 scenarios to ensure get_thinking_budget_tokens returns max_tokens
    for adaptive configs, budget_tokens for enabled configs, and 0 for disabled
    configs, because the budget value is the scalar that the token allocator
    passes to the LLM provider to cap the extended-thinking output length.
    """
    """Reduce any ThinkingConfig subtype to its effective token budget."""

    def test_verify_adaptive_returns_max_tokens(self):
        """Validate that AdaptiveThinking budget equals its max_tokens field.

        The test constructs AdaptiveThinking(enabled=True, max_tokens=8192) and
        asserts the returned budget is 8192 because adaptive configs derive their
        budget from max_tokens rather than budget_tokens, reflecting the variable
        reasoning length the model allocates dynamically within the bounded range.
        """
        config = AdaptiveThinking(enabled=True, max_tokens=8192)
        assert get_thinking_budget_tokens(config) == 8192

    def test_verify_enabled_returns_budget_tokens(self):
        """Validate that EnabledThinking budget equals its budget_tokens field.

        The test constructs EnabledThinking(budget_tokens=16000) and asserts the
        returned budget is 16000 because enabled configs carry an explicit token
        cap that the allocator must honor without interpreting it as a ratio.
        """
        config = EnabledThinking(budget_tokens=16000)
        assert get_thinking_budget_tokens(config) == 16000

    def test_verify_disabled_returns_zero(self):
        """Validate that DisabledThinking always returns a budget of 0.

        The test constructs DisabledThinking() and asserts the returned budget
        is 0 because a disabled config signals that no thinking tokens should
        be allocated, regardless of any default or inherited values.
        """
        config = DisabledThinking()
        assert get_thinking_budget_tokens(config) == 0

    def test_verify_adaptive_custom_max_tokens_is_returned(self):
        """Validate that a custom max_tokens on AdaptiveThinking is returned unchanged.

        The test constructs AdaptiveThinking(enabled=True, max_tokens=16000) and
        asserts the budget is 16000 because custom bounds supplied by the caller
        must be preserved so that operators can tune the thinking budget per model.
        """
        config = AdaptiveThinking(enabled=True, max_tokens=16000)
        assert get_thinking_budget_tokens(config) == 16000

    def test_verify_enabled_custom_budget_tokens_of_zero_is_returned(self):
        """Validate that EnabledThinking with budget_tokens=0 returns 0.

        The test constructs EnabledThinking(budget_tokens=0) and asserts the
        budget is 0 because an explicit zero budget is a valid configuration
        that signals 'allow thinking but cap at zero tokens', which the
        allocator must honor rather than substituting a default.
        """
        config = EnabledThinking(budget_tokens=0)
        assert get_thinking_budget_tokens(config) == 0


class TestResolveThinkingConfigSignature:
    """Validate that the resolve_thinking_config signature matches its public contract.

    This class exercises signature introspection across 2 scenarios to ensure
    the function accepts at least two parameters named 'config' and 'model',
    because external callers and framework integrations depend on these
    parameter names for keyword-based invocation and for IDE autocompletion.
    """
    """Guard against accidental renames of the resolver's public parameters."""

    def test_verify_signature_contains_config_and_model_parameters(self):
        """Validate that resolve_thinking_config accepts 'config' and 'model' parameters.

        The test inspects the function signature and asserts 'config' and 'model'
        are both present in the parameter list because these are the documented
        arguments that callers must supply to resolve a thinking config for a
        given model, and renaming either would break all existing call sites.
        """
        sig = inspect.signature(resolve_thinking_config)
        params = list(sig.parameters.keys())
        assert "config" in params
        assert "model" in params

    def test_verify_signature_has_at_least_two_parameters(self):
        """Validate that resolve_thinking_config has at least two positional parameters.

        The test asserts len(sig.parameters) >= 2 because the function must accept
        both a config and a model argument; fewer parameters would indicate a
        signature regression that breaks the resolver's dual-input design.
        """
        sig = inspect.signature(resolve_thinking_config)
        assert len(sig.parameters) >= 2
