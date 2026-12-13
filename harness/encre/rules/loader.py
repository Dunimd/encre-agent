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

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from encre.config import get_data_dir
from encre.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class RuleFile:
    """A single loaded rule document with its source label and priority."""
    source: str
    content: str
    priority: int = 0


@dataclass
class RulePointer:
    """A scanned rule file the agent must read itself.

    File-type convention files (``.cursorrules``, ``AGENTS.md`` chains, ...)
    are never injected as content: the prompt only carries the path and a
    read-first instruction, and the agent loads the file with its own
    file-reading tools on demand.
    """
    source: str
    path: str
    priority: int = 0


_GLOBAL_RULES_DIR = "config/rules"
# Name of the subdirectory (under the Encre data dir) that holds global rules.

_PROJECT_RULE_PATTERNS: list[tuple[str, int, str]] = [
    (".encre/rules.md", 100, "encre"),
    (".cursorrules", 90, "cursor"),
    (".windsurfrules", 85, "windsurf"),
    (".clinerules", 80, "cline"),
    (".github/copilot-instructions.md", 60, "copilot"),
]

# AGENTS.md is a Codex-standard instruction file.  It is loaded through the
# Codex compatibility layer so we also get global AGENTS, override files,
# fallback filenames, and the layered directory chain used by Codex CLI.
_CODEX_RULE_PRIORITY = 65

# Context files (AGENTS.md / CLAUDE.md at the workspace root) are NOT injected
# as content any more.  The system prompt only carries a hint telling the agent
# these files exist and should be read first; the agent loads them itself with
# its file-reading tools.  Codex instructions that resolve to such a file
# inside the workspace are therefore skipped as well.
_CONTEXT_FILE_NAMES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md")


def read_global_rule_text(path: str) -> str:
    """Read a global rule file, decrypting it at rest.

    Global rules live under ``config/rules/`` and are encrypted with
    the same AES-256-GCM master key.  Rule files written before that migration
    are still plain Markdown, so a failed decrypt falls back to the raw text.

    Args:
        path: Path of the rule file to read.

    Returns:
        The rule text, or ``""`` when the file cannot be read.
    """
    from encre.storage.io import read_text as _read_stored_text

    try:
        raw = _read_stored_text(path, default="").strip()
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
        return ""
    # The store decrypts ciphertext and returns legacy plaintext unchanged.
    return raw


