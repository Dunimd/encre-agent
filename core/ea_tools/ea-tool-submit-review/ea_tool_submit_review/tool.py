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

__doc__ = """``submit_review`` tool — present existing artifact files for user review.

Available in every mode at any time. The loop's prepare-tools phase intercepts
this control tool, emits the review card event, persists the review record and
blocks until ``resolve_review`` wakes it; the executor below is only reached
when the harness interception did not run.
"""

from typing import Any

from encre.pluginapi import ui_dict
from encre.pluginapi.tools import build_tool


async def _submit_review_execute(**kwargs: Any) -> str:  # noqa: ARG001
    return "Error: submit_review must be executed inside an agent turn."


submit_review_tool = build_tool(
    name="submit_review",
    description=(
        "Submit existing artifact files for user review at any time, in any "
        "mode. Pass their real paths in reading order and a short summary; the "
        "user sees a review card listing the files and blocks the turn until "
        "they approve or reject. In spec mode submit the five-file package "
        "(proposal.md, specs/requirements.md, specs/acceptance.md, design.md, "
        "tasks.md) under the spec directory: approval unlocks implementation "
        "writes and installs tasks.md's '## Checklist' items (mirrored in the "
        "todo tool) as the standing objective. In normal and goal modes use it "
        "whenever you want user sign-off on finished artifacts. On rejection: "
        "if feedback is given, revise the reviewed files yourself to address "
        "it and call submit_review again; if no feedback is given, ask the "
        "user what must change, then revise and resubmit. "
        "AVOID: pasting the reviewed file contents into the chat reply -- the "
        "card already shows the files."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "files": {
                "type": "array",
                "description": "Artifact files under review, in reading order (required).",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path (relative to the workspace or absolute). "
                                           "The review card titles the entry with this file's "
                                           "name, so no separate label is needed.",
                        },
                    },
                    "required": ["path"],
                },
            },
            "summary": {
                "type": "string",
                "description": "One-paragraph summary of what is being proposed.",
            },
        },
        "required": ["files"],
    },
    execute=_submit_review_execute,
    ui=ui_dict(icon="clipboard-check", label="Submit Review", result="text", hidden=True).as_dict(),
    intents=["general", "coding", "data"],
    category="workflow",
    triggers=["submit review", "review spec", "提交审查"],
    semantic_type="control",
    cost_level="low",
    retryability="guarded",
    safe_fallback="Write the artifact files first, then retry with their real paths.",
    is_destructive=False,
)


__all__ = ["submit_review_tool"]
