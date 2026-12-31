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

__doc__ = """Learns from explicit user corrections to tool errors.

:class:`EncreFeedbackLearner` stores :class:`CorrectionRecord` entries
indexed by tool name.  When the agent is about to retry a failing tool it
can ask for :meth:`get_relevant_feedback`, which returns the past
corrections most similar to the current error context.  Records decay and
become stale over time so outdated advice is eventually dropped.
"""

import json
import time
from dataclasses import dataclass, field

from encre.storage.io import read_text as read_stored_text, write_text as write_stored_text
from encre.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class CorrectionRecord:
    """A user-supplied correction for a specific tool error."""

    tool_name: str
    error_type: str
    error_context: str
    user_correction: str
    timestamp: float = field(default_factory=time.time)
    trigger_count: int = 0
    missed_count: int = 0
    stale: bool = False

    def to_dict(self) -> dict:
        """Serialise the record to a plain dictionary."""
        return {
            "tool_name": self.tool_name,
            "error_type": self.error_type,
            "error_context": self.error_context,
            "user_correction": self.user_correction,
            "timestamp": self.timestamp,
            "trigger_count": self.trigger_count,
            "missed_count": self.missed_count,
            "stale": self.stale,
        }

    @classmethod
    def from_dict(cls, d: dict) -> CorrectionRecord:
        """Reconstruct a record from a dictionary produced by :meth:`to_dict`."""
        return cls(
            tool_name=d["tool_name"],
            error_type=d["error_type"],
            error_context=d["error_context"],
            user_correction=d["user_correction"],
            timestamp=d.get("timestamp", 0.0),
            trigger_count=d.get("trigger_count", 0),
            missed_count=d.get("missed_count", 0),
            stale=d.get("stale", False),
        )


