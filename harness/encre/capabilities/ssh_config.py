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

"""Local OpenSSH config parsing helpers for the SSH capability."""

from __future__ import annotations

import glob
import os
import re
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any


def _local_ssh_config_path() -> Path:
    return Path.home() / ".ssh" / "config"


def _strip_ssh_comment(line: str) -> str:
    quote = ""
    out: list[str] = []
    for ch in line:
        if ch in ("'", '"'):
            quote = "" if quote == ch else (ch if not quote else quote)
        elif ch == "#" and not quote:
            break
        out.append(ch)
    return "".join(out).strip()


def _unquote_ssh_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


_SSH_CONFIG_LINE_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_-]*)(?:\s*=\s*|\s+)(.*)$")


def _parse_ssh_config_file(
    path: Path,
    blocks: list[dict[str, Any]],
    seen: set[str],
    depth: int = 0,
) -> None:
    if depth > 10:
        return
    try:
        key = str(path.resolve())
    except OSError:
        key = str(path)
    if key in seen:
        return
    seen.add(key)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    current: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = _strip_ssh_comment(raw)
        if not line:
            continue
        match = _SSH_CONFIG_LINE_RE.match(line)
        if not match:
            continue
        directive = match.group(1).lower()
        value = _unquote_ssh_value(match.group(2))
        if directive == "host":
            patterns = value.split()
            current = {"patterns": patterns, "options": {}}
            blocks.append(current)
            continue
        if directive == "include":
            for pattern in value.split():
                expanded = os.path.expanduser(pattern)
                for item in sorted(glob.glob(expanded)):
                    _parse_ssh_config_file(Path(item), blocks, seen, depth + 1)
            continue
        if current is None:
            continue
        if (
            directive
            in (
                "hostname",
                "user",
                "port",
                "identityfile",
                "userknownhostsfile",
            )
            and directive not in current["options"]
        ):
            current["options"][directive] = value


def _local_ssh_config_blocks(path: Path | None = None) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    _parse_ssh_config_file(path or _local_ssh_config_path(), blocks, set())
    return blocks


def _match_host_pattern(alias: str, patterns: list[str]) -> bool:
    matched = False
    for raw in patterns:
        negated = raw.startswith("!")
        pattern = raw[1:] if negated else raw
        if not pattern:
            continue
        if fnmatchcase(alias, pattern):
            if negated:
                return False
            matched = True
    return matched


def _resolve_local_alias(alias: str, blocks: list[dict[str, Any]] | None = None, *, path: Path | None = None) -> dict[str, Any]:
    if blocks is None:
        blocks = _local_ssh_config_blocks(path)
    found: dict[str, str] = {}
    for block in blocks:
        if not _match_host_pattern(alias, block.get("patterns", [])):
            continue
        for key, value in block.get("options", {}).items():
            found.setdefault(key, str(value))
    result: dict[str, Any] = {}
    if found.get("hostname"):
        result["host"] = found["hostname"]
    if found.get("user"):
        result["user"] = found["user"]
    if found.get("port"):
        try:
            parsed_port = int(found["port"])
        except ValueError:
            parsed_port = 0
        if parsed_port > 0:
            result["port"] = parsed_port
    if found.get("identityfile"):
        result["key_file"] = os.path.expanduser(found["identityfile"])
    if found.get("userknownhostsfile"):
        result["known_hosts_path"] = os.path.expanduser(found["userknownhostsfile"])
    return result


def ssh_config_hosts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Return literal Host aliases from the local OpenSSH ``~/.ssh/config``."""
    blocks = _local_ssh_config_blocks(path)
    aliases: list[str] = []
    seen: set[str] = set()
    for block in blocks:
        for pattern in block.get("patterns", []):
            if pattern.startswith("!") or any(ch in pattern for ch in "*?["):
                continue
            if pattern and pattern not in seen:
                seen.add(pattern)
                aliases.append(pattern)
    result: dict[str, dict[str, Any]] = {}
    for alias in sorted(aliases):
        info = _resolve_local_alias(alias, blocks)
        info.setdefault("host", alias)
        result[alias] = info
    return result
