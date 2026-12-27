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

"""Module: ea_tool_agent.workflow.progress

Live-transcript tracking shared by the workflow (DAG) and team (swarm)
executors.

Each orchestrated node gets its own transcript slot keyed by node id; every
update re-emits the merged snapshot with task dividers so the frontend renders
one card per node -- the same UX as the parallel ``tasks`` path of the
``agent`` tool.
"""

from __future__ import annotations

import contextlib
from typing import Any

from encre.pluginapi.orchestration import create_sub_agent_task_divider

# Task-divider status vocabulary consumed by the desktop sub-agent renderer:
# queued / running / done / error. Flow-node lifecycle states map onto it here.
_DIVIDER_STATUS = {
    "pending": "queued",
    "queued": "queued",
    "running": "running",
    "started": "running",
    "completed": "done",
    "failed": "error",
    "skipped": "error",
    "error": "error",
}


def divider_status(status: Any) -> str:
    """Map a flow-node status onto the renderer's divider vocabulary."""
    return _DIVIDER_STATUS.get(str(status or "").strip().lower(), "running")


def consensus_to_dict(cr: Any) -> dict[str, Any]:
    """Best-effort serialisation of a ``ConsensusResult`` for the frontend.

    ``ConsensusResult`` may be a dataclass, a dict, or a custom object. Try
    ``to_dict()`` first, then fall back to the ``outcome`` and ``vote_counts``
    attributes. A malformed consensus object yields an empty dict so it can
    never crash frontend rendering.
    """
    try:
        if hasattr(cr, "to_dict"):
            return cr.to_dict()
        return {
            "outcome": getattr(cr, "outcome", ""),
            "vote_counts": getattr(cr, "vote_counts", {}),
        }
    except Exception:
        return {}


class WorkflowProgress:
    """Track per-node transcripts and stream merged snapshots to the frontend.

    ``node_meta`` keeps per-node metadata (task name, role label, status) in
    start order; ``node_index`` assigns each node a stable 0-based divider
    ordinal. Both are exposed for status summaries.
    """

    def __init__(self, progress_callback: Any) -> None:
        self._progress_callback = progress_callback
        self.node_meta: dict[str, dict[str, str]] = {}
        self._node_index: dict[str, int] = {}
        self._latest: dict[str, list[dict[str, Any]]] = {}

    async def emit(self, payload: list[dict[str, Any]]) -> None:
        """Emit a progress payload; a disconnect or callback error never crashes the run."""
        if self._progress_callback is not None:
            with contextlib.suppress(Exception):
                await self._progress_callback(payload)

    def set_status(self, task_id: str, status: str) -> None:
        """Record a node's latest lifecycle status for divider rendering."""
        meta = self.node_meta.get(task_id)
        if meta is not None:
            meta["status"] = status

    def merged_messages(self) -> list[dict[str, Any]]:
        """Flatten every node's transcript with dividers, in start order."""
        combined: list[dict[str, Any]] = []
        for tid, meta in self.node_meta.items():
            combined.append(
                create_sub_agent_task_divider(
                    self._node_index.get(tid, 0),
                    meta.get("task_name", tid),
                    divider_status(meta.get("status", "running")),
                )
            )
            combined.extend(self._latest.get(tid, []))
        return combined

    def node_callback_factory(self, node: Any) -> Any:
        """Return the per-node live callback consumed by both orchestration modes.

        The callback carries the node's role label on ``node_role`` so the
        team-mode delegate runner can stamp the same peer identity every other
        sub-agent gets (it receives only the callback).
        """
        role_label = (str(getattr(node, "assigned_role", "") or node.name or "").strip() or "workflow")[:40]
        self.node_meta[node.id] = {
            "task_name": node.name,
            "role": role_label,
            "status": "running",
        }
        self._node_index.setdefault(node.id, len(self._node_index))

        async def _cb(messages: list[dict[str, Any]]) -> None:
            self._latest[node.id] = list(messages or [])
            await self.emit(self.merged_messages())

        _cb.node_role = role_label  # type: ignore[attr-defined]
        return _cb
