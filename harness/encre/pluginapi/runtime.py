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

__doc__ = """Event-loop and workspace context SDK facade.

Host-global loop/workspace context writers (``set_active_loop``,
``reset_active_loop``, ``set_parent_loop``, ``set_workspace``, ``reset_workspace``)
are not exported to plugins: host code mutates those contexts directly via
``encre.tools.runtime`` and plugins read the current workspace through
``get_workspace``/``current_workspace``.

``ensure``/``ensure_and_bind``/``feature_missing``/``register_env_passthrough``
are optional host-provided bridges resolved through the ``runtime`` source
group. The product layer registers its implementations with
``register_host_sources("runtime", ...)`` on ``encre.contracts.host_extensions``;
in a harness-only session these names
raise ``AttributeError`` until a host provides them.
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
    'get_network_policy': ('encre.pluginapi.runtime', 'get_network_policy'),
    'get_progress_emitter': 'encre.tools.base',
    'get_scheduler': 'encre.tools.runtime',
    'get_search_manager': 'encre.tools.runtime',
    'get_session_id': 'encre.tools.runtime',
    'get_workspace': ('encre.pluginapi.runtime', 'get_workspace'),
    'pop_pending_tool_images': 'encre.tools.runtime',
    'record_permission_decision': ('encre.pluginapi.runtime', 'record_permission_decision'),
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
    'ensure': ('@registered', 'runtime'),
    'ensure_and_bind': ('@registered', 'runtime'),
    'feature_missing': ('@registered', 'runtime'),
    'register_env_passthrough': ('@registered', 'runtime'),
}
__all__ = sorted(_EXPORTS)


def get_workspace() -> str | None:
    """Return the current sandbox workspace path, if one is set."""
    import importlib

    return importlib.import_module("encre.tools.runtime")._get_workspace()


def current_workspace() -> str | None:
    """Return the current sandbox workspace path (read-only public accessor)."""
    return get_workspace()


def get_network_policy() -> tuple[str, list[str]]:
    """Return the active shell network policy ``(mode, allowlist)``.

    Falls back to ``("allow", [])`` when no loop/config is bound.
    """
    import importlib

    loop = importlib.import_module("encre.tools.runtime").resolve_loop()
    config = getattr(loop, "config", None) if loop is not None else None
    getter = getattr(config, "get_network_policy", None)
    if not callable(getter):
        return "allow", []
    try:
        mode, allowlist = getter()
    except Exception:
        return "allow", []
    return str(mode), [str(item) for item in (allowlist or [])]


def record_permission_decision(
    tool_name: str,
    effect: str,
    source: str,
    matched_rule: str = "",
) -> None:
    """Record a permission decision through the active loop telemetry.

    Best-effort: a missing loop/telemetry or a recorder failure never raises.
    """
    import importlib

    loop = importlib.import_module("encre.tools.runtime").resolve_loop()
    telemetry = getattr(loop, "telemetry", None) if loop is not None else None
    if telemetry is None:
        return
    try:
        telemetry.record_permission_decision(
            tool_name=tool_name,
            effect=effect,
            source=source,
            matched_rule=matched_rule,
        )
    except Exception:
        return


install_facade(globals(), _EXPORTS, __all__)
