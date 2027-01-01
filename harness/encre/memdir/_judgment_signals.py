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


import asyncio
import hashlib
import math
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any
from typing import TYPE_CHECKING

from ._judgment_common import (
    DEFAULT_WEIGHTS as DEFAULT_WEIGHTS,
    REPLAY_SIGNIFICANCE_LO as REPLAY_SIGNIFICANCE_LO,
    SIGNALS as SIGNALS,
    _CORRECTION_FLAGS as _CORRECTION_FLAGS,
    _CORRECTION_PATTERNS as _CORRECTION_PATTERNS,
    _EMPHASIS_FLAGS as _EMPHASIS_FLAGS,
    _EMPHASIS_PATTERNS as _EMPHASIS_PATTERNS,
    _ERROR_FLAGS as _ERROR_FLAGS,
    _MAX_CANDIDATE_CHARS as _MAX_CANDIDATE_CHARS,
    _MAX_MESSAGE_MEMORY as _MAX_MESSAGE_MEMORY,
    _MEMMATH_DF_ADD as _MEMMATH_DF_ADD,
    _MEMMATH_DF_REMOVE as _MEMMATH_DF_REMOVE,
    _MEMMATH_INFO_DENSITY as _MEMMATH_INFO_DENSITY,
    _MIN_CONTENT_CHARS as _MIN_CONTENT_CHARS,
    _SURPRISE_PATTERNS as _SURPRISE_PATTERNS,
    _USER_KINDS as _USER_KINDS,
    logger as logger,
)

if TYPE_CHECKING:
    from .judgment import _lexicon_tokenize as _lexicon_tokenize
    from .judgment import _matches as _matches


def _fingerprint(text: str, size: int = 16) -> str:
    """Stable content fingerprint used for repetition detection."""
    normalised = " ".join((text or "").lower().split())
    return hashlib.sha1(normalised.encode("utf-8")).hexdigest()[:size]


def _canonical_content(text: str) -> str:
    """Collapse whitespace so candidates compare and store cleanly."""
    return " ".join((text or "").split())


def _df_update(df: dict[str, int], tokens: Any) -> dict[str, int]:
    """Add one document share per distinct token to the DF table.

    Mirrors the ``self._msg_df.update(counts.keys())`` step of
    :meth:`SignificanceJudge._remember_message`.

    Args:
        df: Current document-frequency table.
        tokens: Tokens of the message being folded in (duplicates ignored).

    Returns:
        The updated document-frequency table.
    """
    return _MEMMATH_DF_ADD(dict(df), list(tokens))


def _df_prune(df: dict[str, int], counts: dict[str, int]) -> dict[str, int]:
    """Subtract an evicted message's counts from the DF table.

    Entries whose remaining count reaches zero are dropped, mirroring the
    eviction step of :meth:`SignificanceJudge._remember_message`.

    Args:
        df: Current document-frequency table.
        counts: Per-token counts of the evicted message.

    Returns:
        The updated document-frequency table.
    """
    return _MEMMATH_DF_REMOVE(dict(df), dict(counts))


@dataclass
class Experience:
    """One judged unit of experience produced during execution.

    Args:
        kind: Experience type (``"user_message"`` / ``"tool_result"`` /
            ``"error"`` / ``"turn_end"`` / ``"correction"`` ...).
        content: The raw experience text.
        session_id: Owning session.
        refs: Source references (event id / tool call id / message id).
        metadata: Optional context such as tool name, success flag, or
            repetition hints.
        ts: Wall-clock timestamp (defaults to ``time.time()``).
    """

    kind: str
    content: str
    session_id: str = ""
    refs: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "kind": self.kind,
            "content": self.content,
            "session_id": self.session_id,
            "refs": list(self.refs),
            "metadata": dict(self.metadata),
            "ts": self.ts,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Experience:
        """Build an :class:`Experience` from a dict (see :meth:`to_dict`)."""
        return cls(
            kind=str(data.get("kind", "")),
            content=str(data.get("content", "")),
            session_id=str(data.get("session_id", "")),
            refs=[str(r) for r in (data.get("refs") or [])],
            metadata=dict(data.get("metadata", {}) or {}),
            ts=float(data.get("ts", 0.0)),
        )


