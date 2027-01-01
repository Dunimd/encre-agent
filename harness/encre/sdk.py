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

__doc__ = """The Encre embedding SDK: one object that owns a fully wired agent runtime.

`EncreAgent` is the desktop/gateway entry point; it also loads plugins, MCP
servers, soul/profile memory, slash commands and the learning engine.  An
*embedding* caller -- a script, a CI job, the headless JSONL transport, a
notebook -- wants the agent runtime without that surface, and without having
to know that a working loop needs a dozen collaborators wired in the right
order.

:class:`EncreSDK` is that surface.  It owns an
:class:`~encre.session.EncreSession` and a
:class:`~encre.tools.registry.ToolRegistry`, builds the
:class:`~encre.loop.runner.EncreLoop` around them (forwarding every
collaborator it was given, so nothing is constructed twice), and exposes
:meth:`EncreSDK.run` as an async stream of
:data:`~encre.utils.types.AgentEvent`.

Collaborators are *injected*, never mocked: a caller that wants a real
memory store passes a real one, and a caller that wants none gets the loop's
own default.  Duplicating the loop's constructor defaults here would be a
second source of truth, so this module deliberately forwards ``None`` and
lets the wiring decide.

Typical use::

    config = EncreConfig(model="gpt-5.6", backend_type="openai")
    sdk = EncreSDK(EncreSession(config))
    try:
        async for event in sdk.run("summarise this repo"):
            ...
    finally:
        await sdk.aclose()

For a batch caller that only wants the final answer, :meth:`EncreSDK.collect`
drains the same stream into a :class:`SDKRunResult`.
"""


from collections.abc import AsyncGenerator, Iterable
from dataclasses import dataclass, field
from typing import Any

from encre.config import EncreConfig
from encre.contracts.delegation import DelegationRequest, DelegationResult
from encre.events import EventSourcedBus
from encre.logging_config import get_logger
from encre.loop import EncreLoop
from encre.loop.control import _resolve_loop_permission
from encre.modes.mode_profiles import AgentMode
from encre.session import EncreSession
from encre.tools.base import EncreTool
from encre.tools.registry import ToolRegistry
from encre.utils.types import (
    AgentEvent,
    BackendError,
    Finish,
    TextDelta,
    ThinkingDelta,
    ToolCallStart,
)

logger = get_logger(__name__)


@dataclass
class SDKRunResult:
    """The drained outcome of one :meth:`EncreSDK.collect` call.

    Attributes:
        text: The assistant's streamed text, concatenated.
        thinking: The streamed reasoning text, concatenated.
        finish_reason: The ``Finish`` reason (``"end_turn"``, ``"error"``,
            ``"cancelled"``, ...); empty when the run yielded no ``Finish``.
        usage: Token usage reported by the backend, when available.
        tool_calls: Tool names invoked during the run, in call order.
        error: The backend error message when the run failed, else ``None``.
        compacted: Whether the context was compacted during the run.
    """

    text: str = ""
    thinking: str = ""
    finish_reason: str = ""
    usage: dict[str, Any] | None = None
    tool_calls: list[str] = field(default_factory=list)
    error: str | None = None
    compacted: bool = False
    structured_output: Any = None


def _coerce_tool_registry(
    tools: ToolRegistry | Iterable[EncreTool] | None,
) -> ToolRegistry:
    """Normalise the ``tools`` argument to a :class:`ToolRegistry`.

    Args:
        tools: An existing registry (used as-is), any iterable of
            :class:`~encre.tools.base.EncreTool` (registered in order), or
            ``None`` for an empty registry.

    Returns:
        The registry to hand to the loop.

    Raises:
        TypeError: If ``tools`` is neither a registry, an iterable of tools,
            nor ``None``.
    """
    if tools is None:
        return ToolRegistry()
    if isinstance(tools, ToolRegistry):
        return tools
    if isinstance(tools, Iterable):
        registry = ToolRegistry()
        for tool in tools:
            registry.register(tool)
        return registry
    raise TypeError(
        "tools must be a ToolRegistry, an iterable of EncreTool, or None; "
        f"got {type(tools).__name__}"
    )


