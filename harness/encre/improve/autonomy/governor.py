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

from __future__ import annotations

__doc__ = """The autonomy governor: the ONE heartbeat of the self-evolution system.

Before the governor there were four uncoordinated triggers -- the loop's
autonomy heartbeat, the consolidation's timer thread, the memory-followup poll and the
core ``CommitmentWatcher`` scan loop -- each with its own cadence, its own
gates and its own partial view of the graph.  The governor replaces all of
them: it is the process-level scheduler the harness owns, and every idle-time
self-evolution duty (autonomy self-run, consolidation consolidation, commitment
surfacing, skill verification) flows through exactly one tick.

Priority order per tick (the user always wins):

1. **Control-plane requests** -- reflect / verify duties the host or the user
   explicitly asked for (the engine's request queue).  Honored even while a
   user turn runs, but executed only when no turn is in flight so the
   request can never interleave with live conversation.
2. **Commitment scan** -- one pass over due commitments; the stage
   bookkeeping lives here (write-before-announce, so a crash can skip one
   voice, never spam).  Consumers ride the surface mirror: the host's
   proactive bus voices the reminder (gated), the core watcher dispatches the
   wake.
3. **Consolidation window** -- :meth:`ConsolidationPass.maybe_run` carries its
   own periodic-floor and idle-drive gating; the governor only provides the
   clock.
4. **Autonomy duty** -- the proactive governor's pure-math plan (budget gate,
   EWMA admission, duty selection) executed through the one delegation path
   in ``AgentMode.IDLE``.  Background work is always-on: it is bounded by its
   own in-flight flag and the daily budget, NOT by user conversation activity
   or quiet hours.  Unrequested speech is restrained separately by the
   product-layer report gate.

Tool policy is derived from the shared evolution config
(``autonomy_tool_mode``): ``memory_groom`` runs get the memory tools only,
other plans run read-only unless the config grants ``write``.  No host-layer
concept (persona, grants, product surfaces) lives here.

Isolation: self-runs go through the delegation engine as isolated child
loops with a per-request ``AgentMode.IDLE`` override -- user-initiated
turns share none of this path, none of its failure modes and none of its
tool budget.  The governor prefers an idle host loop (the host control
surface when present) and may still use an isolated delegation slot when
the user keeps working, so continuous use never starves the personal agent.
"""

import asyncio
import time
import uuid
from collections import deque
from dataclasses import replace
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key
from encre.utils.loop_helpers import loop_session_id
from encre.time_format import local_day_key

logger = get_logger(__name__)

__all__ = ["AutonomyGovernor", "get_shared_autonomy_governor"]

#: Minimum seconds between commitment scans (matches the old watcher's
#: cadence; the governor tick itself is coarser).
_COMMITMENT_SCAN_MIN_INTERVAL = 60.0

#: Self-run records kept in the autonomy work log (newest last, persisted).
_MAX_RUN_LOG = 100

#: Work-log kinds that are duty records rather than autonomous runs.
_NON_AUTONOMY_RUN_KINDS = frozenset({"verify"})


