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

__doc__ = """Package: ea_tool_web_fetch.

Public entry point for the ``ea-tool-web-fetch`` plugin. The package init
re-exports the ``web_fetch_tool`` object so the harness can register the tool
without importing sub-modules directly. :data:`__all__`` also advertises the
``create_plugin`` factory so the name stays part of the documented, stable API
of this package even though it is imported lazily by the plugin loader.
Importing the package is intentionally cheap: it only pulls in the tool
definition, never any network dependency.
"""


from ea_tool_web_fetch.tool import web_fetch_tool

__all__ = ["create_plugin", "web_fetch_tool"]
