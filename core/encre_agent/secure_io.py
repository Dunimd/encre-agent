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

"""Encrypted-at-rest file I/O -- the single write channel for data-tree files.

Every file under the data directory that carries user data must be written
through these helpers so it lands on disk as AES-256-GCM ciphertext.

Design
======
* **Write always encrypts.**  ``write_text`` / ``write_json`` / ``write_bytes``
  never store plaintext.
* **Read is tolerant.**  AES-GCM carries an authentication tag, so a value
  that is not ours fails to decrypt with overwhelming probability.  When that
  happens the raw text is returned unchanged, which keeps data written as
  plaintext readable; the next write re-encrypts it.
* **Writes are atomic.**  Every disk primitive (atomic replace, append,
  reads) is delegated to :mod:`encre.capabilities.fs`, the project's single
  filesystem seam; this module only owns the encryption layer.
"""

import json as _json
from typing import Any

from encre.logging_config import get_logger
from encre.capabilities.fs import (
    atomic_write,
    open_append,
    read_bytes as _fs_read_bytes,
    read_text as _fs_read_text,
)

__all__ = [
    "append_jsonl",
    "is_encrypted",
    "read_bytes",
    "read_json",
    "read_jsonl",
    "read_text",
    "write_bytes",
    "write_json",
    "write_text",
]

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers: tolerant decryption
# ---------------------------------------------------------------------------

def _decrypt_or_none(raw: str) -> str | None:
    """Attempt to decrypt *raw*, returning ``None`` when it is not ours.

    Empty input and any decryption failure (wrong key, plaintext value,
    truncated blob) both yield ``None``, which callers treat as "read the
    value as-is".
    """
    if not raw:
        return None
    try:
        from encre_agent.crypto import decrypt

        return decrypt(raw)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def is_encrypted(raw: str) -> bool:
    """Report whether *raw* decrypts cleanly under the active master key.

    Empty input is not considered encrypted, and any decryption failure is
    treated as plaintext.
    """
    return bool(raw) and _decrypt_or_none(raw.strip()) is not None


def read_text(path: Any, *, encoding: str = "utf-8", default: str = "") -> str:
    """Read *path*, decrypting the content when it is stored as ciphertext.

    Args:
        path: File to read.
        encoding: Text decoding used for the raw bytes on disk.
        default: Value returned when the file is missing or unreadable.

    Returns:
        The decrypted text, or the raw text unchanged when decryption fails
        (which is how a plaintext value stays readable), or *default* when the
        file cannot be read at all.
    """
    try:
        raw = _fs_read_text(path, encoding=encoding)
    except OSError:
        return default
    if not raw:
        return raw
    plain = _decrypt_or_none(raw.strip())
    return plain if plain is not None else raw


def write_text(path: Any, content: str, *, encoding: str = "utf-8") -> None:
    """Encrypt *content* and store the ciphertext atomically at *path*.

    Args:
        path: Destination file.
        content: Clear text to encrypt; never written in plaintext.
        encoding: Text encoding used when the ciphertext is serialized to disk.
    """
    from encre_agent.crypto import encrypt

    atomic_write(path, encrypt(content).encode(encoding))


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------

def read_json(path: Any, *, default: Any = None) -> Any:
    """Read and parse a JSON file, decrypting its content first when needed.

    Returns *default* when the file is missing, cannot be decrypted, or does
    not contain valid JSON.
    """
    text = read_text(path, default=None)  # type: ignore[arg-type]
    if text is None:
        return default
    try:
        return _json.loads(text)
    except (ValueError, TypeError):
        return default


def write_json(path: Any, data: Any, *, indent: int = 2) -> None:
    """Serialise *data* to JSON, encrypt it, and store it atomically at *path*.

    Args:
        path: Destination file.
        data: JSON-serialisable value to persist.
        indent: Whitespace indentation of the serialised document.
    """
    write_text(path, _json.dumps(data, ensure_ascii=False, indent=indent))


# ---------------------------------------------------------------------------
# Raw byte helpers (packed ``nonce || ciphertext || tag`` format)
# ---------------------------------------------------------------------------

def read_bytes(path: Any, *, default: bytes | None = None) -> bytes | None:
    """Read *path* as bytes, decrypting when it holds our packed ciphertext.

    Unlike the text helpers this returns *default* for an unreadable file and
    the untouched bytes when decryption fails, so callers can distinguish a
    missing file from a plaintext payload.
    """
    from encre_agent.crypto import decrypt_raw

    try:
        raw = _fs_read_bytes(path)
    except OSError:
        return default
    if not raw:
        return raw
    try:
        return decrypt_raw(raw)
    except Exception:
        return raw


def write_bytes(path: Any, data: bytes) -> None:
    """Encrypt *data* and store the packed ciphertext atomically at *path*."""
    from encre_agent.crypto import encrypt_raw

    atomic_write(path, encrypt_raw(data))


# ---------------------------------------------------------------------------
# JSON Lines: each line is its own independently encrypted record
# ---------------------------------------------------------------------------

def append_jsonl(path: Any, record: Any) -> None:
    """Append *record* as one encrypted JSON line to *path*.

    Every record is encrypted separately, so a partially written file remains
    readable line by line and a single corrupted line does not invalidate the
    rest of the log.
    """
    from encre_agent.crypto import encrypt

    line = encrypt(_json.dumps(record, ensure_ascii=False))
    with open_append(path, encoding="utf-8", newline="") as fh:
        fh.write(line + "\n")


def read_jsonl(path: Any) -> list[Any]:
    """Parse a JSONL file whose individual records may each be encrypted.

    Lines that fail to decrypt are read as-is, and lines that are not valid
    JSON are skipped; an unreadable file yields an empty list.
    """
    try:
        raw = _fs_read_text(path, encoding="utf-8")
    except OSError:
        return []
    out: list[Any] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        plain = _decrypt_or_none(line)
        text = plain if plain is not None else line
        try:
            out.append(_json.loads(text))
        except (ValueError, TypeError):
            continue
    return out


def read_jsonl_lines(path: Any) -> list[str]:
    """Return the decrypted text of every record line in a JSONL file.

    Shares the per-line decryption contract of :func:`read_jsonl` but hands
    back the texts themselves rather than parsed objects, so a caller (such as
    the native ledger scanner) can run its own parser over them.  Blank lines
    are skipped, all other lines are kept even when they are not valid JSON,
    and an unreadable file yields an empty list.
    """
    try:
        raw = _fs_read_text(path, encoding="utf-8")
    except OSError:
        return []
    out: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        plain = _decrypt_or_none(line)
        out.append(plain if plain is not None else line)
    return out
