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

__doc__ = """Explainable memory signals that prompt a model-driven memory review.

This module only *measures* (pure read-side math).  It never mutates the
store: organizing memory is the model's decision, executed through the
``memory_*`` tools, and the store applies its own write-time math.  Fade
candidates come from :meth:`MemoryLayerStore.fade_candidates` -- the decay
model measures, the host decides.
"""


import time
from typing import Any

SCAN_CAP = 200
BUFFER_BACKLOG_THRESHOLD = 8
ARBITRATION_BACKLOG_THRESHOLD = 8
STALE_UNCONFIRMED_DAYS = 14.0
ORPHAN_AGE_DAYS = 7.0
FADE_CANDIDATE_REVIEW_CAP = 10


def assess_memory_groom(
    store: Any,
    *,
    queue_pending: int = 0,
    now: float | None = None,
) -> dict[str, Any]:
    """Return measurable deficits that qualify one maintenance duty."""
    moment = time.time() if now is None else float(now)
    buffer = list(store.buffer())
    long_term = list(store.long_term())
    visible = (long_term + buffer)[:SCAN_CAP]
    duplicates = store.consolidator.find_entry_duplicates(visible)
    stale_unconfirmed = sum(
        1
        for entry in long_term
        if moment - float(getattr(entry, "created_at", 0.0) or 0.0)
        >= STALE_UNCONFIRMED_DAYS * 86400.0
        and int(getattr(getattr(entry, "decay", None), "user_confirmations", 0) or 0) == 0
    )
    orphans = sum(
        1
        for entry in long_term
        if moment - float(getattr(entry, "created_at", 0.0) or 0.0) >= ORPHAN_AGE_DAYS * 86400.0
        and not list(getattr(entry, "links", None) or [])
    )
    conflicts = sum(
        1
        for entry in visible
        for edge in list(getattr(entry, "links", None) or [])
        if str(getattr(edge, "relation", "") or "") == "contradicts"
    )
    candidate_fn = getattr(store, "fade_candidates", None)
    fade_details = list(candidate_fn(now=moment) or []) if callable(candidate_fn) else []
    fade_count = len(fade_details)
    deficits = {
        "buffer": len(buffer),
        "duplicates": len(duplicates),
        "stale_unconfirmed": stale_unconfirmed,
        "orphans": orphans,
        "conflicts": conflicts,
        "arbitration_pending": int(queue_pending),
        "fade_candidates": fade_count,
    }
    reasons: list[str] = []
    if len(buffer) >= BUFFER_BACKLOG_THRESHOLD:
        reasons.append(f"buffer {len(buffer)} >= {BUFFER_BACKLOG_THRESHOLD}")
    if duplicates:
        reasons.append(f"duplicate pairs {len(duplicates)}")
    if stale_unconfirmed:
        reasons.append(f"stale unconfirmed {stale_unconfirmed}")
    if orphans:
        reasons.append(f"orphan nodes {orphans}")
    if int(queue_pending) >= ARBITRATION_BACKLOG_THRESHOLD:
        reasons.append(
            f"arbitration pending {int(queue_pending)} >= {ARBITRATION_BACKLOG_THRESHOLD}"
        )
    if fade_count:
        reasons.append(f"fade candidates {fade_count}")
    return {
        **deficits,
        "fade_details": fade_details[:FADE_CANDIDATE_REVIEW_CAP],
        "qualifies": bool(reasons),
        "reasons": reasons,
    }
