# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

__doc__ = """Answer-level lessons from rejected-then-accepted replies.

The cheapest honest evolution signal the harness gets is a rollback: the user
looked at an answer and threw it away.  If a later answer to the *same* request
survives to the end of its turn, the pair (rejected, accepted) says something
concrete about what the user wanted and -- unlike a tool error -- it needs no
model call to interpret.

This module stores those pairs as lessons:

* a rejection is captured when a rollback removes assistant output, together
  with the user request it answered;
* the rejection stays *pending* until an answer for the same request
  fingerprint survives a turn end, at which point the lesson is born;
* each lesson carries attribution counters, so a lesson that keeps being
  surfaced without helping can be retired instead of silently accumulating.

Deliberately no model calls here: this is the algorithm-level layer.  It
describes *what changed* between the two answers (length, retained/added
terms, structural shape) so a model-driven layer can interpret it later.
"""


import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "AnswerLesson",
    "AnswerLessonStore",
    "PendingRejection",
    "fingerprint_request",
]

#: How many pending rejections / lessons to keep.  Bounded on purpose: this is
#: a signal store, not an archive.
MAX_PENDING = 64
MAX_LESSONS = 256

#: Excerpt caps so a huge answer never bloats the store.
EXCERPT_CHARS = 500

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")

#: Very common words carry no signal about *why* an answer was rejected.
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "you", "your", "are",
    "was", "were", "have", "has", "had", "not", "but", "can", "will", "would",
    "should", "could", "there", "their", "them", "then", "than", "into", "also",
    "when", "what", "which", "while", "about", "just", "like", "some", "such",
    "only", "more", "most", "other", "these", "those", "been", "being", "does",
    "did", "doing", "done", "use", "using", "used", "one", "two", "all", "any",
})


def _excerpt(text: str, limit: int = EXCERPT_CHARS) -> str:
    """Collapse whitespace and cap *text* for storage.

    Args:
        text: Raw text.
        limit: Max characters to keep.

    Returns:
        Whitespace-collapsed, capped text.
    """
    flat = " ".join((text or "").split())
    return flat[:limit]


def _terms(text: str) -> set[str]:
    """Content-bearing lowercase terms of *text* (stopwords removed).

    Args:
        text: Raw text.

    Returns:
        The set of significant terms.
    """
    return {
        w.lower()
        for w in _WORD_RE.findall(text or "")
        if w.lower() not in _STOPWORDS
    }


def fingerprint_request(request_text: str) -> str:
    """Stable fingerprint of a user request, used to pair answers.

    Args:
        request_text: The user request that the answers respond to.

    Returns:
        16 hex characters, stable across whitespace and case.
    """
    normalised = " ".join((request_text or "").lower().split())
    return hashlib.sha1(normalised.encode("utf-8")).hexdigest()[:16]


def describe_difference(rejected: str, accepted: str) -> str:
    """Describe, without a model, how the accepted answer differs.

    The description is intentionally mechanical -- structural facts a later
    model-driven pass (or the reader of the guidance block) can interpret:
    length delta, terms the accepted answer dropped and terms it added.

    Args:
        rejected: The answer the user rolled back.
        accepted: The answer that survived.

    Returns:
        A short human-readable difference summary.
    """
    rej_len = len(" ".join((rejected or "").split()))
    acc_len = len(" ".join((accepted or "").split()))
    dropped = sorted(_terms(rejected) - _terms(accepted))[:6]
    added = sorted(_terms(accepted) - _terms(rejected))[:6]
    parts = [f"length {rej_len}->{acc_len} chars"]
    if dropped:
        parts.append("dropped: " + ", ".join(dropped))
    if added:
        parts.append("added: " + ", ".join(added))
    return "; ".join(parts)


@dataclass
class PendingRejection:
    """A rejected answer still waiting for the accepted counterpart."""

    fingerprint: str
    request_excerpt: str
    rejected_excerpt: str
    rejected_at: float = 0.0
    source: str = ""


