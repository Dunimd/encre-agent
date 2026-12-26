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

import re
from typing import Any

from encre.errors import WithheldError  # noqa: F401
from encre.logging_config import get_logger
from encre.model_gateway import create_model_port



async def adjudicate_deliberation(
    backend: Any,
    text_parts: list[str],
    thinking_parts: list[str],
) -> bool:
    """Confirm the deliberation-loop heuristic with a cheap LLM verdict.

    The heuristic casts a wide net; this one-shot call (tiny output budget,
    no tools, no conversation history) asks the model itself to classify
    the flagged monologue, so verbose but legitimate answers are never
    interrupted by a nudge.  Returns True to proceed with the nudge.

    Any adjudication failure falls back to the heuristic verdict (True):
    availability problems must not change loop behaviour.
    """
    if backend is None:
        return True
    text = "".join(text_parts).strip()
    thinking = "".join(thinking_parts).strip()
    monologue = text if len(text) >= len(thinking) else thinking
    if len(monologue) > 4000:
        monologue = monologue[:2000] + "\n[...]\n" + monologue[-2000:]
    try:
        verdict = (
            await create_model_port(backend).complete(
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "You are a strict output classifier reviewing the LAST "
                            "response of an AI coding agent.\n\nRESPONSE:\n"
                            f"{monologue}\n\nClassify the response:\n"
                            "- DELIVERABLE: it concretely answers the user's request, "
                            "or presents a committed result, summary, or question as "
                            "this turn's answer.\n"
                            "- LOOP: it is an uncommitted internal deliberation "
                            "monologue -- repeatedly re-deciding and hedging without "
                            "acting or answering.\n\n"
                            "Reply with exactly one word: DELIVERABLE or LOOP."
                        ),
                    }
                ],
                max_tokens=8,
            )
        ).strip().upper()
        return "LOOP" in verdict or "DELIVERABLE" not in verdict
    except Exception:
        return True


logger = get_logger(__name__)

# ── Limits ────────────────────────────────────────────────────────────
MAX_EMPTY_RESPONSE_RETRIES = 2
MAX_TRUNCATED_TOOL_CALL_RETRIES = 2
MAX_STUB_RESPONSE_RETRIES = 2
MAX_DELIBERATION_RETRIES = 2
MAX_MESSAGE_REPAIR_DEPTH = 50
MAX_STEER_MESSAGES = 5


from encre.loop.runtime_prompts import (  # noqa: F401  (re-exported helpers)
    _get_runtime_loader,
    _load_runtime_meta,
    _load_runtime_text,
)
from encre.loop.stability_budget import (  # noqa: F401  (re-exported section 10)
    BudgetState,
    build_auto_continue_message,
    build_delegation_guidance,
    build_grace_message,
)
from encre.loop.stability_signals import (  # noqa: F401  (re-exported sections 1-4)
    _fix_role_alternation,
    build_deliberation_retry_message,
    build_empty_retry_message,
    build_stub_retry_message,
    build_truncated_retry_message,
    is_deliberation_loop,
    is_empty_response,
    is_stub_response,
    is_truncated_tool_call,
    repair_messages,
    should_post_tool_compact,
)


# ── 6. Interrupt / Abort Check ────────────────────────────────────────


class InterruptSignal:
    """Lightweight interrupt signal that can be checked cheaply."""

    def __init__(self) -> None:
        self._aborted = False

    def abort(self) -> None:
        self._aborted = True

    @property
    def is_aborted(self) -> bool:
        return self._aborted

    def reset(self) -> None:
        self._aborted = False


def check_interrupt(loop: Any) -> bool:
    """Return True if the loop should abort before the next API call.

    Checks the loop's cancel flag and any pending interrupt signals.
    """
    # Check the loop's existing _cancelled() method
    cancelled = getattr(loop, "_cancelled", lambda: False)
    if callable(cancelled):
        try:
            return bool(cancelled())
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    # Check for abort event
    cancel_event = getattr(loop, "_cancel_event", None)
    if cancel_event is not None:
        try:
            return cancel_event.is_set()
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    return False


# ── Requirement change detection ──────────────────────────────────────

