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

__doc__ = """Compaction mechanics helpers for :class:`CompactEngine`.

A pure leaf: it imports no engine symbols, so the dependency arrow stays
one-way (``engine -> _compaction``).  Owns the module-level machinery the
engine orchestrates -- input preparation, summary parsing and section
validation, tool-group sanitisation, the active-archive builder, the
token-budget fallback, and the shared regexes / section reminders they use.
"""


import re
from typing import Any

from encre.logging_config import get_logger
from encre.model_gateway import ModelGateway
from encre.utils.msg_shape import is_synthetic_user_message as _is_synthetic_user_message
from encre.utils.tokens import count_message_tokens
from encre.utils.tokens import (
    estimate_message_tokens as _estimate_message_tokens,  # engine re-export
)

logger = get_logger("encre.compact")

__all__ = [
    "_ANALYSIS_BLOCK_RE",
    "_COMPACT_PROMPT",
    "_PRIMARY_REQUEST_RE",
    "_SUMMARY_BLOCK_RE",
    "_SUMMARY_SECTION_REMINDER",
    "_SectionValidation",
    "_budget_fallback",
    "_build_compacted",
    "_build_post_compact_attachments",
    "_fit_text_to_tokens",
    "_estimate_message_tokens",
    "_fit_messages_to_budget",
    "_generate_summary",
    "_is_synthetic_user_message",
    "_keep_recent_for_window",
    "_prepare_compact_input",
    "_sanitize_tool_groups",
    "_segmented_rescue",
    "_validate_summary_sections",
    "compact_summary_token_budget",
    "extract_user_requirements",
]


COMPACT_MAX_OUTPUT_TOKENS = 16_384   # provider-side cap for the summary response
#: Number of most recent image blocks kept as descriptive stubs instead of
#: being collapsed to a bare ``[image]`` marker.
ACTIVE_ARCHIVE_KEEP_IMAGES = 2


from encre.compact._compaction_parts import (  # noqa: F401  (re-exported API)
    COMPACT_SUMMARY_TARGET_TOKENS,
    POST_COMPACT_ATTACHMENT_MAX_FILES,
    POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS,
    POST_COMPACT_ATTACHMENT_TOKEN_BUDGET,
    _POST_COMPACT_FILE_CHAR_CAP,
    _PRIMARY_REQUEST_RE,
    _budget_fallback,
    _build_compacted,
    _build_post_compact_attachments,
    _fit_text_to_tokens,
    _keep_recent_for_window,
    _sanitize_tool_groups,
    compact_summary_token_budget,
    extract_user_requirements,
)



_COMPACT_PROMPT = """CRITICAL: Respond with TEXT ONLY. Do NOT call any tools.
- Do NOT use file_read, bash, grep, or ANY other tool.
- You already have all the context you need in the conversation above.
- Tool calls will be REJECTED and will waste your only turn.

Your task is to extract the ESSENTIAL state so the work can resume in a fresh,
much smaller context.  Be ruthless about compression: keep decisions, binding
constraints, current task, changed files/symbols, open errors, and next step;
drop repetition, old discussion, raw logs and large code dumps.

Before writing the final summary, briefly plan (you may use <analysis> tags), then
emit the summary inside <summary>...</summary> with these concise sections:

1. Primary Request and Intent
2. Key Technical Concepts
3. Files and Code Sections (names/paths + one-line purpose, no large excerpts)
4. Errors and Fixes
5. Problem Solving
6. All User Messages (condensed: only still-binding instructions and latest
   requests; NEVER quote the full history)
7. Pending Tasks
8. Current Work (short, exact state right before this summary)
9. Optional Next Step

Rules:
- HARD LIMIT: the final <summary> must be under 1500 Chinese characters (or
  ~800 English words).  Shorter is better when detail is not essential.
- Be specific: file paths, function names, exact error messages, decisions.
- Prioritise the most recent information; summarise earlier history in a few bullets.
- Do not include raw tool outputs, full file contents, or every user message.
"""
_ANALYSIS_BLOCK_RE = re.compile(r"<analysis>[\s\S]*?</analysis>", re.IGNORECASE)
_SUMMARY_BLOCK_RE = re.compile(r"<summary>([\s\S]*?)</summary>", re.IGNORECASE)


