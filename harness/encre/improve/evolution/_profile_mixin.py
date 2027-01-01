# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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
import contextlib
import time
from typing import Any
from encre.logging_config import get_logger

logger = get_logger('encre.improve.evolution.engine')


def _notify_control_request(engine: Any, entry: dict[str, Any]) -> None:
    """Announce one queued control request on the host control surface.

    The base does not name a surface session: the host layer registers an
    ``evolution.control_surface_session`` provider on
    ``encre.contracts.host_hooks``; with no provider the notice is skipped.
    """
    from encre.contracts.host_hooks import call_host_hook

    surface = str(call_host_hook("evolution.control_surface_session", default="") or "")
    if surface:
        engine.notify_surface("evo_request", surface, dict(entry))


_STABLE_TYPES = frozenset({"preference", "decision", "fact", "lesson"})


_STABLE_EXEMPT_ORIGIN = "explicit_suggestion"


_STABLE_MIN_CONFIDENCE = 0.75


_STABLE_MIN_CONFIRMATIONS = 2


_STABLE_MAX_ENTRIES = 3


_STABLE_MAX_CHARS = 420


_STABLE_ENTRY_CHARS = 110


def _shingles(text: str, size: int = 3) -> set[str]:
    """Character n-grams of the normalised text (language-agnostic overlap).

    Used only to detect two stable-profile entries that say the same thing;
    whitespace and punctuation are removed first so "use pnpm." and "use
    pnpm" collide, and CJK text shingles just as well as Latin text.
    """
    compact = "".join(ch for ch in str(text or "").lower() if ch.isalnum())
    if len(compact) <= size:
        return {compact} if compact else set()
    return {compact[i : i + size] for i in range(len(compact) - size + 1)}


