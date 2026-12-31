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

import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from encre.kernel.services import get_store
from encre.logging_config import get_logger
from encre.memdir.age import memory_age_text, memory_freshness_text
from encre.memdir.entrypoint import load_entrypoint_raw
from encre.storage.keys import join_storage_path

logger = get_logger(__name__)

FRONTMATTER_MAX_LINES = 30
MAX_MEMORY_FILES = 200
ENTRYPOINT_NAME = "MEMORY.md"
MAX_ENTRYPOINT_LINES = 200
MAX_ENTRYPOINT_BYTES = 25_000
MAX_MEMORY_FILE_CHARS = 8192
BRANCH_SUFFIX_RE = re.compile(r"^(?P<base>.+)__(?P<idx>\d+)\.md$")


@dataclass
class MemoryHeader:
    """Metadata extracted from a memory file's front matter and mtime."""
    filename: str
    file_path: str
    mtime_ms: float
    description: str | None = None
    memory_type: str | None = None
    tags: list[str] = field(default_factory=list)
    age_text: str = ""
    branch_of: str | None = None
    branch_index: int | None = None


@dataclass
class EntrypointResult:
    """Holds the loaded MEMORY.md entrypoint plus size/truncation metadata."""
    content: str
    line_count: int
    byte_count: int
    was_line_truncated: bool
    was_byte_truncated: bool


