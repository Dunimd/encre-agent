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

__doc__ = """Task competence: the growth curve that turns guidance into autonomy.

Core principle (project-wide, non-negotiable): **math guards the floor, the
model raises the ceiling, the core arbitrates.**  This module is pure math:
no LLM, no network, no lexicons.  Its single job is to answer, per *task
class*, the question the user actually cares about -- "the first time I asked
you to do A I had to guide you; will the next time be autonomous?"

Mechanics:

* **Task fingerprinting** -- a turn is summarised by the set of tools it ran
  plus coarse shape counters (tool-call count bucket).  Two fingerprints whose
  Jaccard similarity reaches :data:`CLASS_MATCH_JACCARD` belong to the same
  task class; classes are never pre-declared, they emerge from the work.
* **Single-turn score** -- ``X = 1 - 0.2 * tool_errors - 0.5 * corrections
  - 0.15 * surprises`` clamped to [0, 1].  Corrections and surprises arrive
  through the backbone as judge signals, so the tracker listens to the same
  events the curator does instead of duplicating detection logic.
* **Competence EWMA** -- ``C = alpha * X + (1 - alpha) * C_prev`` per class.
  Exponential smoothing means old failures fade and recent behaviour dominates,
  which is exactly what "getting familiar" looks like as a number.
* **Autonomy ladder** -- the tier is a pure function of C (guided / semi /
  autonomous), with a mathematical demotion guard: two consecutive X values
  below :data:`DEMOTION_X` cut C by :data:`DEMOTION_CUT`, so the agent stops
  coasting when the environment changed under it.

The tier is exposed to the prompt as a compact directive block; it is advice
to the reasoning loop, never a hard gate -- the core permission engine keeps
owning real authorization.

State is persisted through the storage seam ``encre.storage.io`` (ciphertext at rest) under
``<data>/memory/evolution/competence.json``.
"""


import threading
import time
import uuid
from collections import deque
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key

logger = get_logger(__name__)

__all__ = [
    "CLASS_MATCH_JACCARD",
    "COMPETENCE_EWMA_ALPHA",
    "DEMOTION_CUT",
    "DEMOTION_X",
    "TIER_AUTONOMOUS",
    "TIER_GUIDED",
    "TIER_SEMI",
    "CompetenceTracker",
]

#: Jaccard similarity at which two turn fingerprints count as the same task
#: class.  Identical workflows score ~0.8+; unrelated tool sets share almost
#: nothing (<0.2).  Pure set arithmetic, no lexicons.
CLASS_MATCH_JACCARD = 0.6

#: EWMA weight of the most recent single-turn score.
COMPETENCE_EWMA_ALPHA = 0.3

#: Two consecutive single-turn scores below this demote the class.
DEMOTION_X = 0.3

#: Confidence cut applied when the demotion guard fires.
DEMOTION_CUT = 0.10

#: Autonomy tiers (exposed verbatim in the prompt directive).
TIER_GUIDED = "guided"
TIER_SEMI = "semi"
TIER_AUTONOMOUS = "autonomous"

#: Bus event kinds consumed by the tracker.
_CANDIDATE_EVENT = "memory_candidate"
_TURN_END_EVENT = "phase:turn_end"

#: Metadata signal names produced by the significance judge (same strings the
#: curator matches on, so detection is never duplicated).
_SIGNAL_CORRECTION = "user_correction"
_SIGNAL_SURPRISE = "error_or_surprise"

#: Trailing learning-curve points kept in the persisted state.
_CURVE_MAX_POINTS = 500


def _load_state() -> dict[str, Any]:
    """Load the persisted competence state (defensive: corrupt -> fresh)."""
    try:
        data = read_json(storage_key("memory", "evolution", "competence.json"))
        if isinstance(data, dict):
            return data
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return {"classes": []}


