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

__doc__ = """Package: ea_tool_generate_image.

Public entry point for the ``ea-tool-generate-image`` plugin. The package init
re-exports the image tool objects and the ``create_plugin`` factory so the
harness can register the tools without importing sub-modules directly. The
names are exposed through :data:`__all__` to remain the documented, stable API
of this package. Importing the package is intentionally cheap: it only pulls in
the tool definitions, never any provider dependency.
"""


from ea_tool_generate_image.tool import edit_image_tool, generate_image_tool, image_variation_tool
from ea_tool_generate_image.plugin import create_plugin

__all__ = [edit_image_tool, generate_image_tool, image_variation_tool, 'create_plugin']
