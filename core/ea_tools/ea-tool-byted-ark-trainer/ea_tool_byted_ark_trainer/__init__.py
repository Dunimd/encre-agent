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

from __future__ import annotations

"""
Public entry point of the ``ea-tool-byted-ark-trainer`` package.

The Encre Agent plugin loader discovers a plugin package by importing this
module and looking up the ``create_plugin`` factory, which it calls to build
the ``_SkillPlugin`` instance declared in `plugin`. Nothing else in this
package is meant to be consumed directly.

``__all__`` exposes only the factory so that the internal plugin class stays
private by convention.
"""

from ea_tool_byted_ark_trainer.plugin import create_plugin

__all__ = ["create_plugin"]