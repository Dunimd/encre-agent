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

from encre.utils.task_tracking import track_task

__doc__ = """The evolution port: one seam, one lifecycle, one safety gate.

Before this module the turn engine called concrete learners directly and the
memory graph had no notion of a node the machine may not rewrite.  Now every
producer emits an :class:`~encre.contracts.evolution.EvolutionSignal` into
:class:`DefaultEvolutionPort`, which fans it out to strategies that own one
slice each.  The port adds only what was genuinely missing:

* **one lifecycle** -- every learned claim moves through
  ``observed -> candidate -> probation -> committed``;
* **a promise-keeping window** -- :class:`ProbationLedger` lets a claim act
  for a bounded number of comparable runs and rolls it back when the
  user-facing effort metrics regress;
* **a write gate** -- :class:`EvolutionWriteGate` snapshots the substrate
  before a reflection pass and restores it when the pass made things worse,
  and refuses to let machine policies rewrite protected (human-authored)
  nodes.

The port is deliberately synchronous: ``observe`` is called from the hot
path and must never block, while ``reflect`` runs while the user is idle.
"""


import asyncio
import contextlib
import hashlib
import time
from pathlib import Path
from typing import Any

from encre.contracts.evolution import (
    EvolutionReport,
    EvolutionSignal,
    EvolutionSignalKind,
    SleepBudget,
)
from encre.logging_config import get_logger
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key

logger = get_logger(__name__)

from encre.improve.evolution.port_gate import (  # noqa: F401  (re-exported API)
    _EFFORT_METRICS,
    _MAX_SNAPSHOTS,
    _MIN_WINDOW_SAMPLES,
    _PRIORITY_WEIGHTS,
    _QUALITY_METRICS,
    _REGRESSION_EPSILON,
    _SNAPSHOT_ID_RE,
    EvolutionWriteGate,
    ProbationLedger,
)

#: A tool sequence must be observed this many independent times before it may
#: crystallise into a skill.  One successful run is an anecdote, not a method;
#: learning it was how a single lucky trace became a confidently wrong habit.
_SKILL_CONFIRMATIONS = 2
#: Where the observation ledger for skill candidates lives (bounded JSON).
_SKILL_CANDIDATES_PATH = ("memory", "evolution", "skill_candidates.json")

__all__ = [
    "DefaultEvolutionPort",
    "EvolutionWriteGate",
    "FeedbackStrategy",
    "MemoryConsolidationStrategy",
    "ProbationLedger",
    "SkillCrystallisationStrategy",
    "StrategyBase",
    "ToolExperienceStrategy",
]


class StrategyBase:
    """No-op defaults for :class:`~encre.contracts.ports.EvolutionStrategy`.

    Each adapter overrides only the half it owns: a signal adapter leaves
    ``reflect`` empty, a consolidation adapter leaves ``observe`` / ``recall`` empty.
    """

    #: Registry key; ``DefaultEvolutionPort.register`` is idempotent by it.
    name = "base"

    def observe(self, signal: EvolutionSignal) -> None:
        """Apply one working-turn signal (default: ignore)."""

    def recall(self, query: str, *, limit: int = 5) -> list[str]:
        """Return query-relevant guidance (default: none)."""
        return []

    def reflect(self, budget: SleepBudget) -> EvolutionReport:
        """Consolidate under ``budget`` (default: nothing to do)."""
        return EvolutionReport()


class ToolExperienceStrategy(StrategyBase):
    """Tool experience: proven parameters and past mistakes.

    Owns the :class:`~encre.improve.evolution.learner.EncreEvolutionLearner`.
    Failures are recorded as errors; successes as reusable patterns; a
    success that carried an in-turn recovery also records the correction so
    the fix is remembered, not just the failure.
    """

    name = "tool_experience"

    def __init__(self, learner: Any) -> None:
        self._learner = learner

    def observe(self, signal: EvolutionSignal) -> None:
        learner = self._learner
        if learner is None or not signal.tool_name:
            return
        if signal.kind == EvolutionSignalKind.TOOL_ERROR:
            learner.record_error(
                tool_name=signal.tool_name,
                error_type=signal.error_type or "execution_error",
                context=signal.context or signal.outcome[:600],
                correction=signal.correction,
            )
            return
        if signal.kind == EvolutionSignalKind.TOOL_SUCCESS:
            learner.record_success(
                tool_name=signal.tool_name,
                intent=signal.intent[:300],
                params=dict(signal.params or {}),
                outcome=signal.outcome[:500],
                latency_ms=signal.latency_ms,
            )
            if signal.correction:
                learner.record_correction(
                    tool_name=signal.tool_name,
                    error_context=signal.context or signal.outcome[:600],
                    correction=signal.correction,
                )

    def recall(self, query: str, *, limit: int = 5) -> list[str]:
        if self._learner is None:
            return []
        text = self._learner.get_guidance("__any__", query)
        return [text] if text else []


