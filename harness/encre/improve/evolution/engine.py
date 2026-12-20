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

"""The Self-Evolution engine: one owner for everything that learns.

Self-evolution and memory are one system, not two.  The memory graph
(:mod:`encre.memdir`) is the *substrate* -- what the agent knows -- and the
evolution machinery (:mod:`encre.improve`) is the *process* that grows it.
Before this module the two halves were wired as eight independent satellites
by the loop's wiring code, each with its own lifecycle; now every one of
them is owned here, so there is exactly one lifecycle, one config source and
one audit chain:

* **Substrate** -- :class:`~encre.memdir.layers.MemoryLayerStore` (the
  graph), :class:`~encre.memdir.recall.RecallEngine` (the single retrieval
  path), :class:`~encre.memdir.judgment.SignificanceJudge` events arriving
  over the bus.
* **Per-turn evolution** -- :class:`~encre.memdir.curator.MemoryCurator`
  (confidence re-weighting, entity hubs, contradiction funnel) and
  :class:`~encre.memdir.competence.CompetenceTracker` (task-class ability
  curves).
* **Perception** -- :class:`~encre.memdir.observe.SessionStyleTracker` and
  :class:`~encre.memdir.observe.EnvironmentObserver` (individually
  toggleable, default-off, read-only context directives; they never write
  memory themselves -- the model decides via the ``memory_*`` tools).
* **Arbitration** -- the one model-assisted funnel
  (:class:`~encre.memdir.arbitration.ArbitrationQueue` +
  :class:`~encre.memdir.arbitration.ArbitrationExecutor`).
* **Dream** -- :class:`~encre.memdir.consolidation.NightlyConsolidator`
  (decay / pruning / gray zone) plus
  :class:`~encre.improve.evolution.distiller.DreamDistiller` (hypothesis
  mining) sharing the dream window and the funnel.
* **Tool-level learning** -- the ``EvolutionConfig`` satellites (learner,
  optimizer, reflex, metacognition, reviewer, event store).

Nothing here duplicates an implementation: the engine *composes* the
existing components and adds only the two things that were genuinely
missing -- unified ownership and the stable-profile injection surface that
puts high-confidence knowledge about the user structurally into the prompt
instead of gambling on query-driven recall.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import time
import weakref
from collections import deque
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "SelfEvolutionEngine",
    "bridge_gateway_hooks",
    "emit_gateway_hook",
    "get_shared_evolution_engine",
]

#: Node kinds eligible for the stable profile: the durable, user-facing
#: beliefs.  Episodes are events (they age), entities are index nodes.
_STABLE_TYPES = frozenset({"preference", "decision", "fact", "lesson"})

#: Origins that bypass the confidence gate: what the user *said* about
#: themselves is stable by definition (the model can never fake this origin).
_STABLE_EXEMPT_ORIGIN = "explicit_suggestion"

#: Confidence floor for non-explicit nodes to enter the stable layer, and
#: the access floor that separates "believed" from "merely stored".
_STABLE_MIN_CONFIDENCE = 0.75
_STABLE_MIN_CONFIRMATIONS = 2

#: Output bounds of the stable block.
_STABLE_MAX_ENTRIES = 6
_STABLE_MAX_CHARS = 900
_STABLE_ENTRY_CHARS = 200


def _project_key(workspace: str) -> str:
    """Stable, short workspace id used as the memory scope.

    Hashing keeps the stored field short and machine-independent (the same
    tree on another drive letter still resolves to its own id), while an empty
    workspace stays empty: "no workspace" means portable, never "match
    nothing".
    """
    text = str(workspace or "").strip().rstrip("\\/").lower()
    if not text:
        return ""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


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


class SelfEvolutionEngine:
    """Owns every learning component with one lifecycle and one config.

    The engine is a **process-level singleton** (see
    :func:`get_shared_evolution_engine`): every agent loop in the process
    binds itself as a *runtime* via :meth:`bind_runtime` and attaches its
    event bus via :meth:`attach`, so there is exactly one memory substrate,
    one arbitration funnel, one dream and one governor -- never one set per
    loop.  Backends and tool registries are loop-owned, so they resolve
    lazily through the live runtime bindings.

    Args:
        event_bus: Optional first event backbone to attach; further loops
            attach their own buses through :meth:`attach` (idempotent per
            bus).
        evolution: An optional prebuilt
            :class:`~encre.improve.evolution.config.EvolutionConfig`; when
            ``None`` the fully-enabled default is created.  The engine takes
            ownership of the config's satellites (learner, optimizer, ...) and
            restores their persisted state exactly once, here.
    """

    def __init__(
        self,
        *,
        event_bus: Any = None,
        evolution: Any = None,
    ) -> None:
        self._started = False
        # -- loop runtimes: weak refs; dead loops prune themselves on resolve
        self._runtime_bindings: list[weakref.ref] = []
        # -- Firmiana control-plane requests (reflect / verify duties the Firmiana
        #    surface or the manage tool asked for).  The governor drains this
        #    every tick; bounded so a runaway caller cannot grow it.
        self._control_requests: deque[dict[str, Any]] = deque()
        # -- buses this engine has attached (id-keyed; attach is idempotent)
        self._attached_buses: set[int] = set()
        # -- machine-initiated (autonomy) runs: session id -> origin stamp.
        # The heartbeat registers each self-run before it starts; the intake
        # door re-stamps every memory candidate the run produces so the
        # evolution graph can trace each node back to its origin run.
        self._autonomy_runs: dict[str, dict[str, Any]] = {}
        # -- surface listeners: sync callbacks(kind, event) mirrored from the
        # attached buses' evolution-relevant events (autonomy runs, funnel
        # verdicts, new candidates).  The desktop server registers one to
        # push a live ``evolution_event`` frame to the renderer.
        self._event_listeners: list[Any] = []
        # -- retained bus references so late surface listeners can still
        # install the mirror subscription on already-attached backbones.
        self._buses: list[Any] = []
        # -- tool-level learning satellites (owned, restored once) ---------
        if evolution is None:
            from encre.improve.evolution.config import EvolutionConfig

            evolution = EvolutionConfig.create_default()
        self.evolution_config = evolution
        self.learner = evolution.learner
        self.optimizer = evolution.optimizer
        self.reflex = evolution.reflex
        self.meta = evolution.meta
        self.reviewer = evolution.reviewer
        self._restore_satellites()
        # Warm the optimizer from persisted telemetry: the newest sessions'
        # tool-call outcomes are replayed in so cross-session evidence informs
        # the very first suggest_strategy / get_fallback call.  Best effort.
        try:
            from encre.improve.evolution.telemetry_replay import replay_telemetry_into

            _replay_stats = replay_telemetry_into(self.optimizer)
            if _replay_stats["events_replayed"]:
                logger.debug(
                    "[evolution] optimizer warmed from telemetry: %s", _replay_stats
                )
        except Exception:
            logger.debug("[evolution] telemetry replay failed", exc_info=True)

        # -- substrate: the memory graph and its single retrieval path -----
        from encre.memdir.layers import MemoryLayerStore
        from encre.memdir.recall import RecallEngine

        self.event_bus = event_bus
        # The workspace scope is assigned when a loop binds (it is unknown
        # here); an unscoped store treats every memory as portable.
        self.memory_layers = MemoryLayerStore()
        self.recall_engine = RecallEngine(self.memory_layers)
        # Provenance door: wrap the graph's single intake so every candidate
        # produced by a registered autonomy run carries its origin stamp into
        # the node metadata.  One wrapper, one door -- the layers stay
        # autonomy-agnostic and every other producer passes through untouched.
        self._graph_intake = self.memory_layers.intake

        def _origin_stamped_intake(candidate: Any) -> Any:
            origin = self._autonomy_runs.get(
                str(getattr(candidate, "session_id", "") or "")
            )
            if origin:
                candidate.metadata = {**dict(candidate.metadata or {}), **dict(origin)}
            return self._graph_intake(candidate)

        self.memory_layers.intake = _origin_stamped_intake  # type: ignore[method-assign]
        # -- the one arbitration funnel (queue -> gate -> write-back) ------
        self.arbitration_queue = None
        self.arbitration_executor = None
        try:
            from encre.memdir.arbitration import (
                ArbitrationExecutor,
                ArbitrationQueue,
                make_arbitration_scorer,
            )

            self.arbitration_queue = ArbitrationQueue()
            self.arbitration_executor = ArbitrationExecutor(
                self.memory_layers,
                self.arbitration_queue,
                bus=event_bus,
                submit_fn=make_arbitration_scorer(self._resolve_backend),
            )
        except Exception:
            logger.warning("[evolution.engine] arbitration funnel unavailable", exc_info=True)
            self.arbitration_queue = None
            self.arbitration_executor = None
        # -- per-turn evolution ---------------------------------------------
        from encre.memdir.curator import MemoryCurator

        self.memory_curator = MemoryCurator(
            self.memory_layers,
            recall_engine=self.recall_engine,
            arbitration=self.arbitration_queue,
        )
        # -- perception satellites ------------------------------------------
        self.competence_tracker = None
        self.style_tracker = None
        self.env_observer = None
        try:
            from encre.memdir.competence import CompetenceTracker

            self.competence_tracker = CompetenceTracker()
        except Exception:
            logger.warning("[evolution.engine] competence tracker unavailable", exc_info=True)
        try:
            from encre.memdir.observe import SessionStyleTracker

            self.style_tracker = SessionStyleTracker()
        except Exception:
            logger.warning("[evolution.engine] style tracker unavailable", exc_info=True)
        try:
            from encre.memdir.observe import EnvironmentObserver

            self.env_observer = EnvironmentObserver()
        except Exception:
            logger.warning("[evolution.engine] environment observer unavailable", exc_info=True)
        # -- the dream: consolidation + distillation, one window ------------
        self.tool_host = None
        self.distiller = None
        self.consolidator = None
        try:
            from encre.improve.evolution.distiller import DreamDistiller
            from encre.memdir.consolidation import load_evolution_config

            _cfg = load_evolution_config()
            # The dream's hands: the live tool registry under a night gate
            # (read-only by default, budgeted, audited).  Resolved through the
            # runtime bindings so it is always *some* live loop's registry.
            from encre.improve.evolution.tool_host import EvolutionToolHost

            self.tool_host = EvolutionToolHost(self._resolve_registry)
            self.distiller = DreamDistiller(
                self.memory_layers,
                queue=self.arbitration_queue,
                tool_host=self.tool_host,
                workspace_getter=self._resolve_workspace,
            )
            from encre.memdir.consolidation import NightlyConsolidator

            self.consolidator = NightlyConsolidator(
                self.memory_layers,
                curator=self.memory_curator,
                queue=self.arbitration_queue,
                executor=self.arbitration_executor,
                distiller=self.distiller,
                dream_hour=int(_cfg.get("autonomy_quiet_start", 0) or 0),
                enabled=bool(_cfg.get("autonomy_enabled", True)),
                # Idle drive: the dream may run whenever the machine is
                # genuinely free (the governor's idle clock), not only at its
                # nightly hour.  Resolved lazily -- the governor is built
                # right after this block, so the probe reads it live.
                idle_probe=lambda: bool(
                    self.proactive.user_idle() if self.proactive else False
                ),
                # The dream announces itself: every completed pass reaches
                # the surface listeners (renderer live feed + graph refresh).
                on_run=lambda summary: self.notify_surface(
                    "dream_run", "dream", summary if isinstance(summary, dict) else {}
                ),
                # The scheduled pass goes through the evolution port's
                # ``reflect`` (snapshot -> dream -> review -> rollback).  The
                # lambda resolves lazily: the port is built a few lines below.
                reflection_hook=lambda: self.reflect(),
            )
        except Exception:
            logger.warning("[evolution.engine] nightly consolidator unavailable", exc_info=True)
            self.tool_host = None
            self.distiller = None
            self.consolidator = None
        # -- the proactive governor (diurnal autonomy, pure math) ----------
        self.proactive = None
        try:
            from encre.improve.evolution.proactive import ProactiveGovernor

            self.proactive = ProactiveGovernor()
        except Exception:
            logger.warning("[evolution.engine] proactive governor unavailable", exc_info=True)
        # -- the Firmiana governor (started in ``start()``): the ONE heartbeat ---
        self.governor: Any = None
        # -- the evolution port: one seam for observe / recall / reflect ----
        # The port is the *only* surface the turn engine talks to; strategies
        # registered here (tool experience, the dream) plus the ones the agent
        # surface adds later (feedback, skill crystallisation) share one
        # lifecycle, one snapshot gate and one probation ledger.
        self.write_gate = None
        self.probation = None
        self.evolution_port = None
        try:
            from encre.improve.evolution.port import (
                DefaultEvolutionPort,
                EvolutionWriteGate,
                MemoryDreamStrategy,
                ProbationLedger,
                ToolExperienceStrategy,
            )

            self.write_gate = EvolutionWriteGate(self.memory_layers)
            self.probation = ProbationLedger()
            self.evolution_port = DefaultEvolutionPort(
                gate=self.write_gate,
                ledger=self.probation,
                competence=self.competence_tracker,
                memory=self.memory_layers,
            )
            self.evolution_port.register(ToolExperienceStrategy(self.learner))
            if self.consolidator is not None:
                self.evolution_port.register(
                    MemoryDreamStrategy(self.consolidator, tool_host=self.tool_host)
                )
        except Exception:
            logger.warning("[evolution.engine] evolution port unavailable", exc_info=True)
            self.evolution_port = None
        if event_bus is not None:
            self.attach(event_bus)

    # ------------------------------------------------------------------
    # Runtime bindings (loop handles)
    # ------------------------------------------------------------------

    def bind_runtime(self, loop: Any) -> None:
        """Register a loop as a live runtime (weakly).

        Backends and tool registries belong to loops; the engine resolves
        them lazily through the newest live binding.  Dead loops prune
        themselves on the next resolve, so no explicit unbind is needed and
        no reference cycle is created.

        Args:
            loop: The :class:`~encre.loop.runner.EncreLoop` (or duck-typed
                runtime exposing ``backend`` / ``tool_registry``).
        """
        if loop is None:
            return
        ref = weakref.ref(loop)
        if not any(existing() is loop for existing in self._runtime_bindings):
            self._runtime_bindings.append(ref)
        # Scope memory to the workspace this loop works in.  Each run enters
        # ``project_scope`` with its own loop's project, so concurrent
        # sessions never overwrite one another; the store default is only
        # seeded once, by the first bound workspace, for work that runs
        # outside any session (autonomy, consolidation).
        project = _project_key(self._workspace_of(loop))
        if project:
            try:
                loop._memory_project = project
            except Exception:
                pass
            if not self.memory_layers.project:
                self.memory_layers.set_project(project)

    def unbind_runtime(self, loop: Any) -> None:
        """Drop one loop's runtime binding (loop closing).

        The engine itself keeps running -- it is process-wide and other live
        sessions still depend on it.  Binding removal is identity-based and
        a no-op for an unknown or already-pruned loop.

        Args:
            loop: The loop whose binding should be removed.
        """
        self._runtime_bindings = [
            ref for ref in self._runtime_bindings if ref() is not loop
        ]

    def mark_autonomy_run(
        self,
        session_id: str,
        *,
        kind: str,
        reason: str,
        parent_session_id: str = "",
    ) -> None:
        """Register a machine-initiated (autonomy) run by its session id.

        Called by the loop heartbeat right before the IDLE self-run starts.
        The registry drives two guarantees: the intake door re-stamps every
        memory candidate the run produces with its origin, and the session
        surfaces can route self-produced sessions away from the user's
        conversation list (their only entry point is the evolution graph).

        Args:
            session_id: Pre-assigned id of the autonomy sub-session.
            kind: Plan kind (``commitment`` or ``memory_groom``).
            reason: Human-readable justification from the plan.
            parent_session_id: The host session that ran the heartbeat.
        """
        sid = str(session_id or "").strip()
        if not sid:
            return
        self._autonomy_runs[sid] = {
            "origin": "autonomy",
            "origin_run": sid,
            "origin_plan": str(kind or ""),
            "origin_reason": str(reason or ""),
            "parent_session_id": str(parent_session_id or ""),
        }
        # Bounded registry: autonomy runs are short-lived; keep the newest.
        if len(self._autonomy_runs) > 64:
            for stale in list(self._autonomy_runs)[:-64]:
                self._autonomy_runs.pop(stale, None)

    def autonomy_origin_for(self, session_id: str) -> dict[str, Any] | None:
        """The origin stamp for a registered autonomy session, or ``None``."""
        return self._autonomy_runs.get(str(session_id or ""))

    # ------------------------------------------------------------------
    # Surface event mirror (renderer push)
    # ------------------------------------------------------------------

    #: Bus kinds mirrored to surface listeners: the evolution timeline's
    #: 产生 (candidate) -> 仲裁 (verdict) steps plus the autonomy heartbeat's
    #: self-run announcements.
    _MIRRORED_KINDS = ("autonomy_run", "arbitration_verdict", "memory_candidate")

    def add_event_listener(self, fn: Any) -> None:
        """Register a sync ``fn(kind, event)`` surface listener.

        Listeners receive the mirrored bus events (see ``_MIRRORED_KINDS``)
        from every attached backbone.  A listener that raises is isolated:
        it is logged and dropped, never propagated into the publisher.  When
        buses were attached before any listener existed, the mirror
        subscription is installed on them here, so late listeners (the
        desktop server registers after the first loop wired) still observe
        every subsequent event.
        """
        if not callable(fn) or fn in self._event_listeners:
            return
        self._event_listeners.append(fn)
        for bus in list(self._buses):
            for mirrored in self._MIRRORED_KINDS:
                try:
                    bus.subscribe(mirrored, self._dispatch_listeners)
                except Exception:
                    logger.debug(
                        "[evolution.engine] late mirror subscribe failed",
                        exc_info=True,
                    )

    def _dispatch_listeners(self, event: Any) -> None:
        """Mirror one bus event to every surface listener (never raises)."""
        if not self._event_listeners:
            return
        kind = str(getattr(event, "kind", "") or "")
        for fn in list(self._event_listeners):
            try:
                fn(kind, event)
            except Exception:
                logger.debug("[evolution.engine] surface listener failed", exc_info=True)
                with contextlib.suppress(ValueError):
                    self._event_listeners.remove(fn)

    def notify_surface(self, kind: str, session_id: str = "", payload: Any = None) -> None:
        """Push a non-bus engine event to the surface listeners.

        The dream's timer thread has no event loop and no bus, so its pass
        completion rides this door instead: same event shape as the mirrored
        bus kinds (``kind`` / ``session_id`` / ``payload``), dispatched to
        the same listeners.  Callable from any thread -- a listener owns its
        own thread safety (the desktop server hops to its loop).
        """
        self._dispatch_listeners(_SurfaceEvent(str(kind or ""), str(session_id or ""), payload))

    def _prune_runtimes(self) -> list[Any]:
        """Drop dead bindings and return the live loops, newest first."""
        live: list[Any] = []
        kept: list[weakref.ref] = []
        for ref in reversed(self._runtime_bindings):
            loop = ref()
            if loop is None:
                continue
            kept.append(ref)
            live.append(loop)
        kept.reverse()
        self._runtime_bindings = kept
        return live

    def _resolve_backend(self) -> Any:
        """Newest live loop backend, or ``None`` when no runtime is bound."""
        for loop in self._prune_runtimes():
            backend = getattr(loop, "backend", None)
            if backend is not None:
                return backend
        return None

    def _resolve_registry(self) -> Any:
        """Newest live loop tool registry, or ``None`` when none is bound."""
        for loop in self._prune_runtimes():
            registry = getattr(loop, "tool_registry", None)
            if registry is not None:
                return registry
        return None

    @staticmethod
    def _workspace_of(loop: Any) -> str:
        """Workspace root exposed by one loop (``""`` when it has none)."""
        config = getattr(loop, "config", None)
        workspace = str(getattr(config, "workspace", "") or "")
        if workspace:
            return workspace
        return str(getattr(loop, "workspace", "") or "")

    def _resolve_workspace(self) -> str:
        """Newest live loop's workspace root, or ``""`` when unresolvable.

        The deep-exploration mining family scans the *user's actual working
        tree*; the workspace belongs to loops, so it resolves through the
        same live bindings as the backend and the registry.
        """
        for loop in self._prune_runtimes():
            workspace = self._workspace_of(loop)
            if workspace:
                return workspace
        return ""

    def _restore_satellites(self) -> None:
        """Load persisted satellite state exactly once (process-wide).

        Previously the loop wiring re-loaded the learner on every loop
        construction; with the singleton engine the restore happens here, at
        the one place the satellites are owned.
        """
        for satellite in (self.learner,):
            load = getattr(satellite, "load", None)
            if load is None:
                continue
            try:
                load()
            except Exception:
                logger.warning(
                    "[evolution.engine] satellite restore failed", exc_info=True,
                )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def attach(self, bus: Any) -> None:
        """Bind graph, curator and satellites to an event backbone.

        Multi-bus by design: every loop attaches its own backbone and each
        bus's ``memory_candidate`` events flow into the *one* shared graph.
        ``attach`` on every component is idempotent per bus, so rebuilding
        the wiring never double-subscribes.  Newly seen buses are also
        bridged into the gateway hook registry (see
        :func:`bridge_gateway_hooks`).
        """
        if bus is None:
            return
        is_new_bus = id(bus) not in self._attached_buses
        self.event_bus = bus
        self._attached_buses.add(id(bus))
        if is_new_bus:
            self._buses.append(bus)
        try:
            self.memory_layers.attach(bus)
            self.memory_curator.attach(bus)
        except Exception:
            logger.warning("[evolution.engine] graph attach failed", exc_info=True)
        if self.competence_tracker is not None:
            try:
                self.competence_tracker.attach(bus)
            except Exception:
                logger.warning(
                    "[evolution.engine] satellite attach failed", exc_info=True,
                )
        bridge_gateway_hooks(bus)
        # Surface mirror: newly seen buses get the listener subscription once
        # (per-bus idempotence matches every other attach above).
        if is_new_bus and self._event_listeners:
            for mirrored in self._MIRRORED_KINDS:
                try:
                    bus.subscribe(mirrored, self._dispatch_listeners)
                except Exception:
                    logger.warning(
                        "[evolution.engine] surface mirror subscribe failed",
                        exc_info=True,
                    )

    def start(self) -> None:
        """Start the engine's daemon side (the Firmiana governor heartbeat).

        The governor is the ONE scheduler of the self-evolution system: it
        drives the dream window (``NightlyConsolidator.maybe_run``), the
        commitment scan, the autonomy self-runs and the Firmiana control-plane
        requests from a single heartbeat -- there is no private dream timer
        thread any more.  Without a running event loop the governor defers;
        loop binds retry via ``ensure_started``.
        """
        if self._started:
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # No loop yet: leave the engine unstarted so the next call made
            # from a running loop (server start, loop wiring) retries instead
            # of permanently latching a dead flag.
            return
        self._started = True
        try:
            from encre.improve.autonomy.governor import get_shared_autonomy_governor

            self.governor = get_shared_autonomy_governor(self)
            self.governor.ensure_started()
        except Exception:
            logger.warning("[evolution.engine] governor start failed", exc_info=True)

    def stop(self) -> None:
        """Stop every daemon side the engine started."""
        governor = getattr(self, "governor", None)
        if governor is not None:
            try:
                governor.stop()
            except Exception:
                logger.debug("[evolution.engine] governor stop failed", exc_info=True)
        self._started = False

    # ------------------------------------------------------------------
    # Stable profile: the structural (non-recall) injection surface
    # ------------------------------------------------------------------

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

    # ------------------------------------------------------------------
    # Surface data
    # ------------------------------------------------------------------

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

    # ------------------------------------------------------------------
    # Firmiana control plane: the management surface Firmiana owns
    # ------------------------------------------------------------------

    #: Bounded request backlog; a runaway Firmiana session cannot grow it.
    _MAX_CONTROL_REQUESTS = 32

    def request_reflect(self, reason: str = "", scope: str = "") -> dict[str, Any]:
        """Queue one reflect (dream consolidation) duty for the governor.

        This is the Firmiana-side *control* channel: unlike the event mirror
        (which only lets Firmiana listen), a reflect request changes what the
        governor runs next.  Bounded and deduplicated -- an identical open
        request is not queued twice.

        Args:
            reason: Human-readable justification (audit + Firmiana report).
            scope: Optional scope hint (``"buffer"`` / ``"all"``).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        entry = {"kind": "reflect", "reason": str(reason or "")[:300], "scope": str(scope or "")}
        queued = self._push_control_request(entry)
        if queued:
            from encre.improve.autonomy.bus import FIRMIANA_SESSION_ID

            self.notify_surface("evo_request", FIRMIANA_SESSION_ID, dict(entry))
        return {"ok": True, "queued": queued, "reason": entry["reason"]}

    def request_memory_review(self, reason: str = "") -> dict[str, Any]:
        """Queue one model-driven memory review duty for the governor.

        The bottom layer only queues the request; the model decides inside
        the bounded self-run whether and how to organize memory through the
        ``memory_*`` tools.

        Args:
            reason: Human-readable justification (audit + Firmiana report).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        entry = {"kind": "memory_review", "reason": str(reason or "")[:300]}
        queued = self._push_control_request(entry)
        if queued:
            from encre.improve.autonomy.bus import FIRMIANA_SESSION_ID

            self.notify_surface("evo_request", FIRMIANA_SESSION_ID, dict(entry))
        return {"ok": True, "queued": queued, "reason": entry["reason"]}

    def request_verify(self, skill_id: str, reason: str = "") -> dict[str, Any]:
        """Queue one skill-verification duty for the governor.

        Args:
            skill_id: Id of the candidate skill to re-verify.
            reason: Human-readable justification (audit + Firmiana report).

        Returns:
            ``{"ok": bool, "queued": bool, "reason": str}``.
        """
        sid = str(skill_id or "").strip()
        if not sid:
            return {"ok": False, "queued": False, "reason": "skill_id required"}
        entry = {"kind": "verify", "skill_id": sid, "reason": str(reason or "")[:300]}
        queued = self._push_control_request(entry)
        if queued:
            from encre.improve.autonomy.bus import FIRMIANA_SESSION_ID

            self.notify_surface("evo_request", FIRMIANA_SESSION_ID, dict(entry))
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
        ``arbitration_veto`` so the Firmiana bus and the renderer timeline see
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
                        "[evolution.engine] veto prior restore failed", exc_info=True,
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

            # Degraded path: the port failed to build, but the nightly
            # guarantee must survive, so the same pass runs raw.
            if self.consolidator is not None:
                try:
                    self.consolidator.run_once()
                    return EvolutionReport(notes=["port unavailable; raw pass ran"])
                except Exception:
                    logger.warning("[evolution.engine] raw wake failed", exc_info=True)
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
            "distiller": self.distiller is not None,
            "tool_host": self.tool_host is not None,
            "proactive": (
                self.proactive.snapshot() if self.proactive is not None else None
            ),
            "evolution_port": (
                self.evolution_port.status() if self.evolution_port is not None else None
            ),
        }


# ----------------------------------------------------------------------
# Process-level singleton
# ----------------------------------------------------------------------

_shared_engine: SelfEvolutionEngine | None = None


def get_running_evolution_engine() -> SelfEvolutionEngine | None:
    """Return the shared engine when it is already running, else ``None``.

    Product-layer surfaces (for example the Firmiana status card) use this
    read-only accessor instead of touching the module-private singleton, and
    must not bootstrap the evolution system as a side effect of a poll.
    """
    return _shared_engine


def record_user_feedback(
    *,
    session_id: str,
    message_id: str,
    rating: str,
    prompt: str = "",
    answer: str = "",
    source: str = "desktop",
) -> dict[str, Any]:
    """Persist one thumbs-up/down rating and route it into self-evolution.

    Every single click lands once in the durable feedback ledger at
    ``<data>/memory/evolution/feedback.jsonl``.  The same click is handed to
    the existing answer-lesson store (thumbs down records a pending rejection,
    thumbs up pairs a surviving answer) and, when the shared engine is
    running, enqueued as a Firmiana-judged arbitration task whose verdict
    decides what durable lesson to write into memory through the regular
    intake path.  No second write path exists.

    Args:
        session_id: Session that owns the rated turn.
        message_id: Server message id of the rated assistant message.
        rating: ``"up"`` or ``"down"``.
        prompt: User request the answer replied to (fallback context).
        answer: Rated assistant reply text (fallback context).
        source: Origin tag for the ledger.

    Returns:
        ``{"recorded", "queued", "task_id", "feedback_key"}``; ``recorded``
        is ``False`` only when the rating is invalid.
    """
    import hashlib
    import time

    from encre.paths import get_data_dir
    from encre.storage.io import append_jsonl

    rating_value = str(rating or "").strip().lower()
    if rating_value not in ("up", "down"):
        return {
            "recorded": False,
            "queued": False,
            "task_id": "",
            "feedback_key": "",
            "error": "rating must be up or down",
        }
    feedback_key = hashlib.sha1(
        f"{session_id}:{message_id}:{rating_value}".encode("utf-8")
    ).hexdigest()[:16]
    record = {
        "ts": time.time(),
        "feedback_key": feedback_key,
        "session_id": str(session_id or ""),
        "message_id": str(message_id or ""),
        "rating": rating_value,
        "prompt": " ".join(str(prompt or "").split())[:8000],
        "answer": " ".join(str(answer or "").split())[:8000],
        "source": str(source or "desktop"),
    }
    try:
        append_jsonl(
            str(get_data_dir() / "memory" / "evolution" / "feedback.jsonl"),
            record,
        )
    except Exception:
        logger.warning("[evolution.engine] feedback ledger append failed", exc_info=True)
    try:
        from encre.improve.evolution.answer_lessons import get_shared_lesson_store

        lessons = get_shared_lesson_store()
        if rating_value == "down":
            lessons.record_rejection(
                record["prompt"],
                record["answer"],
                source=f"rating:{record['source']}",
            )
        else:
            lessons.note_accepted_answer(record["prompt"], record["answer"])
    except Exception:
        logger.debug("[evolution.engine] answer lesson feedback failed", exc_info=True)
    task = None
    engine = get_running_evolution_engine()
    if engine is not None:
        queue = getattr(engine, "arbitration_queue", None)
        if queue is not None:
            try:
                task = queue.enqueue_feedback(record)
            except Exception:
                logger.warning("[evolution.engine] feedback enqueue failed", exc_info=True)
    return {
        "recorded": True,
        "queued": task is not None,
        "task_id": str(getattr(task, "task_id", "") or ""),
        "feedback_key": feedback_key,
    }


def get_shared_evolution_engine(evolution: Any = None) -> SelfEvolutionEngine:
    """Return the process-wide :class:`SelfEvolutionEngine`, creating it once.

    This is the only supported construction path: every loop binds as a
    runtime instead of building its own engine, so memory, the dream, the
    funnel and the governor are strictly one-per-process.  The *first*
    caller's ``evolution`` config is adopted (its satellites are restored
    exactly once); later callers' configs are ignored with a debug note --
    learning state must not silently fork per loop.

    Args:
        evolution: Seed config for the first creation; ignored afterwards.

    Returns:
        The shared engine singleton.
    """
    global _shared_engine
    if _shared_engine is None:
        _shared_engine = SelfEvolutionEngine(evolution=evolution)
    elif evolution is not None and evolution is not _shared_engine.evolution_config:
        logger.debug(
            "[evolution.engine] later seed config ignored; the shared engine "
            "already owns one (one owner, never two)"
        )
    # Idempotent retry: an earlier creation from a thread without a running
    # loop left the daemon side deferred, so a running-loop caller starts it.
    _shared_engine.start()
    return _shared_engine


# ----------------------------------------------------------------------
# Gateway hook bridge (plugin admission surface)
# ----------------------------------------------------------------------

#: Bus-kind -> gateway hook-kind map.  The gateway hook registry
#: (:mod:`encre.gateway.hooks`) is the admission surface IM-platform plugins
#: and hook scripts already consume; this bridge mirrors the memory and
#: skill events of the loop backbone onto it so plugin authors see one
#: uniform event vocabulary, without any second wiring path.
_HOOK_KIND_MAP: dict[str, str] = {
    "memory_candidate": "memory:candidate",
    "arbitration_verdict": "memory:verdict",
    "arbitration_veto": "memory:veto",
    "autonomy_run": "agent:autonomy_run",
    "skill_proposed": "skill:proposed",
    "skill_promoted": "skill:promoted",
    "skill_rejected": "skill:rejected",
    "skill_disabled": "skill:disabled",
}

#: Bus ids already bridged (one subscriber set per bus, never two).
_bridged_buses: set[int] = set()


class _SurfaceEvent:
    """Minimal event shape for non-bus engine notifications.

    The dream's completion has no bus behind it (the consolidator's timer
    thread predates any loop), so it rides this shape through
    :meth:`SelfEvolutionEngine.notify_surface` -- ``kind`` / ``session_id``
    / ``payload``, exactly what mirrored bus events expose.
    """

    __slots__ = ("kind", "session_id", "payload")

    def __init__(self, kind: str, session_id: str = "", payload: Any = None) -> None:
        self.kind = kind
        self.session_id = session_id
        self.payload = payload


#: Fire-and-forget hook tasks, held so they cannot be garbage-collected
#: mid-flight (asyncio only keeps weak references to bare tasks).
_hook_fire_tasks: set[asyncio.Task[None]] = set()


def emit_gateway_hook(kind: str, payload: Any) -> None:
    """Fire one gateway hook event, fire-and-forget and fully defensive.

    Resolves the running event loop at call time: emissions from inside a
    turn (the normal case) are scheduled as tasks on that loop; emissions
    without a running loop (a daemon thread) are dropped with a debug note,
    because hook handlers are async and must ride a loop.

    The registry is obtained through the kernel injection seam
    (:func:`encre.kernel.services.get_gateway_hook_registry`), so the harness
    never imports the product gateway.  When no host registered a factory the
    emission is a no-op.

    Args:
        kind: Gateway hook kind (e.g. ``"memory:verdict"``).
        payload: Opaque context dict handed to the handlers.
    """
    try:
        from encre.kernel import services as _kernel_services

        registry = _kernel_services.get_gateway_hook_registry()
        if registry is None:
            return

        async def _fire() -> None:
            try:
                await registry.emit(kind, payload if isinstance(payload, dict) else {})
            except Exception:
                logger.debug("[evolution.engine] hook emit failed", exc_info=True)

        loop = asyncio.get_running_loop()
        task = loop.create_task(_fire())
        _hook_fire_tasks.add(task)
        task.add_done_callback(_hook_fire_tasks.discard)
    except RuntimeError:
        logger.debug("[evolution.engine] no running loop; hook %s dropped", kind)
    except Exception:
        logger.debug("[evolution.engine] gateway hooks unavailable", exc_info=True)


def bridge_gateway_hooks(bus: Any) -> None:
    """Subscribe one bridge per bus mirroring memory/skill events to hooks.

    Idempotent per bus instance; every failure is swallowed -- the bridge is
    an observational courtesy and must never disturb the loop's backbone.

    Args:
        bus: The event backbone (``subscribe(kind, handler)`` semantics).
    """
    if bus is None or id(bus) in _bridged_buses:
        return
    _bridged_buses.add(id(bus))

    def _make_forwarder(hook_kind: str):
        def _forward(event: Any) -> None:
            try:
                payload = getattr(event, "payload", None)
                emit_gateway_hook(hook_kind, payload if isinstance(payload, dict) else {"raw": repr(payload)})
            except Exception:
                logger.debug("[evolution.engine] bridge forward failed", exc_info=True)
        return _forward

    for bus_kind, hook_kind in _HOOK_KIND_MAP.items():
        try:
            bus.subscribe(bus_kind, _make_forwarder(hook_kind))
        except Exception:
            logger.debug(
                "[evolution.engine] bridge subscribe failed for %s", bus_kind,
                exc_info=True,
            )
