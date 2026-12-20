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

"""Tool runtime facade for plugins.

Single re-export surface over :mod:`encre.tools.runtime`.  Plugin tool
modules must import loop/session/scheduler/browser state through this
facade instead of the internal runtime module directly.
"""

from __future__ import annotations

from encre.tools.runtime import (
    BROWSER_DEFAULT_KEY,
    MAX_SUB_AGENT_DEPTH,
    _current_workspace,
    _get_progress_emitter,
    _get_workspace,
    _resolve_loop,
    browser_cdp_ws_urls,
    browser_sessions,
    clear_bash_abort_event,
    clear_cdp_url,
    configure_browser_engine_requester,
    get_bash_abort_event,
    get_browser_search_engine_url,
    get_browser_session,
    get_browser_session_id,
    get_cdp_url,
    get_current_tool_call_id,
    get_engine_requester,
    get_loop_cancel_event,
    get_lsp_manager,
    get_progress_emitter,
    get_scheduler,
    get_search_manager,
    get_session_id,
    pop_pending_tool_images,
    reset_active_loop,
    reset_current_tool_call_id,
    reset_progress_emitter,
    reset_workspace,
    resolve_loop,
    set_active_loop,
    set_bash_abort_event,
    set_browser_session_id,
    set_cdp_url,
    set_current_tool_call_id,
    set_engine_requester,
    set_lsp_manager,
    set_parent_loop,
    set_pending_tool_images,
    set_progress_emitter,
    set_scheduler,
    set_search_engine_url,
    set_search_manager,
    set_workspace,
)

__all__ = [
    "BROWSER_DEFAULT_KEY",
    "MAX_SUB_AGENT_DEPTH",
    "_current_workspace",
    "_get_progress_emitter",
    "_get_workspace",
    "_resolve_loop",
    "browser_cdp_ws_urls",
    "browser_sessions",
    "clear_bash_abort_event",
    "clear_cdp_url",
    "configure_browser_engine_requester",
    "get_bash_abort_event",
    "get_browser_search_engine_url",
    "get_browser_session",
    "get_browser_session_id",
    "get_cdp_url",
    "get_current_tool_call_id",
    "get_engine_requester",
    "get_loop_cancel_event",
    "get_lsp_manager",
    "get_progress_emitter",
    "get_scheduler",
    "get_search_manager",
    "get_session_id",
    "pop_pending_tool_images",
    "reset_active_loop",
    "reset_current_tool_call_id",
    "reset_progress_emitter",
    "reset_workspace",
    "resolve_loop",
    "set_active_loop",
    "set_bash_abort_event",
    "set_browser_session_id",
    "set_cdp_url",
    "set_current_tool_call_id",
    "set_engine_requester",
    "set_lsp_manager",
    "set_parent_loop",
    "set_pending_tool_images",
    "set_progress_emitter",
    "set_scheduler",
    "set_search_engine_url",
    "set_search_manager",
    "set_workspace",
]