class CompetenceTracker:
    """Per-task-class competence curve with a mathematical autonomy ladder.

    The tracker is fully offline and exception-isolated: it never raises into
    the loop, and a corrupt or missing state file degrades to a fresh tracker.

    Args:
        state_path: Optional explicit state file path (defaults to
            ``<data>/memory/evolution/competence.json``).
    """

    def __init__(self, state_path: str | None = None) -> None:
        self._path = state_path or storage_key(
            "memory", "evolution", "competence.json"
        )
        self._lock = threading.RLock()
        self._state = _load_state()
        self._classes: list[dict[str, Any]] = self._state.setdefault("classes", [])
        #: session_id -> turn buffer: tool names seen, error count, and the
        #: judge signals observed since the previous turn end.
        self._open: dict[str, dict[str, Any]] = {}
        self._attached: set[int] = set()

    # ------------------------------------------------------------------
    # Bus integration
    # ------------------------------------------------------------------

    def attach(self, bus: Any) -> None:
        """Observe the backbone for judge signals and turn ends.

        Subscribes the two kinds this tracker actually handles
        (``memory_candidate``, ``phase:turn_end``) through the unified
        trigger registry instead of a ``"*"`` wildcard, so unrelated
        backbone traffic never reaches this observer.

        Idempotent per bus instance; a malformed payload is logged, never
        raised into the publisher.

        Args:
            bus: The event backbone (``subscribe(kind, handler)`` semantics).
        """
        if bus is None or id(bus) in self._attached:
            return
        self._attached.add(id(bus))
        try:
            from encre.triggers import (
                Action,
                Subscription,
                TriggerSource,
                get_shared_registry,
            )

            registry = get_shared_registry()
            registry.attach_bus(bus)
            registry.register(
                Subscription(
                    owner="memdir.competence",
                    source=TriggerSource.EVENT,
                    kinds=(_CANDIDATE_EVENT, _TURN_END_EVENT),
                    action=Action.WAKE_AGENT,
                    name="competence_tracker",
                ),
                lambda event: self._on_event(event),
            )
        except Exception:
            logger.warning("failed to subscribe to bus", exc_info=True)

    def _on_event(self, event: Any) -> None:
        """Bus observer: collect signals, finalise the turn on turn end."""
        try:
            kind = str(getattr(event, "kind", "") or "")
            session_id = str(getattr(event, "session_id", "") or "")
            if kind == _CANDIDATE_EVENT:
                payload = getattr(event, "payload", None)
                if isinstance(payload, dict):
                    self._note_signals(session_id, payload)
            elif kind == _TURN_END_EVENT and session_id:
                self.finalize_turn(session_id)
        except Exception:
            logger.warning("event handling failed", exc_info=True)

    def _note_signals(self, session_id: str, payload: dict[str, Any]) -> None:
        """Accumulate judge signals of one candidate into the open turn."""
        signals = ((payload.get("metadata") or {}).get("signals")) or {}
        if not isinstance(signals, dict):
            return
        buf = self._buffer(session_id)
        if float(signals.get(_SIGNAL_CORRECTION, 0.0) or 0.0) > 0.0:
            buf["corrections"] += 1
        if float(signals.get(_SIGNAL_SURPRISE, 0.0) or 0.0) > 0.0:
            buf["surprises"] += 1

    # ------------------------------------------------------------------
    # Turn observation
    # ------------------------------------------------------------------

    def observe_turn_activity(
        self,
        session_id: str,
        tool_names: list[str] | None = None,
        tool_errors: int = 0,
    ) -> None:
        """Record the mechanical shape of the in-flight turn.

        Called by the end-of-turn phase with the tool names actually executed
        this turn (and how many failed).  Pure bookkeeping -- the score is
        only computed when the turn ends.

        Args:
            session_id: The session the turn belongs to.
            tool_names: Tool names executed during the turn.
            tool_errors: How many of those tool runs reported an error.
        """
        with self._lock:
            buf = self._buffer(session_id)
            buf["tools"].update(str(t) for t in (tool_names or []) if t)
            buf["tool_errors"] += max(0, int(tool_errors or 0))

    def note_correction(self, session_id: str) -> None:
        """Count one user correction in the open turn of ``session_id``.

        The evolution port calls this when it observes a
        :attr:`~encre.contracts.evolution.EvolutionSignalKind.CORRECTION`
        signal, so the turn score and the effort metrics see the same
        evidence instead of two parallel counters.

        Args:
            session_id: The session the correction happened in.
        """
        with self._lock:
            self._buffer(session_id)["corrections"] += 1

    def _buffer(self, session_id: str) -> dict[str, Any]:
        """The open turn buffer for ``session_id`` (created on demand)."""
        return self._open.setdefault(
            session_id, {"tools": set(), "tool_errors": 0, "corrections": 0, "surprises": 0}
        )

    def finalize_turn(self, session_id: str) -> dict[str, Any] | None:
        """Close the open turn: score it, update the task class, persist.

        A turn with no observed activity (no tools, no signals) is pure chat
        and is deliberately not scored -- competence tracks *doing*, not
        talking.

        Args:
            session_id: The session whose turn just ended.

        Returns:
            A summary dict for logging, or ``None`` when nothing was scored.
        """
        with self._lock:
            buf = self._open.pop(session_id, None)
            if not buf:
                return None
            tools: set[str] = buf.get("tools") or set()
            if not tools:
                return None
            x = self._turn_score(buf)
            klass = self._match_class(tools)
            klass["attempts"] = int(klass.get("attempts", 0)) + 1
            prev = float(klass.get("c", 0.5))
            c = COMPETENCE_EWMA_ALPHA * x + (1.0 - COMPETENCE_EWMA_ALPHA) * prev
            recent: deque[float] = deque((float(v) for v in klass.get("recent_x", [])), maxlen=2)
            recent.append(x)
            if len(recent) == 2 and all(v < DEMOTION_X for v in recent):
                c = max(0.0, c - DEMOTION_CUT)
            klass["c"] = round(c, 4)
            klass["recent_x"] = list(recent)
            klass["interventions"] = int(klass.get("interventions", 0)) + int(
                buf.get("corrections", 0)
            )
            self._record_curve_point()
            self._save()
            return {
                "class": klass["id"],
                "x": round(x, 3),
                "c": klass["c"],
                "tier": self.tier_of(klass["c"]),
            }

    # ------------------------------------------------------------------
    # Math core
    # ------------------------------------------------------------------

    @staticmethod
    def _turn_score(buf: dict[str, Any]) -> float:
        """Single-turn score: fewer interventions and failures score higher."""
        x = 1.0
        x -= 0.2 * min(3, int(buf.get("tool_errors", 0) or 0))
        x -= 0.5 * min(2, int(buf.get("corrections", 0) or 0))
        x -= 0.15 * min(2, int(buf.get("surprises", 0) or 0))
        return max(0.0, min(1.0, x))

    def _match_class(self, tools: set[str]) -> dict[str, Any]:
        """Find the task class whose fingerprint matches, or grow a new one.

        Matching is Jaccard over the tool-name sets against each class'
        centroid (the union of its observed tool sets, capped so one huge
        turn cannot swallow the centroid).
        """
        best: dict[str, Any] | None = None
        best_score = 0.0
        for klass in self._classes:
            centroid = set(klass.get("tools") or [])
            if not centroid:
                continue
            inter = len(centroid & tools)
            union = len(centroid | tools)
            score = inter / union if union else 0.0
            if score > best_score:
                best, best_score = klass, score
        if best is not None and best_score >= CLASS_MATCH_JACCARD:
            merged = set(best.get("tools") or []) | tools
            best["tools"] = sorted(merged)[:24]
            return best
        klass = {
            "id": uuid.uuid4().hex[:12],
            "tools": sorted(tools)[:24],
            "c": 0.5,
            "attempts": 0,
            "interventions": 0,
            "recent_x": [],
        }
        self._classes.append(klass)
        return klass

    @staticmethod
    def tier_of(c: float) -> str:
        """Map a competence score to its autonomy tier (pure function)."""
        if c < 0.40:
            return TIER_GUIDED
        if c < 0.75:
            return TIER_SEMI
        return TIER_AUTONOMOUS

    # ------------------------------------------------------------------
    # Prompt surface
    # ------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Aggregate effort metrics across task classes.

        The evolution port uses this as its primary evidence for whether the
        agent is getting easier to work with: attempts are comparable runs,
        interventions are user corrections counted into those runs.

        Returns:
            A dict with ``attempts``, ``interventions`` and ``classes``.
        """
        with self._lock:
            attempts = sum(int(k.get("attempts", 0)) for k in self._classes)
            interventions = sum(int(k.get("interventions", 0)) for k in self._classes)
            return {
                "attempts": attempts,
                "interventions": interventions,
                "classes": len(self._classes),
            }

    def curve(self, limit: int = 200) -> list[dict[str, Any]]:
        """The recent learning curve: effort per turn over time.

        Each point is one scored turn with its cumulative effort ratio, so a
        falling ``correction_rate`` is visible directly instead of being
        inferred from a single aggregate.  Pure read; never mutates state.

        Args:
            limit: Maximum number of trailing points to return.

        Returns:
            A list of ``{ts, attempts, interventions, correction_rate}`` dicts,
            oldest first.
        """
        with self._lock:
            history = list(self._state.get("history") or [])
            return history[-max(1, int(limit)) :]

    def _record_curve_point(self) -> None:
        """Append one cumulative effort point to the persisted history.

        Called with the lock held from :meth:`finalize_turn`.  The history is
        bounded so the state file cannot grow without limit.
        """
        attempts = sum(int(k.get("attempts", 0)) for k in self._classes)
        interventions = sum(int(k.get("interventions", 0)) for k in self._classes)
        history = self._state.setdefault("history", [])
        if not isinstance(history, list):
            history = []
            self._state["history"] = history
        history.append(
            {
                "ts": round(time.time(), 3),
                "attempts": attempts,
                "interventions": interventions,
                "correction_rate": round(
                    (interventions / attempts) if attempts > 0 else 0.0, 4
                ),
                "classes": len(self._classes),
            }
        )
        if len(history) > _CURVE_MAX_POINTS:
            del history[: len(history) - _CURVE_MAX_POINTS]

    def directive(self) -> str:
        """Render the autonomy directive block for the context compiler.

        Only classes with real attempts are listed, top 5 by attempts.  An
        empty tracker yields an empty string -- no data, no block.
        """
        with self._lock:
            used = [k for k in self._classes if int(k.get("attempts", 0)) > 0]
            if not used:
                return ""
            used.sort(key=lambda k: int(k.get("attempts", 0)), reverse=True)
            lines = [
                "## Task Competence",
                "Tiers: guided=confirm key steps, semi=confirm risky steps, autonomous=run to completion.",
            ]
            for klass in used[:3]:
                tools = ", ".join(sorted(klass.get("tools") or [])[:4])
                c = float(klass.get("c", 0.5))
                attempts = int(klass.get("attempts", 0))
                interventions = int(klass.get("interventions", 0))
                lines.append(
                    f"- [{self.tier_of(c)}] C={c:.2f} over {attempts} runs, "
                    f"{interventions} interventions | tools: {tools}"
                )
            return "\n".join(lines)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _save(self) -> None:
        """Persist state (called with the lock held; failure is logged only)."""
        try:
            self._state["updated"] = time.time()
            write_json(self._path, self._state)
        except Exception:
            logger.warning("failed to persist state", exc_info=True)
