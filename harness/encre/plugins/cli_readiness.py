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

__doc__ = """CLI plugin readiness gate.

CLI-backed plugins declare their external executable in ``requires_bins`` and
interactive login in ``auth``.  Before the model is allowed to use such a CLI
(through the terminal tool or by activating its skill), the host must verify
that the executable is installed and authenticated.  Missing executables are
provisioned through the existing declarative bootstrap pipeline; missing login
opens the shared plugin configuration surface and waits briefly for the user
to finish, so the calling tool can continue without a separate wake-up step.
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger
from encre.plugins.auth import auth_status, has_auth_declaration
from encre.plugins.bootstrap import (
    bin_status_map,
    clear_bin_status_cache,
    ensure_plugin_requirements,
    installable_bins,
)

logger = get_logger(__name__)

__all__ = [
    "CliReadiness",
    "is_cli_plugin",
    "manifest_for_plugin",
    "manifest_for_skill",
    "notify_auth_required",
    "read_cli_readiness",
    "ensure_cli_ready",
    "ensure_cli_ready_for_plugin",
    "ensure_cli_ready_for_skill",
]


@dataclass
class CliReadiness:
    """Snapshot of one CLI plugin's install + login readiness."""

    plugin: str
    display_name: str
    required_bins: list[str] = field(default_factory=list)
    installed_bins: list[str] = field(default_factory=list)
    missing_bins: list[str] = field(default_factory=list)
    installable_bins: list[str] = field(default_factory=list)
    auth_declared: bool = False
    authenticated: bool | None = None
    auth_status: dict[str, Any] = field(default_factory=dict)
    stage: str = ""
    ready: bool = True
    message: str = ""
    install_errors: list[str] = field(default_factory=list)

    def public_payload(self) -> dict[str, Any]:
        """JSON-safe summary returned to model tools and UI events."""
        payload: dict[str, Any] = {
            "plugin": self.plugin,
            "display_name": self.display_name,
            "ready": self.ready,
            "stage": self.stage,
            "required_bins": list(self.required_bins),
            "missing_bins": list(self.missing_bins),
        }
        if self.installable_bins:
            payload["installable_bins"] = list(self.installable_bins)
        if self.auth_declared:
            payload["authenticated"] = self.authenticated
        if self.message:
            payload["message"] = self.message
        if self.install_errors:
            payload["install_errors"] = list(self.install_errors)
        return payload


def _display_name(manifest: Any) -> str:
    return str(getattr(manifest, "display_name", "") or getattr(manifest, "name", "") or "")


def is_cli_plugin(manifest: Any) -> bool:
    """True when *manifest* declares an external CLI or login contract."""
    if not manifest:
        return False
    bins = list(getattr(manifest, "requires_bins", None) or [])
    return bool(bins) or has_auth_declaration(manifest)


def read_cli_readiness(manifest: Any, *, refresh: bool = False) -> CliReadiness:
    """Probe install + login state for *manifest* without side effects."""
    plugin = str(getattr(manifest, "name", "") or "")
    required = [
        str(item).strip()
        for item in (getattr(manifest, "requires_bins", None) or [])
        if str(item).strip()
    ]
    state = CliReadiness(
        plugin=plugin,
        display_name=_display_name(manifest),
        required_bins=required,
        installable_bins=installable_bins(manifest) if required else [],
    )
    if not required and not has_auth_declaration(manifest):
        return state

    if required:
        bins = bin_status_map(manifest)
        state.installed_bins = [b for b in required if (bins.get(b) or {}).get("installed")]
        state.missing_bins = [b for b in required if b not in state.installed_bins]
        if state.missing_bins:
            state.ready = False
            state.stage = "install"
            state.message = (
                f"{state.display_name or plugin} CLI unavailable: {', '.join(state.missing_bins)}"
            )
            return state

    if has_auth_declaration(manifest):
        state.auth_declared = True
        status = auth_status(manifest, refresh=refresh)
        state.auth_status = status
        authenticated = status.get("authenticated")
        configured = bool(status.get("configured"))
        if authenticated is None:
            authenticated = configured
        state.authenticated = bool(authenticated)
        if not state.authenticated:
            state.ready = False
            state.stage = "login"
            detail = str(status.get("error") or "").strip()
            state.message = f"{state.display_name or plugin} login required" + (
                f": {detail}" if detail else ""
            )
            return state

    state.ready = True
    state.stage = ""
    state.message = ""
    return state


def _shared_registry(registry: Any | None = None) -> Any | None:
    if registry is not None:
        return registry
    try:
        from encre.plugins.registry import get_shared_plugin_registry

        return get_shared_plugin_registry()
    except Exception as exc:  # noqa: BLE001 - registry optional in unit tests
        logger.debug("shared registry unavailable: %s", exc)
        return None


