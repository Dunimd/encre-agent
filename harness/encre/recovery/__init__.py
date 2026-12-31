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

__doc__ = """Recovery subsystem for Encre.

One engine, one budget, one taxonomy:

* :mod:`encre.recovery.engine` -- the :class:`RecoveryEngine` that owns model
  round, post-stream and tool-call recovery decisions, plus the numeric
  :class:`RetryBudget`, the idempotency ledger and the retryable executor;
* :mod:`encre.recovery.loop` -- fallback arbitration and prompt builders.

Error classification lives in :mod:`encre.errors` (the single taxonomy).
"""

from encre.recovery.engine import (
    MAX_TOTAL_RECOVERIES_PER_TURN,
    UNKNOWN_ERROR_RETRY_LIMIT,
    IdempotencyJournalError,
    IdempotencyLedger,
    PostStreamAction,
    PostStreamDecision,
    RecoveryAction,
    RecoveryConfig,
    RecoveryDecision,
    RecoveryEngine,
    RecoveryState,
    RetryBudget,
    RetryableExecutor,
    compute_args_hash,
    compute_backoff,
    is_error_result,
    make_idem_key,
)
from encre.recovery.loop import can_fallback

__all__ = [
    "MAX_TOTAL_RECOVERIES_PER_TURN",
    "UNKNOWN_ERROR_RETRY_LIMIT",
    "IdempotencyJournalError",
    "IdempotencyLedger",
    "PostStreamAction",
    "PostStreamDecision",
    "RecoveryAction",
    "RecoveryConfig",
    "RecoveryDecision",
    "RecoveryEngine",
    "RecoveryState",
    "RetryBudget",
    "RetryableExecutor",
    "can_fallback",
    "compute_args_hash",
    "compute_backoff",
    "is_error_result",
    "make_idem_key",
]