class EncreMemorySystem:
    """File-I/O facade over the memory directory (no retrieval of its own).

    This class is deliberately **file I/O only**: it knows how to scan the
    encrypted ``.md`` memory files, read/write the ``MEMORY.md`` entrypoint,
    and parse front matter.  It does **not** search, recall, or assemble any
    prompt.

    Division of labour (do not conflate the two):

    * :class:`~encre.memdir.layers.MemoryLayerStore` is the **single store**
      of memories; retrieval flows only through
      :class:`~encre.memdir.recall.RecallEngine`.
    * This facade feeds that store via :meth:`~MemoryLayerStore.ingest_memory_dir`
      (which reuses :meth:`scan` and the front-matter parser owned here), and
      :meth:`refresh` provides the *ingestion trigger* the production loop
      already calls.
    """

    MAX_ENTRYPOINT_LINES = MAX_ENTRYPOINT_LINES
    MAX_ENTRYPOINT_BYTES = MAX_ENTRYPOINT_BYTES
    FRONTMATTER_MAX_LINES = FRONTMATTER_MAX_LINES
    ENTRYPOINT_NAME = ENTRYPOINT_NAME
    MAX_MEMORY_FILE_CHARS = MAX_MEMORY_FILE_CHARS

    def __init__(self, auto_memory_path: str, layer_store: Any = None):
        self.auto_memory_path = auto_memory_path
        # Optional collaborator: when attached, :meth:`refresh` ingests the
        # memory directory into the layer store.  When unattached, ``refresh``
        # degrades to a harmless no-op so call sites that only construct the
        # facade stay safe.
        self.layer_store = layer_store

    def scan(self) -> list[MemoryHeader]:
        """Enumerate memory files and extract their headers.

        Walks the memory directory, skips the entrypoint, dotfiles, internal
        underscore-prefixed files, and non-markdown files, then parses each
        remaining file's front matter for description/type/tags and computes
        a human-readable age. Results are sorted newest-first and capped at
        ``MAX_MEMORY_FILES``.

        Returns:
            List of :class:`MemoryHeader` objects (empty on OS errors).
        """
        memories: list[MemoryHeader] = []
        for entry in get_store().list(self.auto_memory_path):
            if entry.is_dir:
                continue
            if entry.name == ENTRYPOINT_NAME:
                continue
            # Hide dotfiles and underscore-prefixed internal files
            # (e.g. _profile.md) from the user-facing memory list.
            # They are still loaded by the system; just not shown.
            if entry.name.startswith(".") or entry.name.startswith("_"):
                continue
            if not entry.name.endswith(".md"):
                continue
            header = MemoryHeader(
                filename=entry.name,
                file_path=entry.key,
                mtime_ms=entry.mtime * 1000.0,
            )
            text = self._read_decrypted(entry.key)
            if text is None:
                memories.append(header)
                continue
            head = "\n".join(text.splitlines()[: FRONTMATTER_MAX_LINES + 5])
            fm = self._parse_frontmatter(head)
            if fm:
                header.description = fm.get("description")
                header.memory_type = fm.get("type")
                header.tags = fm.get("tags", [])
                branch_of = fm.get("branch_of")
                if branch_of:
                    header.branch_of = str(branch_of)
                branch_index = fm.get("branch_index")
                if branch_index is not None:
                    try:
                        header.branch_index = int(branch_index)
                    except (TypeError, ValueError):
                        header.branch_index = None
            header.age_text = memory_age_text(header.mtime_ms)
            memories.append(header)

        memories.sort(key=lambda m: m.mtime_ms, reverse=True)
        if len(memories) > MAX_MEMORY_FILES:
            memories = memories[:MAX_MEMORY_FILES]
        return memories

    def _parse_frontmatter(self, content: str) -> dict[str, Any] | None:
        """Extract a YAML front-matter block delimited by ``---`` lines.

        Args:
            content: Raw (possibly decrypted) file content.

        Returns:
            Parsed mapping, or ``None`` when no front matter is present.
        """
        pattern = r"^---\s*\n(.*?)\n---"
        match = re.search(pattern, content, re.DOTALL)
        if not match:
            return None
        # Pull the text between the opening and closing '---' delimiters
        yaml_block = match.group(1)
        return self._parse_simple_yaml(yaml_block)

    def _parse_simple_yaml(self, yaml_block: str) -> dict[str, Any]:
        """Parse a minimal subset of YAML used in memory front matter.

        Supports ``key: value`` scalars and ``key:\\n  - item`` lists; it is
        intentionally not a full YAML parser to avoid extra dependencies.

        Args:
            yaml_block: Text between the ``---`` delimiters.

        Returns:
            Mapping of front-matter keys to string or list values.
        """
        result: dict[str, Any] = {}
        current_key: str | None = None
        current_list: list[str] = []

        for line in yaml_block.split("\n"):
            stripped = line.rstrip()
            if not stripped or stripped.startswith("#"):
                continue

            list_match = re.match(r"^\s+-\s+(.+)$", stripped)
            if list_match and current_key:
                current_list.append(list_match.group(1).strip().strip("\"'"))
                continue

            if current_key is not None and current_list:
                result[current_key] = current_list
                current_list = []
                current_key = None

            kv_match = re.match(r"^(\w[\w_-]*)\s*:\s*(.*)$", stripped)
            if kv_match:
                key = kv_match.group(1)
                value = kv_match.group(2).strip()
                if not value:
                    current_key = key
                    current_list = []
                else:
                    val = value.strip("\"'")
                    result[key] = val

        if current_key is not None and current_list:
            result[current_key] = current_list

        return result

    def load_entrypoint(self) -> EntrypointResult:
        """Load and size-limit the MEMORY.md entrypoint for prompts."""
        raw = load_entrypoint_raw(self.auto_memory_path)
        return EntrypointResult(
            content=raw["content"],
            line_count=raw["line_count"],
            byte_count=raw["byte_count"],
            was_line_truncated=raw["was_line_truncated"],
            was_byte_truncated=raw["was_byte_truncated"],
        )

    def write_entrypoint(self, content: str) -> None:
        """Persist the MEMORY.md entrypoint through the active store."""
        file_path = join_storage_path(self.auto_memory_path, ENTRYPOINT_NAME)
        get_store().write(file_path, content.encode("utf-8"))

    def _get_file_age(self, mtime_ms: float) -> str:
        """Return the human-readable age string for a timestamp."""
        return memory_age_text(mtime_ms)

    def _get_freshness_text(self, mtime_ms: float) -> str:
        """Return the staleness reminder snippet for a timestamp."""
        return memory_freshness_text(mtime_ms)

    def get_memory_path(self) -> str:
        """Return the underlying memory directory path."""
        return self.auto_memory_path

    # ---- memory file CRUD (branch-aware) ----------------------------------

    def _mem_path(self, filename: str) -> str:
        """Resolve a memory name into a sanitized ``.md`` path in the memory dir."""
        stem = filename.strip()
        if stem.endswith(".md"):
            stem = stem[:-3]
        slug = re.sub(r"[^\w\-]", "_", stem).strip("_").lower()
        if not slug:
            slug = "memory"
        return join_storage_path(self.auto_memory_path, f"{slug}.md")

    def _read_decrypted(self, file_path: str) -> str | None:
        """Read one memory file through the store.

        The store decrypts ciphertext and keeps legacy plaintext as-is, so
        this returns the text directly; ``""`` for an empty document and
        ``None`` when the key does not exist.
        """
        data = get_store().read(file_path)
        if data is None:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    def _write_encrypted_file(self, filename: str, content: str) -> None:
        """Persist a single memory file through the store (no branching here)."""
        file_path = join_storage_path(self.auto_memory_path, filename)
        get_store().write(file_path, content.encode("utf-8"))

    def _list_branches(self, base: str) -> list[tuple[int, str]]:
        """List continuation branch files of ``base`` (stem, no ``.md``).

        Returns:
            Sorted ``(branch_index, filename)`` tuples for every
            ``<base>__<N>.md`` file present in the memory directory.
        """
        branches: list[tuple[int, str]] = []
        for entry in get_store().list(self.auto_memory_path):
            if entry.is_dir:
                continue
            match = BRANCH_SUFFIX_RE.match(entry.name)
            if match is None or match.group("base") != base:
                continue
            try:
                index = int(match.group("idx"))
            except ValueError:
                continue
            branches.append((index, entry.name))
        branches.sort(key=lambda item: item[0])
        return branches

    def _fade_path(self, name: str, path: str, stamp: int | None = None) -> bool:
        """Preserve one file's bytes under ``.faded/`` and hide the active copy."""
        faded_dir = join_storage_path(self.auto_memory_path, ".faded")
        moment = int(time.time() * 1000) if stamp is None else stamp
        try:
            raw = get_store().read(path)
            if raw is not None:
                get_store().write(join_storage_path(faded_dir, f"{moment}-{name}"), raw)
            get_store().delete(path)
            return True
        except Exception:
            logger.warning("fade failed for %s", name, exc_info=True)
            return False

    def _write_with_branches(self, base_filename: str, content: str) -> list[str]:
        """Write ``content`` bounded by ``MAX_MEMORY_FILE_CHARS`` via branching.

        Content that fits stays in a single file.  Larger content is split
        sequentially: chunk 1 keeps the caller's content verbatim (any
        frontmatter it carries is preserved, nothing is injected), while
        chunks 2..N are written to ``<base>__2.md``, ``<base>__3.md``, ...
        each prefixed with ``branch_of`` / ``branch_index`` frontmatter so
        provenance survives.  Stale branches of the base are faded into
        ``.faded/`` (never deleted) before the chain is rewritten.

        Returns:
            The list of filenames actually written, in branch order.
        """
        base = base_filename[:-3] if base_filename.endswith(".md") else base_filename
        base_file = f"{base}.md"
        stamp = int(time.time() * 1000)
        for _idx, branch_name in self._list_branches(base):
            self._fade_path(
                branch_name,
                join_storage_path(self.auto_memory_path, branch_name),
                stamp=stamp,
            )
        if len(content) <= MAX_MEMORY_FILE_CHARS:
            self._write_encrypted_file(base_file, content)
            return [base_file]
        written: list[str] = []
        remainder = content
        index = 1
        while remainder:
            chunk = remainder[:MAX_MEMORY_FILE_CHARS]
            boundary = chunk.rfind("\n\n")
            if boundary >= MAX_MEMORY_FILE_CHARS // 2:
                # Cut back to the last paragraph boundary: never split
                # mid-paragraph when avoidable.
                chunk = chunk[:boundary]
            remainder = remainder[len(chunk):]
            if not chunk.strip():
                break  # never write an empty chunk
            if index == 1:
                self._write_encrypted_file(base_file, chunk)
                written.append(base_file)
            else:
                branch_file = f"{base}__{index}.md"
                frontmatter = (
                    f"---\nbranch_of: {base_file}\nbranch_index: {index}\n"
                    f"description: Branch {index} of {base_file}\n---\n"
                )
                self._write_encrypted_file(branch_file, frontmatter + chunk)
                written.append(branch_file)
            index += 1
        return written

    @staticmethod
    def _summarize_written(written: list[str]) -> str:
        """Human-readable summary of the files one write produced."""
        if len(written) > 1:
            return f"{written[0]} + {len(written) - 1} branch file(s)"
        return written[0] if written else ""

    def create_memory(self, filename: str, content: str) -> str:
        """Create a new memory file, branching it when it exceeds the cap.

        Args:
            filename: Desired memory filename (``.md`` is enforced).
            content: Full markdown body, frontmatter allowed.

        Returns:
            Summary of the files written, e.g. ``"topic.md"`` or
            ``"topic.md + 2 branch file(s)"``.

        Raises:
            FileExistsError: If the base memory file already exists.
            ValueError: If creating would exceed ``MAX_MEMORY_FILES``.
        """
        file_path = self._mem_path(filename)
        if get_store().exists(file_path):
            raise FileExistsError(f"memory file '{os.path.basename(file_path)}' already exists")
        if len(self.scan()) + 1 > MAX_MEMORY_FILES:
            raise ValueError("memory file limit reached; consolidate or delete old memories first")
        written = self._write_with_branches(os.path.basename(file_path), content)
        self._sync_store()
        return self._summarize_written(written)

    def read_memory(self, filename: str) -> str:
        """Return the decrypted content of one memory file, branches included.

        Content written past ``MAX_MEMORY_FILE_CHARS`` is split across
        ``<base>__N.md`` branch files (:meth:`_write_with_branches`); the
        caller sees one memory, so the read returns the full chain in branch
        order.  The machine-injected branch frontmatter (``branch_of`` /
        ``branch_index``) is stripped -- it is provenance metadata, not
        memory content.

        Raises:
            FileNotFoundError: If the base memory file does not exist.
        """
        file_path = self._mem_path(filename)
        if not get_store().exists(file_path):
            raise FileNotFoundError(f"memory file '{os.path.basename(file_path)}' does not exist")
        parts: list[str] = []
        base = self._read_decrypted(file_path)
        if base:
            parts.append(base)
        for _idx, branch_name in self._list_branches(os.path.basename(file_path)[:-3]):
            branch = self._read_decrypted(join_storage_path(self.auto_memory_path, branch_name))
            if branch:
                parts.append(self._strip_branch_frontmatter(branch))
        return "\n\n".join(parts)

    @staticmethod
    def _strip_branch_frontmatter(text: str) -> str:
        """Drop the machine-injected frontmatter block from a branch chunk."""
        if not text.startswith("---"):
            return text
        end = text.find("\n---", 3)
        if end == -1:
            return text
        return text[end + 4:].lstrip("\n")

    def update_memory(self, filename: str, content: str) -> str:
        """Replace a memory file's content, rewriting its branch chain.

        Raises:
            FileNotFoundError: If the base memory file does not exist.
        """
        file_path = self._mem_path(filename)
        if not get_store().exists(file_path):
            raise FileNotFoundError(f"memory file '{os.path.basename(file_path)}' does not exist")
        written = self._write_with_branches(os.path.basename(file_path), content)
        self._sync_store()
        return self._summarize_written(written)

    def fade_memory(self, filename: str) -> list[str]:
        """Fade a memory file and its branch chain out of active memory.

        Memory is never deleted, only faded: the encrypted file bytes are
        preserved under ``.faded/`` (hidden from scans and recall) and only
        the active copy is removed from the memory directory.

        Returns:
            The filenames faded (base plus branch files).

        Raises:
            FileNotFoundError: If the base memory file does not exist.
        """
        file_path = self._mem_path(filename)
        if not get_store().exists(file_path):
            raise FileNotFoundError(f"memory file '{os.path.basename(file_path)}' does not exist")
        base = os.path.basename(file_path)
        faded: list[str] = []
        stamp = int(time.time() * 1000)
        targets = [(base, file_path)]
        for _idx, branch_name in self._list_branches(base[:-3]):
            targets.append(
                (branch_name, join_storage_path(self.auto_memory_path, branch_name))
            )
        for name, path in targets:
            if self._fade_path(name, path, stamp=stamp):
                faded.append(name)
        self._sync_store()
        return faded

    def _sync_store(self) -> None:
        """Ingest the memory directory into the attached layer store."""
        store = self.layer_store
        if store is None:
            return
        store.ingest_memory_dir(self.auto_memory_path)
        store.reload()

    # ---- ingestion trigger ------------------------------------------------

    def refresh(self) -> None:
        """Trigger ingestion of the memory directory into the layer store.

        The layer store is the single store and :class:`RecallEngine` reads its
        entries live on every recall, so this method is the *ingestion trigger*
        the production loop already calls after a successful compaction: it
        ingests every ``.md`` memory file into the store and re-reads the layer
        files so the recall pool matches disk exactly.

        When no store is attached (a facade-only construction, e.g. pure file
        tooling or a test) this degrades to a harmless no-op -- never raises.
        """
        self._sync_store()