def _prepare_compact_input(
    messages: list[dict[str, Any]],
    _system_prompt: str = "",
    token_budget: int = 0,
) -> list[dict[str, Any]]:
    """Strip images/documents from messages, add compact prompt.

    Image handling (P3): the most recent ``ACTIVE_ARCHIVE_KEEP_IMAGES``
    image blocks are kept with a brief description stub instead of the
    generic ``[image]`` marker, so the summary can reference them by
    position.  Older images are still collapsed to ``[image]`` to save
    tokens.  PDF/document content: similarly preserved for the most
    recent entries (text-extracted if available) and stubbed for the
    rest.

    Content is also length-capped so a single huge tool result does not
    blow the summary input budget.  When *token_budget* is positive the
    whole request is fitted into it (head anchor + newest tail), because
    an unbounded history overflows the provider window and the summary
    call itself fails.
    """
    # Pre-scan: identify which image/document blocks are recent enough
    # to keep with descriptive stubs.
    image_count = 0
    document_count = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    if block.get("type") == "image":
                        image_count += 1
                    elif block.get("type") == "document":
                        document_count += 1

    keep_image_threshold = max(0, image_count - ACTIVE_ARCHIVE_KEEP_IMAGES)
    keep_document_threshold = max(0, document_count - 2)
    image_seen = 0
    document_seen = 0

    result: list[dict[str, Any]] = []
    for msg in messages:
        content = msg.get("content", "")

        # Strip image/document blocks from array content
        if isinstance(content, list):
            text_parts = []
            for block in content:
                if isinstance(block, dict):
                    btype = block.get("type", "")
                    if btype == "text":
                        text_parts.append(block.get("text", ""))
                    elif btype == "image":
                        if image_seen >= keep_image_threshold:
                            # Recent image -- keep with a descriptive stub
                            # so the summary knows it exists.  We do not
                            # embed the bytes; we just note position.
                            alt = block.get("alt", "") or block.get("text", "")
                            stub = f"[recent image: {alt[:80]}]" if alt else "[recent image]"
                            text_parts.append(stub)
                        else:
                            text_parts.append("[image]")
                        image_seen += 1
                    elif btype == "document":
                        if document_seen >= keep_document_threshold:
                            # Recent document -- keep a short text stub.
                            text = block.get("text", "") or block.get("alt", "")
                            if isinstance(text, str) and len(text) > 400:
                                text = text[:400] + "..."
                            text_parts.append(
                                f"[recent document excerpt]\n{text}" if text
                                else "[recent document]"
                            )
                        else:
                            text_parts.append("[document]")
                        document_seen += 1
                    else:
                        text_parts.append(str(block)[:200])
            content = " ".join(text_parts)

        if isinstance(content, str) and len(content) > 80_000:
            content = content[:80_000] + "\n... [truncated for compact input]"

        new_msg = dict(msg)
        new_msg["content"] = content
        result.append(new_msg)

    if token_budget > 0:
        result = _fit_messages_to_budget(result, token_budget)

    # Append the compact instruction as a user message
    result.append({
        "role": "user",
        "content": _COMPACT_PROMPT,
    })
    return result


def _fit_messages_to_budget(
    messages: list[dict[str, Any]],
    token_budget: int,
) -> list[dict[str, Any]]:
    """Fit the conversation into *token_budget* for the summary request.

    Keeps the system messages and the first real user message (the task
    anchor -- the summary prompt explicitly asks for the primary request),
    then the newest messages that still fit.  The dropped middle is
    replaced by an explicit omission marker so the summariser knows the
    conversation was cut and does not fabricate continuity.
    """
    total = count_message_tokens(messages)
    if total <= token_budget:
        return messages

    head: list[dict[str, Any]] = []
    idx = 0
    while idx < len(messages) and messages[idx].get("role") == "system":
        head.append(messages[idx])
        idx += 1

    anchor_index = -1
    for i in range(idx, len(messages)):
        msg = messages[i]
        if msg.get("role") == "user" and not _is_synthetic_user_message(msg):
            anchor_index = i
            break

    head_tokens = count_message_tokens(
        head + ([messages[anchor_index]] if anchor_index >= 0 else [])
    )
    remaining = max(0, token_budget - head_tokens)

    tail_indices: list[int] = []
    used = 0
    for i in range(len(messages) - 1, idx - 1, -1):
        if i == anchor_index:
            continue
        tokens = _estimate_message_tokens(messages[i])
        if used + tokens > remaining:
            break
        tail_indices.append(i)
        used += tokens
    tail_indices.reverse()

    kept_indices = set(tail_indices)
    if anchor_index >= 0:
        kept_indices.add(anchor_index)

    # The newest message carries the current state -- it must never be the
    # one that falls off.  If even it exceeds the remaining budget, include a
    # truncated copy so the summary always knows where the work stands.
    newest_index = len(messages) - 1
    add_newest = newest_index >= idx and newest_index not in kept_indices
    if add_newest:
        kept_indices.add(newest_index)

    omitted = 0
    body: list[dict[str, Any]] = []
    for i in range(idx, len(messages)):
        if i not in kept_indices:
            omitted += 1
            continue
        msg = messages[i]
        if add_newest and i == newest_index:
            msg = dict(msg)
            content = msg.get("content", "")
            if isinstance(content, str):
                msg["content"] = content[: max(400, remaining * 2)]
        body.append(msg)

    result: list[dict[str, Any]] = list(head)
    if omitted > 0:
        result.append({
            "role": "user",
            "content": (
                f"[{omitted} earlier messages were omitted so the conversation "
                "fits the summarisation budget. Summarise what you can see and "
                "note the omission in the summary.]"
            ),
            "is_compact_input_marker": True,
        })
    result.extend(body)

    return _sanitize_tool_groups(result)


