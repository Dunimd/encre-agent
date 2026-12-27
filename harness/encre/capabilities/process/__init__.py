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

"""Process capability seam.

Single implementation for every subprocess power in Encre:
- spawning with window suppression (:mod:`encre.capabilities.process.spawn`)
- background shells (:class:`BackgroundShellManager`)
- persistent terminals (:class:`TerminalSessionManager`)
- path sandboxing + Rust-owned process confinement
  (:mod:`encre.capabilities.process.sandbox`)

OS-level confinement for model-driven shells lives in the Rust core
(``SandboxSession``); :func:`spawn_confined` is the only sanctioned entry.
The Rust ``permission_check`` call path is unaffected: permission
decisions happen in the tools layer before reaching this seam.
"""

from __future__ import annotations

from encre.capabilities.process.sandbox import (
    ConfinedProcess,
    get_sandbox_root,
    get_session_files_dir,
    remap_path,
    remap_tool_path,
    spawn_confined,
    spawn_confined_shell,
    spawn_plain,
)
from encre.capabilities.process.shell_manager import BackgroundShellManager
from encre.capabilities.process.spawn import (
    CREATE_NEW_PROCESS_GROUP,
    DEVNULL,
    PIPE,
    STDOUT,
    OneshotResult,
    TimeoutExpired,
    create_popen,
    create_subprocess_exec,
    create_subprocess_run,
    create_subprocess_shell,
    hidden_subprocess_kwargs,
    kill_process_tree,
    kill_tree,
    pid_exists,
    read_process_cmdline,
    run_oneshot,
    run_oneshot_text,
    windows_hide_flags,
)
from encre.capabilities.process.terminal_manager import (
    SHELL_LAUNCH,
    TerminalSessionManager,
    default_shell_argv,
    default_shell_name,
    marker_cmd,
)

__all__ = [
    "CREATE_NEW_PROCESS_GROUP",
    "DEVNULL",
    "PIPE",
    "SHELL_LAUNCH",
    "STDOUT",
    "TimeoutExpired",
    "BackgroundShellManager",
    "ConfinedProcess",
    "OneshotResult",
    "TerminalSessionManager",
    "default_shell_argv",
    "default_shell_name",
    "create_popen",
    "create_subprocess_exec",
    "create_subprocess_run",
    "create_subprocess_shell",
    "get_sandbox_root",
    "get_session_files_dir",
    "hidden_subprocess_kwargs",
    "kill_process_tree",
    "kill_tree",
    "marker_cmd",
    "pid_exists",
    "read_process_cmdline",
    "remap_path",
    "remap_tool_path",
    "run_oneshot",
    "run_oneshot_text",
    "windows_hide_flags",
    "spawn_plain",
    "spawn_confined",
    "spawn_confined_shell",
]
