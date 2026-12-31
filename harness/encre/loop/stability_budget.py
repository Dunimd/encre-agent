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

__doc__ = """Token-budget state and grace-call copy for the turn loop.

Section 10 of the stability helpers, split out of :mod:`encre.loop.stability`
(which re-exports every name here so the historical import surface is
unchanged).
"""

from encre.loop.runtime_prompts import _load_runtime_text


# ── 10. Budget Grace Call ─────────────────────────────────────────────


class BudgetState:
    """Tracks token budget and whether a grace call has been used.

    The state persists across compaction (the loop instance is not rebuilt
    on compact) AND across session restarts -- ``used_tokens`` /
    ``max_tokens`` / ``grace_used`` are checkpointed to session metadata by
    ``checkpoint()`` so a restarted session resumes the same budget instead
    of resetting to zero.  Mirrors Claude Code's task_budget beta which
    accrues across compact boundaries.
    """

    META_KEY = "budget_state"

    def __init__(self, *, max_tokens: int = 0, grace_enabled: bool = True) -> None:
        self.max_tokens = max_tokens
        self.used_tokens = 0
        self.grace_enabled = grace_enabled
        self._grace_used = False

    @property
    def is_exhausted(self) -> bool:
        return self.max_tokens > 0 and self.used_tokens >= self.max_tokens

    @property
    def can_grace(self) -> bool:
        """Return True if a grace call is available."""
        return self.grace_enabled and self.is_exhausted and not self._grace_used

    def use_grace(self) -> None:
        self._grace_used = True

    def add_usage(self, tokens: int) -> None:
        self.used_tokens += tokens

    def checkpoint(self) -> dict:
        """Return a serialisable snapshot for session-metadata persistence."""
        return {
            "max_tokens": self.max_tokens,
            "used_tokens": self.used_tokens,
            "grace_enabled": self.grace_enabled,
            "grace_used": self._grace_used,
        }

    @classmethod
    def restore(cls, snapshot: dict | None, *, fallback_max: int = 0) -> BudgetState:
        """Rebuild a BudgetState from a checkpointed snapshot.

        When *snapshot* is missing or malformed, returns a fresh state with
        ``fallback_max`` (the current config's token_budget).  This keeps a
        restarted session resuming its accrued budget.
        """
        if not isinstance(snapshot, dict):
            return cls(max_tokens=fallback_max)
        try:
            state = cls(
                max_tokens=int(snapshot.get("max_tokens", fallback_max) or fallback_max),
                grace_enabled=bool(snapshot.get("grace_enabled", True)),
            )
            state.used_tokens = int(snapshot.get("used_tokens", 0) or 0)
            state._grace_used = bool(snapshot.get("grace_used", False))
            return state
        except (TypeError, ValueError):
            return cls(max_tokens=fallback_max)


def build_grace_message(remaining_work: str = "") -> str:
    """Build the grace call message when budget is exhausted."""
    msg = _load_runtime_text("grace_message") or (
        "Token budget exhausted. This is a grace call - please wrap up your "
        "current task concisely. Provide a summary of what was done and "
        "what remains."
    )
    msg = msg.replace("{{remaining_work_suffix}}", "")
    if remaining_work:
        msg += f"\n\nRemaining work: {remaining_work}"
    return msg.strip()


def build_auto_continue_message(progress_context: str = "") -> str:
    """Build a message that nudges the model to continue where it left off.

    Mirrors Claude Code's token budget auto-continue
    (query/tokenBudget.ts:checkTokenBudget): when the model stops early but
    still has budget, inject a concise nudge so it keeps going rather than
    forcing the user to say "continue".

    Args:
        progress_context: Optional real progress state (Plan-Do-Review step
            graph, or verification-ledger / error-tool run state).  Appended
            verbatim after the nudge so the continuation decision is grounded
            in facts; empty means the plain nudge, unchanged.

    Returns:
        The synthetic continuation nudge message.
    """
    msg = _load_runtime_text("auto_continue_message") or (
        "[Continue from where you left off. Do NOT repeat work already done. Keep going with the next task or step.]"
    )
    if progress_context:
        msg = f"{msg}\n\n{progress_context}"
    return msg


def build_delegation_guidance() -> str:
    """Build the coordinator-style delegation guidance for the system prompt.

    Mirrors Claude Code's coordinator mode (coordinatorMode.ts): the main
    agent should *understand* a complex task itself, then delegate
    self-contained subtasks to sub-agents (via the ``agent`` tool
    tools) with explicit, actionable instructions -- rather than blindly
    forwarding the user's words and saying "based on your findings".

    This is guidance, not enforcement: the model retains full tool access
    but is steered toward good delegation hygiene on large multi-step work.
    """
    return _load_runtime_text("delegation_guidance") or (
        "=== Delegation Guidance (coordinator mode) ===\n"
        "For complex, multi-step, or parallelisable work, DELEGATE to sub-agents "
        "via the `agent` tool instead of doing everything yourself.\n"
        "When delegating:\n"
        "1. UNDERSTAND the task yourself first -- read the relevant code, grasp "
        "the goal -- so you can write a precise brief.\n"
        "2. Give each sub-agent a SELF-CONTAINED instruction: full context, exact "
        "file paths, and the expected deliverable. Do NOT just forward the user's "
        "words or say 'based on your findings'.\n"
        "3. Run independent sub-tasks in PARALLEL (pass a `tasks` array to the "
        "agent tool).\n"
        "4. After results return, SYNTHESISE them yourself: verify, resolve "
        "conflicts, decide the next step. You own the outcome.\n"
        "5. Cite file:line in your final answer. Do not restate sub-agent output "
        "verbatim -- extract what matters.\n"
        "=== End Delegation Guidance ==="
    )
