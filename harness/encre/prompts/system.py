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

__doc__ = """Layered system-prompt builder.

Assembles the agent's system prompt from reusable *blocks*.  Each block carries
a ``priority`` (lower numbers are emitted earlier) and up to two independent
gates:

* ``condition`` -- a list of *domain intents* (``coding`` / ``research`` /
  ``data``) that gate inclusion, i.e. which subject matter the block is about.
* ``registers`` -- the *response registers* (``chat`` / ``answer`` / ``work``)
  in which the section is in force.  Register-scoped sections are NOT emitted
  into the prefix: the loop injects only the active register body as a per-turn
  context block (see :func:`register_block_text`), so the static prefix stays
  small and cacheable while the turn's shape can change freely.

:class:`EncrePromptBuilder` collects core blocks, mode-specific blocks,
slash-command blocks and a specialty block, filters them by the active intents,
sorts by priority, and concatenates them.  The result is deliberately
independent of the current turn's response register so the prefix stays
cacheable across a whole session.

A ``__PROMPT_CACHE_BOUNDARY__`` marker is appended so callers can split the
static (cacheable) prefix from the dynamic (session-specific) suffix.
"""


from typing import Any

from encre.utils.types import PermissionMode


from encre.prompts.blocks import (  # noqa: F401  (re-exported API)
    _PERMISSION_MODES,
    PromptBlock,
    _apply_model_profile,
    _block_from_file,
    _command_instructions_block,
    _current_datetime_block,
    _environment_block,
    _goal_mode_block,
    _identity_block,
    _language_block,
    _loader,
    _mandatory_constraints_block,
    _memory_discipline_block,
    _normal_mode_block,
    _output_format_block,
    _permission_block,
    _post_execution_validation_block,
    _references_block,
    _safety_block,
    _session_files_root,
    _slash_commands_block,
    _spec_mode_block,
    _specialty_coding_block,
    _specialty_data_block,
    _specialty_general_block,
    _specialty_research_block,
    _sub_agent_language_block,
    _task_completion_block,
    _task_management_block,
    _tool_execution_block,
    _tool_usage_block,
    _workspace_block,
    select_specialty_block,
    specialty_block_text,
)


#: The three response registers, in the order they are explained to the model.
#: An unrecognised label falls back to ``work`` -- the strictest frame -- so a
#: mis-classified turn still delivers rather than chats.
REGISTER_ORDER: tuple[str, ...] = ("chat", "answer", "work")

#: One-line label per register (diagnostics / trailer annotations).
REGISTER_TITLES: dict[str, str] = {
    "chat": "CHAT — the conversation itself is the deliverable",
    "answer": "ANSWER — explain or report, grounded, nothing to produce",
    "work": "WORK — produce the finished result the user asked for",
}


def register_block_text(register: str) -> str:
    """Body of the register section that governs a turn, or ``""``.

    Only this one section is injected (as a context block), replacing the old
    always-emitted three-section set.  An unknown label falls back to ``work``,
    matching the classifier's fail-closed rule.

    Args:
        register: ``chat``, ``answer`` or ``work``.

    Returns:
        The register section text, without frontmatter.
    """
    resolved = register if register in REGISTER_ORDER else "work"
    try:
        _meta, body = _loader.load_full(f"register_{resolved}", category="blocks")
    except Exception:
        return ""
    return body.strip()


