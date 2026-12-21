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

"""Frozen public plugin API for third-party Encre plugins.

This package is the **stability contract** for the plugin ecosystem: an
external plugin imports only from ``encre.pluginapi``.  The seven built-in
plugins ship inside this harness and may use internal modules directly;
every other plugin goes through this surface.  The harness team may refactor
``encre.plugins.*`` internals freely; the names re-exported here follow
semantic versioning with a deprecation window of two minor releases.

Stability contract (v0.5+):
    - Names listed in ``__all__`` will not be removed or change signature
      incompatibly within a major version.
    - New names may be added in any minor release.
    - Breaking changes require a major version bump.

The authoritative implementations continue to live in
``encre.plugins.types`` and ``encre.plugins.context``; this module only
re-exports them so import paths stay stable across internal refactors.

Distributed plugin support (v0.5+):
    Plugins can declare ``transport = "process"`` or ``"remote"`` in
    their manifest to run in a subprocess sandbox or at a remote HTTP
    endpoint.  The transport types are re-exported here so third-party
    plugins and hosts can reference them without importing internals.

Extension surfaces (v0.5+):
    Plugins can provide four additional capability surfaces beyond the
    original nine (tools/backends/loop/events/permissions/commands/
    sub_agents/templates):

    - **context_providers** — inject messages into the agent context
      window before each turn (S6).  Declare ``"context:register"`` in
      manifest permissions.
    - **ui_providers** — inject UI components into the desktop renderer
      (S7).  Declare ``"ui:register"``.
    - **gateway_adapters** — register IM platform adapters like Telegram
      or WeChat (S8).  Declare ``"gateways:register"``.
    - **memory_stores** — register alternative memory storage backends
      (S9).  Declare ``"memory:register"``.

    Each surface has a corresponding ``get_*`` method on
    :class:`~encre.pluginapi.EncrePlugin` and a
    ``get_all_*`` method on the registry.

Facade submodules (v0.5+):
    Tool and connector plugins must route every other harness/gateway
    dependency through the facade submodules of this package instead of
    importing internal modules directly:

    - ``encre.pluginapi.runtime``       — tool runtime state (loop,
      scheduler, LSP manager, browser session state, engine requester)
    - ``encre.pluginapi.encoding``      — subprocess byte decoding
    - ``encre.pluginapi.ui``            — tool UI metadata (ui_dict)
    - ``encre.pluginapi.process``       — subprocess capability helpers
    - ``encre.pluginapi.orchestration`` — DAG / swarm / task / notebook /
      sub-agent orchestration internals
    - ``encre.pluginapi.web``           — search manager + SSRF guard
    - ``encre.pluginapi.media``         — multimodal backend mixin
    - ``encre.pluginapi.native_glob``   — native acceleration entry points
    - ``encre.pluginapi.system``        — config / loop / session /
      scheduler / contract / skills / LSP / logging / computer / storage
    - ``encre.pluginapi.device``        — device context providers
    - ``encre.pluginapi.gateway``       — gateway platform helpers for
      connector adapters
    - ``encre.pluginapi.tools``         — tool construction base
      (``build_tool`` / ``get_progress_emitter`` / ``EncreTool`` / ``dumps`` /
      ``guard_tool_path``)
    - ``encre.pluginapi.memory``        — memory graph access for
      memory-aware plugins
    - ``encre.pluginapi.plugin_manage`` — plugin registry access for
      management plugins

    The heavy submodules resolve attributes lazily, so importing
    ``encre.pluginapi`` stays cheap.
"""

from __future__ import annotations

import importlib

from encre.contracts.gateway import GatewayAdapterSpec, Platform, PlatformConfig
from encre.pluginapi._describe import describe, manifest, seams, surfaces, symbol, template
from encre.plugins.context import PluginContext, build_context
from encre.plugins.transport import (
    LocalTransport,
    PluginTransport,
    ProcessTransport,
    RemoteToolProxy,
    RemoteTransport,
    ToolMetadata,
    create_transport,
)
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource
from encre.services import SEAMS, ServiceRef, ServiceRegistry

__all__ = [
    "SEAMS",
    "EncrePlugin",
    "GatewayAdapterSpec",
    "LocalTransport",
    "Platform",
    "PlatformConfig",
    "PluginContext",
    "PluginManifest",
    "PluginSource",
    "PluginTransport",
    "ProcessTransport",
    "RemoteToolProxy",
    "RemoteTransport",
    "ServiceRef",
    "ServiceRegistry",
    "ToolMetadata",
    "build_context",
    "create_transport",
    "describe",
    "load_gateway_config",
    "manifest",
    "seams",
    "surfaces",
    "symbol",
    "template",
]

#: Facade submodules probed (in order) by the package-level ``__getattr__``
#: when a caller imports a name that is not part of the immediate re-exports.
_SUBFACADES: tuple[str, ...] = (
    "runtime",
    "encoding",
    "tools",
    "ui",
    "process",
    "fs",
    "system",
    "device",
    "web",
    "media",
    "memory",
    "native_glob",
    "orchestration",
    "git_policy",
    "plugin_manage",
    "gateway",
)


def __getattr__(name: str):
    # A facade submodule is itself addressable as an attribute
    # (``encre.pluginapi.native_glob``) so attribute access matches
    # ``from encre.pluginapi import native_glob`` and ``dir()``.
    if name in _SUBFACADES:
        return importlib.import_module(f"encre.pluginapi.{name}")
    for sub in _SUBFACADES:
        module = importlib.import_module(f"encre.pluginapi.{sub}")
        try:
            return getattr(module, name)
        except AttributeError:
            continue
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    names = set(__all__)
    names.update(_SUBFACADES)
    for sub in _SUBFACADES:
        module = importlib.import_module(f"encre.pluginapi.{sub}")
        names.update(getattr(module, "__dir__", lambda: [])())
    return sorted(names)
