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

"""Zero-message session shells must never be persisted or listed."""

from pathlib import Path
from types import SimpleNamespace

from encre_agent.server.session_manager import SessionInfo, SessionManager


class _EmptySession:
    metadata: dict[str, object] = {}

    def __init__(self) -> None:
        self.saved = False

    def get_summary(self) -> tuple[int, str]:
        return 0, ""

    def save_to_dir(self, _path: str) -> None:
        self.saved = True


def test_save_session_never_materializes_empty_placeholder(tmp_path: Path) -> None:
    manager = SessionManager(sessions_dir=str(tmp_path / "sessions"))
    sess = _EmptySession()
    info = SessionInfo(
        session_id="empty-placeholder",
        agent=SimpleNamespace(session=sess),
        sessions_dir=str(tmp_path / "sessions"),
    )
    manager._save_session(info)
    assert sess.saved is False
    assert not (tmp_path / "sessions" / "empty-placeholder").exists()


def test_prune_collects_legacy_empty_shell_directory(tmp_path: Path) -> None:
    sessions_dir = tmp_path / "sessions"
    shell = sessions_dir / "legacy-empty"
    (shell / "files").mkdir(parents=True)
    (shell / "meta.json").write_text("{}", encoding="utf-8")
    (shell / "session.db").write_bytes(b"")
    manager = SessionManager(sessions_dir=str(sessions_dir))
    manager._prune_empty_session_entry("legacy-empty", str(sessions_dir))
    assert not shell.exists()


def test_empty_shell_keeps_user_artifacts(tmp_path: Path) -> None:
    shell = tmp_path / "has-artifact"
    (shell / "files").mkdir(parents=True)
    (shell / "files" / "report.txt").write_text("keep", encoding="utf-8")
    assert SessionManager._is_message_empty_shell(str(shell)) is False
