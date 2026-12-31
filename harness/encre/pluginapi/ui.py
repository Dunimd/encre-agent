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

__doc__ = """Tool UI description SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'BODIES': 'encre.tools.tool_ui',
    'BODY_DIFF': 'encre.tools.tool_ui',
    'BODY_PRE': 'encre.tools.tool_ui',
    'BODY_TERMINAL': 'encre.tools.tool_ui',
    'BODY_WEB_FETCHED': 'encre.tools.tool_ui',
    'BODY_WEB_RESULTS': 'encre.tools.tool_ui',
    'BUILTIN_TOOL_UI': 'encre.tools.tool_ui',
    'CARDS': 'encre.tools.tool_ui',
    'CARD_AGENT': 'encre.tools.tool_ui',
    'CARD_FILE': 'encre.tools.tool_ui',
    'CARD_HIDDEN': 'encre.tools.tool_ui',
    'CARD_INFO': 'encre.tools.tool_ui',
    'CARD_PEER': 'encre.tools.tool_ui',
    'CARD_ITEM': 'encre.tools.tool_ui',
    'CARD_PLUGIN_ERROR': 'encre.tools.tool_ui',
    'CARD_QUESTION': 'encre.tools.tool_ui',
    'CARD_STRIP': 'encre.tools.tool_ui',
    'RESULT_DISCOVER': 'encre.tools.tool_ui',
    'RESULT_FILE': 'encre.tools.tool_ui',
    'RESULT_FILE_COUNT': 'encre.tools.tool_ui',
    'RESULT_JSON': 'encre.tools.tool_ui',
    'RESULT_MATCH_COUNT': 'encre.tools.tool_ui',
    'RESULT_PATH': 'encre.tools.tool_ui',
    'RESULT_TEXT': 'encre.tools.tool_ui',
    'RESULT_URL': 'encre.tools.tool_ui',
    'TERMINAL_LABELS': 'encre.tools.tool_ui',
    'ToolUi': 'encre.tools.tool_ui',
    'all_ui_entries': 'encre.tools.tool_ui',
    'get_builtin_ui': 'encre.tools.tool_ui',
    'resolve_label': 'encre.tools.tool_ui',
    'title_case_tool_name': 'encre.tools.tool_ui',
    'ui_dict': 'encre.tools.tool_ui',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)
