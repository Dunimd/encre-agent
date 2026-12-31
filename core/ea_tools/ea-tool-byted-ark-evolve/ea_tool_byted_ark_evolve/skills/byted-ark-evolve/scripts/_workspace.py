#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""Resolve the Encre workspace root and data root for the evolution scripts.

Every script in this skill operates against one on-disk "workspace"
directory that holds the agent-authored files (``AGENTS.md``, ``SOUL.md``,
...) plus the persisted ``evolution-data/`` tree. Resolution order:

1. ``ENCRE_WORKSPACE`` environment variable — explicit override intended for
   CI and multi-tenant deployments (the same knob the harness uses).
2. The current working directory — the workspace root an Encre Agent session
   is mounted on.
"""

import os

#: Exported so operators can inspect or override the workspace lookup knob in
#: one place; mirrors the harness's own ``ENCRE_WORKSPACE`` variable.
ENV_VAR = "ENCRE_WORKSPACE"

#: Environment overrides (in priority order) and the default for the Encre
#: data root, mirroring the host data root.
_DATA_ENV_VARS = ("ENCRE_DATA_DIR", "ENCRE_HOME")
_DATA_FALLBACK = "~/.dunimd/encre"

#: Environment override for the transcript directory scanned by
#: ``scan-history.py``.
SESSIONS_ENV_VAR = "EVOLVE_SESSIONS_DIR"


def resolve_workspace_root() -> str:
    """Return the absolute path to the workspace root.

    ``ENCRE_WORKSPACE`` wins when set; otherwise the process working directory
    is used. Both are expanded and normalised so callers may pass ``~/...``
    style overrides.
    """
    override = os.environ.get(ENV_VAR, "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.abspath(os.getcwd())


def resolve_data_root() -> str:
    """Return the absolute path to the Encre data root.

    Priority: ``ENCRE_DATA_DIR``, then ``ENCRE_HOME``, then the product
    default ``~/.dunimd/encre``.
    """
    for name in _DATA_ENV_VARS:
        value = os.environ.get(name, "").strip()
        if value:
            return os.path.abspath(os.path.expanduser(value))
    return os.path.abspath(os.path.expanduser(_DATA_FALLBACK))


def resolve_sessions_dir() -> str:
    """Return the transcript directory scanned by ``scan-history.py``.

    ``EVOLVE_SESSIONS_DIR`` wins when set; otherwise ``<data root>/sessions``
    is used.
    """
    override = os.environ.get(SESSIONS_ENV_VAR, "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(resolve_data_root(), "sessions")


if __name__ == "__main__":
    # Diagnostic entry point: prints the resolved layout as JSON so an operator
    # can confirm which resolution branch was taken.
    import json

    print(
        json.dumps(
            {
                "workspace_root": resolve_workspace_root(),
                "data_root": resolve_data_root(),
                "sessions_dir": resolve_sessions_dir(),
                "env_var": ENV_VAR,
            },
            indent=2,
        )
    )
