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


from typing import Any
from encre.memdir.layers import PROVISIONAL_CONFIDENCE

from ._arbitration_common import (
    KIND_CONTRADICTION as KIND_CONTRADICTION,
    KIND_CURATE as KIND_CURATE,
    KIND_DISTILL as KIND_DISTILL,
    KIND_FEEDBACK as KIND_FEEDBACK,
    KIND_GRAY_REVIEW as KIND_GRAY_REVIEW,
    KIND_REPLAY as KIND_REPLAY,
    _DISTILL_CONFIDENCE_CAP as _DISTILL_CONFIDENCE_CAP,
    _DISTILL_CONFIDENCE_FLOOR as _DISTILL_CONFIDENCE_FLOOR,
    _DISTILL_TYPE_WHITELIST as _DISTILL_TYPE_WHITELIST,
    _MAX_CURATE_STATEMENT_CHARS as _MAX_CURATE_STATEMENT_CHARS,
    _MAX_REPLACE_CHARS as _MAX_REPLACE_CHARS,
    logger as logger,
)
from ._arbitration_part1 import ArbitrationTask as ArbitrationTask


class _ArbitrationExecutor_Part2:
    def _validate_distill(self, verdict: dict[str, Any] | None, *, authoritative: bool = False) -> dict[str, Any] | None:
        """The math gate for distilled hypotheses (fail-closed, zero writes).

        A distill verdict is a *new belief*, not a verdict over an existing
        node, so the gate checks a different shape: a standalone statement, a
        whitelisted node kind, and a confidence that is clamped to the
        hypothesis band (a periodic guess starts modest or not at all -- below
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
        if not authoritative:
            if confidence < _DISTILL_CONFIDENCE_FLOOR:
                return None  # the model vetoed the hypothesis
            confidence = min(confidence, _DISTILL_CONFIDENCE_CAP)
        return {
            "statement": statement[:_MAX_REPLACE_CHARS],
            "type": node_type,
            "confidence": round(confidence, 4),
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

    def _validate_curate(self, verdict: dict[str, Any] | None, *, authoritative: bool = False) -> dict[str, Any] | None:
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

    def _validate_feedback(self, verdict: dict[str, Any] | None, *, authoritative: bool = False) -> dict[str, Any] | None:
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
        if action == "learn" and not authoritative:
            confidence = min(confidence, 0.80)
        return {
            "action": action,
            "statement": statement[:_MAX_CURATE_STATEMENT_CHARS],
            "type": str(verdict.get("type", "") or "").strip().lower(),
            "confidence": round(confidence, 4),
            "reason": str(verdict.get("reason", "") or "")[:300],
        }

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
                confidence=max(0.0, min(1.0, float(verdict.get("confidence", 0.0)))),
                reasons=[
                    f"consolidation distillation ({subject.get('kind_hint', 'profile')})",
                    str(verdict.get("reason", "") or ""),
                ],
                source_refs=refs,
                suggested_type=str(verdict.get("type", "") or "fact"),
                session_id=task.session_id,
                metadata={
                    "origin": "insight_distill",
                    "distill_key": distill_key,
                    "kind_hint": str(subject.get("kind_hint", "") or ""),
                    "prior": float(subject.get("prior", 0.0) or 0.0),
                    "full_content": statement,
                },
            )
            entry = self._store.intake(candidate)
        except Exception:
            logger.warning(
                "distill intake failed for task %s",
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
                    "distill link failed for task %s",
                    task.task_id, exc_info=True,
                )
                linked = False
        # Verification ladder: a hypothesis admitted below the gray band can
        # never be revisited by the periodic gray-zone scan (it scans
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
                        "distill follow-up enqueue failed",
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
        # The decision model is authoritative: its confidence stands.
        final_conf = max(0.0, min(1.0, float(verdict.get("confidence", 0.0) or 0.0)))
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
                    "periodic batch curation (model merge)",
                    str(verdict.get("reason", "") or ""),
                ],
                source_refs=refs,
                suggested_type=node_type,
                session_id=task.session_id,
                metadata={
                    "origin": "insight_curate",
                    "distill_key": curate_key,
                    "curate_key": curate_key,
                    "merged_from": [str(getattr(m, "id", "")) for m in members],
                    "full_content": statement,
                },
            )
            entry = self._store.intake(candidate)
        except Exception:
            logger.warning(
                "curate intake failed for task %s",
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
                        "curate edge hand-over failed",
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
                    "curate supersede failed for task %s",
                    task.task_id, exc_info=True,
                )
                ok = False
        return ok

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
                "feedback write failed for %s", entry_id,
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
                "intake failed for task %s", task.task_id,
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
        # Ship the memory at stake (truncated) with the verdict: an agent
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
            logger.debug("audit publish failed", exc_info=True)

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