class AutonomyGovernor:
    """The single scheduler of every idle-time evolution duty.

    Args:
        engine: The shared :class:`~encre.improve.evolution.engine.
            SelfEvolutionEngine` (owns memory, the consolidation, the funnel and
            the proactive math governor).
    """

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        self._task: asyncio.Task[None] | None = None
        self._stop: asyncio.Event | None = None
        self._wake: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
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
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        self._wake = asyncio.Event()
        self._task = self._loop.create_task(self._heartbeat())
        logger.info("heartbeat started")

    def wake(self) -> bool:
        """Request an immediate heartbeat evaluation instead of waiting for the tick.

        Thread-safe and idempotent: sets the wake event on the governor's
        event loop (via ``call_soon_threadsafe`` when called from another
        thread).  Returns ``True`` when a started heartbeat was woken, ``False``
        before start / after stop / when the loop is no longer running.
        """
        wake = self._wake
        loop = self._loop
        if wake is None or loop is None or loop.is_closed() or not loop.is_running():
            return False
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        try:
            if running is loop:
                wake.set()
            else:
                loop.call_soon_threadsafe(wake.set)
        except RuntimeError:
            return False
        return True

    async def stop(self) -> None:
        """Stop the heartbeat (cooperative; safe to call twice)."""
        event = self._stop
        task = self._task
        self._task = None
        self._loop = None
        self._wake = None
        if event is not None:
            event.set()
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception) as exc:
                logger.debug("background task ended: %s", exc)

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
    # Work log (what the autonomy duties actually did, persisted across restarts)
    # ------------------------------------------------------------------

    def _runs_path(self) -> str:
        """Logical key of the persisted work log."""
        return storage_key("runtime", "autonomy_runs.json")

    def _load_runs(self) -> None:
        """Load the persisted work log; a missing file is simply empty."""
        try:
            data = read_json(self._runs_path(), default=None)
            if isinstance(data, list):
                for item in data[-_MAX_RUN_LOG:]:
                    if isinstance(item, dict):
                        self._runs.append(item)
        except (OSError, ValueError):
            logger.debug("work log load skipped (unreadable content)")

    def _record_run(self, **record: Any) -> None:
        """Append one self-run record and persist the bounded log."""
        self._runs.append({"at": time.time(), **record})
        try:
            write_json(self._runs_path(), list(self._runs))
        except Exception:
            logger.debug("work log persist failed", exc_info=True)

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
                    logger.debug("verifier lookup failed", exc_info=True)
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
            wake_event = self._wake
            if stop_event is None:
                return
            waiters: list[asyncio.Task[bool]] = [asyncio.create_task(stop_event.wait())]
            if wake_event is not None:
                waiters.append(asyncio.create_task(wake_event.wait()))
            try:
                _done, pending = await asyncio.wait(
                    waiters,
                    timeout=proactive.tick_seconds,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            except asyncio.CancelledError:
                for waiter in waiters:
                    waiter.cancel()
                raise
            for waiter in pending:
                waiter.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            if stop_event.is_set():
                return
            if wake_event is not None and wake_event.is_set():
                wake_event.clear()
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("tick failed", exc_info=True)
                await asyncio.sleep(proactive.tick_seconds)

    async def _tick(self) -> None:
        """One governor tick, in strict priority order."""
        engine = self._engine
        proactive = engine.proactive

        # 1. Control-plane requests (host/user explicit duties first).
        for request in engine.drain_control_requests():
            try:
                await self._execute_control_request(request)
            except Exception:
                logger.warning(
                    "control request failed: %s",
                    request,
                    exc_info=True,
                )

        # 2. Commitment scan (time-driven; one scanner, many consumers).
        self._scan_commitments()

        # 3. Consolidation window (the consolidator owns its night/idle gates).
        await self._consolidation_tick()

        # 3b. Memory observation: the environment sampler is a sub-loop of
        #     evolution and rides the same heartbeat, never a private timer.
        observer = getattr(engine, "env_observer", None)
        tick_observer = getattr(observer, "tick", None)
        if callable(tick_observer):
            try:
                await asyncio.to_thread(tick_observer)
            except Exception:
                logger.warning(
                    "environment observation tick failed",
                    exc_info=True,
                )

        # 4. Autonomy duty -- always-on background work.  User conversation
        #    activity never vetoes it; the user turn still wins resources via
        #    execution-host preference, while an isolated delegation slot is
        #    available even when the user keeps working.  Only the governor's
        #    own in-flight guard / budget / duty cadence limit it.
        proactive.heartbeat_maintenance()
        # A self-run needs a live loop that owns a delegation engine.  Planning
        # without one only burns a daily budget slot before failing, so the
        # availability gate runs first.
        if not any(getattr(loop, "delegation", None) is not None for loop in self._live_loops()):
            return
        plan = proactive.plan(
            self._graph_entries(),
            memory_groom=self._memory_groom_assessment(),
            watch_due=self._watch_due(),
        )
        if plan is None:
            return
        logger.info(
            "self-run start kind=%s reason=%s",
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
        """Run one host/user-requested duty (reflect or verify)."""
        kind = str(request.get("kind", "") or "")
        reason = str(request.get("reason", "") or "")
        if kind == "reflect":
            scope = str(request.get("scope", "") or "")
            logger.info("reflect requested scope=%s reason=%s", scope, reason)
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
                logger.info("memory review requested reason=%s", reason)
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
                    "re-verifying skill=%s reason=%s",
                    skill_id,
                    reason,
                )
                verifier.verify(artifact)
                return
            logger.info("verifying all pending skills")
            verifier.verify_pending()
            return
        logger.debug("unknown control request kind: %s", kind)

    # ------------------------------------------------------------------
    # Commitment scan (the ONE scanner)
    # ------------------------------------------------------------------

    def _scan_commitments(self) -> None:
        """Scan due commitments once; announce each stage transition.

        Stage metadata is written BEFORE the announcement so a crash
        between the two can only skip one voice, never spam duplicates.
        Consumers ride the surface mirror (``commitment_due``): the host's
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
            logger.debug("commitment scan read failed", exc_info=True)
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
                    "commitment stage write failed: %s",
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
                logger.debug("expire write failed", exc_info=True)

    # ------------------------------------------------------------------
    # Consolidation window
    # ------------------------------------------------------------------

    async def _consolidation_tick(self) -> None:
        """Offer the clock to the consolidation without blocking the heartbeat.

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
            logger.warning("consolidation tick failed", exc_info=True)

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

    @staticmethod
    def _loop_busy(loop: Any) -> bool:
        """True when one live loop reports a non-idle lifecycle state."""
        try:
            state_machine = getattr(loop, "state_manager", None)
            state_machine = getattr(state_machine, "loop_state", None)
            state = getattr(state_machine, "state", None)
            return state is not None and state not in ("idle", "stopped")
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return False

    def _any_turn_in_flight(self) -> bool:
        """True while ANY live loop runs a turn (diagnostic; no longer a veto)."""
        return any(self._loop_busy(loop) for loop in self._live_loops())

    def _execution_loop(self) -> Any:
        """Pick the best live loop that owns a delegation engine.

        Preference order: idle host control-surface loop (the resident personal
        agent), any idle loop (rotating), the control-surface loop even when
        the user is chatting with it (delegation runs an isolated child
        session), then any remaining loop by rotation.  Continuous user work
        therefore never starves background duties.
        """
        loops = [
            loop for loop in self._live_loops() if getattr(loop, "delegation", None) is not None
        ]
        if not loops:
            return None
        surface = self._control_surface()
        surface_loops = [loop for loop in loops if surface and loop_session_id(loop) == surface]
        idle_surface = [loop for loop in surface_loops if not self._loop_busy(loop)]
        if idle_surface:
            return idle_surface[0]
        idle_loops = [loop for loop in loops if not self._loop_busy(loop)]
        if idle_loops:
            cursor = self._loop_cursor % len(idle_loops)
            self._loop_cursor = cursor + 1
            return idle_loops[cursor]
        if surface_loops:
            return surface_loops[0]
        cursor = self._loop_cursor % len(loops)
        self._loop_cursor = cursor + 1
        return loops[cursor]

    @staticmethod
    def _watch_due() -> dict[str, Any] | None:
        """Ask the host whether active goals or running work need a watch.

        Generic host hook ``evolution.watch_due``; no provider means no watch
        duty (the base names no product concept).
        """
        try:
            from encre.contracts.host_hooks import call_host_hook

            raw = call_host_hook("evolution.watch_due", default=None)
        except Exception:
            logger.debug("watch_due host hook failed", exc_info=True)
            return None
        if isinstance(raw, dict) and bool(raw.get("due")):
            return raw
        return None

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
                logger.debug("builtin skill lookup failed", exc_info=True)
        surface = self._control_surface()
        if surface:
            self._engine.notify_surface(
                "verify_result" if found else "verify_unavailable",
                surface,
                {
                    "skill_id": skill_id,
                    "reason": reason,
                    "source": "builtin_existence_check",
                    "found": found,
                },
            )
        logger.info("builtin verify skill=%s found=%s", skill_id, found)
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
            logger.debug("memory groom assessment failed", exc_info=True)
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
            logger.warning("no live loop can host the self-run")
            return
        autonomy_session_id = f"autonomy-{uuid.uuid4().hex}"
        parent_session_id = loop_session_id(loop)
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
                logger.debug("origin registration failed", exc_info=True)

        run_plan = plan
        environment_brief = self._environment_capability_note()
        if environment_brief:
            run_plan = replace(run_plan, prompt=f"{run_plan.prompt}\n\n{environment_brief}")
        maintenance: dict[str, int] = {}
        drained: dict[str, int] = {}

        execution_model = ""
        try:
            from encre.memdir.consolidation import resolve_evolution_model

            execution_model = resolve_evolution_model("execution_model")
        except Exception:
            execution_model = ""

        # Autonomous work is deny-by-default per duty at the tool layer too:
        # a memory review keeps the memory tools only; other plans run
        # read-only unless the shared evolution config grants ``write``.
        tool_policy = self._plan_tool_policy(plan.kind)

        result = await loop.submit_delegation(
            DelegationRequest(
                prompt=run_plan.prompt,
                max_turns=plan.max_turns,
                session_id=autonomy_session_id,
                origin_metadata=origin_metadata,
                model=execution_model,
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
            logger.debug("announce failed", exc_info=True)

    def _environment_capability_note(self) -> str:
        """Translate the user's awareness switches into a self-run brief.

        The switches decide whether the agent is *told* it may look at the machine;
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
            logger.debug("awareness config unavailable", exc_info=True)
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

    # ------------------------------------------------------------------
    # Base policy helpers (config-driven; no host-layer concepts)
    # ------------------------------------------------------------------

    @staticmethod
    def _control_surface() -> str:
        """Host-supplied control-surface session, or ``""`` when absent.

        The harness names no surface thread: the host registers an
        ``evolution.control_surface_session`` provider on
        :mod:`encre.contracts.host_hooks`; with no provider, surface notices
        are skipped instead of being addressed to a guessed session.
        """
        from encre.contracts.host_hooks import call_host_hook

        return str(call_host_hook("evolution.control_surface_session", default="") or "")

    @staticmethod
    def _plan_tool_policy(kind: str) -> str:
        """Tool policy for one autonomous plan, read from the shared config.

        ``memory_groom`` runs carry the memory tools only; every other plan
        runs read-only unless ``autonomy_tool_mode`` is ``write``.
        """
        mode = "readonly"
        try:
            from encre.memdir.consolidation import load_evolution_config

            cfg = load_evolution_config() or {}
            mode = str(cfg.get("autonomy_tool_mode", "readonly") or "readonly").strip().lower()
        except Exception:
            logger.debug("evolution config unavailable", exc_info=True)
        if str(kind or "") == "memory_groom":
            return "memory"
        return "all" if mode == "write" else "readonly"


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
            # ``engine.start()`` already built the singleton with that engine.
            if _shared_governor is not None:
                _shared_governor._engine = engine
                return _shared_governor
        _shared_governor = AutonomyGovernor(engine)
    elif engine is not None:
        _shared_governor._engine = engine
    return _shared_governor
