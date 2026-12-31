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

__doc__ = """Static built-in skill definitions.

This package holds the ``SKILL.md`` files that ship with the project.
Unlike the programmatically-registered skills in :mod:`encre.skills.bundled`,
every entry here is a plain markdown file loaded from disk at startup by
:meth:`EncreSkillRegistry.load_from_dir`.  The loader walks this directory
and subdirectories, looking for files named ``SKILL.md`` or, at the top
level, any ``*.md`` file that contains valid YAML frontmatter with a
``name`` field.
"""