class EncreSDK:
    """A fully wired agent runtime with a minimal embedding surface.

    Attributes:
        session: The session this runtime drives.
        config: The session's configuration (the loop reads it live, so
            mutating it between runs is honoured).
        tool_registry: The tools the model may call.
        loop: The assembled :class:`~encre.loop.runner.EncreLoop`.
    """

    def __init__(
        self,
        session: EncreSession,
        tools: ToolRegistry | Iterable[EncreTool] | None = None,
        *,
        mode: AgentMode | str | None = None,
        register_builtins: bool = True,
        hook_system: Any = None,
        safety: Any = None,
        memory_system: Any = None,
        profile_system: Any = None,
        soul_system: Any = None,
        skill_registry: Any = None,
        telemetry: Any = None,
        evolution: Any = None,
        recovery: Any = None,
        feedback: Any = None,
        store: Any = None,
        storage_root: Any | None = None,
    ) -> None:
        """Assemble the runtime around ``session``.

        Every collaborator keyword is forwarded verbatim to
        :class:`~encre.loop.runner.EncreLoop`; passing ``None`` (the default)
        leaves that collaborator to the loop's own default rather than
        substituting a stub, so the SDK never becomes a second source of
        wiring defaults.

        Args:
            session: The session to drive.  Owns the configuration.
            tools: A tool registry, an iterable of tools, or ``None``.
            mode: The capability profile to run under; defaults to the
                loop's ``GENERAL``.
            register_builtins: Register the harness's six builtin tools
                (file read/write/edit, bash, web fetch/search) into the
                registry.  The builtin set is part of the harness, not a
                plugin, so this defaults to ``True``.
            hook_system: Optional hook system.
            safety: Optional safety engine.
            memory_system: Optional memory system.
            profile_system: Optional profile system.
            soul_system: Optional soul/persona system.
            skill_registry: Optional skill registry.
            telemetry: Optional telemetry sink.
            evolution: Optional evolution configuration.
            recovery: Optional error recovery engine.
            feedback: Optional feedback learner.
            store: Host-supplied durable ``StorePort`` (e.g. a product's
                encrypted file store or a remote object store).  The harness
                never chooses a directory itself; the host decides where data
                lives.
            storage_root: Convenience for hosts that want the built-in
                :class:`~encre.storage.file_store.FileStore`: a directory
                (or zero-argument callable) the host chooses.  Mutually
                exclusive with ``store``.

        Raises:
            TypeError: If ``tools`` is of an unsupported type.
            ValueError: If both ``store`` and ``storage_root`` are given, or
                if ``storage_root`` is not a path-like value or callable.

        Notes:
            Without ``store`` / ``storage_root`` (and with no store installed
            by the host beforehand) the SDK runs on the in-memory default and
            logs a warning: sessions end with the process.  Callers that want
            durability pass their own store, or let the product layer install
            one before constructing the SDK.
        """
        if store is not None and storage_root is not None:
            raise ValueError("pass either store or storage_root, not both")
        if store is not None:
            from encre.kernel.services import set_store

            set_store(store)
        elif storage_root is not None:
            from encre.storage.file_store import install_storage

            install_storage(root=storage_root)
        self.session = session
        self.config: EncreConfig = session.config
        self.tool_registry = _coerce_tool_registry(tools)
        self.loop = EncreLoop(
            self.config,
            session,
            self.tool_registry,
            mode=mode,
            hook_system=hook_system,
            safety=safety,
            memory_system=memory_system,
            profile_system=profile_system,
            soul_system=soul_system,
            skill_registry=skill_registry,
            telemetry=telemetry,
            evolution=evolution,
            recovery=recovery,
            feedback=feedback,
        )
        if register_builtins:
            # Control tools stay in the harness; capability tools ship as
            # built-in plugins and arrive through the plugin registry.
            from encre.tools.builtin import register_control_tools

            register_control_tools(self.tool_registry)
        # Tools that delegate (sub-agent spawning, manage) resolve the loop
        # through this module-global; without it they would see no parent.
        from encre.tools.runtime import set_parent_loop

        set_parent_loop(self.loop)

        from encre.storage.file_store import storage_is_durable

        self.durable_storage = storage_is_durable()
        if not self.durable_storage:
            logger.warning(
                "ephemeral storage active: sessions/memory are not persisted. "
                "Pass store=<StorePort> or storage_root=<dir> to EncreSDK, or let "
                "the host product install its own store before construction."
            )

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_config(
        cls,
        config: EncreConfig | None = None,
        tools: ToolRegistry | Iterable[EncreTool] | None = None,
        **kwargs: Any,
    ) -> EncreSDK:
        """Build an SDK around a fresh session for ``config``.

        Args:
            config: The configuration to run under; a default
                :class:`~encre.config.EncreConfig` is created when omitted.
            tools: Same as :meth:`__init__`.
            **kwargs: Forwarded to :meth:`__init__`.

        Returns:
            A ready-to-run :class:`EncreSDK`.
        """
        resolved = config or EncreConfig()
        return cls(EncreSession(resolved), tools, **kwargs)

    # ------------------------------------------------------------------
    # Event backbone
    # ------------------------------------------------------------------

    @property
    def event_bus(self) -> EventSourcedBus:
        """The loop's single append-only event backbone.

        Returns:
            The :class:`~encre.events.EventSourcedBus` the loop publishes to.
        """
        return self.loop.event_bus

    async def submit_delegation(self, request: DelegationRequest) -> DelegationResult:
        """Run one delegation request through the loop's single engine.

        Exposes the same ``DelegationPort`` path used by tool dispatch and
        workflow nodes to embedding callers, including the built-in ``a2a``
        and ``acp`` providers and any provider registered on
        ``loop.delegation``.

        Args:
            request: The delegation request (kind, prompt, provider options...).

        Returns:
            The normalised :class:`~encre.contracts.delegation.DelegationResult`.

        Raises:
            TypeError: If ``request`` is not a ``DelegationRequest``.
        """
        return await self.loop.submit_delegation(request)

    # ------------------------------------------------------------------
    # Running
    # ------------------------------------------------------------------

    def run(
        self,
        prompt: str,
        system_prompt: str | None = None,
        *,
        custom_instructions: str = "",
        slash_command_mode: str | None = None,
        slash_commands: list[dict[str, Any]] | None = None,
        output_schema: dict | type | None = None,
    ) -> AsyncGenerator[AgentEvent]:
        """Stream one agent turn.

        Returns the loop's own async generator rather than wrapping it, so
        consumer-side cancellation and backpressure propagate exactly as they
        do for the desktop transport.

        Args:
            prompt: The user prompt for this turn.
            system_prompt: Optional system-prompt override.
            custom_instructions: Extra instructions appended to the context.
            slash_command_mode: Initial slash-command mode; defaults to the
                configuration's current mode.
            slash_commands: Slash-command definitions offered to the model.

        Returns:
            An async iterator of :data:`~encre.utils.types.AgentEvent`.
        """
        mode = (
            slash_command_mode
            if slash_command_mode is not None
            else getattr(self.config, "slash_command_mode", "") or ""
        )
        return self.loop.run(
            prompt,
            system_prompt,
            custom_instructions=custom_instructions,
            slash_command_mode=mode,
            slash_commands=slash_commands,
            output_schema=output_schema,
        )

    async def collect(
        self,
        prompt: str,
        system_prompt: str | None = None,
        *,
        custom_instructions: str = "",
        slash_command_mode: str | None = None,
        slash_commands: list[dict[str, Any]] | None = None,
        output_schema: dict | type | None = None,
    ) -> SDKRunResult:
        """Drain one turn into a :class:`SDKRunResult`.

        Intended for batch callers (scripts, CI) that want the answer rather
        than the stream.  The underlying events are not retained, so this is
        memory-safe on long turns.

        Args:
            prompt: The user prompt for this turn.
            system_prompt: Optional system-prompt override.
            custom_instructions: Extra instructions appended to the context.
            slash_command_mode: Initial slash-command mode.
            slash_commands: Slash-command definitions offered to the model.

        Returns:
            The drained :class:`SDKRunResult`.
        """
        text: list[str] = []
        thinking: list[str] = []
        tool_calls: list[str] = []
        result = SDKRunResult()

        async for event in self.run(
            prompt,
            system_prompt,
            custom_instructions=custom_instructions,
            slash_command_mode=slash_command_mode,
            slash_commands=slash_commands,
            output_schema=output_schema,
        ):
            if isinstance(event, TextDelta):
                text.append(event.text)
            elif isinstance(event, ThinkingDelta):
                thinking.append(event.text)
            elif isinstance(event, ToolCallStart):
                tool_calls.append(event.name)
            elif isinstance(event, BackendError):
                result.error = event.error
            elif isinstance(event, Finish):
                result.finish_reason = str(event.reason)
                result.usage = event.usage
                result.compacted = event.compacted
                if getattr(event, "structured_output", None) is not None:
                    result.structured_output = event.structured_output
                if event.error:
                    result.error = event.error

        result.text = "".join(text)
        result.thinking = "".join(thinking)
        result.tool_calls = tool_calls
        if result.structured_output is None:
            result.structured_output = getattr(self.loop, "last_structured_output", None)
        override = getattr(self.loop, "structured_text_override", "")
        if override and result.structured_output is not None:
            result.text = override
        return result

    # ------------------------------------------------------------------
    # Teardown
    # ------------------------------------------------------------------

    def resolve_permission(
        self,
        decision: bool | None = None,
        remember: bool = False,
        *,
        rule: str = "",
        approve: bool | None = None,
    ) -> None:
        """Resolve a pending in-process permission prompt (``True`` = allow)."""
        _resolve_loop_permission(
            self.loop, decision, remember, rule=rule, approve=approve
        )

    async def resume_approval(
        self,
        run_state_or_session_id: Any = None,
        decisions: dict[str, bool] | None = None,
        *,
        approve: bool | None = None,
        remember: bool = False,
    ) -> AsyncGenerator[AgentEvent]:
        """Resume a suspended approval in-process or from persisted ``RunState``.

        Yields tool-settlement and continuation loop events when restoring
        cross-process; yields nothing when resolving a live in-process
        coroutine (its own ``run`` stream continues).
        """
        async for event in self.loop.resume_approval(
            run_state_or_session_id,
            decisions,
            approve=approve,
            remember=remember,
        ):
            yield event

    def cancel(self) -> None:
        """Ask the running turn to stop at its next checkpoint.

        Cancels the whole agent tree: sub-agent loops spawned by this loop are
        cancelled too, so one call stops everything.

        Returns:
            None.
        """
        self.loop.cancel()

    async def aclose(self) -> None:
        """Release the backend's resources (HTTP clients, model memory, ...).

        Safe to call more than once.  Collaborators injected by the caller
        (memory stores, telemetry sinks) are owned by the caller and are
        deliberately not closed here.

        Returns:
            None.
        """
        await self.loop.aclose()
        from encre.capabilities._loop_context import _clear_parent_loop

        _clear_parent_loop(self.loop)


__all__ = [
    "EncreSDK",
    "SDKRunResult",
]