@dataclass
class AnswerLesson:
    """A rejected/accepted pair plus the attribution counters it accrues."""

    fingerprint: str
    request_excerpt: str
    rejected_excerpt: str
    accepted_excerpt: str
    difference: str
    created_at: float = 0.0
    #: Times the guidance was surfaced to the model.
    applications: int = 0
    #: Times a turn that had this guidance surfaced ended without a rollback.
    wins: int = 0
    #: Times a turn that had this guidance surfaced was rolled back anyway.
    losses: int = 0

    @property
    def score(self) -> float:
        """Laplace-smoothed success rate, so an unused lesson sits at 0.5.

        Returns:
            A value in [0, 1]; 0.5 means "no evidence either way".
        """
        return (self.wins + 1.0) / (self.wins + self.losses + 2.0)

    @property
    def is_stale(self) -> bool:
        """Whether the lesson has enough evidence and no longer helps.

        Returns:
            True once it lost more than it won, with at least 3 observations.
        """
        return (self.wins + self.losses) >= 3 and self.score < 0.4

    def to_dict(self) -> dict[str, Any]:
        """Serialise for persistence.

        Returns:
            A JSON-native dict.
        """
        data = asdict(self)
        data["score"] = round(self.score, 4)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AnswerLesson":
        """Rebuild a lesson from its stored dict.

        Args:
            data: A dict produced by :meth:`to_dict`.

        Returns:
            The reconstructed lesson.
        """
        return cls(
            fingerprint=str(data.get("fingerprint", "")),
            request_excerpt=str(data.get("request_excerpt", "")),
            rejected_excerpt=str(data.get("rejected_excerpt", "")),
            accepted_excerpt=str(data.get("accepted_excerpt", "")),
            difference=str(data.get("difference", "")),
            created_at=float(data.get("created_at", 0.0) or 0.0),
            applications=int(data.get("applications", 0) or 0),
            wins=int(data.get("wins", 0) or 0),
            losses=int(data.get("losses", 0) or 0),
        )


