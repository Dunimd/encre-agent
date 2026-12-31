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

"""Characterization tests for DAG planner workflow-pattern detection.

Locks the CURRENT behavior of `_detect_pattern` in `dag/planner.py` --
keyword mapping from a goal string to a known workflow pattern key.
"""


from encre.dag.planner import _detect_pattern


def test_build_pattern():
    assert _detect_pattern("build a web app") == "build"


def test_debug_pattern():
    assert _detect_pattern("fix this bug") == "debug"


def test_research_pattern():
    assert _detect_pattern("research the topic") == "research"


def test_refactor_pattern():
    assert _detect_pattern("refactor the module") == "refactor"


def test_no_pattern_returns_none():
    assert _detect_pattern("hello there friend") is None


def test_pattern_case_insensitive():
    assert _detect_pattern("BUILD it now") == "build"
