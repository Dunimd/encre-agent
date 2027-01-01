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

__doc__ = """Significance judgment: the single entry point into memory.

Core principle (project-wide, non-negotiable): **context != memory**.

* Context is the temporary working set inside the reasoning window; it is
  managed by compaction and lives exactly as long as the current inference
  process.
* Memory is persistent cognition that the agent keeps **only after it has
  judged, on its own, that something is meaningful to itself**.  It survives
  across sessions.
* Compaction is therefore *never* allowed to write memory.  Memory is written
  only through significance judgment.

This module implements that judgment.  :class:`SignificanceJudge` evaluates
each :class:`Experience` produced during execution and, when the aggregate
significance clears a configurable threshold, emits a
:class:`MemoryCandidate`.  Anything below the threshold is dropped: no
candidate, no event, nothing is written.

The scoring core is a pure, offline, rule-based function: no network and no
LLM are required for it to work.  Any injected dependency (the memory system)
is defensive -- a missing or failing dependency degrades the relevant signal
to inactive rather than raising.

Signals (each weighted, all overridable via ``weights``):

``user_correction`` / ``user_emphasis``
    Explicit user correction or emphasis, recognised from the feedback
    learner or from correction patterns in a user message.
``repeated_pattern``
    A pattern seen repeatedly within the session (token-overlap matched).
``error_or_surprise``
    Tool failures, exceptions, or results that contradict expectations.
``key_decision``
    A decision that advances the goal (commitments, choices, resolutions).
``strong_association``
    Strong association with existing memory, measured through the injected
    memory system's local retrieval.
"""


import asyncio
import hashlib
import math
import re
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any
from encre.logging_config import get_logger
from encre import native_api as _native_bridge

from ._judgment_common import (
    DEFAULT_WEIGHTS as DEFAULT_WEIGHTS,
    REPLAY_SIGNIFICANCE_LO as REPLAY_SIGNIFICANCE_LO,
    SIGNALS as SIGNALS,
    _CJK_RUN_RE as _CJK_RUN_RE,
    _CORRECTION_FLAGS as _CORRECTION_FLAGS,
    _CORRECTION_PATTERNS as _CORRECTION_PATTERNS,
    _DECISION_FLAGS as _DECISION_FLAGS,
    _DECISION_KINDS as _DECISION_KINDS,
    _DECISION_PATTERNS as _DECISION_PATTERNS,
    _DECISION_WEAK_PATTERNS as _DECISION_WEAK_PATTERNS,
    _EMPHASIS_FLAGS as _EMPHASIS_FLAGS,
    _EMPHASIS_PATTERNS as _EMPHASIS_PATTERNS,
    _ERROR_FLAGS as _ERROR_FLAGS,
    _INNER_EVENT_FIELDS as _INNER_EVENT_FIELDS,
    _LEXICON_MAX_GRAM as _LEXICON_MAX_GRAM,
    _LEXICON_MIN_FREQ as _LEXICON_MIN_FREQ,
    _LEXICON_MIN_INDEPENDENCE as _LEXICON_MIN_INDEPENDENCE,
    _LEXICON_MIN_PMI as _LEXICON_MIN_PMI,
    _LEXICON_STAT_GRAM as _LEXICON_STAT_GRAM,
    _MAX_CANDIDATE_CHARS as _MAX_CANDIDATE_CHARS,
    _MAX_MESSAGE_MEMORY as _MAX_MESSAGE_MEMORY,
    _MEMMATH_DF_ADD as _MEMMATH_DF_ADD,
    _MEMMATH_DF_REMOVE as _MEMMATH_DF_REMOVE,
    _MEMMATH_INFO_DENSITY as _MEMMATH_INFO_DENSITY,
    _MEMMATH_TOKENIZE as _MEMMATH_TOKENIZE,
    _MIN_CONTENT_CHARS as _MIN_CONTENT_CHARS,
    _SURPRISE_PATTERNS as _SURPRISE_PATTERNS,
    _USER_KINDS as _USER_KINDS,
    logger as logger,
)

from ._judgment_signals import (
    Experience as Experience,
    MemoryCandidate as MemoryCandidate,
    _SignificanceSignalsMixin as _SignificanceSignalsMixin,
    _canonical_content as _canonical_content,
    _df_prune as _df_prune,
    _df_update as _df_update,
    _fingerprint as _fingerprint,
)