_REQUIREMENT_CHANGE_KEYWORDS: tuple[str, ...] = (
    "actually",
    "instead",
    "change",
    "forget",
    "ignore",
    "different",
    "new plan",
    "instead of",
    "rethink",
    "reconsider",
    "new approach",
    "scrap",
    "abandon",
    "never mind",
    "on second thought",
    "let me rephrase",
    "let me clarify",
    "change of plan",
    "actually, don't",
    "actually, do",
    "forget what i said",
    "disregard",
    "start over",
    "from scratch",
    "different direction",
    "new requirement",
    "changed my mind",
)


def _detect_requirement_change(prompt: str) -> str:
    """Detect whether *prompt* signals a mid-conversation requirement change.

    Returns the matched keyword phrase (for logging) or an empty string
    when no change is detected.  Used by the loop to invalidate the cached
    user requirements summary so the next compact produces a fresh anchor.

    This is a heuristic -- it catches the most common "I changed my mind"
    patterns without requiring an LLM call.  False positives (detecting a
    change when none happened) are safe: they just cause a fresh compact
    summary, which is harmless.
    """
    if not prompt:
        return ""
    lowered = prompt.lower()
    for kw in _REQUIREMENT_CHANGE_KEYWORDS:
        if kw in lowered:
            return kw
    return ""


# ── 7. Tombstone Generation ───────────────────────────────────────────


def build_tombstone_messages(
    tool_call_buffers: dict[int, dict[str, Any]],
    reason: str,
    reasoning_content: str = "",
) -> list[dict[str, Any]]:
    """Build tombstone messages for orphaned tool calls.

    When the streaming is interrupted or the model fails mid-response,
    any tool_use blocks that were emitted need matching tool_result
    blocks or the API will reject the next request.

    Unlike the simple orphan cleanup in recovery_loop.py, tombstones
    also include a placeholder assistant message so the conversation
    history clearly shows where the interruption happened.  That
    placeholder carries the orphaned ``tool_calls`` (each tool result
    must have an owning assistant message or the OpenAI-protocol
    endpoints reject the request) and the reasoning captured before the
    interruption: DeepSeek's thinking mode requires the
    ``reasoning_content`` of every tool-call assistant to be passed back
    in all subsequent requests (HTTP 400 "must be passed back"
    otherwise).

    Mirrors Claude Code's tombstone pattern in query.ts.
    """
    tombstones: list[dict[str, Any]] = []

    # Rebuild the orphaned tool_calls the interrupted attempt emitted so
    # the tombstone assistant owns the tool results that follow.
    orphaned_calls: list[dict[str, Any]] = []
    for tc in tool_call_buffers.values():
        tc_id = tc.get("id", "") or tc.get("_client_id", "")
        if not tc_id:
            continue
        orphaned_calls.append(
            {
                "id": tc_id,
                "type": "function",
                "function": {
                    "name": str(tc.get("name", "")),
                    "arguments": str(tc.get("arguments", "") or "{}"),
                },
            }
        )

    # Add a placeholder assistant message marking the interruption
    if tool_call_buffers:
        placeholder: dict[str, Any] = {
            "role": "assistant",
            "content": f"[Response interrupted: {reason}]",
        }
        if orphaned_calls:
            placeholder["tool_calls"] = orphaned_calls
            if reasoning_content:
                placeholder["reasoning_content"] = reasoning_content
        tombstones.append(placeholder)

    # Add tool_result blocks for each orphaned tool call
    for tc in tool_call_buffers.values():
        tc_id = tc.get("id", "") or tc.get("_client_id", "")
        if not tc_id:
            continue
        tombstones.append(
            {
                "role": "tool",
                "tool_call_id": tc_id,
                "name": tc.get("name", ""),
                "content": f"[Tool execution was interrupted: {reason}]",
                "is_error": True,
            }
        )

    return tombstones








# ── 9. Thinking Prefill ───────────────────────────────────────────────


def build_thinking_prefill(
    prompt: str,
    *,
    enabled: bool = False,
    hint: str = "",
) -> str | None:
    """Build a thinking block prefill to guide the model.

    When enabled, this returns a partial thinking block that the model
    will continue from, helping it start reasoning immediately.

    Mirrors Hermes agent's thinking prefill in conversation_loop.py.
    """
    if not enabled:
        return None

    # Build a brief thinking hint based on the prompt.  The hint copy lives
    # in prompts/runtime/ (category "runtime"), never hardcoded in Python.
    if not hint:
        if "?" in prompt:
            hint = _load_runtime_text("thinking_prefill_question") or "Let me analyze this question step by step."
        elif "error" in prompt.lower() or "bug" in prompt.lower():
            hint = _load_runtime_text("thinking_prefill_bug") or "Let me investigate this issue systematically."
        else:
            hint = _load_runtime_text("thinking_prefill_default") or "Let me think about the best approach."

    return hint





