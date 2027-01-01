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

__doc__ = """Watch provider contributed by ``ea-tool-github``.

Registers the ``github_repo`` watch kind so ``content_watch`` can monitor a
GitHub repository's releases, open issues or open pull requests through the
signed-in ``gh`` CLI. Target format: ``owner/repo``. Ships the
``github-releases`` / ``github-issues`` / ``github-pulls`` watch templates in
category ``open-source``.
"""

import asyncio
import hashlib
import json
import re
from typing import Any

from encre.pluginapi.process import run_oneshot_text
from encre.pluginapi.watch import WatchObservation, WatchProvider, WatchTemplate

_TARGET_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ENDPOINTS = {
    "releases": "repos/{target}/releases?per_page=10",
    "issues": "repos/{target}/issues?state=open&per_page=20",
    "pulls": "repos/{target}/pulls?state=open&per_page=20",
}


def _item_key(scope: str, item: dict[str, Any]) -> str:
    if scope == "releases":
        return ":".join(str(item.get(part) or "") for part in ("id", "tag_name", "published_at"))
    return f"{item.get('number')}:{item.get('updated_at')}"


def _item_title(scope: str, item: dict[str, Any]) -> str:
    if scope == "releases":
        return str(item.get("tag_name") or item.get("name") or item.get("id") or "")
    return f"#{item.get('number')} {item.get('title') or ''}".strip()


class GitHubRepoWatchProvider(WatchProvider):
    """Watch repository releases / issues / pull requests via ``gh api``."""

    kind = "github_repo"
    label = "GitHub repository"
    description = (
        "Monitor a GitHub repository's releases, open issues or open pull requests using the signed-in gh CLI. Target: owner/repo."
    )
    target_label = "owner/repo"
    params_schema = {
        "type": "object",
        "properties": {
            "scope": {
                "type": "string",
                "enum": ["releases", "issues", "pulls"],
                "default": "releases",
                "description": "Repository activity to watch (default releases).",
            }
        },
        "required": [],
    }
    templates = (
        WatchTemplate(
            id="github-releases",
            label="GitHub releases",
            description=("Watch a repository's new releases. Add with target=owner/repo."),
            category="open-source",
            target_label="owner/repo",
            params={"scope": "releases"},
            interval=1800.0,
            tags=("github", "releases"),
        ),
        WatchTemplate(
            id="github-issues",
            label="GitHub open issues",
            description=("Watch a repository's newly opened issues. Add with target=owner/repo."),
            category="open-source",
            target_label="owner/repo",
            params={"scope": "issues"},
            interval=1800.0,
            tags=("github", "issues"),
        ),
        WatchTemplate(
            id="github-pulls",
            label="GitHub open pull requests",
            description=("Watch a repository's pull requests. Add with target=owner/repo."),
            category="open-source",
            target_label="owner/repo",
            params={"scope": "pulls"},
            interval=1800.0,
            tags=("github", "pulls"),
        ),
    )

    def validate(self, target: str, params: dict[str, Any]) -> None:
        super().validate(target, params)
        if not _TARGET_RE.match(str(target or "").strip()):
            raise ValueError("github_repo target must be 'owner/repo'")
        scope = str(params.get("scope") or "releases").strip().lower()
        if scope not in _ENDPOINTS:
            raise ValueError("github_repo scope must be one of: releases, issues, pulls")

    async def poll(
        self,
        *,
        target: str,
        params: dict[str, Any],
        state: dict[str, Any],
    ) -> WatchObservation:
        scope = str(params.get("scope") or "releases").strip().lower()
        endpoint = _ENDPOINTS[scope].format(target=target)
        result = await asyncio.to_thread(
            run_oneshot_text,
            ["gh", "api", endpoint],
            timeout=30.0,
        )
        if result.get("timed_out"):
            raise RuntimeError("gh api timed out")
        if int(result.get("code") or 0) != 0:
            detail = str(result.get("stderr") or result.get("stdout") or "").strip()
            raise RuntimeError(f"gh api failed: {detail[:300] or 'unknown error'}")
        try:
            payload = json.loads(str(result.get("stdout") or "[]"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"gh api returned invalid JSON: {exc}") from exc
        if not isinstance(payload, list):
            raise RuntimeError("gh api returned an unexpected payload")
        items = [item for item in payload if isinstance(item, dict)]
        if scope == "issues":
            items = [item for item in items if "pull_request" not in item]
        keys = [_item_key(scope, item) for item in items]
        titles = {_item_key(scope, item): _item_title(scope, item) for item in items}
        previous = [str(x) for x in state.get("seen_ids") or []]
        fingerprint = str(state.get("fingerprint") or "")
        fresh = [key for key in keys if key not in previous]
        summary = ""
        if previous and fresh:
            listed = [titles.get(key, key) for key in fresh[:3]]
            summary = f"{len(fresh)} new {scope} item(s): " + "; ".join(listed)
            fingerprint = hashlib.sha256(",".join(fresh).encode("utf-8")).hexdigest()
        elif not fingerprint:
            fingerprint = hashlib.sha256(",".join(keys[:20]).encode("utf-8")).hexdigest()
        return WatchObservation(
            fingerprint=fingerprint,
            summary=summary,
            state={"seen_ids": keys[:30]},
        )
