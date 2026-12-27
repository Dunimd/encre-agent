"""Frozen, explicit public SDK facade for Encre plugins.

Only names in ``__all__`` (and the public facade submodule names in
``_SUBFACADE_NAMES``) are reachable from ``encre.pluginapi``.  There is no
cross-facade probing: ``getattr(pluginapi, name)`` resolves strictly inside the
explicit ``_EXPORTS`` map or loads a named facade submodule.  Private names,
``__builtins__``/``__dict__`` and module objects are never returned.

Optional product bridges: a small number of entries (such as
``load_gateway_config`` and several ``system``/``gateway``/``runtime`` bridge
symbols) point at ``encre_agent.*`` product-layer modules.  They are resolved
lazily and raise a clear ``ImportError`` naming the missing product package
when only ``harness`` is installed.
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
    "GatewayAdapterSpec": "encre.contracts.gateway",
    "Platform": "encre.contracts.gateway",
    "PlatformConfig": "encre.contracts.gateway",
    "load_gateway_config": "encre_agent.gateway.config",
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

for _sub in (*_SUBFACADE_NAMES, "_describe"):
    _importlib.import_module(f"{__name__}.{_sub}")
del _importlib, _sub

# Install the hardened facade (wraps local exports via the native target
# registry, replaces ``__getattr__``/``__dir__`` with leak-free wrappers,
# switches the module class to ``FacadeModule`` and scrubs implementation
# globals from the module namespace).
install_facade(globals(), _EXPORTS, __all__, subfacies=_SUBFACADE_NAMES)
