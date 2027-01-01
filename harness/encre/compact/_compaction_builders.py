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

__doc__ = """Compaction builders: the active archive and the post-compact attachments.

The second half of :mod:`encre.compact._compaction` (which re-exports every
name here): message-shaping helpers that assemble the compacted conversation
from the model summary and re-inject fresh file contents.  Pure leaf module --
no engine imports.
"""


import re
from typing import Any

from encre.utils.msg_shape import is_synthetic_user_message as _is_synthetic_user_message
from encre.utils.tokens import count_message_tokens, estimate_tokens

# Post-compact attachment re-injection (port of CC's POST_COMPACT budget):
# the summary mentions files but does not carry their contents, so the model
# tends to re-derive stale code from memory right after compaction.  Fresh
# contents of recently touched files are re-read from disk and injected
# under a strict total budget, most-recent first.
POST_COMPACT_ATTACHMENT_TOKEN_BUDGET = 12_000
POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS = 4_000
POST_COMPACT_ATTACHMENT_MAX_FILES = 6
#: Per-file read cap (chars) -- a single giant file must not eat the budget.
_POST_COMPACT_FILE_CHAR_CAP = POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS * 4

_PRIMARY_REQUEST_RE = re.compile(
    r"(?:#+\s*)?\d*\.?\s*Primary\s+Request\s+(?:and\s+Intent)?[:\]]*\s*\n(.*?)(?:\n(?:#+\s*)?\d*\.?\s*(?:Key|Files|Errors|Problem|All|Pending|Current|Workspace|Next)|$)",
    re.DOTALL | re.IGNORECASE,
)


#: Hard ceiling for the summariser output; compaction must stay small relative
#: to the window or a 128K model still receives an unusable ~100K context.
COMPACT_SUMMARY_TARGET_TOKENS = 8_192


def compact_summary_token_budget(window: int) -> int:
    """Return the token budget for a compaction summary.

    Targets ~6% of the active model's window with a hard ceiling so a large
    window cannot produce an oversized summary, and a floor that still leaves
    room for the required sections on small windows.
    """
    if window <= 0:
        return 4_096
    return max(2_048, min(COMPACT_SUMMARY_TARGET_TOKENS, int(window * 0.06)))


def _fit_text_to_tokens(text: str, max_tokens: int, *, keep_tail_ratio: float = 0.4) -> str:
    """Hard-cap *text* to *max_tokens* (estimated via count_message_tokens).

    Keeps the head and the tail (where Pending Tasks / Current Work live) and
    replaces the middle with an explicit omission marker when the model
    over-produces.
    """
    if not text or max_tokens <= 0:
        return text
    if count_message_tokens([{"role": "user", "content": text}]) <= max_tokens:
        return text
    marker = "\n... [middle of summary omitted to fit the context window] ...\n"

    def build(total_chars: int) -> str:
        head_len = max(0, int(total_chars * (1.0 - keep_tail_ratio)))
        tail_len = max(0, total_chars - head_len)
        tail = text[-tail_len:] if tail_len > 0 else ""
        return text[:head_len] + marker + tail

    lo, hi = 0, len(text)
    best = build(0)
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = build(mid)
        if count_message_tokens([{"role": "user", "content": cand}]) <= max_tokens:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def extract_user_requirements(summary: str) -> str:
    m = _PRIMARY_REQUEST_RE.search(summary)
    if m:
        req = m.group(1).strip()
        if len(req) > 800:
            req = req[:800] + "..."
        return (
            "=== User Requirements (extracted from compact summary) ===\n"
            f"{req}\n"
            "=== End User Requirements ==="
        )
    return ""


