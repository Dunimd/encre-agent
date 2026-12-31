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

import re
from typing import Any


class SkillManager:
    """Skill activation, collection, and rendering for EncreLoop.

    Manages the lifecycle of tool skills (auto-activated usage guidance),
    document skills (domain guidance scoped by file extension), and the
    dynamic skill catalogue presented to the model.  Composed into
    :class:`EncreLoop` via delegation.
    """

    _SKILL_PATTERN = re.compile(r"^/(\S+)(?:\s+(.*))?", re.DOTALL)

    #: Per-skill body cap for injected playbooks.  A few shipped guides run to
    #: 70k+ characters; injected whole they would consume the entire
    #: background budget and evict the catalogue (and the guidance itself
    #: would be head/tail-truncated anyway).
    _ACTIVE_SKILL_MAX_CHARS = 16_000

    def __init__(self, skill_registry: Any | None) -> None:
        self._skill_registry = skill_registry
        self._active_tool_skills: dict[str, str] = {}
        self._active_doc_skills: dict[str, str] = {}

    @property
    def active_tool_skills(self) -> dict[str, str]:
        return self._active_tool_skills

    @property
    def active_doc_skills(self) -> dict[str, str]:
        return self._active_doc_skills

    async def activate_skills(self, prompt: str) -> tuple[str, str]:
        if not self._skill_registry:
            return "", prompt
        parts: list[str] = []
        remaining = prompt
        while True:
            m = self._SKILL_PATTERN.match(remaining)
            if not m:
                break
            skill_name = m.group(1)
            args = (m.group(2) or "").strip() or None
            skill = self._skill_registry.lookup(skill_name)
            if skill is None:
                break
            skill_prompt = await self._skill_registry.activate(skill_name, args)
            if not skill_prompt.startswith("Error: "):
                parts.append(skill_prompt)
            end = m.end()
            remaining = remaining[end:].strip()
        if parts:
            return "\n\n".join(parts) + "\n\n---\n\n", remaining
        return "", prompt

    @staticmethod
    def tool_skill_name(tool_name: str) -> str:
        """Map a tool name to its guide name (``read_file`` -> ``tool-read-file``)."""
        return f"tool-{tool_name.replace('_', '-')}"

    async def collect_tool_skill(self, tool_name: str) -> None:
        if not self._skill_registry or not tool_name:
            return
        if tool_name in self._active_tool_skills:
            return
        skill_name = self.tool_skill_name(tool_name)
        skill = self._skill_registry.lookup(skill_name)
        if skill is None:
            return
        try:
            body = await self._skill_registry.activate(skill_name)
        except Exception:
            return
        if not body or body.startswith("Error: "):
            return
        self._active_tool_skills[tool_name] = body

    async def collect_doc_skills(self, args: dict) -> None:
        if not self._skill_registry or not args:
            return
        paths = [str(v) for v in args.values() if isinstance(v, str)]
        if not paths:
            return
        try:
            names = await self._skill_registry.activate_for_paths(paths)
        except Exception:
            return
        for skill_name in names:
            if skill_name in self._active_doc_skills:
                continue
            try:
                body = await self._skill_registry.activate(
                    skill_name, "(referenced this session)"
                )
            except Exception:
                continue
            if not body or body.startswith("Error: "):
                continue
            self._active_doc_skills[skill_name] = body

    def cache_activated_skill(self, skill_name: str, body: str) -> str:
        """Store a skill body activated through the ``skill`` tool.

        Tool guides are keyed by tool name (``tool-read-file`` ->
        ``read_file``) so the collectors treat them as already loaded and the
        index no longer advertises them; everything else is a domain/document
        skill.

        Returns:
            ``"tool"``, ``"doc"``, or ``""`` when nothing was cached.
        """
        name = (skill_name or "").strip().lower()
        if not name or not body:
            return ""
        if name.startswith("tool-"):
            self._active_tool_skills[name[len("tool-"):].replace("-", "_")] = body
            return "tool"
        self._active_doc_skills[name] = body
        return "doc"

    def render_active_tool_skills(self) -> str:
        if not self._active_tool_skills:
            return ""
        parts = [
            "## Tool Skills (auto-activated)",
            "",
            "Detailed usage guides for tools used this session (loaded "
            "automatically on first use, or on request through the `skill` "
            "tool):",
            "",
        ]
        for tool_name, body in self._active_tool_skills.items():
            parts.append(f"### tool-{tool_name.replace('_', '-')}")
            parts.append("")
            parts.append(body.strip())
            parts.append("")
        return "\n".join(parts).rstrip()

    def render_active_doc_skills(self) -> str:
        if not self._active_doc_skills:
            return ""
        parts = [
            "## Active Skills",
            "",
            "Playbooks activated this session (auto-selected by file type, or "
            "loaded on request through the `skill` tool):",
            "",
        ]
        for skill_name, body in self._active_doc_skills.items():
            text = body.strip()
            if len(text) > self._ACTIVE_SKILL_MAX_CHARS:
                where = ""
                if self._skill_registry is not None:
                    skill = self._skill_registry.lookup(skill_name)
                    path = str(getattr(skill, "file_path", "") or "")
                    if path:
                        where = f" Full text: {path}"
                text = (
                    text[: self._ACTIVE_SKILL_MAX_CHARS].rstrip()
                    + "\n\n...[skill truncated to keep context bounded; "
                    "read the rest from disk if it is needed."
                    + where
                    + "]"
                )
            parts.append(f"### {skill_name}")
            parts.append("")
            parts.append(text)
            parts.append("")
        return "\n".join(parts).rstrip()
