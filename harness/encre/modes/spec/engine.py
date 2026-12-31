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

__doc__ = """Specification engine: a five-file spec package with an approval gate.

A spec is a *directory* of Markdown files, not a single document::

    spec-<kebab-summary>/
    ├── proposal.md            why & what
    ├── specs/
    │   ├── requirements.md    FR-1..N / NFR-1..N
    │   └── acceptance.md      AC-1..N (verifiable scenarios)
    ├── design.md              technical approach
    └── tasks.md               ordered implementation checklist

The agent writes all five files, then submits them for review.  Approval
unlocks implementation writes; rejection carries feedback back for revision.
"""

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from encre.capabilities.fs import write_text
from encre.prompts.loader import PromptLoader

_loader = PromptLoader()
_DEFAULT_SPEC_PROMPT = _loader.load("spec_generator", category="spec")

# The five canonical files of a spec package, in authoring order.
SPEC_FILES: tuple[str, ...] = (
    "proposal.md",
    "specs/requirements.md",
    "specs/acceptance.md",
    "design.md",
    "tasks.md",
)

_KEBAB_RE = re.compile(r"[^a-z0-9]+")


def _kebab(summary: str) -> str:
    """Turn a free-text summary into a 3-6 word kebab-case slug."""
    words = _KEBAB_RE.split(summary.strip().lower())
    words = [w for w in words if w][:6]
    return "-".join(words) or "spec"


class SpecStatus(str, Enum):
    """Lifecycle state of a specification package."""

    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass
class SpecFile:
    """One file in the spec package."""

    rel_path: str  # e.g. "proposal.md", "specs/requirements.md"
    content: str


@dataclass
class SpecPackage:
    """A five-file specification package awaiting approval."""

    title: str
    slug: str
    dir_name: str  # e.g. "spec-add-user-auth"
    files: list[SpecFile] = field(default_factory=list)
    status: SpecStatus = SpecStatus.DRAFT
    feedback: str = ""
    root: str = ""  # absolute path of the directory, once known
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "slug": self.slug,
            "dir_name": self.dir_name,
            "files": [{"path": f.rel_path, "content": f.content} for f in self.files],
            "status": self.status.value,
            "feedback": self.feedback,
            "root": self.root,
            "metadata": self.metadata,
        }

    def file(self, rel_path: str) -> SpecFile | None:
        for f in self.files:
            if f.rel_path == rel_path:
                return f
        return None

    def tasks_markdown(self) -> str:
        f = self.file("tasks.md")
        return f.content if f else ""

    def to_plan_items(self) -> list[dict[str, Any]]:
        """Extract checklist items from tasks.md for the standing goal."""
        f = self.file("tasks.md")
        if not f:
            return []
        items: list[dict[str, Any]] = []
        for i, line in enumerate(f.content.splitlines(), 1):
            m = re.match(r"^\s*[-*+]\s*\[([ xX~\-])\]\s*(.+?)\s*$", line)
            if not m:
                continue
            done = m.group(1).lower() == "x"
            items.append({"id": f"spec-{i}", "text": m.group(2), "status": "done" if done else "pending"})
        return items

    def missing_files(self) -> list[str]:
        present = {f.rel_path for f in self.files}
        return [p for p in SPEC_FILES if p not in present]


class EncreSpecEngine:
    """Generate, store, review, and approve a five-file spec package."""

    def __init__(self, spec_prompt: str | None = None) -> None:
        self._spec_prompt = spec_prompt or _DEFAULT_SPEC_PROMPT
        self._current: SpecPackage | None = None

    @property
    def current_spec(self) -> SpecPackage | None:
        return self._current

    def build_spec_prompt(self, context: str) -> str:
        return f"{self._spec_prompt}\n\n## Context\n\n{context}\n\nGenerate the specification now."

    def begin(self, summary: str, root: str = "") -> SpecPackage:
        """Start a new package from a one-line summary of the goal."""
        slug = _kebab(summary)
        pkg = SpecPackage(
            title=summary.strip(),
            slug=slug,
            dir_name=f"spec-{slug}",
            root=root,
        )
        self._current = pkg
        return pkg

    def set_file(self, rel_path: str, content: str) -> SpecPackage | None:
        """Attach/overwrite one file in the current package."""
        if self._current is None:
            return None
        rel_path = rel_path.replace("\\", "/").lstrip("/")
        existing = self._current.file(rel_path)
        if existing is not None:
            existing.content = content
        else:
            self._current.files.append(SpecFile(rel_path=rel_path, content=content))
        return self._current

    def parse_package(self, title: str, llm_output: str) -> SpecPackage:
        """Parse a single LLM response into a package using fenced file markers.

        The LLM is expected to emit each file as::

            ### FILE: proposal.md
            <content>
            ### FILE: specs/requirements.md
            <content>

        Unmarked content is treated as proposal.md.
        """
        pkg = self.begin(title)
        parts = re.split(r"^###\s+FILE:\s*(.+?)\s*$", llm_output, flags=re.MULTILINE)
        if parts and parts[0].strip() and not parts[0].lstrip().startswith("###"):
            self.set_file("proposal.md", parts[0].strip())
        for i in range(1, len(parts), 2):
            rel = parts[i].strip().replace("\\", "/")
            body = parts[i + 1].strip() if i + 1 < len(parts) else ""
            self.set_file(rel, body)
        return pkg

    def write_to_disk(self, root: str) -> str | None:
        """Materialize the current package under *root* and return its path."""
        if self._current is None:
            return None
        base = Path(root) / self._current.dir_name
        base.mkdir(parents=True, exist_ok=True)
        for f in self._current.files:
            target = base / f.rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, f.content, encoding="utf-8")
        self._current.root = str(base)
        return str(base)

    def submit_for_review(self) -> SpecPackage | None:
        if self._current is None:
            return None
        self._current.status = SpecStatus.REVIEW
        return self._current

    def approve(self) -> SpecPackage | None:
        if self._current is None:
            return None
        self._current.status = SpecStatus.APPROVED
        self._current.feedback = ""
        return self._current

    def reject(self, feedback: str) -> SpecPackage | None:
        if self._current is None:
            return None
        self._current.status = SpecStatus.REJECTED
        self._current.feedback = feedback
        return self._current

    def reset(self) -> None:
        self._current = None
