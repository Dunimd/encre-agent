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

"""Model-assisted arbitration: the single second-look funnel.

Three producers across the memory system keep hitting questions the offline
math cannot settle on its own:

* **Gray zone** (:mod:`encre.memdir.consolidation`) -- nodes whose confidence
  sits in the undecided band after every per-turn pass.
* **Edge experiences** (:mod:`encre.memdir.judgment`) -- user statements whose
  significance lands in the band just below the entry threshold: real enough
  to deserve a second look, too thin for the per-turn math to admit.
* **Contradiction pairs** (:mod:`encre.memdir.curator`) -- a newer candidate
  that directly covered an older belief; the per-turn weakening is the safe
  immediate action, but *which side is actually right* is a judgement call.
* **Dream hypotheses** (:mod:`encre.improve.evolution.distiller`) -- nightly
  distillation mines statistical patterns (entity pairs, recurring themes,
  strategy gaps) the per-turn math can only *count*, never *name*.  The model
  turns each counted pattern into one candidate belief with evidence attached.

All four now flow through **one** funnel, mechanically enforced:

    one queue -> one task shape -> one executor -> one math gate
              -> one write-back path

* :class:`ArbitrationQueue` -- durable, deduplicated, budget-capped task
  list (append-only JSONL at ``<data>/memory/evolution/arbitration.jsonl``).
* :class:`ArbitrationTask` -- the single task shape (``kind`` + ``subject``).
* :class:`ArbitrationExecutor` -- the single executor.  The model call is
  dependency-injected (``submit_fn``); without one the queue simply holds
  and the pure-math write-backs stay available -- graceful degradation,
  never a hard dependency.
* The **math gate** (:meth:`ArbitrationExecutor._validate_verdict`) is
  fail-closed: a verdict that is unparsable, names an unknown action, or
  carries an out-of-range confidence is dropped with **zero writes**.
* The **write-back path** is the graph's existing regular surface -- never a
  second implementation: ``adjust_confidence`` for belief shifts,
  ``store.intake`` for new nodes, ``store.supersede`` for lineage
  replacement.  No producer ever touches the graph directly.

The queue is the audit trail: tasks and verdicts are append-only, so every
model intervention on the graph is traceable after the fact.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger
from encre.memdir.judgment import REPLAY_SIGNIFICANCE_LO
from encre.memdir.layers import PROVISIONAL_CONFIDENCE
from encre.paths import get_data_dir
from encre.storage.io import append_jsonl, read_jsonl


def _has_distill_key(store: Any, distill_key: str) -> bool:
    """True when *store* already holds a node stamped with ``distill_key``."""
    for entry in store.long_term():
        meta = getattr(entry, "metadata", {}) or {}
        if str(meta.get("distill_key", "") or "") == distill_key:
            return True
    return False

logger = get_logger(__name__)

__all__ = [
    "ARBITRATION_MAX_PENDING",
    "KIND_CONTRADICTION",
    "KIND_CURATE",
    "KIND_DISTILL",
    "KIND_FEEDBACK",
    "KIND_GRAY_REVIEW",
    "KIND_REPLAY",
    "VERDICT_ACTIONS",
    "ArbitrationExecutor",
    "ArbitrationQueue",
    "ArbitrationTask",
    "make_arbitration_scorer",
]

#: Producer kinds -- the six and only six entry doors.
KIND_GRAY_REVIEW = "gray_review"
KIND_REPLAY = "low_density_replay"
KIND_CONTRADICTION = "contradiction_arbiter"
KIND_DISTILL = "distill_hypothesis"
KIND_CURATE = "memory_curate"
KIND_FEEDBACK = "user_feedback"

#: The verdict actions the math gate accepts.  Anything else is dropped.
VERDICT_ACTIONS: tuple[str, ...] = (
    "promote",
    "keep",
    "demote",
    "replace",
    "discard",
)

#: Pending-task budget: the funnel is a *second look*, not a backlog.  When
#: full, new tasks are refused (the producing pass keeps its own local
#: behaviour) instead of growing without bound.
ARBITRATION_MAX_PENDING = 200

#: Target confidence the executor applies for each accepted action when the
#: model did not supply one explicitly -- derived, never invented.
_ACTION_TARGET_DEFAULTS: dict[str, float] = {
    "promote": 0.85,
    "keep": -1.0,  # resolved to the node's current confidence (no move)
    "demote": 0.25,
    "discard": 0.05,
}

#: Replace statements longer than this are truncated before intake.
_MAX_REPLACE_CHARS = 2000

#: Curated clusters must see the verbatim detail of every member and may
#: write a merged statement long enough to preserve every distinct fact.
_CURATE_ENTRY_CHARS = 6000
_MAX_CURATE_STATEMENT_CHARS = 6000

#: Distilled hypotheses start below the solid band no matter how confident the
#: model claims to be: a nightly guess must *earn* belief through verification
#: (outcome feedback), never buy it on admission.  The cap is the ceiling the
#: math gate clamps to; the floor below which the model's answer counts as a
#: veto (the hypothesis is dropped with zero writes).
_DISTILL_CONFIDENCE_CAP = 0.60
_DISTILL_CONFIDENCE_FLOOR = 0.30

#: Cross-check band: a distilled hypothesis the model itself rated below this
#: is a *boundary judgment* -- exactly the band where a single model answer
#: is least trustworthy.  One answer never admits it: the executor makes a
#: second INDEPENDENT call for the same task and only a confirmed verdict
#: (both valid, confidences within the tolerance) proceeds, at the more
#: conservative of the two confidences.  Disagreement or a malformed second
#: answer drops the hypothesis with zero writes (fail-closed).
_DISTILL_CROSSCHECK_HI = 0.55
_DISTILL_CROSSCHECK_TOLERANCE = 0.25

#: Node kinds a distilled hypothesis may enter the graph as.  Entities are the
#: curator's statistical business and episodes are lived events -- neither is
#: ever a nightly inference.
_DISTILL_TYPE_WHITELIST = ("fact", "preference", "decision", "lesson")


def _arbitration_path() -> str:
    """Path of the append-only arbitration ledger (ciphertext at rest)."""
    return str(get_data_dir() / "memory" / "evolution" / "arbitration.jsonl")


def _subject_fingerprint(subject: dict[str, Any]) -> str:
    """Stable dedupe fingerprint over the subject's identity fields.

    Producer doors use different identity carriers: the arbiter doors
    address existing nodes (``entry_id`` / ``old_id`` / ``new_id``), the
    dream doors carry idempotency keys (``distill_key`` / ``curate_key``).
    All of them belong here -- a door whose identity fields are missing
    from this map would dedupe every one of its tasks into one.
    """
    identity = {
        key: subject.get(key)
        for key in (
            "entry_id",
            "old_id",
            "new_id",
            "content",
            "old_content",
            "new_content",
            "distill_key",
            "curate_key",
            "feedback_key",
        )
        if subject.get(key)
    }
    canonical = json.dumps(identity, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:16]


@dataclass
class ArbitrationTask:
    """The single task shape of the funnel.

    Args:
        kind: One of ``KIND_GRAY_REVIEW`` / ``KIND_REPLAY`` /
            ``KIND_CONTRADICTION``.
        subject: Kind-specific payload (entry ids, contents, confidences).
        session_id: Owning session (best effort; audit only).
        task_id: Stable identity for dedupe and audit.
        created_at: Wall-clock creation timestamp.
        status: ``pending`` / ``done`` / ``dropped``.
        verdict: The accepted (validated) verdict, when done.
        attempts: How many execution windows have tried this task.
        fingerprint: Dedupe fingerprint over the subject identity.
    """

    kind: str
    subject: dict[str, Any] = field(default_factory=dict)
    session_id: str = ""
    task_id: str = ""
    created_at: float = field(default_factory=time.time)
    status: str = "pending"
    verdict: dict[str, Any] = field(default_factory=dict)
    attempts: int = 0
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.task_id:
            raw = f"{self.kind}:{self.created_at}:{self.fingerprint}"
            self.task_id = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
        if not self.fingerprint:
            self.fingerprint = _subject_fingerprint(self.subject)

    def dedupe_key(self) -> str:
        """Identity used to keep duplicate questions out of the funnel."""
        return f"{self.kind}:{self.fingerprint}"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict representation."""
        return {
            "kind": self.kind,
            "subject": dict(self.subject),
            "session_id": self.session_id,
            "task_id": self.task_id,
            "created_at": self.created_at,
            "status": self.status,
            "verdict": dict(self.verdict),
            "attempts": self.attempts,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArbitrationTask:
        """Rebuild a task from a dict (see :meth:`to_dict`)."""
        subject = data.get("subject")
        return cls(
            kind=str(data.get("kind", "")),
            subject=dict(subject) if isinstance(subject, dict) else {},
            session_id=str(data.get("session_id", "")),
            task_id=str(data.get("task_id", "")),
            created_at=float(data.get("created_at", 0.0) or time.time()),
            status=str(data.get("status", "pending")),
            verdict=dict(data.get("verdict") or {}),
            attempts=int(data.get("attempts", 0) or 0),
            fingerprint=str(data.get("fingerprint", "")),
        )


class ArbitrationQueue:
    """Durable, deduplicated, budget-capped arbitration task list.

    Append-only JSONL persistence: every enqueue and every completion
    appends a snapshot, so the ledger is also the audit trail.  On load the
    latest snapshot per ``task_id`` wins; tasks whose latest status is
    ``pending`` survive a restart.

    Thread-safe: producers run on turn threads, the nightly consolidator
    thread and bus observers concurrently.

    Args:
        state_path: Optional explicit ledger path (defaults to
            ``<data>/memory/evolution/arbitration.jsonl``).
    """

    def __init__(self, state_path: str | None = None) -> None:
        self._path = state_path or _arbitration_path()
        self._lock = threading.RLock()
        self._pending: deque[ArbitrationTask] = deque()
        self._pending_keys: set[str] = set()
        self._claimed: set[str] = set()
        self._load()

    def _load(self) -> None:
        """Rebuild the pending queue from the ledger (latest wins)."""
        try:
            records = read_jsonl(self._path)
        except Exception:
            logger.warning("[memdir.arbitration] failed to read ledger", exc_info=True)
            return
        latest: dict[str, ArbitrationTask] = {}
        for record in records or []:
            if not isinstance(record, dict):
                continue
            try:
                task = ArbitrationTask.from_dict(record)
            except Exception:
                continue
            latest[task.task_id] = task
        ordered = sorted(latest.values(), key=lambda t: t.created_at)
        for task in ordered[-ARBITRATION_MAX_PENDING:]:
            if task.status == "pending" and task.kind:
                self._pending.append(task)
                self._pending_keys.add(task.dedupe_key())

    def _append(self, task: ArbitrationTask) -> None:
        """Append one task snapshot to the ledger (failure logged only)."""
        try:
            append_jsonl(self._path, task.to_dict())
        except Exception:
            logger.warning(
                "[memdir.arbitration] failed to persist task %s", task.task_id,
                exc_info=True,
            )

    # ------------------------------------------------------------------
    # Producer doors
    # ------------------------------------------------------------------

    def enqueue(
        self,
        kind: str,
        subject: dict[str, Any],
        *,
        session_id: str = "",
    ) -> ArbitrationTask | None:
        """Enqueue one arbitration task (deduplicated, budget-capped).

        Args:
            kind: One of the three producer kinds.
            subject: Kind-specific payload.
            session_id: Owning session (audit only).

        Returns:
            The enqueued task, or ``None`` when the kind is unknown, the
            budget is exhausted, or an identical question is already pending.
        """
        if kind not in (
            KIND_GRAY_REVIEW,
            KIND_REPLAY,
            KIND_CONTRADICTION,
            KIND_DISTILL,
            KIND_CURATE,
            KIND_FEEDBACK,
        ):
            return None
        task = ArbitrationTask(
            kind=kind,
            subject=dict(subject or {}),
            session_id=str(session_id or ""),
        )
        with self._lock:
            key = task.dedupe_key()
            if key in self._pending_keys:
                return None
            if len(self._pending) >= ARBITRATION_MAX_PENDING:
                logger.debug(
                    "[memdir.arbitration] queue full; refusing task kind=%s", kind,
                )
                return None
            self._pending.append(task)
            self._pending_keys.add(key)
        self._append(task)
        return task

    def enqueue_replay(self, experience: Any, significance: float) -> ArbitrationTask | None:
        """Producer door for the judge's edge band (duck-typed experience).

        Called by :class:`~encre.memdir.judgment.SignificanceJudge` when a
        user message lands in ``[REPLAY_SIGNIFICANCE_LO, threshold)``: too
        thin for the per-turn math, too real to silently forget.
        """
        content = " ".join(str(getattr(experience, "content", "") or "").split())
        if not content:
            return None
        refs = [str(r) for r in (getattr(experience, "refs", None) or [])][:4]
        return self.enqueue(
            KIND_REPLAY,
            {
                "content": content[:400],
                "significance": round(float(significance), 4),
                "experience_kind": str(getattr(experience, "kind", "") or ""),
                "refs": refs,
            },
            session_id=str(getattr(experience, "session_id", "") or ""),
        )

    def enqueue_contradiction(
        self,
        old_id: str,
        old_content: str,
        new_id: str,
        new_content: str,
        *,
        old_confidence: float = 0.0,
        new_confidence: float = 0.0,
        session_id: str = "",
    ) -> ArbitrationTask | None:
        """Producer door for the curator's contradiction pairs.

        The curator already applied its safe per-turn weakening; the
        arbitrator decides which side actually wins (and can reverse the
        weakening through the same feedback path).
        """
        return self.enqueue(
            KIND_CONTRADICTION,
            {
                "old_id": str(old_id or ""),
                "old_content": str(old_content or "")[:200],
                "new_id": str(new_id or ""),
                "new_content": str(new_content or "")[:200],
                "old_confidence": round(float(old_confidence or 0.0), 4),
                "new_confidence": round(float(new_confidence or 0.0), 4),
            },
            session_id=str(session_id or ""),
        )

    def enqueue_distill(
        self,
        subject: dict[str, Any],
        *,
        session_id: str = "",
    ) -> ArbitrationTask | None:
        """Producer door for the nightly distiller's mined hypotheses.

        The subject carries the *math* side of the hypothesis (evidence lines,
        source pointers, a prior strength derived from counting); the model is
        asked to name the belief the counts imply.  Dedupe and budget behave
        exactly like every other producer door.

        Args:
            subject: ``{"distill_key", "kind_hint", "evidence", "source_refs",
                "hub_ids", "prior"}`` (all best-effort, evidence capped).
            session_id: Owning session (audit only).

        Returns:
            The enqueued task, or ``None`` when refused (dedupe/budget).
        """
        subject = dict(subject or {})
        subject["evidence"] = [
            str(line)[:200] for line in (subject.get("evidence") or [])[:6]
        ]
        subject["source_refs"] = [
            str(ref) for ref in (subject.get("source_refs") or [])[:8]
        ]
        subject["hub_ids"] = [
            str(hub) for hub in (subject.get("hub_ids") or [])[:4]
        ]
        try:
            subject["prior"] = round(float(subject.get("prior", 0.0) or 0.0), 4)
        except (TypeError, ValueError):
            subject["prior"] = 0.0
        return self.enqueue(
            KIND_DISTILL,
            subject,
            session_id=str(session_id or ""),
        )

    def enqueue_curate(
        self,
        subject: dict[str, Any],
        *,
        session_id: str = "",
    ) -> ArbitrationTask | None:
        """Producer door for the nightly batch-curation pass.

        The subject is one math-clustered group of overlapping or
        fragmentary memory nodes; the model decides whether they are one
        belief said many ways and, if so, writes the merged statement.  The
        write-back supersedes the losers through the regular lineage path --
        a merge is a reorganisation, never a deletion.

        Args:
            subject: ``{"curate_key", "entries": [{id, content, type,
                confidence}], "hint"}`` (entries capped by the producer).
            session_id: Owning session (audit only).

        Returns:
            The enqueued task, or ``None`` when refused (dedupe/budget).
        """
        subject = dict(subject or {})
        entries = []
        for entry in (subject.get("entries") or [])[:6]:
            if not isinstance(entry, dict):
                continue
            entries.append(
                {
                    "id": str(entry.get("id", "") or "")[:64],
                    "content": " ".join(str(entry.get("content", "") or "").split())[:_CURATE_ENTRY_CHARS],
                    "type": str(entry.get("type", "") or ""),
                    "confidence": round(float(entry.get("confidence", 0.0) or 0.0), 4),
                }
            )
        subject["entries"] = entries
        subject["hint"] = str(subject.get("hint", "") or "")[:120]
        return self.enqueue(
            KIND_CURATE,
            subject,
            session_id=str(session_id or ""),
        )

    def enqueue_feedback(self, record: dict[str, Any]) -> ArbitrationTask | None:
        """Producer door for explicit user ratings (thumbs up / down).

        The subject carries the request, the rated assistant reply and the
        rating direction; the model decides whether the click yields one
        durable lesson and names it.  Dedupe is keyed on the feedback
        fingerprint so a double click on the same button cannot enqueue twice.

        Args:
            record: ``{"feedback_key", "rating", "prompt", "answer",
                "session_id", "message_id"}``.

        Returns:
            The enqueued task, or ``None`` when refused (invalid rating,
            dedupe or budget).
        """
        record = dict(record or {})
        rating = str(record.get("rating", "") or "").strip().lower()
        if rating not in ("up", "down"):
            return None
        feedback_key = str(record.get("feedback_key", "") or "")
        if not feedback_key:
            raw = f"{record.get('session_id', '')}:{record.get('message_id', '')}:{rating}"
            feedback_key = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
        return self.enqueue(
            KIND_FEEDBACK,
            {
                "feedback_key": feedback_key,
                "rating": rating,
                "prompt": " ".join(str(record.get("prompt", "") or "").split())[:4000],
                "answer": " ".join(str(record.get("answer", "") or "").split())[:4000],
                "message_id": str(record.get("message_id", "") or "")[:128],
            },
            session_id=str(record.get("session_id", "") or ""),
        )

    # ------------------------------------------------------------------
    # Consumption
    # ------------------------------------------------------------------

    def claim(self, limit: int) -> list[ArbitrationTask]:
        """Atomically claim up to ``limit`` pending tasks for one drain."""
        cap = max(1, int(limit))
        with self._lock:
            tasks: list[ArbitrationTask] = []
            for task in self._pending:
                if task.task_id in self._claimed:
                    continue
                self._claimed.add(task.task_id)
                tasks.append(task)
                if len(tasks) >= cap:
                    break
            return tasks

    def release(self, task: ArbitrationTask) -> None:
        """Release a claimed task that received no verdict this window."""
        with self._lock:
            self._claimed.discard(task.task_id)

    def pending(self) -> list[ArbitrationTask]:
        """A snapshot copy of the pending tasks, oldest first."""
        with self._lock:
            return list(self._pending)

    def mark_done(self, task: ArbitrationTask, verdict: dict[str, Any]) -> None:
        """Record an accepted verdict (removes the task from pending)."""
        with self._lock:
            task.status = "done"
            task.verdict = dict(verdict or {})
            self._claimed.discard(task.task_id)
            if task.dedupe_key() in self._pending_keys:
                self._pending_keys.discard(task.dedupe_key())
            if task in self._pending:
                self._pending.remove(task)
        self._append(task)

    def mark_dropped(self, task: ArbitrationTask, reason: str) -> None:
        """Record a dropped task (invalid verdict, budget, or identity)."""
        with self._lock:
            task.status = "dropped"
            task.verdict = {"dropped_reason": str(reason or "")}
            self._claimed.discard(task.task_id)
            if task.dedupe_key() in self._pending_keys:
                self._pending_keys.discard(task.dedupe_key())
            if task in self._pending:
                self._pending.remove(task)
        self._append(task)

    def stats(self) -> dict[str, Any]:
        """Funnel statistics for the evolution surface."""
        with self._lock:
            by_kind: dict[str, int] = {}
            for task in self._pending:
                by_kind[task.kind] = by_kind.get(task.kind, 0) + 1
            return {
                "pending": len(self._pending),
                "pending_by_kind": by_kind,
                "budget": ARBITRATION_MAX_PENDING,
            }

    def find(self, task_id: str) -> ArbitrationTask | None:
        """One task by id: pending deque first, then the full ledger.

        Landed (done/dropped) tasks only live in the append-only ledger, so
        a veto over an already-executed verdict must read the latest
        snapshot per ``task_id`` -- the same latest-wins rule ``_load``
        uses to rebuild the pending queue.

        Args:
            task_id: The stable task identity.

        Returns:
            The task snapshot, or ``None`` when the id is unknown.
        """
        wanted = str(task_id or "").strip()
        if not wanted:
            return None
        with self._lock:
            for task in self._pending:
                if task.task_id == wanted:
                    return task
        try:
            records = read_jsonl(self._path)
        except Exception:
            return None
        found: ArbitrationTask | None = None
        for record in records or []:
            if not isinstance(record, dict):
                continue
            try:
                task = ArbitrationTask.from_dict(record)
            except Exception:
                continue
            if task.task_id == wanted:
                found = task
        return found


class ArbitrationExecutor:
    """The single executor: drain the queue through the math gate.

    Args:
        store: The memory graph store (all write-backs go through it).
        queue: The :class:`ArbitrationQueue` to drain.
        bus: Optional event backbone; every accepted verdict is announced as
            an ``arbitration_verdict`` audit event when present.
        submit_fn: Optional async callable ``(messages, max_tokens) -> str``
            performing the model call.  Without it the queue simply holds:
            no model, no arbitration, no bypass.
        max_per_run: Upper bound on tasks processed per drain (the second
            look is bounded, never a burst).
    """

    _ARBITER_SYSTEM_PROMPT = (
        "You are the arbitration judge of an agent's persistent memory graph. "
        "You receive one memory question and must answer with EXACTLY ONE JSON "
        "object and nothing else:\n"
        '{"action": "promote|keep|demote|replace|discard", '
        '"confidence": <0.0-1.0 target belief strength>, '
        '"content": "<replacement statement, only for replace>", '
        '"reason": "<short justification>"}\n'
        "Semantics: promote = raise belief; keep = leave as is; demote = lower "
        "belief; discard = effectively forget (strong demote); replace = the "
        "statement is wrong as written and should be replaced by `content`. "
        "No markdown, no commentary, JSON only."
    )

    _DISTILL_SYSTEM_PROMPT = (
        "You are the nightly distiller of an agent's persistent memory graph. "
        "You receive one statistically mined pattern (counts, co-occurrences, "
        "evidence snippets -- the math already decided it is worth a look) and "
        "must turn it into EXACTLY ONE candidate belief, answering with one "
        "JSON object and nothing else:\n"
        '{"statement": "<one standalone sentence a stranger could read>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0 how strongly the evidence supports it>, '
        '"reason": "<short justification>"}\n'
        "Rules: state only what the evidence actually supports -- if the counts "
        "admit a mundane explanation, answer confidence below 0.3 and the "
        "hypothesis is dropped. Never invent entities, names or events absent "
        "from the evidence. No markdown, no commentary, JSON only."
    )

    _CURATE_SYSTEM_PROMPT = (
        "You are the nightly curator of an agent's persistent memory graph. "
        "You receive ONE cluster of memory nodes the math flagged as "
        "overlapping or fragmentary (buffered candidates never fully judged, "
        "or near-duplicate beliefs).  Decide whether they say ONE thing, and "
        "answer with EXACTLY ONE JSON object and nothing else:\n"
        '{"action": "merge|keep", '
        '"statement": "<one merged standalone sentence, only for merge>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0, the merged belief strength>, '
        '"reason": "<short justification>"}\n'
        "Rules: merge only when the nodes genuinely restate one belief "
        "(redundant or fragmentary phrasings of the same fact); keep them "
        "when they are genuinely distinct. The merged statement must preserve "
        "every distinct fact carried by the members -- lose nothing. When a "
        "member carries a detail the others lack, the merge must include it. "
        "If you cannot preserve every detail in one sentence, answer keep. "
        "No markdown, no commentary, JSON only."
    )

    _FEEDBACK_SYSTEM_PROMPT = (
        "You are the self-evolution judge of an agent. A user rated one "
        "assistant reply with thumbs up or thumbs down. Decide what durable "
        "lesson the agent should learn so future replies are better, and "
        "answer with EXACTLY ONE JSON object and nothing else:\n"
        '{"action": "learn|skip", '
        '"statement": "<one standalone durable preference or lesson, only for learn>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0 how strongly the rating supports it>, '
        '"reason": "<short justification>"}\n'
        "Rules: learn only when the rating points to a reusable preference or "
        "lesson about the user or the agent's own approach; skip task-specific "
        "noise or unclear signals. For thumbs down, state what the agent should "
        "avoid or do instead, grounded in the actual request and reply; never "
        "invent facts. No markdown, no commentary, JSON only."
    )

    def __init__(
        self,
        store: Any,
        queue: ArbitrationQueue,
        *,
        bus: Any = None,
        submit_fn: Callable[..., Any] | None = None,
        max_per_run: int = 8,
    ) -> None:
        self._store = store
        self._queue = queue
        self._bus = bus
        self._submit_fn = submit_fn
        self._max_per_run = max(1, int(max_per_run))

    # ------------------------------------------------------------------
    # Verdict math gate (fail-closed)
    # ------------------------------------------------------------------

    def _parse_verdict(self, text: str) -> dict[str, Any] | None:
        """Extract the first JSON object from a model answer."""
        raw = str(text or "")
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match is None:
            return None
        try:
            data = json.loads(match.group(0))
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def _validate_verdict(self, verdict: dict[str, Any] | None) -> dict[str, Any] | None:
        """The math gate: structure, action set and confidence range.

        Returns a normalised verdict, or ``None`` when the answer must be
        dropped with zero writes (fail-closed).
        """
        if not isinstance(verdict, dict):
            return None
        action = str(verdict.get("action", "") or "").strip().lower()
        if action not in VERDICT_ACTIONS:
            return None
        try:
            confidence = float(verdict.get("confidence"))
        except (TypeError, ValueError):
            confidence = _ACTION_TARGET_DEFAULTS.get(action, -2.0)
        if not 0.0 <= confidence <= 1.0:
            return None
        content = " ".join(str(verdict.get("content", "") or "").split())
        if action == "replace" and not content:
            return None
        return {
            "action": action,
            "confidence": round(confidence, 4),
            "content": content[:_MAX_REPLACE_CHARS],
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

    def _validate_distill(self, verdict: dict[str, Any] | None) -> dict[str, Any] | None:
        """The math gate for distilled hypotheses (fail-closed, zero writes).

        A distill verdict is a *new belief*, not a verdict over an existing
        node, so the gate checks a different shape: a standalone statement, a
        whitelisted node kind, and a confidence that is clamped to the
        hypothesis band (a nightly guess starts modest or not at all -- below
        the floor counts as the model vetoing the hypothesis).

        Returns a normalised verdict, or ``None`` when the answer must be
        dropped with zero writes.
        """
        if not isinstance(verdict, dict):
            return None
        statement = " ".join(str(verdict.get("statement", "") or "").split())
        if len(statement) < 8:
            return None
        node_type = str(verdict.get("type", "") or "").strip().lower()
        if node_type not in _DISTILL_TYPE_WHITELIST:
            return None
        try:
            confidence = float(verdict.get("confidence"))
        except (TypeError, ValueError):
            return None
        if not 0.0 <= confidence <= 1.0:
            return None
        if confidence < _DISTILL_CONFIDENCE_FLOOR:
            return None  # the model vetoed the hypothesis
        confidence = min(confidence, _DISTILL_CONFIDENCE_CAP)
        return {
            "statement": statement[:_MAX_REPLACE_CHARS],
            "type": node_type,
            "confidence": round(confidence, 4),
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

    def _validate_curate(self, verdict: dict[str, Any] | None) -> dict[str, Any] | None:
        """The math gate for batch-curation verdicts (fail-closed).

        A curation verdict reorganises *existing* nodes, so the gate checks:
        an action of ``merge`` (with a real statement and whitelisted type)
        or ``keep``.  The merged node's confidence is clamped in the
        write-back to at most the strongest member's belief -- a reorganisation
        cannot manufacture certainty that the members never earned.

        Returns a normalised verdict, or ``None`` when the answer must be
        dropped with zero writes.
        """
        if not isinstance(verdict, dict):
            return None
        action = str(verdict.get("action", "") or "").strip().lower()
        if action not in ("merge", "keep"):
            return None
        statement = " ".join(str(verdict.get("statement", "") or "").split())
        if action == "merge":
            if len(statement) < 8:
                return None
            node_type = str(verdict.get("type", "") or "").strip().lower()
            if node_type not in _DISTILL_TYPE_WHITELIST:
                return None
        try:
            confidence = float(verdict.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError):
            confidence = 0.0
        if not 0.0 <= confidence <= 1.0:
            return None
        return {
            "action": action,
            "statement": statement[:_MAX_CURATE_STATEMENT_CHARS],
            "type": str(verdict.get("type", "") or "").strip().lower(),
            "confidence": round(confidence, 4),
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

    def _validate_feedback(self, verdict: dict[str, Any] | None) -> dict[str, Any] | None:
        """The math gate for explicit user ratings (fail-closed).

        A feedback verdict either names one durable lesson (whitelisted kind,
        standalone statement, confidence capped below certainty because a
        single click is real but not absolute) or skips the rating with zero
        writes.

        Returns:
            A normalised verdict, or ``None`` when the answer must be dropped.
        """
        if not isinstance(verdict, dict):
            return None
        action = str(verdict.get("action", "") or "").strip().lower()
        if action not in ("learn", "skip"):
            return None
        statement = " ".join(str(verdict.get("statement", "") or "").split())
        if action == "learn":
            if len(statement) < 8:
                return None
            node_type = str(verdict.get("type", "") or "").strip().lower()
            if node_type not in _DISTILL_TYPE_WHITELIST:
                return None
        try:
            confidence = float(verdict.get("confidence", 0.0) or 0.0)
        except (TypeError, ValueError):
            confidence = 0.0
        if not 0.0 <= confidence <= 1.0:
            return None
        if action == "learn":
            confidence = min(confidence, 0.80)
        return {
            "action": action,
            "statement": statement[:_MAX_CURATE_STATEMENT_CHARS],
            "type": str(verdict.get("type", "") or "").strip().lower(),
            "confidence": round(confidence, 4),
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

    def _find_distilled(self, distill_key: str) -> bool:
        """True when a node carrying this ``distill_key`` already exists."""
        return _has_distill_key(self._store, distill_key)

    def _write_back_distill(self, task: ArbitrationTask, verdict: dict[str, Any]) -> bool:
        """Admit one validated hypothesis through the graph's single entry.

        The admitted node starts at the model's (clamped) confidence with the
        mined prior recorded alongside: the math decided the pattern was worth
        naming, the model named it, and only future verification can raise the
        belief.  When the hypothesis names entity hubs, the new node is linked
        to them so recall reaches it through the family expansion.
        """
        from encre.memdir.judgment import MemoryCandidate

        subject = task.subject
        distill_key = str(subject.get("distill_key", "") or "")
        if distill_key and self._find_distilled(distill_key):
            return True  # already distilled in an earlier window
        statement = str(verdict.get("statement", "") or "")
        refs = [str(r) for r in (subject.get("source_refs") or [])]
        if distill_key:
            refs.append(f"distill:{distill_key}")
        try:
            candidate = MemoryCandidate(
                content=statement,
                significance=float(verdict.get("confidence", 0.0)),
                confidence=min(float(verdict.get("confidence", 0.0)), PROVISIONAL_CONFIDENCE),
                reasons=[
                    f"dream distillation ({subject.get('kind_hint', 'profile')})",
                    str(verdict.get("reason", "") or ""),
                ],
                source_refs=refs,
                suggested_type=str(verdict.get("type", "") or "fact"),
                session_id=task.session_id,
                metadata={
                    "origin": "dream_distill",
                    "distill_key": distill_key,
                    "kind_hint": str(subject.get("kind_hint", "") or ""),
                    "prior": float(subject.get("prior", 0.0) or 0.0),
                    "full_content": statement,
                },
            )
            entry = self._store.intake(candidate)
        except Exception:
            logger.warning(
                "[memdir.arbitration] distill intake failed for task %s",
                task.task_id, exc_info=True,
            )
            return False
        if entry is None:
            return False
        linked = True
        for hub_id in (subject.get("hub_ids") or []):
            try:
                self._store.link(entry.id, str(hub_id), weight=0.6)
            except Exception:
                logger.warning(
                    "[memdir.arbitration] distill link failed for task %s",
                    task.task_id, exc_info=True,
                )
                linked = False
        # Verification ladder: a hypothesis admitted below the gray band can
        # never be revisited by the nightly gray-zone scan (it scans
        # [GRAY_ZONE_LO, GRAY_ZONE_HI) only), so the funnel schedules its own
        # second look -- a wrong guess does not linger in an unreachable band.
        try:
            from encre.memdir.consolidation import GRAY_ZONE_LO

            follow_up = float(verdict.get("confidence", 0.0) or 0.0) < GRAY_ZONE_LO
        except Exception:
            follow_up = float(verdict.get("confidence", 0.0) or 0.0) < 0.45
        if follow_up:
            enqueue = getattr(self._queue, "enqueue", None)
            if callable(enqueue):
                try:
                    enqueue(
                        KIND_GRAY_REVIEW,
                        {
                            "entry_id": str(entry.id),
                            "content": statement[:160],
                            "type": str(verdict.get("type", "") or ""),
                            "confidence": float(verdict.get("confidence", 0.0) or 0.0),
                            "access_count": 0,
                        },
                        session_id=task.session_id,
                    )
                except Exception:
                    logger.debug(
                        "[memdir.arbitration] distill follow-up enqueue failed",
                        exc_info=True,
                    )
        return linked

    def _write_back_curate(self, task: ArbitrationTask, verdict: dict[str, Any]) -> bool:
        """Apply one validated curation verdict: merge or keep.

        The merge is a *reorganisation through the regular lineage path*:
        the merged node is admitted via the single intake entry, inherits
        the members' evidence pointers and edges (so nothing the members
        earned is lost), and every member is superseded by it -- old nodes
        become tombstones in the merged node's lineage, never deletions.
        The merged confidence is clamped to the strongest member's belief:
        reorganising cannot manufacture certainty.
        """
        from encre.memdir.judgment import MemoryCandidate

        subject = task.subject
        action = str(verdict.get("action", "") or "")
        if action == "keep":
            return True
        curate_key = str(subject.get("curate_key", "") or "")
        members: list[Any] = []
        for entry in subject.get("entries") or []:
            old = self._store.get(str(entry.get("id", "") or ""))
            if old is None:
                continue
            if getattr(old, "superseded_by", ""):
                continue
            members.append(old)
        if len(members) < 2:
            return False
        statement = str(verdict.get("statement", "") or "")
        # A merge may only retire a member when the merged statement actually
        # carries that member's content.  If the model drops a detail, the
        # member stays visible instead of being hidden behind a lossy summary.
        from encre.memdir.judgment import _lexicon_tokenize

        stmt_tokens = set(_lexicon_tokenize(statement))
        loader = getattr(self._store, "load_detail", None)
        covered: list[Any] = []
        for member in members:
            full = ""
            if callable(loader):
                try:
                    full = str(loader(member) or "")
                except Exception:
                    full = ""
            member_tokens = set(
                _lexicon_tokenize(full or str(getattr(member, "content", "") or ""))
            )
            if not member_tokens:
                continue
            if len(member_tokens & stmt_tokens) / len(member_tokens) >= 0.7:
                covered.append(member)
        if not covered:
            return True
        max_conf = max(float(getattr(m, "confidence", 0.0) or 0.0) for m in members)
        final_conf = min(
            float(verdict.get("confidence", 0.0) or 0.0),
            max_conf,
            PROVISIONAL_CONFIDENCE,
        )
        # Node kind: the model's verdict, falling back to the members'
        # majority kind (the gate has already whitelisted the model's).
        node_type = str(verdict.get("type", "") or "")
        if not node_type:
            counts: dict[str, int] = {}
            for m in members:
                t = str(getattr(m, "type", "") or "")
                counts[t] = counts.get(t, 0) + 1
            node_type = max(counts, key=counts.get) if counts else "fact"
        refs: list[str] = []
        for m in members:
            for ref in (getattr(m, "source_refs", None) or []):
                if ref not in refs:
                    refs.append(str(ref))
        if curate_key:
            refs.append(f"curate:{curate_key}")
        try:
            candidate = MemoryCandidate(
                content=statement,
                significance=final_conf,
                confidence=final_conf,
                reasons=[
                    "nightly batch curation (model merge)",
                    str(verdict.get("reason", "") or ""),
                ],
                source_refs=refs,
                suggested_type=node_type,
                session_id=task.session_id,
                metadata={
                    "origin": "dream_curate",
                    "distill_key": curate_key,
                    "curate_key": curate_key,
                    "merged_from": [str(getattr(m, "id", "")) for m in members],
                    "full_content": statement,
                },
            )
            entry = self._store.intake(candidate)
        except Exception:
            logger.warning(
                "[memdir.arbitration] curate intake failed for task %s",
                task.task_id, exc_info=True,
            )
            return False
        if entry is None:
            return False
        # Inherit the members' edges: a merged belief keeps every
        # association its fragments had earned (dedup is store.link's job).
        for m in members:
            for edge in (getattr(m, "links", None) or []):
                try:
                    self._store.link(
                        entry.id,
                        str(getattr(edge, "target_id", "")),
                        getattr(edge, "relation", None) or "mentions",
                        weight=float(getattr(edge, "weight", 1.0) or 1.0),
                    )
                except Exception:
                    logger.debug(
                        "[memdir.arbitration] curate edge hand-over failed",
                        exc_info=True,
                    )
        # Supersede only members whose content the merged statement preserves.
        # Uncovered members stay live so no distinct fact disappears.
        ok = True
        for m in covered:
            try:
                if not self._store.supersede(str(getattr(m, "id", "")), entry.id):
                    ok = False
            except Exception:
                logger.warning(
                    "[memdir.arbitration] curate supersede failed for task %s",
                    task.task_id, exc_info=True,
                )
                ok = False
        return ok

    # ------------------------------------------------------------------
    # Write-back (the graph's regular surface, and only that)
    # ------------------------------------------------------------------

    def _move_to(self, entry_id: str, target: float, reason: str) -> bool:
        """Move one node's confidence to ``target`` via outcome feedback.

        The delta is derived (``target - current``) and applied through
        :meth:`~encre.memdir.layers.MemoryLayerStore.adjust_confidence` --
        the same feedback path the curator uses, never a second one.
        """
        entry = self._store.get(entry_id)
        if entry is None:
            return False
        current = float(getattr(entry, "confidence", 0.0) or 0.0)
        delta = max(-1.0, min(1.0, float(target) - current))
        if abs(delta) < 1e-6:
            return True
        try:
            self._store.adjust_confidence(entry_id, delta, reason=reason)
            return True
        except Exception:
            logger.warning(
                "[memdir.arbitration] feedback write failed for %s", entry_id,
                exc_info=True,
            )
            return False

    def _intake_candidate(
        self,
        content: str,
        confidence: float,
        *,
        suggested_type: str,
        task: ArbitrationTask,
    ) -> Any | None:
        """Intake a new node through the graph's single entry point."""
        from encre.memdir.judgment import MemoryCandidate

        try:
            candidate = MemoryCandidate(
                content=content[:_MAX_REPLACE_CHARS],
                significance=max(0.0, min(1.0, float(confidence))),
                confidence=max(0.0, min(PROVISIONAL_CONFIDENCE, float(confidence))),
                reasons=[f"model arbitration ({task.kind})"],
                source_refs=[f"arbitration:{task.task_id}"],
                suggested_type=suggested_type or "fact",
                session_id=task.session_id,
                metadata={
                    "arbitration": task.kind,
                    "arbitration_task_id": task.task_id,
                    "full_content": content,
                },
            )
            return self._store.intake(candidate)
        except Exception:
            logger.warning(
                "[memdir.arbitration] intake failed for task %s", task.task_id,
                exc_info=True,
            )
            return None

    def _write_back(
        self, task: ArbitrationTask, verdict: dict[str, Any]
    ) -> bool:
        """Apply one validated verdict through the regular write paths."""
        # Distill verdicts are new beliefs and curation verdicts reorganise
        # existing nodes -- neither carries the arbiter ``action`` field, so
        # both route before that shape is unpacked.
        if task.kind == KIND_DISTILL:
            return self._write_back_distill(task, verdict)
        if task.kind == KIND_CURATE:
            return self._write_back_curate(task, verdict)
        if task.kind == KIND_FEEDBACK:
            if verdict.get("action") == "skip":
                return True
            statement = str(verdict.get("statement", "") or "").strip()
            if not statement:
                return False
            entry = self._intake_candidate(
                statement,
                float(verdict.get("confidence", 0.0) or 0.0),
                suggested_type=str(verdict.get("type", "") or "lesson"),
                task=task,
            )
            return entry is not None
        action = verdict["action"]
        confidence = float(verdict["confidence"])
        subject = task.subject
        kind = task.kind
        reason = f"model arbitration ({kind}): {verdict['reason']}".strip()

        if kind == KIND_REPLAY:
            # The statement was never stored: promote/keep admit it through
            # the single intake entry point; demote/discard leave it out.
            if action in ("promote", "keep", "replace"):
                content = verdict.get("content") or str(subject.get("content", "") or "")
                if not content:
                    return False
                entry = self._intake_candidate(
                    content,
                    confidence,
                    suggested_type=str(subject.get("suggested_type", "") or "episode"),
                    task=task,
                )
                return entry is not None
            return True

        entry_id = str(subject.get("entry_id", "") or "")
        if kind == KIND_CONTRADICTION:
            old_id = str(subject.get("old_id", "") or "")
            new_id = str(subject.get("new_id", "") or "")
            if action in ("promote", "keep"):
                # The newer claim wins: tombstone the older belief (the
                # curator's per-turn weakening is part of history).
                return bool(old_id) and bool(new_id) and self._store.supersede(old_id, new_id)
            if action == "replace":
                content = verdict.get("content", "")
                replacement = self._intake_candidate(
                    content, confidence, suggested_type="fact", task=task,
                )
                if replacement is None:
                    return False
                ok = True
                for loser in (old_id, new_id):
                    if loser and not self._store.supersede(loser, replacement.id):
                        ok = False
                return ok
            # demote/discard: the older belief wins -- move the newer claim
            # to the model's target (reversing the curator's guess if needed).
            if not new_id:
                return False
            return self._move_to(new_id, confidence, reason=reason)

        # KIND_GRAY_REVIEW: the node exists; the action names its fate.
        if not entry_id:
            return False
        if action == "replace":
            entry = self._store.get(entry_id)
            node_type = str(getattr(getattr(entry, "type", None), "value", "") or "fact")
            content = verdict.get("content", "")
            replacement = self._intake_candidate(
                content, confidence, suggested_type=node_type, task=task,
            )
            if replacement is None:
                return False
            return self._store.supersede(entry_id, replacement.id)
        if action == "keep":
            return True
        target = confidence
        return self._move_to(entry_id, target, reason=reason)

    def _publish_audit(self, task: ArbitrationTask, verdict: dict[str, Any]) -> None:
        """Announce one accepted verdict on the backbone (audit only)."""
        if self._bus is None:
            return
        subject = task.subject if isinstance(task.subject, dict) else {}
        # Ship the memory at stake (truncated) with the verdict: an Firmiana
        # report that cannot name *which* memory a call is about gives the
        # user nothing to act on.
        excerpt = ""
        for candidate in (
            subject.get("content"),
            subject.get("new_content"),
            subject.get("old_content"),
            subject.get("answer"),
            verdict.get("content"),
            verdict.get("statement"),
        ):
            text = " ".join(str(candidate or "").split())
            if text:
                excerpt = text[:140]
                break
        try:
            self._bus.publish(
                "arbitration_verdict",
                session_id=task.session_id,
                payload={
                    "task_id": task.task_id,
                    "kind": task.kind,
                    "action": verdict.get("action", ""),
                    "confidence": verdict.get("confidence", 0.0),
                    "reason": verdict.get("reason", ""),
                    "excerpt": excerpt,
                },
            )
        except Exception:
            logger.debug("[memdir.arbitration] audit publish failed", exc_info=True)

    # ------------------------------------------------------------------
    # Draining
    # ------------------------------------------------------------------

    def _subject_prompt(self, task: ArbitrationTask) -> str:
        """Render one task's subject into the user turn of the model call."""
        subject = task.subject
        if task.kind == KIND_GRAY_REVIEW:
            return (
                "A memory node sits in the undecided confidence band. Decide "
                "its fate.\n"
                f"Content: {subject.get('content', '')}\n"
                f"Type: {subject.get('type', '')}\n"
                f"Current confidence: {subject.get('confidence', 0.0)}\n"
                f"Access count: {subject.get('access_count', 0)}\n"
                "Answer with the JSON verdict only."
            )
        if task.kind == KIND_REPLAY:
            return (
                "A user statement scored just below the memory-entry threshold. "
                f"Measured significance: {subject.get('significance', 0.0)} "
                f"(entry band starts at {REPLAY_SIGNIFICANCE_LO}).\n"
                f"Statement: {subject.get('content', '')}\n"
                "Decide whether it is worth remembering, replacing with a "
                "cleaner statement, or forgetting. Answer with the JSON verdict only."
            )
        return (
            "Two memory nodes contradict each other. Decide which side wins.\n"
            f"Older belief (id={subject.get('old_id', '')}, "
            f"confidence={subject.get('old_confidence', 0.0)}): "
            f"{subject.get('old_content', '')}\n"
            f"Newer claim (id={subject.get('new_id', '')}, "
            f"confidence={subject.get('new_confidence', 0.0)}): "
            f"{subject.get('new_content', '')}\n"
            "promote/keep = the newer claim wins; demote/discard = the older "
            "belief stands; replace = neither is right. "
            "Answer with the JSON verdict only."
        )

    def _feedback_prompt(self, task: ArbitrationTask) -> str:
        """Render one explicit user rating into the user turn of the call."""
        subject = task.subject
        rating = str(subject.get("rating", "") or "")
        label = (
            "thumbs up (the user found this reply helpful)"
            if rating == "up"
            else "thumbs down (the user found this reply unhelpful)"
        )
        return (
            f"The user rated one assistant reply: {label}.\n"
            f"User request:\n{subject.get('prompt', '')}\n"
            f"Assistant reply:\n{subject.get('answer', '')}\n"
            "Decide what durable lesson to learn. Answer with the JSON verdict only."
        )

    def _distill_prompt(self, task: ArbitrationTask) -> str:
        """Render one mined hypothesis into the user turn of the model call."""
        subject = task.subject
        evidence = "\n".join(
            f"- {line}" for line in (subject.get("evidence") or [])
        )
        return (
            f"Pattern kind: {subject.get('kind_hint', 'profile')} "
            f"(statistical prior {subject.get('prior', 0.0)}).\n"
            f"Evidence:\n{evidence}\n"
            "Turn this pattern into one candidate belief about the user or "
            "the agent's own behaviour. Answer with the JSON verdict only."
        )

    def _curate_prompt(self, task: ArbitrationTask) -> str:
        """Render one curated cluster into the user turn of the model call."""
        subject = task.subject
        lines = []
        for index, entry in enumerate(subject.get("entries") or [], start=1):
            lines.append(
                f"{index}. [{entry.get('type', '')}] "
                f"(confidence {entry.get('confidence', 0.0)}) {entry.get('content', '')}"
            )
        hint = str(subject.get("hint", "") or "")
        hint_line = f"\nCluster hint: {hint}\n" if hint else "\n"
        return (
            "Memory node cluster (math-flagged as overlapping or fragmentary):\n"
            + "\n".join(lines)
            + hint_line
            + "Decide: are these ONE belief? If so write the merged statement "
            "(preserving every distinct detail). Answer with the JSON verdict only."
        )

    async def drain_async(self, limit: int | None = None) -> dict[str, int]:
        """Process up to ``limit`` pending tasks (async context).

        Each task gets one bounded model call through the injected
        ``submit_fn``; the answer passes the fail-closed math gate before any
        write.  Tasks whose verdict fails the gate are dropped -- the queue
        is the audit trail of what the model decided and what was refused.

        Returns:
            ``{"done": n, "dropped": n, "remaining": n}``.
        """
        cap = self._max_per_run if limit is None else max(1, int(limit))
        counters = {"done": 0, "dropped": 0, "remaining": 0}
        if self._submit_fn is None:
            # No model injected: the queue holds and pure math continues.
            counters["remaining"] = len(self._queue.pending())
            return counters
        tasks = self._queue.claim(cap)

        def release_from(index: int) -> None:
            for pending_task in tasks[index:]:
                self._queue.release(pending_task)

        for index, task in enumerate(tasks):
            task.attempts += 1
            is_distill = task.kind == KIND_DISTILL
            is_curate = task.kind == KIND_CURATE
            is_feedback = task.kind == KIND_FEEDBACK
            try:
                system_prompt = (
                    self._CURATE_SYSTEM_PROMPT
                    if is_curate
                    else (
                        self._DISTILL_SYSTEM_PROMPT
                        if is_distill
                        else (
                            self._FEEDBACK_SYSTEM_PROMPT
                            if is_feedback
                            else self._ARBITER_SYSTEM_PROMPT
                        )
                    )
                )
                messages = [{"role": "system", "content": system_prompt}]
                if is_curate:
                    user_prompt = self._curate_prompt(task)
                elif is_distill:
                    user_prompt = self._distill_prompt(task)
                elif is_feedback:
                    user_prompt = self._feedback_prompt(task)
                else:
                    user_prompt = self._subject_prompt(task)
                messages.append({"role": "user", "content": user_prompt})
                text = await self._submit_fn(
                    messages,
                    1024 if is_curate else (512 if is_feedback else (256 if is_distill else 96)),
                )
            except asyncio.CancelledError:
                release_from(index)
                raise
            except Exception:
                logger.warning(
                    "[memdir.arbitration] model call failed for task %s",
                    task.task_id, exc_info=True,
                )
                text = ""
            if not str(text or "").strip():
                # No model answered this window (backend absent or call
                # returned nothing): the task stays pending -- an unavailable
                # model must never read as a verdict.
                continue
            try:
                parsed = self._parse_verdict(text)
            except Exception:
                parsed = None
            try:
                if is_curate:
                    verdict = self._validate_curate(parsed)
                elif is_distill:
                    verdict = self._validate_distill(parsed)
                elif is_feedback:
                    verdict = self._validate_feedback(parsed)
                else:
                    verdict = self._validate_verdict(parsed)
            except Exception:
                verdict = None
            if verdict is None:
                self._queue.mark_dropped(task, "verdict failed the math gate")
                counters["dropped"] += 1
                continue
            # Cross-check (distill boundary band): the math gate can verify
            # shape, but only a second independent model look can verify the
            # JUDGMENT.  A boundary-confidence belief is admitted only when
            # two independent answers agree; the more conservative confidence
            # wins so agreement cannot inflate belief.
            if (
                is_distill
                and float(verdict.get("confidence", 0.0)) < _DISTILL_CROSSCHECK_HI
            ):
                try:
                    text2 = await self._submit_fn(messages, 256)
                except asyncio.CancelledError:
                    release_from(index)
                    raise
                except Exception:
                    logger.warning(
                        "[memdir.arbitration] cross-check call failed for task %s",
                        task.task_id, exc_info=True,
                    )
                    text2 = ""
                try:
                    verdict2 = self._validate_distill(self._parse_verdict(str(text2 or "")))
                except Exception:
                    verdict2 = None
                if verdict2 is None:
                    self._queue.mark_dropped(task, "cross-check failed to confirm")
                    counters["dropped"] += 1
                    continue
                conf1 = float(verdict.get("confidence", 0.0))
                conf2 = float(verdict2.get("confidence", 0.0))
                if abs(conf1 - conf2) > _DISTILL_CROSSCHECK_TOLERANCE:
                    self._queue.mark_dropped(task, "cross-check disagreement")
                    counters["dropped"] += 1
                    continue
                verdict = {
                    **verdict,
                    "confidence": round(min(conf1, conf2), 4),
                    "reason": str(verdict.get("reason", ""))[:280] + " (cross-checked x2)",
                }
            try:
                ok = self._write_back(task, verdict)
            except Exception:
                logger.warning(
                    "[memdir.arbitration] write-back failed for task %s",
                    task.task_id, exc_info=True,
                )
                ok = False
            if ok:
                self._queue.mark_done(task, verdict)
                self._publish_audit(task, verdict)
                counters["done"] += 1
            else:
                self._queue.mark_dropped(task, "write-back refused")
                counters["dropped"] += 1
        release_from(0)
        counters["remaining"] = len(self._queue.pending())
        return counters

    def drain(self, limit: int | None = None) -> dict[str, int]:
        """Sync wrapper around :meth:`drain_async` for daemon threads.

        Safe to call from a thread with no running event loop (the nightly
        consolidator).  When a loop is already running in this thread the
        drain is scheduled on it instead of blocking.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.drain_async(limit))
        # A loop is already running here: do not block it -- schedule instead.
        return {"done": 0, "dropped": 0, "remaining": len(self._queue.pending())}


def make_arbitration_scorer(backend_getter: Callable[[], Any]) -> Callable[..., Any]:
    """Build the injected ``submit_fn`` from a backend getter.

    The getter is resolved at call time (not construction time), so wiring
    can install the funnel before the active backend exists.  The clone is
    thinking-disabled and the call is bounded and non-streaming -- the same
    shape as the significance judge's model verifier.

    Args:
        backend_getter: ``() -> backend`` resolving the active backend.

    Returns:
        An async ``(messages, max_tokens) -> str`` callable.
    """
    from encre.utils.backend_clone import thinking_off_clone

    async def submit_fn(messages: list[dict[str, str]], max_tokens: int = 96) -> str:
        # The evolution model (hot-read): the funnel's model-assisted
        # decisions run on the user-designated model; an unset value falls
        # back to the first enabled model, never to the active session.
        evolution_model = ""
        try:
            from encre.memdir.consolidation import resolve_evolution_model

            evolution_model = resolve_evolution_model("evolution_model")
        except Exception:
            evolution_model = ""
        if not evolution_model:
            return ""
        scorer = thinking_off_clone(backend_getter(), model=evolution_model)
        if scorer is None:
            return ""
        from encre.model_gateway import ModelGateway

        return await ModelGateway(scorer).complete(messages, max_tokens=max_tokens)

    return submit_fn
