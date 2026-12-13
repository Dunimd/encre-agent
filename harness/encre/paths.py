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

"""Single source of truth for the Encre on-disk data root.

This module is deliberately dependency-free: it sits **below** both
:mod:`encre.config` and :mod:`encre.config_store`, which would otherwise
form an import cycle (the store needs the data root, the config model
needs the store).

Every path under the data tree is built from here, so the root has exactly
one implementation.
"""

import os
from pathlib import Path

# Data directory root -- all Encre user data (config, sessions, memory,
# skills, logs) lives under this single tree.  The default is the product's
# conventional location; the product may override it programmatically with
# :func:`set_data_root` (multi-instance, tests, embedded hosts) or through
# ``ENCRE_DATA_DIR`` (containers / CI).  This module never writes by itself.
_DATA_DIR = Path("~/.dunimd/encre").expanduser()
_DATA_DIR_ENV_VAR = "ENCRE_DATA_DIR"
#: Root injected by the host product; ``None`` means "not configured".
_INJECTED_ROOT: Path | None = None


def set_data_root(root: str | Path | None) -> None:
    """Set (or clear) the process-wide data root.

    The harness itself never persists anything unless the host asks for it;
    the product calls this once at startup with its own data directory.  An
    explicit value wins over ``ENCRE_DATA_DIR`` so embedded hosts can pin the
    tree without mutating the environment.

    Args:
        root: Absolute or ``~``-relative path, or ``None`` to fall back to
            the environment variable and then the built-in default.
    """
    global _INJECTED_ROOT
    _INJECTED_ROOT = Path(root).expanduser() if root is not None else None


def data_root() -> Path:
    """Return the resolved data root without creating it."""
    if _INJECTED_ROOT is not None:
        return _INJECTED_ROOT
    env = os.environ.get(_DATA_DIR_ENV_VAR)
    return Path(env).expanduser() if env else _DATA_DIR


def get_data_dir(*parts: str, ensure: bool = True) -> Path:
    """Return a path inside the Encre data directory (``~/.dunimd/encre``).

    This is the **single** entry point for resolving anything under the
    data tree.  Callers must not join fragments by hand.

    Args:
        *parts: Path fragments appended to the data root, e.g.
            ``get_data_dir("sessions", session_id)``.
        ensure: Create the resulting directory (default).  Pass ``False``
            for pure path computation.

    Returns:
        The resolved :class:`pathlib.Path`.  Precedence for the root is
        :func:`set_data_root`, then ``ENCRE_DATA_DIR``, then the default.
    """
    path = data_root().joinpath(*parts) if parts else data_root()
    if ensure:
        path.mkdir(parents=True, exist_ok=True)
    return path
