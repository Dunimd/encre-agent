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

__doc__ = """Low-level persistence helpers for :mod:`encre.session.persistence`.

Split out of the persistence mixin module (which re-exports every name here):
the store read/write primitives, the turn-key listing, the payload digest,
canonical transcript loading (turn files + view + trajectory-event gap fill +
encrypted session.db recovery-mirror fallback), transcript search, compaction
lineage, write-path extraction and the orphan tool-call tombstone injector.
"""


import hashlib
import json
import pathlib
import re
from datetime import UTC, datetime
from typing import Any

from encre.kernel.services import get_store
from encre.utils.loop_helpers import tool_call_name
from encre.utils.msg_shape import is_synthetic_user_message
from encre.logging_config import get_logger

logger = get_logger("encre.session")


def _read_text(key: str) -> str | None:
    """Read one stored document, or ``None`` when the key is absent."""
    data = get_store().read(key)
    return None if data is None else data.decode("utf-8")


def _write_text(key: str, payload: str) -> None:
    """Store one UTF-8 document through the active store."""
    get_store().write(key, payload.encode("utf-8"))


def _payload_digest(payload: bytes) -> bytes:
    """Return a stable 16-byte digest used to detect an unchanged write.

    Saves used to re-encrypt and rewrite every ``turn_NNNN.json`` on each dirty
    flush, so the cost of saving a session grew with its whole history even
    though only the tail turns can change.  Comparing payload digests keeps the
    write set proportional to what actually changed.
    """
    return hashlib.blake2b(payload, digest_size=16).digest()


def is_turn_filename(name: str) -> bool:
    """Return whether *name* is a numbered transcript turn file."""
    return (
        name.startswith("turn_")
        and name.endswith(".json")
        and name[5:-5].isdigit()
    )


def _normalize_store_key(key: str) -> str:
    """Normalize a store key to forward slashes for stable comparisons.

    ``FileStore.list`` returns platform-native separators on Windows while
    turn write/keep keys use ``PurePosixPath``; without normalization every
    old ``turn_0000..N`` key looks absent from ``keep`` and gets deleted right
    after being rewritten, eating the front of the transcript on each save.
    """
    return str(key).replace("\\", "/")


def _turn_keys(dirpath: str) -> list[str]:
    """Return the session's ``turn_NNNN.json`` keys in order."""
    return sorted(
        _normalize_store_key(entry.key)
        for entry in get_store().list(dirpath)
        if not entry.is_dir and is_turn_filename(entry.name)
    )


def load_turn_messages_with_digests(
    dirpath: str,
) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """Load valid turn files plus their payload digests.

    The digests let a loaded session skip unchanged turn files on its first
    save instead of re-encrypting the whole history; the merged transcript
    floor is what the save guard compares against.
    """
    messages: list[dict[str, Any]] = []
    digests: dict[str, bytes] = {}
    for key in _turn_keys(dirpath):
        raw = _read_text(key)
        if not raw:
            continue
        try:
            turn_messages = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(turn_messages, list):
            valid = [m for m in turn_messages if isinstance(m, dict)]
            messages.extend(valid)
            digests[key] = _payload_digest(raw.encode("utf-8"))
    return messages, digests


def _load_turn_messages(dirpath: str) -> list[dict[str, Any]]:
    """Load every valid turn file in order as one flat transcript."""
    messages, _ = load_turn_messages_with_digests(dirpath)
    return messages


def _read_view(dirpath: str) -> tuple[str | None, list[dict[str, Any]]]:
    """Return ``(branch_id, messages)`` carried by ``view.json`` when valid."""
    view_key = str(
        pathlib.PurePosixPath(str(dirpath).replace("\\", "/")) / "view.json"
    )
    raw = _read_text(view_key)
    if not raw:
        return None, []
    try:
        view = json.loads(raw.strip())
    except json.JSONDecodeError:
        return None, []
    branch_id: str | None = None
    if isinstance(view, dict):
        raw_messages = view.get("messages")
        if isinstance(view.get("branch_id"), str):
            branch_id = view["branch_id"]
    elif isinstance(view, list):
        raw_messages = view
    else:
        return None, []
    if not isinstance(raw_messages, list):
        return branch_id, []
    return branch_id, [m for m in raw_messages if isinstance(m, dict)]


