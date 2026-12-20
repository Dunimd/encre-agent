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


"""Low-level persistence helpers for :mod:`encre.session.persistence`.

Split out of the persistence mixin module (which re-exports every name here):
the store read/write primitives, the turn-key listing, the payload digest,
write-path extraction and the orphan tool-call tombstone injector.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from encre.kernel.services import get_store

logger = logging.getLogger("encre.session")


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


def _turn_keys(dirpath: str) -> list[str]:
    """Return the session's ``turn_NNNN.json`` keys in order."""
    return sorted(
        entry.key
        for entry in get_store().list(dirpath)
        if not entry.is_dir
        and entry.name.startswith("turn_")
        and entry.name.endswith(".json")
    )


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
            name = func.get("name", "")
            raw_args = func.get("arguments", "{}")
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
            name = ""
            fn = call.get("function")
            if isinstance(fn, dict):
                name = fn.get("name", "") or ""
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
        "[session] recovered %d orphan tool_use block(s) with tombstones",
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
