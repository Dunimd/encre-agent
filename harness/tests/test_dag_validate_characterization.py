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

"""Characterization tests for DAG validation.

Locks the CURRENT behavior of `DagExecutor._validate` (`dag/executor.py`) --
missing-dependency and cycle detection over a task tree.
"""

from encre.dag.executor import DagExecutor
from encre.dag.planner import TaskNode, TaskTree


def _node(nid: str, deps: list[str] | None = None) -> TaskNode:
    return TaskNode(id=nid, name=nid.upper(), description=f"task {nid}",
                    dependencies=deps or [])


def _tree(nodes: dict[str, TaskNode], entry: str, exit_: str) -> TaskTree:
    return TaskTree(goal="g", nodes=nodes, entry_nodes=[entry], exit_nodes=[exit_])


def test_valid_tree_returns_none():
    tree = _tree({"a": _node("a"), "b": _node("b", ["a"])}, "a", "b")
    assert DagExecutor._validate(None, tree) is None


def test_missing_dependency_reported():
    tree = _tree({"a": _node("a", ["ghost"])}, "a", "a")
    err = DagExecutor._validate(None, tree)
    assert err is not None
    assert "unknown node" in err


def test_cycle_detected():
    tree = _tree({"a": _node("a", ["b"]), "b": _node("b", ["a"])}, "a", "b")
    err = DagExecutor._validate(None, tree)
    assert err is not None
    assert "cycle" in err


def test_self_cycle_detected():
    tree = _tree({"a": _node("a", ["a"])}, "a", "a")
    err = DagExecutor._validate(None, tree)
    assert err is not None
    assert "cycle" in err


def test_diamond_dependency_valid():
    tree = _tree({
        "a": _node("a"),
        "b": _node("b", ["a"]),
        "c": _node("c", ["a"]),
        "d": _node("d", ["b", "c"]),
    }, "a", "d")
    assert DagExecutor._validate(None, tree) is None
