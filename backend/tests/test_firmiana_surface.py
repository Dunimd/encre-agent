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
# Non-compliance may result in termination of service or legal liability.

from __future__ import annotations

from encre.config import EncreConfig
from encre.session import EncreSession
from encre_agent.secure_io import write_json
from encre_agent.server.datacenter import _rows_for_sessions
from encre_agent.server.session_manager import FIRMIANA_SESSION_ID, SessionManager


def _write_session(sessions_dir, session_id: str) -> None:
    """Persist one real transcript-backed session directory."""
    session = EncreSession(EncreConfig(model="x", backend_type="openai"))
    session.add_message("user", f"question in {session_id}")
    session.add_message("assistant", f"answer in {session_id}")
    session.metadata["channel"] = "normal"
    session.metadata["name"] = session_id
    session_dir = sessions_dir / session_id
    session_dir.mkdir(parents=True)
    session.save_to_dir(str(session_dir))


def test_firmiana_session_is_not_history_or_general_task(tmp_path):
    sessions_dir = tmp_path / "sessions"
    _write_session(sessions_dir, FIRMIANA_SESSION_ID)
    _write_session(sessions_dir, "ordinary-session")
    write_json(
        sessions_dir / "index.json",
        {
            sid: {
                "session_id": sid,
                "created_at": 1.0,
                "last_active": 2.0,
                "message_count": 1,
                "turn_count": 1,
                "name": sid,
                "channel": "normal",
            }
            for sid in (FIRMIANA_SESSION_ID, "ordinary-session")
        },
    )

    manager = SessionManager(sessions_dir=str(sessions_dir))
    listed_ids = {row["session_id"] for row in manager.query_index()}
    data_center_ids = {row["id"] for row in _rows_for_sessions(tmp_path)}

    assert FIRMIANA_SESSION_ID not in listed_ids
    assert FIRMIANA_SESSION_ID not in data_center_ids
    assert FIRMIANA_SESSION_ID not in manager._index
    assert manager.index_entry(FIRMIANA_SESSION_ID) is None
    assert "ordinary-session" in listed_ids
    assert "ordinary-session" in data_center_ids
