#!/usr/bin/env python3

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

__doc__ = """Built-in Team roles and role registry.

A role bundles a name, description, prompt file, tool policy, permission mode,
specialty, and scheduling priority.  ``RoleRegistry`` holds the built-in roles
and can select one heuristically from a task description by keyword matching.
"""


from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class AgentRole:
    """Configuration describing one specialisation of team agent."""

    name: str
    description: str
    system_prompt_override: str = ""
    prompt_file: str = ""
    tool_policy: str = "all"
    allowed_tools: list[str] = field(default_factory=list)
    permission_mode: str = "auto"
    specialty: str = "general"
    priority: int = 5
    model_override: str = ""
    backend_type_override: str = ""

    def resolve_system_prompt(self) -> str:
        """Load prompt_file lazily from prompts/skills, else inline override."""
        if self.prompt_file:
            try:
                from encre.prompts.loader import PromptLoader

                loaded = PromptLoader().load(self.prompt_file, category="skills")
                if loaded and loaded.strip():
                    return loaded.strip()
            except Exception as exc:
                logger.debug("failed to load prompt %s: %s", self.prompt_file, exc)
        return self.system_prompt_override or ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "system_prompt_override": self.system_prompt_override,
            "prompt_file": self.prompt_file,
            "tool_policy": self.tool_policy,
            "allowed_tools": self.allowed_tools,
            "permission_mode": self.permission_mode,
            "specialty": self.specialty,
            "priority": self.priority,
            "model_override": self.model_override,
            "backend_type_override": self.backend_type_override,
        }


# ── Predefined roles ─────────────────────────────────────────────

ROLE_ARCHITECT = AgentRole(
    name="architect",
    description=(
        "Owns technical design for a task: reads the existing codebase, defines component "
        "boundaries, interfaces and data flow, and hands a concrete plan to the coder."
    ),
    prompt_file="architect",
    tool_policy="readonly",
    allowed_tools=["file_read", "grep", "glob", "web_search"],
    permission_mode="auto",
    specialty="architecture",
    priority=10,
)

ROLE_CODER = AgentRole(
    name="coder",
    description=(
        "Implements production code from the design, edits files, and verifies changes "
        "with targeted builds and tests."
    ),
    prompt_file="coder",
    tool_policy="all",
    allowed_tools=["file_read", "file_write", "file_edit", "bash", "grep", "glob", "lsp"],
    permission_mode="accept_edits",
    specialty="coding",
    priority=5,
)

ROLE_REVIEWER = AgentRole(
    name="reviewer",
    description=(
        "Reviews changes for correctness, security, maintainability and design fit; "
        "reports actionable findings ordered by severity without rewriting the code."
    ),
    prompt_file="reviewer",
    tool_policy="readonly",
    allowed_tools=["file_read", "grep", "glob", "lsp", "bash"],
    permission_mode="auto",
    specialty="review",
    priority=7,
)

ROLE_TESTER = AgentRole(
    name="tester",
    description=(
        "Writes and runs tests, verifies behavior and edge cases, and reports concrete "
        "reproduction steps and evidence."
    ),
    prompt_file="tester",
    tool_policy="all",
    allowed_tools=["file_read", "file_write", "file_edit", "bash", "grep", "glob"],
    permission_mode="accept_edits",
    specialty="testing",
    priority=5,
)

ROLE_RESEARCHER = AgentRole(
    name="researcher",
    description=(
        "Gathers and synthesizes facts from the codebase and external sources, with "
        "citations and explicit uncertainty; does not modify code."
    ),
    prompt_file="researcher",
    tool_policy="readonly",
    allowed_tools=["web_search", "web_fetch", "file_read", "grep", "glob"],
    permission_mode="dont_ask",
    specialty="research",
    priority=8,
)

ROLE_DEBUGGER = AgentRole(
    name="debugger",
    description=(
        "Reproduces failures, traces root causes through code and logs, and applies the "
        "smallest safe fix with verification."
    ),
    prompt_file="debugger",
    tool_policy="all",
    allowed_tools=["file_read", "file_edit", "bash", "grep", "glob", "lsp"],
    permission_mode="accept_edits",
    specialty="debugging",
    priority=7,
)

ROLE_GENERAL = AgentRole(
    name="general",
    description="General-purpose agent. Handles tasks that do not fit specialized roles.",
    system_prompt_override="",
    tool_policy="all",
    allowed_tools=[],
    permission_mode="default",
    specialty="general",
    priority=1,
)


# ── Registry ─────────────────────────────────────────────────────

class RoleRegistry:
    """In-memory registry of available agent roles.

    Seeds itself with the built-in roles on construction.  Provides lookup by
    name (falling back to ``ROLE_GENERAL``) and a keyword-based
    ``get_for_task`` selector used to map a free-text task description onto the
    most appropriate predefined role.
    """

    def __init__(self) -> None:
        self._roles: dict[str, AgentRole] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        for role in [
            ROLE_ARCHITECT,
            ROLE_CODER,
            ROLE_REVIEWER,
            ROLE_TESTER,
            ROLE_RESEARCHER,
            ROLE_DEBUGGER,
            ROLE_GENERAL,
        ]:
            self._roles[role.name] = role

    def register(self, role: AgentRole) -> None:
        self._roles[role.name] = role

    def get(self, name: str) -> AgentRole:
        return self._roles.get(name, ROLE_GENERAL)

    def list_roles(self) -> list[str]:
        return list(self._roles.keys())

    def get_for_task(self, task_description: str) -> AgentRole:
        desc = task_description.lower()
        if any(kw in desc for kw in ("design", "architecture", "structure", "plan")):
            return self._roles.get("architect", ROLE_GENERAL)
        if any(kw in desc for kw in ("implement", "code", "write", "build", "develop")):
            return self._roles.get("coder", ROLE_GENERAL)
        if any(kw in desc for kw in ("review", "check", "audit", "inspect")):
            return self._roles.get("reviewer", ROLE_GENERAL)
        if any(kw in desc for kw in ("test", "verify", "validate", "qa")):
            return self._roles.get("tester", ROLE_GENERAL)
        if any(kw in desc for kw in ("research", "find", "search", "investigate")):
            return self._roles.get("researcher", ROLE_GENERAL)
        if any(kw in desc for kw in ("debug", "fix bug", "diagnose", "troubleshoot")):
            return self._roles.get("debugger", ROLE_GENERAL)
        return ROLE_GENERAL