@dataclass
class MemoryCandidate:
    """A judged experience that cleared the significance threshold.

    This is the *only* shape in which an experience may leave the judgment
    stage.  It is a proposal, not a stored memory: persistence is owned by
    the downstream consolidation stage.

    Args:
        content: Refined statement (not raw stream output).
        significance: Aggregate significance in ``[0.0, 1.0]``.
        confidence: Optional initial belief for internal reorganisation paths.
            Ordinary candidates omit it and start at the provisional floor.
        reasons: The signals that fired, each with its contribution, e.g.
            ``"user_correction (w=0.85, s=1.00)"``.
        source_refs: Source references (event id / tool call id / message id).
        suggested_type: One of ``"fact"`` / ``"preference"`` /
            ``"decision"`` / ``"lesson"`` / ``"entity"`` / ``"episode"``.
        session_id: Owning session.
        created_at: Wall-clock timestamp.
        metadata: Extra provenance (experience kind, judge version, ...).
    """

    content: str
    significance: float
    confidence: float | None = None
    reasons: list[str] = field(default_factory=list)
    source_refs: list[str] = field(default_factory=list)
    suggested_type: str = "episode"
    session_id: str = ""
    created_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "content": self.content,
            "significance": self.significance,
            "confidence": self.confidence,
            "reasons": list(self.reasons),
            "source_refs": list(self.source_refs),
            "suggested_type": self.suggested_type,
            "session_id": self.session_id,
            "created_at": self.created_at,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryCandidate:
        """Build a :class:`MemoryCandidate` from a dict (see :meth:`to_dict`)."""
        return cls(
            content=str(data.get("content", "")),
            significance=float(data.get("significance", 0.0)),
            confidence=(
                float(data["confidence"])
                if data.get("confidence") is not None
                else None
            ),
            reasons=[str(r) for r in (data.get("reasons") or [])],
            source_refs=[str(r) for r in (data.get("source_refs") or [])],
            suggested_type=str(data.get("suggested_type", "episode")),
            session_id=str(data.get("session_id", "")),
            created_at=float(data.get("created_at", 0.0)),
            metadata=dict(data.get("metadata", {}) or {}),
        )


