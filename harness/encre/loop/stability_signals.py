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

__doc__ = """Response signals and message repair for the turn loop.

Sections 1-4 of the stability helpers: message repair, empty/stub/deliberation/
truncated-tool-call detection and their retry copy.  Pure functions over the
turn's buffers, split out of :mod:`encre.loop.stability` (which re-exports
every name here so the historical import surface is unchanged).
"""

import re
from typing import Any

# ── Surrogate / control character patterns ────────────────────────────
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\n{4,}")


# ── 1. Message Repair ─────────────────────────────────────────────────


def repair_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repair message list before sending to the API.

    Fixes:
    - Role alternation: ensure user/assistant/tool roles alternate properly
    - Surrogate characters: remove invalid Unicode surrogates
    - Control characters: strip non-printable control chars
    - Excessive whitespace: collapse 4+ newlines to 2
    - Empty messages: remove or pad with whitespace
    - Tool call / tool result pairing: ensure every tool_call has a result

    Mirrors Hermes agent's message sanitization in conversation_loop.py.
    """
    if not messages:
        return messages

    repaired: list[dict[str, Any]] = []

    for msg in messages:
        msg = dict(msg)  # shallow copy
        role = msg.get("role", "")
        content = msg.get("content", "")

        # Strip surrogates and control characters from string content
        if isinstance(content, str):
            content = _SURROGATE_RE.sub("", content)
            content = _CONTROL_RE.sub("", content)
            content = _WHITESPACE_RE.sub("\n\n", content)
            msg["content"] = content

        # Also fix tool call arguments
        if role == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                args = tc.get("function", {}).get("arguments", "")
                if isinstance(args, str):
                    args = _SURROGATE_RE.sub("", args)
                    args = _CONTROL_RE.sub("", args)
                    tc["function"]["arguments"] = args

        # Skip completely empty messages (no content, no tool_calls, no tool_call_id)
        if not content and not msg.get("tool_calls") and not msg.get("tool_call_id"):
            continue

        # Pad empty assistant content when it has tool_calls (API requires content)
        if role == "assistant" and msg.get("tool_calls") and not content:
            msg["content"] = ""

        # Pad empty tool results (API requires non-null content)
        if role == "tool" and not content:
            msg["content"] = "(tool returned no output)"

        repaired.append(msg)

    # Fix role alternation: ensure the first message is system/user,
    # and tool messages are preceded by assistant with tool_calls.
    repaired = _fix_role_alternation(repaired)

    return repaired


def _fix_role_alternation(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure messages alternate properly for the chat completions API.

    Rules:
    - Consecutive same-role messages get merged
    - Tool messages are left untouched; pairing is handled separately
      by _sanitize_tool_groups so we don't insert empty tool_calls blocks
      that DeepSeek/OpenAI reject.
    - Leading assistant messages get a user placeholder
    """
    if not messages:
        return messages

    result: list[dict[str, Any]] = []

    for msg in messages:
        role = msg.get("role", "")

        # Merge consecutive same-role user/assistant messages.  We deep-copy
        # when mutating so the original session state is not affected.
        if result and result[-1].get("role") == role and role in ("user", "assistant"):
            prev = result[-1]
            prev_content = str(prev.get("content") or "")
            cur_content = str(msg.get("content") or "")
            if prev_content and cur_content:
                prev["content"] = prev_content + "\n" + cur_content
            elif cur_content:
                prev["content"] = cur_content
            # Merge tool_calls for assistant messages, preserving order.
            if role == "assistant" and msg.get("tool_calls"):
                prev_tc = list(prev.get("tool_calls") or [])
                prev_tc.extend(msg["tool_calls"])
                prev["tool_calls"] = prev_tc
            # Preserve ``reasoning_content`` across the merge.  The merged
            # assistant now owns both tool_call sets, and DeepSeek's
            # thinking mode (plus GLM interleaved / Kimi preserved thinking)
            # rejects the follow-up request with HTTP 400 when a tool-call
            # assistant lacks its ``reasoning_content`` -- dropping the
            # merged-away side's reasoning would reintroduce exactly that.
            if role == "assistant":
                prev_r = str(prev.get("reasoning_content") or "")
                cur_r = str(msg.get("reasoning_content") or "")
                if prev_r and cur_r:
                    prev["reasoning_content"] = prev_r + "\n" + cur_r
                elif cur_r:
                    prev["reasoning_content"] = cur_r
            # Preserve compact-layering markers from the merged message so a
            # real user instruction merged into a summary doesn't erase the
            # summary/archive/hint boundary the compact engine set.  Without
            # this, the model can no longer distinguish "summary" from "live
            # user instruction" after repair_messages runs.
            for _marker in (
                "is_compact_summary",
                "is_compact_boundary",
                "is_compact_active_archive",
                "is_compact_archive_hint",
            ):
                if msg.get(_marker) and not prev.get(_marker):
                    prev[_marker] = True
            continue

        result.append(dict(msg))

    # Ensure first non-system message is a user message
    first_idx = 0
    if result and result[0].get("role") == "system":
        first_idx = 1
    if first_idx < len(result) and result[first_idx].get("role") == "assistant":
        result.insert(
            first_idx,
            {
                "role": "user",
                "content": "(continue)",
            },
        )

    return result


