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

from encre.logging_config import get_logger

"""Top-level :class:`EncreAgent` facade that wires every harness subsystem
into a single, runable object.

The harness is composed of many cooperating subsystems — a tool registry,
a hook system, a skill registry, a safety engine, an error-recovery engine,
a session, a profile/soul/memory system, a plugin host, and the
:class:`EncreLoop` that drives an actual LLM turn.  :class:`EncreAgent` is
the assembly point: it owns the configuration, constructs each subsystem
(either from the caller or from sensible defaults), and then passes them all
into :class:`EncreLoop` so that a single call to :meth:`run` produces the
stream of agent events that the front-end consumes.

The module also owns the process-wide singletons for the shared skill and
plugin registries.  Those registries are intentionally shared so that
multiple agents in the same process (e.g. server + background cron jobs) do
not re-discover the same EA packages or re-import the same plugin modules.
The singletons are lazily constructed and guarded by locks so that concurrent
agent creation never triggers a double-discovery.
"""

import asyncio
import contextlib
import os
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from encre.delegation.orchestration import EncreSwarmSession
    from encre.goal import EncreGoalLoop

from encre.config import EncreConfig
from encre.contracts.evolution import EvolutionSignal, EvolutionSignalKind
from encre.hooks.file_loader import load_project_hooks
from encre.hooks.system import EncreHookSystem
from encre.improve.evolution.config import EvolutionConfig
from encre.improve.feedback.learner import EncreFeedbackLearner

# Shared registries and project-layout constants are owned by the kernel
# (``encre.kernel.services``) so the loop never has to import this surface
# module.  The historical private names are kept as aliases for callers that
# still import them from ``encre.agent``.
from encre.kernel.services import create_persona, ensure_plugins_discovered
from encre.kernel.services import (
    shared_plugin_registry as _get_shared_plugin_registry,
)
from encre.kernel.services import (
    shared_plugin_registry_raw as _get_shared_plugin_registry_raw,
)
from encre.kernel.services import (
    shared_skill_registry_raw as _get_shared_skill_registry_raw,
)
from encre.loop import EncreLoop
from encre.memdir.system import EncreMemorySystem
from encre.modes.mode_profiles import AgentMode
from encre.plugins.host import PluginHost
from encre.plugins.registry import PluginRegistry
from encre.recovery import RecoveryEngine
from encre.safety import EncreSafetyEngine
from encre.session import EncreSession
from encre.skills.bundled import create_bundled_skills
from encre.skills.registry import EncreSkillRegistry
from encre.slash_commands import (
    EncreCommandRegistry,
    load_project_commands,
    load_user_commands,
)
from encre.telemetry import EncreTelemetry
from encre.tools.registry import ToolRegistry
from encre.utils.types import AgentEvent, TextDelta, ToolCallStart, ToolProgress

logger = get_logger(__name__)

# Process-wide state for the harness-internal built-in skills and the
# plugin-owned skills mirrored onto the shared skill registry.  User-facing
# skills are plugin contributions only: the old user/project/EA-package disk
# scanners are gone, so the shared registry is reconciled from activated
# plugins (``sync_shared_plugin_skills``) instead.
_BUNDLED_SKILLS_LOADED = False
_SHARED_PLUGIN_SKILLS: dict[str, Any] = {}


def _ensure_bundled_skills_loaded(registry: EncreSkillRegistry) -> None:
    """Register the harness-internal built-in skills on *registry*.

    Only programmatic skills (``create_bundled_skills``) and the static
    ``skills/builtin`` guides for the mandatory built-in tools live here.
    User, project and EA-package skill directories are intentionally not
    scanned: every user-facing skill is owned by an activated plugin.
    """
    global _BUNDLED_SKILLS_LOADED
    if _BUNDLED_SKILLS_LOADED and registry.list_all():
        return
    create_bundled_skills(registry)
    from encre.skills.types import SkillSource

    _builtin_skills_dir = os.path.join(os.path.dirname(__file__), "skills", "builtin")
    if os.path.isdir(_builtin_skills_dir):
        try:
            registry.load_from_dir(_builtin_skills_dir, source=SkillSource.BUNDLED)
        except Exception as e:  # pragma: no cover - defensive
            logger.warning(f"Failed to load builtin tool skills: {e}")
    _BUNDLED_SKILLS_LOADED = True


def sync_shared_plugin_skills() -> None:
    """Reconcile the shared skill registry with activated plugins' skills.

    Skills are plugin contributions: the registry keeps exactly the skills
    returned by ``PluginRegistry.get_all_skills()`` for currently activated
    plugins.  Deactivated/uninstalled plugins' skills and any legacy
    hand-written entries are withdrawn instead of lingering in the catalogue.
    """
    registry = _get_shared_skill_registry_raw()
    for name, skill in list(_SHARED_PLUGIN_SKILLS.items()):
        if registry.lookup(name) is skill:
            registry.unregister(name)
    _SHARED_PLUGIN_SKILLS.clear()
    plugin_registry = _get_shared_plugin_registry_raw()
    try:
        skills = plugin_registry.get_all_skills()
    except Exception:
        logger.debug("Failed to read plugin skills", exc_info=True)
        skills = []
    for skill in skills:
        registry.register(skill)
        skill_name = getattr(skill, "name", "")
        if skill_name and registry.lookup(skill_name) is skill:
            _SHARED_PLUGIN_SKILLS[skill_name] = skill


class _PluginBackendAdapter:
    """Expose a plugin-provided backend class through the adapter registry.

    Plugin manifests declare ``name -> BaseBackend subclass`` pairs, while
    :class:`~encre.backends.adapter_registry.AdapterRegistry` stores adapter
    *instances* satisfying the structural ``name``/``matches``/``create``
    contract. This wrapper bridges the two shapes: the manifest name becomes
    the registry key, and ``create`` forwards the factory kwargs to the
    plugin's backend class constructor.
    """

    def __init__(self, name: str, backend_cls: type) -> None:
        self.name = name
        self._backend_cls = backend_cls

    def matches(self, config: Any) -> bool:
        return config.backend_type == self.name

    def create(self, config: Any) -> Any:
        return self._backend_cls(**config.kwargs)

    def model_info(self, model_name: str, config: Any = None) -> None:
        return None


def _get_shared_skill_registry() -> EncreSkillRegistry:
    """Return the process-wide skill registry, populated from active plugins.

    Internal built-in skills (hidden tool guides + programmatic skills) are
    registered once; every user-facing skill is mirrored from the activated
    plugins via :func:`sync_shared_plugin_skills`.
    """
    registry = _get_shared_skill_registry_raw()
    _ensure_bundled_skills_loaded(registry)
    sync_shared_plugin_skills()
    return registry


