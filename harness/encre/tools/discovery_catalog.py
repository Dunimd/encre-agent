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

__doc__ = """Search hints and the default model-facing tool set for tool discovery.

Split out of :mod:`encre.tools.discovery` (which re-exports the names): the
keyword triggers the BM25 index searches, ``BASE_TOOLS`` -- the built-in
plugin tools always listed in the default request payload -- and
``CONTROL_TOOLS`` -- the harness loop-control tools that join the same
default payload whenever the loop registers them.  Pure data; no imports
beyond typing.
"""

from typing import Any

# ------------------------------------------------------------------------------
# Keyed by tool name. Each entry contributes searchable text and a coarse
# category to help the model judge relevance.

_TOOL_HINTS: dict[str, dict[str, Any]] = {
    # File I/O -- base (also indexed for queries that mention them by name)
    "file_read": {
        "category": "filesystem",
        "triggers": ["read", "open file", "cat", "view", "load file", "look at", "inspect"],
    },
    "file_write": {
        "category": "filesystem",
        "triggers": ["write", "create file", "save", "new file", "overwrite"],
    },
    "file_edit": {
        "category": "filesystem",
        "triggers": ["edit", "modify", "change line", "patch", "replace text", "rewrite"],
    },
    "apply_patch": {
        "category": "filesystem",
        "triggers": ["apply patch", "diff", "unified diff", "multi-file edit", "git patch"],
    },
    "grep": {
        "category": "search",
        "triggers": ["search", "find text", "regex", "ripgrep", "rg", "match pattern"],
    },
    "glob": {
        "category": "search",
        "triggers": ["find files", "glob", "by pattern", "list files", "*.py", "**/*.ts"],
    },
    # Shell
    "bash": {
        "category": "shell",
        "triggers": ["shell", "command", "execute", "run script", "terminal"],
    },
    "bash_output": {
        "category": "shell",
        "triggers": ["background", "background shell output", "poll process", "shell tail"],
    },
    "bash_kill": {
        "category": "shell",
        "triggers": ["kill process", "terminate shell", "stop bash"],
    },
    "bash_list": {
        "category": "shell",
        "triggers": ["list shells", "background processes", "running shells"],
    },
    "process_list": {
        "category": "shell",
        "triggers": ["system processes", "running apps", "tasklist", "ps"],
    },
    "process_kill": {
        "category": "shell",
        "triggers": ["kill app", "terminate process", "force quit", "end task"],
    },
    # Web / network
    "web_fetch": {
        "category": "web",
        "triggers": ["fetch url", "download", "http get", "scrape page", "read web page"],
    },
    "web_search": {
        "category": "web",
        "triggers": ["search web", "google", "duckduckgo", "internet search", "lookup online"],
    },
    "rest_client": {
        "category": "web",
        "triggers": ["rest api", "http request", "api call", "curl", "post json"],
    },
    # Containers / deploy / data infra
    "docker": {
        "category": "infra",
        "triggers": ["docker", "container", "image", "compose"],
    },
    "deploy": {
        "category": "infra",
        "triggers": ["deploy", "release", "publish", "ship"],
    },
    "database": {
        "category": "data",
        "triggers": ["database", "sql", "query", "postgres", "mysql", "sqlite"],
    },
    # Code intelligence
    "lsp": {
        "category": "code_intel",
        "triggers": [
            "lsp",
            "language server",
            "hover",
            "go to definition",
            "diagnostics",
            "rename symbol",
        ],
    },
    "git": {
        "category": "code_intel",
        "triggers": ["git", "commit", "diff", "branch", "log", "blame", "status"],
    },
    # Browser / GUI
    "browser": {
        "category": "gui",
        "triggers": [
            "browser",
            "chromium",
            "click button",
            "navigate url",
            "screenshot page",
            "cdp",
        ],
    },
    "computer": {
        "category": "gui",
        "triggers": [
            "desktop",
            "windows",
            "ui automation",
            "click ui",
            "type",
            "screenshot",
            "screen",
            "mouse",
            "keyboard",
            "observe",
        ],
    },
    # Notebook / docs
    "notebook": {
        "category": "data",
        "triggers": ["jupyter", "ipynb", "cells", "kernel", "execute notebook"],
    },
    "pdf": {
        "category": "docs",
        "triggers": ["pdf", "extract text", "pdf pages"],
    },
    "spreadsheet": {
        "category": "data",
        "triggers": ["excel", "xlsx", "csv", "sheet", "rows", "columns"],
    },
    "image": {
        "category": "media",
        "triggers": ["image", "resize", "crop", "ocr", "convert image"],
    },
    # Memory (shared, both modes)
    "memory_create": {
        "category": "memory",
        "triggers": ["remember", "save note", "memory create"],
    },
    "memory_read": {
        "category": "memory",
        "triggers": ["recall", "load memory", "memory read"],
    },
    "memory_update": {
        "category": "memory",
        "triggers": ["update memory", "edit note"],
    },
    "memory_search": {
        "category": "memory",
        "triggers": ["search memory", "find note", "memory semantic"],
    },
    "memory_link": {
        "category": "memory",
        "triggers": ["link memory", "connect memories", "memory relation", "supersede memory"],
    },
    "memory_fade": {
        "category": "memory",
        "triggers": ["fade memory", "forget", "archive memory", "restore memory"],
    },
    "memory_merge": {
        "category": "memory",
        "triggers": ["merge memory", "dedupe memory", "combine notes"],
    },
    "memory_status": {
        "category": "memory",
        "triggers": ["memory status", "memory health", "memory graph stats"],
    },
    "memory_profile": {
        "category": "memory",
        "triggers": [
            "user profile",
            "user preferences",
            "about the user",
            "expertise",
            "communication style",
            "persona",
            "profile query",
            "profile update",
        ],
    },
    # Task / scheduling
    "task": {
        "category": "task",
        "triggers": [
            "task",
            "schedule task",
            "background task",
            "list tasks",
            "task details",
            "stop task",
            "task output",
            "task result",
            "update task",
        ],
    },
    "cron": {
        "category": "task",
        "triggers": [
            "cron",
            "schedule",
            "recurring",
            "every minute",
            "every hour",
            "list cron",
            "delete cron",
            "remove schedule",
        ],
    },
    # Sub-agent
    "agent": {
        "category": "delegation",
        "triggers": [
            "sub agent",
            "delegate",
            "spawn agent",
            "team",
            "parallel work",
            "workflow",
            "dag",
            "orchestration",
            "complex goal",
        ],
    },
    # Self
    "manage": {
        "category": "meta",
        "triggers": [
            "find tool",
            "search tools",
            "discover tool",
            "install tool",
            "register tool",
            "create tool",
            "new tool",
            "god tool",
            "manage",
            "install agent",
            "register agent",
            "install skill",
            "register skill",
            "install mcp",
            "connect mcp",
            "mcp server",
        ],
    },
    "question": {
        "category": "communication",
        "triggers": ["ask user", "question", "clarify", "confirm intent", "gather context"],
    },
    "todo": {
        "category": "task",
        "triggers": ["todo", "checklist", "track progress"],
    },
    "info": {
        "category": "communication",
        "triggers": [
            "card",
            "info card",
            "widget",
            "flight",
            "airplane",
            "plane",
            "boarding pass",
            "flight status",
            "train",
            "railway",
            "high speed rail",
            "bullet train",
            "CRH",
            "ship",
            "cruise",
            "ferry",
            "boat",
            "vessel",
            "sailing",
            "itinerary",
            "travel card",
            "trip card",
        ],
    },
    # Lint / format
    "lint_format": {
        "category": "code_intel",
        "triggers": [
            "lint",
            "format",
            "linter",
            "linting",
            "code format",
            "ruff",
            "pylint",
            "black",
            "isort",
            "format code",
            "fix lint",
            "autoformat",
            "check style",
        ],
    },
    # Test runner
    "test_run": {
        "category": "code_intel",
        "triggers": [
            "test",
            "pytest",
            "vitest",
            "jest",
            "cargo test",
            "run test",
            "test suite",
            "unit test",
            "coverage",
        ],
    },
    # Archive / compression
    "archive": {
        "category": "filesystem",
        "triggers": ["archive", "compress", "zip", "tar", "extract archive", "unzip"],
    },
    # Chart / visualization
    "chart": {
        "category": "data",
        "triggers": [
            "chart",
            "graph",
            "plot",
            "visualization",
            "bar chart",
            "pie chart",
            "line chart",
        ],
    },
    # Diagram / flowchart
    "diagram": {
        "category": "data",
        "triggers": ["diagram", "flowchart", "sequence diagram", "uml", "mermaid"],
    },
    # Diff / compare
    "diff": {
        "category": "code_intel",
        "triggers": ["diff", "compare files", "file comparison", "side by side"],
    },
    # Email
    "email": {
        "category": "communication",
        "triggers": ["email", "send mail", "outlook", "gmail", "compose email"],
    },
    # Notifications
    "notify": {
        "category": "communication",
        "triggers": ["notification", "notify", "alert", "push", "desktop notification"],
    },
    # Environment variables
    "env_manager": {
        "category": "infra",
        "triggers": ["environment variable", "env", ".env", "set env", "get env"],
    },
    # Cloud storage
    "cloud_storage": {
        "category": "infra",
        "triggers": [
            "cloud storage",
            "s3",
            "oss",
            "upload file",
            "download file",
            "object storage",
        ],
    },
    # GitHub
    "github": {
        "category": "code_intel",
        "triggers": ["github", "pr", "pull request", "issue", "repository", "repo", "github api"],
    },
    # SSH
    "ssh": {
        "category": "infra",
        "triggers": ["ssh", "remote", "server", "connect ssh", "remote shell"],
    },
    # Image generation / editing
    "generate_image": {
        "category": "media",
        "triggers": [
            "generate image",
            "create image",
            "draw",
            "dalle",
            "image generation",
            "text to image",
        ],
    },
    "edit_image": {
        "category": "media",
        "triggers": ["edit image", "modify image", "inpaint", "image edit"],
    },
    "image_variation": {
        "category": "media",
        "triggers": ["image variation", "similar image", "variant"],
    },
    # Audio / media API
    "transcribe_audio": {
        "category": "media",
        "triggers": ["transcribe", "speech to text", "whisper", "audio transcription"],
    },
    "translate_audio": {
        "category": "media",
        "triggers": ["translate audio", "audio translation", "speech translate"],
    },
    "create_embeddings": {
        "category": "data",
        "triggers": ["embedding", "vectorize", "text embedding", "semantic search setup"],
    },
    "create_moderation": {
        "category": "data",
        "triggers": ["moderate", "content moderation", "toxicity", "safety check"],
    },
    # Platform API
    "file_api": {
        "category": "meta",
        "triggers": ["platform file", "file api", "upload file api", "platform storage"],
    },
    "batch_api": {
        "category": "meta",
        "triggers": ["batch api", "batch processing", "bulk api"],
    },
    "fine_tuning_api": {
        "category": "meta",
        "triggers": ["fine tune", "fine tuning", "model training", "custom model"],
    },
    # Utility tools
    "hash_crypto": {
        "category": "data",
        "triggers": ["hash", "md5", "sha", "encrypt", "decrypt", "crypto"],
    },
    "json_tool": {
        "category": "data",
        "triggers": ["json", "json query", "json path", "json schema", "transform json"],
    },
    "qr_code": {
        "category": "media",
        "triggers": ["qr code", "qrcode", "scan qr", "generate qr"],
    },
    "translation": {
        "category": "communication",
        "triggers": ["translate", "translation", "language", "i18n", "localization"],
    },
}


