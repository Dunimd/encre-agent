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

__doc__ = """Session -> renderer-message projection, shared by every transport.

The conversation a *client* may see is not the conversation the *model*
sees. Model-facing compaction blocks (the summary that replaces older
turns, the active archive, the archive hint, the workspace context) exist
only to keep the model inside its token budget; showing them to a user
would leak the compressed context back into the UI.

This module owns that projection so the WebSocket handler, the history
endpoints, the headless JSONL transport, and every protocol handler mixin
all agree on it. It is called both directly and through the thin delegating
wrapper
:meth:`encre_agent.protocol.handlers.base.BaseHandlers._renderer_session_messages`,
which keeps the ``self.`` call sites working without a second copy of the
projection logic.

Layer position: this sits at the very end of the response path. The Rust
core produces events, :mod:`encre_agent.protocol.session_router` delivers them,
and this module decides what a renderer is allowed to store or display. It
is pure Python with no async, no I/O, and no session mutation, so it is safe
to call synchronously from inside a websocket handler while the event loop
is otherwise busy.

Public API:
     :func:`renderer_session_messages` -- project a session to visible history.
"""

from typing import Any


def renderer_session_messages(
    session: Any,
    start: int = 0,
    stop: int | None = None,
) -> list[dict[str, Any]]:
    """Project the session's visible history for a renderer.

    The single decision point for "may the UI see this message?". Five
    classes of message are handled, in this order:

    - Role-``system`` messages are dropped entirely. They carry the model's
      system prompt, tool descriptions, and injected context -- none of it
      is user content, and serializing it into a history payload would both
      leak internals and bloat every history response.
    - Synthetic ``user`` messages (``is_synthetic``) are dropped entirely.
      They are loop plumbing -- context updates, retry nudges, grace
      prompts -- written with role ``user`` only because providers have no
      mid-conversation system role. Rendering them as user input would
      misattribute machine-generated context to the human.
    - A compaction summary or boundary is *not* dropped, it is replaced by a
      lightweight ``compact_notice`` entry. The client draws that as an
      inline "context compacted" strip inside its own turn, which keeps the
      visual timeline honest about where context was lost. Carrying only
      id/role/created_at deliberately avoids shipping the summary text.
    - Raw archive payloads (``is_compact_active_archive``,
      ``is_compact_archive_hint``, ``is_compact_context``) are dropped. They
      are the largest and most sensitive of the compaction blocks; the
      ``compact_notice`` entry already communicates that something happened.
    - UI notices (``compact`` records from ``Session.record_ui_notice``) are
      SPLICED IN at their anchored position as ``compact_notice`` entries.
      They are recorded in session metadata, not in the message branch, so the
      model never sees them -- but the renderer does, exactly like a tool
      call: the notice survives reload and marks where the context was
      compressed. This is the single compaction representation on the wire:
      summary/boundary markers and persisted notices both project as
      ``compact_notice``. Retired ``model_switch`` records are dropped.

    Everything else passes through untouched, including renderer-only tool
    ids, which the model-facing projection strips and the client genuinely
    needs for message correlation.

    Args:
        session: A session exposing :meth:`encre.session.Session.get_renderer_messages`,
            which returns unsanitised active-branch message copies. Typed as
            :obj:`Any` on purpose so the function works with both the real
            session object and the lightweight stubs used in tests and in
            headless replay.
        start: Optional slice start over the *filtered* stream. The tail-first
            resume path projects only the most recent messages through this so
            the ``session_ready`` frame stays small and the session opens
            instantly; the older range follows as page-wise backfill chunks.
        stop: Optional slice stop over the *filtered* stream (``None`` = end).

    Returns:
        A new list of message dicts. Entries that passed through are the
        caller's objects as returned by the session's own copy step;
        nothing on the session is mutated, so this projection is safe to
        call repeatedly without converging the session state.

    Note:
        ``id`` falls back to ``compact-marker-<index>`` when a summary
        message has no id of its own, which happens for blocks produced
        before ids were assigned. ``created_at`` falls back to ``timestamp``
        and then to ``0`` for the same reason. The divider must never be
        dropped from the stream just because metadata is missing. The
        fallback index is offset by ``start`` so sliced projections can never
        collide with markers produced by a sibling slice of the same session.
    """
    messages = session.get_renderer_messages()
    if start or stop is not None:
        messages = messages[start:stop]
    result: list[dict[str, Any]] = []
    # Parallel seq map: notices are anchored by ``seq_in_branch``, so the
    # splice below needs each projected entry's seq (``-1`` for messages
    # without one).
    entry_seqs: list[int] = []
    for message in messages:
        role = message.get("role")
        if role == "system" or role == "model_switch":
            # ``model_switch`` is a retired UI notice role: old transcripts
            # may still carry it in branch storage, but no client renders it.
            continue
        # Loop plumbing (context updates, retry nudges, grace prompts) is
        # role "user" with is_synthetic set; it is never user content.
        if role == "user" and message.get("is_synthetic"):
            continue
        # Summaries and boundaries stay in the stream, but only as the same
        # canonical notice entry persisted UI notices use; their text is
        # stripped so compressed context never reaches the renderer payload.
        if message.get("is_compact_summary") or message.get("is_compact_boundary"):
            seq = message.get("seq_in_branch")
            result.append({
                "id": message.get("id") or f"compact-notice-{start + len(result)}",
                "role": "compact_notice",
                "created_at": message.get("created_at") or message.get("timestamp") or 0,
            })
            entry_seqs.append(seq if isinstance(seq, int) else -1)
            continue
        # A loop retry after a context update can re-append the exact same real
        # user prompt back-to-back (with only skipped synthetic plumbing between
        # the two copies).  Show one bubble; the stored transcript is unchanged.
        if role == "user" and result and result[-1].get("role") == "user":
            _txt = message.get("content")
            _prev = result[-1].get("content")
            if isinstance(_txt, str) and _txt.strip() and isinstance(_prev, str) and _prev.strip() == _txt.strip():
                continue
        # The raw archive/context blocks carry the whole compressed history
        # and must be dropped outright rather than turned into markers.
        if (
            message.get("is_compact_active_archive")
            or message.get("is_compact_archive_hint")
            or message.get("is_compact_context")
        ):
            continue
        result.append(message)
        seq = message.get("seq_in_branch")
        entry_seqs.append(seq if isinstance(seq, int) else -1)
    _splice_ui_notices(session, result, entry_seqs)
    return result