# ── 2. Empty Response Detection ───────────────────────────────────────


def is_empty_response(
    text_parts: list[str],
    tool_call_buffers: dict[int, dict[str, Any]],
    thinking_parts: list[str],
) -> bool:
    """Return True if the model returned no usable content."""
    has_text = any(part.strip() for part in text_parts)
    has_tools = bool(tool_call_buffers)
    has_thinking = any(part.strip() for part in thinking_parts)
    return not (has_text or has_tools or has_thinking)


def build_empty_retry_message(retry_count: int) -> str:
    """Build the retry message for empty responses."""
    if retry_count == 1:
        return (
            "Your previous response was empty. Please provide a response. "
            "If you need to use a tool, do so. If you're done, say so explicitly."
        )
    return "Your response was empty again. You must respond with text or a tool call. Do not return an empty response."


# ── 2b. Stub Response Detection ──────────────────────────────────────
# A stub is a response that has *some* text (so is_empty_response is False)
# but is too brief to be a real deliverable — e.g. "I'll help you with that."
# or "Done!" — without any tool calls to back it up.
#
# This catches the #1 task-delivery failure mode: the model acknowledges the
# request but never actually starts working, and the auto-continue mechanism
# doesn't fire because token_budget is 0 or exhausted.

_STUB_PATTERNS: tuple[str, ...] = (
    "i'll help",
    "i will help",
    "let me help",
    "i can help",
    "i'll do",
    "i will do",
    "let me do",
    "i'll start",
    "i will start",
    "let me start",
    "i'll begin",
    "i will begin",
    "let me begin",
    "i'll look",
    "i will look",
    "let me look",
    "i'll check",
    "i will check",
    "let me check",
    "i'll try",
    "i will try",
    "let me try",
    "i'll see",
    "i will see",
    "let me see",
    "i'll work",
    "i will work",
    "let me work",
    "i'll get",
    "i will get",
    "let me get",
    "sure!",
    "of course!",
    "absolutely!",
    "no problem!",
    "i'll take",
    "i will take",
    "let me take",
    "i'll handle",
    "i will handle",
    "let me handle",
)

_STUB_COMPLETED_PATTERNS: tuple[str, ...] = (
    "done!",
    "finished!",
    "complete!",
    "all done",
    "all set",
    "that's it",
    "thats it",
    "here you go",
    "there you go",
)

# Responses with these markers are NOT stubs — they contain real deliverable
# content (code, file paths, structured output).
_REAL_CONTENT_MARKERS: tuple[str, ...] = (
    "```",  # code block
    "file:///",  # file reference
    ".py",
    ".js",
    ".ts",
    ".rs",
    ".go",
    ".java",  # file extensions
    "def ",
    "class ",
    "function ",
    "import ",  # code keywords
    "http://",
    "https://",  # URLs
)


