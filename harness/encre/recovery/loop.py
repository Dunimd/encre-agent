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

from typing import Any

# --- Recovery limits ---
MAX_OUTPUT_TOKENS_RECOVERY_LIMIT = 3
ESCALATED_MAX_TOKENS = 64_000


def build_max_tokens_recovery_message() -> str:
    return (
        "Output token limit hit. Resume directly — no apology, no recap of what you "
        "were doing. Pick up mid-thought if that is where the cut happened. Break "
        "remaining work into smaller pieces."
    )


def build_slot_escalation_message() -> str:
    return (
        "[Output limit reached. Please continue from where you left off. "
        "Be concise — your full output budget is now available.]"
    )


def can_fallback(config: Any) -> bool:
    """Whether a model fallback is possible.

    True when a legacy single ``fallback_model`` is configured, or when the
    config has at least two enabled models (indicator + at least one other),
    or when an explicit target model list is set.
    """
    legacy = bool(
        getattr(config, "fallback_model", "")
        and getattr(config, "fallback_model", "") != getattr(config, "model", "")
    )
    if legacy:
        return True
    if getattr(config, "target_model_ids", None):
        return True
    resolver = getattr(config, "get_enabled_models", None)
    if callable(resolver):
        try:
            return len(resolver()) >= 2
        except Exception:
            return False
    models = getattr(config, "models", None)
    if models:
        enabled = [m for m in models if getattr(m, "enabled", True)]
        return len(enabled) >= 2
    return False


