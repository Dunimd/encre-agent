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

__doc__ = """Plugin manifest and factory for the ``ea-tool-submit-review`` tool.

The plugin contributes only the model-facing ``submit_review`` tool definition.
The review card UI, persisted review records, spec write gate, wake-up flow
and goal/spec mode management live in the Encre Agent harness, so removing or
reinstalling this plugin never moves or duplicates that system.
"""


from ea_tool_submit_review.tool import submit_review_tool
from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    """Return a fresh ``EncrePlugin`` exposing the ``submit_review`` tool."""
    return _SubmitReviewPlugin()


class _SubmitReviewPlugin(EncrePlugin):
    """Installable container for the ``submit_review`` tool definition."""

    manifest = PluginManifest(
        name="ea-tool-submit-review",
        display_name="Submit Review",
        icon="clipboard-check",
        version="0.5.1",
        description="Submit artifact files for user review in any mode; the review card and spec gate live in the harness.",
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=["system-default", "workflow"],
        provides_tools=["submit_review"],
        provides_skills=["tool-submit-review"],
        activation_events=[],
        permissions=["tools:register", "skills:register"],
    )

    def get_tools(self) -> list:
        return [submit_review_tool]


__all__ = ["create_plugin"]
