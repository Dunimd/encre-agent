#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

__doc__ = """Shared per-request model attempt/deadline budget (SPEC C.3).

Lives in its own module so transport retry helpers and the model gateway share
one counter type without bloating ``retry.py`` past the 800-line budget.
"""


import time
from contextvars import ContextVar
from typing import Any

#: Default retry budget for one standalone model request when no shared
#: turn ``RetryBudget`` is installed (bounded, never multiplicative).
DEFAULT_REQUEST_MAX_RETRIES: int = 3


class RequestAttemptBudget:
    """Single attempt + deadline budget spanning transport and recovery.

    When ``budget`` (the turn's ``RetryBudget``) is provided, retries draw
    directly from its ``"model"`` counter so transport-level retries and
    ``RecoveryEngine`` retries consume the **same** units (one counter, no
    multiplication).  Without a shared ``RetryBudget`` this object itself
    enforces ``max_retries``.  ``deadline_monotonic`` (when set) caps total
    elapsed time across both layers.
    """

    def __init__(
        self,
        budget: Any = None,
        *,
        max_retries: int = DEFAULT_REQUEST_MAX_RETRIES,
        timeout_seconds: float | None = None,
    ) -> None:
        self.budget = budget
        self.max_retries = max(0, int(max_retries))
        self.deadline_monotonic: float | None = (
            time.monotonic() + float(timeout_seconds)
            if timeout_seconds is not None and float(timeout_seconds) > 0
            else None
        )
        self.spent = 0

    def deadline_remaining(self) -> float | None:
        """Seconds left before the shared deadline (``None`` = unbounded)."""
        if self.deadline_monotonic is None:
            return None
        return max(0.0, self.deadline_monotonic - time.monotonic())

    @property
    def deadline_expired(self) -> bool:
        rem = self.deadline_remaining()
        return rem is not None and rem <= 0.0

    def spend(self) -> bool:
        """Consume one retry unit from the single shared counter (or local cap)."""
        if self.deadline_expired:
            return False
        if self.budget is not None and hasattr(self.budget, "try_spend"):
            ok = bool(self.budget.try_spend("model"))
            if ok:
                self.spent += 1
            return ok
        if self.spent >= self.max_retries:
            return False
        self.spent += 1
        return True


CURRENT_ATTEMPT_BUDGET: ContextVar[RequestAttemptBudget | None] = ContextVar(
    "encre_request_attempt_budget", default=None
)