class EncreFeedbackLearner:
    """Remembers user corrections and recalls them when a tool fails again."""

    MAX_RECORDS: int = 100
    STALE_THRESHOLD: int = 5
    REMOVE_THRESHOLD: int = 10

    def __init__(self, storage_path: str | None = None) -> None:
        """Initialise the record list and resolve the storage path."""
        self._records: list[CorrectionRecord] = []
        # ``None`` means "no persistence": load() returns False and save()
        # is a no-op.  Callers that want persistence pass an explicit path.
        # A missing path must not silently resolve to a data-dir default,
        # so a bare ``EncreFeedbackLearner()`` never reads or writes disk.
        self._storage_path: str | None = storage_path
        self._tool_index: dict[str, list[int]] = {}

    def record_correction(
        self,
        tool_name: str,
        error_type: str,
        error_context: str,
        user_correction: str,
    ) -> None:
        """Record a user correction, merging with a similar past record."""
        existing_idx = self._find_similar(tool_name, error_type, error_context)
        if existing_idx >= 0:
            rec = self._records[existing_idx]
            rec.trigger_count += 1
            rec.missed_count = max(0, rec.missed_count - 1)
            rec.stale = False
            rec.user_correction = user_correction
            rec.timestamp = time.time()
        else:
            rec = CorrectionRecord(
                tool_name=tool_name,
                error_type=error_type,
                error_context=error_context,
                user_correction=user_correction,
            )
            idx = len(self._records)
            self._records.append(rec)
            if tool_name not in self._tool_index:
                self._tool_index[tool_name] = []
            self._tool_index[tool_name].append(idx)
            self._prune()

    def _find_similar(self, tool_name: str, error_type: str, context: str) -> int:
        """Index lookup for a non-stale record matching type + context."""
        indices = self._tool_index.get(tool_name, [])
        for idx in indices:
            rec = self._records[idx]
            if rec.error_type != error_type:
                continue
            if rec.stale:
                continue
            if self._context_similarity(rec.error_context, context) > 0.6:
                return idx
        return -1

    def _context_similarity(self, a: str, b: str) -> float:
        """Jaccard similarity of context tokens, with a length bonus."""
        if not a or not b:
            return 0.0
        from encre.memdir.judgment import _lexicon_tokenize
        from encre.memdir.semantic import _jaccard_sets

        a_tokens = set(_lexicon_tokenize(a))
        b_tokens = set(_lexicon_tokenize(b))
        if not a_tokens or not b_tokens:
            return 0.0
        similarity = _jaccard_sets(a_tokens, b_tokens)
        # For longer context strings, reward an exact long-token match so that
        # a shared distinctive word boosts similarity beyond the base Jaccard.
        # The 8.0 divisor normalises the bonus against token length, and 0.3 is
        # the maximum bonus that can be added to avoid overstating relevance.
        if len(a_tokens) > 5:
            longest = max((len(t) for t in a_tokens & b_tokens), default=0)
            similarity += min(longest / 8.0, 0.3)
        return min(similarity, 1.0)

    def get_relevant_feedback(self, tool_name: str, context: str) -> str:
        """Return the most relevant past corrections for this tool/context."""
        indices = self._tool_index.get(tool_name, [])
        if not indices:
            return ""
        candidates: list[tuple[float, CorrectionRecord]] = []
        for idx in indices:
            rec = self._records[idx]
            if rec.stale:
                continue
            sim = self._context_similarity(rec.error_context, context)
            # Frequently-triggered corrections are weighted higher; each past
            # trigger adds a 0.2 multiplier so proven advice ranks above guesses.
            # The 0.3 cutoff ignores only weakly relevant records.
            weight = sim * (1.0 + rec.trigger_count * 0.2)
            if weight > 0.3:
                candidates.append((weight, rec))
        if not candidates:
            return ""
        candidates.sort(key=lambda x: x[0], reverse=True)
        top = candidates[:3]
        lines: list[str] = ["Previous errors and corrections to keep in mind:"]
        for _, rec in top:
            lines.append(
                f"- When using [{rec.tool_name}], avoid: {cut_str(rec.error_context, 200)}. "
                f"Instead: {cut_str(rec.user_correction, 200)}"
            )
        return "\n".join(lines)

    def _apply_decay(self) -> None:
        """Age records; mark them stale after 30 days + threshold misses."""
        now = time.time()
        for rec in self._records:
            if rec.stale:
                continue
            age_days = (now - rec.timestamp) / 86400.0
            if age_days > 30.0:
                rec.missed_count += 1
                if rec.missed_count >= self.STALE_THRESHOLD:
                    rec.stale = True
        self._cleanup_stale()

    def _cleanup_stale(self) -> None:
        """Drop stale records once enough have accumulated."""
        stale_indices = {i for i, rec in enumerate(self._records) if rec.stale}
        if not stale_indices:
            return
        if len(stale_indices) >= self.REMOVE_THRESHOLD or len(self._records) > self.MAX_RECORDS:
            self._records = [rec for rec in self._records if not rec.stale]
            self._rebuild_index()

    def _rebuild_index(self) -> None:
        """Rebuild the per-tool index of records from scratch."""
        self._tool_index.clear()
        for idx, rec in enumerate(self._records):
            if rec.tool_name not in self._tool_index:
                self._tool_index[rec.tool_name] = []
            self._tool_index[rec.tool_name].append(idx)

    def _prune(self) -> None:
        """Apply decay then drop the least-triggering records past the cap."""
        if len(self._records) > self.MAX_RECORDS:
            self._apply_decay()
        if len(self._records) > self.MAX_RECORDS:
            sorted_records = sorted(
                [(i, rec) for i, rec in enumerate(self._records)],
                key=lambda x: (x[1].trigger_count, -x[1].timestamp),
            )
            to_remove = set(i for i, _ in sorted_records[: len(self._records) - self.MAX_RECORDS])
            self._records = [rec for i, rec in enumerate(self._records) if i not in to_remove]
            self._rebuild_index()

    def save(self) -> None:
        """Persist records to disk, encrypted (applying decay first)."""
        if self._storage_path is None:
            return
        self._apply_decay()
        data = [rec.to_dict() for rec in self._records]
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        # Fail-closed: records hold user free-text; the store encrypts before
        # persisting and the error propagates rather than writing plaintext.
        write_stored_text(self._storage_path, payload)

    def load(self) -> bool:
        """Load persisted records; returns ``True`` on success."""
        if self._storage_path is None:
            return False
        raw = read_stored_text(self._storage_path, default="").strip()
        if not raw:
            return False
        try:
            data = json.loads(raw)
            self._records = [CorrectionRecord.from_dict(d) for d in data]
            self._rebuild_index()
            self._apply_decay()
            return True
        except Exception:
            return False

    def reset(self) -> None:
        """Clear all records and the tool index."""
        self._records.clear()
        self._tool_index.clear()

    @property
    def record_count(self) -> int:
        """Total number of stored records (incl. stale)."""
        return len(self._records)

    def iter_records(self) -> list[CorrectionRecord]:
        """Return a snapshot of every stored correction record.

        The returned list is a shallow copy: mutating it does not affect the
        learner's internal store.  Used by the safety-policy reflow to compile
        correction preferences into permission policies.
        """
        return list(self._records)

    @property
    def active_count(self) -> int:
        """Number of non-stale (still-relevant) records."""
        return sum(1 for rec in self._records if not rec.stale)


def cut_str(s: str, max_len: int) -> str:
    """Truncate a string to ``max_len`` characters with an ellipsis."""
    if len(s) <= max_len:
        return s
    return s[: max_len - 3] + "..."


#: Process-wide default learner, so every agent shares one persisted record set.
_SHARED: EncreFeedbackLearner | None = None


def get_shared_feedback_learner() -> EncreFeedbackLearner:
    """Return the process-wide :class:`EncreFeedbackLearner`, persisted across restarts.

    The learner lives at the canonical logical key
    ``memory/evolution/feedback_corrections.json`` so user corrections survive
    a restart and feed both the evolution port and the safety-policy reflow.

    Returns:
        The shared learner, created on first use (records loaded by the agent
        loop's ``load()`` call, kept by its ``save()`` at run teardown).
    """
    global _SHARED
    if _SHARED is None:
        path: str | None = None
        try:
            from encre.storage.keys import storage_key

            path = storage_key("memory", "evolution", "feedback_corrections.json")
        except Exception:
            logger.debug("default storage key unavailable", exc_info=True)
        _SHARED = EncreFeedbackLearner(path)
    return _SHARED
