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

"""The Firmiana governor: the ONE heartbeat of the self-evolution system.

Before the governor there were four uncoordinated triggers -- the loop's
autonomy heartbeat, the dream's timer thread, the Firmiana memory-followup poll
and the core ``CommitmentWatcher`` scan loop -- each with its own cadence,
its own gates and its own partial view of the graph.  The governor replaces
all of them: it is the process-level scheduler Firmiana owns, and every idle-time
duty (autonomy self-run, dream consolidation, commitment surfacing, skill
verification) flows through exactly one tick.

Priority order per tick (the user always wins):

1. **Control-plane requests** -- reflect / verify duties Firmiana or the user
   explicitly asked for (the engine's request queue).  Honored even while a
   user turn runs, but executed only when no turn is in flight so the
   request can never interleave with live conversation.
2. **Commitment scan** -- one pass over due commitments; the stage
   bookkeeping lives here (write-before-announce, so a crash can skip one
   voice, never spam).  Consumers ride the surface mirror: the Firmiana trigger
   bus voices the reminder (gated), the core watcher dispatches the wake.
3. **Dream window** -- :meth:`NightlyConsolidator.maybe_run` carries its
   own nightly-floor and idle-drive gating; the governor only provides the
   clock.
4. **Autonomy duty** -- the proactive governor's pure-math plan (idle gate,
   budget gate, EWMA admission, duty selection) executed through the one
   delegation path in ``AgentMode.IDLE``.

Isolation: self-runs go through the delegation engine as isolated child
loops with a per-request ``AgentMode.IDLE`` override -- user-initiated
turns share none of this path, none of its failure modes and none of its
tool budget.  The governor yields whenever any live loop reports a turn in
flight.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Any

from encre.capabilities.fs import write_text
from encre.improve.autonomy.bus import (
    FIRMIANA_SESSION_ID,
    emit_firmiana_report,
    get_firmiana_authority,
)
from encre.logging_config import get_logger
from encre.time_format import local_day_key

logger = get_logger(__name__)

__all__ = ["AutonomyGovernor", "get_shared_autonomy_governor"]

#: Minimum seconds between commitment scans (matches the old watcher's
#: cadence; the governor tick itself is coarser).
_COMMITMENT_SCAN_MIN_INTERVAL = 60.0

#: Self-run records kept in the Firmiana work log (newest last, persisted).
_MAX_RUN_LOG = 100

#: Work-log kinds that are Firmiana actions rather than autonomous runs.
_NON_AUTONOMY_RUN_KINDS = frozenset({"wake", "speak", "task", "verify"})

#: The Firmiana scope that authorizes each kind of autonomous plan.  A plan
#: whose scope is revoked is denied (and audited) instead of silently run.
_PLAN_SCOPES: dict[str, str] = {
    "memory_groom": "memory",
    "commitment": "proactive",
    "self_directed": "proactive",
}


class AutonomyGovernor:
    """The single scheduler of every idle-time evolution duty.

    Args:
        engine: The shared :class:`~encre.improve.evolution.engine.
            SelfEvolutionEngine` (owns memory, the dream, the funnel and
            the proactive math governor).
    """

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        self._task: asyncio.Task[None] | None = None
        self._stop: asyncio.Event | None = None
        self._last_commitment_scan = 0.0
        self._skill_verifiers: list[Any] = []
        # Product-layer bridge used by Firmiana to create real scheduled
        # tasks; wired by the gateway to the automation scheduler.
        self._task_creator: Any = None
        # Round-robin cursor over execution hosts, so several live
        # workspaces take turns instead of the newest one starving the rest.
        self._loop_cursor = 0
        self._runs: deque[dict[str, Any]] = deque(maxlen=_MAX_RUN_LOG)
        self._load_runs()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def ensure_started(self) -> None:
        """Start the heartbeat task on the running event loop (idempotent).

        Called from loop contexts (agent construction, turn end) where an
        asyncio loop is guaranteed to exist.  Without a running loop the
        call is a no-op -- the next bind retries.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._task is not None and not self._task.done():
            return
        self._stop = asyncio.Event()
        self._task = asyncio.get_running_loop().create_task(self._heartbeat())
        logger.info("[autonomy.governor] heartbeat started")

    async def stop(self) -> None:
        """Stop the heartbeat (cooperative; safe to call twice)."""
        event = self._stop
        task = self._task
        self._task = None
        if event is not None:
            event.set()
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception) as exc:
                logger.debug("[autonomy.governor] background task ended: %s", exc)

    def status(self) -> dict[str, Any]:
        """A tiny liveness record for the manage tool and the desktop card."""
        task = self._task
        proactive = getattr(self._engine, "proactive", None)
        today = local_day_key()
        runs_today = 0
        for item in self._runs:
            if str(item.get("kind") or "") in _NON_AUTONOMY_RUN_KINDS:
                continue
            try:
                stamp = float(item.get("at") or 0.0)
            except (TypeError, ValueError):
                continue
            if stamp > 0 and local_day_key(stamp) == today:
                runs_today += 1
        return {
            "running": bool(task is not None and not task.done()),
            "live_loops": len(self._live_loops()),
            "tick_seconds": getattr(proactive, "tick_seconds", None),
            "last_commitment_scan": self._last_commitment_scan,
            "skill_verifiers": len(self._skill_verifiers),
            "today": today,
            "autonomy_runs_today": runs_today,
            "runs": list(self._runs),
        }

    # ------------------------------------------------------------------
    # Firmiana wake / duty control (product layer -> one evolution system)
    # ------------------------------------------------------------------

    def wake_firmiana(
        self,
        *,
        reason: str = "",
        source: str = "wake_word",
        session_id: str = FIRMIANA_SESSION_ID,
    ) -> dict[str, Any]:
        """Wake Firmiana: queue a model-driven memory review.

        The wake is a real control request on the shared evolution engine, not
        a chat message.  The bottom layer never edits memory on its own: it
        only queues a review self-run where the model decides whether and how
        to use the ``memory_*`` tools.  Requires the ``memory`` grant; refused
        wakes are audited.
        """
        authority = get_firmiana_authority()
        if not authority.is_granted("memory"):
            authority.audit(
                "wake_denied",
                reason=str(reason or "")[:300],
                source=source,
                missing_scope="memory",
            )
            return {
                "ok": False,
                "error": "memory scope is not authorized for Firmiana",
                "grants": authority.grants(),
            }
        engine = self._engine
        queued: dict[str, Any] = {}
        try:
            request_review = getattr(engine, "request_memory_review", None)
            if callable(request_review):
                queued = dict(request_review(f"Firmiana wake: {reason or source}") or {})
        except Exception:
            logger.warning("[autonomy.governor] wake memory review request failed", exc_info=True)
        self._record_run(
            kind="wake",
            reason=str(reason or source)[:300],
            status="queued" if queued.get("queued") else "ok",
            session_id=session_id,
            queued=queued,
        )
        authority.audit(
            "wake",
            reason=str(reason or "")[:300],
            source=source,
            session_id=session_id,
            queued=queued,
        )
        return {
            "ok": True,
            "woke": True,
            "reason": str(reason or "")[:300],
            "source": source,
            "queued": queued,
            "at": time.time(),
            "grants": authority.grants(),
        }

    def set_task_creator(self, creator: Any) -> None:
        """Register the product-layer bridge that creates real scheduled tasks."""
        self._task_creator = creator

    def firmiana_speak(
        self,
        text: str,
        *,
        kind: str = "conversation",
        reason: str = "",
        evidence: Any = None,
    ) -> dict[str, Any]:
        """Initiate a proactive Firmiana conversation on ``firmiana-main``.

        Requires the ``proactive`` scope (granted by default: being able to
        start a conversation is core to a 24/7 personal agent).  The message
        is emitted on the Firmiana surface (the gateway broadcasts it and
        appends it to the persistent ``firmiana-main`` transcript), so the user
        can reply in the same conversation instead of receiving a one-off
        notification.
        """
        authority = get_firmiana_authority()
        if not authority.is_granted("proactive"):
            authority.audit(
                "speak_denied",
                kind=kind,
                reason=str(reason or "")[:300],
                missing_scope="proactive",
            )
            return {"ok": False, "error": "proactive scope is not authorized for Firmiana"}
        body = str(text or "").strip()
        if not body:
            return {"ok": False, "error": "text is required"}
        payload: dict[str, Any] = {
            "session_id": FIRMIANA_SESSION_ID,
            "text": body[:8000],
            "kind": str(kind or "conversation"),
            "ts": time.time(),
            "source": "firmiana",
        }
        if evidence is not None:
            payload["evidence"] = evidence
        ok = emit_firmiana_report(payload)
        authority.audit(
            "speak",
            kind=payload["kind"],
            chars=len(body),
            reason=str(reason or "")[:300],
        )
        self._record_run(
            kind="speak",
            reason=str(reason or "")[:300],
            status="ok" if ok else "failed",
        )
        if not ok:
            return {"ok": False, "error": "Firmiana surface emit failed"}
        return {"ok": True, "payload": payload}

    def firmiana_create_task(
        self,
        *,
        title: str,
        prompt: str,
        cron: str = "",
        fire_at: float | None = None,
        reason: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a real task on the user's behalf (requires the ``proactive`` scope)."""
        authority = get_firmiana_authority()
        if not authority.is_granted("proactive"):
            authority.audit(
                "task_denied",
                title=str(title or "")[:200],
                reason=str(reason or "")[:300],
                missing_scope="proactive",
            )
            return {"ok": False, "error": "proactive scope is not authorized for Firmiana"}
        name = str(title or "").strip()
        body = str(prompt or "").strip()
        if not name or not body:
            return {"ok": False, "error": "title and prompt are required"}
        creator = self._task_creator
        if not callable(creator):
            return {"ok": False, "error": "task creator is not wired"}
        try:
            result = creator(
                title=name,
                prompt=body,
                cron=str(cron or ""),
                fire_at=fire_at,
                metadata=dict(metadata or {}),
            )
        except Exception as exc:
            logger.warning("[autonomy.governor] Firmiana task creation failed", exc_info=True)
            return {"ok": False, "error": str(exc)}
        result = dict(result or {})
        if result.get("ok"):
            authority.audit(
                "task",
                title=name[:200],
                job_id=result.get("job_id"),
                cron=str(cron or ""),
                reason=str(reason or "")[:300],
            )
            self._record_run(
                kind="task",
                reason=str(reason or name)[:300],
                status="scheduled",
                job_id=result.get("job_id"),
            )
        return result

    # ------------------------------------------------------------------
    # Work log (what Firmiana actually did, persisted across restarts)
    # ------------------------------------------------------------------

    def _runs_path(self) -> Path:
        """Where the work log lives (``<data>/autonomy_runs.json``)."""
        from encre.pluginapi.memory import get_data_dir

        return Path(get_data_dir("runtime")) / "autonomy_runs.json"

    def _load_runs(self) -> None:
        """Load the persisted work log; a missing file is simply empty."""
        try:
            path = self._runs_path()
            if not path.is_file():
                return
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data[-_MAX_RUN_LOG:]:
                    if isinstance(item, dict):
                        self._runs.append(item)
        except FileNotFoundError:
            # Concurrent first write or cleaned-up scratch dir: normal empty state.
            return
        except (OSError, ValueError):
            logger.debug("[autonomy.governor] work log load skipped (unreadable content)")

    def _record_run(self, **record: Any) -> None:
        """Append one self-run record and persist the bounded log."""
        self._runs.append({"at": time.time(), **record})
        try:
            path = self._runs_path()
            write_text(
                path,
                json.dumps(list(self._runs), ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            logger.debug("[autonomy.governor] work log persist failed", exc_info=True)

    # ------------------------------------------------------------------
    # Skill verifiers (verify-duty executors)
    # ------------------------------------------------------------------

    def register_skill_verifier(self, verifier: Any) -> None:
        """Register a :class:`~encre.improve.verification.SkillVerifier`.

        Idempotent by identity; a verifier that disappears is simply
        absent from resolution.
        """
        if verifier is None:
            return
        if all(existing is not verifier for existing in self._skill_verifiers):
            self._skill_verifiers.append(verifier)

    def _resolve_verifier_for(self, skill_id: str) -> Any:
        """One registered verifier that knows ``skill_id`` (or the first)."""
        for verifier in self._skill_verifiers:
            get = getattr(verifier, "get", None)
            if callable(get):
                try:
                    if get(skill_id) is not None:
                        return verifier
                except Exception:
                    logger.debug("[autonomy.governor] verifier lookup failed", exc_info=True)
        return self._skill_verifiers[0] if self._skill_verifiers else None

    # ------------------------------------------------------------------
    # The heartbeat
    # ------------------------------------------------------------------

    async def _heartbeat(self) -> None:
        """Tick on the proactive governor's cadence until stopped."""
        proactive = getattr(self._engine, "proactive", None)
        if proactive is None:
            return
        while True:
            stop_event = self._stop
            if stop_event is None:
                return
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=proactive.tick_seconds)
                return
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                raise
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("[autonomy.governor] tick failed", exc_info=True)
                await asyncio.sleep(proactive.tick_seconds)

    async def _tick(self) -> None:
        """One governor tick, in strict priority order."""
        engine = self._engine
        proactive = engine.proactive

        # 1. Control-plane requests (Firmiana/user explicit duties first).
        for request in engine.drain_control_requests():
            try:
                await self._execute_control_request(request)
            except Exception:
                logger.warning(
                    "[autonomy.governor] control request failed: %s",
                    request,
                    exc_info=True,
                )

        # 2. Commitment scan (time-driven; one scanner, many consumers).
        self._scan_commitments()

        # 3. Dream window (the consolidator owns its night/idle gates).
        await self._dream_tick()

        # 3b. Memory observation: the environment sampler is a sub-loop of
        #     evolution and rides the same heartbeat, never a private timer.
        observer = getattr(engine, "env_observer", None)
        tick_observer = getattr(observer, "tick", None)
        if callable(tick_observer):
            try:
                await asyncio.to_thread(tick_observer)
            except Exception:
                logger.warning(
                    "[autonomy.governor] environment observation tick failed",
                    exc_info=True,
                )

        # 4. Autonomy duty -- the user turn always wins, so the gates run
        #    only when every live loop is idle.
        proactive.heartbeat_maintenance()
        if self._any_turn_in_flight():
            return
        # A self-run needs a live loop that owns a delegation engine.  Planning
        # without one only burns a daily budget slot before failing, so the
        # availability gate runs first.
        if not any(
            getattr(loop, "delegation", None) is not None
            for loop in self._live_loops()
        ):
            return
        plan = proactive.plan(
            self._graph_entries(),
            turn_in_flight=False,
            memory_groom=self._memory_groom_assessment(),
        )
        if plan is None:
            return
        logger.info(
            "[autonomy.governor] self-run start kind=%s reason=%s",
            plan.kind,
            plan.reason,
        )
        try:
            await self._execute_plan(plan)
        finally:
            proactive.finish_run(plan)

    # ------------------------------------------------------------------
    # Control-plane duties
    # ------------------------------------------------------------------

    async def _execute_control_request(self, request: dict[str, Any]) -> None:
        """Run one Firmiana/user-requested duty (reflect or verify)."""
        kind = str(request.get("kind", "") or "")
        reason = str(request.get("reason", "") or "")
        if kind == "reflect":
            scope = str(request.get("scope", "") or "")
            logger.info("[autonomy.governor] reflect requested scope=%s reason=%s", scope, reason)
            self._engine.reflect()
            return
        if kind == "memory_review":
            proactive = getattr(self._engine, "proactive", None)
            builder = getattr(proactive, "memory_review_plan", None)
            if callable(builder):
                plan = builder(
                    {},
                    self._memory_groom_assessment(),
                    reason=reason or "memory review requested",
                    key="memory-review",
                )
                logger.info("[autonomy.governor] memory review requested reason=%s", reason)
                await self._execute_plan(plan)
            return
        if kind == "verify":
            skill_id = str(request.get("skill_id", "") or "")
            verifier = self._resolve_verifier_for(skill_id)
            if verifier is None:
                self._builtin_skill_check(skill_id, reason)
                return
            artifact = None
            get = getattr(verifier, "get", None)
            if callable(get):
                artifact = get(skill_id)
            if artifact is not None and skill_id:
                logger.info(
                    "[autonomy.governor] re-verifying skill=%s reason=%s",
                    skill_id,
                    reason,
                )
                verifier.verify(artifact)
                return
            logger.info("[autonomy.governor] verifying all pending skills")
            verifier.verify_pending()
            return
        logger.debug("[autonomy.governor] unknown control request kind: %s", kind)

    # ------------------------------------------------------------------
    # Commitment scan (the ONE scanner)
    # ------------------------------------------------------------------

    def _scan_commitments(self) -> None:
        """Scan due commitments once; announce each stage transition.

        Stage metadata is written BEFORE the announcement so a crash
        between the two can only skip one voice, never spam duplicates.
        Consumers ride the surface mirror (``commitment_due``): the Firmiana
        trigger bus voices the reminder and the core watcher dispatches
        the scheduler wake.
        """
        now = time.time()
        if now - self._last_commitment_scan < _COMMITMENT_SCAN_MIN_INTERVAL:
            return
        self._last_commitment_scan = now
        engine = self._engine
        layers = getattr(engine, "memory_layers", None)
        if layers is None:
            return
        try:
            from encre.memdir.layers import (
                COMMITMENT_STAGE_KEY,
                COMMITMENT_STATUS_EXPIRED,
                COMMITMENT_STATUS_KEY,
                iter_due_commitments,
            )

            visible = layers.visible_for_project()
            due, expired = iter_due_commitments(visible, now)
        except Exception:
            logger.debug("[autonomy.governor] commitment scan read failed", exc_info=True)
            return
        for entry, stage in due:
            meta = dict(getattr(entry, "metadata", {}) or {})
            try:
                deadline_ts = float(meta.get("deadline_ts") or 0.0)
                max_reminds = max(1, int(meta.get("max_reminds") or 2))
            except (TypeError, ValueError):
                continue
            try:
                layers.update_metadata(entry.id, {COMMITMENT_STAGE_KEY: stage})
            except Exception:
                logger.warning(
                    "[autonomy.governor] commitment stage write failed: %s",
                    entry.id,
                    exc_info=True,
                )
                continue
            engine.notify_surface(
                "commitment_due",
                "",
                {
                    "entry_id": str(entry.id),
                    "stage": int(stage),
                    "max_reminds": max_reminds,
                    "deadline_ts": deadline_ts,
                    "content": str(getattr(entry, "content", "") or "")[:600],
                    "entry": entry,
                },
            )
        for entry_id in expired:
            try:
                layers.update_metadata(entry_id, {COMMITMENT_STATUS_KEY: COMMITMENT_STATUS_EXPIRED})
            except Exception:
                logger.debug("[autonomy.governor] expire write failed", exc_info=True)

    # ------------------------------------------------------------------
    # Dream window
    # ------------------------------------------------------------------

    async def _dream_tick(self) -> None:
        """Offer the clock to the dream without blocking the heartbeat.

        Consolidation and its gated synchronous tools use ``asyncio.run`` in
        a worker thread when no loop is running there. Running the pass on
        the heartbeat thread made those tools refuse the nested loop, so the
        opt-in tool/deep-scan families could never execute.
        """
        consolidator = getattr(self._engine, "consolidator", None)
        maybe_run = getattr(consolidator, "maybe_run", None)
        if not callable(maybe_run):
            return
        try:
            await asyncio.to_thread(maybe_run)
        except Exception:
            logger.warning("[autonomy.governor] dream tick failed", exc_info=True)

    # ------------------------------------------------------------------
    # Autonomy duty execution (relocated from the per-loop heartbeat)
    # ------------------------------------------------------------------

    def _live_loops(self) -> list[Any]:
        """Live runtime bindings, newest first."""
        engine = self._engine
        bindings = list(getattr(engine, "_runtime_bindings", []) or [])
        loops: list[Any] = []
        for ref in reversed(bindings):
            loop = ref()
            if loop is not None:
                loops.append(loop)
        return loops

    def _any_turn_in_flight(self) -> bool:
        """True while ANY live loop runs a user turn (the governor yields)."""
        # Loop lifecycle states are string-valued; compare against the terminal
        # non-busy values directly instead of importing loop concrete classes.
        for loop in self._live_loops():
            try:
                state_machine = getattr(loop, "state_manager", None)
                state_machine = getattr(state_machine, "loop_state", None)
                state = getattr(state_machine, "state", None)
                if state is not None and state not in ("idle", "stopped"):
                    return True
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        return False

    def _execution_loop(self) -> Any:
        """Next live loop with a delegation engine, rotating between them.

        Several workspaces can be live at once; a newest-first pick would
        starve every older one, so the cursor advances on each self-run.
        """
        loops = [
            loop for loop in self._live_loops() if getattr(loop, "delegation", None) is not None
        ]
        if not loops:
            return None
        cursor = self._loop_cursor % len(loops)
        self._loop_cursor = cursor + 1
        return loops[cursor]

    def _builtin_skill_check(self, skill_id: str, reason: str) -> None:
        """Fallback verify duty when no :class:`SkillVerifier` is registered.

        It cannot re-run a skill's acceptance checks, so it does not pretend
        to: it resolves the skill in every live loop's registry and reports
        whether the skill is still loadable -- the one fact a built-in check
        can state truthfully.
        """
        found = False
        for loop in self._live_loops():
            registry = getattr(loop, "skill_registry", None)
            if registry is None:
                continue
            try:
                getter = getattr(registry, "get", None)
                if callable(getter) and getter(skill_id) is not None:
                    found = True
                    break
                table = getattr(registry, "skills", None)
                if isinstance(table, dict) and skill_id in table:
                    found = True
                    break
            except Exception:
                logger.debug("[autonomy.governor] builtin skill lookup failed", exc_info=True)
        self._engine.notify_surface(
            "verify_result" if found else "verify_unavailable",
            FIRMIANA_SESSION_ID,
            {
                "skill_id": skill_id,
                "reason": reason,
                "source": "builtin_existence_check",
                "found": found,
            },
        )
        logger.info("[autonomy.governor] builtin verify skill=%s found=%s", skill_id, found)
        self._record_run(
            kind="verify",
            reason=reason,
            status="verified" if found else "missing",
            skill_id=skill_id,
        )

    def _graph_entries(self) -> list[Any]:
        """Long-term + buffer graph entries (the plan's duty input)."""
        layers = getattr(self._engine, "memory_layers", None)
        if layers is None:
            return []
        try:
            return list(layers.long_term()) + list(layers.buffer())
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return []

    def _memory_groom_assessment(self) -> dict[str, Any]:
        """Assess memory-maintenance deficits (the plan's groom input)."""
        from encre.features import adapters as _features

        layers = getattr(self._engine, "memory_layers", None)
        queue = getattr(self._engine, "arbitration_queue", None)
        if layers is None:
            return {}
        pending = 0
        if queue is not None:
            try:
                pending = int(queue.stats().get("pending", 0) or 0)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        try:
            return dict(_features.assess_memory_groom(layers, queue_pending=pending))
        except Exception:
            logger.debug("[autonomy.governor] memory groom assessment failed", exc_info=True)
            return {}

    async def _execute_plan(self, plan: Any) -> None:
        """Execute every autonomy duty through the one delegation path.

        Self-runs run as isolated child sessions in ``AgentMode.IDLE``:
        their own session id, their own tool budget, memories stamped with
        the autonomy origin -- a user turn's context, working set and
        rollback stack are never touched.
        """
        from encre.contracts.delegation import DelegationRequest
        from encre.modes.mode_profiles import AgentMode

        engine = self._engine
        loop = self._execution_loop()
        if loop is None:
            logger.warning("[autonomy.governor] no live loop can host the self-run")
            return
        autonomy_session_id = f"autonomy-{uuid.uuid4().hex}"
        parent_session_id = str(getattr(getattr(loop, "session", None), "id", "") or "")
        origin_metadata = {
            "origin": "autonomy",
            "origin_run": autonomy_session_id,
            "origin_plan": plan.kind,
            "origin_reason": plan.reason,
            "parent_session_id": parent_session_id,
        }
        mark = getattr(engine, "mark_autonomy_run", None)
        if callable(mark):
            try:
                mark(
                    autonomy_session_id,
                    kind=plan.kind,
                    reason=plan.reason,
                    parent_session_id=parent_session_id,
                )
            except Exception:
                logger.debug("[autonomy.governor] origin registration failed", exc_info=True)

        run_plan = plan
        environment_brief = self._environment_capability_note()
        if environment_brief:
            run_plan = replace(run_plan, prompt=f"{run_plan.prompt}\n\n{environment_brief}")
        maintenance: dict[str, int] = {}
        drained: dict[str, int] = {}

        evolution_model = ""
        try:
            from encre.memdir.consolidation import resolve_evolution_model

            evolution_model = resolve_evolution_model()
        except Exception:
            evolution_model = ""

        # Firmiana authority gate: autonomous work is deny-by-default *per duty*.
        # Each plan kind names the scope that authorizes it (memory review ->
        # memory, commitments / self-directed work -> proactive, everything
        # else -> evolution).  A memory review keeps its write tools under the
        # memory scope alone; other plans are downgraded to read-only unless
        # the broader ``system`` scope is granted.
        plan_scope = _PLAN_SCOPES.get(plan.kind, "evolution")
        tool_policy = "all"
        try:
            authority = get_firmiana_authority()
            if not authority.is_granted(plan_scope):
                authority.audit(
                    "plan_denied",
                    plan=plan.kind,
                    reason=str(plan.reason or "")[:300],
                    missing_scope=plan_scope,
                )
                logger.info(
                    "[autonomy.governor] %s scope revoked; skipping plan %s",
                    plan_scope,
                    plan.kind,
                )
                return
            if plan.kind == "memory_groom" and not authority.is_granted("system"):
                # Memory scope carries the memory tools, nothing wider.
                tool_policy = "memory"
            elif tool_policy == "all" and not authority.is_granted("system"):
                tool_policy = "readonly"
                authority.audit(
                    "tool_policy_downgraded",
                    plan=plan.kind,
                    reason="system scope is not authorized",
                )
        except Exception:
            logger.debug("[autonomy.governor] authority check failed", exc_info=True)

        result = await loop.delegation.delegate(
            DelegationRequest(
                prompt=run_plan.prompt,
                max_turns=plan.max_turns,
                session_id=autonomy_session_id,
                origin_metadata=origin_metadata,
                model=evolution_model,
                tool_policy=tool_policy,
                mode=AgentMode.IDLE,
            )
        )
        raw_status = getattr(result, "status", "")
        self._record_run(
            kind=plan.kind,
            reason=plan.reason,
            status=str(getattr(raw_status, "value", raw_status) or ""),
            session_id=autonomy_session_id,
            parent_session_id=parent_session_id,
            maintenance=maintenance,
            arbitration=drained,
        )

        try:
            bus = getattr(engine, "event_bus", None)
            if bus is not None:
                bus.publish(
                    "autonomy_run",
                    session_id=parent_session_id,
                    payload={
                        "kind": plan.kind,
                        "reason": plan.reason,
                        "max_turns": plan.max_turns,
                        "session_id": autonomy_session_id,
                        "maintenance": maintenance,
                        "arbitration": drained,
                        "result_status": getattr(result, "status", ""),
                    },
                )
        except Exception:
            logger.debug("[autonomy.governor] announce failed", exc_info=True)

    def _environment_capability_note(self) -> str:
        """Translate the user's awareness switches into a self-run brief.

        The switches decide whether Firmiana is *told* it may look at the machine;
        the actual permission still comes from the plugin-owned tool set and
        the safety engine's verdicts, which remain untouched.  When both
        switches are off the brief says so explicitly, so a self-run never
        assumes a capability the user has not turned on.

        Returns:
            The brief appended to the plan prompt, or ``""`` when it could not
            be resolved (the plan prompt is then left unchanged).
        """
        try:
            from encre.features import adapters as _features
            from encre.prompts.loader import PromptLoader

            cfg = _features.load_evolution_config() or {}
            file_on = bool(cfg.get("env_file_scan"))
            app_on = bool(cfg.get("env_app_scan"))
        except Exception:
            logger.debug("[autonomy.governor] awareness config unavailable", exc_info=True)
            return ""
        loader = PromptLoader()
        if not file_on and not app_on:
            return loader.load("environment_awareness_off", category="evolution")
        parts: list[str] = []
        if file_on:
            parts.append(loader.load("environment_awareness_files", category="evolution"))
        if app_on:
            parts.append(loader.load("environment_awareness_apps", category="evolution"))
        return " ".join(parts)


# ----------------------------------------------------------------------
# Process-level singleton
# ----------------------------------------------------------------------

_shared_governor: AutonomyGovernor | None = None


def get_shared_autonomy_governor(engine: Any = None) -> AutonomyGovernor:
    """Return the process-wide :class:`AutonomyGovernor`, creating it once.

    Args:
        engine: The shared evolution engine the governor schedules for.

    Returns:
        The governor singleton.
    """
    global _shared_governor
    if _shared_governor is None:
        if engine is None:
            from encre.improve.evolution.engine import get_shared_evolution_engine

            engine = get_shared_evolution_engine()
        _shared_governor = AutonomyGovernor(engine)
    elif engine is not None:
        _shared_governor._engine = engine
    return _shared_governor
