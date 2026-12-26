"""Tool definition and policy SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'EncreTool': 'encre.tools.base',
    'PathGuardResult': 'encre.tools.path_guard',
    'build_tool': 'encre.tools.base',
    'dumps': 'encre.tools.base',
    'get_progress_emitter': 'encre.tools.base',
    'guard_tool_path': 'encre.tools.path_guard',
    'resolve_write_target': 'encre.tools.path_guard',
    'tool': 'encre.tools.base',
    'validate_path': 'encre.tools.path_guard',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)
