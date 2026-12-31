#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """ContextVar-scoped execution lease for side-effect fencing.

One run (session turn, delegated job) installs its ``(kernel, claim)`` pair via
:func:`execution_fence_scope`.  Every child task spawned inside the run
inherits a reference to the same :class:`FenceContext`, so:

* heartbeat renewals update ``ctx.claim`` for every concurrent tool task;
* a lost-lease detection sets ``ctx.lost`` and blocks *all* subsequent
  side-effecting capability executions immediately (fail-closed), even
  between heartbeat ticks or before the next durable re-read.
"""


import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from encre.execution.kernel import ExecutionClaim, ExecutionKernel, LostExecutionOwnership

__all__ = [
    "FenceContext",
    "assert_side_effect_fence",
    "current_fence_context",
    "execution_fence_scope",
]


@dataclass
class FenceContext:
    """Mutable per-run lease holder shared by all tasks of one execution."""

    kernel: ExecutionKernel
    claim: ExecutionClaim
    lost: bool = False
    lost_reason: str = ""
    extra: dict = field(default_factory=dict)

    def update_claim(self, claim: ExecutionClaim) -> None:
        if not self.lost:
            self.claim = claim

    def mark_lost(self, reason: str = "execution lease lost") -> None:
        self.lost = True
        if reason and not self.lost_reason:
            self.lost_reason = reason


_CURRENT_FENCE: ContextVar[FenceContext | None] = ContextVar(
    "encre_execution_fence", default=None
)


@contextmanager
def execution_fence_scope(kernel: ExecutionKernel, claim: ExecutionClaim) -> Iterator[FenceContext]:
    """Install ``(kernel, claim)`` as the active lease for the current context."""
    ctx = FenceContext(kernel=kernel, claim=claim)
    token = _CURRENT_FENCE.set(ctx)
    try:
        yield ctx
    finally:
        _CURRENT_FENCE.reset(token)


def current_fence_context() -> FenceContext | None:
    """Return the active :class:`FenceContext` if running inside a leased run."""
    return _CURRENT_FENCE.get()


async def assert_side_effect_fence() -> None:
    """Verify the active execution lease before a non-readonly side effect.

    No-op when called outside a leased run (standalone gateway use).  Inside a
    leased run, raises :class:`LostExecutionOwnership` (alias
    ``StaleFenceError`` / ``ExecutionOwnershipError``) if the lease expired,
    was superseded, was cancelled/settled, or the heartbeat already reported
    loss.  Never silently converts a stale claim into an allowed write.
    """
    ctx = _CURRENT_FENCE.get()
    if ctx is None:
        return
    if ctx.lost:
        raise LostExecutionOwnership(ctx.lost_reason or "execution ownership lost")
    if not ctx.claim.valid():
        ctx.mark_lost("execution lease expired locally")
        raise LostExecutionOwnership(ctx.lost_reason)
    try:
        await asyncio.to_thread(ctx.kernel.verify, ctx.claim)
    except LostExecutionOwnership as exc:
        ctx.mark_lost(str(exc) or "execution fence verification failed")
        raise
