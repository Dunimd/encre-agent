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

"""Tool UI metadata facade for plugins.

Re-exports :func:`ui_dict`, the :class:`ToolUi` model and the card /
body / result-kind constants so plugins declare tool presentation
through the SDK instead of ``encre.tools.tool_ui`` directly.
"""

from __future__ import annotations

from encre.tools.tool_ui import (
    BODY_DIFF,
    BODY_PRE,
    BODY_TERMINAL,
    BODY_WEB_FETCHED,
    BODY_WEB_RESULTS,
    CARD_AGENT,
    CARD_FILE,
    CARD_HIDDEN,
    CARD_INFO,
    CARD_ITEM,
    CARD_PLUGIN_ERROR,
    CARD_QUESTION,
    CARD_STRIP,
    RESULT_DISCOVER,
    RESULT_FILE,
    RESULT_FILE_COUNT,
    RESULT_JSON,
    RESULT_MATCH_COUNT,
    RESULT_PATH,
    RESULT_TEXT,
    RESULT_URL,
    TERMINAL_LABELS,
    ToolUi,
    ui_dict,
)

__all__ = [
    "BODY_DIFF",
    "BODY_PRE",
    "BODY_TERMINAL",
    "BODY_WEB_FETCHED",
    "BODY_WEB_RESULTS",
    "CARD_AGENT",
    "CARD_FILE",
    "CARD_HIDDEN",
    "CARD_INFO",
    "CARD_ITEM",
    "CARD_PLUGIN_ERROR",
    "CARD_QUESTION",
    "CARD_STRIP",
    "RESULT_DISCOVER",
    "RESULT_FILE",
    "RESULT_FILE_COUNT",
    "RESULT_JSON",
    "RESULT_MATCH_COUNT",
    "RESULT_PATH",
    "RESULT_TEXT",
    "RESULT_URL",
    "TERMINAL_LABELS",
    "ToolUi",
    "ui_dict",
]
