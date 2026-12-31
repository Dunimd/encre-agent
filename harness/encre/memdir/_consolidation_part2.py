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


import re
import time
from typing import Any
from encre.storage.io import read_jsonl, write_json
from encre.storage.keys import storage_key

from ._consolidation_common import (
    _CONF_BANDS as _CONF_BANDS,
    _EVOLUTION_TREE_MAX_NODES as _EVOLUTION_TREE_MAX_NODES,
    logger as logger,
)
from ._consolidation_part1 import _belief_flow as _belief_flow, _read_state as _read_state


def evolution_snapshot(
    store: Any = None,
    *,
    queue: Any = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Collect the evolution graph's data for a growth surface.

    Pure read-side aggregation over the evolution state directory and (when
    provided) the memory graph store and the arbitration funnel.  This is
    the single data endpoint the settings UI renders from -- it reads the
    same files the satellites persist and the graph's public accessors; it
    never writes the graph.  Every section degrades independently: a missing
    satellite leaves its section empty instead of failing the snapshot.

    Sections:
        ``competence`` -- per-task-class growth curves (EWMA score, autonomy
        rung, turn counts) plus the cumulative effort ``curve`` from
        ``competence.json``.
        ``learning_eval`` -- the fixed-suite learning curve from
        ``eval_curve.jsonl`` (``EvalRunner.run_curve``).
        ``style`` / ``environment`` -- the session-style statistics and the
        environment profile the observers persist.
        ``consolidation`` -- the latest periodic consolidation report.
        ``arbitration`` -- funnel statistics (pending/budget, or a ledger
        tally when the queue object is not supplied).
        ``graph`` -- corpus shape: visibility counts, confidence histogram,
        lesson->skill candidacy chain, supersede lineage size, the
        feedback-audit count (confidence-history records corpus-wide) and the
        outcome evidence counters (confirmations vs contradictions vs plain
        retrievals) that decide whether a belief may stand.
        ``belief_flow`` -- the last :data:`_BELIEF_FLOW_DAYS` local calendar
        days of real belief movement (confidence-history deltas) plus recalls
        (``decay.last_access``), which is what the growth card plots.  Absent
        when no store is supplied.

    Args:
        store: Optional memory graph store (``long_term`` / ``buffer``).
        queue: Optional arbitration queue (``stats``).
        persist: When ``True``, also write the snapshot to
            ``<data>/memory/evolution/snapshot.json`` (failure logged only).

    Returns:
        A JSON-serialisable snapshot dict.
    """
    snapshot: dict[str, Any] = {"ts": time.time()}

    # Competence curves (the "first-time guided, a-month-later autonomous"
    # growth data per task class).
    competence_state = _read_state("competence.json")
    classes = competence_state.get("classes")
    history = competence_state.get("history")
    snapshot["competence"] = {
        "classes": classes if isinstance(classes, list) else [],
        # One cumulative effort point per scored turn: the user-facing
        # learning curve (falling correction_rate = getting easier to work
        # with).  Bounded here so the payload stays renderable.
        "curve": (
            [point for point in history[-200:] if isinstance(point, dict)]
            if isinstance(history, list)
            else []
        ),
    }

    # Fixed-suite learning curve (optional): one point per evaluation round,
    # written by ``EvalRunner.run_curve``.  Independent of real usage, so the
    # surface can show both signals side by side.
    try:
        snapshot["learning_eval"] = [
            point
            for point in read_jsonl(
                storage_key("memory", "evolution", "eval_curve.jsonl")
            )
            if isinstance(point, dict)
        ][-100:]
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        snapshot["learning_eval"] = []

    # Style statistics and the environment profile.
    snapshot["style"] = _read_state("style.json")
    snapshot["environment"] = _read_state("environment.json")

    # The latest consolidation report (periodic audit copy).
    consolidation = _read_state("consolidation_report.json")
    snapshot["consolidation"] = consolidation

    # Funnel statistics: prefer the live queue's counters; without one,
    # tally the ledger by hand so the surface still shows the truth.
    if queue is not None and hasattr(queue, "stats"):
        try:
            snapshot["arbitration"] = queue.stats()
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
    if "arbitration" not in snapshot:
        tally: dict[str, int] = {}
        try:
            for record in read_jsonl(
                storage_key("memory", "evolution", "arbitration.jsonl")
            ):
                if isinstance(record, dict):
                    key = str(record.get("status", "pending"))
                    tally[key] = tally.get(key, 0) + 1
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        snapshot["arbitration"] = {"tally": tally}

    # Graph shape (only when the store is available).
    graph: dict[str, Any] = {}
    long_term: list[Any] = []
    if store is not None:
        try:
            long_term = store.long_term()
            buffer = store.buffer()
            confs = [float(getattr(e, "confidence", 0.0) or 0.0) for e in long_term]
            histogram = {
                name: sum(1 for c in confs if lo <= c < hi) for name, lo, hi in _CONF_BANDS
            }
            skill_chain = [
                {
                    "id": getattr(e, "id", ""),
                    "content": str(getattr(e, "content", "") or "")[:120],
                    "confidence": round(
                        float(getattr(e, "confidence", 0.0) or 0.0),
                        4,
                    ),
                    "access_count": int(getattr(getattr(e, "decay", None), "access_count", 0) or 0),
                }
                for e in long_term
                if getattr(e, "metadata", {}).get("skill_candidate")
            ]
            superseded = sum(1 for e in long_term if getattr(e, "superseded_by", ""))
            feedback_records = 0
            for entry in long_term:
                hist = getattr(entry, "metadata", {}).get("confidence_history", [])
                if isinstance(hist, list):
                    feedback_records += len(hist)
            graph = {
                "long_term": len(long_term),
                "buffer": len(buffer),
                "mean_confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
                "confidence_histogram": histogram,
                "skill_candidates": skill_chain,
                "superseded_count": superseded,
                "feedback_audit_records": feedback_records,
                # Outcome evidence: the only counters that can move belief.
                # A high retrieval count against a low confirmation rate is the
                # noise-to-belief leak made visible.
                "confirmations": sum(
                    int(getattr(getattr(e, "decay", None), "user_confirmations", 0) or 0)
                    for e in long_term
                ),
                "autonomy_confirmations": sum(
                    int(getattr(getattr(e, "decay", None), "autonomy_confirmations", 0) or 0)
                    for e in long_term
                ),
                "contradictions": sum(
                    int(getattr(getattr(e, "decay", None), "contradictions", 0) or 0)
                    for e in long_term
                ),
                "retrieval_hits": sum(
                    int(getattr(getattr(e, "decay", None), "retrieval_hits", 0) or 0)
                    for e in long_term
                ),
                "confirmed_entries": sum(
                    1
                    for e in long_term
                    if int(getattr(getattr(e, "decay", None), "user_confirmations", 0) or 0) > 0
                ),
                "contradicted_entries": sum(
                    1
                    for e in long_term
                    if int(getattr(getattr(e, "decay", None), "contradictions", 0) or 0) > 0
                ),
            }
        except Exception:
            logger.warning(
                "graph projection failed",
                exc_info=True,
            )
    snapshot["graph"] = graph

    # Belief flow: the day-by-day record the growth card plots.  Independent
    # of ``graph`` (corpus-lifetime totals) because the question is different
    # -- "what moved belief recently" versus "how big is the corpus".
    if store is not None:
        try:
            snapshot["belief_flow"] = _belief_flow(long_term)
        except Exception:
            logger.warning(
                "belief flow projection failed",
                exc_info=True,
            )

    if persist:
        try:
            write_json(
                storage_key("memory", "evolution", "snapshot.json"),
                snapshot,
            )
        except Exception:
            logger.warning(
                "failed to persist snapshot",
                exc_info=True,
            )
    return snapshot


def evolution_tree(store: Any = None) -> dict[str, Any]:
    """Collect the memory corpus's evolution graph for the settings surface.

    The graph answers one question: *how did what the agent knows come to be
    what it is now*.  A node is every memory that actually evolved -- it was
    replaced by a successor (the ``superseded_by`` tombstone chain),
    revised in place (``version`` > 1), had its confidence moved by
    outcomes/arbitration (``confidence_history``), or absorbed
    re-observations (``merged_from``).  Un-evolved memories are not
    evolution and are left out.

    Topology is a real DAG, not a tree: every tombstoned predecessor
    contributes one ``supersede`` edge into its successor, so a belief that
    resolved *several* contradicting predecessors renders as a genuine
    merge (multiple edges converging on one node).  The renderer draws the
    convergence; nothing here collapses the DAG into a tree.

    Read-only: the graph is never touched.  A missing store is constructed
    defensively (same as the settings relationship view); any failure
    degrades to an empty node list instead of an error.

    Args:
        store: Optional memory graph store (``long_term`` accessor).  When
            ``None`` a fresh :class:`~encre.memdir.layers.MemoryLayerStore`
            is loaded.

    Returns:
        ``{"ts": ..., "nodes": [{id, title, preview, type, confidence,
        importance, version, created_at, superseded, merged, origin, ...,
        history}], "edges": [{from, to, kind}]}`` -- ``kind`` is currently
        ``"supersede"``; edges whose endpoints fell outside the node cap are
        dropped.
    """
    out: dict[str, Any] = {"ts": time.time(), "nodes": [], "edges": []}
    try:
        if store is None:
            from encre.contracts.evolution_lookup import get_shared_evolution_engine

            store = get_shared_evolution_engine().memory_layers
        entries = list(store.long_term())
    except Exception:
        logger.warning(
            "evolution tree load failed",
            exc_info=True,
        )
        return out

    # Node labels must be human phrases, never raw record dumps: memory
    # content is often a YAML-ish record (--- name: ... description: ...
    # --- body), and rendering it verbatim produced "name: ..." stumps all
    # over the graph.  _readable() projects a record into (title, preview):
    # title = md source name > record name > description > first body line,
    # preview = description > body; markdown decorations stripped.
    _NAME_RE = re.compile(r"name\s*:\s*[\"']?(.+?)[\"']?\s*$")
    _DESC_RE = re.compile(r"description\s*:\s*[\"']?(.+?)[\"']?\s*$")

    def _readable(entry: Any) -> tuple[str, str]:
        meta = getattr(entry, "metadata", {}) or {}
        source = str(getattr(entry, "source", "") or "")
        content = str(getattr(entry, "content", "") or "").strip()
        title = str(meta.get("description", "") or "")
        if not title and source.startswith("md:"):
            title = source[3:].removesuffix(".md")
        body = content
        if content.startswith("---"):
            closing = content.find("\n---", 3)
            head = content[3:closing] if closing != -1 else content[3:]
            body = content[closing + 4 :].strip() if closing != -1 else ""
            for line in head.splitlines():
                stripped = line.strip()
                m = _NAME_RE.match(stripped)
                if m and not title:
                    title = m.group(1).strip()
                m2 = _DESC_RE.match(stripped)
                if m2 and not body:
                    body = m2.group(1).strip()
        first = ""
        for line in body.splitlines():
            stripped = line.strip().lstrip("#-*> ").strip()
            if stripped:
                first = stripped
                break
        if not title:
            title = first
        preview = first or title
        return (title.strip()[:48] or str(getattr(entry, "id", ""))[:8], preview[:160])

    # predecessor[succ] = every tombstoned entry the successor grew out of.
    # A successor with 2+ predecessors is a real merge: contradicting beliefs
    # resolved into one surviving statement.  Nothing is collapsed here --
    # the renderer draws the convergence.
    predecessor: dict[str, list[str]] = {}
    for entry in entries:
        succ = str(getattr(entry, "superseded_by", "") or "")
        if succ:
            predecessor.setdefault(succ, []).append(str(entry.id))

    nodes: list[dict[str, Any]] = []
    for entry in entries:
        meta = getattr(entry, "metadata", {}) or {}
        version = int(getattr(entry, "version", 1) or 1)
        superseded = bool(getattr(entry, "superseded_by", ""))
        raw_history = meta.get("confidence_history")
        history = (
            [h for h in raw_history if isinstance(h, dict)] if isinstance(raw_history, list) else []
        )
        # The evolution surface shows EVOLUTION, not the corpus: entities
        # are index nodes (the memory graph's job), and a memory that was
        # never touched is not evolution.  What qualifies: supersede
        # lineage, in-place revisions, confidence moves -- and every
        # machine/user-driven source (autonomy runs, consolidation consolidation,
        # explicit user guidance), which is evolution even at version 1.
        origin = str(meta.get("origin", "") or "")
        if str(getattr(entry, "type", "") or "") == "entity":
            continue
        if not (superseded or version > 1 or history or origin):
            continue
        eid = str(getattr(entry, "id", "") or "")
        node_title, node_preview = _readable(entry)
        access = getattr(entry, "decay", None)
        raw_merged = meta.get("merged_from")
        merged_from = (
            [str(m) for m in raw_merged if str(m).strip()] if isinstance(raw_merged, list) else []
        )
        nodes.append(
            {
                "id": eid,
                "parent": (predecessor.get(eid) or [""])[0],
                "title": node_title,
                "preview": node_preview,
                "type": str(getattr(entry, "type", "") or ""),
                "confidence": round(float(getattr(entry, "confidence", 0.0) or 0.0), 4),
                "importance": round(float(getattr(entry, "importance", 0.0) or 0.0), 4),
                "version": version,
                "created_at": float(getattr(entry, "created_at", 0.0) or 0.0),
                "superseded": superseded,
                # Provenance + trace fields for the evolution drawer: the node's
                # origin run (machine-initiated autonomy sessions carry
                # ``origin=autonomy``), the judge signals that admitted it, and
                # the reference counters that show it being used.
                "origin": origin,
                "origin_run": str(meta.get("origin_run", "") or ""),
                "origin_plan": str(meta.get("origin_plan", "") or ""),
                "session_id": str(meta.get("session_id", "") or ""),
                "reasons": [str(r) for r in (meta.get("reasons") or []) if str(r).strip()][:6],
                "access_count": int(getattr(access, "access_count", 0) or 0),
                # Evidence split: confirmed uses are the ones that count, plain
                # retrievals are shown next to them so the drawer can expose a
                # node that is recalled far more often than it is ever confirmed.
                "confirmations": int(getattr(access, "confirmations", 0) or 0),
                "contradictions": int(getattr(access, "contradictions", 0) or 0),
                "retrieval_hits": int(getattr(access, "retrieval_hits", 0) or 0),
                "observations": int(getattr(access, "observations", 0) or 0),
                "last_access": float(getattr(access, "last_access", 0.0) or 0.0),
                # Re-observations this node absorbed (dedupe merges) -- the
                # drawer surfaces this as real merge activity.
                "merged": len(merged_from),
                "history": [
                    {
                        "confidence": round(float(h.get("confidence", 0.0) or 0.0), 4),
                        "reason": str(h.get("reason", "") or "")[:80],
                    }
                    for h in history[-4:]
                ],
            }
        )

    # Newest first, capped; the frontend rebuilds the topology from edges.
    nodes.sort(key=lambda n: n["created_at"], reverse=True)
    out["nodes"] = nodes[:_EVOLUTION_TREE_MAX_NODES]
    # Edges make the corpus READ as one connected fabric (like the memory
    # graph): supersede lineage (every tombstoned predecessor -> its
    # successor) plus the store's own typed links (mentions / co_occurs /
    # contradicts / ...) between the surfaced nodes.  Both endpoints must
    # have survived the node cap; deduped and capped.
    kept = {str(n["id"]) for n in out["nodes"]}
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def _edge(src: str, dst: str, kind: str) -> None:
        key = (src, dst, kind)
        if src == dst or src not in kept or dst not in kept or key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({"from": src, "to": dst, "kind": kind})

    for succ, preds in predecessor.items():
        for pred in preds:
            _edge(str(pred), str(succ), "supersede")
    for entry in entries:
        eid = str(getattr(entry, "id", "") or "")
        if eid not in kept:
            continue
        for link in getattr(entry, "links", None) or []:
            target = str(getattr(link, "target_id", "") or "")
            relation = str(getattr(link, "relation", "") or "")
            if target and relation:
                _edge(eid, target, relation)
    out["edges"] = edges[: _EVOLUTION_TREE_MAX_NODES * 4]
    return out
