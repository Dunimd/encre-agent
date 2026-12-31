#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Regression tests for tool discovery search accuracy and caching."""

from types import SimpleNamespace
from typing import Any

from encre.builtin_plugins.manage.tool import _match_skills
from encre.tools.base import build_tool
from encre.tools.discovery import ToolDiscovery, _bm25_tokenize, _positive_text
from encre.tools.registry import ToolRegistry


async def _noop_execute(**_kwargs: Any) -> str:
    """Minimal executable used to register test tools."""
    return ""


def _tool(name: str, description: str, **extra: Any) -> Any:
    """Build a minimal registered tool."""
    return build_tool(
        name=name,
        description=description,
        input_schema={"type": "object", "properties": {}},
        execute=_noop_execute,
        **extra,
    )


GIT_DESCRIPTION = (
    "Run Git CLI commands against a local repository to inspect history, manage "
    "branches, stage and commit changes, or sync with remotes. Use this for routine "
    "version-control tasks such as viewing status/diff/log, creating branches, "
    "committing, pushing, pulling, stashing, or cloning. Do NOT use this for "
    "GitHub-specific actions (issues, PRs, releases) - use the github tool instead; "
    "and avoid it for large binary asset history. Tips: pass raw subcommand flags."
)
GITHUB_DESCRIPTION = (
    "GitHub operations through the official GitHub CLI (gh) - repositories, issues, "
    "pull requests, Actions, releases, gists, search and raw REST/GraphQL calls."
)


def test_negated_description_mentions_do_not_match() -> None:
    """A tool that says 'do NOT use for GitHub' is not a GitHub match."""
    registry = ToolRegistry()
    registry.register(_tool("git", GIT_DESCRIPTION))
    discovery = ToolDiscovery(registry)

    assert discovery.search("github") == []
    assert [card["name"] for card in discovery.search("git")] == ["git"]
    assert "github" not in _positive_text(GIT_DESCRIPTION).lower()


def test_exact_name_outranks_description_mentions_and_negative_prose() -> None:
    """An exact tool name outranks prose mentions and generic git tooling."""
    registry = ToolRegistry()
    registry.register(_tool("git", GIT_DESCRIPTION))
    registry.register(_tool("github", GITHUB_DESCRIPTION))
    registry.register(_tool("generic", "May help with github things in passing."))
    discovery = ToolDiscovery(registry)

    results = discovery.search("github")
    assert results[0]["name"] == "github"
    assert all(card["name"] != "git" for card in results)


def test_identifier_and_chinese_tokenization() -> None:
    """Search handles snake_case/camelCase identifiers and Chinese queries."""
    registry = ToolRegistry()
    registry.register(_tool("mcp_github_api", "Manage repositories and issues."))
    registry.register(_tool("番茄钟工具", "专注计时和任务提醒。"))
    discovery = ToolDiscovery(registry)

    assert discovery.search("github")[0]["name"] == "mcp_github_api"
    assert discovery.search("GitHub")[0]["name"] == "mcp_github_api"
    assert discovery.search("番茄钟")[0]["name"] == "番茄钟工具"
    assert {"githubapi", "api"} <= set(_bm25_tokenize("GitHubAPI"))


def test_search_cache_and_registry_revision_invalidate(monkeypatch: Any) -> None:
    """Repeated searches reuse the index and cache until the registry changes."""
    registry = ToolRegistry()
    registry.register(_tool("alpha", "Alpha tool for calendars."))
    discovery = ToolDiscovery(registry)

    builds = 0
    original_build = discovery._build

    def counting_build() -> None:
        nonlocal builds
        builds += 1
        original_build()

    monkeypatch.setattr(discovery, "_build", counting_build)
    assert discovery.search("calendar")[0]["name"] == "alpha"
    assert discovery.search("calendar")[0]["name"] == "alpha"
    assert builds == 1

    registry.register(_tool("beta", "Beta tool for calendars."))
    assert {card["name"] for card in discovery.search("calendar")} == {"alpha", "beta"}
    assert builds == 2
    assert registry.revision == 2


def test_skill_search_skips_hidden_and_negative_mentions() -> None:
    """Hidden tool guides and negated mentions cannot outrank the github skill."""
    skills = [
        SimpleNamespace(
            name="tool-git",
            description="Run local git subcommands.",
            aliases=[],
            when_to_use="Provider-side work belongs to github, not here.",
            hidden=True,
        ),
        SimpleNamespace(
            name="tool-git-alt",
            description="Git workflow helper.",
            aliases=[],
            when_to_use="Do not use for github issues.",
            hidden=False,
        ),
        SimpleNamespace(
            name="github",
            description="GitHub operations through the official GitHub CLI.",
            aliases=["gh"],
            when_to_use="Issues, pull requests, releases and Actions.",
            hidden=False,
        ),
    ]
    loop = SimpleNamespace(
        skill_registry=SimpleNamespace(list_all=lambda: list(skills)),
    )

    results = _match_skills(loop, "github", 5)
    assert results[0]["name"] == "github"
    assert all(item["name"] != "tool-git" for item in results)