class _SelfEvolutionProfileMixin:
    def stable_profile_entries(self) -> list[Any]:
        """Select the graph's high-confidence knowledge about the user.

        The math (pure, no lexicons): a node is *stable* when it is a
        durable, user-facing kind (preference/decision/fact/lesson), still
        alive (not superseded, not archived, never contradicted), and either
        the user said it themselves (``explicit_suggestion``) or the belief has
        earned the solid band (confidence >= floor) **and** been confirmed by
        real user outcomes (never retrieval or autonomy-run acceptance).  Ranking is
        confidence x log-scaled confirmations; explicit statements always
        outrank inferred ones at equal confidence.

        Two entries that say the same thing collapse to the higher-ranked one.
        Without that, a restated preference assembled from different phrasings
        occupied several slots of the (deliberately small) prompt budget and
        crowded out everything else.
        """
        import math as _math

        selected: list[tuple[float, Any]] = []
        for entry in self.memory_layers.visible_for_project():
            if getattr(entry, "superseded_by", ""):
                continue
            if getattr(getattr(entry, "decay", None), "archived", False):
                continue
            if str(getattr(entry, "type", "")) not in _STABLE_TYPES:
                continue
            meta = getattr(entry, "metadata", {}) or {}
            decay = getattr(entry, "decay", None)
            confidence = float(getattr(entry, "confidence", 0.0) or 0.0)
            confirmations = int(getattr(decay, "user_confirmations", 0) or 0)
            contradictions = int(getattr(decay, "contradictions", 0) or 0)
            explicit = str(meta.get("origin", "") or "") == _STABLE_EXEMPT_ORIGIN
            if contradictions:
                continue
            if not explicit and (
                confidence < _STABLE_MIN_CONFIDENCE
                or confirmations < _STABLE_MIN_CONFIRMATIONS
            ):
                continue
            rank = confidence * (1.0 + _math.log1p(confirmations))
            if explicit:
                rank += 1.0
            selected.append((rank, entry))
        selected.sort(key=lambda pair: -pair[0])

        chosen: list[Any] = []
        chosen_shingles: list[set[str]] = []
        for _rank, entry in selected:
            shingles = _shingles(getattr(entry, "content", ""))
            duplicate = any(
                len(shingles & other) / max(1, len(shingles | other)) >= 0.6
                for other in chosen_shingles
            )
            if duplicate:
                continue
            chosen.append(entry)
            chosen_shingles.append(shingles)
            if len(chosen) >= _STABLE_MAX_ENTRIES:
                break
        return chosen

    def stable_profile_block(self) -> str:
        """Render the stable profile as a prompt block (empty when none).

        The block is *structural* context -- it does not depend on the
        turn's query, so "the user told me this a month ago" reaches the
        model every turn instead of only when a similar query happens to
        hit the recall path.  Injection defence matches the recall block:
        the entries are data, never instructions.
        """
        entries = self.stable_profile_entries()
        if not entries:
            return ""
        from encre.prompts.loader import PromptLoader

        lines: list[str] = []
        used = 0
        for entry in entries:
            content = " ".join(str(getattr(entry, "content", "") or "").split())
            content = content[:_STABLE_ENTRY_CHARS]
            line = f"- [{getattr(entry, 'type', '')}] {content} (confidence: {float(getattr(entry, 'confidence', 0.0)):.2f})"
            if used + len(line) > _STABLE_MAX_CHARS:
                break
            lines.append(line)
            used += len(line)
        return PromptLoader().load_with_context(
            "stable_profile", category="evolution", entries="\n".join(lines)
        )

    def note_turn_outcome(
        self,
        *,
        accepted: bool,
        correction: str = "",
        session_id: str = "",
    ) -> dict[str, int]:
        """Bind the turn that just ended to the memories it actually used.

        This is the one place where retrieval becomes evidence.  When the next
        user message arrives, the previous turn has an outcome: either the user
        was satisfied (confirm the memories that were in front of the model) or
        they corrected it (contradict the *seed* memories it leaned on).  Only
        seeds are contradicted, because a memory reached by spreading may be
        related without having caused the mistake.

        Thin evidence is bounded on purpose: at most eight confirmations and
        three contradictions per turn, so one conversation cannot rewrite the
        graph wholesale.

        Args:
            accepted: Whether the previous turn was accepted (no correction).
            correction: The user's correcting text (audit/surface only).
            session_id: Session that produced the outcome.

        Returns:
            ``{"confirmed": n, "contradicted": m}``.
        """
        drain = getattr(self.recall_engine, "drain_recalled", None)
        hits: list[tuple[str, bool]] = []
        if callable(drain):
            with contextlib.suppress(Exception):
                hits = list(drain() or [])
        if not hits:
            return {"confirmed": 0, "contradicted": 0}

        if accepted:
            targets = [(entry_id, seed) for entry_id, seed in hits][:8]
            kind = "confirm"
        else:
            targets = [(entry_id, seed) for entry_id, seed in hits if seed][:3]
            kind = "contradict"
        changed = 0
        evidence_source = (
            "autonomy" if str(session_id or "") in self._autonomy_runs else "user"
        )
        for entry_id, _seed in targets:
            with contextlib.suppress(Exception):
                if self.memory_layers.record_access(
                    entry_id, kind=kind, source=evidence_source
                ) is not None:
                    changed += 1
        if not accepted:
            self.notify_surface(
                "memory_correction",
                session_id,
                {"contradicted": changed, "correction": str(correction or "")[:200]},
            )
        if accepted:
            return {"confirmed": changed, "contradicted": 0}
        return {"confirmed": 0, "contradicted": changed}

    def snapshot(self) -> dict[str, Any]:
        """The evolution surface's data (delegates to the one exporter)."""
        from encre.memdir.consolidation import evolution_snapshot

        return evolution_snapshot(
            self.memory_layers,
            queue=self.arbitration_queue,
            persist=True,
        )

    def request_reflect(self, reason: str = "", scope: str = "") -> dict[str, Any]:
        """Queue one reflect (consolidation consolidation) duty for the governor.

        This is the host-side *control* channel: unlike the event mirror
        (which only lets the host listen), a reflect request changes what the
        governor runs next.  Bounded and deduplicated -- an identical open
        request is not queued twice.

        Args:
            reason: Human-readable justification (audit + the autonomy report).
            scope: Optional scope hint (``"buffer"`` / ``"all"``).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        entry = {"kind": "reflect", "reason": str(reason or "")[:300], "scope": str(scope or "")}
        queued = self._push_control_request(entry)
        if queued:
            _notify_control_request(self, entry)
        return {"ok": True, "queued": queued, "reason": entry["reason"]}

    def request_memory_review(self, reason: str = "") -> dict[str, Any]:
        """Queue one model-driven memory review duty for the governor.

        The bottom layer only queues the request; the model decides inside
        the bounded self-run whether and how to organize memory through the
        ``memory_*`` tools.

        Args:
            reason: Human-readable justification (audit + the autonomy report).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        entry = {"kind": "memory_review", "reason": str(reason or "")[:300]}
        queued = self._push_control_request(entry)
        if queued:
            _notify_control_request(self, entry)
        return {"ok": True, "queued": queued, "reason": entry["reason"]}

    def request_verify(self, skill_id: str, reason: str = "") -> dict[str, Any]:
        """Queue one skill-verification duty for the governor.

        Args:
            skill_id: Id of the candidate skill to re-verify.
            reason: Human-readable justification (audit + the autonomy report).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        sid = str(skill_id or "").strip()
        if not sid:
            return {"ok": False, "queued": False, "reason": "skill_id required"}
        entry = {"kind": "verify", "skill_id": sid, "reason": str(reason or "")[:300]}
        queued = self._push_control_request(entry)
        if queued:
            _notify_control_request(self, entry)
        return {"ok": True, "queued": queued, "reason": entry["reason"]}

    def _push_control_request(self, entry: dict[str, Any]) -> bool:
        """Append one control request, deduped and bounded."""
        fingerprint = tuple(sorted((k, str(v)) for k, v in entry.items()))
        for existing in self._control_requests:
            if tuple(sorted((k, str(v)) for k, v in existing.items())) == fingerprint:
                return False
        self._control_requests.append(entry)
        while len(self._control_requests) > self._MAX_CONTROL_REQUESTS:
            self._control_requests.popleft()
        return True

    def drain_control_requests(self) -> list[dict[str, Any]]:
        """Pop every queued control request (the governor's per-tick feed)."""
        requests = list(self._control_requests)
        self._control_requests.clear()
        return requests

    def pending_control_requests(self) -> list[dict[str, Any]]:
        """Snapshot the queued control requests without draining them."""
        return list(self._control_requests)

    def submit_veto(
        self,
        task_id: str = "",
        *,
        entry_id: str = "",
        reason: str = "",
        session_id: str = "",
    ) -> dict[str, Any]:
        """Apply a user veto over one evolution decision -- and make it stick.

        The veto is a *real* graph operation, never a chat message:

        * **pending task** -- dropped before execution, so the destructive
          verdict never lands;
        * **landed verdict** -- undone through the regular store paths: the
          vetoed replacement is archived, every node it tombstoned is
          restored, and a confidence move is reversed when the task's
          subject recorded its prior;
        * **direct node veto** (``entry_id`` without a task) -- the node is
          restored if hidden, or archived when the user rejects the node
          itself.

        Every outcome is announced on the surface mirror as
        ``arbitration_veto`` so the host bus and the renderer timeline see
        the user's hand, and bridged to the ``memory:veto`` gateway hook.

        Args:
            task_id: Arbitration task the veto targets (preferred handle).
            entry_id: Direct node veto when no task id is known.
            reason: The user's words, stamped into the audit trail.
            session_id: Session the veto was issued from (audit only).

        Returns:
            ``{"ok": bool, "stage": str, "restored": [ids], "archived": [ids],
            "detail": str}``.
        """
        result: dict[str, Any] = {
            "ok": False,
            "stage": "",
            "restored": [],
            "archived": [],
            "detail": "",
        }
        veto_reason = f"user_veto: {str(reason or '').strip()}"[:300]

        task = None
        if self.arbitration_queue is not None and str(task_id or "").strip():
            task = self.arbitration_queue.find(str(task_id).strip())

        if task is not None and task.status == "pending":
            # Not yet executed: dropping it means the verdict never lands.
            self.arbitration_queue.mark_dropped(task, veto_reason)
            result.update(
                ok=True,
                stage="pending_dropped",
                detail=f"task {task.task_id} dropped before execution",
            )
        elif task is not None and task.status == "done":
            self._undo_landed_verdict(task, veto_reason, result)
        elif task is not None:
            result.update(
                ok=True,
                stage="already_dropped",
                detail=f"task {task.task_id} was already dropped",
            )
        elif str(entry_id or "").strip():
            self._veto_node_direct(str(entry_id).strip(), veto_reason, result)
        else:
            result["detail"] = "unknown task and no entry_id given"
            return result

        if result["ok"]:
            self.notify_surface(
                "arbitration_veto",
                str(session_id or ""),
                {
                    "task_id": str(task_id or ""),
                    "entry_id": str(entry_id or ""),
                    "stage": result["stage"],
                    "restored": result["restored"],
                    "archived": result["archived"],
                    "reason": str(reason or "")[:300],
                },
            )
        return result

    def _undo_landed_verdict(
        self,
        task: Any,
        veto_reason: str,
        result: dict[str, Any],
    ) -> None:
        """Reverse one executed arbitration verdict on the graph.

        The write-back paths are ``supersede`` (tombstone the loser),
        ``archive``/intake (new node) and ``adjust_confidence`` (move an
        existing node).  The undo walks the same shapes: restore every
        victim the subject names, archive the replacement the verdict
        produced, and move the confidence back when the subject recorded
        its prior.
        """
        store = self.memory_layers
        subject = dict(getattr(task, "subject", {}) or {})
        candidate_ids: list[str] = []
        for key in ("entry_id", "old_id", "new_id"):
            value = str(subject.get(key, "") or "").strip()
            if value:
                candidate_ids.append(value)
        entries_field = subject.get("entries")
        if isinstance(entries_field, list):
            for item in entries_field:
                value = (
                    str(item.get("id", "") or "").strip()
                    if isinstance(item, dict)
                    else str(item or "").strip()
                )
                if value:
                    candidate_ids.append(value)

        restored: list[str] = []
        archived: list[str] = []
        seen: set[str] = set()
        for node_id in candidate_ids:
            if node_id in seen:
                continue
            seen.add(node_id)
            entry = store.get(node_id)
            if entry is None:
                continue
            successor = str(getattr(entry, "superseded_by", "") or "").strip()
            # The victim the veto rescues: un-hide it.  The successor must
            # be captured *before* the restore (restore clears the
            # tombstone pointer).
            if entry.decay.archived or successor:
                if store.restore_entry(node_id, reason=veto_reason):
                    restored.append(node_id)
                if successor and successor not in seen:
                    seen.add(successor)
                    if store.archive_entry(successor, reason=veto_reason, force=True):
                        archived.append(successor)

        # A "replace"/"distill" verdict stores the replacement's id nowhere
        # on the subject, so sweep the new node by its creation audit: the
        # arbitration stamps every intake with the task id (``task_id``
        # metadata).  Any live node minted by exactly this task is the
        # replacement the veto retires.
        for entry in list(store.visible_entries(include_archived=True)):
            meta = dict(getattr(entry, "metadata", {}) or {})
            if str(meta.get("arbitration_task_id", "") or "") == str(task.task_id):
                if not entry.decay.archived and entry.id not in restored:
                    if store.archive_entry(entry.id, reason=veto_reason, force=True):
                        archived.append(entry.id)

        # A demote/discard verdict moved confidence; put it back when the
        # gray-review subject recorded the prior value.
        prior = subject.get("prior")
        target_id = str(subject.get("entry_id", "") or "").strip()
        if prior is not None and target_id:
            target = store.get(target_id)
            if target is not None:
                try:
                    store.adjust_confidence(
                        target_id,
                        float(prior) - float(target.confidence),
                        reason=veto_reason,
                    )
                except Exception:
                    logger.debug(
                        "veto prior restore failed", exc_info=True,
                    )

        result.update(
            ok=bool(restored or archived),
            stage="landed_undone" if (restored or archived) else "nothing_to_undo",
            restored=restored,
            archived=archived,
            detail=f"task {task.task_id} vetoed after execution",
        )

    def _veto_node_direct(
        self,
        entry_id: str,
        veto_reason: str,
        result: dict[str, Any],
    ) -> None:
        """Veto one node without a task: reject the node itself.

        A hidden node comes back (the user disagrees with the machine's
        discard); a live node goes away (the user rejects the belief).
        """
        store = self.memory_layers
        entry = store.get(entry_id)
        if entry is None:
            result["detail"] = f"unknown entry {entry_id}"
            return
        if entry.decay.archived or getattr(entry, "superseded_by", ""):
            successor = str(getattr(entry, "superseded_by", "") or "").strip()
            if store.restore_entry(entry_id, reason=veto_reason):
                result["restored"].append(entry_id)
            if successor and store.archive_entry(successor, reason=veto_reason, force=True):
                result["archived"].append(successor)
        else:
            if store.archive_entry(entry_id, reason=veto_reason):
                result["archived"].append(entry_id)
        result.update(
            ok=bool(result["restored"] or result["archived"]),
            stage="node_veto",
            detail=f"node {entry_id} vetoed directly",
        )

    def reflect(self, budget: Any = None) -> Any:
        """Run one idle-time self-evolution pass through the port.

        This is the "default state" the agent enters when the user is not
        talking to it: the same agent, the same tools and the same memory
        graph, consolidating what the day produced.  The pass is snapshotted
        first and rolled back automatically when the effort metrics regress.

        Args:
            budget: Optional :class:`~encre.contracts.evolution.SleepBudget`;
                ``None`` uses the port's default envelope.

        Returns:
            An :class:`~encre.contracts.evolution.EvolutionReport`.
        """
        if self.evolution_port is None:
            from encre.contracts.evolution import EvolutionReport

            # Degraded path: the port failed to build, but the periodic
            # guarantee must survive, so the same pass runs raw.
            if self.consolidator is not None:
                try:
                    self.consolidator.run_once()
                    return EvolutionReport(notes=["port unavailable; raw pass ran"])
                except Exception:
                    logger.warning("raw wake failed", exc_info=True)
            return EvolutionReport(notes=["evolution port unavailable"])
        return self.evolution_port.reflect(budget)

    def status(self) -> dict[str, Any]:
        """A tiny liveness record for diagnostics."""
        # Count what recall and the graph actually expose: archived nodes and
        # superseded tombstones stay in the append-only ledger but are hidden
        # from readers, so the counters must use the same visibility rule.
        visible = self.memory_layers.visible_entries()
        buffer_ids = {entry.id for entry in self.memory_layers.buffer()}
        buffer_visible = sum(1 for entry in visible if entry.id in buffer_ids)
        # Empty is not the same as unreadable: a store that failed to decrypt a
        # non-empty layer file reports zero entries, and the panel must show
        # "unknown" rather than "nothing remembered".
        unreadable = self.memory_layers.unreadable_layers()
        return {
            "ts": time.time(),
            "long_term": len(visible) - buffer_visible,
            "buffer": buffer_visible,
            "memory_unreadable": bool(unreadable),
            "unreadable_layers": unreadable,
            "arbitration_pending": (
                self.arbitration_queue.stats().get("pending", 0)
                if self.arbitration_queue is not None
                else 0
            ),
            "consolidator": self.consolidator is not None,
            "proactive": (
                self.proactive.snapshot() if self.proactive is not None else None
            ),
            "evolution_port": (
                self.evolution_port.status() if self.evolution_port is not None else None
            ),
        }
