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


import hashlib
import json
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from encre.storage.io import append_jsonl, read_jsonl
from encre.storage.keys import storage_key
from typing import TYPE_CHECKING

from ._arbitration_common import (
    ARBITRATION_MAX_PENDING as ARBITRATION_MAX_PENDING,
    KIND_CONTRADICTION as KIND_CONTRADICTION,
    KIND_CURATE as KIND_CURATE,
    KIND_DISTILL as KIND_DISTILL,
    KIND_FEEDBACK as KIND_FEEDBACK,
    KIND_GRAY_REVIEW as KIND_GRAY_REVIEW,
    KIND_REPLAY as KIND_REPLAY,
    VERDICT_ACTIONS as VERDICT_ACTIONS,
    _ACTION_TARGET_DEFAULTS as _ACTION_TARGET_DEFAULTS,
    _CURATE_ENTRY_CHARS as _CURATE_ENTRY_CHARS,
    _MAX_REPLACE_CHARS as _MAX_REPLACE_CHARS,
    logger as logger,
)

if TYPE_CHECKING:
    from .arbitration import ArbitrationQueue as ArbitrationQueue


def _has_distill_key(store: Any, distill_key: str) -> bool:
    """True when *store* already holds a node stamped with ``distill_key``."""
    for entry in store.long_term():
        meta = getattr(entry, "metadata", {}) or {}
        if str(meta.get("distill_key", "") or "") == distill_key:
            return True
    return False


def _arbitration_path() -> str:
    """Logical key of the append-only arbitration ledger (ciphertext at rest)."""
    return storage_key("memory", "evolution", "arbitration.jsonl")


def _subject_fingerprint(subject: dict[str, Any]) -> str:
    """Stable dedupe fingerprint over the subject's identity fields.

    Producer doors use different identity carriers: the arbiter doors
    address existing nodes (``entry_id`` / ``old_id`` / ``new_id``), the
    consolidation doors carry idempotency keys (``distill_key`` / ``curate_key``).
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


class _ArbitrationQueue_Part1:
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
            logger.warning("failed to read ledger", exc_info=True)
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
                "failed to persist task %s", task.task_id,
                exc_info=True,
            )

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
                    "queue full; refusing task kind=%s", kind,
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
        """Producer door for the insight miner's mined hypotheses.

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
        """Producer door for the periodic batch-curation pass.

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


class _ArbitrationExecutor_Part1:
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

    def _find_distilled(self, distill_key: str) -> bool:
        """True when a node carrying this ``distill_key`` already exists."""
        return _has_distill_key(self._store, distill_key)