def _build_compacted(
    messages: list[dict[str, Any]],
    summary: str,
    workspace_context: str = "",
    _system_prompt: str = "",
    session_id: str = "",
    *,
    summary_only: bool = False,
    tail_token_budget: int = 0,
) -> list[dict[str, Any]]:
    """Build the compacted message list.

    Structure:
        [system message if present]
        [compact boundary marker + summary, wrapped with continuation rules]
        [post-compact working-file attachments]
        [post-compact active-context notice]
        [workspace context if present]
        [first user message -- task anchor]
        [last 4 complete turns, verbatim]

    The first user message is ALWAYS included so the model never forgets
    the original task.  Earlier compact blocks are dropped instead of
    stacked: re-compaction must never leave several contradictory summaries
    in context.
    """
    result: list[dict[str, Any]] = []

    # Keep system message
    for msg in messages:
        if msg.get("role") == "system":
            result.append(dict(msg))
            break

    # Compact boundary marker.  The wrapper tells the model how to resume:
    # without it the model tends to acknowledge the summary or recap the
    # conversation before working, which wastes the post-compact turn.
    summary_content = (
        "This session is being continued from a previous conversation that ran "
        "out of context. The summary below covers the earlier portion of the "
        "conversation.\n\n"
        f"{summary}\n\n"
        "Continue from where you left off without asking the user any further "
        "questions. Resume directly -- do not acknowledge the summary, do not "
        "recap what was happening, and do not preface the answer with "
        '"I\'ll continue" or similar.'
    )
    result.append({
        "role": "user",
        "content": summary_content,
        "name": "compact_summary",
        "is_compact_boundary": True,
        "is_compact_summary": True,
    })

    # Post-compact attachment re-injection: fresh-from-disk contents of the
    # most recently touched files, under a strict token budget (CC's
    # POST_COMPACT budget port).  Prevents the post-compact staleness trap
    # where the model rebuilds code from a summary's memory of a file.
    # Summary-only fallback (used when keeping recent turns would not shrink the
    # context): system + summary + archive hint only.  The summary already
    # preserves intent/key facts/current state, so keeping raw turns here only
    # made short/huge-message sessions grow after "compaction".
    attachments = _build_post_compact_attachments(messages) if not summary_only else ""
    if attachments:
        result.append({
            "role": "user",
            "content": attachments,
            "is_compact_attachments": True,
        })

    # Post-compact notice: older turns stay in the session history for the
    # user/UI, but the model has no archive-retrieval tool.  Do not promise a
    # request capability that does not exist; point it at re-reading files
    # instead so it never hallucinates recovery of unseen details.
    if session_id:
        result.append({
            "role": "user",
            "content": (
                "[Earlier turns were compacted out of the active context. The "
                "summary and working-file attachments above are the active "
                "context; if a detail is missing, re-read the relevant files "
                "before editing or ask the user to confirm.]"
            ),
            "is_compact_archive_hint": True,
        })

    if summary_only:
        return result

    if workspace_context:
        result.append({
            "role": "user",
            "content": workspace_context,
            "is_compact_context": True,
        })

    # Anchor: first REAL user message (task definition).  Synthetic
    # compaction blocks (previous summaries, archives, hints, workspace
    # context) are skipped so the anchor is the genuine original task even
    # when this session was already compacted before.
    first_user = None
    first_user_idx = -1
    for i, msg in enumerate(messages):
        if msg.get("role") == "user" and not _is_synthetic_user_message(msg):
            first_user = dict(msg)
            first_user_idx = i
            break
    if first_user:
        first_user = dict(first_user)
        _content = first_user.get("content")
        if isinstance(_content, str) and _content:
            _anchor_budget = (
                max(400, min(1_500, int(tail_token_budget * 0.10)))
                if tail_token_budget > 0 else 1_200
            )
            first_user["content"] = _fit_text_to_tokens(_content, _anchor_budget)
        result.append(first_user)

    # Protected messages: spec definitions and plan messages that must
    # survive compaction so the model never forgets the user's structured
    # requirements.  These are appended right after the first user anchor.
    for msg in messages:
        if msg.get("kind") in ("spec", "goal") or msg.get("is_plan"):
            mid = msg.get("id", "")
            if mid and mid in {m.get("id", "") for m in result}:
                continue
            result.append(dict(msg))

    # Last 4 turns -- increased from 2 to provide more recent context
    # Exclude synthetic (compaction-generated) user messages so that
    # accumulated compression passes don't push keep_from past real turns.
    user_idxs = [
        i for i, m in enumerate(messages)
        if m.get("role") == "user" and not _is_synthetic_user_message(m)
    ]
    if len(user_idxs) >= 4:
        keep_from = user_idxs[-4]
    elif len(user_idxs) >= 2:
        keep_from = user_idxs[-2]
    else:
        keep_from = 0
    keep_from = max(keep_from, first_user_idx if first_user_idx >= 0 else 0)

    seen_ids = {m.get("id", "") for m in result}
    # Budget-bounded recent tail (mirrors dsh-compaction-basic's retainRatio /
    # Claude Code microcompact tail): keep the newest verbatim messages that
    # fit within the retain budget instead of blindly keeping N whole turns.
    # A session with a few huge messages previously grew after compaction.
    tail_start = len(messages)
    if tail_token_budget > 0:
        used_tail = 0
        for i in range(len(messages) - 1, keep_from - 1, -1):
            m = messages[i]
            if (
                m.get("is_compact_summary")
                or m.get("is_compact_boundary")
                or m.get("is_compact_active_archive")
                or m.get("is_compact_archive_hint")
                or m.get("is_compact_attachments")
            ):
                continue
            t = count_message_tokens([m])
            if tail_start < len(messages) and used_tail + t > tail_token_budget:
                break
            used_tail += t
            tail_start = i
    for msg in messages[tail_start:]:
        # Never stack previous compaction artifacts into the new view.
        if (
            msg.get("is_compact_summary")
            or msg.get("is_compact_boundary")
            or msg.get("is_compact_active_archive")
            or msg.get("is_compact_archive_hint")
            or msg.get("is_compact_attachments")
        ):
            continue
        mid = msg.get("id", "")
        if mid and mid in seen_ids:
            continue
        if mid:
            seen_ids.add(mid)
        result.append(dict(msg))

    return _sanitize_tool_groups(result)


