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

"""Declarative description of the vendored ``agent-desktop`` artifact.

The plugin does not carry upstream **source code**.  GitHub Actions checks out
the pinned upstream tag, compiles one binary per platform/arch, and injects the
result into this package under ``_vendor/<platform-key>/`` together with a
generated ``_vendor/artifacts.json`` index.  This module is the single place
that knows:

* which upstream release the shipped binaries came from,
* which platform keys exist and what files each one contains,
* where the runtime looks for an installed copy,
* how a developer can bypass the packaged artifact during local work.

Nothing here performs I/O beyond reading the index file; the installer in
`ea_tool_computer_use._binary.installer` owns every mutation.

License note: ``agent-desktop`` is Apache-2.0 (Vercel Labs).  Redistributing
its compiled artifacts requires shipping the license text and retaining
attribution — see ``THIRD_PARTY.md`` in the package root and
``LICENSE.agent-desktop`` next to it.  Upstream is not modified, so no
"changed files" notice is needed.
"""

import json
import os
import platform as _platform
import sys
from pathlib import Path
from typing import Final

from encre.pluginapi.fs import read_text

#: Upstream project and the exact release the packaged binaries are built from.
#: Bumping these is a deliberate act: change the tag, then let CI rebuild and
#: re-generate ``_vendor/artifacts.json`` (it records the commit and hashes).
UPSTREAM_REPO: Final[str] = "https://github.com/vercel-labs/agent-desktop"
UPSTREAM_TAG: Final[str] = "v1.3.1"
UPSTREAM_VERSION: Final[str] = "1.3.1"
UPSTREAM_LICENSE: Final[str] = "Apache-2.0"

#: Environment variable naming a developer-provided executable.  When set, the
#: packaged binary is not required at all.
ENV_BINARY: Final[str] = "ENCRE_COMPUTER_BINARY"

#: Environment variable naming the runtime data directory, matching the
#: gateway's convention.
ENV_DATA_DIR: Final[str] = "ENCRE_DATA_DIR"

#: Directory inside the installed package that CI populates with the builds.
VENDOR_DIR: Final[str] = "_vendor"

#: Name of the CI-generated index file inside ``VENDOR_DIR``.
INDEX_NAME: Final[str] = "artifacts.json"

#: Files each platform build must contain, in ``_vendor/<key>/``.
#: The **first** entry is always the executable.
ARTIFACT_FILES: Final[dict[str, tuple[str, ...]]] = {
    "win32-x64": ("agent-desktop.exe",),
    "win32-arm64": ("agent-desktop.exe",),
    "darwin-x64": ("agent-desktop", "agent-desktop-macos-helper"),
    "darwin-arm64": ("agent-desktop", "agent-desktop-macos-helper"),
    "linux-x64": ("agent-desktop", "agent-desktop-linux-clipboard-owner"),
    "linux-arm64": ("agent-desktop", "agent-desktop-linux-clipboard-owner"),
}

#: Human-readable explanation shown when the host platform has no artifact.
_SUPPORTED_HINT: Final[str] = "agent-desktop ships builds for Windows 10 1809+, macOS 13+ and Ubuntu 24.04+ on x64 and arm64."


class UnsupportedPlatformError(RuntimeError):
    """Raised when the host platform has no vendored agent-desktop build."""


def platform_key(system: str | None = None, machine: str | None = None) -> str:
    """Return the ``<os>-<arch>`` key for this host (or the given pair).

    Args:
        system: Override for ``sys.platform`` (``win32``/``darwin``/``linux``).
        machine: Override for ``platform.machine()``.

    Returns:
        A key present in ``ARTIFACT_FILES``.

    Raises:
        UnsupportedPlatformError: The OS, the architecture, or the resulting
            combination has no upstream build.
    """
    system = (system or sys.platform).lower()
    machine = (machine or _platform.machine()).lower()

    if system.startswith("win"):
        os_key = "win32"
    elif system == "darwin":
        os_key = "darwin"
    elif system.startswith("linux"):
        os_key = "linux"
    else:
        raise UnsupportedPlatformError(f"computer-use has no agent-desktop build for {system}/{machine}. {_SUPPORTED_HINT}")

    if machine in ("amd64", "x86_64", "x64"):
        arch_key = "x64"
    elif machine in ("arm64", "aarch64"):
        arch_key = "arm64"
    else:
        raise UnsupportedPlatformError(f"computer-use has no agent-desktop build for {system}/{machine}. {_SUPPORTED_HINT}")

    key = f"{os_key}-{arch_key}"
    if key not in ARTIFACT_FILES:
        raise UnsupportedPlatformError(f"computer-use has no agent-desktop build for {key}. {_SUPPORTED_HINT}")
    return key


def vendor_root() -> Path:
    """Return the absolute path of the packaged ``_vendor`` directory."""
    return Path(__file__).resolve().parent.parent / VENDOR_DIR


def load_index() -> dict:
    """Read the CI-generated artifact index.

    Returns:
        The decoded index, or an empty dict when the package was built without
        vendored artifacts (a source checkout, or a wheel built without the CI
        step).  Callers must treat an empty mapping as "no packaged binary" and
        fall back to ``ENV_BINARY``.
    """
    path = vendor_root() / INDEX_NAME
    try:
        return json.loads(read_text(path))
    except (OSError, ValueError):
        return {}


def environment_binary() -> Path | None:
    """Return the override executable from ``ENV_BINARY``, if configured."""
    raw = os.environ.get(ENV_BINARY, "").strip()
    return Path(raw).expanduser() if raw else None


def data_root() -> Path:
    """Return the runtime data root, honouring ``ENV_DATA_DIR``.

    Falls back to ``~/.encre`` so a plugin used outside the gateway still has a
    stable, writable install location.
    """
    raw = os.environ.get(ENV_DATA_DIR, "").strip()
    root = Path(raw).expanduser() if raw else Path.home() / ".encre"
    return root


def install_root() -> Path:
    """Return the versioned install root for the current upstream release."""
    return data_root() / "tools" / "agent-desktop" / UPSTREAM_VERSION