class EncreAgent:
    """The top-level agent facade: configuration, subsystems, and the loop.

    Construction is cheap by default: subsystems are created from the
    caller's explicit arguments when provided, otherwise from defaults that
    follow the standard per-user data directory layout.  Plugin discovery and
    skill loading are the two expensive steps and both can be deferred with
    ``defer_plugins=True``; the actual loading happens off the event loop on
    the first call to :meth:`run` (via :meth:`ensure_plugins_loaded`).

    A single agent instance is *not* thread-safe: each caller should own its
    own :class:`EncreAgent` (or share one through an ``asyncio`` lock).  The
    shared registries live at module scope and are the only piece that is
    safe to hand out to many agents.
    """

    def __init__(
        self,
        config: EncreConfig | None = None,
        tool_registry: ToolRegistry | None = None,
        hook_system: EncreHookSystem | None = None,
        memory_system: EncreMemorySystem | None = None,
        profile_system: Any = None,
        soul_system: Any = None,
        skill_registry: EncreSkillRegistry | None = None,
        command_registry: EncreCommandRegistry | None = None,
        safety: EncreSafetyEngine | None = None,
        recovery: RecoveryEngine | None = None,
        plugin_registry: PluginRegistry | None = None,
        feedback: EncreFeedbackLearner | None = None,
        mode: Any = None,
        defer_plugins: bool = False,
    ) -> None:
        from encre.config import get_data_dir

        self.config = config or EncreConfig()
        self.tool_registry = tool_registry or ToolRegistry()
        self.hook_system = hook_system or EncreHookSystem()
        if memory_system is not None:
            self.memory_system = memory_system
        else:
            self.memory_system = EncreMemorySystem(str(get_data_dir() / "memory"))
        if profile_system is not None:
            self.profile_system = profile_system
        else:
            self.profile_system = None
        if soul_system is not None:
            self.soul_system = soul_system
        else:
            self.soul_system = None
        # Persona (identity files + user profile) persists encrypted data, so
        # it is host-provided.  Only ask the provider when the caller supplied
        # neither collaborator; a host that registered nothing keeps both
        # ``None`` and the agent writes no persona files.
        if self.profile_system is None and self.soul_system is None:
            self.profile_system, self.soul_system = create_persona(str(get_data_dir() / "memory"))
        self.safety = safety or EncreSafetyEngine(
            self.config, workspace=str(self.config.workspace or "")
        )
        self.recovery = recovery or RecoveryEngine()
        self.feedback = feedback or EncreFeedbackLearner()
        self.session = EncreSession(self.config)
        # Inject built-in sub-agents (hidden from settings UI).  These are
        # appended only when the user has not already defined a same-named
        # agent, so user config always wins over the shipped defaults.
        from encre.agents.builtin import get_builtin_sub_agents
        from encre.config import SubAgentConfig as _SubAgentConfig

        normalized_sub_agents = []
        for sa in self.config.sub_agents or []:
            if isinstance(sa, dict):
                try:
                    sa = _SubAgentConfig.from_dict(sa)
                except Exception:
                    continue
            if sa is not None:
                normalized_sub_agents.append(sa)
        self.config.sub_agents = normalized_sub_agents
        existing_names = {sa.name for sa in self.config.sub_agents}
        for builtin in get_builtin_sub_agents():
            if builtin.name not in existing_names:
                self.config.sub_agents.append(builtin)
        self.telemetry = EncreTelemetry(
            enabled=self.config.telemetry_enabled,
            otlp_config=self.config,
        )
        self.evolution = EvolutionConfig.create_default()
        # Capability profile: one engine, distinct per-mode behaviour.
        # Defaults to GENERAL when unset so existing callers are unchanged.
        self.mode = mode or AgentMode.GENERAL
        if plugin_registry is not None:
            self.plugin_registry = plugin_registry
        elif defer_plugins:
            # Do not trigger discovery here: the caller wants construction to
            # return immediately and will await ``ensure_plugins_loaded`` later.
            self.plugin_registry = _get_shared_plugin_registry_raw()
        else:
            self.plugin_registry = _get_shared_plugin_registry()
        # Resync live contributions whenever the shared registry's plugin set
        # changes after startup (install / activate / deactivate / uninstall).
        # The callback is inert until this agent has loaded its plugins.
        with contextlib.suppress(Exception):
            self.plugin_registry.add_change_listener(self._on_plugins_changed)
        self.skill_registry = skill_registry or (
            _get_shared_skill_registry_raw() if defer_plugins else _get_shared_skill_registry()
        )
        # Slash commands follow the same project-discovery pattern as
        # skills: builtin commands stay registered, project-level
        # ``.encre/commands`` and ``.claude/commands`` files are layered
        # on top with priority-based merging.  User-level commands (home
        # directory + settings.json) are loaded first and persist across
        # workspace switches; project commands reload per workspace.
        self.command_registry = command_registry or EncreCommandRegistry()
        load_user_commands(self.command_registry)
        load_project_commands(self.config.workspace, self.command_registry)
        # Wire user hooks into the live hook system.  Which hook set an agent
        # gets is decided by the agent *mode*, not the session:
        #   * workspace  -> the project's own files PLUS that project's bucket
        #                   in the unified store (one bucket per workspace)
        #   * general /
        #     automation -> the unified mode-scoped store
        #   * idle       -> reuses the general list (internal self-run)
        # Two workspace-mode sessions on different projects therefore see
        # different hook sets, while every session sharing a mode and project
        # sees the same one.
        if self.config.workspace:
            try:
                load_project_hooks(
                    self.hook_system,
                    self.config.workspace,
                    trusted=bool(getattr(self.config, "trust_project_hooks", False)),
                )
            except Exception as e:  # pragma: no cover - defensive
                logger.warning("Failed to load project hooks: %s", e)
        try:
            from encre.hooks.store import apply_hooks_for_mode

            apply_hooks_for_mode(
                self.hook_system,
                self.mode,
                self.config.workspace or None,
            )
        except Exception as e:  # pragma: no cover - defensive
            logger.warning("Failed to load mode hooks: %s", e)
        if self.config.workspace:
            # Apply OpenAI Codex CLI configuration (AGENTS.md chain,
            # ``agents.<name>``, ``skills.config``, ``approval_policy``,
            # ``mcp_servers``) onto Encre's existing subsystems.
            try:
                from encre.codex_compat import apply_codex_config

                apply_codex_config(self, self.config.workspace)
            except Exception as e:  # pragma: no cover - defensive
                logger.warning("Failed to apply Codex config: %s", e)
        self.loop = EncreLoop(
            self.config,
            self.session,
            self.tool_registry,
            self.hook_system,
            self.safety,
            self.memory_system,
            profile_system=self.profile_system,
            soul_system=self.soul_system,
            skill_registry=self.skill_registry,
            telemetry=self.telemetry,
            evolution=self.evolution,
            recovery=self.recovery,
            feedback=self.feedback,
            mode=self.mode,
            # Port injection (kernel must not import encre.agent): hand the
            # loop our own constructor so SubAgentRunner spawns sub-agents
            # through the seam instead of reaching back into the surface.
            agent_factory=EncreAgent,
        )
        with contextlib.suppress(Exception):
            self.loop._rules_loader.set_plugin_registry(self.plugin_registry)
        self._wire_tools()
        self._plugin_host = PluginHost(
            tool_registry=self.tool_registry,
            hook_system=self.hook_system,
            memory=self.soul_system,
            service_registry=self.loop.services,
        )
        self._plugins_loaded = False
        if not defer_plugins:
            self._load_plugins()
        # MCP lifecycle (lazy init on first run): connecting to every
        # configured MCP server is expensive and depends on the plugin
        # contributions being in place, so it is deferred until the first
        # turn rather than at construction time.
        self._mcp_manager: Any = None
        self._mcp_initialized = False
        # Skill-learning engine: crystallises repeated tool patterns into
        # auto-generated skills on the main agent path (started lazily on
        # first run, fed after each run, stopped on close).
        from encre.improve.learning.engine import LearningEngine

        self._learning_engine = LearningEngine(self)
        self._bind_evolution_strategies()
        # Engine-install bridge: computer-use sessions call this when
        # the bundled chromium binary is missing; we yield the
        # resulting events to the agent's stream so the user (not the
        # LLM) sees the prompt.
        from encre.computer.engine_bridge import EngineRequester

        self._engine_requester = EngineRequester()
        self._install_engine_requester()

    def _bind_evolution_strategies(self) -> None:
        """Register the surface-owned evolution strategies on the live port.

        Feedback and skill crystallisation are owned by the agent surface (the
        learner and the crystallisation engine live here), while the port is
        engine-owned; this is the one place they meet.  Registration is
        idempotent by strategy name, so an agent reset never double-registers.
        """
        port = getattr(self.loop, "evolution_port", None)
        if port is None:
            return
        from encre.improve.evolution.port import (
            FeedbackStrategy,
            SkillCrystallisationStrategy,
        )

        port.register(FeedbackStrategy(self.feedback))
        port.register(SkillCrystallisationStrategy(lambda: self._learning_engine))

    @property
    def plugin_host(self) -> PluginHost:
        """The plugin host (surface accumulators for server/frontend)."""
        return self._plugin_host

    @property
    def evolution_port(self) -> Any:
        """The kernel's self-evolution seam (read-only surface view)."""
        return getattr(self.loop, "evolution_port", None)

    def _install_engine_requester(self) -> None:
        """Propagate the engine-install requester to all tools that
        need it (computer, browser, etc.).  Idempotent.

        We import the module-level ``set_engine_requester`` function
        from each tool module and call it -- this sets the requester
        on the singleton session so that any subsequent browser /
        desktop action routes the install prompt through the requester
        instead of returning an error to the LLM.
        """
        from encre.tools.runtime import configure_browser_engine_requester

        configure_browser_engine_requester(self._engine_requester)

    def set_engine_emit(self, emit: Any) -> None:
        """Install the immediate-emit hook on the engine requester.

        Called by the WebSocket router with a callable that
        serializes an :class:`EngineInstallRequest` and sends it
        over the wire.  After this is set, the requester will
        fire the event the moment a browser / desktop session
        asks for an install, *without* waiting for the agent's
        event loop to tick -- so the desktop dialog pops up
        promptly even when the loop is blocked on the tool call.
        """
        self._engine_requester.set_emit(emit)

    def resolve_engine_install(self, request_id: str, choice: str) -> bool:
        """Called by the WebSocket layer when the user picks an
        option from the desktop dialog.  Returns True if the
        request was found and resolved; False when the request id
        is unknown (already answered or expired).
        """
        return self._engine_requester.resolve(request_id, choice)

    async def run(
        self,
        prompt: str,
        system_prompt: str | None = None,
        custom_instructions: str = "",
        *,
        output_schema: dict | type | None = None,
    ) -> AsyncGenerator[AgentEvent]:
        """Execute one user turn and yield the resulting agent events.

        This is the primary entry point used by the WebSocket and CLI
        front-ends.  It ensures deferred plugin loading is complete,
        initialises MCP connections on first use, forwards every pending
        engine-install request ahead of the next tool event so the dialog
        pops up promptly, and then runs the post-run bookkeeping (profile
        inference, soul preference learning, skill crystallisation) after
        the last event has been yielded.
        """
        # Ensure deferred plugin loading has completed before the first turn,
        # so the full tool/skill set is registered without blocking construction.
        await self.ensure_plugins_loaded()
        try:
            from encre.improve.autonomy.governor import get_shared_autonomy_governor

            governor = get_shared_autonomy_governor(getattr(self.loop, "evolution_engine", None))
            governor.ensure_started()
        except Exception:
            logger.debug("[agent] firmiana governor start failed", exc_info=True)
        # Lazy-init MCP connections on first run
        if not self._mcp_initialized:
            await self._init_mcp()
            self._mcp_initialized = True
        tool_names: list[str] = []
        slash_commands = [cmd.to_dict() for cmd in self.command_registry.list_all()]
        async for event in self.loop.run(
            prompt,
            system_prompt,
            custom_instructions=custom_instructions,
            slash_command_mode=self.config.slash_command_mode,
            slash_commands=slash_commands,
            output_schema=output_schema,
        ):
            if isinstance(event, ToolCallStart):
                tool_names.append(event.name)
            elif isinstance(event, ToolProgress):
                tool_names.append(event.tool_name)
            # Forward every pending engine-install request before
            # we yield any other event from the tool, so the dialog
            # can pop up promptly and the tool's await on the
            # requester future resolves cleanly.
            async for req in self._engine_requester.drain():
                yield req
            yield event
        async for req in self._engine_requester.drain():
            yield req
        # Trigger async profile inference after session completes
        if hasattr(self, "profile_system") and self.profile_system is not None:
            try:
                self._profile_inference_task = asyncio.create_task(
                    self.profile_system.infer_from_session(self.session.messages, self.loop.backend)
                )
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

        # Post-run deep user learning: the model itself reads the recent
        # conversation and extracts durable facts about the user (language-
        # agnostic, confidence-scored, structured).  Fired as a detached task
        # so the response stream is never blocked; the method is fully
        # exception-isolated and self-throttling.
        if getattr(self, "soul_system", None) is not None:
            _task = asyncio.create_task(self._deep_learn_user(prompt))
            self._deep_learn_task = _task  # retain reference (fire-and-forget)

        # Turn-end evidence: skill crystallisation (and any future turn-level
        # strategy) consumes it through the one evolution port, and the same
        # signal lands in the session trajectory.  The strategy schedules the
        # existing LearningEngine on the live loop, so crystallisation never
        # delays the response.
        if tool_names:
            self.loop._emit_evolution(
                EvolutionSignal(
                    kind=EvolutionSignalKind.TURN_END,
                    intent=prompt,
                    tools=list(tool_names),
                    session_id=str(getattr(self.session, "id", "") or ""),
                    turn=int(getattr(self.session, "turn_count", 0) or 0),
                )
            )

    #: Deep-learning throttle: minimum seconds between model extraction
    #: passes, and the state file recording the last pass (survives restarts,
    #: so a fresh process does not immediately re-spend the budget).
    _DEEP_LEARN_MIN_INTERVAL = 600.0

    async def _deep_learn_user(self, prompt: str) -> None:
        """Model-driven deep user learning for the normal chat path.

        The model itself reads the recent conversation and extracts durable
        facts about the user -- preferences, habits, tech stack, working
        style, expectations of the agent -- as structured, confidence-scored
        statements in the user's own language.  No syntactic gate: the model
        judges meaning, so any language and any phrasing works.

        Write-back uses the same two channels as everything else: a bounded
        note to the soul USER.md, and one ``intake`` per fact into the memory
        graph -- the graph's own dedup/merge turns a recurring fact into
        growing confidence, and the stable-profile gate is what eventually
        promotes it into the system prompt.  No parallel substrate.

        Throttling keeps the cost bounded: at most one extraction pass per
        interval, recorded in a persisted ledger so restarts honour it, and
        a per-agent hash set suppresses re-learning an already-learned
        statement within this process.  Every failure degrades to skipping
        the pass; learning must never break the response path.
        """
        import hashlib
        import json as _json
        import time as _time

        soul = self.soul_system
        if soul is None or not getattr(soul, "_loaded", True):
            return
        text = (prompt or "").strip()
        if len(text) < 8:
            return

        # Throttle (persisted): one model pass per interval, process-wide.
        now = _time.time()
        state_path = None
        try:
            from encre.paths import get_data_dir
            from encre.storage.io import read_json, write_json

            state_path = str(get_data_dir() / "memory" / "evolution" / "inline_learn.json")
            try:
                state = read_json(state_path)
            except Exception:
                state = {}
            if not isinstance(state, dict):
                state = {}
            if now - float(state.get("ts", 0.0) or 0.0) < self._DEEP_LEARN_MIN_INTERVAL:
                return
            write_json(state_path, {"ts": now})
        except Exception:
            logger.debug("[agent] deep-learn throttle state unavailable", exc_info=True)

        # Recent user turns as the extraction corpus (current prompt last).
        corpus: list[str] = []
        try:
            for msg in self.session.messages:
                if str((msg or {}).get("role", "")) != "user":
                    continue
                body = " ".join(str((msg or {}).get("content", "") or "").split())
                if body:
                    corpus.append(body[:400])
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        if text and text not in corpus:
            corpus.append(" ".join(text.split())[:400])
        corpus = corpus[-6:]
        if not corpus:
            return

        backend = getattr(getattr(self, "loop", None), "backend", None)
        if backend is None:
            return
        try:
            from encre.utils.backend_clone import thinking_off_clone
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            return
        learner = thinking_off_clone(backend)
        if learner is None:
            return

        system_prompt = (
            "You are the user-understanding module of an AI agent. You read a "
            "recent conversation excerpt and extract DURABLE facts about the "
            "user themself: preferences, habits, tech stack, working style, "
            "environment, and what they expect the agent to do differently. "
            "Extract what holds across sessions -- not one-off task content, "
            "not trivia about the conversation. Understand ANY language the "
            "user writes in; write each statement in that same language as a "
            "single standalone sentence a stranger could read. Answer with "
            "EXACTLY ONE JSON array and nothing else:\n"
            '[{"statement": "<standalone sentence>", '
            '"type": "preference|fact|decision|lesson", '
            '"confidence": <0.0-1.0>}]\n'
            "Return [] when nothing durable is present. Never invent; every "
            "statement must be grounded in the excerpt. No markdown, no "
            "commentary."
        )
        excerpt = "\n\n".join(f"- {line}" for line in corpus)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Conversation excerpt:\n{excerpt}"},
        ]
        from encre.model_gateway import ModelGateway

        full_text = ""
        try:
            full_text = await ModelGateway(learner).complete(messages, max_tokens=400)
        except Exception:
            logger.warning("[agent] deep-learn model call failed", exc_info=True)
            return
        match = None
        try:
            import re as _re

            match = _re.search(r"\[.*\]", full_text, _re.DOTALL)
        except Exception:
            match = None
        if match is None:
            return
        try:
            items = _json.loads(match.group(0))
        except Exception:
            return
        if not isinstance(items, list):
            return

        # Per-process dedup: never re-learn a statement already learned here.
        seen = getattr(self, "_deep_learned", None)
        if seen is None:
            seen = set()
            self._deep_learned = seen
        _ALLOWED_TYPES = {"preference", "fact", "decision", "lesson"}
        session_id = str(getattr(getattr(self, "session", None), "id", "") or "")
        notes: list[str] = []
        try:
            from encre.improve.evolution.engine import get_shared_evolution_engine
            from encre.memdir.judgment import MemoryCandidate

            engine = get_shared_evolution_engine()
            intake = getattr(getattr(engine, "memory_layers", None), "intake", None)
        except Exception:
            intake = None
        for item in items[:6]:
            if not isinstance(item, dict):
                continue
            statement = " ".join(str(item.get("statement", "") or "").split())
            node_type = str(item.get("type", "") or "").strip().lower()
            if len(statement) < 8 or node_type not in _ALLOWED_TYPES:
                continue
            try:
                confidence = float(item.get("confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if not 0.0 <= confidence <= 1.0 or confidence < 0.30:
                continue
            key = hashlib.sha1(statement.lower().encode("utf-8")).hexdigest()[:16]
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > 128:
                for stale in list(seen)[:-128]:
                    seen.discard(stale)
            notes.append(statement)
            if callable(intake):
                try:
                    intake(
                        MemoryCandidate(
                            content=statement,
                            significance=max(0.30, min(0.85, confidence)),
                            reasons=["model deep-learning (post-run extraction)"],
                            source_refs=[f"prompt:{session_id}"],
                            suggested_type=node_type,
                            session_id=session_id,
                            metadata={"origin": "deep_learning", "source": "chat_history"},
                        )
                    )
                except Exception:
                    logger.debug("[agent] deep-learn intake failed", exc_info=True)
        if notes:
            with contextlib.suppress(Exception):
                soul.append_user_note("Learned about the user: " + "; ".join(notes) + ".")

    async def run_with_tools(
        self,
        prompt: str,
        tools: list[Any],
        system_prompt: str | None = None,
    ) -> AsyncGenerator[AgentEvent]:
        """Run a single turn with an additional set of tools registered first.

        Useful for one-shot scripting where the caller has its own tool
        objects (e.g. a custom file tool for a test harness) and does not
        want to register them permanently on :attr:`tool_registry`.  The
        tools are registered before the loop starts so the LLM can see them
        in the first payload; they remain registered for the lifetime of the
        agent afterwards.
        """
        for tool in tools:
            self.tool_registry.register(tool)
        async for event in self.run(prompt, system_prompt):
            yield event

    def add_message(self, role: str, content: str, **kwargs: Any) -> None:
        """Append a message directly to the session transcript.

        Use this to seed the session with context the LLM should see on the
        next turn (system reminders, prior conversation history from an
        import, tool result rehydrations).  The message is added to
        :attr:`session.messages` so it participates in the next payload build
        without going through the loop's hook pipeline.
        """
        self.session.add_message(role, content, **kwargs)

    def rebuild_backend(self) -> None:
        """Recreate the loop's backend from current config.

        Call this after changing config.backend_type, config.api_key,
        config.base_url, or config.model so the backend instance matches
        the updated settings.  The active model's resolved context window
        is forwarded so compaction thresholds follow the model switch
        immediately (e.g. 1M -> 256K must trigger compaction on the next
        turn, not keep using the old window).
        """
        from encre.backend import create_backend as _cb

        active_model = self.config.get_active_model()
        thinking_config = active_model.thinking_config or self.config.thinking_config
        # apply_active_model() may have injected context_window into
        # backend_kwargs; drop it so the explicit kwarg below cannot
        # collide.  The sampling keys are spread explicitly, so a stale
        # backend_kwargs copy is dropped too.
        _sampling = self.config.active_model_sampling_overrides()
        _backend_kwargs = {
            k: v
            for k, v in self.config.backend_kwargs.items()
            if k != "context_window" and k not in _sampling
        }
        self.loop.backend = _cb(
            self.config.backend_type,
            api_key=self.config.api_key,
            base_url=self.config.base_url,
            model=self.config.model,
            models=self.config.models,
            thinking_config=thinking_config,
            context_window=getattr(active_model, "context_window", 0) or 0,
            protocol=getattr(active_model, "protocol", "") or "",
            extra_headers=getattr(active_model, "headers", None) or None,
            # Provider "advanced config" sampling overrides; omitted keys
            # keep the backend's internal defaults.
            **_sampling,
            **_backend_kwargs,
        )

    def load_plugins(self, discover: bool = True) -> int:
        """Load and activate all plugins. Returns count of activated plugins.

        If discover=True, scans entry points and plugin directories first.

        The method is idempotent: on every call it reconciles the active
        tool set, hook chain, MCP server list, and sub-agent list against
        the current plugin registry.  Reconciliation (rather than simple
        re-add) is what allows ``reload_plugins`` to remove contributions
        from plugins that were deactivated or uninstalled since the last
        load.  Plugin tools are marked untrusted so the executor always
        wraps their output in ``<untrusted_tool_result>``.
        """
        if discover:
            # Serialise discovery so concurrent (deferred, threaded) loads run
            # it exactly once across the process.  The once-only guard is
            # owned by the kernel, which also serves the loop.
            ensure_plugins_discovered(self.plugin_registry)
        self.plugin_registry.activate_all(host=self._plugin_host.build_host_dict())

        # Replay loop-phase handlers registered before any agent existed
        # (server early-activation path): the shared registry host has no
        # hook system, so plugin ``loop.intercept`` calls made there sat in
        # limbo.  Replay is idempotent (memoised per hook system) so a
        # plugin reload cannot double-register.
        shared_host = getattr(self.plugin_registry, "host", None)
        if shared_host is not None and shared_host is not self._plugin_host:
            try:
                shared_host.replay_phase_handlers_into(self.hook_system)
            except Exception:
                logger.debug("[plugins] phase handler replay failed", exc_info=True)
        # Expose this agent's host for surfaces the prompt phase collects
        # (context providers registered through the agent path).
        with contextlib.suppress(Exception):
            self.plugin_registry.agent_host = self._plugin_host

        # Refresh the merged tool UI metadata catalog (builtins + plugin
        # contributions) so the WS transport can push it to every client.
        self._plugin_host.set_tool_meta_entries(self.plugin_registry.get_all_tool_meta())

        # Inject plugin tools.  Registration IS activation: every tool of
        # every activated plugin is registered into the active registry and
        # visible to the model from the next payload build.  There is no
        # deferred zone -- nothing waits for a manage(discover) unlock.
        # Remove tools injected by a previous load first so re-running after
        # a plugin deactivation reconciles the registry instead of leaking
        # stale tools from plugins that are no longer active.
        for stale in getattr(self, "_plugin_tool_names", set()):
            self.tool_registry.unregister(stale)
        plugin_tools = self.plugin_registry.get_all_tools()
        for tool in plugin_tools:
            self.tool_registry.register(tool)
        # Track plugin-injected tool names so a later reload can reconcile
        # the registry instead of leaking tools from deactivated plugins.
        self._plugin_tool_names = {getattr(t, "name", "") for t in plugin_tools}
        # Third-party plugin tools execute foreign code — their output is
        # untrusted and always goes through <untrusted_tool_result>.  Built-in
        # plugins ship inside the harness, so they keep the trusted path.
        from encre.tools.validation import set_plugin_tool_names

        builtin_tool_names = {
            tool_name
            for manifest in self.plugin_registry.list_all()
            if self.plugin_registry.is_builtin(manifest.name)
            for tool_name in manifest.provides_tools
        }
        set_plugin_tool_names(
            getattr(t, "name", "")
            for t in self.plugin_registry.get_all_tools()
            if getattr(t, "name", "") not in builtin_tool_names
        )

        # Inject plugin skills.  Reconciled like tools/hooks: skills this pass
        # registered last time are removed first so a deactivated/uninstalled
        # plugin's skills stop showing up in the catalogue and the model's
        # skill list instead of lingering in the registry.  Only skills the
        # plugin pass actually owns are tracked (a higher-priority user skill
        # with the same name is never unregistered by the next reload).
        previous = getattr(self, "_plugin_skills", {}) or {}
        for skill_name, skill_obj in previous.items():
            if self.skill_registry.lookup(skill_name) is skill_obj:
                self.skill_registry.unregister(skill_name)
        active_plugin_skills: dict[str, Any] = {}
        for skill in self.plugin_registry.get_all_skills():
            self.skill_registry.register(skill)
            skill_name = getattr(skill, "name", "")
            if skill_name and self.skill_registry.lookup(skill_name) is skill:
                active_plugin_skills[skill_name] = skill
        self._plugin_skills = active_plugin_skills

        # Inject plugin hooks.  Descriptors carry the handler plus
        # registration metadata (priority / timeout / source).  Each
        # descriptor gets a stable handler id derived from
        # (source, handler_ref) so re-running after a plugin reload
        # reconciles the chain — stale ids are removed before
        # re-registration instead of accumulating duplicates.
        stale_hook_ids: set[str] = getattr(self, "_plugin_hook_ids", set())
        for hid in stale_hook_ids:
            self.hook_system.unregister_handler(hid)
        new_hook_ids: set[str] = set()
        for event_type, descriptors in self.plugin_registry.get_all_hooks().items():
            for desc in descriptors:
                handler = desc.get("handler") if isinstance(desc, dict) else desc
                if handler is None:
                    continue
                meta = desc if isinstance(desc, dict) else {}
                source = str(meta.get("source", "?"))
                ref = str(meta.get("handler_ref", "") or getattr(handler, "__qualname__", ""))
                hid = f"plugin:{source}:{event_type}:{ref}"
                metadata = {
                    k: v for k, v in meta.items() if k not in ("handler",) and v is not None
                }
                self.hook_system.register_handler(
                    event_type, handler, handler_id=hid, metadata=metadata
                )
                new_hook_ids.add(hid)
        self._plugin_hook_ids = new_hook_ids

        # Inject plugin backends (previously broken `pass`): plugins that
        # ship a backend adapter register it under its manifest name so the
        # user can select it via ``backend_type`` in the settings UI.
        for name, backend_cls in self.plugin_registry.get_all_backends().items():
            try:
                from encre.backends import register_backend_adapter

                register_backend_adapter(_PluginBackendAdapter(name, backend_cls))
            except Exception:
                logger.debug("Failed to register plugin backend %s", name, exc_info=True)

        # Inject plugin-provided MCP connectors (manifest ``provides_connectors`` with
        # kind ``mcp``).  Entries are merged into ``config.mcp_servers`` and
        # reconciled on every reload so deactivating a plugin removes its
        # servers; the caller triggers ``reconnect_mcp()`` when the set changes
        # at runtime.
        from encre.search.config import is_internal_mcp_server_name

        plugin_connectors = self.plugin_registry.get_all_connectors("mcp")
        plugin_mcp = [
            {key: value for key, value in entry.items() if key != "kind"}
            for entry in plugin_connectors
        ]
        plugin_mcp_names = {str(e.get("name", "")) for e in plugin_mcp}
        # Drop both the servers a previous reload injected and any pre-existing
        # config entry shadowed by a current plugin-provided server so the
        # manifest definition always wins and the list never carries duplicate
        # names.  Built-in web search is not involved: it calls Exa inside
        # ``encre.search`` and never contributes an MCP server; stale persisted
        # entries using an internal MCP name are dropped here as well.
        stale_mcp_names = set(getattr(self, "_plugin_mcp_names", set())) | plugin_mcp_names
        self.config.mcp_servers = [
            s
            for s in self.config.mcp_servers
            if not is_internal_mcp_server_name(str(s.get("name", "")))
            and str(s.get("name", "")) not in stale_mcp_names
        ] + plugin_mcp
        self._plugin_mcp_names = plugin_mcp_names

        # Consume host registries (things registered via context in on_activate)
        host = self._plugin_host
        # Plugin-registered slash commands
        for name, cmd_def in host.commands.items():
            try:
                cmd_plugin = (
                    str(cmd_def.get("plugin", "") or "") if isinstance(cmd_def, dict) else ""
                )
                if cmd_plugin and self.plugin_registry.is_plugin_disabled(cmd_plugin):
                    continue
                self.command_registry.register(cmd_def)
            except Exception:
                logger.debug("Failed to register plugin command %s", name, exc_info=True)
        # Plugin-provided sub-agents: declarative ``provides_agent`` entries
        # plus context-registered ``host.sub_agents``, converted to
        # SubAgentConfig and reconciled like MCP servers so a deactivated
        # plugin's agents disappear.  They never touch the main agent's
        # identity, system prompt or tool set.
        from encre.config import SubAgentConfig as _SubAgentConfig

        def _to_sub_agent(obj: Any) -> Any:
            if isinstance(obj, _SubAgentConfig) or not isinstance(obj, dict):
                return obj
            try:
                return _SubAgentConfig.from_dict(obj)
            except Exception:
                return None

        plugin_agents: list[Any] = [
            a
            for a in (_to_sub_agent(d) for d in self.plugin_registry.get_all_sub_agent_defs())
            if a is not None
        ]
        for _name, definition in host.sub_agents.items():
            converted = _to_sub_agent(definition)
            if converted is not None:
                plugin_agents.append(converted)
        plugin_agent_names = {getattr(a, "name", "") for a in plugin_agents}
        self.config.sub_agents = [
            a
            for a in self.config.sub_agents
            if getattr(a, "name", "") not in getattr(self, "_plugin_agent_names", set())
        ] + plugin_agents
        self._plugin_agent_names = plugin_agent_names

        # Fire the loop lifecycle event for lazy plugins.  Non-lazy plugins
        # are now activated and their contributions injected; plugins
        # declaring ``activation_events`` (e.g. ``session_start``) are
        # imported + activated here, and the loop's bridge syncs their
        # tools into the registry immediately.
        loop = getattr(self, "loop", None)
        if loop is not None and hasattr(loop, "_emit_plugin_event"):
            loop._emit_plugin_event("session_start")

        return self.plugin_registry.active_count

    def reload_plugins(self) -> int:
        """Re-sync plugin contributions after an activation change.

        Call after a plugin is deactivated or uninstalled so the agent's
        tool registry stops exposing tools from plugins that are no longer
        active.  ``load_plugins`` is idempotent: it first unregisters the
        tools injected by the previous pass, then re-registers the current
        active set.  Discovery is skipped (``discover=False``) because the
        plugin set has not changed on disk — only the activation flags.
        """
        self._plugins_loaded = True
        count = self.load_plugins(discover=False)
        # Plugin-owned rules / skills changed: drop the cached rule documents
        # and the memoised system prompt so the next turn rebuilds them.
        loop = getattr(self, "loop", None)
        if loop is not None:
            loader = getattr(loop, "_rules_loader", None)
            clear = getattr(loader, "clear_cache", None)
            if callable(clear):
                clear()
            if hasattr(loop, "_sys_prompt_cache"):
                loop._sys_prompt_cache = None
                loop._sys_prompt_cache_key = None
        return count

    def _on_plugins_changed(self) -> None:
        """Resync live contributions after a registry plugin-set change.

        Called by the shared :class:`PluginRegistry` after a plugin is
        registered, activated, deactivated or removed.  Returns immediately
        until this agent has loaded plugins, then re-runs
        :meth:`reload_plugins` so newly installed contributions are available
        on the next turn and withdrawn ones stop appearing.  When the plugin
        set of MCP servers changed, a reconnect is scheduled on the running
        event loop (skipped entirely on a synchronous path).

        Re-entrant calls are dropped: ``reload_plugins`` re-activates plugins,
        which fires another registry notification.
        """
        if not getattr(self, "_plugins_loaded", False):
            return
        if getattr(self, "_plugins_change_busy", False):
            return
        self._plugins_change_busy = True
        try:
            before = set(getattr(self, "_plugin_mcp_names", set()))
            self.reload_plugins()
            if before != set(getattr(self, "_plugin_mcp_names", set())):
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    loop = None
                if loop is not None:
                    loop.create_task(self.reconnect_mcp())
        finally:
            self._plugins_change_busy = False

    def _load_plugins(self) -> None:
        """Auto-load plugins during agent initialization."""
        if getattr(self, "_plugins_loaded", False):
            return
        self.load_plugins(discover=True)
        self._plugins_loaded = True

    async def aload_plugins(self, discover: bool = True) -> int:
        """Load and activate plugins without blocking the event loop.

        The synchronous work (module imports, activation, tool/skill/hook
        injection) is executed in a worker thread so the event loop stays
        responsive to incoming WebSocket messages while discovery runs.
        """
        return await asyncio.to_thread(self.load_plugins, discover)

    async def ensure_plugins_loaded(self) -> None:
        """Ensure plugins (and bundled skills) are loaded once, off the loop.

        Safe to call from any async entry point.  Concurrent callers are
        serialised by an ``asyncio.Lock``; once loading has completed every
        later call returns immediately.  This is what allows an agent created
        with ``defer_plugins=True`` to stay cheap to construct while still
        having the full tool set available before the first run.

        The shared skill registry is populated in the same worker thread so
        that deferred construction never pays the (disk + YAML) cost on the
        event loop.  A second check inside the lock handles the race where
        two callers both see ``_plugins_loaded == False`` before either
        acquires the lock.
        """
        if getattr(self, "_plugins_loaded", False):
            return
        lock = getattr(self, "_plugins_async_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._plugins_async_lock = lock
        async with lock:
            if getattr(self, "_plugins_loaded", False):
                return
            await self.aload_plugins(discover=True)
            await asyncio.to_thread(_get_shared_skill_registry)
            self._plugins_loaded = True

    def _wire_tools(self) -> None:
        """Wire parent loop reference to tools that need it."""
        from encre.tools.builtin import register_control_tools
        from encre.tools.runtime import set_parent_loop

        # The loop control tools (goal_complete / submit_review) stay in the
        # harness; every capability tool now ships as a built-in plugin and
        # is injected by ``load_plugins`` via the plugin registry.
        register_control_tools(self.tool_registry)
        set_parent_loop(self.loop)

    # ------------------------------------------------------------------
    # MCP lifecycle
    # ------------------------------------------------------------------

    async def _init_mcp(self) -> None:
        """Connect configured MCP servers and register their tools.

        MCP servers are declared in ``config.mcp_servers`` with either a
        ``command`` (stdio transport) or a ``url`` (HTTP transport).  Both
        the legacy and current field names are accepted so older config files
        keep working.  A model may also open additional HTTP servers at
        runtime via ``execute(server_url=...)``; those are restricted to the
        configured URL allowlist (SSRF defense).  Servers with no command
        and no URL are silently skipped.
        """
        from encre.search.config import is_internal_mcp_server_name
        from encre.tools.mcp_manager import MCPManager, MCPServerSpec

        specs: list[MCPServerSpec] = []
        for index, server in enumerate(self.config.mcp_servers):
            if not isinstance(server, dict):
                continue
            if is_internal_mcp_server_name(str(server.get("name", ""))):
                logger.debug("[mcp] ignoring internal MCP server '%s'", server.get("name", ""))
                continue
            enabled_old = server.get("enabled", True)
            if isinstance(enabled_old, bool) and not enabled_old:
                continue
            if server.get("disabled"):
                continue
            transport = str(server.get("type") or server.get("transport", "stdio")).lower()
            command = str(server.get("command", "") or "")
            args = [str(a) for a in (server.get("args") or [])]
            server_url = str(server.get("url") or server.get("server_url", "") or "")
            if transport == "http":
                if not server_url:
                    continue
                command = ""
                args = []
            elif not command:
                continue
            raw = dict(server)
            raw.update(
                {
                    "command": command,
                    "args": args,
                    "url": server_url if transport == "http" else "",
                    "timeout": float(server.get("timeout") or server.get("http_timeout") or 60.0),
                }
            )
            label = str(server.get("name") or command or server_url or f"mcp{index}")
            try:
                specs.append(MCPServerSpec.from_dict(label, raw))
            except Exception as exc:
                logger.warning("[mcp] skipping invalid server %s: %s", label, exc)

        manager = MCPManager(self.tool_registry)
        self._mcp_manager = manager
        results = await manager.start_all(specs)
        for name, status in results.items():
            if status == "ok":
                logger.info("[mcp] connected %s", name)
            elif status.startswith("error"):
                logger.warning("[mcp] %s: %s", name, status)

    async def _disconnect_mcp(self) -> None:
        """Disconnect all MCP servers and remove their tools from the registry."""
        manager = self._mcp_manager
        self._mcp_manager = None
        if manager is not None:
            with contextlib.suppress(Exception):
                await manager.stop_all()
        mcp_keys = [k for k in self.tool_registry.list_tools() if k.startswith("mcp__")]
        for key in mcp_keys:
            self.tool_registry._tools.pop(key, None)

    async def reconnect_mcp(self) -> None:
        """Disconnect old MCP connections and reconnect with current config.

        Called after a plugin that contributes MCP servers is activated or
        deactivated (the plugin host reconciles ``config.mcp_servers`` and
        then triggers this so the live connections match the new set).
        """
        await self._disconnect_mcp()
        await self._init_mcp()

    def set_scheduler(self, scheduler: Any) -> None:
        """Wire a scheduler instance to the cron tools."""
        from encre.tools.runtime import set_scheduler as _set_scheduler

        _set_scheduler(scheduler)

    def reset(self) -> None:
        """Reset the agent to a fresh state, rebuilding the loop.

        Session messages, telemetry, evolution state, and MCP initialisation
        flags are all cleared; the tool registry and subsystems are reused
        so any externally-supplied objects keep their identity.  The plugin
        registry is re-activated from scratch because the new loop needs a
        clean set of plugin contributions.
        """
        self.session = EncreSession(self.config)
        self.telemetry.reset()
        self.evolution = EvolutionConfig.create_default()
        self.loop = EncreLoop(
            self.config,
            self.session,
            self.tool_registry,
            self.hook_system,
            self.safety,
            self.memory_system,
            profile_system=self.profile_system,
            soul_system=self.soul_system,
            skill_registry=self.skill_registry,
            telemetry=self.telemetry,
            evolution=self.evolution,
            recovery=self.recovery,
            feedback=self.feedback,
            mode=self.mode,
            agent_factory=EncreAgent,
        )
        self._wire_tools()
        self._plugins_loaded = False
        self._load_plugins()
        self._mcp_initialized = False
        self._bind_evolution_strategies()

    async def aclose(self) -> None:
        """Release all resources held by this agent.

        Closes the backend (httpx clients, model memory), clears session state,
        flushes telemetry, and disconnects MCP servers.  Every step is wrapped
        in ``contextlib.suppress`` because a failing teardown should not
        prevent the rest of the cleanup from running — a broken MCP server
        for example should not stop telemetry from flushing.
        """
        # Disconnect MCP servers
        with contextlib.suppress(Exception):
            await self._disconnect_mcp()

        # Close the agent loop (which closes the backend)
        with contextlib.suppress(Exception):
            await self.loop.aclose()

        # Stop the learning engine: cancel any in-flight crystallisation
        # tasks so a shut-down agent does not leak background skill
        # generation.
        _le = getattr(self, "_learning_engine", None)
        if _le is not None:
            with contextlib.suppress(Exception):
                await _le.stop()

        # Flush telemetry
        if self.telemetry is not None:
            with contextlib.suppress(Exception):
                self.telemetry.flush()

        # Clear session
        if self.session is not None:
            self.session.messages.clear()
            self.session.rebuild_runtime_caches()

    def activate_skill(self, name: str, args: str | None = None) -> str:
        """Activate a skill by name and return its rendered output.

        Used by the slash-command layer and by explicit ``/skill <name>``
        invocations.  The skill registry resolves the name against the
        full priority chain (project > user > bundled) and renders the
        resulting prompt with the optional ``args`` substituted.
        """
        return self.skill_registry.activate(name, args)

    def respond_permission(self, decision: bool, remember: bool = False) -> None:
        """Approve or deny the pending permission request from the current turn.

        ``remember=True`` persists an approval into the session policy table
        so the same tool is not asked again during this session.  The loop
        resolves the pending future; this method is the bridge between the
        UI (which renders the approval dialog) and the loop's await point.
        """
        self.resolve_permission(decision, remember)

    def resolve_permission(
        self,
        decision: bool | None = None,
        remember: bool = False,
        *,
        rule: str = "",
        approve: bool | None = None,
    ) -> None:
        """Resolve a pending permission prompt (``True``/``approve=True`` = allow)."""
        if decision is None and approve is None:
            raise TypeError("resolve_permission requires a decision (or approve=)")
        effective = approve if decision is None else decision
        if not isinstance(effective, bool) or not isinstance(remember, bool):
            raise TypeError("resolve_permission requires boolean decision and remember values")
        try:
            self.loop.resolve_permission(effective, remember, rule=rule)
        except TypeError as exc:
            if "rule" not in str(exc):
                raise
            self.loop.resolve_permission(effective, remember)

    async def resume_approval(
        self,
        run_state_or_session_id: Any = None,
        decisions: dict[str, bool] | None = None,
        *,
        approve: bool | None = None,
        remember: bool = False,
    ):
        """Resume a suspended approval in-process or from a persisted ``RunState``."""
        async for event in self.loop.resume_approval(
            run_state_or_session_id,
            decisions,
            approve=approve,
            remember=remember,
        ):
            yield event

    def goal(
        self,
        description: str,
        success_criteria: str,
        max_attempts: int = 20,
        timeout_seconds: int = 3600,
    ) -> EncreGoalLoop:
        """Create a goal-driven autonomous loop for this agent.

        Usage:
            result = await agent.goal(
                "Implement login", "JWT tokens work, tests pass"
            ).execute()

        The goal loop repeatedly runs the agent against the same prompt
        until the success criteria are met, a max attempt count is hit,
        or the timeout expires. Each attempt is delegated through the
        loop's single delegation engine and judged by an evaluator model;
        the goal layer itself is policy only and never builds a loop.
        """
        from encre.goal import EncreGoalLoop

        return EncreGoalLoop(
            self,
            description=description,
            success_criteria=success_criteria,
            max_attempts=max_attempts,
            timeout_seconds=timeout_seconds,
        )

    def swarm(
        self,
        goal: str,
        max_concurrent: int = 5,
        enable_reviewer: bool = True,
        timeout_seconds: float = 3600.0,
    ) -> EncreSwarmSession:
        """Create a multi-agent swarm session for this agent.

        Decomposes the goal, assigns roles, and executes in parallel with
        shared blackboard and optional reviewer gates.

        Usage:
            result = await agent.swarm(
                "Build a full-stack TODO app with auth"
            ).execute()

        The swarm forks child agents from this one (sharing config,
        registry, and subsystems) so each worker sees the same tools and
        skills.  ``enable_reviewer`` gates each worker's output through a
        critic sub-agent before merging back to the blackboard.
        """
        from encre.delegation.orchestration import EncreSwarmSession

        return EncreSwarmSession(
            self,
            goal=goal,
            max_concurrent=max_concurrent,
            enable_reviewer=enable_reviewer,
            timeout_seconds=timeout_seconds,
        )


async def stream(
    prompt: str,
    *,
    config: EncreConfig | None = None,
    system_prompt: str | None = None,
    custom_instructions: str = "",
    output_schema: dict | type | None = None,
    **agent_options: Any,
) -> AsyncGenerator[AgentEvent]:
    """Run one turn on a fresh agent and yield its event stream.

    Convenience entry point for embedders that do not need to keep an
    :class:`EncreAgent` instance.  ``agent_options`` are forwarded to the
    :class:`EncreAgent` constructor, so collaborators such as
    ``tool_registry`` or ``defer_plugins`` can be supplied here.
    """
    agent = EncreAgent(config=config, **agent_options)
    async for event in agent.run(
        prompt,
        system_prompt=system_prompt,
        custom_instructions=custom_instructions,
        output_schema=output_schema,
    ):
        yield event


async def run(
    prompt: str,
    *,
    config: EncreConfig | None = None,
    system_prompt: str | None = None,
    custom_instructions: str = "",
    output_schema: dict | type | None = None,
    **agent_options: Any,
) -> str:
    """Run one turn on a fresh agent and return the concatenated text.

    :func:`stream` is the streaming counterpart; use it when token-level
    output or non-text events are required.
    """
    parts: list[str] = []
    async for event in stream(
        prompt,
        config=config,
        system_prompt=system_prompt,
        custom_instructions=custom_instructions,
        output_schema=output_schema,
        **agent_options,
    ):
        if isinstance(event, TextDelta):
            parts.append(event.text)
    return "".join(parts)