# ── 11. /steer Injection ──────────────────────────────────────────────

# Priority levels for queued steer messages.  Interactive injections (user
# /steer, UI steering) jump ahead of background / automation backlogs so a
# long-running automated batch can never starve a human operator.  Drain is
# ordered by (priority, FIFO sequence).
INTERACTIVE_PRIORITY = 0
BACKGROUND_PRIORITY = 10


class SteerQueue:
    """Queue for user mid-conversation instruction injections.

    Users can inject instructions via /steer commands while the agent
    is running. These are queued and drained before each API call.

    Mirrors Hermes agent's /steer mechanism.

    Also carries a ``system_messages`` queue: mid-conversation *system*
    instructions (stage transitions, stuck-recovery nudges, dynamic
    policy changes) that should reach the model as ``role: system`` rather
    than ``role: user``.  Unlike the system prompt prefix -- which is
    rewritten each turn -- these are appended as discrete system messages
    so the model treats them as authoritative directives layered on top of
    its standing instructions, and so the base system prompt stays
    cache-stable.
    """

    def __init__(self) -> None:
        self._queue: list[tuple[int, int, str]] = []  # (priority, seq, message)
        self._seq = 0
        self._system_messages: list[str] = []
        self._max = MAX_STEER_MESSAGES

    def push(self, message: str, priority: int = INTERACTIVE_PRIORITY) -> None:
        """Add a steer message to the queue.

        Lower *priority* values are delivered first (interactive injections
        by default; background / automation producers pass
        ``BACKGROUND_PRIORITY``).  FIFO order is preserved within a level.
        """
        if len(self._queue) < self._max:
            self._queue.append((priority, self._seq, message))
            self._seq += 1
            logger.info("[steer] queued instruction (priority=%d): %s", priority, message[:80])

    def push_system(self, message: str) -> None:
        """Queue a mid-conversation *system* instruction.

        System messages are injected as ``role: system`` entries (after the
        base system prompt, before the user/assistant history) rather than
        rewritten into the prefix.  Used for stage transitions, stuck
        recovery, and dynamic directives that should not perturb the cached
        base prompt.
        """
        if not message or not message.strip():
            return
        if len(self._system_messages) < self._max:
            self._system_messages.append(message)
            logger.info("[steer] queued system instruction: %s", message[:80])

    def drain(self) -> list[str]:
        """Drain and return all queued steer messages, priority then FIFO."""
        if not self._queue:
            return []
        self._queue.sort(key=lambda item: (item[0], item[1]))
        items = [message for _priority, _seq, message in self._queue]
        self._queue.clear()
        return items

    def drain_system(self) -> list[str]:
        """Drain and return all queued system messages."""
        if not self._system_messages:
            return []
        items = list(self._system_messages)
        self._system_messages.clear()
        return items

    @property
    def has_pending(self) -> bool:
        return bool(self._queue)

    @property
    def has_pending_system(self) -> bool:
        return bool(self._system_messages)


def build_steer_injection(steer_messages: list[str]) -> str:
    """Build a user message from queued steer instructions."""
    if not steer_messages:
        return ""
    if len(steer_messages) == 1:
        return _load_runtime_text("steer_single", message=steer_messages[0]) or f"[User instruction mid-conversation]\n{steer_messages[0]}"
    parts = "\n".join(f"- {m}" for m in steer_messages)
    return _load_runtime_text("steer_multi", items=parts) or f"[User instructions mid-conversation]\n{parts}"


# ── 12. Standing Orders Reminder ──────────────────────────────────────
# A per-turn reminder of the binding pre-action governance constraints
# (recall memory first, clarify ambiguity, checkpoint long chains, disclose
# assumptions, honour authority precedence).  Merged into the LAST user
# message on fresh user turns so the model re-arms its constraints right
# before it starts responding -- mirroring the existing guidance-merge
# pattern used for evolution feedback and advisor notes.


