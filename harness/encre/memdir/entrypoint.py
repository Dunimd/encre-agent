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

"""Load, store, and truncate the MEMORY.md entrypoint of a memory directory.

The entrypoint is the user-facing anchor of an agent's long-term memory.
This module reads and writes it through the active ``StorePort`` (the product
file store decrypts transparently) and enforces configurable line and byte
size caps so the entrypoint can be injected into model prompts without
exceeding context limits.
"""

from encre.kernel.services import get_store
from encre.storage.keys import join_storage_path


def _read_file(filepath: str) -> str:
    """Read a stored text document, returning ``""`` when it is absent."""
    data = get_store().read(filepath)
    if not data:
        return ""
    try:
        return data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return ""


def _write_file(filepath: str, content: str) -> None:
    """Persist the entrypoint through the store (the store encrypts)."""
    get_store().write(filepath, content.encode("utf-8"))


def load_entrypoint_raw(memory_dir: str) -> dict:
    """Read the MEMORY.md entrypoint, capping lines and bytes for prompts.

    Returns a dict describing the entrypoint content together with the
    original line/byte counts and flags indicating whether truncation
    occurred. The default caps are 200 lines and 25,000 bytes.

    Args:
        memory_dir: Directory that contains (or should contain) MEMORY.md.

    Returns:
        Dict with keys: content, line_count, byte_count,
        was_line_truncated, was_byte_truncated.
    """
    file_path = join_storage_path(memory_dir, "MEMORY.md")
    raw = _read_file(file_path)
    if not raw:
        return {
            "content": "",
            "line_count": 0,
            "byte_count": 0,
            "was_line_truncated": False,
            "was_byte_truncated": False,
        }
    # The store returns decoded text, so the entrypoint is always UTF-8 here.
    encoding = "utf-8"
    byte_count = len(raw.encode(encoding))
    lines = raw.split("\n")
    was_line_truncated = len(lines) > 200
    if was_line_truncated:
        # Hard cap on number of lines to keep the prompt bounded
        lines = lines[:200]
    content = "\n".join(lines)
    encoded = content.encode(encoding)
    was_byte_truncated = len(encoded) > 25_000
    if was_byte_truncated:
        truncated = encoded[:25_000]
        # Roll back to the last whole line so we never cut mid-line
        newline_index = truncated.rfind(b"\n")
        if newline_index > 0:
            truncated = truncated[:newline_index]
        content = truncated.decode(encoding)
    return {
        "content": content,
        "line_count": len(lines),
        "byte_count": byte_count,
        "was_line_truncated": was_line_truncated,
        "was_byte_truncated": was_byte_truncated,
    }


def write_entrypoint(memory_dir: str, content: str) -> None:
    """Persist entrypoint content to MEMORY.md through the active store."""
    file_path = join_storage_path(memory_dir, "MEMORY.md")
    _write_file(file_path, content)
