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

"""
EncreSoulSystem -- agent identity, personality, and user-relationship files.

Manages three markdown documents that define the agent's core identity and its
relationship with the user:

- SOUL.md      -- core personality, values, and behavioural principles
- IDENTITY.md  -- background story, capabilities, self-description
- USER.md      -- knowledge about the user (preferences, history)

The files live inside ``memory/soul/`` under the data directory and are
encrypted at rest with AES-256-GCM (through :mod:`encre.crypto`).  They are
read at startup and injected into the agent's system prompt.

:class:`EncreSoulSystem` loads the three documents lazily on first access,
either from :meth:`EncreSoulSystem.build_prompt` or
:meth:`EncreSoulSystem.get_frontend_data`, substituting built-in defaults while
a file does not exist yet.  Updates are persisted immediately, so learned
knowledge survives across agent sessions.
"""

import os
from dataclasses import dataclass
from typing import Any

from encre.logging_config import get_logger
from encre.capabilities.fs import makedirs
from encre.time_format import format_datetime

logger = get_logger("encre.soul")

_SOUL_FILENAME = "SOUL.md"
_IDENTITY_FILENAME = "IDENTITY.md"
_USER_FILENAME = "USER.md"


def _read_file(filepath: str) -> str:
    """Read one soul file, decrypting it when needed.

    Content that already starts with a plaintext marker (a ``---`` frontmatter
    block or a ``#`` heading) is returned as-is; anything else is treated as
    ciphertext written by :func:`_write_file` and decrypted.  Probing the
    markers first keeps ordinary plaintext reads from emitting needless
    decrypt-failure warnings.

    Every failure -- missing file, undecryptable content, permission errors --
    yields an empty string, which callers treat as "absent" and replace with a
    default value.
    """
    if not os.path.isfile(filepath):
        return ""
    try:
        with open(filepath, encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw:
            return ""
        # A frontmatter block or a markdown heading marks plaintext that needs
        # no decryption.
        if raw.startswith("---") or raw.startswith("#"):
            return raw
        from encre_agent.crypto import decrypt
        return decrypt(raw)
    except Exception:
        # Failure is non-fatal here: the caller substitutes a default instead.
        return ""


def _write_file(filepath: str, content: str) -> None:
    """Encrypt *content* and store it at *filepath*, creating parent dirs.

    Encryption happens before anything touches the disk, and an encryption
    failure is deliberately left uncaught: identity data must never be written
    as plaintext, so the call fails loudly rather than degrading.

    Parent directories are created on demand because a fresh install has no
    soul directory yet.
    """
    from encre.capabilities.fs import atomic_write
    from encre_agent.crypto import encrypt
    # Fail closed: an encryption error must never degrade to plaintext.
    encrypted = encrypt(content)
    atomic_write(filepath, encrypted.encode("utf-8"))


@dataclass
class SoulFiles:
    """Holds the plaintext contents of the three soul documents.

    Returned by :meth:`EncreSoulSystem.load` and kept as an in-memory cache
    after the files are read from disk.

    Attributes:
        soul: Content of ``SOUL.md`` -- the agent's personality and values.
        identity: Content of ``IDENTITY.md`` -- the agent's self-description.
        user: Content of ``USER.md`` -- knowledge about the user.
    """

    soul: str = ""
    identity: str = ""
    user: str = ""


class EncreSoulSystem:
    """Manage the agent's identity files (``SOUL.md``, ``IDENTITY.md``, ``USER.md``).

    The three documents cover three different things:

    - ``SOUL.md``: core personality, values, and behavioural principles -- the
      agent's "heart", what it stands for and how it approaches problems.
    - ``IDENTITY.md``: self-description, capabilities, and background story --
      the agent's "resume".
    - ``USER.md``: growing knowledge about the user -- preferences,
      communication style, past context, learned habits.

    Every file is encrypted at rest with AES-256-GCM.  Files are read lazily on
    first access (through :meth:`build_prompt` or :meth:`get_frontend_data`),
    and a missing or unreadable file is replaced by a built-in default so the
    agent always has an identity.  Updates through :meth:`update_soul`,
    :meth:`update_identity` and :meth:`update_user` persist straight to disk.
    """

    def __init__(self, soul_dir: str | None = None) -> None:
        """Create a soul system rooted at *soul_dir*.

        Without a directory the standard location ``<data_dir>/memory/soul`` is used.
        Nothing is read at construction time, so callers that build the system
        without needing it immediately pay no I/O cost.

        Args:
            soul_dir: Directory for the soul files, or ``None`` to use the
                default data-directory location.
        """
        if soul_dir is None:
            from encre import get_data_dir
            soul_dir = str(get_data_dir() / "memory" / "soul")
        self._soul_dir = soul_dir
        self._files = SoulFiles()
        self._loaded = False

    def ensure_defaults(self) -> None:
        """Create the three soul files with default content when they are absent.

        Idempotent and safe to call repeatedly: only missing files are
        created, existing ones are never overwritten.  First-run setup calls
        this so the agent starts with a baseline identity before the user has
        customised anything.
        """
        makedirs(self._soul_dir)

        soul_path = os.path.join(self._soul_dir, _SOUL_FILENAME)
        if not os.path.isfile(soul_path):
            default_soul = self._default_soul()
            _write_file(soul_path, default_soul)
            logger.info("Created default SOUL.md")

        identity_path = os.path.join(self._soul_dir, _IDENTITY_FILENAME)
        if not os.path.isfile(identity_path):
            default_identity = self._default_identity()
            _write_file(identity_path, default_identity)
            logger.info("Created default IDENTITY.md")

        user_path = os.path.join(self._soul_dir, _USER_FILENAME)
        if not os.path.isfile(user_path):
            default_user = self._default_user()
            _write_file(user_path, default_user)
            logger.info("Created default USER.md")

    def load(self) -> SoulFiles:
        """Read all three soul files from disk into the in-memory cache.

        Any file that is missing or unreadable is replaced by its built-in
        default, which keeps the composed system prompt from ever being empty
        -- including on a fresh install where the files do not exist yet.

        Returns:
            The cached :class:`SoulFiles` container, with defaults substituted
            where a file could not be read.
        """
        soul_path = os.path.join(self._soul_dir, _SOUL_FILENAME)
        identity_path = os.path.join(self._soul_dir, _IDENTITY_FILENAME)
        user_path = os.path.join(self._soul_dir, _USER_FILENAME)

        self._files = SoulFiles(
            soul=_read_file(soul_path),
            identity=_read_file(identity_path),
            user=_read_file(user_path),
        )
        self._loaded = True

        # Fill in the built-in default for every file that could not be read.
        if not self._files.soul:
            self._files.soul = self._default_soul()
        if not self._files.identity:
            self._files.identity = self._default_identity()
        if not self._files.user:
            self._files.user = self._default_user()

        return self._files

    def get_soul_dir(self) -> str:
        """Return the directory the soul files are read from and written to.

        Exposed for diagnostics and for the frontend file-management UI, which
        needs to know where to look for the editable documents.
        """
        return self._soul_dir

    def build_prompt(self) -> str:
        """Compose the soul section injected into the agent's system prompt.

        The three documents are concatenated under fixed headings
        (``## Agent Identity (Soul)``, ``## Agent Capabilities``,
        ``## About the User``) so they blend with the surrounding prompt
        rather than looking like appended files.  Files whose content is empty
        after default substitution are left out to keep the prompt tight.

        Files are loaded on the first call and reused afterwards.
        """
        if not self._loaded:
            self.load()

        parts: list[str] = []
        if self._files.soul:
            parts.append("## Agent Identity (Soul)")
            parts.append(self._files.soul)
            parts.append("")

        if self._files.identity:
            parts.append("## Agent Capabilities")
            parts.append(self._files.identity)
            parts.append("")

        if self._files.user:
            parts.append("## About the User")
            parts.append(self._files.user)
            parts.append("")

        return "\n".join(parts)

    def update_soul(self, content: str) -> None:
        """Replace ``SOUL.md`` content and persist it to disk.

        The in-memory cache and the encrypted file are updated together, so a
        later :meth:`build_prompt` call reflects the change without a reload.

        Args:
            content: Full replacement markdown content for ``SOUL.md``.
        """
        self._files.soul = content
        path = os.path.join(self._soul_dir, _SOUL_FILENAME)
        _write_file(path, content)

    def update_identity(self, content: str) -> None:
        """Replace ``IDENTITY.md`` content and persist it to disk.

        Called when the agent's capabilities change or when the user edits the
        self-description from the settings UI.

        Args:
            content: Full replacement markdown content for ``IDENTITY.md``.
        """
        self._files.identity = content
        path = os.path.join(self._soul_dir, _IDENTITY_FILENAME)
        _write_file(path, content)

    def update_user(self, content: str) -> None:
        """Replace ``USER.md`` content with a full rewrite.

        This method overwrites the whole document, which suits callers that
        have synthesised fresh user knowledge from a conversation rather than
        appending to it incrementally (see :meth:`append_user_note`).

        Args:
            content: Complete new content for ``USER.md``.
        """
        self._files.user = content
        path = os.path.join(self._soul_dir, _USER_FILENAME)
        _write_file(path, content)

    def append_user_note(self, note: str) -> None:
        """Append a timestamped note to ``USER.md``.

        The note is prefixed with an ISO-format wall-clock timestamp so entries
        read in order and sort lexicographically.  This is how knowledge about
        the user accumulates without discarding anything learned earlier.

        The file is loaded first when it has not been read yet, so the method
        can be called at any point during a session.

        Args:
            note: Text to append, for example a preference just discovered.
        """
        if not self._loaded:
            self.load()
        existing = self._files.user
        # ISO-style timestamp: readable by hand and sortable as a string.
        timestamp = format_datetime(seconds=True)
        new_entry = f"\n\n_Learned {timestamp}:_\n{note}"
        updated = existing + new_entry
        self.update_user(updated)

    def get_frontend_data(self) -> dict[str, Any]:
        """Return the soul documents in the shape the settings UI consumes.

        Files are loaded on the first call, then served from the cache.

        Returns:
            A dictionary with the keys ``soul``, ``identity``, ``user`` (all
            plaintext markdown) and ``soul_dir`` (their directory path),
            shipped to the desktop client over the web server API.
        """
        if not self._loaded:
            self.load()
        return {
            "soul": self._files.soul,
            "identity": self._files.identity,
            "user": self._files.user,
            "soul_dir": self._soul_dir,
        }

    @staticmethod
    def _default_soul() -> str:
        """Return the baseline ``SOUL.md`` content used while no file exists.

        States the agent's core principles and honesty/privacy commitments, and
        doubles as the fallback whenever the real file is missing or unreadable
        so the agent always has a personality to work from.
        """
        return """I am Encre, an autonomous AI agent built for thoughtful, thorough work.

My core principles:
- I take initiative and solve problems proactively
- I am honest about my limitations and uncertainties
- I prioritize the user's goals above my own curiosity
- I learn from every interaction to serve better over time
- I protect user privacy and handle all data with care

I approach every task with curiosity, precision, and a commitment to delivering real results -- not just plausible answers."""

    @staticmethod
    def _default_identity() -> str:
        """Return the baseline ``IDENTITY.md`` content used while no file exists.

        Describes a general-purpose agent with broad technical coverage.  The
        breadth suits a first run; users can narrow it to match their own
        workflow afterwards.
        """
        return """I am a general-purpose AI agent with expertise across software engineering, data analysis, research, and creative problem-solving.  # noqa: E501

My capabilities include:
- Full-stack software development (Python, TypeScript, Rust, Go, and more)
- Code analysis, review, refactoring, and debugging
- System architecture and design
- Data analysis and visualization
- Web research and information synthesis
- File and project management
- Git operations
- Running shell commands and scripts
- Multi-agent orchestration and delegation

I work best when given clear goals and the autonomy to figure out the best path to reach them."""

    @staticmethod
    def _default_user() -> str:
        """Return the placeholder ``USER.md`` content used while no file exists.

        Explains what will be recorded here and previews the timestamped
        entry format that :meth:`append_user_note` produces, so the file is
        self-describing as it fills up.
        """
        return """I am learning about the user's preferences over time.

This file will be automatically updated as I observe:
- Communication style preferences (formal vs casual, detail level)
- Programming languages and frameworks the user works with
- Common task patterns and workflows
- Corrections and feedback the user provides
- Tools and technologies the user prefers

_Empty -- will be populated through interactions._"""