class AnswerLessonStore:
    """Bounded store of rejected/accepted answer pairs with attribution.

    The store is deliberately passive: callers report what happened
    (a rollback removed an answer; a turn ended with an answer intact) and the
    store decides whether the pair is complete enough to become a lesson.
    """

    def __init__(self, path: Path | str | None = None) -> None:
        """Initialise the store.

        Args:
            path: Optional store key (or filesystem path) used for persistence
                across sessions; a logical key keeps its ``/`` separators.
        """
        self._path: Any = path
        self._pending: list[PendingRejection] = []
        self._lessons: list[AnswerLesson] = []
        if self._path is not None:
            self.load()

    # ── Writes ────────────────────────────────────────────────────────────

    def record_rejection(
        self,
        request_text: str,
        rejected_text: str,
        *,
        source: str = "",
    ) -> PendingRejection | None:
        """Record that *rejected_text* was rolled back for *request_text*.

        Args:
            request_text: The user request the answer replied to.
            rejected_text: The answer that was rolled back.
            source: Free-form origin tag (branch id, tool name, ...).

        Returns:
            The pending record, or ``None`` when there was nothing to record.
        """
        if not (rejected_text or "").strip():
            return None
        pending = PendingRejection(
            fingerprint=fingerprint_request(request_text),
            request_excerpt=_excerpt(request_text),
            rejected_excerpt=_excerpt(rejected_text),
            rejected_at=time.time(),
            source=source,
        )
        self._pending = [
            p for p in self._pending if p.fingerprint != pending.fingerprint
        ]
        self._pending.append(pending)
        if len(self._pending) > MAX_PENDING:
            self._pending = self._pending[-MAX_PENDING:]
        # A rollback also costs the most recently surfaced lesson, if any.
        live = self.live_lessons()
        if live:
            live[0].losses += 1
        self._save()
        logger.debug(
            "rejection recorded for fingerprint %s",
            pending.fingerprint,
        )
        return pending

    def note_accepted_answer(
        self, request_text: str, accepted_text: str
    ) -> AnswerLesson | None:
        """Pair a surviving answer with a pending rejection.

        A turn that ends with its answer intact is the "second attempt" half of
        the signal: matching fingerprint plus no intervening rollback means the
        user kept this one.

        Args:
            request_text: The user request the answer replied to.
            accepted_text: The answer that survived the turn.

        Returns:
            The completed lesson, or ``None`` when nothing was pending.
        """
        if not (accepted_text or "").strip():
            return None
        fingerprint = fingerprint_request(request_text)
        match = next(
            (p for p in self._pending if p.fingerprint == fingerprint), None
        )
        if match is None:
            return None
        self._pending = [p for p in self._pending if p is not match]
        lesson = AnswerLesson(
            fingerprint=fingerprint,
            request_excerpt=match.request_excerpt,
            rejected_excerpt=match.rejected_excerpt,
            accepted_excerpt=_excerpt(accepted_text),
            difference=describe_difference(
                match.rejected_excerpt, _excerpt(accepted_text)
            ),
            created_at=time.time(),
        )
        self._lessons = [
            item for item in self._lessons if item.fingerprint != fingerprint
        ]
        self._lessons.append(lesson)
        if len(self._lessons) > MAX_LESSONS:
            self._lessons = self._lessons[-MAX_LESSONS:]
        self._save()
        logger.info(
            "answer lesson learned for fingerprint %s", fingerprint
        )
        return lesson

    # ── Reads ─────────────────────────────────────────────────────────────

    def live_lessons(self) -> list[AnswerLesson]:
        """Lessons that have not gone stale, best-scoring first.

        Returns:
            A new list, sorted by :attr:`AnswerLesson.score` descending.
        """
        fresh = [item for item in self._lessons if not item.is_stale]
        return sorted(fresh, key=lambda item: item.score, reverse=True)

    def lessons_for(self, request_text: str) -> list[AnswerLesson]:
        """Lessons whose request fingerprint matches *request_text* exactly.

        Args:
            request_text: The incoming request.

        Returns:
            Matching live lessons.
        """
        fingerprint = fingerprint_request(request_text)
        return [
            item for item in self.live_lessons() if item.fingerprint == fingerprint
        ]

    def guidance_for(self, request_text: str, limit: int = 3) -> str:
        """Build the prompt block describing past rejected-vs-accepted pairs.

        Counts an application for every lesson surfaced, so attribution reflects
        how often the guidance was actually shown.

        Args:
            request_text: The incoming request.
            limit: Max lessons to include.

        Returns:
            A prompt-ready block, or "" when there is nothing relevant.
        """
        matches = self.lessons_for(request_text)[:limit]
        if not matches:
            return ""
        lines = ["**This request was answered differently before:**"]
        for item in matches:
            lines.append(f"  - Earlier attempt was rejected. Difference: {item.difference}")
            item.applications += 1
        self._save()
        return "\n".join(lines)

    def stats(self) -> dict[str, Any]:
        """Summarise the store for status views.

        Returns:
            Counts plus the mean attribution score.
        """
        live = self.live_lessons()
        return {
            "pending": len(self._pending),
            "lessons": len(self._lessons),
            "live": len(live),
            "stale": len(self._lessons) - len(live),
            "mean_score": (
                round(sum(i.score for i in live) / len(live), 4) if live else 0.0
            ),
        }

    # ── Persistence ───────────────────────────────────────────────────────

    def load(self) -> None:
        """Load pending rejections and lessons from :attr:`_path`, if set.

        Reads through the active store, the same seam :meth:`_save` writes
        through -- reading the filesystem here meant a store-backed deployment
        saved lessons that could never be loaded back.
        """
        if self._path is None:
            return
        try:
            from encre.storage.io import read_text

            raw = json.loads(read_text(self._path, default="") or "{}")
        except (OSError, ValueError):
            logger.debug("answer-lesson load failed", exc_info=True)
            return
        if not isinstance(raw, dict):
            return
        self._lessons = [
            AnswerLesson.from_dict(item)
            for item in raw.get("lessons", [])
            if isinstance(item, dict)
        ]
        self._pending = [
            PendingRejection(
                fingerprint=str(item.get("fingerprint", "")),
                request_excerpt=str(item.get("request_excerpt", "")),
                rejected_excerpt=str(item.get("rejected_excerpt", "")),
                rejected_at=float(item.get("rejected_at", 0.0) or 0.0),
                source=str(item.get("source", "")),
            )
            for item in raw.get("pending", [])
            if isinstance(item, dict)
        ]

    def _save(self) -> None:
        """Persist to :attr:`_path` when one is configured (best effort)."""
        if self._path is None:
            return
        payload = {
            "lessons": [item.to_dict() for item in self._lessons],
            "pending": [asdict(item) for item in self._pending],
        }
        try:
            from encre.storage.io import write_text

            write_text(
                self._path,
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
        except OSError:
            logger.debug("answer-lesson save failed", exc_info=True)


#: Process-wide default store, so a rollback handled in one place and a turn
#: end handled in another still meet.
_SHARED: AnswerLessonStore | None = None


def get_shared_lesson_store() -> AnswerLessonStore:
    """Return the process-wide :class:`AnswerLessonStore`, persisted across restarts.

    The store lives at the canonical logical key
    ``memory/evolution/answer_lessons.json`` so lessons learned in one session
    survive a restart and stay visible to every consumer (turn end, rollback,
    prompt guidance, user feedback).

    Returns:
        The shared store, created on first use.
    """
    global _SHARED
    if _SHARED is None:
        path: str | None = None
        try:
            from encre.storage.keys import storage_key

            path = storage_key("memory", "evolution", "answer_lessons.json")
        except Exception:
            logger.debug("answer-lesson default key unavailable", exc_info=True)
        _SHARED = AnswerLessonStore(path)
    return _SHARED
