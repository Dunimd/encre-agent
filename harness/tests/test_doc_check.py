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

from __future__ import annotations

import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parents[2] / "harness" / "tools"
sys.path.insert(0, str(_TOOLS))

import doc_check


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _page(size: int, link: str) -> str:
    return (
        "# `src.py`\n\n| Field | Value |\n|---|---|\n"
        f"| Size | {size} lines |\n| Source | [src.py]({link}) |\n"
    )


def test_valid_page_passes(tmp_path: Path) -> None:
    _write(tmp_path / "src.py", "a = 1\nb = 2\n")
    _write(tmp_path / "AGENTS" / "cat" / "src.md", _page(2, "../../src.py"))
    assert doc_check.check_docs(tmp_path) == []


def test_stale_size_fails_and_fix_rewrites(tmp_path: Path) -> None:
    _write(tmp_path / "src.py", "a = 1\nb = 2\nc = 3\n")
    page = tmp_path / "AGENTS" / "cat" / "src.md"
    _write(page, _page(2, "../../src.py"))
    errors = doc_check.check_docs(tmp_path)
    assert len(errors) == 1 and "Size 2 != actual 3" in errors[0]
    assert doc_check.check_docs(tmp_path, fix=True) == []
    assert "| Size | 3 lines |" in page.read_text(encoding="utf-8")


def test_missing_source_and_escape_fail(tmp_path: Path) -> None:
    _write(tmp_path / "AGENTS" / "cat" / "missing.md", _page(1, "../../nope.py"))
    _write(tmp_path / "AGENTS" / "cat" / "escape.md", _page(1, "../../../../outside.py"))
    errors = doc_check.check_docs(tmp_path)
    assert any("does not exist" in e for e in errors)
    assert any("escapes repository" in e for e in errors)


def test_size_without_source_link_fails(tmp_path: Path) -> None:
    _write(
        tmp_path / "AGENTS" / "cat" / "bad.md",
        "# x\n\n| Size | 1 lines |\n",
    )
    errors = doc_check.check_docs(tmp_path)
    assert len(errors) == 1 and "without a Source link" in errors[0]


def test_pages_without_size_row_are_ignored(tmp_path: Path) -> None:
    _write(tmp_path / "AGENTS" / "70-conventions" / "rule.md", "# Rule prose\n")
    assert doc_check.check_docs(tmp_path) == []