def _message_seq(message: dict[str, Any]) -> int | None:
    """Return the branch sequence number of a message, if recoverable."""
    seq = message.get("seq_in_branch")
    if isinstance(seq, int):
        return seq
    mid = message.get("id")
    if isinstance(mid, str) and ":M:" in mid:
        tail = mid.rsplit(":M:", 1)[1]
        if tail.isdigit():
            return int(tail)
    return None


def _active_branch_id(dirpath: str) -> str:
    """Read the session's active branch id without a full session load."""
    meta_key = str(
        pathlib.PurePosixPath(str(dirpath).replace("\\", "/")) / "meta.json"
    )
    raw = _read_text(meta_key)
    if not raw:
        return "br_0001"
    try:
        meta = json.loads(raw.strip())
    except json.JSONDecodeError:
        return "br_0001"
    branch = meta.get("active_branch_id") if isinstance(meta, dict) else None
    return branch if isinstance(branch, str) and branch else "br_0001"


def _sort_key(item: tuple[int, dict[str, Any]]) -> tuple[int, int, int]:
    idx, message = item
    role = message.get("role")
    seq = _message_seq(message)
    if role == "system" and seq is None:
        return (0, -1, idx)
    if seq is None:
        return (1, idx, idx)
    return (1, seq, idx)


def _message_merge_key(message: dict[str, Any], idx: int) -> Any:
    """Identity key for merging turn files with the view recovery copy."""
    mid = message.get("id")
    if mid:
        return ("id", mid)
    seq = _message_seq(message)
    if seq is not None:
        return ("seq", seq, message.get("role"))
    if message.get("role") == "system":
        return ("system",)
    return ("noid", idx)