class _SignificanceSignalsMixin:
    def __init__(
        self,
        *,
        threshold: float = 0.5,
        recall_engine: Any = None,
        verifier: Any = None,
        memory_system: Any = None,
        weights: dict[str, float] | None = None,
        replay_sink: Any = None,
    ) -> None:
        self.threshold = float(threshold)
        self._recall_engine = recall_engine
        # The model-assisted final gate (async callable, optional).  See the
        # class docstring: it filters the math-approved candidates and may
        # attach subject keywords, but its failure never blocks publication.
        self._verifier = verifier
        # Retained only so existing constructors keep working; retrieval no
        # longer flows through the file facade.
        self._memory_system = memory_system
        # The arbitration funnel's producer door (see the class docstring).
        self._replay_sink = replay_sink
        self._weights: dict[str, float] = dict(DEFAULT_WEIGHTS)
        if weights:
            for key, value in weights.items():
                if key in self._weights:
                    self._weights[key] = float(value)
        #: Rolling (token counter, l2 norm) pairs over past user messages,
        #: plus the document-frequency table over their tokens.  The raw
        #: statistics behind the distributional signals -- no lexicons.
        self._msg_counters: deque[tuple[Counter, float]] = deque()
        self._msg_df: Counter[str] = Counter()

        # Content fingerprint -> prior occurrences, per session.  Populated
        # by :meth:`record` (and automatically by :meth:`judge_batch` /
        # :meth:`attach`); :meth:`judge` only reads it, so a single call is
        # deterministic and side-effect free.
        self._session_fingerprints: dict[str, dict[str, int]] = {}
        # Subscribed buses, so attach() is idempotent per bus.
        self._attached: set[int] = set()
        # The bus candidates are published on when judging observed events.
        self._attached_bus: Any = None
        self._reg_subs: dict[int, Any] = {}
        # Fire-and-forget judgment tasks, retained for cancellation/await in
        # tests and shutdown.
        self._tasks: set[asyncio.Task] = set()

    @property
    def weights(self) -> dict[str, float]:
        """A copy of the effective per-signal weights."""
        return dict(self._weights)

    def set_threshold(self, threshold: float) -> None:
        """Update the significance threshold at runtime."""
        self.threshold = float(threshold)

    def judge(self, experience: Experience) -> MemoryCandidate | None:
        """Evaluate one experience and return a candidate, or ``None``.

        Returns ``None`` when the experience is empty, too short, or its
        aggregate significance falls below :attr:`threshold`.  A ``None``
        result means "do not remember": no candidate, no event, no write.

        The call is side-effect free: repetition is measured against the
        history accumulated by :meth:`record` (fed automatically by
        :meth:`judge_batch` and :meth:`attach`), so judging the same
        experience twice yields the same result.

        Args:
            experience: The experience to evaluate.

        Returns:
            A :class:`MemoryCandidate` when significant, else ``None``.
        """
        content = _canonical_content(experience.content)
        if len(content) < _MIN_CONTENT_CHARS:
            return None

        signals, detail = self._score(experience)
        significance = self._aggregate(signals)

        # Model-validated content (memory organization / the Agent's memory
        # tool) is authoritative: the statistical pre-filter must never veto
        # what a decision model has already validated.  A non-significant
        # score is lifted to the threshold and the flag is carried on the
        # candidate metadata for audit.
        model_validated = bool((experience.metadata or {}).get("model_validated"))
        if significance < self.threshold:
            if not model_validated:
                return None
            significance = self.threshold

        reasons = [
            f"{name} (w={self._weights.get(name, 0.0):.2f}, s={signals[name]:.2f})" for name in SIGNALS if signals.get(name, 0.0) > 0.0
        ]

        stored = content[:_MAX_CANDIDATE_CHARS]
        metadata: dict[str, Any] = {
            "experience_kind": experience.kind,
            "signals": dict(signals),
            "detail": detail,
            "judge_version": "1.0",
        }
        if model_validated:
            metadata["model_validated"] = True
        # Carry the origin turn so rollback can purge exactly the nodes
        # produced by turns that were discarded.
        experience_turn = (experience.metadata or {}).get("turn")
        if isinstance(experience_turn, int) and not isinstance(experience_turn, bool):
            metadata["turn"] = experience_turn
        if len(content) > len(stored):
            # The node keeps the truncated summary for lexical math; the
            # verbatim statement rides along into the detail layer (the
            # hippocampal-trace analog: details are never discarded).
            metadata["full_content"] = content
        candidate = MemoryCandidate(
            content=stored,
            significance=round(significance, 6),
            reasons=reasons,
            source_refs=list(experience.refs),
            suggested_type=self._suggest_type(experience, signals),
            session_id=experience.session_id,
            metadata=metadata,
        )
        return candidate

    def judge_batch(self, experiences: Any) -> list[MemoryCandidate]:
        """Judge an iterable of experiences, dropping the ``None`` results.

        Each experience is recorded after it is judged, so a pattern that
        repeats within the batch (or across batches) raises its own
        ``repeated_pattern`` significance on the later occurrences.

        Args:
            experiences: Iterable of :class:`Experience`.

        Returns:
            The significant candidates, in input order.
        """
        out: list[MemoryCandidate] = []
        for experience in experiences:
            candidate = self.judge(experience)
            self.record(experience)
            if candidate is not None:
                out.append(candidate)
            else:
                self._maybe_replay(experience)
        return out

    def record(self, experience: Experience) -> None:
        """Record an experience's content for repetition detection.

        Repetition is inherently a property of history, not of a single
        experience, so the streaming entry points (:meth:`judge_batch` and
        :meth:`attach`) call this automatically.  Callers judging one
        experience at a time may call it explicitly.

        Args:
            experience: The experience to remember for overlap counting.
        """
        text = _canonical_content(experience.content)
        if len(text) < _MIN_CONTENT_CHARS:
            return
        per_session = self._session_fingerprints.setdefault(experience.session_id, {})
        fingerprint = _fingerprint(text)
        per_session[fingerprint] = per_session.get(fingerprint, 0) + 1

    def _maybe_replay(self, experience: Experience) -> None:
        """Hand a rejected edge-band user message to the arbitration funnel.

        Only user messages are eligible (tool noise never deserves a second
        look), and only inside ``[REPLAY_SIGNIFICANCE_LO, threshold)`` --
        below the band the content is genuinely noise, above it the judge
        already admitted it.  The scorer is pure offline math, so this costs
        one extra pass only on the rejected path.  Fully exception-isolated:
        the funnel is an optimisation, never a judgement dependency.

        Args:
            experience: The rejected experience.
        """
        sink = self._replay_sink
        if sink is None or experience is None:
            return
        if str(experience.kind or "") not in ("user_message", "user"):
            return
        try:
            signals, _ = self._score(experience)
            significance = self._aggregate(signals)
            if REPLAY_SIGNIFICANCE_LO <= significance < self.threshold:
                sink(experience, significance)
        except Exception:
            logger.debug("replay hand-off failed", exc_info=True)

    def _assertion_score(self, tokens: list[str]) -> float:
        """Paraphrase overlap with prior user messages (cosine, no lexicon).

        A user restating a directive in different words produces a high
        cosine against the earlier wording in token space -- the
        distributional signature of a standing assertion.
        """
        if not self._msg_counters or not tokens:
            return 0.0
        counts = Counter(tokens)
        norm_a = math.sqrt(sum(v * v for v in counts.values()))
        best = 0.0
        for prior, norm_b in self._msg_counters:
            dot = sum(v * prior[t] for t, v in counts.items() if t in prior)
            if dot <= 0.0 or norm_a <= 0.0 or norm_b <= 0.0:
                continue
            best = max(best, dot / (norm_a * norm_b))
        if best < 0.5:
            return 0.0
        return min(1.0, 0.75 + 0.25 * (best - 0.5) * 2.0)

    def _entity_focus_score(self, tokens: list[str]) -> float:
        """Recurring-token signal from the message history's DF table.

        Sharing a token the user has already used in earlier messages means
        the message extends knowledge about something already tracked.
        """
        if not self._msg_df or not tokens:
            return 0.0
        df_max = max((self._msg_df.get(t, 0) for t in set(tokens)), default=0)
        if df_max < 2:
            return 0.0
        return min(0.9, 0.6 + 0.1 * (df_max - 2))

    def _novelty_score(self, tokens: list[str]) -> float:
        """Information density: mean self-information of the message tokens.

        Normalised mean IDF over the message's vocabulary.  A content-rich
        first mention scores high; stock phrases drain towards zero as the
        rolling history fills.
        """
        return _MEMMATH_INFO_DENSITY(
            tokens, dict(self._msg_df), len(self._msg_counters)
        )

    def _remember_message(self, tokens: list[str]) -> None:
        """Fold one message into the rolling distributional history."""
        counts = Counter(tokens)
        norm = math.sqrt(sum(v * v for v in counts.values()))
        self._msg_counters.append((counts, norm))
        self._msg_df = _df_update(self._msg_df, counts.keys())
        while len(self._msg_counters) > _MAX_MESSAGE_MEMORY:
            old, _ = self._msg_counters.popleft()
            self._msg_df = _df_prune(self._msg_df, old)

    def _score(self, experience: Experience) -> tuple[dict[str, float], dict[str, str]]:
        """Return ``({signal: score}, {signal: explanation})`` for one experience."""
        text = experience.content or ""
        lowered = text.lower()
        meta = experience.metadata or {}

        scores: dict[str, float] = {}
        detail: dict[str, str] = {}

        correction = self._correction_score(experience, lowered, meta)
        if correction > 0.0:
            scores["user_correction"] = correction
            detail["user_correction"] = self._correction_detail(experience, lowered, meta)

        emphasis = self._emphasis_score(experience, lowered, meta)
        if emphasis > 0.0:
            scores["user_emphasis"] = emphasis
            detail["user_emphasis"] = "explicit emphasis marker"

        repetition = self._repetition_score(experience, text)
        if repetition > 0.0:
            scores["repeated_pattern"] = repetition
            detail["repeated_pattern"] = f"content repeated {self._occurrences(experience, text)}x in session"

        error = self._error_score(experience, lowered, meta)
        if error > 0.0:
            scores["error_or_surprise"] = error
            detail["error_or_surprise"] = self._error_detail(experience, lowered, meta)

        decision = self._decision_score(experience, lowered, meta)
        if decision > 0.0:
            scores["key_decision"] = decision
            detail["key_decision"] = "goal-advancing decision marker"

        rule = experience.kind in _USER_KINDS
        if rule:
            tokens = _lexicon_tokenize(text)
            assertion = self._assertion_score(tokens)
            if assertion > 0.0:
                scores["standing_assertion"] = assertion
                detail["standing_assertion"] = "high cosine overlap with prior messages"
            focus = self._entity_focus_score(tokens)
            if focus > 0.0:
                scores["entity_focus"] = focus
                detail["entity_focus"] = "shares a recurring token with history"
            novelty = self._novelty_score(tokens)
            if novelty > 0.0:
                scores["novel_information"] = novelty
                detail["novel_information"] = "high information density"
            self._remember_message(tokens)

        association = self._association_score(experience, text)
        if association > 0.0:
            scores["strong_association"] = association
            detail["strong_association"] = "high overlap with existing memory"

        return scores, detail

    def _aggregate(self, scores: dict[str, float]) -> float:
        """Noisy-OR the weighted signal scores into ``[0, 1]``.

        ``1 - prod(1 - w_i * s_i)``: each signal independently raises the
        aggregate and saturates at 1.0, so one strong signal is enough while
        several weak ones still need to add up.
        """
        remaining = 1.0
        for name, score in scores.items():
            weight = self._weights.get(name, 0.0)
            if weight <= 0.0 or score <= 0.0:
                continue
            remaining *= 1.0 - min(1.0, weight * score)
        return 1.0 - remaining

    def _correction_score(self, experience: Experience, lowered: str, meta: dict[str, Any]) -> float:
        """Score explicit user correction/constraint, 0.0 when absent."""
        score = 0.0
        if any(bool(meta.get(flag)) for flag in _CORRECTION_FLAGS):
            score = max(score, 1.0)
        if experience.kind in ("correction", "user_correction"):
            score = max(score, 1.0)
        if self._from_feedback_learner(meta):
            score = max(score, 0.95)
        if experience.kind in _USER_KINDS and _matches(lowered, _CORRECTION_PATTERNS):
            score = max(score, 0.85)
        return score

    @staticmethod
    def _from_feedback_learner(meta: dict[str, Any]) -> bool:
        """Whether metadata marks this experience as a learned correction."""
        source = str(meta.get("source", "")).lower()
        if source in ("feedback", "feedback_learner", "learner"):
            return True
        return bool(meta.get("feedback_learner"))

    @staticmethod
    def _emphasis_score(experience: Experience, lowered: str, meta: dict[str, Any]) -> float:
        """Score explicit emphasis markers, 0.0 when absent."""
        if any(bool(meta.get(flag)) for flag in _EMPHASIS_FLAGS):
            return 1.0
        if experience.kind in _USER_KINDS and _matches(lowered, _EMPHASIS_PATTERNS):
            return 0.8
        return 0.0

    def _repetition_score(self, experience: Experience, text: str) -> float:
        """Score in-session repetition of an experience's content.

        The count includes the current occurrence: a single occurrence scores
        0.0, a second occurrence 0.7, and a third (or later) 1.0.
        """
        occurrences = self._occurrences(experience, text)
        if occurrences <= 1:
            return 0.0
        # 2 occurrences -> 0.7 (clears the default threshold on its own),
        # 3 -> 1.0, capped at 1.0.
        return min(1.0, (occurrences - 1) * 0.7)

    def _occurrences(self, experience: Experience, text: str) -> int:
        """Return the total occurrence count of ``text`` including this one."""
        fingerprint = _fingerprint(text)
        prior = self._session_fingerprints.get(experience.session_id, {}).get(fingerprint, 0)
        return prior + 1

    def _error_score(self, experience: Experience, lowered: str, meta: dict[str, Any]) -> float:
        """Score tool failures, exceptions, and surprising outcomes."""
        score = 0.0
        if experience.kind in ("error", "exception", "tool_error"):
            score = max(score, 1.0)
        elif experience.kind == "tool_result" and self._meta_error(meta):
            score = max(score, 0.9)
        elif self._meta_error(meta):
            score = max(score, 0.8)
        if "traceback (most recent call last)" in lowered:
            score = max(score, 1.0)
        if _matches(lowered, _SURPRISE_PATTERNS):
            score = max(score, 0.6)
        return score

    @staticmethod
    def _meta_error(meta: dict[str, Any]) -> bool:
        """Whether metadata indicates a failure."""
        return any(bool(meta.get(flag)) for flag in _ERROR_FLAGS)
