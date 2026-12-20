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

"""Tool construction facade for plugins.

Re-exports the tool factory, the base class, the serialization exit, the
progress emitter and the path guard so plugin tool modules depend on the
frozen SDK surface instead of importing ``encre.tools.*`` internals.
"""

from __future__ import annotations

from encre.tools.base import EncreTool, build_tool, dumps, get_progress_emitter
from encre.tools.path_guard import guard_tool_path

__all__ = [
    "EncreTool",
    "build_tool",
    "dumps",
    "get_progress_emitter",
    "guard_tool_path",
]