def _merge_transcript_messages(
    turn_messages: list[dict[str, Any]],
    view_messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge turn files with the view recovery copy without duplicates.

    Turn-file payloads win on the same message id because they carry the
    complete message (tool calls, structured blocks) while a compacted view
    may hold a summary/older projection.  Messages only present in the view
    (the common partial-turn-file case) fill the missing prefix.
    """
    if not view_messages:
        return turn_messages
    if not turn_messages:
        return view_messages
    merged: dict[Any, dict[str, Any]] = {}
    order: list[Any] = []
    for idx, msg in enumerate(view_messages):
        key = _message_merge_key(msg, idx)
        if key not in merged:
            merged[key] = msg
            order.append(key)
    for idx, msg in enumerate(turn_messages):
        key = _message_merge_key(msg, len(view_messages) + idx)
        if key not in merged:
            merged[key] = msg
            order.append(key)
        else:
            merged[key] = msg
    combined = [merged[k] for k in order]
    if any(_message_seq(m) is not None for m in combined):
        combined = [
            m for _, m in sorted(enumerate(combined), key=_sort_key)
        ]
    return combined


def _replay_event_messages(
    dirpath: str,
    active_branch_id: str,
) -> list[dict[str, Any]]:
    """Replay ``events.jsonl`` into the branch's latest linear transcript.

    Appends at a sequence at or below the branch tip are rewinds: every
    message at or after that sequence belongs to a discarded attempt and is
    dropped before recording the new message.  This keeps rollbacks/edits
    from resurrecting old attempts that reused the same sequence number.

    Format v2 events carry the complete message under ``message`` (tool
    calls, tool results, segments, ids), so the replay is lossless.  Legacy
    v1 events only carry a preview and are reconstructed conservatively:
    tool results were never recorded and empty assistant placeholders are
    skipped.
    """
    d = pathlib.PurePosixPath(str(dirpath).replace("\\", "/"))
    events_key = str(d / "events.jsonl")
    store = get_store()
    try:
        if not store.exists(events_key):
            return []
        lines = store.read_lines(events_key)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        return []
    branch: dict[int, dict[str, Any]] = {}
    for raw in lines:
        try:
            event = json.loads(
                raw.decode("utf-8") if isinstance(raw, bytes) else raw
            )
        except Exception:
            continue
        if not isinstance(event, dict) or event.get("type") != "message.appended":
            continue
        payload = event.get("message")
        event_branch = event.get("branch_id")
        if isinstance(payload, dict):
            event_branch = payload.get("branch_id") or event_branch
        if event_branch and event_branch != active_branch_id:
            continue
        seq = event.get("seq_in_branch")
        if not isinstance(seq, int) and isinstance(payload, dict):
            seq = payload.get("seq_in_branch")
        if not isinstance(seq, int):
            continue
        for key in [k for k in branch if k >= seq]:
            del branch[key]
        if isinstance(payload, dict):
            message = dict(payload)
            role = message.get("role")
            content = message.get("content")
            if role == "system" or role not in ("user", "assistant", "tool"):
                continue
            if (
                role == "assistant"
                and not message.get("tool_calls")
                and (content is None or (isinstance(content, str) and not content.strip()))
            ):
                continue
            message["branch_id"] = event_branch or active_branch_id
            message["seq_in_branch"] = seq
            if not message.get("id"):
                message["id"] = event.get("message_id") or f"{d.name}:{active_branch_id}:M:{seq}"
            ts = event.get("ts")
            if isinstance(ts, (int, float)) and not message.get("created_at"):
                message["created_at"] = int(ts)
            branch[seq] = message
            continue
        # Legacy v1 preview-only event.
        role = event.get("role")
        if role == "system" or role not in ("user", "assistant"):
            continue
        content = event.get("content")
        if role == "assistant" and (
            content is None or (isinstance(content, str) and not content.strip())
        ):
            # Tool-call-only placeholders have no recorded tool_calls; an
            # empty assistant bubble would only confuse the recovered view.
            continue
        message = {
            "role": role,
            "content": content,
            "branch_id": event_branch or active_branch_id,
            "seq_in_branch": seq,
            "id": event.get("message_id")
            or f"{d.name}:{active_branch_id}:M:{seq}",
        }
        if event.get("tool_call_id") is not None:
            message["tool_call_id"] = event.get("tool_call_id")
        if event.get("is_synthetic"):
            message["is_synthetic"] = True
        ts = event.get("ts")
        if isinstance(ts, (int, float)):
            message["created_at"] = int(ts)
        branch[seq] = message
    return [branch[s] for s in sorted(branch)]


def _fill_transcript_gaps_from_events(
    dirpath: str,
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fill transcript messages missing from turns/view from trajectory events.

    Covers a truncated head AND interior holes left when individual turn
    files were lost: ``_replay_event_messages`` already collapsed rewinds to
    the live branch's final attempt, so any replayed non-empty message whose
    id is not already present belongs to the canonical transcript. Messages
    already on disk win so their copy is never overwritten by the replay.
    """
    active_branch = _active_branch_id(dirpath)
    replay = _replay_event_messages(dirpath, active_branch)
    if not replay:
        return messages
    existing_ids = {
        m["id"] for m in messages if m.get("id")
    }
    if not messages:
        return [m for m in replay if not m.get("id") or m["id"] not in existing_ids]
    existing_seqs = {
        seq for m in messages if (seq := _message_seq(m)) is not None
    }
    missing = [
        m for m in replay
        if m.get("id")
        and m["id"] not in existing_ids
        and (m.get("seq_in_branch") not in existing_seqs)
    ]
    if not missing:
        return messages
    logger.warning(
        "recovered %d missing message(s) from events.jsonl in %s",
        len(missing), dirpath,
    )
    combined = list(messages) + missing
    return [m for _, m in sorted(enumerate(combined), key=_sort_key)]


def load_transcript_with_digests(
    dirpath: str,
) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """Return the merged canonical transcript and turn-file write metadata."""
    turn_messages, digests = load_turn_messages_with_digests(dirpath)
    view_branch, view_messages = _read_view(dirpath)
    active_branch = _active_branch_id(dirpath)
    if view_branch and active_branch and view_branch != active_branch:
        view_messages = []
    if turn_messages and view_messages:
        combined = _merge_transcript_messages(turn_messages, view_messages)
    else:
        combined = turn_messages or view_messages
    combined = _fill_transcript_gaps_from_events(dirpath, combined)
    combined = [m for m in combined if not _is_persisted_tombstone(m)]
    combined = _fill_missing_from_session_db(dirpath, combined)
    return combined, digests


def _fill_missing_from_session_db(
    dirpath: str,
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Recover missing transcript messages from the ``session.db`` mirror.

    ``session.db`` stores an encrypted full snapshot of every non-refused
    save, so when turn files, ``view.json`` and trajectory events are all
    lost or damaged the DB still holds complete messages (with
    tool_calls/segments, not just event plain text).  Messages already present
    in turns/view/events win; DB rows only fill ids/positions absent from
    disk.  Subsequent saves re-write the missing turn files from the recovered
    ``session.messages``.
    """
    try:
        store = get_store()
        local_path = getattr(store, "local_path", None)
        root = local_path(str(dirpath)) if callable(local_path) else None
        if not root:
            return messages
        from encre.kernel.services import create_summary_db

        db = create_summary_db(root)
        if db is None:
            return messages
        try:
            mirrored = db.load_messages()
        finally:
            db.close()
    except Exception:
        logger.debug("session.db transcript mirror unavailable for %s", dirpath, exc_info=True)
        return messages
    mirrored = [m for m in mirrored if isinstance(m, dict) and not _is_persisted_tombstone(m)]
    if not mirrored:
        return messages
    if not messages:
        logger.warning("recovered %d message(s) from session.db mirror in %s", len(mirrored), dirpath)
        return list(mirrored)
    existing_ids = {m["id"] for m in messages if m.get("id")}
    existing_seqs = {seq for m in messages if (seq := _message_seq(m)) is not None}
    missing = [
        m for m in mirrored
        if m.get("id")
        and m["id"] not in existing_ids
        and m.get("seq_in_branch") not in existing_seqs
    ]
    if not missing:
        return messages
    logger.warning("recovered %d missing message(s) from session.db mirror in %s", len(missing), dirpath)
    combined = list(messages) + missing
    return [m for _, m in sorted(enumerate(combined), key=_sort_key)]


def load_transcript_messages(dirpath: str) -> list[dict[str, Any]]:
    """Return the canonical recoverable transcript for a session directory.

    Turn files and the ``view.json`` recovery copy are merged by message id
    as one transcript: either side may hold the fuller history (turn files
    pack the live tail, compaction views preserve the earlier prefix).  When
    the merged head starts after sequence 0, trajectory events fill the gap
    only when they actually carry older messages, so a damaged transcript
    is repaired on read instead of silently accepted.
    """
    messages, _ = load_transcript_with_digests(dirpath)
    return messages


def summarize_transcript(dirpath: str) -> tuple[str, int]:
    """Return ``(first_user_preview, real_user_message_count)``.

    Offers the same preview/count semantics previously duplicated in
    ``load_preview`` and ``count_user_messages`` while recovering view-only
    sessions too.  Synthetic user turns are excluded so internal loop prompts
    never surface as conversations in the sidebar.
    """
    preview = ""
    count = 0
    for message in load_transcript_messages(dirpath):
        if message.get("role") != "user" or is_synthetic_user_message(message):
            continue
        count += 1
        if preview:
            continue
        content = message.get("content", "")
        if isinstance(content, str) and content.strip():
            preview = content.strip()[:80]
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                    if isinstance(text, str) and text.strip():
                        preview = text.strip()[:80]
                        break
    return preview, count


def _message_text(message: dict[str, Any]) -> str:
    """Flatten a message's content into searchable text (never raises)."""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                value = block.get("text") or block.get("content") or ""
                if isinstance(value, str):
                    parts.append(value)
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    if content is None:
        return ""
    return json.dumps(content, ensure_ascii=False, default=str)


def search_transcript_messages(
    messages: list[dict[str, Any]],
    query: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search a canonical transcript in memory for *query* terms.

    Transcripts are encrypted at rest, so no plaintext FTS index exists;
    the caller supplies the decrypted canonical transcript and this helper
    performs simple case-insensitive term-frequency scoring with a short
    snippet per hit.

    Returns hit dicts (``ord``, ``role``, ``snippet``, ``score``) sorted by
    score descending then message order.  Empty for a blank query.
    """
    terms = [t for t in re.split(r"\s+", (query or "").strip().lower()) if t]
    if not terms:
        return []
    hits: list[dict[str, Any]] = []
    for ord_, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        text = _message_text(message)
        lowered = text.lower()
        matched = [term for term in terms if term in lowered]
        if not matched:
            continue
        score = len(matched) * 100 + sum(lowered.count(term) for term in matched)
        positions = [lowered.find(term) for term in matched]
        first = min(p for p in positions if p >= 0)
        start = max(0, first - 80)
        end = min(len(text), first + 140)
        snippet = (
            ("..." if start > 0 else "")
            + text[start:end].replace("\n", " ")
            + ("..." if end < len(text) else "")
        )
        hits.append({
            "ord": ord_,
            "role": str(message.get("role", "")),
            "snippet": snippet,
            "score": int(score),
        })
    hits.sort(key=lambda hit: (-hit["score"], hit["ord"]))
    return hits[: max(0, int(limit))]


def derive_compaction_lineage(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Derive compaction boundaries with parent links from *messages*.

    Each row describes one ``is_compact_boundary`` / ``is_compact_summary``
    message: its order index, the previous boundary it superseded
    (``parent_ord``), its turn, a SHA-256 of the summary text and the
    transcript size at that moment.  ``created_at`` comes from the message's
    own timestamp when present, otherwise the current UTC time.
    """
    previous_boundary: int | None = None
    total = len(messages)
    fallback_created = datetime.now(UTC).isoformat(timespec="seconds")
    rows: list[dict[str, Any]] = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        if not (message.get("is_compact_boundary") or message.get("is_compact_summary")):
            continue
        content = message.get("content")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, sort_keys=True, default=str)
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        try:
            turn = int(
                message.get("user_turn")
                or message.get("turn")
                or message.get("turn_index")
                or 0
            )
        except (TypeError, ValueError):
            turn = 0
        created = fallback_created
        raw_ts = message.get("created_at")
        if isinstance(raw_ts, (int, float)):
            try:
                created = datetime.fromtimestamp(raw_ts / 1000, tz=UTC).isoformat(timespec="seconds")
            except (OverflowError, OSError, ValueError):
                created = fallback_created
        rows.append({
            "boundary_ord": index,
            "parent_ord": previous_boundary,
            "turn": turn,
            "summary_sha256": digest,
            "message_count": total,
            "created_at": created,
        })
        previous_boundary = index
    return rows


def _extract_file_paths_from_messages(
    messages: list[dict[str, Any]],
    session: Any = None,
) -> set[str]:
    """On-disk paths touched by write tool_calls in *messages*.

    Resolved through the file tools' own path guard (``session`` supplies the
    workspace root / session id) so the keys match the ones
    :meth:`EncreSession.capture_file_snapshot` stored under.  Raw model
    arguments (``notes.txt``, ``/workspace/x``, ``~/x``) used to be the keys,
    which is why a rollback after a reload restored nothing.
    """
    from encre.tools.path_guard import resolve_write_target
    from encre.utils.loop_helpers import extract_write_paths

    paths: set[str] = set()
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        for tc in msg.get("tool_calls", []) or []:
            if not isinstance(tc, dict):
                continue
            func = tc.get("function", {})
            if not isinstance(func, dict):
                continue
            name = tool_call_name(tc)
            raw_args = func.get("arguments", tc.get("arguments", "{}"))
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                continue
            if not isinstance(args, dict):
                continue
            for raw in extract_write_paths(name, args):
                resolved = resolve_write_target(raw, session)
                if resolved:
                    paths.add(resolved)
    return paths


_LEGACY_TOMBSTONE_PREFIX = (
    "[Tool execution was interrupted by a crash; "
    "result was not persisted."
)


def _is_persisted_tombstone(message: dict[str, Any]) -> bool:
    """Return True for synthetic crash-recovery tombstones that hit disk.

    Current saves mark tombstones with ``synthetic_tombstone`` and skip them.
    Older builds persisted them without the marker (and without ``id``), so
    each reload re-injected another batch and rewrote them into ``turn_0000``
    -- the snowball that produced 250+ duplicate tombstones in one turn file.
    ``_inject_orphan_tool_tombstones`` regenerates only the tombstones that
    match real orphan ``tool_calls`` on load.
    """
    if message.get("role") != "tool":
        return False
    if message.get("synthetic_tombstone"):
        return True
    content = message.get("content")
    return (
        not message.get("id")
        and isinstance(content, str)
        and content.startswith(_LEGACY_TOMBSTONE_PREFIX)
    )


def _inject_orphan_tool_tombstones(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Insert synthetic ``tool_result`` blocks for tool calls whose result was never persisted.

    If the process crashed after an assistant emitted ``tool_use`` but before
    the tool result reached disk, the reloaded conversation ends with an
    orphan ``tool_use`` and the next API call rejects it. We insert an error
    tombstone for each orphan so the loop can resume cleanly. Each tombstone
    is placed immediately after the last real ``tool_result`` that follows
    the emitting assistant message (or right after the assistant message
    when no real results follow).
    """
    satisfied = {
        m.get("tool_call_id")
        for m in messages
        if m.get("role") == "tool" and m.get("tool_call_id")
    }

    tombstones_by_id: dict[str, dict[str, Any]] = {}
    for m in messages:
        if m.get("role") != "assistant":
            continue
        calls = m.get("tool_calls")
        if not isinstance(calls, list):
            continue
        for call in calls:
            if not isinstance(call, dict):
                continue
            cid = call.get("id")
            if not cid or cid in satisfied or cid in tombstones_by_id:
                continue
            name = tool_call_name(call)
            tombstones_by_id[cid] = {
                "role": "tool",
                "tool_call_id": cid,
                "name": name,
                "content": (
                    "[Tool execution was interrupted by a crash; "
                    "result was not persisted. The tool did not complete.]"
                ),
                "is_error": True,
                # Synthetic recovery shim: needed for model context but must
                # never be persisted -- persisting them snowballs (each reload
                # reinjects duplicates once the emitting assistant message is
                # compacted/rolled-back away) and pollutes the branch filters.
                "synthetic_tombstone": True,
            }

    if not tombstones_by_id:
        return messages

    logger.warning(
        "recovered %d orphan tool_use block(s) with tombstones",
        len(tombstones_by_id),
    )

    out: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role != "tool" and pending:
            out.extend(pending)
            pending = []
        out.append(m)
        if role == "assistant":
            calls = m.get("tool_calls")
            if isinstance(calls, list):
                for call in calls:
                    if isinstance(call, dict):
                        cid = call.get("id")
                        if cid and cid in tombstones_by_id:
                            pending.append(tombstones_by_id[cid])
    out.extend(pending)
    return out
