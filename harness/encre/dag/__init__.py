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

__doc__ = """
DAG (Directed Acyclic Graph) workflow orchestration.

Provides :class:`DagExecutor` that takes a :class:`TaskTree` (from
``encre.dag.planner``) and executes its nodes in dependency order,
running independent tasks in parallel and handling failures with
configurable retry and skip policies.

Orchestration boundary (see ``encre.loop.runner``): the DAG engine schedules
nodes; it never runs an agent loop itself.  Each node's work is delegated to
the caller-supplied runner (the parent loop's ``delegate`` callable, which
is the parent loop's public delegation entry on the single ``EncreLoop``),
or to plain callables for non-agent nodes.
"""


from encre.dag.executor import DagExecutionResult, DagExecutor, NodeResult

__all__ = [
    "DagExecutionResult",
    "DagExecutor",
    "NodeResult",
]