_NATIVE_CHECKPOINT_NOTE = (
    "[Earlier conversation context is stored as a provider-native compaction "
    "checkpoint for the original model provider. The preserved recent turns "
    "follow. If details before them are needed and the checkpoint cannot be "
    "replayed on the active provider, re-read the relevant files or ask the "
    "user to confirm.]"
)


def _split_native_compaction_input(
    messages: list[dict[str, Any]],
    *,
    tail_token_budget: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split history into the portion to natively compact and recent turns to keep.

    Provider-native compaction replaces *exactly* the messages sent to it.
    Sending the whole conversation and then also keeping a verbatim tail would
    duplicate context (and for Anthropic two overlapping compaction states).
    The latest real user turn always stays in the tail so the pending request
    still has an instruction to answer, even when that turn alone exceeds
    *tail_token_budget*.  Older synthetic compaction artifacts stay in the
    compacted prefix (the provider folds them into the new checkpoint) and
    never leak into the tail.
    """
    if not messages:
        return [], []

    def _tail_blocked(msg: dict[str, Any]) -> bool:
        return (
            msg.get("role") == "system"
            or _is_synthetic_user_message(msg)
            or bool(msg.get("native_compaction"))
        )

    start = -1
    first_body = -1
    for i, msg in enumerate(messages):
        if msg.get("role") != "system" and not _is_synthetic_user_message(msg):
            if first_body < 0:
                first_body = i
            if msg.get("role") == "user":
                start = i
    if start < 0:
        for i in range(len(messages) - 1, -1, -1):
            if messages[i].get("role") != "system":
                start = i
                break
    if start < 0:
        return [], []

    if tail_token_budget > 0 and start > 0:
        tail_now = [
            msg for msg in messages[start:] if not _tail_blocked(msg)
        ]
        used = count_message_tokens(tail_now)
        # Extend backward only at real-user turn boundaries, never absorbing
        # the earliest body message: older must keep at least one non-system
        # message for the provider compactor to summarize.
        candidate_users = [
            i for i in range(start - 1, first_body, -1)
            if messages[i].get("role") == "user"
            and not _is_synthetic_user_message(messages[i])
        ]
        for candidate in candidate_users:
            segment = [
                msg for msg in messages[candidate:start]
                if not _tail_blocked(msg)
            ]
            cost = count_message_tokens(segment)
            if used + cost > tail_token_budget:
                break
            used += cost
            start = candidate

    older = _sanitize_tool_groups([dict(msg) for msg in messages[:start]])
    tail = _sanitize_tool_groups([
        dict(msg) for msg in messages[start:] if not _tail_blocked(msg)
    ])
    return older, tail


def _build_native_compacted(
    system_messages: list[dict[str, Any]],
    record: dict[str, Any],
    summary: str,
    tail: list[dict[str, Any]],
    *,
    workspace_context: str = "",
) -> list[dict[str, Any]]:
    """Assemble the compacted view backed by a provider-native checkpoint.

    The checkpoint message carries the opaque replay record in
    ``native_compaction``; provider projections consume that record on the
    matching provider/endpoint and ignore the readable content, while other
    providers see the readable summary (Anthropic) or a truthful note
    (OpenAI opaque-only checkpoint) instead of undecodable state.
    """
    result: list[dict[str, Any]] = [
        dict(msg) for msg in system_messages if msg.get("role") == "system"
    ]
    if summary:
        content = (
            "This session is being continued from a conversation compacted by "
            "the model provider. The provider checkpoint below carries the "
            "authoritative earlier context; the readable summary is included "
            "for reference.\n\n"
            f"{summary}\n\n"
            "Continue from where the work left off without asking the user "
            "any further questions. Resume directly -- do not acknowledge the "
            "summary or recap what was happening."
        )
    else:
        content = _NATIVE_CHECKPOINT_NOTE
    result.append({
        "role": "user",
        "content": content,
        "name": "compact_summary",
        "is_compact_boundary": True,
        "is_compact_summary": True,
        "native_compaction": record,
    })
    if workspace_context:
        result.append({
            "role": "user",
            "content": workspace_context,
            "is_compact_context": True,
        })
    result.extend(dict(msg) for msg in tail)
    return result


def _build_post_compact_attachments(messages: list[dict[str, Any]]) -> str:
    """Build the post-compact attachment re-injection block.

    Walks the pre-compact tool messages in reverse, collects the most
    recently touched file paths (via the same path extractor the execute
    phase uses), re-reads them **fresh from disk** and packs their contents
    into a single block under :data:`POST_COMPACT_ATTACHMENT_TOKEN_BUDGET`.
    Fresh-from-disk matters: a file edited after the last read would
    otherwise resurface stale content.

    Returns an empty string when no file-bearing tool output exists (or
    nothing survived the budget) -- the caller then injects nothing.
    """
    import os

    from encre.utils.loop_helpers import _extract_file_path

    # Most recent unique paths first.
    paths: list[str] = []
    seen: set[str] = set()
    for msg in reversed(messages):
        if len(paths) >= POST_COMPACT_ATTACHMENT_MAX_FILES:
            break
        if msg.get("role") != "tool":
            continue
        content = msg.get("content", "")
        if not isinstance(content, str):
            content = str(content)
        fp = _extract_file_path(msg.get("name", ""), content)
        if not fp or fp in seen:
            continue
        seen.add(fp)
        paths.append(fp)

    used = 0
    kept: list[str] = []
    for fp in paths:
        if used >= POST_COMPACT_ATTACHMENT_TOKEN_BUDGET:
            break
        try:
            if not os.path.isfile(fp):
                continue
            with open(fp, encoding="utf-8", errors="replace") as fh:
                content = fh.read(_POST_COMPACT_FILE_CHAR_CAP)
        except OSError:
            continue
        if not content.strip():
            continue
        note = ""
        if len(content) >= _POST_COMPACT_FILE_CHAR_CAP:
            note = "\n... [truncated at cap]"
        entry = f"### {fp}\n```\n{content}{note}\n```"
        tk = estimate_tokens(entry)
        if tk > POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS:
            # Hard-cap overshoot: trim by characters to the per-file budget.
            keep_chars = max(200, POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS * 4)
            entry = f"### {fp}\n```\n{content[:keep_chars]}\n... [trimmed to per-file cap]\n```"
            tk = estimate_tokens(entry)
        if used + tk > POST_COMPACT_ATTACHMENT_TOKEN_BUDGET:
            continue
        kept.append(entry)
        used += tk

    if not kept:
        return ""
    return (
        "## Working Files (re-injected from disk after compaction)\n"
        "Fresh contents of the files touched most recently before the "
        "compaction.  They are authoritative -- do NOT rely on remembered "
        "versions from before the summary.\n\n"
        + "\n\n".join(kept)
    )


def _sanitize_tool_groups(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Remove / repair tool_call groups so the backend never rejects a turn.

    Handles two orphan shapes that both produce 400 errors -- the classic
    pause/resume failure where a cancelled turn leaves a half-finished
    assistant+tools block behind:

    1. **Orphan tool result** -- a ``role:tool`` message whose
       ``tool_call_id`` no preceding kept assistant declared. The backend
       rejects this as "tool_use_id not found". Fixed by dropping it.

    2. **Incomplete assistant group** -- an assistant ``tool_calls`` block
       missing one or more matching tool_results (a tool was cancelled mid
       turn before its result was written). The backend rejects this as
       "messages must end with a tool_result" / "insufficient tool messages".
       Fixed by synthesizing an error tombstone for each missing id, so the
       already-executed sibling results are preserved instead of dropping the
       whole group.

    An assistant block whose ``tool_calls`` carry no usable id at all is
    dropped together with its trailing tool messages, since it can never be
    matched.
    """
    if not messages:
        return messages

    # tombstone body reused for every synthesized missing result
    tombstone = (
        "[Error: This tool call's result was not persisted. "
        "The tool did not complete.]"
    )

    result: list[dict[str, Any]] = []
    # ids declared by the IMMEDIATELY preceding kept assistant group.  A
    # tool result is only valid while it stays inside the consecutive tool
    # run that directly follows that assistant.  DeepSeek/OpenAI validate
    # ADJACENCY ("Messages with role 'tool' must be a response to a
    # preceding message with 'tool_calls'"), so a result whose id was
    # declared earlier but separated from its host assistant by a
    # user/system message (duplicate result, late-arriving result after
    # pause/resume, interleaved steer injection) must be dropped, not kept.
    pending_declared: set[str] = set()
    # DeepSeek additionally validates GLOBAL uniqueness of every
    # tool_call_id across the whole request ("Duplicate value for
    # 'tool_call_id' ... HTTP 400"), so an id may be declared / answered at
    # most once no matter which group it belongs to.
    global_seen: set[str] = set()
    i = 0
    n = len(messages)
    while i < n:
        msg = messages[i]
        role = msg.get("role", "")

        if role == "tool":
            tid = msg.get("tool_call_id", "")
            # Keep only while still inside the tool run of the preceding
            # kept assistant and only if that assistant declared this id.
            if tid and tid in pending_declared:
                result.append(dict(msg))
            # else: orphan / duplicate / late result -> drop
            i += 1
            continue

        if role == "assistant" and msg.get("tool_calls"):
            tool_calls = msg["tool_calls"]
            # An aborted stream can commit the same tool_call twice inside
            # ONE assistant message.  Keep the first occurrence per id and
            # never re-declare an id an earlier kept group already used:
            # the API rejects duplicated ids within tool_calls just like
            # duplicated tool results.
            deduped_calls: list[dict[str, Any]] = []
            for tc in tool_calls:
                if not isinstance(tc, dict):
                    deduped_calls.append(tc)
                    continue
                cid = tc.get("id", "")
                if cid and (cid in global_seen or
                            any(c.get("id") == cid for c in deduped_calls)):
                    continue
                deduped_calls.append(tc)
            expected = {
                tc.get("id", "") for tc in deduped_calls if tc.get("id")
            }
            if not expected:
                # Assistant claims tool_calls but none have an id -- the
                # block can never be matched.  Drop it and any immediately
                # following tool messages so the API never sees an
                # unmatched tool_call block.
                i += 1
                while i < n and messages[i].get("role") == "tool":
                    i += 1
                continue

            # Collect following tool results (consecutive tool messages).
            j = i + 1
            found: set[str] = set()
            while j < n and messages[j].get("role") == "tool":
                tid = messages[j].get("tool_call_id", "")
                if tid:
                    found.add(tid)
                j += 1

            missing = expected - found
            # Keep the assistant + the FIRST result per declared id.  A
            # double-appended result (aborted turn retried) must not
            # survive twice -- the API rejects the duplicate id.  Any
            # other tool messages in the consecutive run are orphans
            # (their id belongs to no preceding kept assistant) -- drop.
            declared_results: list[dict[str, Any]] = []
            got: set[str] = set()
            for k in range(i + 1, j):
                tid = messages[k].get("tool_call_id")
                if tid in expected and tid not in got:
                    got.add(tid)
                    declared_results.append(dict(messages[k]))
            assistant_msg = dict(msg)
            assistant_msg["tool_calls"] = deduped_calls
            result.append(assistant_msg)
            pending_declared = set(expected)
            result.extend(declared_results)
            if missing:
                # Incomplete group -- synthesize tombstones for the missing
                # ids so the sibling results are preserved instead of
                # discarding the whole turn's work.
                for mid in missing:
                    result.append({
                        "role": "tool",
                        "tool_call_id": mid,
                        "content": tombstone,
                    })
            global_seen |= expected
            i = j
            continue

        # Any non-tool message (user / system / plain assistant) closes the
        # current tool run: results appearing after it can no longer be
        # paired adjacently with the earlier assistant.
        result.append(dict(msg))
        pending_declared = set()
        i += 1

    return result


def _keep_recent_for_window(context_window: int) -> int:
    """Scale the kept-recent-turns count by the model context window.

    Small-window models must retain fewer turns or the last-resort
    truncation itself still overflows the window.
    """
    if context_window <= 0:
        return 4
    if context_window >= 128_000:
        return 8
    if context_window >= 32_000:
        return 6
    if context_window >= 16_000:
        return 4
    return 2


def _fallback_token_budget(context_window: int) -> int:
    """Tokens a last-resort fallback view may occupy in *context_window*.

    Mirrors :func:`encre.compact.engine.compact_trigger_tokens`'s shape:
    reserve room for the model's output budget plus the autocompact buffer so
    a window-sized fallback view cannot itself overflow the provider request.
    """
    if context_window <= 0:
        return 0
    reserve = min(32_768, max(1_024, context_window // 4))
    buffer = min(13_000, max(500, context_window // 10))
    return max(256, context_window - reserve - buffer)


def _fallback_recent_units(
    items: list[tuple[int, dict[str, Any]]],
    target_messages: int,
) -> list[list[tuple[int, dict[str, Any]]]]:
    """Split non-system messages into complete conversational units.

    An assistant tool-call block and every immediately following ``role=tool``
    result form one indivisible unit; all other messages are one-message
    units.  ``_budget_fallback`` selects whole units from the tail so slicing
    never starts in the middle of a tool group (which would make sanitization
    drop recent results as orphans).
    """
    units: list[list[tuple[int, dict[str, Any]]]] = []
    end = len(items)
    while end > 0:
        msg = items[end - 1][1]
        if msg.get("role") == "tool":
            start = end - 1
            while start > 0 and items[start - 1][1].get("role") == "tool":
                start -= 1
            if (
                start > 0
                and items[start - 1][1].get("role") == "assistant"
                and items[start - 1][1].get("tool_calls")
            ):
                start -= 1
            units.append(items[start:end])
            end = start
            continue
        units.append(items[end - 1:end])
        end -= 1
    units.reverse()
    if target_messages <= 0:
        return []

    chosen: list[list[tuple[int, dict[str, Any]]]] = []
    kept = 0
    for unit in reversed(units):
        if chosen and kept + len(unit) > target_messages:
            break
        chosen.append(unit)
        kept += len(unit)
    chosen.reverse()
    return chosen


def _trim_fallback_messages(
    messages: list[dict[str, Any]],
    budget: int,
    *,
    protected_indexes: set[int],
) -> list[dict[str, Any]]:
    """Trim oversized text payloads until *messages* fits *budget* tokens.

    Keeps every selected message structurally intact (roles, tool_call ids,
    tool_call/tool_result pairing); only long ``content`` strings are cut,
    with an explicit omission marker.  Protected anchors are trimmed last.
    Several passes are used because char-to-token density varies by script.
    """
    if budget <= 0 or count_message_tokens(messages) <= budget:
        return messages
    trimmed = [dict(m) for m in messages]
    marker = "\n... [truncated to fit the context window]"
    totals = count_message_tokens(trimmed)
    for _ in range(8):
        if totals <= budget:
            break
        order = sorted(
            range(len(trimmed)),
            key=lambda idx: (
                idx in protected_indexes,
                -len(trimmed[idx].get("content"))
                if isinstance(trimmed[idx].get("content"), str)
                else 0,
            ),
        )
        changed = False
        for idx in order:
            if totals <= budget:
                break
            msg = trimmed[idx]
            if msg.get("role") == "system":
                continue
            content = msg.get("content")
            if not isinstance(content, str) or len(content) <= 240:
                continue
            msg_tokens = count_message_tokens([msg])
            other_tokens = max(0, totals - msg_tokens)
            allowance = budget - other_tokens
            if allowance >= msg_tokens or msg_tokens <= 0:
                continue
            scale = max(0.05, min(0.95, allowance / msg_tokens))
            cut = max(
                200,
                int((len(content) - len(marker)) * scale * 0.9),
            )
            new_content = content[:cut] + marker
            if len(new_content) >= len(content):
                continue
            updated = dict(msg)
            updated["content"] = new_content
            trimmed[idx] = updated
            totals = count_message_tokens(trimmed)
            changed = True
        if not changed:
            break
    return trimmed


def _budget_fallback(
    messages: list[dict[str, Any]],
    _context_window: int,
    keep_recent: int = 4,
) -> list[dict[str, Any]] | None:
    """Last-resort budget-based truncation when the model call fails.

    Keeps: system messages, the first real user message, spec/goal/plan
    anchors, and the newest complete conversational units (an assistant
    tool-call block plus all of its results).  The selection is deduplicated
    by original position (an anchor that is also recent appears once) and
    bounded by a real token budget derived from the active window, so a giant
    recent tool result cannot leave the fallback view over the provider
    limit.
    """
    keep_recent = min(keep_recent, _keep_recent_for_window(_context_window))
    if len(messages) <= keep_recent * 2 + 2:
        return list(messages)

    indexed = list(enumerate(messages))
    system_items = [(i, m) for i, m in indexed if m.get("role") == "system"]
    non_system = [(i, m) for i, m in indexed if m.get("role") != "system"]

    first_user_idx: int | None = None
    for i, m in non_system:
        if m.get("role") == "user" and not _is_synthetic_user_message(m):
            first_user_idx = i
            break

    protected_indexes: set[int] = set()
    selected: dict[int, dict[str, Any]] = {}
    for i, m in system_items:
        selected[i] = dict(m)
    if first_user_idx is not None:
        selected[first_user_idx] = dict(messages[first_user_idx])
        protected_indexes.add(first_user_idx)
    for i, m in non_system:
        if i == first_user_idx:
            continue
        if m.get("kind") in ("spec", "goal") or m.get("is_plan"):
            selected[i] = dict(m)
            protected_indexes.add(i)

    recent_units = _fallback_recent_units(non_system, keep_recent * 2)
    recent_units = [
        [item for item in unit if item[0] not in selected]
        for unit in recent_units
    ]
    recent_units = [unit for unit in recent_units if unit]

    budget = _fallback_token_budget(_context_window)

    def _current() -> list[dict[str, Any]]:
        ordered_system = [selected[i] for i, _ in system_items if i in selected]
        rest = [
            selected[i]
            for i in sorted(selected)
            if messages[i].get("role") != "system"
        ]
        return ordered_system + rest

    # Fit complete recent units newest-first; always keep the newest unit
    # even when it alone exceeds the budget (then trim its text below).
    kept_recent = 0
    for unit in reversed(recent_units):
        for i, m in unit:
            selected[i] = dict(m)
        if budget <= 0 or count_message_tokens(_current()) <= budget:
            kept_recent += 1
            continue
        for i, _ in unit:
            selected.pop(i, None)
        if kept_recent == 0:
            # The newest unit alone is over budget: keep it whole and let
            # _trim_fallback_messages shrink its text payloads below.
            for i, m in unit:
                selected[i] = dict(m)
        break

    combined = _current()
    if budget > 0:
        protected_positions = {
            pos
            for pos, msg in enumerate(combined)
            if any(msg is selected[i] for i in protected_indexes)
        }
        combined = _trim_fallback_messages(
            combined, budget, protected_indexes=protected_positions,
        )
    return _sanitize_tool_groups(combined)
