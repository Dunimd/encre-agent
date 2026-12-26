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

import sys as _sys

from encre.pluginapi._resolver import SUBFACADE_NAMES as _SUBFACADE_NAMES
from encre.pluginapi._resolver import FacadeModule as _FacadeModule
from encre.pluginapi._resolver import resolve_export as _resolve_export

_EXPORTS: dict = {
    "SEAMS": "encre.services",
    "ServiceRegistry": "encre.services",
    "ServiceRef": "encre.services",
    "EncrePlugin": "encre.plugins.types",
    "SkillPlugin": "encre.skills.plugin",
    "PluginManifest": "encre.plugins.types",
    "PluginSource": "encre.plugins.types",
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


def __getattr__(name: str):
    import importlib

    if isinstance(name, str) and name in _SUBFACADE_NAMES:
        return importlib.import_module(f"encre.pluginapi.{name}")
    return _resolve_export(__name__, name, _EXPORTS)


def __dir__() -> list[str]:
    return sorted(set(__all__) | set(_SUBFACADE_NAMES))


# Pre-load lightweight facade submodules while this package still has standard
# module attribute access so importlib binds them in ``sys.modules`` (and sets
# their attributes here).  Afterwards all submodule imports hit the
# ``sys.modules`` fast path and never need ``__path__``/``__spec__`` access on
# the hardened package.  Facade modules only register lazy ``_EXPORTS`` tables
# and do not import backing ``encre_agent``/capability modules at import time.
import importlib as _importlib

for _sub in (*_SUBFACADE_NAMES, "_describe"):
    _importlib.import_module(f"{__name__}.{_sub}")
del _importlib, _sub

_sys.modules[__name__].__class__ = _FacadeModule