def _splice_ui_notices(
    session: Any,
    result: list[dict[str, Any]],
    entry_seqs: list[int],
) -> None:
    """Splice persisted UI notices into a projected renderer stream in place.

    A notice recorded with watermark ``seq`` belongs AFTER the last message
    whose ``seq_in_branch`` is <= that watermark, which is exactly where the
    compaction consumed the context. Anchor id matching wins; when the anchor
    is not in this slice (tail-first history pages), a notice outside the
    slice's own seq window is skipped instead of being duplicated onto every
    page. Only ``compact`` notices are projected; retired notice kinds are
    ignored.
    """
    getter = getattr(session, "get_ui_notices", None)
    if not callable(getter):
        return
    try:
        notices = getter()
    except Exception:
        return
    if not notices:
        return
    projected_seqs = [s for s in entry_seqs if isinstance(s, int) and s >= 0]
    min_seq = min(projected_seqs) if projected_seqs else -1
    max_seq = max(projected_seqs) if projected_seqs else -1
    seen_ids = {
        str(entry.get("id"))
        for entry in result
        if entry.get("role") == "compact_notice" and entry.get("id")
    }
    for notice in sorted(notices, key=lambda n: (n.get("seq", -1), n.get("ts", 0))):
        if notice.get("kind", "") != "compact":
            continue
        notice_id = str(notice.get("id") or "")
        if notice_id and notice_id in seen_ids:
            continue
        seq = notice.get("seq", -1)
        # Anchor ids embed a seq, so a rebuilt/renumbered transcript
        # invalidates both the id and the watermark. Resolve the id first,
        # then fall back to the notice's timestamp, which is stable across
        # rebuilds -- the line then stays inside the round it belongs to.
        anchor_id = str(notice.get("anchor_id") or "")
        ts = notice.get("ts") or 0
        insert_at = -1
        if anchor_id:
            for i, entry in enumerate(result):
                if entry.get("id") == anchor_id:
                    insert_at = i + 1
                    break
        if insert_at < 0:
            # Missing anchor: only fall back when the notice's own seq lies
            # inside this projected window. Tail-first pages must not scoop up
            # notices belonging to an earlier page.
            if isinstance(seq, int) and projected_seqs and (seq < min_seq or seq > max_seq):
                continue
            for i, entry in enumerate(result):
                created = entry.get("created_at") or entry.get("timestamp") or 0
                if isinstance(created, (int, float)) and created and created <= ts:
                    insert_at = i + 1
        if insert_at < 0:
            # Predates this whole window (tail-first open): it belongs to
            # an earlier backfill page, not to the top of this one.
            continue
        entry: dict[str, Any] = {
            "id": notice_id or notice.get("id", ""),
            "role": "compact_notice",
            "created_at": notice.get("ts", 0),
            "anchor_id": notice.get("anchor_id", ""),
            "anchor_message_id": notice.get("anchor_message_id", ""),
            "anchor_segment_index": notice.get("anchor_segment_index", -1),
        }
        for key in ("old_tokens", "new_tokens", "old_count", "new_count"):
            if key in notice:
                entry[key] = notice[key]
        result.insert(insert_at, entry)
        entry_seqs.insert(insert_at, seq if isinstance(seq, int) else -1)
        if notice_id:
            seen_ids.add(notice_id)