class RulesLoader:
    """Loads and caches project, global, and Codex rule files."""

    def __init__(self) -> None:
        """Initialise an empty signature-based cache."""
        self._cache: dict[str, tuple[tuple[Any, ...], list[RuleFile]]] = {}

    def clear_cache(self) -> None:
        """Drop all cached rule results."""
        self._cache.clear()

    def _project_signature(self, workspace_path: str) -> tuple[Any, ...]:
        """Build a cache signature from project rule file mtimes/sizes."""
        if not workspace_path or not os.path.isdir(workspace_path):
            return ()
        sig: list[Any] = []
        # Record mtime/size for each candidate file so changes invalidate cache.
        for rel_path, priority, name in _PROJECT_RULE_PATTERNS:
            full_path = os.path.join(workspace_path, rel_path)
            try:
                st = os.stat(full_path)
                sig.append((name, rel_path, st.st_mtime_ns, st.st_size, priority))
            except OSError:
                sig.append((name, rel_path, None, None, priority))
        return tuple(sig)

    def _global_signature(self) -> tuple[Any, ...]:
        """Build a cache signature from global rule markdown file mtimes/sizes."""
        rules_dir = get_data_dir() / _GLOBAL_RULES_DIR
        if not rules_dir.is_dir():
            return ()
        sig: list[Any] = []
        try:
            for entry in sorted(rules_dir.iterdir(), key=lambda p:
                p.name):
                if entry.suffix.lower() != ".md" or not entry.is_file():
                    continue
                try:
                    st = entry.stat()
                    sig.append((entry.name, st.st_mtime_ns, st.st_size))
                except OSError:
                    sig.append((entry.name, None, None))
        except Exception:
            return ()
        return tuple(sig)

    def load_project_rule_paths(
        self,
        workspace_path: str,
    ) -> list[RulePointer]:
        """Scan workspace rule files and return their paths (cached).

        Scanned convention files (``.encre/rules.md``, ``.cursorrules``,
        ``.windsurfrules``, ``.clinerules``, ``.github/copilot-instructions.md``)
        are NOT read into the prompt.  Only their paths are returned; the
        agent reads each file itself with its file-reading tools.
        """
        cache_key = f"project-paths:{workspace_path}"
        if not workspace_path or not os.path.isdir(workspace_path):
            return []
        signature = self._project_signature(workspace_path)
        cached = self._cache.get(cache_key)
        if cached is not None and cached[0] == signature:
            return list(cached[1])
        pointers: list[RulePointer] = []
        for rel_path, priority, name in _PROJECT_RULE_PATTERNS:
            full_path = os.path.join(workspace_path, rel_path)
            if os.path.isfile(full_path):
                pointers.append(
                    RulePointer(source=name, path=os.path.abspath(full_path), priority=priority)
                )
        # Higher-priority rules come first so they appear earlier in the prompt.
        pointers.sort(key=lambda r: -r.priority)
        self._cache[cache_key] = (signature, pointers)
        return pointers

    def load_global_rules(self) -> list[RuleFile]:
        """Load global rule files from the data dir (cached); priority 50."""
        cache_key = "global"
        rules_dir = get_data_dir() / _GLOBAL_RULES_DIR
        signature = self._global_signature()
        cached = self._cache.get(cache_key)
        if cached is not None and cached[0] == signature:
            return cached[1]
        if not rules_dir.is_dir():
            self._cache[cache_key] = (signature, [])
            return []

        rules: list[RuleFile] = []
        # Collect every top-level *.md file in the global rules directory.
        try:
            for entry in sorted(rules_dir.iterdir()):
                if entry.suffix.lower() == ".md" and entry.is_file():
                    content = read_global_rule_text(str(entry))
                    if content:
                        name = entry.stem
                        rules.append(
                            RuleFile(source=f"global:{name}", content=content, priority=50)
                        )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

        self._cache[cache_key] = (signature, rules)
        return rules

    def load_codex_rule_paths(
        self,
        workspace_path: str,
    ) -> list[RulePointer]:
        """Collect Codex-style instruction file paths for *workspace_path*.

        This covers ``~/.codex/AGENTS.md``, the layered ``AGENTS.md`` chain,
        ``developer_instructions``, and ``model_instructions_file`` from
        ``.codex/config.toml``.  Only the file paths are returned -- the
        agent reads each file itself with its file-reading tools.  Files
        whose basename is a context file (``AGENTS.md`` /
        ``AGENTS.override.md`` / ``CLAUDE.md``) *inside* the workspace are
        excluded: the context-files hint already points the agent at those,
        so listing them twice would only add noise.  The result is
        intentionally not cached here; :class:`RulesLoader` keeps the simple
        file-based cache for the fixed project-rule patterns and recomputes
        Codex rules on each prompt build.
        """
        try:
            from encre.codex_compat import build_codex_context
        except Exception as e:  # pragma: no cover - tomllib may be missing
            logger.debug("Codex compatibility layer unavailable: %s", e)
            return []

        ctx = build_codex_context(workspace_path)
        ws_norm = os.path.normcase(os.path.abspath(workspace_path)) if workspace_path else None
        pointers: list[RulePointer] = []
        for path, _content in ctx.instructions:
            label = f"codex:{Path(path).name}"
            # Only skip context files that live inside this workspace; a
            # global ~/.codex/AGENTS.md outside the workspace still gets a
            # pointer (the hint only covers workspace-root context files).
            if Path(path).name in _CONTEXT_FILE_NAMES:
                if ws_norm and os.path.normcase(os.path.abspath(path)).startswith(ws_norm):
                    continue
            pointers.append(
                RulePointer(source=label, path=str(path), priority=_CODEX_RULE_PRIORITY)
            )
        return pointers

    def build_rules_prompt(
        self, workspace_path: str, enable_project: bool = True, enable_global: bool = True
    ) -> str:
        """Assemble all enabled rules into one prompt string.

        Global rules (user-managed files under the data dir) are emitted as
        content.  Scanned file-type rule sources -- project convention files
        (``.cursorrules``, ``.encre/rules.md``, ...) and the Codex
        instruction chain -- are emitted as *pointers*: one line per file
        with its path and a read-first instruction.  The agent loads each
        file itself, so a large rule corpus costs a handful of tokens
        instead of its full size.

        Args:
            workspace_path: Workspace root used to find project rules.
            enable_project: Whether to include project/Codex rule pointers.
            enable_global: Whether to include global rules.

        Returns:
            The assembled rules prompt, or ``""`` when nothing applies.
        """
        blocks: list[str] = []

        if enable_global:
            global_rules = self.load_global_rules()
            for rule in global_rules:
                label = rule.source.replace("global:", "")
                blocks.append(f"[Global Rule: {label}]\n{rule.content}")

        if enable_project and workspace_path and os.path.isdir(workspace_path):
            pointers: list[RulePointer] = []
            pointers.extend(self.load_project_rule_paths(workspace_path))
            pointers.extend(self.load_codex_rule_paths(workspace_path))
            if pointers:
                lines = [
                    "The rule files below were detected in this session's scope. Read each",
                    "one with your file-reading tool NOW, before acting on any task, and",
                    "follow the conventions inside. Do not guess their contents:",
                    "",
                ]
                for p in pointers:
                    lines.append(f"- [{p.source}] — `{p.path}`")
                blocks.append("\n".join(lines))

        # Nothing to include: return an empty prompt.
        if not blocks:
            return ""

        # Separate rule blocks with a visual divider for the model.
        joined = "\n\n---\n\n".join(blocks)
        return joined
