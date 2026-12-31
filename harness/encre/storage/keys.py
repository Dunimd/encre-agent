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

__doc__ = """Logical keys for the harness storage seam.

A key is a relative, ``/``-separated path inside the host-provided store.  The
harness never resolves it against a filesystem root and never creates files
from it directly: the injected :class:`~encre.contracts.ports.StorePort`
decides whether a key maps to an encrypted file under the product's data
directory, a database row, or an in-memory slot.
"""

import os

__all__ = ["join_storage_path", "storage_key"]

# Cross-platform safety: a logical key must stay representable as a plain
# relative path on every supported OS.  Windows reserves device names (also
# with an extension) and rejects these punctuation characters; control
# characters and trailing dots/spaces would create aliasing or injectable
# lines.  Rejecting them in the single key constructor keeps every store
# backend and filesystem implementation consistent.
_WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
_WINDOWS_INVALID_CHARS = frozenset('<>:"|?*')


def _validate_segment(segment: str) -> None:
    """Reject a logical key segment that is unsafe on a supported host."""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in segment):
        raise ValueError(
            f"storage key contains control characters: {segment!r}"
        )
    if any(ch in _WINDOWS_INVALID_CHARS for ch in segment):
        raise ValueError(
            f"storage key contains characters unsafe on Windows: {segment!r}"
        )
    if segment.endswith((" ", ".")):
        raise ValueError(
            f"storage key segment must not end with a space or dot: {segment!r}"
        )
    stem = segment.split(".", 1)[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise ValueError(
            f"storage key uses a reserved Windows device name: {segment!r}"
        )


def _is_absolute_text(text: str) -> bool:
    """True for POSIX-rooted or Windows drive-rooted paths."""
    return text.startswith("/") or (len(text) >= 2 and text[1] == ":")


def join_storage_path(base: str | os.PathLike[str], *parts: str | os.PathLike[str]) -> str:
    """Join a logical namespace or an explicit host-absolute path with *parts*.

    Logical bases are joined with :func:`storage_key`; explicit absolute paths
    (host-local bridge calls) keep their rooted form with ``/`` separators.
    """
    raw = os.fspath(base)
    text = (os.fsdecode(raw) if isinstance(raw, bytes) else str(raw)).replace("\\", "/")
    if _is_absolute_text(text):
        segments = [text.rstrip("/")]
        for part in parts:
            piece = os.fspath(part)
            piece_text = (os.fsdecode(piece) if isinstance(piece, bytes) else str(piece)).replace("\\", "/")
            segments.extend(s for s in piece_text.split("/") if s and s != ".")
        return "/".join(segments)
    return storage_key(text, *parts)


def storage_key(*parts: str | os.PathLike[str]) -> str:
    """Join *parts* into one canonical relative ``StorePort`` key.

    Empty segments are ignored.  Absolute paths, ``..`` segments, control
    characters, Windows-reserved device names, and cross-platform invalid
    filename characters are rejected so a caller cannot escape or alias the
    host storage namespace.

    Args:
        *parts: Logical namespace components such as ``"memory"``,
            ``"evolution"`` and ``"state.json"``.

    Returns:
        A ``/``-joined relative key, or ``""`` for the store root.

    Raises:
        ValueError: When a segment tries to escape the storage namespace.
    """
    segments: list[str] = []
    for part in parts:
        raw = os.fspath(part)
        if isinstance(raw, bytes):
            raw = os.fsdecode(raw)
        text = str(raw).replace("\\", "/")
        if not text or text == ".":
            continue
        drive_absolute = len(text) >= 2 and text[1] == ":"
        if text.startswith("/") or drive_absolute:
            raise ValueError(f"storage key must be relative: {text!r}")
        for segment in text.split("/"):
            if not segment or segment == ".":
                continue
            if segment == "..":
                raise ValueError(f"storage key must not contain '..': {text!r}")
            _validate_segment(segment)
            segments.append(segment)
    return "/".join(segments)
