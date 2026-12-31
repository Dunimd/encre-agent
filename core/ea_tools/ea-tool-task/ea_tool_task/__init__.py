#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Package: ea_tool_task.

Lazy re-export of the ``ea-tool-task`` plugin package.

This module re-exports :data:`task_tool` (the callable tool object)
and :func:`create_plugin` (the plugin factory) so callers can write
either::

    from ea_tool_task import task_tool
    from ea_tool_task import create_plugin

or the more explicit::

    from ea_tool_task.tool import task_tool
    from ea_tool_task.plugin import create_plugin

without paying for the ``encre.plugins.types`` import until the plugin
loader actually needs it.
"""


from ea_tool_task.plugin import create_plugin
from ea_tool_task.tool import task_tool

__all__ = [task_tool, 'create_plugin']
