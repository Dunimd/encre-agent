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
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Firmiana capability authority: deny-by-default grants and audit trail.

Firmiana is the user's built-in always-on personal agent, so every capability
family is an explicit, revocable grant.  The ledger persists under
``<data>/firmiana/grants.json`` and every decision lands in ``audit.jsonl``.

The module also owns the host hook answers derived from the grants:

* ``session_tool_policy`` -- the ``session.tool_policy`` hook: a tool family
  whose grant is revoked is denied for every Firmiana-owned session (the
  resident thread and ``autonomy-*`` self-runs alike), using the same wording
  the harness safety engine used to produce.
* :func:`firmiana_extra_path_roots` -- the extra file roots Firmiana may
  reach: the sessions directory always, the user's home directory only with
  the ``files`` grant.  Registered on the harness path guard at import.
"""

import json
import threading
import time
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import (
    append_jsonl,
    local_path,
    read_json,
    read_jsonl_lines,
    write_json,
)
from encre.storage.keys import storage_key
from encre.tools.path_guard import set_extra_path_roots_policy

from encre_agent.firmiana.constants import FIRMIANA_STORE_NAME
from encre_agent.firmiana.sessions import is_firmiana_session

logger = get_logger(__name__)

__all__ = [
    "FIRMIANA_SCOPES",
    "FirmianaAuthority",
    "firmiana_extra_path_roots",
    "get_firmiana_authority",
    "session_tool_policy",
]

FIRMIANA_SCOPES: tuple[str, ...] = (
    "memory",
    "evolution",
    "proactive",
    "files",
    "browser",
    "computer",
    "system",
)

_DEFAULT_GRANTS: dict[str, bool] = {
    "memory": True,
    "evolution": True,
    "proactive": True,
    "files": True,
    "browser": False,
    "computer": False,
    "system": True,
}
_DEFAULTS_VERSION = 2

_SCOPE_DESCRIPTIONS: dict[str, str] = {
    "memory": "Search, organize, merge and clean long-term memory with the memory tools; also gates memory wake and writes",
    "evolution": "Submit user vetoes over self-evolution results (firmiana_veto)",
    "proactive": "Start conversations, tasks and goals proactively on the user's behalf",
    "files": "Read and write files under the user's home directory",
    "browser": "Use web tools (search, content watch) and operate the browser on the user's behalf; also gates firmiana_watch",
    "computer": "Operate desktop/computer-use tools on the user's behalf",
    "system": "Run shell / terminal commands and manage local processes on the user's behalf",
}


class FirmianaAuthority:
    """Persisted grant ledger and audit trail for Firmiana capabilities."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._grants = self._load()

    def _join(self, name: str) -> str:
        if self._root is not None:
            return str(Path(self._root) / name)
        return storage_key("firmiana", name)

    def _grants_path(self) -> str:
        return self._join("grants.json")

    def _audit_path(self) -> str:
        return self._join("audit.jsonl")

    def _load(self) -> dict[str, bool]:
        grants = dict(_DEFAULT_GRANTS)
        try:
            raw = read_json(self._grants_path(), default=None)
            if isinstance(raw, dict):
                version = int(raw.get("_defaults_version", 1) or 1)
                if version >= _DEFAULTS_VERSION:
                    for scope in FIRMIANA_SCOPES:
                        if scope in raw:
                            grants[scope] = bool(raw[scope])
        except Exception:
            logger.debug("grants load skipped", exc_info=True)
        return grants

    def grants(self) -> dict[str, bool]:
        """Return a snapshot of every scope's grant state."""
        with self._lock:
            return dict(self._grants)

    def scopes(self) -> list[dict[str, Any]]:
        """Return UI-facing scope descriptors with grant state."""
        with self._lock:
            return [
                {
                    "scope": scope,
                    "granted": bool(self._grants.get(scope, False)),
                    "description": _SCOPE_DESCRIPTIONS.get(scope, ""),
                }
                for scope in FIRMIANA_SCOPES
            ]

    def is_granted(self, scope: str) -> bool:
        """Whether *scope* is currently granted to Firmiana."""
        with self._lock:
            return bool(self._grants.get(scope, False))

    def set_grant(
        self,
        scope: str,
        granted: bool,
        *,
        reason: str = "",
        actor: str = "user",
    ) -> dict[str, Any]:
        """Persist one grant/revoke decision and audit it."""
        if scope not in FIRMIANA_SCOPES:
            raise ValueError(f"unknown Firmiana scope: {scope}")
        with self._lock:
            self._grants[scope] = bool(granted)
            snapshot = dict(self._grants)
            try:
                write_json(self._grants_path(), {**snapshot, "_defaults_version": _DEFAULTS_VERSION})
            except Exception:
                logger.warning("grants persist failed", exc_info=True)
        self.audit(
            "authorize",
            scope=scope,
            granted=bool(granted),
            reason=str(reason or "")[:300],
            actor=actor,
        )
        return {"scope": scope, "granted": bool(granted), "grants": snapshot}

    def audit(self, event: str, **payload: Any) -> None:
        """Append one audit record; failures are logged, never raised."""
        record = {
            "ts": time.time(),
            "event": str(event),
            **{k: v for k, v in payload.items() if v is not None},
        }
        try:
            append_jsonl(self._audit_path(), record)
        except Exception:
            logger.debug("audit append failed", exc_info=True)

    def recent_audit(self, limit: int = 12) -> list[dict[str, Any]]:
        """Return the tail of the audit trail for the product card."""
        rows: list[dict[str, Any]] = []
        try:
            for line in read_jsonl_lines(self._audit_path()):
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
        except Exception:
            return []
        return rows[-max(1, int(limit)):]