class FeedbackStrategy(StrategyBase):
    """User feedback: corrections the user actually issued.

    Only :attr:`EvolutionSignalKind.CORRECTION` reaches this strategy.  A
    tool execution error is *not* a user correction and must never be
    recorded as one -- doing so injected raw error text into later prompts
    as if the user had said it.
    """

    name = "feedback"

    def __init__(self, feedback: Any) -> None:
        self._feedback = feedback

    def observe(self, signal: EvolutionSignal) -> None:
        if self._feedback is None or signal.kind != EvolutionSignalKind.CORRECTION:
            return
        if not signal.correction:
            return
        self._feedback.record_correction(
            tool_name=signal.tool_name or "__any__",
            error_type=signal.error_type or "user_correction",
            error_context=signal.context or signal.intent[:600],
            user_correction=signal.correction[:400],
        )

    def recall(self, query: str, *, limit: int = 5) -> list[str]:
        if self._feedback is None:
            return []
        text = self._feedback.get_relevant_feedback("__any__", query)
        return [text] if text else []


class SkillCrystallisationStrategy(StrategyBase):
    """Turn-end crystallisation: repeated tool sequences become skills.

    Reuses :class:`~encre.improve.learning.engine.LearningEngine` -- the same
    engine the loop used directly before this port existed.  The engine is
    resolved lazily because it is constructed by the agent surface, after the
    port, and the run is scheduled on the live loop so crystallization never
    delays the user's response.

    Gated on repetition: one *signature* (the ordered tool sequence) must be
    observed ``_SKILL_CONFIRMATIONS`` times before the engine analyses it.  A
    single successful run is an anecdote, not a method; crystallising it
    immediately is how one lucky trace became a reusable, confidently wrong
    procedure.  The observation ledger is small, persisted, and lives beside
    the rest of the evolution state so the gate survives restarts.
    """

    name = "skill_crystallisation"

    def __init__(self, engine_getter: Any, *, ledger_path: str | Path | None = None) -> None:
        self._get_engine = engine_getter
        self._started = False
        self._tasks: set[Any] = set()
        self._ledger_path = (
            Path(ledger_path) if ledger_path is not None
            else Path(storage_key(*_SKILL_CANDIDATES_PATH))
        )
        self._counts: dict[str, int] = self._load()

    def _load(self) -> dict[str, int]:
        """Read the persisted observation ledger (missing/corrupt -> empty)."""
        try:
            data = read_json(str(self._ledger_path), default=None)
        except Exception:
            logger.debug("ledger load failed", exc_info=True)
            return {}
        counts = data.get("counts") if isinstance(data, dict) else None
        if not isinstance(counts, dict):
            return {}
        return {
            str(key): int(value)
            for key, value in counts.items()
            if isinstance(value, int | float)
        }

    def _save(self) -> None:
        """Persist the observation ledger; failure is never fatal."""
        try:
            write_json(str(self._ledger_path), {"counts": self._counts})
        except Exception:
            logger.warning("ledger save failed", exc_info=True)

    @staticmethod
    def _signature(tools: list[str]) -> str:
        """Stable id of one ordered tool sequence."""
        joined = "|".join(str(tool) for tool in tools if str(tool))
        return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]

    def observe(self, signal: EvolutionSignal) -> None:
        if signal.kind != EvolutionSignalKind.TURN_END or not signal.tools:
            return
        signature = self._signature(list(signal.tools))
        seen = int(self._counts.get(signature, 0)) + 1
        if seen < _SKILL_CONFIRMATIONS:
            self._counts[signature] = seen
            if len(self._counts) > 200:
                self._counts = dict(
                    sorted(self._counts.items(), key=lambda pair: -pair[1])[:200]
                )
            self._save()
            return
        # Enough independent evidence: analyse once, then forget the signature
        # so a long-running session does not re-analyse the same pattern.
        self._counts.pop(signature, None)
        self._save()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._run(list(signal.tools), signal.intent))
        track_task(task, self._tasks)

    async def _run(self, tools: list[str], prompt: str) -> None:
        engine = self._get_engine()
        if engine is None:
            return
        if not self._started:
            with contextlib.suppress(Exception):
                await engine.start()
            self._started = True
        with contextlib.suppress(Exception):
            await engine.analyze_run(tools, prompt)