# -- Default model-facing tool set ---------------------------------------------
# The default request payload carries only these host built-in tools, as bare
# definitions (name + argument structure, no usage prose).  Every other
# registered tool (plugin, MCP, bundled agent/skill, ...) stays active and
# callable and is explored through manage(action="discover").

BASE_TOOLS: frozenset[str] = frozenset(
    {
        # ea-tool-file-read / -file-write / -file-edit
        "file_read",
        "file_write",
        "file_edit",
        # ea-tool-terminal
        "bash",
        "bash_output",
        "bash_kill",
        "bash_list",
        "process_list",
        "process_kill",
        # ea-tool-web-search
        "web_search",
        # ea-tool-manage
        "manage",
        # ea-tool-plugin-api
        "plugin_api",
        # ea-tool-memory
        "memory_create",
        "memory_read",
        "memory_update",
        "memory_search",
        "memory_link",
        "memory_status",
        "memory_profile",
        "memory_fade",
        "memory_merge",
    }
)

#: Loop-control workflow tool names: they join the default model-facing payload
#: whenever registered. ``goal_complete`` is registered by ``encre.tools.builtin``;
#: ``submit_review`` is provided by the installable ``ea-tool-submit-review`` plugin.
CONTROL_TOOLS: frozenset[str] = frozenset(
    {
        "goal_complete",
        "submit_review",
    }
)