_shared_authority: FirmianaAuthority | None = None
_authority_lock = threading.Lock()


def get_firmiana_authority() -> FirmianaAuthority:
    """Return the process-wide Firmiana authority (created lazily)."""
    global _shared_authority
    with _authority_lock:
        if _shared_authority is None:
            _shared_authority = FirmianaAuthority()
        return _shared_authority


def session_tool_policy(session_id: str, tool_name: str) -> str:
    """The ``session.tool_policy`` host hook for Firmiana.

    Enforces Firmiana's user-granted capability scopes per tool family: a
    revoked scope denies the matching tools for the Firmiana session and
    returns the reason string; any other session, or an unknown tool family,
    is allowed ("").
    """
    if not is_firmiana_session(session_id):
        return ""
    authority = get_firmiana_authority()
    name = str(tool_name or "").lower()
    if name == "content_watch":
        return (
            "Use the firmiana_watch manage action for content subscriptions in "
            "Firmiana sessions (the raw content_watch tool is not used here)"
        )
    scope = ""
    if "browser" in name or name.startswith("web_"):
        scope = "browser"
    elif any(token in name for token in ("computer", "desktop", "screen")):
        scope = "computer"
    elif any(
        token in name
        for token in ("bash", "powershell", "shell", "terminal", "process")
    ):
        scope = "system"
    elif name.startswith("file_") or name in {
        "read_file",
        "write_file",
        "edit_file",
        "list_dir",
        "glob",
        "grep",
    }:
        scope = "files"
    elif "memory" in name:
        scope = "memory"
    if scope and not authority.is_granted(scope):
        return (
            f"Firmiana scope '{scope}' is not authorized for tool "
            f"'{tool_name}'; ask the user to grant it"
        )
    return ""


def firmiana_extra_path_roots(session_id: str) -> list[str]:
    """Extra roots Firmiana can access; home access requires the files grant."""
    if not is_firmiana_session(session_id):
        return []
    roots: list[str] = []
    sessions_local = local_path(storage_key(FIRMIANA_STORE_NAME))
    if sessions_local is not None:
        roots.append(str(sessions_local))
    if get_firmiana_authority().is_granted("files"):
        home = str(Path.home())
        if home not in roots:
            roots.append(home)
    return roots


set_extra_path_roots_policy(firmiana_extra_path_roots)