def build_standing_orders_reminder() -> str:
    """Build the standing-orders reminder injected on fresh user turns.

    The reminder text lives in ``prompts/reminders/standing_orders_reminder.prompt``
    (category ``reminders``) so prompt copy is never hardcoded in Python.
    Returns an empty string when the file cannot be loaded so the loop
    degrades gracefully.
    """
    try:
        return _get_runtime_loader().load("standing_orders_reminder", category="reminders")
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("[standing_orders] reminder load failed: %s", exc)
        return ""


def append_to_last_user_message(messages: list[dict[str, Any]], suffix: str) -> None:
    """Append *suffix* to the last ``user`` message in *messages* in place.

    Uses a shallow copy of the target dict so the original session messages
    are not mutated (mirrors ``_merge_into_last_user`` in loop.py).  No-op
    when no user message exists or *suffix* is empty.
    """
    if not suffix or not messages:
        return
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            msg = dict(messages[i])
            existing = str(msg.get("content") or "")
            msg["content"] = existing + "\n\n" + suffix
            messages[i] = msg
            return


# ── 13. Checkpoint Hard-Gate ─────────────────────────────────────────
# THE single authority on when a long autonomous chain pauses.  The prompt
# copies of this rule (mandatory_constraints Gate 4, task_completion's
# "Boundary of Keep Going", standing-orders rule 3) are gone: a pause
# instruction stated in the system prompt competes with -- and historically
# beat -- the instruction to finish the job.  The model now hears about
# pausing only when this gate actually fires, via
# prompts/runtime/checkpoint_message.prompt.
#
# The gate is register-scoped.  ``chat`` and ``answer`` turns are not
# autonomous work chains at all, so no threshold applies; ``work`` gets a
# budget high enough to finish a real job (reading a project, wiring a change,
# verifying it) in one pass instead of being truncated at step five.

#: Consecutive tool-call steps allowed in the ``work`` register before the loop
#: forces a checkpoint.  Kept as a module-level constant because tests and
#: diagnostics probe it; ``checkpoint_threshold_for`` is what the loop uses.
CHECKPOINT_TOOL_STEP_THRESHOLD = 12

#: Per-register pause budget.  ``0`` means the gate is disabled for that
#: register -- no pause message is ever injected on chat or answer turns.
_CHECKPOINT_THRESHOLDS: dict[str, int] = {
    "chat": 0,
    "answer": 0,
    "work": CHECKPOINT_TOOL_STEP_THRESHOLD,
}


def checkpoint_threshold_for(register: str) -> int:
    """Return the pause budget for *register*; ``0`` disables the gate.

    An unknown register falls back to the ``work`` budget: pausing too rarely
    is recoverable, but treating an unclassified turn as "never pause" would
    let an unattended chain run without a checkpoint.
    """
    return _CHECKPOINT_THRESHOLDS.get(register or "work", CHECKPOINT_TOOL_STEP_THRESHOLD)