from . import _judgment_signals as _judgment_signals

from ._judgment_publish import (
    _SignificancePublishMixin as _SignificancePublishMixin,
    _extract_content as _extract_content,
    _matches as _matches,
    _unwrap_event_payload as _unwrap_event_payload,
    looks_like_correction as looks_like_correction,
)

_fingerprint.__module__ = 'encre.memdir.judgment'
_canonical_content.__module__ = 'encre.memdir.judgment'
_df_update.__module__ = 'encre.memdir.judgment'
_df_prune.__module__ = 'encre.memdir.judgment'
Experience.__module__ = 'encre.memdir.judgment'
MemoryCandidate.__module__ = 'encre.memdir.judgment'
_extract_content.__module__ = 'encre.memdir.judgment'
_unwrap_event_payload.__module__ = 'encre.memdir.judgment'
_matches.__module__ = 'encre.memdir.judgment'
looks_like_correction.__module__ = 'encre.memdir.judgment'

__all__ = [
    "REPLAY_SIGNIFICANCE_LO",
    "Experience",
    "MemoryCandidate",
    "SignificanceJudge",
    "looks_like_correction",
]

#: Derived word set (longest-match segmentation input).  Empty until the
#: first :func:`refresh_lexicon`; the tokenizer then falls back to bigrams.
_LEXICON_SET: set[str] = set()

#: List view of :data:`_LEXICON_SET` handed to the native tokenizer; order
#: is irrelevant (the native side builds a set).  Kept in sync by
#: :func:`refresh_lexicon` via :func:`_sync_lexicon_list`.
_LEXICON_LIST: list[str] = []

#: Fingerprint of the corpus the current lexicon was built from; repeated
#: refreshes with an unchanged corpus are skipped entirely.
_LEXICON_SIG: str = ""

def _sync_lexicon_list() -> None:
    """Mirror :data:`_LEXICON_SET` into the list view used by native calls."""
    global _LEXICON_LIST
    _LEXICON_LIST = list(_LEXICON_SET)

def _lexicon_list() -> list[str]:
    """Current statistical lexicon as a list for native kernel calls."""
    return _LEXICON_LIST

