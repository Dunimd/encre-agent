#!/usr/bin/env python3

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
import sys
from typing import Any
from encre.logging_config import get_logger

logger = get_logger("encre.memdir.consolidation")


#: Gray-zone confidence band: below this a node is already considered
#: fading, above it already believed; the band in between is undecidable
#: by the per-turn math alone.
GRAY_ZONE_LO = 0.45


GRAY_ZONE_HI = 0.60


#: OS-managed directories file-awareness (Recent shortcut metadata) must never
#: inspect.  User data directories stay observable; the user can edit the list.
def _default_env_file_excludes() -> list[str]:
    if sys.platform == "win32":
        system_root = os.environ.get("SystemRoot") or r"C:\Windows"
        program_files = os.environ.get("ProgramFiles") or r"C:\Program Files"
        program_files_x86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
        program_data = os.environ.get("ProgramData") or r"C:\ProgramData"
        return [system_root, program_files, program_files_x86, program_data]
    if sys.platform == "darwin":
        return ["/System", "/Library", "/Applications", "/private", "/usr", "/bin", "/sbin"]
    return [
        "/bin",
        "/boot",
        "/dev",
        "/etc",
        "/lib",
        "/lib64",
        "/proc",
        "/run",
        "/sbin",
        "/sys",
        "/usr",
        "/var",
    ]


_DEFAULT_ENV_FILE_EXCLUDES: list[str] = _default_env_file_excludes()


#: Defaults for the shared evolution config.  Autonomy, consolidation consolidation
#: and proactive reports share one switch, one quiet window and one budget;
#: ``autonomy_quiet_start`` is also the periodic consolidation floor.
_EVOLUTION_DEFAULTS: dict[str, Any] = {
    "env_app_scan": False,
    "env_file_scan": False,
    "env_file_exclude_paths": list(_DEFAULT_ENV_FILE_EXCLUDES),
    # Proactive autonomy governor (hot-read by evolution/proactive.py).
    "autonomy_enabled": True,
    "autonomy_daily_budget": 6,
    "autonomy_quiet_start": 0,
    "autonomy_quiet_end": 7,
    "autonomy_idle_after": 1800.0,
    "autonomy_max_turns": 8,
    "autonomy_tick": 600.0,
    "autonomy_watch_interval": 1800.0,
    # Explicit model overrides: ``decision_model`` handles judgment calls
    # (memory arbitration, task decomposition); ``execution_model`` runs
    # autonomous tasks, memory grooming and background execution.
    "decision_model": "",
    "execution_model": "",
    # Consolidation/autonomy tool gate: "readonly" | "write"; destructive tools
    # are always refused regardless of this mode.
    "autonomy_tool_mode": "readonly",
    "autonomy_tool_budget": 24,
    # Consolidation runs whenever the machine is idle and the interval has
    # elapsed, with the periodic floor at ``autonomy_quiet_start``.
    "consolidation_interval_hours": 6,
}


#: Confidence histogram bands the growth surface renders.
_CONF_BANDS: tuple[tuple[str, float, float], ...] = (
    ("fading", 0.0, 0.45),
    ("gray", 0.45, 0.60),
    ("established", 0.60, 0.80),
    ("solid", 0.80, 1.01),
)


#: Window the belief-flow projection covers (local calendar days).
_BELIEF_FLOW_DAYS = 14


#: Cap on the evolution tree payload: only the most recent entries are
#: shipped, so a decade-old corpus can never bloat the settings surface.
_EVOLUTION_TREE_MAX_NODES = 200