class MemoryConsolidationStrategy(StrategyBase):
    """The consolidation: decay, pruning, gray zone, distillation.

    Delegates to the existing
    :class:`~encre.memdir.consolidation.ConsolidationPass` so there is one
    consolidation implementation; the tool host it already owns remains the
    only way the pass may touch the filesystem.
    """

    name = "memory_consolidation"

    def __init__(self, consolidator: Any) -> None:
        self._consolidator = consolidator

    def reflect(self, budget: SleepBudget) -> EvolutionReport:
        report = EvolutionReport(strategies=[self.name])
        run_once = getattr(self._consolidator, "run_once", None)
        if not callable(run_once):
            report.notes.append("consolidator unavailable")
            return report
        summary = run_once()
        if not isinstance(summary, dict):
            summary = {}
        report.observed = int(summary.get("scanned", 0) or 0)
        report.candidates = len(summary.get("gray_zone") or []) + int(
            summary.get("distilled", 0) or 0
        )
        report.notes.append(
            "archived={0} pruned={1} distilled={2}".format(
                summary.get("archived", 0),
                summary.get("pruned", 0),
                summary.get("distilled", 0),
            )
        )
        return report


class DefaultEvolutionPort:
    """The one :class:`~encre.contracts.ports.EvolutionPort` implementation.

    Args:
        gate: Snapshot / restore / protect mechanism.
        ledger: Probation bookkeeping (defaults to the standard path).
        competence: Optional competence tracker supplying effort metrics.
        memory: Optional memory store supplying outcome evidence
            (confirmations vs contradictions).
    """

    def __init__(
        self,
        *,
        gate: EvolutionWriteGate | None = None,
        ledger: ProbationLedger | None = None,
        competence: Any = None,
        memory: Any = None,
    ) -> None:
        self._gate = gate or EvolutionWriteGate(None)
        self._ledger = ledger or ProbationLedger()
        self._competence = competence
        self._memory = memory
        self._strategies: list[Any] = []

    # -- registry ------------------------------------------------------
    def register(self, strategy: Any) -> None:
        """Add ``strategy`` unless a strategy with the same name exists."""
        name = str(getattr(strategy, "name", "") or "")
        if not name:
            raise ValueError("an evolution strategy must declare a name")
        if any(str(getattr(existing, "name", "")) == name for existing in self._strategies):
            return
        self._strategies.append(strategy)

    def strategies(self) -> list[Any]:
        """Every registered strategy, in registration order."""
        return list(self._strategies)

    # -- per-turn ------------------------------------------------------
    def observe(self, signal: EvolutionSignal) -> None:
        """Fan one working-turn signal out to every strategy.

        The port owns dispatch only.  Correction *accounting* stays with
        :class:`~encre.memdir.competence.CompetenceTracker`, which already
        subscribes to the backbone's ``user_correction`` signal; counting it
        here as well would double every correction and make the effort metric
        lie.
        """
        for strategy in self._strategies:
            try:
                strategy.observe(signal)
            except Exception:
                logger.warning(
                    "observe failed for %s",
                    getattr(strategy, "name", "?"),
                    exc_info=True,
                )

    def recall(self, query: str, *, limit: int = 5, profile: bool = False) -> list[str]:
        """Merge guidance from every strategy, de-duplicated and bounded.

        ``profile=True`` puts the user-profile summary at the front, so a caller
        asking "what do we know about this user" gets one answer instead of
        reaching into the memory subsystem separately.  The summary is optional:
        without a memory store that exposes it, the call degrades to plain
        strategy recall.
        """
        chunks: list[str] = []
        seen: set[str] = set()
        if profile:
            reader = getattr(self._memory, "profile_summary", None)
            if callable(reader):
                try:
                    summary = str(reader() or "").strip()
                except Exception:
                    summary = ""
                if summary:
                    seen.add(summary)
                    chunks.append(summary)
        for strategy in self._strategies:
            try:
                produced = strategy.recall(query, limit=limit)
            except Exception:
                logger.warning(
                    "recall failed for %s",
                    getattr(strategy, "name", "?"),
                    exc_info=True,
                )
                continue
            for chunk in produced or []:
                text = str(chunk or "").strip()
                if text and text not in seen:
                    seen.add(text)
                    chunks.append(text)
        return chunks[: max(1, limit)]

    # -- session digestion ---------------------------------------------
    def digest_session(self, session_id: str, *, depth: str = "shallow") -> dict[str, Any]:
        """Mirror past session history into memory and report what changed.

        The mirror is incremental and idempotent, so repeated calls only pay for
        sessions whose transcripts moved on.  ``depth="deep"`` forces a
        re-derivation of style and preference signals on top of the plain
        ingestion, which is what makes the agent's model of the user improve
        across sessions instead of resetting every time.

        Args:
            session_id: Session that must be readable; recorded in the result so
                a caller can correlate the digest with its own turn.
            depth: ``"shallow"`` (mirror only) or ``"deep"`` (mirror + signals).

        Returns:
            ``{"session_id", "depth", "ingested", "strategies"}``.
        """
        ingested = 0
        mirror = getattr(self._memory, "ingest_sessions", None)
        if callable(mirror):
            try:
                ingested = int(mirror(force=(depth == "deep")) or 0)
            except Exception:
                logger.warning("session digest failed", exc_info=True)
        return {
            "session_id": session_id,
            "depth": depth,
            "ingested": ingested,
            "strategies": [str(getattr(s, "name", "?")) for s in self._strategies],
        }

    def groom(self, *, manual: bool = False) -> dict[str, int]:
        """Queue a memory grooming pass and report the queue it produced.

        Grooming is the active half of self-evolution: instead of waiting for
        idle consolidation, the agent asks the memory store to deduplicate,
        merge and re-score what it already holds.  ``manual=True`` marks a
        user-initiated pass so the governor does not throttle it.

        Returns:
            ``{"queued", "applied"}``; both ``0`` when no memory store exposes
            grooming, which keeps the port safe in a degraded loop.
        """
        queued = 0
        scheduler = getattr(self._memory, "enqueue_groom", None)
        if callable(scheduler):
            try:
                queued = int(scheduler(manual=manual) or 0)
            except Exception:
                logger.warning("grooming failed", exc_info=True)
        return {"queued": queued, "applied": 0}

    # -- reflection ----------------------------------------------------
    def reflect(self, budget: SleepBudget | None = None) -> EvolutionReport:
        """Run one idle-time pass: snapshot, consolidate, review, undo."""
        plan = budget or SleepBudget()
        if not plan.enabled:
            return EvolutionReport(notes=["reflection disabled by budget"])
        report = EvolutionReport()
        report.snapshot_id = self.snapshot_state("pre-reflect")
        before = self._metrics()
        deadline = time.monotonic() + max(1.0, float(plan.max_seconds))
        for strategy in self._strategies:
            if time.monotonic() >= deadline:
                report.notes.append(
                    "budget exhausted before {0}".format(getattr(strategy, "name", "?"))
                )
                break
            name = str(getattr(strategy, "name", "?"))
            try:
                share = strategy.reflect(plan)
            except Exception:
                logger.warning(
                    "reflect failed for %s", name, exc_info=True
                )
                report.notes.append("reflect failed: {0}".format(name))
                continue
            if share is None:
                continue
            report.strategies.append(name)
            report.observed += int(getattr(share, "observed", 0) or 0)
            report.candidates += int(getattr(share, "candidates", 0) or 0)
            report.notes.extend(list(getattr(share, "notes", []) or []))
        after = self._metrics()
        report.metrics = after
        # Close any promise-keeping window whose evidence is now measurable:
        # improvement commits, regression rolls back, and three neutral passes
        # (the default window) roll back what never proved itself.
        self._settle_active(after)
        report.rolled_back = self._gate.review(report.snapshot_id, before, after)
        if report.candidates and not report.rolled_back:
            self._ledger.open(
                task_class="memory",
                target="consolidation:{0}".format(report.snapshot_id or "pass"),
                snapshot_id=report.snapshot_id,
                evidence={
                    "candidates": report.candidates,
                    "metrics": after,
                },
            )
        report.probation = self._ledger.active()
        return report

    # -- settlement ----------------------------------------------------
    def _settle_active(self, metrics: dict[str, float]) -> None:
        """Settle every open window against the metrics just measured."""
        for entry in self._ledger.active():
            baseline = dict((entry.get("evidence") or {}).get("metrics") or {})
            outcome = self._gate.compare(baseline, metrics) if baseline else "neutral"
            self.settle(str(entry.get("task_class", "")), outcome)

    def settle(self, task_class: str, outcome: str) -> None:
        """Settle probationary claims, restoring snapshots on rollback."""
        for entry in self._ledger.settle(task_class, outcome):
            if entry.get("state") != "rolled_back":
                continue
            snapshot_id = str(entry.get("snapshot_id", "") or "")
            if snapshot_id:
                self._gate.restore(snapshot_id)

    # -- safety --------------------------------------------------------
    def snapshot_state(self, label: str = "") -> str:
        """Capture the evolution substrate; return the snapshot id."""
        return self._gate.snapshot(label)

    def restore_state(self, snapshot_id: str) -> bool:
        """Restore a captured snapshot."""
        return self._gate.restore(snapshot_id)

    # -- diagnostics ---------------------------------------------------
    def curve(self, limit: int = 200) -> list[dict[str, Any]]:
        """The learning curve: cumulative effort per scored turn.

        Args:
            limit: Maximum trailing points to return.

        Returns:
            ``{ts, attempts, interventions, correction_rate, classes}`` points,
            oldest first; empty when the competence tracker is unavailable.
        """
        reader = getattr(self._competence, "curve", None)
        if not callable(reader):
            return []
        try:
            return list(reader(limit=limit) or [])
        except Exception:
            logger.debug("curve read failed", exc_info=True)
            return []

    def _metrics(self) -> dict[str, float]:
        """User-facing effort metrics plus outcome evidence.

        ``correction_rate`` says how much the user still has to correct;
        ``confirmation_rate`` says how often the memories the agent used
        actually survived the turn.  The second is the one that cannot be
        improved by simply saying less.
        """
        attempts = 0
        interventions = 0
        summary = getattr(self._competence, "summary", None)
        if callable(summary):
            try:
                data = summary() or {}
                attempts = int(data.get("attempts", 0) or 0)
                interventions = int(data.get("interventions", 0) or 0)
            except Exception:
                logger.debug("competence summary failed", exc_info=True)
        rate = (interventions / attempts) if attempts > 0 else 0.0
        evidence = self.evidence()
        restatement = evidence.get("restatement_rate")
        rework = evidence.get("rework_rounds")
        first_pass = evidence.get("first_pass_acceptance")
        return {
            "correction_rate": round(rate, 4),
            "rework_rounds": round(
                float(rework) if rework is not None else rate, 4
            ),
            "restatement_rate": round(
                float(restatement) if restatement is not None else 0.0, 4
            ),
            "first_pass_acceptance": round(
                float(first_pass)
                if first_pass is not None
                else max(0.0, 1.0 - rate),
                4,
            ),
            "confirmation_rate": round(
                float(evidence.get("confirmation_rate", 0.0) or 0.0), 4
            ),
            "confirmations": float(evidence.get("confirmations", 0) or 0),
            "contradictions": float(evidence.get("contradictions", 0) or 0),
            "attempts": float(attempts),
        }

    def evidence(self) -> dict[str, Any]:
        """Outcome evidence from the memory graph (empty when unavailable)."""
        reader = getattr(self._memory, "evidence", None)
        if not callable(reader):
            return {}
        try:
            return dict(reader() or {})
        except Exception:
            logger.debug("evidence read failed", exc_info=True)
            return {}

    def status(self) -> dict[str, Any]:
        """A tiny liveness record for diagnostics."""
        return {
            "strategies": [str(getattr(s, "name", "?")) for s in self._strategies],
            "probation": len(self._ledger.active()),
            "snapshot_root": str(self._gate.snapshot_root),
            "curve_points": len(self.curve(limit=10_000)),
            "metrics": self._metrics(),
            "evidence": self.evidence(),
        }
