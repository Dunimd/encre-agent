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

__doc__ = """Module: ea_tool_agent.constants

Budgets and caps shared by the ``agent`` tool's delegation and orchestration
paths. Keeping them in one module lets the single-task, parallel, workflow and
team paths agree on the same limits.
"""


# Max sub-agent tasks that may run concurrently inside a SINGLE ``agent`` tool
# call -- applies to a ``tasks`` batch and to ``mode="workflow"`` DAG nodes.
# The frontend can only tile up to 4 parallel regions cleanly, so we cap the
# backend to match: extra tasks/nodes queue and start as slots free up. This
# limit is per tool call -- independent ``agent`` calls each get their own
# budget and never contend.
MAX_PARALLEL_SUB_AGENTS = 4

# Per-node turn budget for orchestrated workflow/team runs: caps how much of
# the overall budget any single node can consume.
NODE_MAX_TURNS = 30

# Overall wall-clock budget for workflow mode when the caller omits one; sized
# for a typical multi-step pipeline with 3-5 nodes.
DEFAULT_LIGHT_TIMEOUT_SECONDS = 1800.0

# Overall wall-clock budget for team mode when the caller omits one; doubled
# because team leader coordination and member runs add rounds.
DEFAULT_TEAM_TIMEOUT_SECONDS = 3600.0
