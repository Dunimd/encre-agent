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

"""Nightly consolidation: the dream half of the memory graph.

Biological analogy, mechanically literal: while the user sleeps, the graph
does the deep housework the per-turn curator cannot afford to do in the
turn tail.  Where the curator is *incremental* (one session's candidates),
consolidation is *corpus-wide and slow*:

* **Decay sweep** -- the store's freshness recomputation and archival run on
  a schedule instead of piggybacking on turns, so a machine that sat idle
  for a week still forgets correctly.
* **Weak-link pruning** -- edge gates tighten over time; the nightly pass
  re-runs the curator's pruning over the whole link set.
* **Gray-zone report** -- nodes whose confidence sits in the undecided band
  (math could not settle them, the per-turn judge never saw a reason to
  re-open them) are collected into ``dream_report.json``.  This file is the
  hand-off point for model-assisted distillation: a follow-up model pass can
  re-arbitrate exactly these nodes and write its verdicts back through the
  regular supersede/feedback path.  The math decides *what is worth a second
  look*; the model may raise the ceiling on those -- never bypass the graph.
* **Statistics snapshot** -- corpus size, confidence histogram and skill
  candidates are appended to the report, so the evolution surface can draw
  growth over time.

The consolidator is clock-driven by the Firmiana governor (default 03:00 local,
configurable via ``evolution.json``'s ``autonomy_quiet_start``) and is fully
exception-isolated: a failing pass is logged and retried the next window,
never propagated.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from typing import Any

from encre.logging_config import get_logger
from encre.paths import get_data_dir
from encre.storage.io import (
    read_json,
    read_jsonl,
    write_json,
)
from encre.time_format import (
    local_day_key,
    local_hour,
    resolve_timezone,
    to_configured_datetime,
)

logger = get_logger(__name__)

__all__ = [
    "GRAY_ZONE_HI",
    "GRAY_ZONE_LO",
    "NightlyConsolidator",
    "evolution_snapshot",
    "evolution_tree",
    "load_evolution_config",
    "resolve_evolution_model",
    "save_evolution_config",
]

#: Gray-zone confidence band: below this a node is already considered
#: fading, above it already believed; the band in between is undecidable
#: by the per-turn math alone.
GRAY_ZONE_LO = 0.45
GRAY_ZONE_HI = 0.60


def _config_path() -> str:
    """Path of the shared evolution config file (ciphertext at rest)."""
    return str(get_data_dir() / "memory" / "evolution" / "evolution.json")


#: Defaults for the shared evolution config.  Autonomy, dream consolidation
#: and proactive reports share one switch, one quiet window and one budget;
#: ``autonomy_quiet_start`` is also the nightly dream floor.
_EVOLUTION_DEFAULTS: dict[str, Any] = {
    "env_app_scan": False,
    "env_file_scan": False,
    # Proactive autonomy governor (hot-read by evolution/proactive.py).
    "autonomy_enabled": True,
    "autonomy_daily_budget": 6,
    "autonomy_quiet_start": 0,
    "autonomy_quiet_end": 7,
    "autonomy_idle_after": 1800.0,
    "autonomy_max_turns": 8,
    "autonomy_tick": 600.0,
    # Explicit model override shared by memory arbitration, dream verdicts
    # and long-haul autonomous runs.
    "evolution_model": "",
    # Dream/autonomy tool gate: "off" | "readonly" | "write"; destructive
    # tools are always refused regardless of this mode.
    "autonomy_tool_mode": "off",
    "autonomy_tool_budget": 24,
    # Consolidation runs whenever the machine is idle and the interval has
    # elapsed, with the nightly floor at ``autonomy_quiet_start``.
    "dream_min_interval_hours": 6,
}


def load_evolution_config() -> dict[str, Any]:
    """Load the evolution config (missing keys -> defaults, corrupt -> all)."""
    try:
        data = read_json(_config_path())
        if isinstance(data, dict):
            known = {key: value for key, value in data.items() if key in _EVOLUTION_DEFAULTS}
            return {**_EVOLUTION_DEFAULTS, **known}
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return dict(_EVOLUTION_DEFAULTS)


def save_evolution_config(cfg: dict[str, Any]) -> None:
    """Persist the evolution config (failure logged only)."""
    try:
        write_json(_config_path(), cfg)
    except Exception:
        logger.warning("[memdir.consolidation] failed to persist config", exc_info=True)


def resolve_evolution_model(key: str = "evolution_model") -> str:
    """Resolve an explicit evolution model override (never the session model).

    Reads *key* from the shared evolution config.  When it is empty or
    missing, falls back to the first enabled model in the main configuration
    so memory arbitration and long-haul autonomy never silently inherit the
    active chat session's model.
    """
    cfg = load_evolution_config() or {}
    model = str(cfg.get(key) or "").strip()
    if model:
        return model
    try:
        from encre.config import EncreConfig

        models = EncreConfig.from_file().get_enabled_models()
        if models:
            first = models[0]
            return str(getattr(first, "model_id", "") or getattr(first, "name", "") or "")
    except Exception:
        logger.debug("[memdir.consolidation] default evolution model resolution failed", exc_info=True)
    return ""


class NightlyConsolidator:
    """Scheduled corpus-wide consolidation pass over the memory graph.

    Args:
        store: The memory graph store to consolidate.
        curator: Optional :class:`~encre.memdir.curator.MemoryCurator`; when
            present its corpus passes (pruning) are reused instead of
            duplicated -- one pruning implementation, never two.
        dream_hour: Local hour (0-23) the pass prefers to run at.
        enabled: Master switch; a disabled consolidator keeps its thread off.
        queue: Optional arbitration queue
            (:class:`~encre.memdir.arbitration.ArbitrationQueue`-shaped, with
            ``enqueue`` and the producer doors).  This is the *producer* half
            of the funnel: gray-zone nodes and distilled hypotheses enter
            here.
        executor: Optional arbitration executor
            (:class:`~encre.memdir.arbitration.ArbitrationExecutor`-shaped,
            with ``drain``).  This is the *consumption* half: when anything
            was enqueued this pass, the drain runs inside the dream window
            (bounded per pass).
        distiller: Optional :class:`~encre.improve.evolution.distiller.DreamDistiller`;
            when present its ``mine()`` runs after the gray-zone collection,
            so hypothesis mining shares the window and the funnel.  The dream
            report stays the audit record either way.
        reflection_hook: Optional callable that replaces the direct
            ``run_once`` invocation of a scheduled pass.  The owning engine
            passes the evolution port's ``reflect``, so the idle/night trigger
            gets the snapshot/review/rollback safety net; the hook itself calls
            ``run_once`` through the dream strategy, never a second pass.
    """

    def __init__(
        self,
        store: Any,
        *,
        curator: Any = None,
        dream_hour: int = 0,
        enabled: bool = True,
        queue: Any = None,
        executor: Any = None,
        distiller: Any = None,
        on_run: Any = None,
        idle_probe: Any = None,
        reflection_hook: Any = None,
    ) -> None:
        self._store = store
        self._curator = curator
        self._queue = queue
        self._executor = executor
        self._distiller = distiller
        self._dream_hour = max(0, min(23, int(dream_hour)))
        self._enabled = bool(enabled)
        # Idle probe: ``() -> bool`` answering "is the machine free right
        # now?" (no live user conversation).  Injected by the owning engine;
        # without one the consolidator falls back to the nightly hour only.
        self._idle_probe = idle_probe
        # Reflection hook: the owning engine's evolution-port ``reflect``
        # callable.  When present the scheduled pass goes through the port
        # (snapshot -> consolidate -> review -> rollback), so the idle/night
        # trigger and any on-demand pass share one implementation.  Without a
        # hook the pass runs :meth:`run_once` directly.
        self._reflection_hook = reflection_hook
        self._last_run_ts: float = 0.0
        # Optional completion callback (set by the owning engine): invoked
        # with the pass summary after every run.
        self._on_run = on_run
        self._last_run_date: str = ""

    # ------------------------------------------------------------------
    # Scheduling (clock-driven by the Firmiana governor -- no private thread)
    # ------------------------------------------------------------------

    def maybe_run(self) -> bool:
        """Run one pass when the dream window is due; return whether it ran.

        The single scheduling entry point, driven by the Firmiana governor's
        heartbeat (there is no private timer thread any more).  Two trigger
        paths share one gating:

        * **Nightly floor** -- once per local day at/after the shared
          ``autonomy_quiet_start`` hour (the original guarantee; a machine
          that never sits idle still gets its nightly housekeeping).
        * **Idle drive** -- whenever the injected ``idle_probe`` says the
          machine is free and at least ``dream_min_interval_hours`` have
          passed since the last pass.

        The shared evolution config is hot-read every call, so a change
        saved from the desktop's self-evolution panel takes effect without
        a restart.  The single ``autonomy_enabled`` switch governs both
        autonomous runs and dream consolidation.
        """
        try:
            cfg = load_evolution_config()
            try:
                quiet_start = int(cfg.get("autonomy_quiet_start", self._dream_hour))
                self._dream_hour = max(0, min(23, quiet_start))
            except (TypeError, ValueError):
                pass
            self._enabled = bool(cfg.get("autonomy_enabled", self._enabled))
            if not self._enabled:
                return False
            today = local_day_key()
            hour = local_hour()
            nightly_due = self._last_run_date != today and hour >= self._dream_hour
            idle_due = False
            if callable(self._idle_probe):
                try:
                    min_interval = float(cfg.get("dream_min_interval_hours", 6) or 6)
                except (TypeError, ValueError):
                    min_interval = 6.0
                min_interval = max(0.5, min_interval) * 3600.0
                try:
                    machine_idle = bool(self._idle_probe())
                except Exception:
                    logger.debug("[memdir.consolidation] idle probe failed", exc_info=True)
                    machine_idle = False
                idle_due = machine_idle and (time.time() - self._last_run_ts) >= min_interval
            if not (nightly_due or idle_due):
                return False
            self._last_run_date = today
            self._last_run_ts = time.time()
            self._run_pass()
            return True
        except Exception:
            logger.warning("[memdir.consolidation] dream tick failed", exc_info=True)
            return False

    def _run_pass(self) -> None:
        """Run one pass, through the owner's reflection hook when present.

        The hook is the evolution port's ``reflect``: it snapshots the
        substrate before the pass, reviews the effort metrics afterwards and
        rolls back a regression.  A failing hook degrades to the raw pass so
        the nightly guarantee survives a broken port.
        """
        hook = self._reflection_hook
        if callable(hook):
            try:
                hook()
                return
            except Exception:
                logger.warning(
                    "[memdir.consolidation] reflection hook failed; running the raw pass",
                    exc_info=True,
                )
        self.run_once()

    # ------------------------------------------------------------------
    # The pass
    # ------------------------------------------------------------------

    def run_once(self) -> dict[str, Any]:
        """Run one full consolidation pass and write the dream report.

        Returns:
            A summary dict with the pass counts (also logged).
        """
        summary: dict[str, Any] = {"ts": time.time(), "archived": 0, "pruned": 0, "gray_zone": []}
        # 1) Decay sweep: recompute freshness corpus-wide only.  Fading is a
        #    model action through memory_fade; background math must not hide
        #    valuable memory automatically.
        try:
            sweep = getattr(self._store, "apply_decay", None)
            if callable(sweep):
                result = sweep(archive=False)
                if isinstance(result, dict):
                    archived = result.get("archived", 0)
                    summary["archived"] = (
                        len(archived) if isinstance(archived, list | tuple) else int(archived or 0)
                    )
                    # Fade candidates are measurements for Firmiana's review,
                    # not actions: the dream never hides a long-term memory.
                    summary["fade_candidate_count"] = int(
                        result.get("fade_candidate_count", 0) or 0
                    )
                    summary["fade_candidates"] = list(result.get("fade_candidates", []) or [])
        except Exception:
            logger.warning("[memdir.consolidation] decay sweep failed", exc_info=True)
        # 2) Corpus-wide weak-link pruning through the curator's own pass --
        #    never a second pruning implementation.
        try:
            prune = getattr(self._curator, "_prune_weak_links", None)
            if callable(prune):
                summary["pruned"] = int(prune() or 0)
        except Exception:
            logger.warning("[memdir.consolidation] pruning failed", exc_info=True)
        # 3) Gray-zone collection is report-only: math surfaces candidates as
        #    audit hints; memory changes stay model-driven through memory_*
        #    tools, never an automatic background queue/drain.
        try:
            gray: list[dict[str, Any]] = []
            for entry in self._store.long_term():
                conf = float(getattr(entry, "confidence", 0.0) or 0.0)
                if GRAY_ZONE_LO <= conf < GRAY_ZONE_HI:
                    gray.append(
                        {
                            "id": getattr(entry, "id", ""),
                            "type": str(getattr(getattr(entry, "type", None), "value", "") or ""),
                            "confidence": round(conf, 4),
                            "access_count": int(
                                getattr(getattr(entry, "decay", None), "access_count", 0) or 0
                            ),
                            "content": str(getattr(entry, "content", "") or "")[:160],
                        }
                    )
            gray.sort(key=lambda g: g["confidence"])
            summary["gray_zone"] = gray[:50]
        except Exception:
            logger.warning("[memdir.consolidation] gray-zone scan failed", exc_info=True)
        # 4) Write the report -- the dream the morning surface can read.
        try:
            out = self._store.long_term()
            confs = [float(getattr(e, "confidence", 0.0) or 0.0) for e in out]
            summary["corpus"] = {
                "long_term": len(out),
                "buffer": len(self._store.buffer()),
                "mean_confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
            }
            write_json(
                str(get_data_dir() / "memory" / "evolution" / "dream_report.json"),
                summary,
            )
        except Exception:
            logger.warning("[memdir.consolidation] failed to write report", exc_info=True)
        logger.info(
            "[memdir.consolidation] dream pass done: archived={0} pruned={1} gray={2}",
            summary["archived"],
            summary["pruned"],
            len(summary["gray_zone"]),
        )
        # Surface callback (engine-owned): lets the desktop mirror announce
        # the dream's completion live, so the evolution surface shows the
        # dream actually ran instead of silently working overnight.
        on_run = getattr(self, "_on_run", None)
        if callable(on_run):
            try:
                on_run(summary)
            except Exception:
                logger.warning("[memdir.consolidation] on_run callback failed", exc_info=True)
        return summary

# ----------------------------------------------------------------------
# Evolution surface data export (read-only, for the settings UI)
# ----------------------------------------------------------------------

#: Confidence histogram bands the growth surface renders.
_CONF_BANDS: tuple[tuple[str, float, float], ...] = (
    ("fading", 0.0, 0.45),
    ("gray", 0.45, 0.60),
    ("established", 0.60, 0.80),
    ("solid", 0.80, 1.01),
)


def _read_state(name: str) -> dict[str, Any]:
    """Read one evolution state file (missing/corrupt -> empty dict)."""
    try:
        data = read_json(str(get_data_dir() / "memory" / "evolution" / name))
        if isinstance(data, dict):
            return data
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return {}


#: Window the belief-flow projection covers (local calendar days).
_BELIEF_FLOW_DAYS = 14


def _local_midnight(ts: float) -> float:
    """Configured-timezone midnight of the calendar day containing ``ts``."""
    zone = resolve_timezone()
    dt = to_configured_datetime(ts, zone)
    midnight = datetime(dt.year, dt.month, dt.day, tzinfo=zone)
    return midnight.timestamp()


def _belief_flow(entries: Any, days: int = _BELIEF_FLOW_DAYS) -> dict[str, Any]:
    """Project the recent belief flow: what moved belief, what was recalled.

    Only two real signals are used, nothing inferred:

    * **Belief change** -- every ``confidence_history`` record carries an
      ``at`` timestamp and a signed ``delta``.  Positive deltas are beliefs
      the corpus confirmed, negative deltas are beliefs it corrected; these
      records are the only place a confidence actually moves, so they *are*
      the growth signal.
    * **Recall** -- ``decay.last_access``.  The graph keeps the latest
      retrieval stamp per node rather than a per-day recall log, so a recall
      is bucketed on the day it last happened.

    Args:
        entries: The long-term corpus (any iterable of memory entries).
        days: How many trailing local calendar days to bucket.

    Returns:
        ``{"days", "buckets": [{date, strengthened, weakened, recalled}],
        "strengthened", "weakened", "recalled", "outcomes",
        "confirmation_rate"}``.  The top-level counters are the window
        totals, so the chart and the summary always agree.
    """
    zone = resolve_timezone()
    today = to_configured_datetime(time.time(), zone).date()
    buckets: list[dict[str, Any]] = []
    by_date: dict[str, dict[str, Any]] = {}
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        stamp = day.isoformat()
        bucket: dict[str, Any] = {
            "date": stamp,
            "strengthened": 0,
            "weakened": 0,
            "recalled": 0,
        }
        buckets.append(bucket)
        by_date[stamp] = bucket
    window_start = datetime.combine(
        today - timedelta(days=days - 1), datetime.min.time(), tzinfo=zone
    ).timestamp()

    if entries:
        for entry in entries:
            meta = getattr(entry, "metadata", {}) or {}
            history = meta.get("confidence_history")
            if isinstance(history, list):
                for record in history:
                    if not isinstance(record, dict):
                        continue
                    try:
                        at = float(record.get("at") or 0.0)
                        delta = float(record.get("delta") or 0.0)
                    except (TypeError, ValueError):
                        continue
                    if at < window_start or delta == 0.0:
                        continue
                    bucket = by_date.get(local_day_key(at, zone))
                    if bucket is None:
                        continue
                    bucket["strengthened" if delta > 0 else "weakened"] += 1
            try:
                last_access = float(
                    getattr(getattr(entry, "decay", None), "last_access", 0.0) or 0.0
                )
            except (TypeError, ValueError):
                last_access = 0.0
            if last_access >= window_start:
                bucket = by_date.get(local_day_key(last_access, zone))
                if bucket is not None:
                    bucket["recalled"] += 1

    strengthened = sum(bucket["strengthened"] for bucket in buckets)
    weakened = sum(bucket["weakened"] for bucket in buckets)
    recalled = sum(bucket["recalled"] for bucket in buckets)
    outcomes = strengthened + weakened
    return {
        "days": days,
        "buckets": buckets,
        "strengthened": strengthened,
        "weakened": weakened,
        "recalled": recalled,
        "outcomes": outcomes,
        "confirmation_rate": round(strengthened / outcomes, 4) if outcomes else 0.0,
    }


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
        ``dream`` -- the latest nightly consolidation report.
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
                str(get_data_dir() / "memory" / "evolution" / "eval_curve.jsonl")
            )
            if isinstance(point, dict)
        ][-100:]
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
        snapshot["learning_eval"] = []

    # Style statistics and the environment profile.
    snapshot["style"] = _read_state("style.json")
    snapshot["environment"] = _read_state("environment.json")

    # The latest dream report (nightly audit copy).
    dream = _read_state("dream_report.json")
    snapshot["dream"] = dream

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
                str(get_data_dir() / "memory" / "evolution" / "arbitration.jsonl")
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
                "[memdir.consolidation] graph projection failed",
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
                "[memdir.consolidation] belief flow projection failed",
                exc_info=True,
            )

    if persist:
        try:
            write_json(
                str(get_data_dir() / "memory" / "evolution" / "snapshot.json"),
                snapshot,
            )
        except Exception:
            logger.warning(
                "[memdir.consolidation] failed to persist snapshot",
                exc_info=True,
            )
    return snapshot


#: Cap on the evolution tree payload: only the most recent entries are
#: shipped, so a decade-old corpus can never bloat the settings surface.
_EVOLUTION_TREE_MAX_NODES = 200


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
            from encre.improve.evolution.engine import get_shared_evolution_engine

            store = get_shared_evolution_engine().memory_layers
        entries = list(store.long_term())
    except Exception:
        logger.warning(
            "[memdir.consolidation] evolution tree load failed",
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
        # machine/user-driven source (autonomy runs, dream consolidation,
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
