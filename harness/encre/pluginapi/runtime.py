"""Event-loop and workspace context SDK facade.

Host-global loop/workspace context writers (``set_active_loop``,
``reset_active_loop``, ``set_parent_loop``, ``set_workspace``, ``reset_workspace``)
are not exported to plugins: host code mutates those contexts directly via
``encre.tools.runtime`` and plugins read the current workspace through
``get_workspace``/``current_workspace``.

``ensure``/``ensure_and_bind``/``feature_missing``/``register_env_passthrough``
are optional product bridges to ``encre_agent.host_tools`` (connector dependency
install and env-passthrough registration); in a harness-only installation they
raise a clear ``ImportError`` naming the missing product package.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'BROWSER_DEFAULT_KEY': 'encre.tools.runtime',
    'MAX_SUB_AGENT_DEPTH': 'encre.tools.runtime',
    'browser_cdp_ws_urls': 'encre.tools.runtime',
    'browser_search_engine_url': 'encre.tools.runtime',
    'browser_session_id': 'encre.tools.runtime',
    'browser_sessions': 'encre.tools.runtime',
    'clear_bash_abort_event': 'encre.tools.runtime',
    'clear_cdp_url': 'encre.tools.runtime',
    'current_workspace': ('encre.pluginapi.runtime', 'current_workspace'),
    'configure_browser_engine_requester': 'encre.tools.runtime',
    'get_bash_abort_event': 'encre.tools.runtime',
    'get_browser_search_engine_url': 'encre.tools.runtime',
    'get_browser_session': 'encre.tools.runtime',
    'get_browser_session_id': 'encre.tools.runtime',
    'get_cdp_url': 'encre.tools.runtime',
    'get_current_tool_call_id': 'encre.tools.runtime',
    'get_engine_requester': 'encre.tools.runtime',
    'get_loop_cancel_event': 'encre.tools.runtime',
    'get_lsp_manager': 'encre.tools.runtime',
    'get_progress_emitter': 'encre.tools.base',
    'get_scheduler': 'encre.tools.runtime',
    'get_search_manager': 'encre.tools.runtime',
    'get_session_id': 'encre.tools.runtime',
    'get_workspace': ('encre.pluginapi.runtime', 'get_workspace'),
    'pop_pending_tool_images': 'encre.tools.runtime',
    'reset_current_tool_call_id': 'encre.tools.runtime',
    'reset_progress_emitter': 'encre.tools.runtime',
    'resolve_loop': 'encre.tools.runtime',
    'set_bash_abort_event': 'encre.tools.runtime',
    'set_browser_session_id': 'encre.tools.runtime',
    'set_cdp_url': 'encre.tools.runtime',
    'set_current_tool_call_id': 'encre.tools.runtime',
    'set_engine_requester': 'encre.tools.runtime',
    'set_lsp_manager': 'encre.tools.runtime',
    'set_pending_tool_images': 'encre.tools.runtime',
    'set_progress_emitter': 'encre.tools.runtime',
    'set_scheduler': 'encre.tools.runtime',
    'set_search_engine_url': 'encre.tools.runtime',
    'set_search_manager': 'encre.tools.runtime',
    'ensure': ('encre_agent.host_tools.lazy_deps', 'ensure'),
    'ensure_and_bind': ('encre_agent.host_tools.lazy_deps', 'ensure_and_bind'),
    'feature_missing': ('encre_agent.host_tools.lazy_deps', 'feature_missing'),
    'register_env_passthrough': ('encre_agent.host_tools.env_passthrough', 'register_env_passthrough'),
}
__all__ = sorted(_EXPORTS)


def get_workspace() -> str | None:
    """Return the current sandbox workspace path, if one is set."""
    import importlib

    return importlib.import_module("encre.tools.runtime")._get_workspace()


def current_workspace() -> str | None:
    """Return the current sandbox workspace path (read-only public accessor)."""
    return get_workspace()


install_facade(globals(), _EXPORTS, __all__)
