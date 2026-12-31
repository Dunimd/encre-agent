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

__doc__ = """Local OpenSSH config parsing helpers for the SSH capability."""


import glob
import os
import re
import stat as stat_mod
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from encre.capabilities.fs import atomic_write

_MAX_SSH_CONFIG_BYTES = 1024 * 1024


def _local_ssh_config_path() -> Path:
    return Path.home() / ".ssh" / "config"


def expand_ssh_path(value: str) -> str:
    """Expand ``~`` and normalize separators for a local SSH-related path."""
    text = str(value or "").strip()
    if not text:
        return ""
    expanded = os.path.expanduser(text)
    try:
        return os.path.normpath(expanded)
    except (TypeError, ValueError):
        return expanded


def _split_ssh_comment(line: str) -> tuple[str, str]:
    quote = ""
    for index, ch in enumerate(line):
        if ch in ("'", '"'):
            quote = "" if quote == ch else (ch if not quote else quote)
        elif ch == "#" and not quote:
            return line[:index], line[index:]
    return line, ""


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
        if path.stat().st_size > _MAX_SSH_CONFIG_BYTES:
            return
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
            current = {"patterns": patterns, "options": {}, "source": path}
            blocks.append(current)
            continue
        if directive == "match":
            # Match is conditional and may not be followed by a Host line;
            # stop collecting options into the preceding Host block.
            current = None
            continue
        if directive == "include":
            for pattern in value.split():
                expanded = expand_ssh_path(pattern)
                if not os.path.isabs(expanded):
                    expanded = os.path.normpath(str(path.parent / expanded))
                for item in sorted(glob.glob(expanded)):
                    item_path = Path(item)
                    if item_path.is_file():
                        _parse_ssh_config_file(item_path, blocks, seen, depth + 1)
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
        result["key_file"] = expand_ssh_path(found["identityfile"])
    if found.get("userknownhostsfile"):
        result["known_hosts_path"] = expand_ssh_path(found["userknownhostsfile"])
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


def _remove_host_alias_from_file(path: Path, alias: str) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    changed = False
    index = 0
    while index < len(lines):
        raw = lines[index]
        stripped = _strip_ssh_comment(raw)
        match = _SSH_CONFIG_LINE_RE.match(stripped)
        if match and match.group(1).lower() == "host":
            patterns = _unquote_ssh_value(match.group(2)).split()
            if alias in patterns:
                remaining = [pattern for pattern in patterns if pattern != alias]
                changed = True
                if remaining:
                    content, comment = _split_ssh_comment(raw)
                    indent = content[: len(content) - len(content.lstrip())]
                    if raw.endswith("\r\n"):
                        ending = "\r\n"
                    elif raw.endswith("\n"):
                        ending = "\n"
                    else:
                        ending = ""
                    comment_text = comment.rstrip("\r\n").strip()
                    rewritten = f"{indent}Host {' '.join(remaining)}"
                    if comment_text:
                        rewritten = f"{rewritten} {comment_text}"
                    out.append(f"{rewritten}{ending}")
                    index += 1
                    continue
                index += 1
                while index < len(lines):
                    next_raw = lines[index]
                    next_match = _SSH_CONFIG_LINE_RE.match(_strip_ssh_comment(next_raw))
                    if next_match and next_match.group(1).lower() in ("host", "match"):
                        break
                    index += 1
                continue
        out.append(raw)
        index += 1
    if not changed:
        return False
    try:
        write_path = path.resolve()
        mode = stat_mod.S_IMODE(path.stat().st_mode)
        atomic_write(write_path, "".join(out).encode("utf-8"), mode=mode)
    except OSError:
        return False
    return True


def ssh_config_remove_host(alias: str, path: Path | None = None) -> bool:
    """Remove a literal Host alias from the local OpenSSH config.

    Only exact literal aliases are removed; wildcard and negated patterns are
    left untouched.  Lines belonging to a block whose Host line becomes empty
    are removed together with that Host line.  Returns ``True`` when at least
    one config file was changed.
    """
    target = str(alias or "").strip()
    if not target or target.startswith("!") or any(ch in target for ch in "*?["):
        return False
    blocks = _local_ssh_config_blocks(path)
    sources: list[Path] = []
    seen: set[str] = set()
    for block in blocks:
        if target not in block.get("patterns", []):
            continue
        source = block.get("source")
        if not isinstance(source, Path):
            continue
        key = str(source)
        if key not in seen:
            seen.add(key)
            sources.append(source)
    changed = False
    for source in sources:
        if _remove_host_alias_from_file(source, target):
            changed = True
    return changed
