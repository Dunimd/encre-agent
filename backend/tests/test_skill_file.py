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

"""Tests for the skill file listing and reading protocol handlers.

``SKILL.md`` is the entry point of a skill tree; the sibling documents it cites
(``references/`` files, templates, scripts) make up the rest of the package.
These tests lock in how the market serves that package over the wire: the
``skill_detail`` frame enumerates the sibling files, and ``get_skill_file``
returns one of them while refusing anything that escapes the skill's own
directory, is missing, is not text, or exceeds ``_MAX_SKILL_FILE_BYTES``.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from encre_agent.protocol.handlers.skills import (
    _MAX_SKILL_FILE_BYTES,
    SkillsHandlers,
    _list_skill_files,
    _read_skill_file,
)
from encre_agent.server.protocol import ClientGetSkillDetail, ClientGetSkillFile


class _Frames:
    """Handler double that records every reply the handlers would emit."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []

    async def _send(self, _ws, msg_type: str, **kwargs) -> None:
        self.sent.append((msg_type, kwargs))


def _registry(monkeypatch, skills: dict) -> None:
    """Point the shared skill registry lookup at ``skills`` for a single test.

    Args:
        monkeypatch: pytest fixture used to replace the registry accessor.
        skills: Mapping of skill name to the object the registry should return.
    """
    import encre

    monkeypatch.setattr(encre, "shared_skill_registry", lambda: SimpleNamespace(_skills=skills))


def _skill_dir(root: Path) -> Path:
    """Create a skill package on disk and return its directory.

    Builds ``root/skills/demo`` containing a ``SKILL.md`` entry point, a nested
    ``references/guide.md`` document, a plain ``notes.txt`` sibling, plus a
    ``__pycache__`` bytecode file and a ``.hidden`` directory so tests can prove
    that only real documents are listed.

    Args:
        root: Parent directory under which the skill tree is created.

    Returns:
        The path of the created skill directory.
    """
    skill = root / "skills" / "demo"
    (skill / "references").mkdir(parents=True)
    (skill / "__pycache__").mkdir()
    (skill / ".hidden").mkdir()
    (skill / "SKILL.md").write_text("---" + chr(10) + "name: demo" + chr(10) + "---" + chr(10) + "# Demo" + chr(10), "utf-8")
    (skill / "references" / "guide.md").write_text("# Guide" + chr(10), "utf-8")
    (skill / "notes.txt").write_text("plain notes", "utf-8")
    (skill / "__pycache__" / "junk.pyc").write_bytes(b"\x00\x01")
    (skill / ".hidden" / "secret.md").write_text("hidden", "utf-8")
    return skill


@pytest.mark.asyncio
async def test_verify_skill_detail_lists_the_packages_own_files(monkeypatch, tmp_path):
    """The detail frame reports every document the skill carries besides SKILL.md.

    Only text documents directly readable by a user are listed: the nested
    ``references/guide.md`` and the ``notes.txt`` sibling appear, while the
    ``__pycache__`` bytecode and ``.hidden`` contents do not.
    """
    skill = _skill_dir(tmp_path)
    _registry(monkeypatch, {"demo": SimpleNamespace(
        description="", body="", file_path=str(skill / "SKILL.md"),
        when_to_use="", argument_hint="", source="bundled", license="", compatibility="",
    )})
    handler = _Frames()
    await SkillsHandlers._h_get_skill_detail(handler, None, ClientGetSkillDetail(name="demo"))
    msg_type, payload = handler.sent[0]
    assert msg_type == "skill_detail"
    assert payload["files"] == ["notes.txt", "references/guide.md"]


def test_verify_list_skill_files_is_empty_without_a_directory():
    """A skill held only in memory lists nothing rather than guessing paths."""
    assert _list_skill_files(SimpleNamespace(file_path="")) == []


def test_verify_skill_file_reader_returns_nested_content(tmp_path):
    """A skill-relative path pointing inside the skill reads back in full."""
    skill = _skill_dir(tmp_path)
    result = _read_skill_file(skill, "references/guide.md")
    assert result == {"content": "# Guide" + chr(10), "path": "references/guide.md"}


def test_verify_skill_file_reader_normalizes_separators(tmp_path):
    """A Windows-style separator in a link still resolves inside the skill."""
    skill = _skill_dir(tmp_path)
    assert _read_skill_file(skill, "references\\guide.md")["content"] == "# Guide" + chr(10)


def test_verify_skill_file_reader_blocks_traversal(tmp_path):
    """A ``..`` path that would leave the skill directory is denied, not read."""
    (tmp_path / "outside.md").write_text("secret", "utf-8")
    skill = _skill_dir(tmp_path / "pkg")
    result = _read_skill_file(skill, "../outside.md")
    assert result["content"] == ""
    assert "escape" in result["error"]


def test_verify_skill_file_reader_reports_missing_and_unreadable(tmp_path):
    """Missing, binary and oversized files each answer with a distinct error."""
    skill = _skill_dir(tmp_path)
    assert "not found" in _read_skill_file(skill, "references/nope.md")["error"]
    (skill / "blob.bin").write_bytes(b"\xff\xfe\x00\x01")
    assert "not a text file" in _read_skill_file(skill, "blob.bin")["error"]
    (skill / "huge.md").write_text("x" * (_MAX_SKILL_FILE_BYTES + 1), "utf-8")
    assert "too large" in _read_skill_file(skill, "huge.md")["error"]


@pytest.mark.asyncio
async def test_verify_get_skill_file_replies_with_content(monkeypatch, tmp_path):
    """The frame echoes name, path and the file's own text on success."""
    skill = _skill_dir(tmp_path)
    _registry(monkeypatch, {"demo": SimpleNamespace(file_path=str(skill / "SKILL.md"))})
    handler = _Frames()
    await SkillsHandlers._h_get_skill_file(
        handler, None, ClientGetSkillFile(name="demo", path="notes.txt"))
    msg_type, payload = handler.sent[0]
    assert msg_type == "skill_file"
    assert payload == {"name": "demo", "path": "notes.txt", "content": "plain notes"}
    assert "error" not in payload


@pytest.mark.asyncio
async def test_verify_get_skill_file_answers_errors_on_the_same_channel(monkeypatch, tmp_path):
    """Unknown skill, or an empty path, returns an error frame rather than silence."""
    skill = _skill_dir(tmp_path)
    _registry(monkeypatch, {"demo": SimpleNamespace(file_path=str(skill / "SKILL.md"))})
    handler = _Frames()
    await SkillsHandlers._h_get_skill_file(handler, None, ClientGetSkillFile(name="nope", path="notes.txt"))
    await SkillsHandlers._h_get_skill_file(handler, None, ClientGetSkillFile(name="demo", path=""))
    assert handler.sent[0][1]["error"]
    assert handler.sent[1][1]["error"]
    assert all("content" in sent[1] for sent in handler.sent)


def test_verify_client_message_round_trips():
    """``get_skill_file`` decodes from wire JSON carrying both name and path."""
    msg = ClientGetSkillFile.from_dict({"name": "demo", "path": "references/guide.md"})
    assert msg.type == "get_skill_file"
    assert msg.name == "demo"
    assert msg.path == "references/guide.md"
