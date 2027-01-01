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

__doc__ = """Frozen, explicit public SDK facade for Encre plugins.

Only names in ``__all__`` (and the public facade submodule names in
``_SUBFACADE_NAMES``) are reachable from ``encre.pluginapi``.  There is no
cross-facade probing: ``getattr(pluginapi, name)`` resolves strictly inside the
explicit ``_EXPORTS`` map or loads a named facade submodule.  Private names,
``__builtins__``/``__dict__`` and module objects are never returned.

Optional host bridges: a small number of entries (such as
``load_gateway_config`` and several ``system``/``gateway``/``runtime`` bridge
symbols) resolve through source groups registered by the host layer on the
base contract (``encre.contracts.host_extensions``). The SDK defines only the
facade contract and contains no product module paths; a harness-only session
raises ``AttributeError`` for unregistered optional symbols.
"""

from encre.pluginapi._resolver import SUBFACADE_NAMES as _SUBFACADE_NAMES
from encre.pluginapi._resolver import install_facade

_EXPORTS: dict = {
    "SEAMS": "encre.services",
    "ServiceRegistry": "encre.services",
    "ServiceRef": "encre.services",
    "EncrePlugin": "encre.plugins.types",
    "SkillPlugin": "encre.skills.plugin",
    "PluginManifest": "encre.plugins.types",
    "PluginSource": "encre.plugins.types",
    "PluginKind": "encre.plugins.types",
    "PluginState": "encre.plugins.types",
    "resolve_cli_grants": "encre.plugins.cli_grants",
    "CliReadiness": "encre.plugins.cli_readiness",
    "ensure_cli_ready_for_plugin": "encre.plugins.cli_readiness",
    "ensure_cli_ready_for_skill": "encre.plugins.cli_readiness",
    "ConnectorKind": "encre.plugins.types",
    "connector_entry": "encre.plugins.types",
    "PluginContext": "encre.plugins.context",
    "build_context": "encre.plugins.context",
    "PluginTransport": "encre.plugins.transport",
    "LocalTransport": "encre.plugins.transport",
    "ProcessTransport": "encre.plugins.transport",
    "RemoteTransport": "encre.plugins.transport",
    "RemoteToolProxy": "encre.plugins.transport",
    "ToolMetadata": "encre.plugins.transport",
    "create_transport": "encre.plugins.transport",
    "WatchObservation": "encre.watch",
    "WatchProvider": "encre.watch",
    "GatewayAdapterSpec": "encre.contracts.gateway",
    "Platform": "encre.contracts.gateway",
    "PlatformConfig": "encre.contracts.gateway",
    "load_gateway_config": ("@registered", "gateway"),
    "call_host_hook": "encre.contracts.host_hooks",
    "build_tool": "encre.tools.base",
    "dumps": "encre.tools.base",
    "EncreTool": "encre.tools.base",
    "ui_dict": "encre.tools.tool_ui",
    "describe": ("encre.pluginapi._describe", "describe"),
    "manifest": ("encre.pluginapi._describe", "manifest"),
    "seams": ("encre.pluginapi._describe", "seams"),
    "surfaces": ("encre.pluginapi._describe", "surfaces"),
    "symbol": ("encre.pluginapi._describe", "symbol"),
    "template": ("encre.pluginapi._describe", "template"),
    "ui_contract": ("encre.pluginapi._describe", "ui_contract"),
}

__all__ = sorted(_EXPORTS)


# Pre-load lightweight facade submodules while this package still has standard
# module attribute access so importlib binds them in ``sys.modules``.  Each
# facade module registers its explicit lazy ``_EXPORTS`` table (string module
# names only; no backing capability/product module is imported here).
import importlib as _importlib

for _sub in (*_SUBFACADE_NAMES, "_describe", "_host_bridge"):
    _importlib.import_module(f"{__name__}.{_sub}")
del _importlib, _sub

# Install the hardened facade (wraps local exports via the native target
# registry, replaces ``__getattr__``/``__dir__`` with leak-free wrappers,
# switches the module class to ``FacadeModule`` and scrubs implementation
# globals from the module namespace).
install_facade(globals(), _EXPORTS, __all__, subfacies=_SUBFACADE_NAMES)