def apply_live_stream_overlay(
    messages: list[dict[str, Any]],
    *,
    session_id: str,
    pending_text: str = "",
    pending_thinking: str = "",
) -> list[dict[str, Any]]:
    """Attach in-flight assistant output to a projected transcript.

    Resume projects only committed messages. While a turn is streaming, the
    partial assistant output lives in the loop's pending buffers until the
    assistant message is committed; reopening/reconnecting to that running
    session would otherwise show the last bubble blank or truncated and then
    append only the remaining deltas. The overlay is display-only: it copies
    the affected message dict (and its segment list) so the session's own
    transcript is never mutated.

    Args:
        messages: Projected renderer messages (``renderer_session_messages``).
        session_id: Owning session id, used for a stable synthetic message id.
        pending_text: Accumulated assistant text not yet committed.
        pending_thinking: Accumulated reasoning text not yet committed.

    Returns:
        The original list when nothing is pending, otherwise a new list with
        the pending text/thinking appended to the current assistant bubble or
        a new assistant entry after the last user/notice record.
    """
    text = pending_text or ""
    thinking = pending_thinking or ""
    if not text and not thinking:
        return messages
    out: list[dict[str, Any]] = [
        dict(m) if isinstance(m, dict) else m for m in messages
    ]
    last_user_idx = -1
    last_assistant_idx = -1
    for i, m in enumerate(out):
        if not isinstance(m, dict):
            continue
        if m.get("role") == "user":
            last_user_idx = i
        elif m.get("role") == "assistant":
            last_assistant_idx = i
    target_idx = -1
    if last_assistant_idx > last_user_idx:
        if not any(
            isinstance(m, dict) and m.get("role") == "compact_notice"
            for m in out[last_assistant_idx + 1:]
        ):
            target_idx = last_assistant_idx
    new_segments: list[dict[str, Any]] = []
    if thinking:
        new_segments.append({"kind": "thinking", "text": thinking})
    if text:
        new_segments.append({"kind": "text", "text": text})
    if target_idx >= 0:
        msg = out[target_idx]
        raw_segments = msg.get("segments")
        segs = [
            dict(s) if isinstance(s, dict) else s
            for s in (raw_segments or [])
            if isinstance(s, dict)
        ]
        if not segs:
            existing_thinking = msg.get("reasoning_content") or ""
            if existing_thinking:
                segs.append({"kind": "thinking", "text": str(existing_thinking)})
            existing_content = msg.get("content") or ""
            if isinstance(existing_content, list):
                existing_content = "".join(
                    str(b.get("text", "")) for b in existing_content if isinstance(b, dict)
                )
            if existing_content:
                segs.append({"kind": "text", "text": str(existing_content)})
            for tc in msg.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                tid = str(tc.get("id") or "")
                if tid:
                    segs.append({"kind": "tool", "tool_id": tid})
        segs.extend(new_segments)
        msg["segments"] = segs
        if thinking:
            prev_think = str(msg.get("reasoning_content") or "")
            msg["reasoning_content"] = (
                prev_think + "\n\n" + thinking if prev_think else thinking
            )
        if text:
            existing_text = msg.get("content") or ""
            if isinstance(existing_text, list):
                existing_text = "".join(
                    str(b.get("text", "")) for b in existing_text if isinstance(b, dict)
                )
            msg["content"] = (
                str(existing_text) + text if existing_text else text
            )
        return out
    out.append({
        "id": f"live-stream-{session_id}",
        "role": "assistant",
        "content": text,
        "reasoning_content": thinking or None,
        "segments": new_segments,
        "created_at": 0,
        "is_live_stream": True,
    })
    return out


__all__ = ["renderer_session_messages", "apply_live_stream_overlay"]
