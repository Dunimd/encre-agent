"""Plugin management and packaging SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    "InstallResult": "encre.plugins.packaging",
    "KIND_CONTRIBUTES_KEY": "encre.plugins.packaging",
    "PackageSpec": "encre.plugins.packaging",
    "agent_spec": "encre.plugins.packaging",
    "connector_spec": "encre.plugins.packaging",
    "get_shared_plugin_registry": "encre.pluginapi.plugin_manage",
    "install_package": "encre.plugins.packaging",
    "install_uploaded_package": "encre.plugins.packaging",
    "package_name": "encre.plugins.packaging",
    "plugins_root": "encre.plugins.packaging",
    "skill_spec": "encre.plugins.packaging",
    "uninstall_package": "encre.plugins.packaging",
    "write_package": "encre.plugins.packaging",
}
__all__ = sorted(_EXPORTS)


def get_shared_plugin_registry() -> object:
    """Return the shared process-wide plugin registry."""
    from encre.plugins.registry import get_shared_plugin_registry as _get

    return _get()


install_facade(globals(), _EXPORTS, __all__)
