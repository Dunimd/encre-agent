#!/usr/bin/env python3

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

import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, ClassVar

from encre.logging_config import get_logger
from encre.memdir.judgment import (
    _fingerprint,
    _lexicon_list,
    _lexicon_tokenize,
)

logger = get_logger(__name__)

# ----------------------------------------------------------------------
# Native memmath kernels (Encre Agent Core, via the _native extension)
# ----------------------------------------------------------------------

#: The compiled extension is mandatory: every kernel below is the native
#: implementation (import-time reexport; missing symbols raise on call).
from encre import native_api as _native_bridge

_MEMMATH_BUILD_IDF = _native_bridge.memmath_build_idf
_MEMMATH_TF_IDF_VECTORIZE = _native_bridge.memmath_tf_idf_vectorize
_MEMMATH_COSINE_SIMILARITY = _native_bridge.memmath_cosine_similarity
_MEMMATH_JACCARD_SIMILARITY = _native_bridge.memmath_jaccard_similarity

"""The single lexical index: TF-IDF cosine scoring over memories.

Retrieval is intentionally modelled with classical TF-IDF weighting plus a
Jaccard-similarity fallback instead of downloading an embedding model.  This
module owns the one lexical scorer in the tree: the memory graph
(:class:`~encre.memdir.layers.MemoryLayerStore`) indexes its visible entries
through :class:`SemanticMemorySearch`, and associative recall
(:class:`~encre.memdir.recall.RecallEngine`) asks the store for its seeds, so
there is exactly one index implementation and one retrieval path.

The higher-level prompt construction (see :mod:`encre.memdir.system`) may still
ask the active session backend to rerank results, but no internal model is
initialised here. This module also provides a lightweight
:class:`WorkingMemory` scratchpad and a :class:`MemoryConsolidator` that
detects duplicate, conflicting, and stale memory files.
"""


def _build_idf(corpus: list[str]) -> dict[str, float]:
    """Compute smoothed inverse-document-frequency weights for a corpus.

    Uses the smoothed formula ``log((n+1)/(df+1)) + 1`` so terms that
    appear in every document still retain a small positive weight.

    Args:
        corpus: List of document strings.

    Returns:
        Mapping from term to its IDF weight. Empty for an empty corpus.
    """
    return _MEMMATH_BUILD_IDF(list(corpus), _lexicon_list())


def _tf_idf_vectorize(doc: str, idf: dict[str, float], vocabulary: set[str]) -> dict[str, float]:
    """Convert a document into a TF-IDF term vector restricted to a vocabulary.

    Args:
        doc: Document text.
        idf: Pre-computed IDF weights from :func:`_build_idf`.
        vocabulary: Set of terms to keep; others are ignored.

    Returns:
        Sparse mapping from term to its TF-IDF weight.
    """
    return _MEMMATH_TF_IDF_VECTORIZE(doc, idf, set(vocabulary), _lexicon_list())


def _cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    """Return the cosine similarity between two sparse term vectors.

    Args:
        a: First term-weight vector.
        b: Second term-weight vector.

    Returns:
        Cosine similarity in ``[0, 1]``; ``0.0`` if either vector is empty
        or has zero magnitude.
    """
    return _MEMMATH_COSINE_SIMILARITY(dict(a), dict(b))


def _jaccard_similarity(a: str, b: str) -> float:
    """Return the Jaccard similarity of the token sets of two texts.

    Useful as a fallback when TF-IDF vectors are too sparse to overlap.

    Args:
        a: First text.
        b: Second text.

    Returns:
        Jaccard coefficient in ``[0, 1]``; ``0.0`` if either side is empty.
    """
    # Empty sides are the common degenerate case during memory-dedup scans.
    # Answer in Python before crossing the native boundary: each crossing
    # copies the whole statistical lexicon into a Vec, which dominates the
    # cost when the lexicon is large.
    if not a or not b:
        return 0.0
    return _MEMMATH_JACCARD_SIMILARITY(a, b, _lexicon_list())