def manifest_for_plugin(plugin_name: str, registry: Any | None = None) -> Any | None:
    """Look up one registered plugin manifest (ensuring discovery has run)."""
    name = str(plugin_name or "").strip()
    if not name:
        return None
    reg = _shared_registry(registry)
    if reg is None:
        return None
    getter = getattr(reg, "get_manifest", None)
    if callable(getter):
        manifest = getter(name)
        if manifest is not None:
            return manifest
    for manifest in reg.list_all():
        if str(getattr(manifest, "name", "") or "") == name:
            return manifest
    if registry is None:
        discover = getattr(reg, "discover_all", None)
        if callable(discover):
            discover(wait=False)
            if callable(getter):
                manifest = getter(name)
                if manifest is not None:
                    return manifest
            for manifest in reg.list_all():
                if str(getattr(manifest, "name", "") or "") == name:
                    return manifest
    return None


def manifest_for_skill(skill_name: str, registry: Any | None = None) -> Any | None:
    """Resolve the installed plugin package that provides *skill_name*."""
    wanted = str(skill_name or "").strip().lower().replace("_", "-")
    if not wanted:
        return None
    reg = _shared_registry(registry)
    if reg is None:
        return None
    for manifest in reg.list_all():
        provided = [
            str(s).strip().lower().replace("_", "-")
            for s in (getattr(manifest, "provides_skills", None) or [])
        ]
        if wanted in provided:
            return manifest
    return None


async def notify_auth_required(manifest: Any, state: CliReadiness) -> bool:
    """Ask connected frontend clients to open the plugin login surface."""
    try:
        registry = _shared_registry()
        host = getattr(registry, "host", None)
        if host is None or not getattr(host, "can_broadcast", False):
            return False
        payload = state.public_payload()
        payload["name"] = state.plugin
        await host.broadcast("plugin_auth_required", payload)
        return True
    except Exception as exc:  # noqa: BLE001 - UI notification is best effort
        logger.debug("plugin_auth_required broadcast failed for %s: %s", state.plugin, exc)
        return False


async def ensure_cli_ready(
    manifest: Any,
    *,
    install: bool = True,
    wait_for_login: bool = True,
    login_timeout: float = 180.0,
    poll_interval: float = 1.0,
) -> CliReadiness:
    """Make *manifest* ready for model use, provisioning and prompting as needed.

    Missing executables are installed through :func:`ensure_plugin_requirements`
    (the same declarative bootstrap used on plugin activation), then the
    executable probes are refreshed.  Missing login broadcasts
    ``plugin_auth_required`` to the desktop client so the shared plugin login
    card opens automatically; this coroutine polls the declared auth status
    until the user completes login or *login_timeout* elapses, letting the
    interrupted tool call continue immediately once ready.
    """
    if not manifest:
        return CliReadiness(plugin="", display_name="", ready=True)

    state = await asyncio.to_thread(read_cli_readiness, manifest, refresh=False)
    if state.ready or not is_cli_plugin(manifest):
        return state

    if state.missing_bins:
        if not install:
            return state
        report = None
        install_error = ""
        try:
            report = await asyncio.to_thread(ensure_plugin_requirements, manifest)
        except Exception as exc:  # noqa: BLE001 - surface install failure to agent
            install_error = str(exc)
        clear_bin_status_cache()
        state = await asyncio.to_thread(read_cli_readiness, manifest, refresh=True)
        if report is not None:
            state.install_errors = list(report.errors)
        elif install_error:
            state.install_errors = [install_error]
        if state.missing_bins:
            detail = "; ".join(state.install_errors) or "not auto-installable"
            state.message = (
                f"{state.display_name or state.plugin} CLI unavailable: "
                f"{', '.join(state.missing_bins)}; automatic install failed: {detail}"
            )
            return state
        if state.ready:
            return state

    if state.stage == "login":
        await notify_auth_required(manifest, state)
        if not wait_for_login:
            return state
        deadline = time.monotonic() + max(0.0, float(login_timeout))
        while time.monotonic() < deadline:
            await asyncio.sleep(max(0.05, float(poll_interval)))
            state = await asyncio.to_thread(read_cli_readiness, manifest, refresh=True)
            if state.ready or state.missing_bins:
                return state
        state.message = (
            f"{state.display_name or state.plugin} login not completed; "
            "the configuration dialog was opened — ask the user to sign in and retry."
        )
    return state


async def ensure_cli_ready_for_plugin(plugin_name: str, **kwargs: Any) -> CliReadiness | None:
    """Gate one registered plugin's CLI before a model tool touches it."""
    manifest = manifest_for_plugin(plugin_name)
    if manifest is None or not is_cli_plugin(manifest):
        return None
    return await ensure_cli_ready(manifest, **kwargs)


async def ensure_cli_ready_for_skill(skill_name: str, **kwargs: Any) -> CliReadiness | None:
    """Gate the CLI backing a skill (no-op for pure non-CLI skills)."""
    manifest = manifest_for_skill(skill_name)
    if manifest is None or not is_cli_plugin(manifest):
        return None
    return await ensure_cli_ready(manifest, **kwargs)
