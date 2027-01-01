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


import asyncio
from collections.abc import Callable
from typing import Any
from encre.memdir.judgment import REPLAY_SIGNIFICANCE_LO

from ._arbitration_common import (
    KIND_CURATE as KIND_CURATE,
    KIND_DISTILL as KIND_DISTILL,
    KIND_FEEDBACK as KIND_FEEDBACK,
    KIND_GRAY_REVIEW as KIND_GRAY_REVIEW,
    KIND_REPLAY as KIND_REPLAY,
    _DISTILL_CROSSCHECK_HI as _DISTILL_CROSSCHECK_HI,
    _DISTILL_CROSSCHECK_TOLERANCE as _DISTILL_CROSSCHECK_TOLERANCE,
    logger as logger,
)
from ._arbitration_queue import ArbitrationTask as ArbitrationTask


class _ArbitrationDrainMixin:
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

    def _distill_prompt(self, task: ArbitrationTask) -> str:
        """Render one mined hypothesis into the user turn of the model call."""
        subject = task.subject
        evidence = "\n".join(f"- {line}" for line in (subject.get("evidence") or []))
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
                    "model call failed for task %s",
                    task.task_id,
                    exc_info=True,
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
                    verdict = self._validate_curate(parsed, authoritative=True)
                elif is_distill:
                    verdict = self._validate_distill(parsed, authoritative=True)
                elif is_feedback:
                    verdict = self._validate_feedback(parsed, authoritative=True)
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
            if is_distill and float(verdict.get("confidence", 0.0)) < _DISTILL_CROSSCHECK_HI:
                try:
                    text2 = await self._submit_fn(messages, 256)
                except asyncio.CancelledError:
                    release_from(index)
                    raise
                except Exception:
                    logger.warning(
                        "cross-check call failed for task %s",
                        task.task_id,
                        exc_info=True,
                    )
                    text2 = ""
                try:
                    verdict2 = self._validate_distill(
                        self._parse_verdict(str(text2 or "")), authoritative=True
                    )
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
                    "write-back failed for task %s",
                    task.task_id,
                    exc_info=True,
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

        Safe to call from a thread with no running event loop (the periodic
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
        # The decision model (hot-read): the funnel's model-assisted
        # decisions run on the user-designated judgment model; an unset value
        # follows the execution model, then the first enabled model, never the
        # active session.
        decision_model = ""
        try:
            from encre.memdir.consolidation import resolve_evolution_model

            decision_model = resolve_evolution_model("decision_model")
        except Exception:
            decision_model = ""
        if not decision_model:
            return ""
        scorer = thinking_off_clone(backend_getter(), model=decision_model)
        if scorer is None:
            return ""
        from encre.model_gateway import ModelGateway

        return await ModelGateway(scorer).complete(messages, max_tokens=max_tokens)

    return submit_fn