def _jaccard_sets(a: set[str], b: set[str]) -> float:
    """Return the Jaccard similarity between two already-tokenised sets.

    The single set-Jaccard implementation shared by memory curation,
    distillation and feedback matching.

    Args:
        a: First token set.
        b: Second token set.

    Returns:
        Jaccard coefficient in ``[0, 1]``; ``0.0`` when both sets are empty.
    """
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


@dataclass
class SearchResult:
    """A single memory retrieval hit returned by :class:`SemanticMemorySearch`."""
    file_name: str
    score: float
    snippet: str = ""
    memory_type: str = ""
    description: str = ""


#: Character window used to build a query-centred excerpt.
SNIPPET_WINDOW = 240


def _query_window(text: str, terms: list[str], window: int = SNIPPET_WINDOW) -> str:
    """Return the excerpt of ``text`` holding the most query-term hits.

    The whole document is searchable, but only the window around the densest
    cluster of query terms is shown, so a hit deep inside a long memory is
    still recognisable to a human reader.

    Args:
        text: Document text.
        terms: Query terms (already tokenised).
        window: Maximum excerpt length in characters.

    Returns:
        The best window, or the document prefix when no term occurs.
    """
    if not text:
        return ""
    lowered = text.lower()
    positions: list[int] = []
    for term in terms:
        start = 0
        while True:
            hit = lowered.find(term, start)
            if hit < 0:
                break
            positions.append(hit)
            start = hit + 1
    if not positions:
        return text[:window]
    positions.sort()
    best_start, best_hits = 0, 0
    left = 0
    for right, pos in enumerate(positions):
        while pos - positions[left] >= window:
            left += 1
        hits = right - left + 1
        if hits > best_hits:
            best_hits = hits
            best_start = max(0, positions[left] - 20)
    excerpt = text[best_start:best_start + window].strip()
    prefix = "..." if best_start > 0 else ""
    suffix = "..." if best_start + window < len(text) else ""
    return prefix + excerpt + suffix


