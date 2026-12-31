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

__doc__ = """Thinking configuration resolution.

The base ships no built-in model table and performs no model-name or
provider-name inference: whether a model supports native reasoning tokens is
a fact the user configures (or that a product-layer provider profile
declares).  Without an explicit :class:`ThinkingConfig` this module returns a
disabled configuration, leaving the provider-native thinking parameter out of
the request entirely.
"""

from encre.utils.types import (
    AdaptiveThinking,
    DisabledThinking,
    EnabledThinking,
    ThinkingConfig,
)


def resolve_thinking_config(
    config: ThinkingConfig | None,
    model: str = "",
    backend_type: str = "",
) -> ThinkingConfig:
    """Resolve the thinking configuration.

    An explicit user-provided config is used as-is.  Otherwise thinking is
    disabled: the base owns no model or vendor table, so it will not guess a
    capability from a model or backend name.

    Args:
        config: Explicit user-provided thinking config, or None.
        model: Model identifier.  Accepted for call-surface symmetry; no
            name matching is performed.
        backend_type: Backend type key.  Accepted for call-surface symmetry;
            no vendor matching is performed.

    Returns:
        A :class:`ThinkingConfig` -- the explicit config when provided,
        otherwise :class:`DisabledThinking`.
    """
    if config is not None:
        return config
    return DisabledThinking(enabled=False)


def get_thinking_budget_tokens(config: ThinkingConfig) -> int:
    """Return the reasoning token budget for *config*.

    Returns the configured max tokens for adaptive thinking, the explicit
    budget for enabled thinking, or ``0`` when thinking is disabled.
    """
    if isinstance(config, AdaptiveThinking):
        return config.max_tokens
    if isinstance(config, EnabledThinking):
        return config.budget_tokens
    return 0