async def _generate_summary(
    backend: Any,
    messages: list[dict[str, Any]],
    *,
    extra_instruction: str = "",
    enable_caching: bool = False,
    max_tokens: int = COMPACT_MAX_OUTPUT_TOKENS,
) -> str | None:
    """Call the backend to produce a conversation summary.

    Uses a streaming request with:
    - thinking explicitly disabled
    - no tools
    - a compact output token budget
    - optional *extra_instruction* appended to the compact prompt (used
      to re-emphasise required sections when the first attempt was
      lossy)
    """
    text_parts: list[str] = []

    request_messages = messages
    if extra_instruction:
        # Inject the extra instruction as a fresh user message so the
        # model sees it in the same context as the original prompt.
        request_messages = [
            *messages,
            {"role": "user", "content": extra_instruction},
        ]

    # The compact input is a deepcopy of get_context_messages() -- the
    # compaction view spliced with the persisted tail.  That splice can cut
    # through the middle of a tool_call group (orphan tool results or an
    # incomplete assistant group), which OpenAI-compatible backends such as
    # DeepSeek reject with HTTP 400 ("role 'tool' must follow tool_calls").
    # Pair-repair here so every summary/verification call is safe, not just
    # the main-loop requests.
    request_messages = _sanitize_tool_groups(request_messages)

    # Provider-native compaction: when the provider can summarise server-side
    # (Anthropic compact_20260112 requires >= 50k input tokens), prefer it and
    # fall back to the local summary call if it returns nothing.
    if not extra_instruction:
        try:
            native = getattr(backend, "native_compact", None)
            if callable(native) and count_message_tokens(request_messages) >= 50_000:
                native_summary = await native(
                    request_messages,
                    max_tokens=max(512, min(COMPACT_MAX_OUTPUT_TOKENS, int(max_tokens))),
                )
                if native_summary and str(native_summary).strip():
                    cleaned = _ANALYSIS_BLOCK_RE.sub("", str(native_summary)).strip()
                    if cleaned:
                        return cleaned
        except Exception as exc:
            logger.debug("native compaction skipped: %s", exc)

    gateway = ModelGateway(backend)
    async for event in gateway.stream(
        messages=request_messages,
        tools=None,        # NO tools during compact
        tool_choice="none",
        temperature=0.0,
        max_tokens=max(512, min(COMPACT_MAX_OUTPUT_TOKENS, int(max_tokens))),
        stream=True,
        enable_caching=enable_caching,
    ):
        from encre.utils.types import BackendText
        if isinstance(event, BackendText) and event.text:
            text_parts.append(event.text)

    full_text = "".join(text_parts).strip()
    if not full_text:
        return None

    # Strip <analysis> block
    full_text = _ANALYSIS_BLOCK_RE.sub("", full_text)

    # Extract <summary> block
    m = _SUMMARY_BLOCK_RE.search(full_text)
    if m:
        return m.group(1).strip()

    # If no tags found, return the entire output
    return full_text





# ── P1 segmented rescue ─────────────────────────────────────