class SemanticMemorySearch:
    """The single local lexical index over id -> text documents.

    This module intentionally does not initialize or download any separate
    embedding model. Retrieval is based on tf-idf with Jaccard fallback.  The
    memory graph calls :meth:`index` with its visible entries (ids as keys) and
    uses the returned scores as recall seeds; the memory-directory facade is a
    thin corpus adapter over the same scorer.
    Higher-level LLM reranking, if needed, should use the current session
    backend chosen by the user rather than an internal model.
    """

    def __init__(self, memory_dir: str) -> None:
        """Create a searcher bound to a memory directory on disk."""
        self._memory_dir = memory_dir
        self._corpus: dict[str, str] = {}
        self._idf: dict[str, float] = {}
        self._vocabulary: set[str] = set()
        self._dirty = True

    def index(self, files: dict[str, str]) -> None:
        """Build the in-memory corpus, IDF weights, and vocabulary.

        Args:
            files: Mapping of filename to file content to index.
        """
        self._corpus = dict(files)
        self._idf = _build_idf(list(files.values()))
        self._vocabulary = set(self._idf)
        self._dirty = False

    def search(self, query: str, top_k: int = 5, min_score: float = 0.05) -> list[SearchResult]:
        """Search memory files for the given query.

        First ranks files by cosine similarity of TF-IDF vectors; if no
        file clears ``min_score``, falls back to Jaccard token overlap.

        Args:
            query: Free-text query string.
            top_k: Maximum number of results to return.
            min_score: Minimum similarity threshold for inclusion.

        Returns:
            Up to ``top_k`` :class:`SearchResult` objects, highest first.
        """
        if self._dirty:
            # Lazy (re)index when files on disk may have changed
            self._rebuild_from_disk()
        if not self._corpus:
            return []

        terms = _lexicon_tokenize(query)
        results: list[SearchResult] = []
        q_vec = _tf_idf_vectorize(query, self._idf, self._vocabulary)
        if q_vec:
            for name, text in self._corpus.items():
                d_vec = _tf_idf_vectorize(text, self._idf, self._vocabulary)
                score = _cosine_similarity(q_vec, d_vec)
                if score >= min_score:
                    results.append(SearchResult(
                        file_name=name,
                        score=score,
                        snippet=_query_window(text, terms),
                    ))

        if not results:
            # Fall back to token-overlap similarity when TF-IDF finds nothing
            for name, text in self._corpus.items():
                score = _jaccard_similarity(query, text)
                if score >= min_score:
                    results.append(SearchResult(
                        file_name=name,
                        score=score,
                        snippet=_query_window(text, terms),
                    ))

        results.sort(key=lambda r: r.score, reverse=True)
        # Return only the top_k highest-scoring results
        return results[:top_k]

    def search_relevant(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """Search using a stricter relevance threshold (0.10)."""
        return self.search(query, top_k=top_k, min_score=0.10)

    def _rebuild_from_disk(self) -> None:
        """Index the memory directory through the canonical graph store.

        The directory is not scanned here: :class:`MemoryLayerStore` is the
        single storage front door, and :meth:`MemoryLayerStore.ingest_memory_dir`
        already owns the skip rules (``MEMORY.md`` entrypoint, dotfiles,
        underscore-prefixed internals, non-markdown) and the decryption path.
        This adapter only renames the ingested nodes back to their file names,
        which is what this facade's results expose.

        A store failure degrades to an empty corpus, keeping retrieval
        best-effort rather than raising into the caller.
        """
        from encre.memdir.layers import MemoryLayerStore

        try:
            store = None
            try:
                from encre.contracts.evolution_lookup import get_shared_evolution_engine

                shared = get_shared_evolution_engine().memory_layers
                if os.path.abspath(str(shared.root)) == os.path.abspath(
                    str(self._memory_dir)
                ):
                    store = shared
            except Exception:
                store = None
            if store is None:
                store = MemoryLayerStore(self._memory_dir)
            store.ingest_memory_dir()
            files: dict[str, str] = {}
            for entry in store.visible_entries():
                source = str(entry.source or "")
                if not source.startswith("md:"):
                    continue
                files[source[3:]] = str(entry.content or "")
        except Exception:
            logger.debug("rebuild from disk failed", exc_info=True)
            files = {}
        self.index(files)


@dataclass
class WorkingMemory:
    """A lightweight scratchpad tracking the agent's active reasoning state.

    Holds the current goal, subgoals, hypotheses (with confirm/reject
    outcomes), findings, open questions, and a free-form scratchpad. It can
    be serialised to/from a plain dict for persistence between turns.
    """
    current_goal: str = ""
    subgoals: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    scratchpad: list[str] = field(default_factory=list)
    _created_at: float = field(default_factory=time.time)

    def set_goal(self, goal: str) -> None:
        """Replace the current goal with a new one."""
        self.current_goal = goal

    def add_subgoal(self, subgoal: str) -> None:
        """Record a subgoal, avoiding duplicates."""
        if subgoal not in self.subgoals:
            self.subgoals.append(subgoal)

    def complete_subgoal(self, subgoal: str) -> None:
        """Remove a subgoal once it has been accomplished."""
        if subgoal in self.subgoals:
            self.subgoals.remove(subgoal)

    def add_hypothesis(self, hypothesis: str) -> None:
        """Register a working hypothesis (deduplicated)."""
        if hypothesis not in self.hypotheses:
            self.hypotheses.append(hypothesis)

    def confirm_hypothesis(self, hypothesis: str) -> None:
        """Mark a hypothesis confirmed, moving it to findings."""
        if hypothesis in self.hypotheses:
            self.hypotheses.remove(hypothesis)
        if hypothesis not in self.findings:
            self.findings.append(f"[CONFIRMED] {hypothesis}")

    def reject_hypothesis(self, hypothesis: str) -> None:
        """Mark a hypothesis rejected, recording it in findings."""
        if hypothesis in self.hypotheses:
            self.hypotheses.remove(hypothesis)
        self.findings.append(f"[REJECTED] {hypothesis}")

    def add_finding(self, finding: str) -> None:
        """Append a finding (deduplicated)."""
        if finding not in self.findings:
            self.findings.append(finding)

    def add_question(self, question: str) -> None:
        """Record an open question (deduplicated)."""
        if question not in self.open_questions:
            self.open_questions.append(question)

    def resolve_question(self, question: str, answer: str = "") -> None:
        """Resolve an open question, recording it as a finding."""
        if question in self.open_questions:
            self.open_questions.remove(question)
        entry = f"Q: {question}"
        if answer:
            entry += f" -> {answer}"
        self.findings.append(entry)

    def note(self, text: str) -> None:
        """Append a free-form note to the scratchpad."""
        self.scratchpad.append(text)

    def summarize(self) -> str:
        """Render the working memory as a readable Markdown-ish summary.

        Returns:
            A multi-line summary, or ``"(empty working memory)"`` if empty.
        """
        parts: list[str] = []
        if self.current_goal:
            parts.append(f"Goal: {self.current_goal}")
        if self.subgoals:
            parts.append("Subgoals:")
            parts.extend(f"  - {sg}" for sg in self.subgoals)
        if self.hypotheses:
            parts.append("Hypotheses:")
            parts.extend(f"  - {h}" for h in self.hypotheses)
        if self.findings:
            parts.append("Findings:")
            parts.extend(f"  - {f}" for f in self.findings[-10:])
        if self.open_questions:
            parts.append("Open questions:")
            parts.extend(f"  - {q}" for q in self.open_questions)
        if self.scratchpad:
            parts.append("Scratchpad:")
            parts.extend(f"  - {s}" for s in self.scratchpad[-5:])
        return "\n".join(parts) if parts else "(empty working memory)"

    def to_dict(self) -> dict[str, Any]:
        """Serialise the working memory to a plain dict for persistence."""
        return {
            "current_goal": self.current_goal,
            "subgoals": list(self.subgoals),
            "hypotheses": list(self.hypotheses),
            "findings": list(self.findings),
            "open_questions": list(self.open_questions),
            "scratchpad": list(self.scratchpad),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WorkingMemory:
        """Reconstruct a :class:`WorkingMemory` from a dict (see :meth:`to_dict`)."""
        wm = cls()
        wm.current_goal = d.get("current_goal", "")
        wm.subgoals = d.get("subgoals", [])
        wm.hypotheses = d.get("hypotheses", [])
        wm.findings = d.get("findings", [])
        wm.open_questions = d.get("open_questions", [])
        wm.scratchpad = d.get("scratchpad", [])
        return wm


@dataclass
class ConsolidationAction:
    """A proposed change to the memory set produced by the consolidator."""
    action: str
    file_a: str
    file_b: str = ""
    reason: str = ""
    merged_content: str = ""


# Precompiled backticked file-reference pattern (staleness scan per file).
_BACKTICK_FILE_REF_RE = re.compile(r"`([\w./-]+\.[\w]+):\d+`|`([\w./-]+\.[\w]+)`")


class MemoryConsolidator:
    """Detect duplicate, conflicting, and stale memory files and propose fixes.

    The consolidator scans pairs of memory files for high textual overlap
    (duplicates), opposing claims (conflicts), and dangling file:line
    references (staleness), returning :class:`ConsolidationAction` objects
    that an operator or higher-level routine can apply or review.
    """
    SIMILARITY_THRESHOLD = 0.75
    CONFLICT_PATTERNS: ClassVar[list[tuple[str, str]]] = [
        (r"\b(?:do not|don't|never|should not|must not|avoid|forbidden|prohibited)\b",
         r"\b(?:do|always|should|must|use|prefer|recommended|allowed)\b"),
        (r"\b(?:remove|delete|drop|discard|abandon)\b",
         r"\b(?:keep|retain|preserve|maintain|add)\b"),
    ]

    def __init__(self, memory_dir: str) -> None:
        """Create a consolidator bound to a memory directory."""
        self._memory_dir = memory_dir

    def find_duplicates(self, files: dict[str, str]) -> list[ConsolidationAction]:
        """Find near-duplicate memory pairs and propose merging them.

        Any pair whose Jaccard similarity meets ``SIMILARITY_THRESHOLD``
        yields a ``merge`` action whose ``merged_content`` pre-computes the
        union of unique lines.

        Args:
            files: Mapping of filename to content.

        Returns:
            List of ``merge`` :class:`ConsolidationAction` objects.
        """
        actions: list[ConsolidationAction] = []
        names = list(files.keys())
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                score = _jaccard_similarity(files[names[i]], files[names[j]])
                if score >= self.SIMILARITY_THRESHOLD:
                    actions.append(ConsolidationAction(
                        action="merge",
                        file_a=names[i],
                        file_b=names[j],
                        reason=f"Jaccard similarity {score:.2f} >= {self.SIMILARITY_THRESHOLD}",
                        merged_content=self._merge_pair(files[names[i]], files[names[j]]),
                    ))
        return actions

    # ---- entry-level duplication (layered memory) ------------------------

    @staticmethod
    def entry_similarity(a: Any, b: Any) -> float:
        """Similarity of two memory entries in ``[0.0, 1.0]``.

        Identical normalised content short-circuits to ``1.0`` so that entries
        whose tokens are too short for Jaccard still deduplicate; otherwise the
        Jaccard token similarity is returned.  This is the *same* similarity
        core the file-level path uses, exposed for entry-based callers.

        Args:
            a: First entry (any object exposing a ``content`` attribute).
            b: Second entry (any object exposing a ``content`` attribute).

        Returns:
            Similarity in ``[0.0, 1.0]``.
        """
        text_a = str(getattr(a, "content", "") or "")
        text_b = str(getattr(b, "content", "") or "")
        if not text_a or not text_b:
            return 0.0
        if _fingerprint(text_a) == _fingerprint(text_b):
            return 1.0
        return _jaccard_similarity(text_a, text_b)

    def find_entry_match(self, entry: Any, pool: list[Any]) -> Any | None:
        """Return the first entry in ``pool`` that duplicates ``entry``.

        Entry-level counterpart of :meth:`find_duplicates`, reusing exactly the
        same similarity core and :attr:`SIMILARITY_THRESHOLD`.

        Args:
            entry: The candidate entry.
            pool: Existing entries to compare against.

        Returns:
            The first duplicate found, or ``None``.
        """
        for other in pool:
            if self.entry_similarity(entry, other) >= self.SIMILARITY_THRESHOLD:
                return other
        return None

    def find_entry_duplicates(self, entries: list[Any]) -> list[ConsolidationAction]:
        """Find near-duplicate entry pairs and propose merging them.

        Args:
            entries: Entries (any objects exposing ``id`` and ``content``).

        Returns:
            List of ``merge`` :class:`ConsolidationAction` objects whose
            ``file_a`` / ``file_b`` carry the entry ids.
        """
        actions: list[ConsolidationAction] = []
        for i in range(len(entries)):
            for j in range(i + 1, len(entries)):
                score = self.entry_similarity(entries[i], entries[j])
                if score >= self.SIMILARITY_THRESHOLD:
                    actions.append(ConsolidationAction(
                        action="merge",
                        file_a=str(getattr(entries[i], "id", i)),
                        file_b=str(getattr(entries[j], "id", j)),
                        reason=(
                            f"entry similarity {score:.2f} >= "
                            f"{self.SIMILARITY_THRESHOLD}"
                        ),
                        merged_content=self._merge_pair(
                            str(getattr(entries[i], "content", "")),
                            str(getattr(entries[j], "content", "")),
                        ),
                    ))
        return actions

    def find_conflicts(self, files: dict[str, str]) -> list[ConsolidationAction]:
        """Detect pairs of memories that make opposing claims.

        Only considers pairs with moderate textual overlap (Jaccard >= 0.30)
        and flags those whose phrasing matches :attr:`CONFLICT_PATTERNS`.

        Args:
            files: Mapping of filename to content.

        Returns:
            List of ``flag_conflict`` actions.
        """
        actions: list[ConsolidationAction] = []
        names = list(files.keys())
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a = files[names[i]]
                b = files[names[j]]
                if _jaccard_similarity(a, b) < 0.30:
                    continue
                if self._has_opposing_claims(a, b):
                    actions.append(ConsolidationAction(
                        action="flag_conflict",
                        file_a=names[i],
                        file_b=names[j],
                        reason="Opposing claims detected",
                    ))
        return actions

    def find_stale(self, files: dict[str, str], age_days: dict[str, int], stale_threshold_days: int = 30) -> list[ConsolidationAction]:
        """Flag old memories whose file:line references no longer resolve.

        Args:
            files: Mapping of filename to content.
            age_days: Mapping of filename to age in days.
            stale_threshold_days: Minimum age before references are checked.

        Returns:
            List of ``mark_stale`` actions listing missing referenced paths.
        """
        actions: list[ConsolidationAction] = []
        for name, text in files.items():
            days = age_days.get(name, 0)
            if days < stale_threshold_days:
                continue
            refs = _BACKTICK_FILE_REF_RE.findall(text)
            missing: list[str] = []
            for ref_tuple in refs:
                path = ref_tuple[0] or ref_tuple[1]
                if path and not self._path_exists(path):
                    missing.append(path)
            if missing:
                actions.append(ConsolidationAction(
                    action="mark_stale",
                    file_a=name,
                    reason=f"References missing files: {', '.join(missing[:3])}",
                ))
        return actions

    def consolidate(self, files: dict[str, str], age_days: dict[str, int] | None = None) -> list[ConsolidationAction]:
        """Run all checks and return prioritised consolidation actions.

        Combines duplicates, conflicts, and (optionally) staleness results,
        then sorts them by action priority (merge < conflict < stale).

        Args:
            files: Mapping of filename to content.
            age_days: Optional filename-to-age mapping enabling staleness.

        Returns:
            A prioritised list of :class:`ConsolidationAction` objects.
        """
        actions = self.find_duplicates(files) + self.find_conflicts(files)
        if age_days:
            actions.extend(self.find_stale(files, age_days))
        priority = {"merge": 0, "flag_conflict": 1, "mark_stale": 2}
        actions.sort(key=lambda a: priority.get(a.action, 99))
        # Stale/conflict issues surface after duplicates for review order
        return actions

    @staticmethod
    def _merge_pair(text_a: str, text_b: str) -> str:
        """Merge two duplicate texts, keeping lines unique to the shorter one.

        The longer document is treated as primary; lines from the other that
        are not already present and longer than ten characters are appended
        under a "Merged from duplicate" heading.
        """
        primary = text_a if len(text_a) >= len(text_b) else text_b
        secondary = text_b if primary == text_a else text_a
        # Use the longer document as the base to minimise information loss
        pri_lines = set(primary.strip().split("\n"))
        unique = [line for line in secondary.strip().split("\n") if line not in pri_lines and len(line.strip()) > 10]
        if unique:
            primary += "\n\n## Merged from duplicate\n" + "\n".join(unique[:20])
        return primary

    def _has_opposing_claims(self, text_a: str, text_b: str) -> bool:
        """Return True if the two texts match any conflicting claim pattern."""
        for pos_pat, neg_pat in self.CONFLICT_PATTERNS:
            a_pos = bool(re.search(pos_pat, text_a, re.IGNORECASE))
            a_neg = bool(re.search(neg_pat, text_a, re.IGNORECASE))
            b_pos = bool(re.search(pos_pat, text_b, re.IGNORECASE))
            b_neg = bool(re.search(neg_pat, text_b, re.IGNORECASE))
            if (a_pos and b_neg) or (a_neg and b_pos):
                return True
        return False

    def _path_exists(self, rel_path: str) -> bool:
        """Check whether a memory-referenced path resolves from the CWD."""
        return os.path.exists(os.path.join(os.getcwd(), rel_path))

