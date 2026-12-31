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

__doc__ = """Package: ea_tool_apply_patch.

Public entry point for the ``ea-tool-apply-patch`` plugin. The package init
re-exports the ``apply_patch_tool`` object and the ``create_plugin`` factory so
the harness can register the tool without importing sub-modules directly. Both
names are exposed through :data:`__all__` to remain the documented, stable API
of this package. Importing the package is intentionally cheap: it only pulls in
the tool definition, never any unrelated dependency.
"""


from ea_tool_apply_patch.tool import apply_patch_tool
from ea_tool_apply_patch.plugin import create_plugin

__all__ = ["apply_patch_tool", "create_plugin"]
