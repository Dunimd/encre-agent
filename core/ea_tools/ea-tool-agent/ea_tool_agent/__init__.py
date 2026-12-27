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

"""Package: ea_tool_agent

Public entry points for the ``ea-tool-agent`` plugin. This package re-exports
the plugin factory (``create_plugin``) and the ``agent`` tool object so the
harness can discover the plugin without having to import sub-modules directly.

Importing from this package is safe: it does not pull in heavy runtime state
beyond the ``build_tool`` invocation performed in :mod:`ea_tool_agent.tool`.
Consumers should treat both names as stable API.
"""

from __future__ import annotations

from ea_tool_agent.tool import agent_tool
from ea_tool_agent.plugin import create_plugin

__all__ = ["agent_tool", "create_plugin"]