async def _segmented_rescue(
    messages: list[dict[str, Any]],
    backend: Any,
    _failure_count: int = 0,
    max_segments: int = 3,
    summary_budget: int = 0,
) -> list[dict[str, Any]] | None:
    """P1 circuit-breaker rescue: summarise in segments.

    When the full conversation cannot be summarised in one pass
    (context overflow, API error, etc.), we slice the messages into
    ``max_segments`` roughly-equal chunks and summarise each
    independently.  Each segment is small enough to succeed, and the
    concatenation gives us a richer summary than a single budget
    truncation.

    Returns a compacted message list, or ``None`` if every segment
    fails (caller should fall back to ``_budget_fallback``).
    """
    if len(messages) < 6:
        return None

    # Slice into segments at user-message boundaries so each segment
    # is a coherent chunk of the conversation.
    user_indices = [i for i, m in enumerate(messages) if m.get("role") == "user"]
    if len(user_indices) < 2:
        return None
    chunk_size = max(1, len(user_indices) // max_segments)
    boundaries = [user_indices[i] for i in range(0, len(user_indices), chunk_size)]
    if boundaries[-1] != len(messages):
        boundaries.append(len(messages))

    segment_summaries: list[str] = []
    try:
        _window = backend.context_window_size()
    except Exception:
        _window = 0
    _segment_budget = (
        max(2_000, _window - COMPACT_MAX_OUTPUT_TOKENS - 4_000)
        if _window > 0 else 0
    )
    summary_budget = summary_budget or compact_summary_token_budget(_window)
    seg_summary_tokens = max(512, summary_budget // max(1, min(len(boundaries) - 1, max_segments)))
    for seg_idx in range(len(boundaries) - 1):
        start = boundaries[seg_idx]
        end = boundaries[seg_idx + 1]
        segment = messages[start:end]
        if len(segment) < 2:
            continue
        try:
            seg_input = _prepare_compact_input(
                segment, "", token_budget=_segment_budget,
            )
            seg_summary = await _generate_summary(
                backend, seg_input, max_tokens=seg_summary_tokens,
            )
            if seg_summary and len(seg_summary) >= 50:
                segment_summaries.append(
                    f"### Segment {seg_idx + 1}\n{seg_summary.strip()}"
                )
        except Exception as exc:
            logger.warning(
                "segment %d failed: %s", seg_idx + 1, exc,
            )
            continue

    if not segment_summaries:
        return None

    # Build the result: system + combined summary + first user + last turns
    combined_summary = (
        "## Segmented Rescue Summary\n"
        "The full conversation was too large for a single summary, so it "
        "was split and summarised in segments.\n\n"
        + "\n\n".join(segment_summaries)
    )
    combined_summary = _fit_text_to_tokens(combined_summary, summary_budget)
    _tail_budget = int(_window * 0.16) if _window > 0 else 0
    rescued = _build_compacted(
        messages, combined_summary, "", "", "", tail_token_budget=_tail_budget,
    )
    if _window > 0 and count_message_tokens(rescued) > int(_window * 0.40):
        rescued = _build_compacted(
            messages, combined_summary, "", "", "", summary_only=True,
        )
    return rescued


# ── P2 summary validation ────────────────────────────────────


_REQUIRED_SECTION_HEADINGS: tuple[str, ...] = (
    "Primary Request and Intent",
    "Key Technical Concepts",
    "Files and Code Sections",
    "Errors and Fixes",
    "Problem Solving",
    "All User Messages",
    "Pending Tasks",
    "Current Work",
    "Optional Next Step",
)

#: Sections without which the summary cannot resume the work.  Missing any
#: of these means the summary silently lost the task -- only then is it
#: worth a rescue.  Cosmetic headings must never throw a summary away.
_CRITICAL_SECTION_HEADINGS: tuple[str, ...] = (
    "Primary Request and Intent",
    "All User Messages",
    "Current Work",
)


class _SectionValidation:
    """Result of :func:`_validate_summary_sections`."""

    __slots__ = ("critical_ok", "found", "missing", "ok")

    def __init__(self, found: list[str], missing: list[str]) -> None:
        self.found = found
        self.missing = missing
        self.ok = not missing
        lowered_missing = {m.lower() for m in missing}
        self.critical_ok = not any(
            c.lower() in lowered_missing for c in _CRITICAL_SECTION_HEADINGS
        )


def _validate_summary_sections(summary: str) -> _SectionValidation:
    """P2: confirm the model-generated summary covers the required sections.

    The compact prompt REQUIRES these headings; a missing heading usually
    means the model ran out of output tokens or hallucinated structure.
    Heading detection is intentionally cheap (case-insensitive substring)
    and is only used to decide whether one reminder retry is worthwhile --
    it never triggers an LLM verification call.
    """
    if not summary:
        return _SectionValidation(found=[], missing=list(_REQUIRED_SECTION_HEADINGS))

    found: list[str] = []
    missing: list[str] = []
    lowered = summary.lower()
    for heading in _REQUIRED_SECTION_HEADINGS:
        # Match either the literal heading or its lowercased prefix
        # (e.g. "1. Primary Request" or "### Primary Request and Intent")
        needle = heading.lower()
        if needle in lowered or needle[:25] in lowered:
            found.append(heading)
        else:
            missing.append(heading)
    return _SectionValidation(found=found, missing=missing)


_SUMMARY_SECTION_REMINDER = (
    "Your previous summary was missing some required sections.  "
    "Please RE-EMIT the full summary with ALL 9 sections present and clearly headed:\n"
    "1. Primary Request and Intent\n"
    "2. Key Technical Concepts\n"
    "3. Files and Code Sections\n"
    "4. Errors and Fixes\n"
    "5. Problem Solving\n"
    "6. All User Messages\n"
    "7. Pending Tasks\n"
    "8. Current Work\n"
    "9. Optional Next Step\n"
    "Wrap the response in <summary>...</summary> tags.  Do NOT skip any section.  "
    "Keep every section concise (total under 1500 Chinese characters / ~800 English "
    "words); condense 'All User Messages' instead of quoting the whole history."
)

