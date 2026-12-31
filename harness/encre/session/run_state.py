#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

from __future__ import annotations

__doc__ = """Serializable HITL RunState with cross-process persistence (SPEC G.1/G.2).

When a run suspends on a permission prompt, its full pending tool-call batch
(``{id, name, args, reason, policy_decision}``), already-completed tool results,
session transcript snapshot, active branch, mode and budget counters are
persisted atomically under ``<data_root>/run_states/<session>.json`` via the
``encre.capabilities.fs`` seam.  A fresh process can later load this state and
call ``resume_approval`` to settle each pending tool exactly once (or inject an
``is_error=True`` refusal result) and continue the agent loop.
"""


import copy
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import delete_stored, get_store, key_exists, read_text, write_text
from encre.storage.keys import storage_key

logger = get_logger(__name__)

__all__ = [
    "RUN_STATE_SCHEMA_VERSION",
    "RunState",
    "clear_run_state",
    "list_pending_run_states",
    "load_run_state",
    "run_state_path",
    "save_run_state",
]

RUN_STATE_SCHEMA_VERSION = 1


def _json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _safe_session_key(session_id: str) -> str:
    raw = str(session_id or "").strip()
    if not raw:
        raise ValueError("session_id must be non-empty to persist RunState")
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", raw)[:128]
    cleaned = cleaned.replace("..", "_").strip(".")
    if not cleaned:
        cleaned = uuid.uuid5(uuid.NAMESPACE_URL, raw).hex
    return cleaned


@dataclass
class RunState:
    """Self-contained snapshot of a suspended agent run."""

    run_id: str
    session_id: str
    active_branch_id: str = ""
    schema_version: int = RUN_STATE_SCHEMA_VERSION
    created_at: float = field(default_factory=time.time)
    status: str = "waiting_permission"
    pending_tool_calls: list[dict[str, Any]] = field(default_factory=list)
    completed_tool_results: list[dict[str, Any]] = field(default_factory=list)
    messages_snapshot: list[dict[str, Any]] = field(default_factory=list)
    mode: str = ""
    budget_state: dict[str, Any] = field(default_factory=dict)
    permission_mode: str = ""
    workspace: str = ""

    def to_dict(self) -> dict[str, Any]:
        return _json_safe(
            {
                "schema_version": self.schema_version,
                "run_id": self.run_id,
                "session_id": self.session_id,
                "active_branch_id": self.active_branch_id,
                "created_at": self.created_at,
                "status": self.status,
                "pending_tool_calls": self.pending_tool_calls,
                "completed_tool_results": self.completed_tool_results,
                "messages_snapshot": self.messages_snapshot,
                "mode": self.mode,
                "budget_state": self.budget_state,
                "permission_mode": self.permission_mode,
                "workspace": self.workspace,
            }
        )

    def to_json(self, *, indent: int | None = None) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, sort_keys=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunState:
        if not isinstance(data, dict):
            raise ValueError(f"RunState payload must be a dict, got {type(data).__name__}")
        version = data.get("schema_version")
        if not isinstance(version, int) or isinstance(version, bool):
            raise ValueError(f"RunState schema_version must be an integer, got {version!r}")
        if version != RUN_STATE_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported RunState schema_version {version}; expected {RUN_STATE_SCHEMA_VERSION}"
            )
        run_id = data.get("run_id")
        session_id = data.get("session_id")
        if not isinstance(run_id, str) or not run_id:
            raise ValueError("RunState.run_id must be a non-empty string")
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("RunState.session_id must be a non-empty string")
        pending = data.get("pending_tool_calls") or []
        completed = data.get("completed_tool_results") or []
        snapshot = data.get("messages_snapshot") or []
        if not isinstance(pending, list) or not isinstance(completed, list) or not isinstance(snapshot, list):
            raise ValueError("RunState tool-call and message fields must be lists")
        return cls(
            run_id=run_id,
            session_id=session_id,
            active_branch_id=str(data.get("active_branch_id") or ""),
            schema_version=version,
            created_at=float(data.get("created_at") or time.time()),
            status=str(data.get("status") or "waiting_permission"),
            pending_tool_calls=copy.deepcopy(pending),
            completed_tool_results=copy.deepcopy(completed),
            messages_snapshot=copy.deepcopy(snapshot),
            mode=str(data.get("mode") or ""),
            budget_state=copy.deepcopy(data.get("budget_state") or {}),
            permission_mode=str(data.get("permission_mode") or ""),
            workspace=str(data.get("workspace") or ""),
        )

    @classmethod
    def from_json(cls, text: str) -> RunState:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid RunState JSON: {exc}") from exc
        return cls.from_dict(data)


def run_state_path(
    session_id: str,
    *,
    base_dir: str | os.PathLike[str] | None = None,
) -> str:
    name = f"{_safe_session_key(session_id)}.json"
    if base_dir is not None:
        return str(Path(base_dir) / name)
    return storage_key("run_states", name)


def save_run_state(
    state: RunState,
    *,
    base_dir: str | os.PathLike[str] | None = None,
) -> str:
    """Persist ``state`` through the active store and return its key."""
    path = run_state_path(state.session_id, base_dir=base_dir)
    write_text(path, state.to_json())
    return path


def load_run_state(
    session_id_or_path: str | os.PathLike[str],
    *,
    base_dir: str | os.PathLike[str] | None = None,
) -> RunState | None:
    """Load a persisted RunState by session id or explicit ``.json`` file path.

    Returns ``None`` when the file does not exist; raises ``ValueError`` on
    incompatible ``schema_version`` so stale states never silently resume.
    """
    raw = str(session_id_or_path)
    if raw.endswith(".json") or os.sep in raw or (os.altsep and os.altsep in raw):
        path = raw
    else:
        path = run_state_path(raw, base_dir=base_dir)
    if not key_exists(path):
        return None
    return RunState.from_json(read_text(path))


def clear_run_state(
    session_id: str,
    *,
    base_dir: str | os.PathLike[str] | None = None,
) -> bool:
    path = run_state_path(session_id, base_dir=base_dir)
    if not key_exists(path):
        return False
    delete_stored(path)
    return True


def list_pending_run_states(
    *,
    base_dir: str | os.PathLike[str] | None = None,
) -> list[RunState]:
    """Return persisted RunStates that still have unsettled pending tool calls.

    Used by external UI processes to list and display approvals after a
    disconnect or restart.
    """
    prefix = str(Path(base_dir)) if base_dir is not None else "run_states"
    out: list[RunState] = []
    store = get_store()
    for entry in store.list(prefix):
        if entry.is_dir or not entry.name.endswith(".json"):
            continue
        full = entry.key
        try:
            rs = load_run_state(full)
        except Exception as exc:
            logger.debug("skip unreadable RunState %s: %s", full, exc)
            continue
        if rs is not None and rs.pending_tool_calls and rs.status in (
            "waiting_permission",
            "interrupted",
            "resuming",
        ):
            out.append(rs)
    out.sort(key=lambda r: r.created_at)
    return out