class EncrePromptBuilder:
    """Layered system prompt builder with priority-based block assembly."""

    def __init__(self) -> None:
        self._blocks: dict[str, PromptBlock] = {}

    def add_block(self, block: PromptBlock) -> None:
        """Register or override a block by its ``name``."""
        self._blocks[block.name] = block

    def remove_block(self, name: str) -> None:
        """Remove a previously registered block (no-op if absent)."""
        self._blocks.pop(name, None)

    def add_custom_instructions(self, text: str) -> None:
        """Add user-provided custom instructions at the highest priority."""
        self.add_block(PromptBlock(priority=200, name="custom", content=text))

    def build(
        self,
        mode: PermissionMode = "default",
        tools: list[dict[str, Any]] | None = None,
        specialty: str = "general",
        custom_instructions: str = "",
        intents: list[str] | None = None,
        workspace_root: str = "",
        workspace_name: str = "",
        project_summary: str = "",
        language_preference: str = "auto",
        app_language: str = "en",
        session_id: str = "",
        slash_command_mode: str = "",
        slash_commands: list[dict[str, Any]] | None = None,
        active_command: dict[str, Any] | None = None,
        model_profile: Any = None,
        include_specialty: bool = True,
        agent_mode: str = "",
    ) -> str:
        """Assemble the full system prompt from the active blocks.

        Collects core, mode, slash-command and specialty blocks, filters them
        by the active intents, sorts by priority, concatenates, and appends the
        prompt-cache boundary marker.

        The output is register-free: the loop injects only the register that
        governs the current turn as a per-turn context block, so the prefix is
        identical whatever the turn's shape turns out to be and stays byte-
        stable across chat / answer / work transitions.

        ``model_profile`` (a resolved
        :class:`~encre.backends.model_profiles.ModelProfile`) optionally
        degrades the prompt load for weak models; ``None`` keeps the
        historical full behaviour.
        """
        intents = intents or ["general"]

        # Collect blocks
        blocks: dict[str, PromptBlock] = dict(self._blocks)

        # Mode header -- mutually exclusive by capability profile, never by
        # workspace presence.  GENERAL mode never sees workspace scaffolding
        # even when a workspace is attached (dev sessions launched via
        # ``npm start`` always carry one): its file surface is the session
        # files directory, so workspace identity, tree and project summary
        # must not leak into the prompt.  WORKSPACE / AUTOMATION modes never
        # see the general-mode block: their file surface is the workspace,
        # and a "no project workspace" section would contradict the mode
        # header directly above it.  One mode block per prompt, always.
        if agent_mode == "general":
            workspace_root = ""
            workspace_name = ""
        if agent_mode == "general" or not workspace_root:
            mode_block = _normal_mode_block(session_id)
            blocks.pop("workspace", None)
        else:
            mode_block = _workspace_block(workspace_root, workspace_name or workspace_root, project_summary)
            blocks.pop("mode", None)
        blocks[mode_block.name] = mode_block

        # Always-add core blocks (if not overridden).  Sorted by priority at
        # build time; the order below is the intended emission order:
        # identity -> binding gates -> memory governance -> delivery standard ->
        # tool usage (which to use) -> execution discipline (how) -> verification
        # (prove it).  NOTE: no tool catalog block -- the tool surface is
        # already delivered natively via the request's tool payload; baking a
        # text copy into the prefix doubled the cost with zero information.
        # Register sections are not here either: only the live one is injected,
        # as a per-turn context block by the loop.
        defaults = [
            _identity_block(),  # 0
            _mandatory_constraints_block(),  # 0.5
            _memory_discipline_block(),  # 0.6
            _task_completion_block(),  # 1
            _tool_usage_block(tools),  # 3.5
            _tool_execution_block(),  # 4
            _post_execution_validation_block(),  # 4.5
            _safety_block(),
            _current_datetime_block(),
            _environment_block(workspace_root, session_id),
            _task_management_block(),
            _permission_block(mode),
            _language_block(language_preference, app_language),
            _output_format_block(),
            _references_block(),
        ]
        for block in defaults:
            if block is not None and block.name not in blocks:
                blocks[block.name] = block

        # Slash command mode blocks -- inject detailed instructions when active.
        # The slash command mode is independent of the permission mode.
        if slash_command_mode == "goal" and "goal_mode" not in blocks:
            blocks["goal_mode"] = _goal_mode_block()
        elif slash_command_mode == "spec" and "spec_mode" not in blocks:
            blocks["spec_mode"] = _spec_mode_block()

        # Inform the model about available slash commands and the active mode.
        if "slash_commands" not in blocks:
            blocks["slash_commands"] = _slash_commands_block(
                slash_command_mode,
                slash_commands,
                active_command_name=(active_command or {}).get("name", ""),
            )

        # Active slash *command* (not a mode): sticky prompt injection,
        # re-applied every turn while active.  Explicitly framed so the
        # model never mistakes it for a mode declaration.
        if active_command and active_command.get("name") and "command_instructions" not in blocks:
            blocks["command_instructions"] = _command_instructions_block(
                active_command.get("name", ""),
                active_command.get("prompt", ""),
            )

        # Domain specialty.  ``include_specialty=False`` means the caller supplies
        # it per turn as a context block -- which the loop does: the specialty
        # section is the one part of the prompt that tracks what the user is
        # asking *about*, and locking it into the frozen prefix either kept a
        # session answering with the first message's domain guidance, or forced a
        # full prefix rebuild on every topic change.
        if include_specialty and "specialty" not in blocks:
            blocks["specialty"] = select_specialty_block(specialty, intents)

        # Custom instructions
        if custom_instructions:
            blocks["custom"] = PromptBlock(
                priority=200,
                name="custom",
                condition=None,
                content=custom_instructions,
            )

        # Per-model behaviour load (drop/slim blocks for weak models).
        # Applied after every block has been registered so drops cannot be
        # silently re-added by the later sections.
        if model_profile is not None:
            _apply_model_profile(blocks, model_profile)

        # Filter by the domain gate, then sort by priority, then assemble.  A
        # block is kept when its condition is empty, or when any active intent
        # OR the explicit ``specialty`` argument matches it.  This lets e.g.
        # EncreCodingPrompt (which forces specialty="coding" with no coding
        # intent) still surface the coding specialty block.  Note there is no
        # register gate here on purpose: register sections are all emitted and
        # activated per turn instead, so the prefix never changes shape.
        filter_keys = set(intents)
        if specialty:
            filter_keys.add(specialty)
        filtered: list[PromptBlock] = []
        for block in blocks.values():
            if block.condition is not None and not any(i in block.condition for i in filter_keys):
                continue
            filtered.append(block)

        sorted_blocks = sorted(filtered, key=lambda b: b.priority)
        parts: list[str] = []
        for block in sorted_blocks:
            content = block.content.strip()
            if content:
                parts.append(content)

        prompt = "\n\n".join(parts)

        # Prompt caching boundary: everything above is static/cacheable,
        # everything below is dynamic/session-specific.
        prompt += "\n\n" + _loader.load("cache_boundary", category="blocks") + "\n"

        return prompt

    def build_with_restrictions(
        self,
        mode: PermissionMode = "default",
        tools: list[dict[str, Any]] | None = None,
        specialty: str = "general",
        custom_instructions: str = "",
        intents: list[str] | None = None,
        workspace_root: str = "",
        workspace_name: str = "",
        project_summary: str = "",
        language_preference: str = "auto",
        app_language: str = "en",
        session_id: str = "",
        slash_command_mode: str = "",
        slash_commands: list[dict[str, Any]] | None = None,
        active_command: dict[str, Any] | None = None,
        model_profile: Any = None,
        include_specialty: bool = True,
        agent_mode: str = "",
    ) -> tuple[str, dict[str, Any]]:
        """Build the system prompt and return it with a restrictions metadata dict.

        The restrictions dict describes what constraints the caller should
        enforce at the code level (beyond what the prompt text instructs).
        """
        prompt = self.build(
            mode=mode,
            tools=tools,
            specialty=specialty,
            custom_instructions=custom_instructions,
            intents=intents,
            workspace_root=workspace_root,
            workspace_name=workspace_name,
            project_summary=project_summary,
            language_preference=language_preference,
            app_language=app_language,
            session_id=session_id,
            slash_command_mode=slash_command_mode,
            slash_commands=slash_commands,
            active_command=active_command,
            model_profile=model_profile,
            include_specialty=include_specialty,
            agent_mode=agent_mode,
        )

        # Determine which tools are restricted based on the active mode.
        restricted_tools: list[str] = []
        if slash_command_mode == "spec":
            restricted_tools = ["file_write", "file_edit", "write_file", "writeFile", "apply_patch", "bash"]

        # Bypass mode lifts safety re-ask prompts, but secrets/blast-radius
        # rules remain active at the prompt level.
        safety_level = "bypass" if mode == "bypass" else "normal"

        restrictions: dict[str, Any] = {
            "mode": slash_command_mode or "normal",
            "permission_mode": mode,
            "restricted_tools": restricted_tools,
            "safety_level": safety_level,
            "specialty": specialty,
            "intents": list(set(intents or ["general"])),
        }
        return prompt, restrictions

    def build_with_context(
        self,
        ctx: dict[str, str],
        mode: PermissionMode = "default",
        tools: list[dict[str, Any]] | None = None,
        specialty: str = "general",
    ) -> str:
        """Build with template variable substitution ({{key}} replaced by ctx values)."""
        prompt = self.build(mode=mode, tools=tools, specialty=specialty)
        for key, val in ctx.items():
            prompt = prompt.replace(f"{{{{{key}}}}}", val)
        return prompt