def is_stub_response(
    text_parts: list[str],
    tool_call_buffers: dict[int, dict[str, Any]],
    thinking_parts: list[str],
    prompt: str = "",
) -> bool:
    """Return True if the model returned a suspiciously brief text-only response.

    A stub has:
    - Some text (not empty — empty is handled by :func:`is_empty_response`)
    - NO tool calls (a response with tools is never a stub)
    - Brief text (< 300 chars) that looks like an acknowledgment without action

    This catches the failure mode where the model says "I'll help you with
    that." or "Done!" without actually doing any work.  The auto-continue
    mechanism only fires when ``token_budget > 0``, so without this check a
    stub slips through to ``finish("stop")`` and the user gets nothing.

    Conservative by design — false negatives (missing a stub) are harmless,
    false positives (flagging a real response) waste one retry turn.
    """
    if tool_call_buffers:
        return False  # Has tool calls — not a stub
    text = "".join(text_parts).strip()
    if not text:
        return False  # Empty — handled by is_empty_response
    if len(text) > 300:
        return False  # Substantial text — probably a real response

    # If the model produced substantial thinking content, it may be
    # reasoning before acting — don't flag as stub.
    thinking = "".join(thinking_parts).strip()
    if len(thinking) > 200:
        return False

    # If the response contains real content markers, it's not a stub
    # even if it's short (e.g. a short code snippet).
    lowered = text.lower()
    for marker in _REAL_CONTENT_MARKERS:
        if marker in lowered:
            return False

    # Check for acknowledgment-only patterns ("I'll help", "Let me check", etc.)
    for pattern in _STUB_PATTERNS:
        if pattern in lowered:
            return True

    # "Done!" / "Finished!" without any tool calls this turn is suspicious.
    # Only flag if the user's prompt was substantial (a real task, not small
    # talk).  A 5-char "Done!" in response to "thanks" is fine.
    if prompt and len(prompt.strip()) > 50:
        for pattern in _STUB_COMPLETED_PATTERNS:
            if pattern in lowered and len(text) < 100:
                return True

    # Very short text (< 60 chars) in response to a substantial prompt
    # is suspicious even without a known stub pattern.
    return len(text) < 60 and bool(prompt) and len(prompt.strip()) > 100


def build_stub_retry_message(retry_count: int) -> str:
    """Build a nudge that tells the model to actually do the work.

    Unlike :func:`build_empty_retry_message` (for truly empty responses),
    this targets stubs where the model wrote a brief acknowledgment but
    never started working.  The message is forceful: *act now, don't narrate*.
    """
    if retry_count == 1:
        return (
            "[Your previous response was too brief to be a real deliverable. "
            "Do not just acknowledge the request — actually DO the work now. "
            "Use the appropriate tools to gather context, execute the task, "
            "and verify the result. A short text acknowledgment is NOT a "
            "deliverable. Act.]"
        )
    return (
        "[Your response is still too brief. You MUST take action NOW: "
        "call the appropriate tools, execute the task, and deliver a "
        "complete result. Do not stop with just text — act.]"
    )


# ── 2c. Deliberation Loop Detection ───────────────────────────────────────────────────────────────
# The mirror image of a stub: instead of a too-brief acknowledgment, the model
# produces a very LONG stream of internal monologue ("let me...", "OK, final
# decision...", "wait, let me reconsider...") that re-decides the same thing
# over and over, never emits a tool call, and never commits to an answer.
# Such a turn burns the entire token budget with zero delivery.

_DELIBERATION_MARKERS: tuple[str, ...] = (
    "let me",
    "i'll",
    "i will",
    "hmm",
    "wait,",
    "ok,",
    "okay,",
    "final decision",
    "reconsider",
    "should i",
    "maybe i",
    "on second thought",
    "alternatively",
    "i think i'll",
    "let me just",
    "let me reconsider",
    "actually,",
    "i'm torn",
    "ugh",
    "circular",
    "let me think",
)

_DELIBERATION_MIN_TOTAL_CHARS = 1500
# Classic loop: thinking-only monologue (visible text near-empty).
_DELIBERATION_MIN_MARKERS = 8
# Text-heavy monologue: verbose prose answers are the main false-positive
# risk, so require a much denser hedge pattern before flagging.
_DELIBERATION_MIN_MARKERS_TEXT_HEAVY = 12


