#!/usr/bin/env python3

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

"""Task graph data model shared by ``dag`` and ``swarm`` (no swarm dependency)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TaskNode:
    """A single node in a swarm ``TaskTree`` (one unit of planned work).

    Attributes:
        id: Unique node identifier within the tree.
        name: Short task title.
        description: Detailed instruction for the assigned agent.
        assigned_role: Role name (see ``encre.swarm.roles``) that should run it.
        dependencies: Ids of nodes that must complete first.
        priority: Scheduling priority among ready nodes (higher = sooner).
        status: Lifecycle state (``pending``/``ready``/``running``/
            ``completed``/``failed``/``skipped``).
        result / error: Captured output / failure detail after execution.
        metadata: Free-form caller bag.
    """
    id: str
    name: str
    description: str
    assigned_role: str = "general"
    dependencies: list[str] = field(default_factory=list)
    priority: int = 0
    status: str = "pending"  # pending | ready | running | completed | failed | skipped
    result: str = ""
    error: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskTree:
    goal: str
    nodes: dict[str, TaskNode]
    entry_nodes: list[str]
    exit_nodes: list[str]

    def get_ready_nodes(self) -> list[TaskNode]:
        ready: list[TaskNode] = []
        for node in self.nodes.values():
            if node.status != "pending":
                continue
            if all(
                self.nodes[dep].status == "completed"
                for dep in node.dependencies
                if dep in self.nodes
            ):
                ready.append(node)
        ready.sort(key=lambda n: (-n.priority, n.name))
        return ready

    def all_done(self) -> bool:
        return all(
            n.status in ("completed", "skipped")
            for n in self.nodes.values()
        )

    def has_failure(self) -> bool:
        return any(n.status == "failed" for n in self.nodes.values())
