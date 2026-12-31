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

__doc__ = """Which sessions are real conversations -- one authority for every surface.

Three surfaces report a session figure and must never disagree about it:

* the data center's sessions module (one row per conversation),
* the data center's workspaces module (messages held per workspace),
* the workspace list in Settings and the sidebar (``session_count`` on the
  workspace registry view).

The rule set therefore lives here and nowhere else:

* a session directory must carry a readable ``meta.json`` -- a folder without
  one is not a conversation, and no synthetic row is ever invented for it;
* machine-initiated kinds never count -- routing channels (``automation``,
  ``sub_agent``), Firmiana, and the diurnal-autonomy self-runs;
* a session with no recorded message is an empty shell (opened and never
  used), not a conversation: it joins no listing, no filter option and no
  count.

Every store follows the same layout -- an encrypted ``index.json`` summary
table plus one directory per session carrying an encrypted ``meta.json`` --
so the same reader serves the global store and each workspace store.
``index.json`` is only the fallback for fields the meta bag lacks.
"""


import os
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from encre_agent.secure_io import read_json

#: Channels that are routing machinery rather than a user conversation.
EXCLUDED_CHANNELS = frozenset({"automation", "sub_agent", "firmiana"})


def is_autonomy_session_meta(meta_metadata: Any) -> bool:
    """Whether a ``metadata`` bag marks a machine-initiated self-run.

    Self-produced sessions (the diurnal-autonomy IDLE self-runs) are stamped
    ``origin=autonomy`` plus ``origin_run``.  They never enter the
    user-facing conversation surface, so they count nowhere.

    Args:
        meta_metadata: The ``metadata`` bag decoded from ``meta.json``.

    Returns:
        ``True`` when the bag marks a machine-initiated session.
    """
    if not isinstance(meta_metadata, dict):
        return False
    if str(meta_metadata.get("origin") or "") == "autonomy":
        return True
    return bool(str(meta_metadata.get("origin_run") or "").strip())


def iter_session_records(
    sessions_dir: Path | str,
    skip_ids: Iterable[str] = (),
) -> Iterator[dict[str, Any]]:
    """Yield one record per real conversation in one sessions store.

    Args:
        sessions_dir: A ``sessions`` directory (global store or one
            workspace's store).
        skip_ids: Session ids to drop outright, whatever their metadata says
            (the caller passes surface-owning ids such as Firmiana's).

    Yields:
        Records carrying ``id``, ``name``, ``channel``, ``archived``,
        ``messages``, ``created``, ``updated``, plus the raw ``meta`` metadata
        bag and the ``index`` entry so a caller can project display fields
        (source, workspace path) without re-reading the files.
    """
    store = Path(sessions_dir)
    if not store.is_dir():
        return
    raw_index = read_json(store / "index.json")
    index: dict[str, Any] = raw_index if isinstance(raw_index, dict) else {}
    try:
        with os.scandir(store) as it:
            children = [e for e in it if e.is_dir(follow_symlinks=False)]
    except OSError:
        return
    skip = frozenset(skip_ids)
    for entry in children:
        sid = entry.name
        if sid.startswith(".") or sid in skip:
            continue
        meta = read_json(Path(entry.path) / "meta.json")
        if not isinstance(meta, dict):
            continue
        md = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
        idx = index.get(sid) if isinstance(index.get(sid), dict) else {}
        channel = str(md.get("channel") or idx.get("channel") or "normal")
        if channel in EXCLUDED_CHANNELS:
            continue
        if is_autonomy_session_meta(md):
            continue
        msg_count = meta.get("message_count")
        if msg_count is None:
            msg_count = idx.get("message_count") or 0
        try:
            messages = int(msg_count)
        except (TypeError, ValueError):
            messages = 0
        if messages <= 0:
            continue
        created = meta.get("created_at") or idx.get("created_at") or 0
        updated = meta.get("updated_at") or idx.get("last_active") or created
        yield {
            "id": sid,
            "name": str(md.get("name") or idx.get("name") or sid[:12]),
            "channel": channel,
            "archived": bool(md.get("archived") or idx.get("archived")),
            "messages": messages,
            "created": created,
            "updated": updated,
            "meta": md,
            "index": idx,
        }


def count_sessions(
    sessions_dir: Path | str,
    skip_ids: Iterable[str] = (),
) -> int:
    """How many real conversations one sessions store holds.

    Args:
        sessions_dir: A ``sessions`` directory.
        skip_ids: Session ids to drop outright (see
            :func:`iter_session_records`).

    Returns:
        The number of sessions :func:`iter_session_records` yields -- never a
        folder count, so a store of never-used shells reports ``0``.
    """
    return sum(1 for _ in iter_session_records(sessions_dir, skip_ids))


def search_sessions(
    sessions_dir: Path | str,
    query: str,
    *,
    limit: int = 20,
    per_session_limit: int = 3,
    skip_ids: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """Search conversations in one sessions store by transcript content.

    Every record admitted by :func:`iter_session_records` is searched through
    the canonical transcript loader (turn files + view + trajectory events),
    decrypted in memory and scored without any plaintext FTS index.  Results
    are grouped by conversation and ordered by the best hit score, then
    recency.

    Args:
        sessions_dir: A ``sessions`` directory.
        query: Search terms (whitespace separated, case-insensitive).
        limit: Maximum number of conversations returned.
        per_session_limit: Maximum snippets kept per conversation.
        skip_ids: Session ids to exclude (same meaning as the iterator).

    Returns:
        A list of ``{id, name, updated, archived, hits: [...]}`` dicts.  Empty
        when the query is blank or nothing matches; a session whose transcript
        is missing or unreadable is skipped rather than failing the search.
    """
    if not (query or "").strip():
        return []
    from encre.session.persistence_helpers import (
        load_transcript_messages,
        search_transcript_messages,
    )

    store = Path(sessions_dir)
    matches: list[dict[str, Any]] = []
    for record in iter_session_records(store, skip_ids):
        try:
            messages = load_transcript_messages(str(store / record["id"]))
            hits = search_transcript_messages(messages, query, limit=per_session_limit)
        except Exception:
            continue
        if not hits:
            continue
        matches.append({
            "id": record["id"],
            "name": record["name"],
            "updated": record["updated"],
            "archived": record["archived"],
            "hits": hits,
            "best_score": hits[0]["score"],
        })
    matches.sort(key=lambda row: (row["best_score"], row["updated"]), reverse=True)
    for row in matches:
        row.pop("best_score", None)
    return matches[: max(0, int(limit))]


def session_compaction_lineage(
    sessions_dir: Path | str,
    session_id: str,
) -> list[dict[str, Any]]:
    """Return compaction lineage for one conversation (empty when none).

    Lineage is derived on demand from the canonical transcript; there is no
    separate lineage table to go stale.

    Args:
        sessions_dir: A ``sessions`` directory.
        session_id: The conversation's session id (its directory name).

    Returns:
        Rows produced by
        :func:`encre.session.persistence_helpers.derive_compaction_lineage`.
        A missing session directory or unreadable transcript yields an empty
        list.
    """
    session_dir = Path(sessions_dir) / str(session_id)
    if not session_dir.is_dir():
        return []
    try:
        from encre.session.persistence_helpers import (
            derive_compaction_lineage,
            load_transcript_messages,
        )

        return derive_compaction_lineage(load_transcript_messages(str(session_dir)))
    except Exception:
        return []