def is_deliberation_loop(
    text_parts: list[str],
    tool_call_buffers: dict[int, dict[str, Any]],
    thinking_parts: list[str],
) -> bool:
    """Return True if the response is a long uncommitted deliberation monologue.

    A deliberation loop has:
    - NO tool calls (a response with tools made progress by definition)
    - A large combined volume of text and/or thinking (>= 1500 chars)
    - Heavy density of hedging/re-planning markers (tiered threshold)
    - No real deliverable content (no code blocks, file references, URLs)
    - No trailing question to the user (asking IS a legitimate exit)

    Thinking-only responses (empty visible text, long reasoning) are the
    classic case: the model re-decides the same question dozens of times,
    then the turn ends without acting or answering.  Conservative by design:
    false negatives are harmless, false positives waste one retry turn.
    """
    if tool_call_buffers:
        return False  # Has tool calls -- not stuck
    text = "".join(text_parts).strip()
    thinking = "".join(thinking_parts).strip()
    combined = f"{text}\n{thinking}".strip()
    if len(combined) < _DELIBERATION_MIN_TOTAL_CHARS:
        return False
    # Real deliverable content (code, files, links) is never a deliberation
    # loop, even when it is verbose.
    lowered = combined.lower()
    for marker in _REAL_CONTENT_MARKERS:
        if marker in lowered:
            return False
    # A response that ends by asking the user a question already took the
    # legitimate exit -- asking IS a deliverable, never nudge it.
    if text.rstrip().endswith("?"):
        return False
    marker_hits = sum(lowered.count(marker) for marker in _DELIBERATION_MARKERS)
    threshold = _DELIBERATION_MIN_MARKERS if len(text) < 300 else _DELIBERATION_MIN_MARKERS_TEXT_HEAVY
    return marker_hits >= threshold


def build_deliberation_retry_message(retry_count: int) -> str:
    """Build a nudge that forces the model out of a deliberation loop.

    The failure being corrected is endless internal re-planning: the model
    keeps re-deciding instead of acting OR asking.  The nudge explicitly
    authorizes the two -- and only two -- acceptable exits.
    """
    if retry_count == 1:
        return (
            "[Your previous response was hundreds of words of internal "
            "deliberation with no action and no answer. STOP deliberating. "
            "You must do exactly ONE of the following now: (a) act -- call "
            "the appropriate tools and execute the task, or (b) if a stored "
            "rule genuinely conflicts with the request, reply to the user "
            "with ONE short sentence stating the conflict and asking for "
            "confirmation. Long internal monologue is NOT a deliverable.]"
        )
    return (
        "[You are still deliberating instead of delivering. Decide NOW: "
        "either call the tools to do the work, or reply with ONE concise "
        "clarifying question to the user. Do not output any further "
        "re-planning or internal monologue.]"
    )


# ── 3. Truncated Tool Call Detection ──────────────────────────────────


def is_truncated_tool_call(tool_call_buffers: dict[int, dict[str, Any]]) -> bool:
    """Return True if any tool call has truncated/invalid JSON arguments."""
    for tc in tool_call_buffers.values():
        args = tc.get("arguments", "")
        if not args:
            return True
        if isinstance(args, str):
            stripped = args.strip()
            if not stripped:
                return True
            # Check if it looks like truncated JSON
            if stripped.startswith("{") and not stripped.endswith("}"):
                return True
            if stripped.startswith("[") and not stripped.endswith("]"):
                return True
            # Try to parse
            import json

            try:
                json.loads(stripped)
            except json.JSONDecodeError:
                # Could be truncated or just bad JSON
                if len(stripped) > 10:
                    return True
    return False


def build_truncated_retry_message(tool_name: str, args_preview: str) -> str:
    """Build the retry message for truncated tool calls."""
    return (
        f"The tool call for '{tool_name}' was truncated or had invalid arguments. "
        f"Arguments received: {args_preview[:200]}... "
        f"Please re-issue the tool call with complete, valid JSON arguments."
    )


# ── 4. Post-Tool Compression Check ────────────────────────────────────


def should_post_tool_compact(
    messages: list[dict[str, Any]],
    context_window: int,
    max_tokens: int,
    extra_tokens: int = 0,
) -> bool:
    """Return True if context should be compressed after tool execution.

    Delegates to the ONE canonical trigger (:func:`compact_trigger_tokens`
    via :func:`is_over_compact_threshold`).  The previous ratio-based
    check (80% of the window) disagreed with the pre-model trigger, so a
    turn could compact twice or not at all depending on which check ran.
    """
    from encre.compact.engine import is_over_compact_threshold

    return is_over_compact_threshold(
        messages,
        context_window,
        max_output_tokens=max_tokens,
        extra_tokens=extra_tokens,
    )

