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

__doc__ = """Resolve the sandbox grants for a CLI command owned by a plugin.

A CLI-backed plugin declares its external executable in ``requires_bins`` and
the executable's real capabilities under ``resources``.  When the terminal
tool runs a command whose leading program matches such a plugin, this module
turns the plugin's effective grants (manifest resources minus the user's
disabled ``resource`` options) into the JSON payload the Rust sandbox applies
through ``SandboxSession.spawn_confined``.

A matched plugin MUST declare ``process_spawn`` to become governed: that
token is its consent to run the external binary.  A matching manifest without
``process_spawn`` is refused before any process starts; switching the grant
off or naming a program outside its whitelist also fails closed.
"""


from dataclasses import dataclass, field
import re
from typing import Any

from encre.logging_config import get_logger
from encre.plugins.auth import auth_env
from encre.plugins.options import filter_resource_grants, option_enabled

logger = get_logger(__name__)

_WIN_SUFFIXES = (".exe", ".cmd", ".bat", ".com")


@dataclass(frozen=True)
class CliGrantDecision:
    """Result of matching a command against the installed plugin manifests."""

    plugin: str
    program: str
    grants: dict[str, Any] | None
    allowed: bool
    reason: str = ""
    env: dict[str, str] = field(default_factory=dict)


def _manifest_env(manifest: Any) -> dict[str, str]:
    """Default environment for a trusted plugin's CLI child.

    Only product-trusted tiers (``mandatory`` / ``system-default``) may inject
    manifest defaults into terminal commands; a user package cannot rewrite
    ``PATH`` / loader variables of a host CLI invocation.
    """
    if str(getattr(manifest, "tier", "") or "") not in ("mandatory", "system-default"):
        return {}
    return {
        str(key).strip(): str(value)
        for key, value in (getattr(manifest, "env", None) or {}).items()
        if str(key).strip()
    }


def _normalize_program(raw: str) -> str:
    text = (raw or "").strip().strip('"').strip("'")
    # basename on both slash styles so Windows paths parsed on POSIX still work
    text = re.split(r"[\\/]", text)[-1] if text else ""
    lowered = text.lower()
    for suffix in _WIN_SUFFIXES:
        if lowered.endswith(suffix):
            return lowered[: -len(suffix)]
    return lowered


def command_program(command: str) -> str:
    """Return the normalized first program token of *command* ('' if none)."""
    text = (command or "").lstrip()
    # Skip leading environment assignments (``FOO=bar gh ...``).
    while re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S*\s+", text):
        text = re.sub(r"^[A-Za-z_][A-Za-z0-9_]*=\S*\s+", "", text, count=1)
    if not text:
        return ""
    if text[0] in "\"'":
        quote = text[0]
        end = text.find(quote, 1)
        token = text[1:end] if end > 0 else text[1:]
    else:
        token = re.split(r"\s+", text, maxsplit=1)[0]
    return _normalize_program(token)


def _spawn_pattern_allows(patterns: list[str], program: str) -> bool:
    needle = _normalize_program(program)
    for pattern in patterns or []:
        pat = _normalize_program(str(pattern))
        if pat == "*":
            return True
        if pat.endswith("*") and needle.startswith(pat[:-1]):
            return True
        if needle == pat:
            return True
    return False


def resolve_cli_grants(command: str) -> CliGrantDecision | None:
    """Match *command* to a CLI plugin and compute its effective grants/env.

    Returns ``None`` when no plugin owns the command.  A matched plugin that
    has not declared ``process_spawn`` is denied outright; every governed CLI
    carries its effective ``filter_resource_grants`` view plus trusted
    manifest ``env`` defaults.
    """
    program = command_program(command)
    if not program:
        return None
    try:
        from encre.plugins.registry import get_shared_plugin_registry_raw

        registry = get_shared_plugin_registry_raw()
        manifests = registry.list_all()
    except Exception:
        return None
    owner = None
    for manifest in manifests:
        bins = [
            _normalize_program(str(bin_name))
            for bin_name in (getattr(manifest, "requires_bins", None) or [])
        ]
        if program not in bins:
            continue
        if getattr(manifest, "tier", "") != "mandatory":
            try:
                if registry.is_plugin_disabled(manifest.name):
                    continue
            except Exception as exc:
                logger.debug("plugin disabled check failed: %s", exc)
        owner = manifest
        break
    if owner is None:
        return None
    resources = dict(getattr(owner, "resources", None) or {})
    effective = filter_resource_grants(owner.name, resources)
    raw_env_names = effective.get("environment") or []
    allowed_env = (
        {str(name) for name in raw_env_names}
        if isinstance(raw_env_names, (list, tuple, set))
        else set()
    )
    env = _manifest_env(owner)
    # Saved login credentials reach the CLI only through env names declared by
    # ``manifest.auth`` AND still allowed by the effective environment grant.
    env.update(auth_env(owner, allowed_keys=allowed_env))
    if "process_spawn" not in resources:
        return CliGrantDecision(
            plugin=owner.name,
            program=program,
            grants={},
            allowed=False,
            env=env,
            reason=(
                f"plugin '{owner.name}' does not declare the 'process_spawn' "
                f"permission; refusing to run '{program}'"
            ),
        )
    spawn_patterns = effective.get("process_spawn") or []
    if not option_enabled(owner.name, "resource", "process_spawn"):
        return CliGrantDecision(
            plugin=owner.name,
            program=program,
            grants={},
            allowed=False,
            env=env,
            reason=(
                f"plugin '{owner.name}' has the 'process_spawn' permission "
                "disabled in plugin settings"
            ),
        )
    if not _spawn_pattern_allows(list(spawn_patterns), program):
        return CliGrantDecision(
            plugin=owner.name,
            program=program,
            grants=effective,
            allowed=False,
            env=env,
            reason=(
                f"program '{program}' is not allowed by plugin '{owner.name}' "
                "process_spawn grants"
            ),
        )
    return CliGrantDecision(
        plugin=owner.name,
        program=program,
        grants=effective,
        allowed=True,
        env=env,
    )