def refresh_lexicon(texts: Any, assisted: Any = None) -> None:
    """Rebuild the statistical lexicon from the visible corpus.

    Unsupervised new-word discovery, classical information theory only:
    every CJK n-gram (2..4 chars) that recurs at least
    :data:`_LEXICON_MIN_FREQ` times and whose observed frequency massively
    exceeds the product of its split frequencies (PMI >=
    :data:`_LEXICON_MIN_PMI`) becomes a word.  A 3-char name like
    ``李晓明`` recurs as one block, so its internal bigrams (``李晓`` /
    ``晓明``) occur **only** inside it and are absorbed by
    longest-match-first segmentation -- exactly the failure the legacy
    bigram window could never fix.

    The statistical core is assisted by the model: candidates created
    through ``memory_create`` may carry ``metadata["model_keywords"]`` and
    those are passed here as ``assisted``.  Each suggestion is admitted
    ONLY after corpus validation (2.._LEXICON_MAX_GRAM CJK chars AND at
    least one occurrence in the corpus census), so a hallucinated term
    can never reach the tokenizer -- the model proposes, the corpus
    disposes.

    Cheap to call often: an unchanged corpus (same character census
    fingerprint) short-circuits to a no-op, so callers can refresh on every
    curation pass.

    Args:
        texts: Iterable of raw corpus texts (memory contents).
        assisted: Optional iterable of model-suggested words.
    """
    global _LEXICON_SET, _LEXICON_SIG
    freq: Counter[str] = Counter()
    total_chars = 0
    for text in texts:
        if not text:
            continue
        for run in _CJK_RUN_RE.findall(text.lower()):
            total_chars += len(run)
            for n in range(1, _LEXICON_STAT_GRAM + 1):
                for i in range(len(run) - n + 1):
                    freq[run[i : i + n]] += 1
    if not total_chars:
        return

    def _admit_assisted(target: set[str]) -> None:
        if not assisted:
            return
        for word in assisted:
            w = str(word or "").strip().lower()
            if 2 <= len(w) <= _LEXICON_MAX_GRAM and _CJK_RUN_RE.fullmatch(w) and freq.get(w, 0) >= 1:
                target.add(w)

    # Coverage census: for every gram, the largest count of an (n+1)-gram
    # that contains it as prefix or suffix -- i.e. how many of its
    # occurrences are explained by one longer fixed phrase.
    max_cover: dict[str, int] = {}
    for gram, count in freq.items():
        if len(gram) < 2:
            continue
        for sub in (gram[:-1], gram[1:]):
            if count > max_cover.get(sub, 0):
                max_cover[sub] = count
    # Corpus fingerprint: total CJK volume + gram-count census.  Any edit
    # shifts at least one counter, so a genuine change never dedupes away.
    sig = hashlib.sha1(
        f"{total_chars}|{sum(freq.values())}|{len(freq)}".encode(),
    ).hexdigest()
    if sig == _LEXICON_SIG:
        # Corpus unchanged, but fresh model suggestions still get admitted
        # into the existing word set (validated against the census above).
        _admit_assisted(_LEXICON_SET)
        _sync_lexicon_list()
        return
    words: set[str] = set()
    for gram, count in freq.items():
        if len(gram) < 2 or len(gram) > _LEXICON_MAX_GRAM:
            continue
        if count < _LEXICON_MIN_FREQ:
            continue
        best_pmi = 0.0
        for k in range(1, len(gram)):
            split = freq.get(gram[:k], 0) * freq.get(gram[k:], 0)
            if split > 0:
                best_pmi = max(best_pmi, count * total_chars / split)
        if best_pmi < _LEXICON_MIN_PMI:
            continue
        # Independence: occurrences explained by ONE longer fixed phrase
        # (either single-character extension) do not count as free uses.
        independent = count - max_cover.get(gram, 0)
        if independent <= 0 or independent / count < _LEXICON_MIN_INDEPENDENCE:
            continue
        words.add(gram)
    _admit_assisted(words)
    _LEXICON_SET = words
    _LEXICON_SIG = sig
    _sync_lexicon_list()
    logger.debug(
        "lexicon refreshed: {} statistical words from {} chars",
        len(words),
        total_chars,
    )

def _lexicon_tokenize(text: str) -> list[str]:
    """Split text into normalised tokens for distributional statistics.

    Lowercases the input and extracts runs of at least two alphanumeric or
    underscore characters. CJK characters (Unicode range U+4E00-U+9FFF) are
    segmented against the statistical lexicon (see :func:`refresh_lexicon`)
    with longest-match-first; runs no lexicon entry covers fall back to the
    legacy overlapping-bigram window, and before the lexicon exists at all
    the whole run uses that window.  No lexicons are hardcoded anywhere --
    the lexicon is derived from the corpus itself by pointwise mutual
    information.

    Args:
        text: Raw text to tokenize.

    Returns:
        List of lowercased token strings.
    """
    return _MEMMATH_TOKENIZE(text, _LEXICON_LIST)