def build_checkpoint_message(steps: int) -> str:
    """Build the checkpoint user message handed to the model.

    Text lives in ``prompts/runtime/checkpoint_message.prompt`` (category
    ``runtime``) so prompt copy is never hardcoded in Python.  ``{{steps}}``
    is substituted with the actual step count.  Returns an empty string when
    the file cannot be loaded so the loop degrades gracefully.
    """
    try:
        return _get_runtime_loader().load_with_context(
            "checkpoint_message",
            category="runtime",
            steps=str(steps),
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("[checkpoint] message load failed: %s", exc)
        return ""


def _checkpoint_authorization_patterns() -> list[str]:
    """Return the hands-off authorization phrases from the runtime prompt file."""
    meta = _load_runtime_meta("autonomous_authorization_patterns")
    patterns = meta.get("patterns")
    if isinstance(patterns, list):
        return [str(p).lower() for p in patterns if str(p).strip()]
    return []


def recent_user_texts(messages: list[dict[str, Any]], limit: int = 4) -> list[str]:
    """Return the most recent genuine user texts in *messages* (newest last).

    Used by :func:`checkpoint_gate_relaxed` so an authorisation granted a turn
    ago still counts.  Synthetic injections are filtered out -- the
    ``[CONTEXT UPDATE]`` delta entries, the checkpoint message itself, and the
    steering blocks -- because those are runtime chatter, not user speech.
    """
    texts: list[str] = []
    for msg in reversed(messages):
        if msg.get("role") != "user":
            continue
        content = str(msg.get("content") or "").strip()
        if not content or content.startswith(
            ("[CONTEXT UPDATE]", "[User instruction", "[User instructions", "## Checkpoint", "=== Standing Orders")
        ):
            continue
        if "Checkpoint — Pause and Hand Back" in content or "Checkpoint \u2014 Pause" in content:
            continue
        texts.append(content)
        if len(texts) >= limit:
            break
    texts.reverse()
    return texts


def checkpoint_gate_relaxed(
    latest_user_prompt: str,
    recent_user_prompts: list[str] | None = None,
) -> bool:
    """Return True when the user has explicitly authorised a hands-off run.

    Matches the user's instruction(s) (lowercased) against the phrases in
    ``prompts/runtime/autonomous_authorization_patterns.prompt``.  A match means
    the user asked the agent to work unattended, so pausing mid-chain would
    fight their explicit intent.

    ``recent_user_prompts`` is scanned as well as the current message: an
    authorisation given one turn earlier ("just run it all yourself, I'm going
    out") is still standing for the task it was given for, and requiring the
    user to re-authorise every turn made the gate effectively permanent.
    """
    texts = [latest_user_prompt or ""]
    texts.extend(recent_user_prompts or [])
    combined = "\n".join(texts).lower()
    if not combined.strip():
        return False
    return any(pattern in combined for pattern in _checkpoint_authorization_patterns())


def count_consecutive_tool_steps(messages: list[dict[str, Any]]) -> int:
    """Count consecutive assistant tool-calling turns since the last user message.

    Walks *messages* backwards from the end, counting assistant messages that
    carried ``tool_calls``, stopping at the first ``user`` message (the most
    recent user turn resets the run).  Tool-result entries and text-only
    assistant messages are skipped -- only turns that actually invoked tools
    count as steps.  This is the code-side mirror of the prompt-level
    checkpoint gate.
    """
    steps = 0
    for msg in reversed(messages):
        role = msg.get("role")
        if role == "user":
            break
        if role == "assistant" and msg.get("tool_calls"):
            steps += 1
    return steps


# ── Drive no-progress detection ──────────────────────────────────────
# Shared by every automatic drive (auto round cap, standing-goal gate): an
# identical fingerprint for two consecutive rounds means the model repeated
# itself instead of working.  ONE implementation, so the drives cannot drift.


def drive_signature(messages: Any) -> tuple | None:
    """Fingerprint the work done since the last user/auto-prompt message.

    The drives compare consecutive rounds: an identical fingerprint means the
    model repeated the same tool calls (or the same text-only reply) and is
    making no progress -- the infinite-loop failure mode (e.g. running the
    same terminal command, or re-sending the same completion report, every
    round).
    """
    if not messages:
        return None
    start = 0
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            start = i
            break
    tool_parts: list[tuple[str, str]] = []
    text_parts: list[tuple[str, str]] = []
    for msg in messages[start:]:
        if msg.get("role") != "assistant":
            continue
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            tool_parts.append((
                str(fn.get("name") or tc.get("name") or ""),
                str(fn.get("arguments") or ""),
            ))
        content = msg.get("content")
        if isinstance(content, str) and content.strip():
            text_parts.append(("text", content.strip()[:300]))
    # Tool work is the progress signal; prose is only a fallback for
    # text-only rounds (the model often paraphrases the same result).
    if tool_parts:
        return tuple(tool_parts)
    return tuple(text_parts) if text_parts else None


def normalize_drive_signature(sig: tuple) -> tuple:
    """Collapse a drive signature to its stable, language-agnostic shape.

    Volatile noise (numbers/timestamps in tool arguments, hex ids, whitespace
    and case drift in prose) is masked so a model that re-emits the same
    action with a fresh timestamp still fingerprints identically.  Pure
    character-class math -- no language or vocabulary hardcoding.
    """
    out: list[tuple[str, str]] = []
    for kind, body in sig:
        body = str(body)
        body = re.sub(r"[0-9a-f]{8,}", "#", body, flags=re.IGNORECASE)
        body = re.sub(r"\d+", "#", body)
        body = re.sub(r"\s+", " ", body).strip().lower()
        out.append((kind, body))
    return tuple(out)
