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

"""The Ember governor: the ONE heartbeat of the self-evolution system.

Before the governor there were four uncoordinated triggers -- the loop's
autonomy heartbeat, the dream's timer thread, the Ember memory-followup poll
and the core ``CommitmentWatcher`` scan loop -- each with its own cadence,
its own gates and its own partial view of the graph.  The governor replaces
all of them: it is the process-level scheduler Ember owns, and every idle-time
duty (autonomy self-run, dream consolidation, commitment surfacing, skill
verification) flows through exactly one tick.

Priority order per tick (the user always wins):

1. **Control-plane requests** -- reflect / verify duties Ember or the user
   explicitly asked for (the engine's request queue).  Honored even while a
   user turn runs, but executed only when no turn is in flight so the
   request can never interleave with live conversation.
2. **Commitment scan** -- one pass over due commitments; the stage
   bookkeeping lives here (write-before-announce, so a crash can skip one
   voice, never spam).  Consumers ride the surface mirror: the Ember trigger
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

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["AutonomyGovernor", "get_shared_autonomy_governor"]

#: Minimum seconds between commitment scans (matches the old watcher's
#: cadence; the governor tick itself is coarser).
_COMMITMENT_SCAN_MIN_INTERVAL = 60.0

#: Self-run records kept in the Ember work log (newest last, persisted).
_MAX_RUN_LOG = 20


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
            except (asyncio.CancelledError, Exception):
                pass

    def status(self) -> dict[str, Any]:
        """A tiny liveness record for the manage tool and the desktop card."""
        task = self._task
        proactive = getattr(self._engine, "proactive", None)
        return {
            "running": bool(task is not None and not task.done()),
            "live_loops": len(self._live_loops()),
            "tick_seconds": getattr(proactive, "tick_seconds", None),
            "last_commitment_scan": self._last_commitment_scan,
            "skill_verifiers": len(self._skill_verifiers),
            "runs": list(self._runs),
        }

    # ------------------------------------------------------------------
    # Work log (what Ember actually did, persisted across restarts)
    # ------------------------------------------------------------------

    def _runs_path(self) -> Path:
        """Where the work log lives (``<data>/autonomy_runs.json``)."""
        from encre.pluginapi.memory import get_data_dir

        return Path(get_data_dir("runtime")) / "autonomy_runs.json"

    def _load_runs(self) -> None:
        """Load the persisted work log; a missing file is simply empty."""
        try:
            data = json.loads(self._runs_path().read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data[-_MAX_RUN_LOG:]:
                    if isinstance(item, dict):
                        self._runs.append(item)
        except Exception:
            logger.debug("[autonomy.governor] work log load skipped", exc_info=True)

    def _record_run(self, **record: Any) -> None:
        """Append one self-run record and persist the bounded log."""
        self._runs.append({"at": time.time(), **record})
        try:
            path = self._runs_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(list(self._runs), ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(path)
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
                pass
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

        # 1. Control-plane requests (Ember/user explicit duties first).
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
        """Run one Ember/user-requested duty (reflect or verify)."""
        kind = str(request.get("kind", "") or "")
        reason = str(request.get("reason", "") or "")
        if kind == "reflect":
            scope = str(request.get("scope", "") or "")
            logger.info("[autonomy.governor] reflect requested scope=%s reason=%s", scope, reason)
            self._engine.reflect()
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
        Consumers ride the surface mirror (``commitment_due``): the Ember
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
        from encre.loop.state import LoopState

        for loop in self._live_loops():
            try:
                state_machine = getattr(loop, "_state_mgr", None)
                state_machine = getattr(state_machine, "loop_state", None)
                state = getattr(state_machine, "state", None)
                if state is not None and state not in (LoopState.IDLE, LoopState.STOPPED):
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
            "ember-main",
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
        from encre.features import adapters as _features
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
        if plan.kind == "memory_groom":
            layers = getattr(engine, "memory_layers", None)
            queue = getattr(engine, "arbitration_queue", None)
            try:
                if layers is not None and queue is not None:
                    maintenance = dict(_features.enqueue_memory_groom(layers, queue))
                curator = getattr(engine, "memory_curator", None)
                if curator is not None:
                    curator.curate(autonomy_session_id)
            except Exception:
                logger.warning("[autonomy.governor] memory groom preparation failed", exc_info=True)
            run_plan = replace(
                run_plan,
                prompt=(
                    f"{run_plan.prompt}\nMaintenance summary: {maintenance}. "
                    "Return a concise read-only audit of what remains."
                ),
            )

        longhaul = ""
        try:
            longhaul = str(
                (_features.load_evolution_config() or {}).get("evolution_longhaul_model") or ""
            ).strip()
        except Exception:
            longhaul = ""
        result = await loop.delegation.delegate(
            DelegationRequest(
                prompt=run_plan.prompt,
                max_turns=plan.max_turns,
                session_id=autonomy_session_id,
                origin_metadata=origin_metadata,
                model=longhaul,
                tool_policy="readonly" if plan.kind == "memory_groom" else "all",
                mode=AgentMode.IDLE,
            )
        )
        if plan.kind == "memory_groom":
            executor = getattr(engine, "arbitration_executor", None)
            if executor is not None:
                try:
                    drained = await executor.drain_async(3)
                except Exception:
                    logger.warning(
                        "[autonomy.governor] groom arbitration drain failed",
                        exc_info=True,
                    )

        self._record_run(
            kind=plan.kind,
            reason=plan.reason,
            status=str(getattr(result, "status", "") or ""),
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

        The switches decide whether Ember is *told* it may look at the machine;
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

            cfg = _features.load_evolution_config() or {}
            file_on = bool(cfg.get("env_file_scan"))
            app_on = bool(cfg.get("env_app_scan"))
        except Exception:
            logger.debug("[autonomy.governor] awareness config unavailable", exc_info=True)
            return ""
        if not file_on and not app_on:
            return (
                "Environment awareness is off: do not read the user's files or "
                "probe running applications during this self-run."
            )
        parts: list[str] = []
        if file_on:
            parts.append(
                "File awareness is on: you may inspect the user's files with the "
                "file tools your plugins allow, read-only, anywhere under the "
                "user directory."
            )
        if app_on:
            parts.append(
                "Application awareness is on: you may inspect the user's running "
                "applications and foreground context through the plugin-provided "
                "system tools."
            )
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
