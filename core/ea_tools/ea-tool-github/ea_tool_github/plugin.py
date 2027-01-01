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

__doc__ = """Plugin manifest and factory for the ``ea-tool-github`` system-default tool.

The package is a CLI-backed tool: it ships the ``github`` skill (a complete
``gh`` command reference), declares the official GitHub CLI as a required
binary, and contributes the ``github_repo`` watch provider to
``content_watch`` on activation, including the ``github-releases`` /
``github-issues`` / ``github-pulls`` watch templates. Activation bootstraps
``gh`` when it is
missing, so every GitHub workflow — repositories, issues, pull requests,
Actions, projects, releases, gists, search and raw API calls — runs through
one unified CLI surface.
"""


from typing import Any

from encre.pluginapi import EncrePlugin, SkillPlugin

from ea_tool_github.watch import GitHubRepoWatchProvider

__all__ = ["create_plugin"]

#: Platform-specific install steps for the official GitHub CLI. Each step is
#: filtered by host platform and only runs when ``gh`` is not already on PATH.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:gh",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "GitHub.cli",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:gh",
        "platforms": ["darwin"],
        "command": ["brew", "install", "gh"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:gh",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y gh; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y gh; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm github-cli; "
                "else echo 'no supported package manager for gh' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> EncrePlugin:
    """Build a fresh :class:`_GitHubPlugin` instance for the harness to register."""
    return _GitHubPlugin()


class _GitHubPlugin(SkillPlugin):
    """SkillPlugin registration for the unified ``ea-tool-github`` CLI tool."""

    name = "ea-tool-github"
    display_name = "GitHub"
    icon = "assets/icon.svg"
    description = (
        "GitHub CLI (gh): repositories, issues, pull requests (PRs), Actions "
        "workflows, projects, releases, gists, code search and REST/GraphQL "
        "API calls. Use for any GitHub task through the terminal."
    )
    category = "dev"
    version = "0.5.1"
    docs = "https://cli.github.com/manual/gh_auth_login"
    homepage = "https://cli.github.com/"
    author = "GitHub"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    tags = [
        "system-default",
        "tool",
        "dev",
        "github",
        "gh",
        "cli",
        "git",
        "issues",
        "pull-requests",
        "actions",
        "releases",
    ]
    requires_bins = ["gh"]
    permissions = ["skills:register", "watch:register"]
    bootstrap = _BOOTSTRAP
    env = {"GH_PROMPT_DISABLED": "1"}
    #: In-Encre login contract shared by every CLI plugin: choose an account
    #: host, then either finish ``gh``'s browser device-code flow or paste a
    #: personal access token.  Browser login lets ``gh`` own its credential
    #: store; token login materialises through ``gh auth login --with-token``
    #: and keeps an encrypted copy so edits overwrite the CLI profile and the
    #: stored token is injected as ``GH_TOKEN`` for sandboxed runs.
    auth = {
        "kind": "cli",
        "title": "GitHub",
        "description": "Sign in so the gh CLI can access your GitHub account.",
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": [
                    "gh",
                    "auth",
                    "login",
                    "--hostname",
                    "{host}",
                    "--web",
                    "--git-protocol",
                    "{git_protocol}",
                    "--skip-ssh-key",
                ],
                "timeout": 300,
                "code_pattern": r"one-time code:\s*([A-Z0-9]{4}-[A-Z0-9]{4})",
                "url_pattern": r"(https://github\.com/login/device)",
                "options": [
                    {
                        "key": "host",
                        "label": "GitHub host",
                        "label_key": "pluginAuth.githubHostLabel",
                        "type": "text",
                        "required": True,
                        "default": "github.com",
                        "placeholder": "github.com",
                        "placeholder_key": "pluginAuth.githubHostPlaceholder",
                    },
                    {
                        "key": "git_protocol",
                        "label": "Git protocol",
                        "label_key": "pluginAuth.githubProtocolLabel",
                        "type": "select",
                        "default": "https",
                        "choices": [
                            {"value": "https", "label": "HTTPS", "label_key": "pluginAuth.githubProtocolHttps"},
                            {"value": "ssh", "label": "SSH", "label_key": "pluginAuth.githubProtocolSsh"},
                        ],
                    },
                ],
            },
            {
                "id": "token",
                "kind": "fields",
                "label": "Paste an authentication token",
                "label_key": "pluginAuth.tokenLogin",
                "fields": [
                    {
                        "key": "token",
                        "label": "Personal Access Token",
                        "label_key": "pluginAuth.githubTokenLabel",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "GH_TOKEN",
                        "placeholder": "ghp_... or github_pat_...",
                        "placeholder_key": "pluginAuth.githubTokenPlaceholder",
                    },
                    {
                        "key": "host",
                        "label": "GitHub host",
                        "label_key": "pluginAuth.githubHostLabel",
                        "type": "text",
                        "required": True,
                        "default": "github.com",
                        "placeholder": "github.com",
                        "placeholder_key": "pluginAuth.githubHostPlaceholder",
                    },
                ],
                "apply": [
                    {
                        "command": ["gh", "auth", "login", "--hostname", "{host}", "--with-token"],
                        "input": "{token}\n",
                        "timeout": 60,
                    },
                ],
            },
        ],
        "env": {"GH_TOKEN": "{token}", "GH_HOST": "{host}"},
        "status": {
            "command": ["gh", "auth", "status"],
            "timeout": 10,
            "ok_codes": [0],
            "account_pattern": r"Logged in to [^\s]+ account ([^\s(]+)",
            # `gh auth status` checks the token against the API, so a
            # signed-in host without VPN/proxy fails it.  Fall back to gh's
            # own config file, where the active account lives.
            "local_files": [
                "~/.config/gh/hosts.yml",
                "~/Library/Application Support/GitHub CLI/hosts.yml",
                "~/AppData/Roaming/GitHub CLI/hosts.yml",
                "$GH_CONFIG_DIR/hosts.yml",
            ],
            "local_account_pattern": r"^\s*user:\s*['\"]?([^\s'\"]+)",
        },
        "logout": [
            {
                "command": ["gh", "auth", "logout", "--hostname", "{host}"],
                "env": {"GH_PROMPT_DISABLED": "1"},
                "timeout": 60,
            },
        ],
    }
    #: Real capabilities of the GitHub CLI, enforced by the OS sandbox when
    #: the terminal runs ``gh``: GitHub endpoints + loopback OAuth listener,
    #: any repo the user runs gh in plus its config/cache/state files, the
    #: runtime helpers it spawns (gh itself, git, ssh), and the env it reads.
    #: Toggling a row off in plugin settings removes that grant before spawn;
    #: toggling ``process_spawn`` off refuses the ``gh`` command outright.
    resources = {
        "network": [
            "api.github.com",
            "github.com",
            "*.github.com",
            "*.githubusercontent.com",
            "*.githubassets.com",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.config/gh/**",
            "~/.cache/gh/**",
            "~/Library/Caches/gh/**",
            "~/AppData/Roaming/GitHub CLI/**",
            "~/AppData/Local/GitHub CLI/**",
            "~/.config/git/**",
            "~/.gitconfig",
        ],
        "file_write": [
            "~/.config/gh/**",
            "~/.cache/gh/**",
            "~/Library/Caches/gh/**",
            "~/.local/state/gh/**",
            "~/AppData/Roaming/GitHub CLI/**",
            "~/AppData/Local/GitHub CLI/**",
            "~/.config/git/**",
            "~/.gitconfig",
        ],
        "process_spawn": ["gh", "git", "ssh"],
        "environment": [
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GH_HOST",
            "GH_REPO",
            "GH_CONFIG_DIR",
            "GH_PROMPT_DISABLED",
            "XDG_CONFIG_HOME",
            "HOME",
            "PATH",
            "SSH_AUTH_SOCK",
        ],
    }

    def on_activate(self, context: Any = None) -> None:
        """Contribute the ``github_repo`` watch provider to content_watch."""
        if context is None:
            return
        context.watch_providers.register(GitHubRepoWatchProvider())