class SignificanceJudge(_SignificanceSignalsMixin, _SignificancePublishMixin):
    """Decides which experiences are meaningful enough to become memory.

    The judge is the single gate into memory.  It is deliberately pure and
    offline by default: :meth:`judge` runs no network or LLM call, so it is
    usable from any context.  Dependencies (the memory system, an optional
    LLM assist) are injected, never reached for globally.

    Args:
        threshold: Minimum aggregate significance for a candidate.  Content
            below it yields ``None`` -- "not worth remembering".
        recall_engine: Optional object exposing ``recall(query, top_k)``
            (e.g. :class:`~encre.memdir.recall.RecallEngine`); used for the
            ``strong_association`` signal.  When absent the signal is simply
            inactive.
        verifier: Optional async callable ``(candidates) -> candidates`` --
            the model-assisted final gate.  The math threshold is a cheap
            pre-filter; the verifier (when provided) re-judges each survivor
            with the model -- one thinking-disabled call per candidate that
            answers only a worth score -- and returns the subset worth
            remembering.  The gate is fail-closed: a verifier that returns
            an empty subset (scorer missing, call failed, score unparsable)
            publishes nothing, so unverified candidates never reach storage.
        memory_system: Optional file facade kept for callers that still hold
            one; it is not used for retrieval (the facade has none).
        weights: Optional per-signal weight overrides.  Unknown keys are
            ignored; known keys not supplied keep their default.
        replay_sink: Optional callable ``(experience, significance)`` -- the
            arbitration funnel's producer door
            (:meth:`~encre.memdir.arbitration.ArbitrationQueue.enqueue_replay`).
            When a *user message* is rejected with a significance inside the
            edge band ``[REPLAY_SIGNIFICANCE_LO, threshold)``, it is handed
            here for a model's second look instead of being silently
            forgotten.  Sink failures are logged, never raised.
    """

    SIGNALS = SIGNALS

    DEFAULT_WEIGHTS = DEFAULT_WEIGHTS

    @staticmethod
    def _correction_detail(experience: Experience, lowered: str, meta: dict[str, Any]) -> str:
        if any(bool(meta.get(flag)) for flag in _CORRECTION_FLAGS):
            return "metadata correction flag"
        if experience.kind in ("correction", "user_correction"):
            return "correction experience kind"
        if SignificanceJudge._from_feedback_learner(meta):
            return "sourced from feedback learner"
        if _matches(lowered, _CORRECTION_PATTERNS):
            return "user correction pattern"
        return "correction signal"

    def _association_score(self, _experience: Experience, text: str) -> float:
        """Score overlap with existing memory through associative recall.

        Retrieval goes only through
        :class:`~encre.memdir.recall.RecallEngine` (the single retrieval path);
        the engine is an optional collaborator, so a judge built without one --
        or with a store that is empty or failing -- degrades to ``0.0``
        (signal inactive), keeping the judge offline and never raising.
        """
        engine = self._recall_engine
        if engine is None:
            return 0.0
        try:
            hits = engine.recall(text, top_k=3)
        except Exception:
            logger.debug("memory recall failed", exc_info=True)
            return 0.0
        best = 0.0
        for hit in hits or []:
            score = float(getattr(hit, "score", 0.0) or 0.0)
            if score > best:
                best = score
        # 0.5 similarity is the point at which association becomes meaningful.
        return min(1.0, best / 0.5) if best >= 0.5 else 0.0

    def attach(self, bus: Any) -> None:
        """Subscribe to ``bus`` and judge experiences as events arrive.

        The bus is expected to follow :class:`~encre.events.ledger.EventSourcedBus`
        semantics: ``subscribe(kind, handler)`` where ``kind`` may be ``"*"``.
        On each event the handler converts it into an :class:`Experience`,
        judges it, and -- only for candidates that clear the threshold --
        publishes a ``"memory_candidate"`` event carrying the candidate dict.

        Nothing is persisted here: this stage judges and announces.  Storage
        is a separate downstream responsibility.

        Idempotent per bus instance; never raises into the publisher (the
        bus isolates observer failures, and the handler is defensive).

        Args:
            bus: The event backbone to observe and publish on.
        """
        if bus is None or id(bus) in self._attached:
            return
        self._attached.add(id(bus))
        self._attached_bus = bus
        from encre.triggers import (
            Action,
            Subscription,
            TriggerSource,
            get_shared_registry,
        )

        # Semantic wildcard judge — bound strictly to this bus and uniquely
        # named per judge instance so sibling loops never collide in the
        # shared registry and unregister always removes our own handler.
        registry = get_shared_registry()
        registry.attach_bus(bus)
        subscription = Subscription(
            owner="memdir.judgment",
            source=TriggerSource.EVENT,
            kinds=("*",),
            action=Action.OBSERVE,
            name=f"experience_judge:{id(self):x}",
        )
        self._reg_subs[id(bus)] = registry.register(subscription, self._on_event, bus=bus)

    observe = attach

_judgment_signals._lexicon_tokenize = _lexicon_tokenize
_judgment_signals._matches = _matches


_REEXPORTED_IMPORTS = (
    Counter,
    _native_bridge,
    asyncio,
    dataclass,
    deque,
    field,
    get_logger,
    math,
    re,
    time,
)
