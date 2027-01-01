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

__doc__ = """Process capability seam.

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


from encre.capabilities.process.sandbox import (
    ConfinedProcess,
    SandboxPosture,
    get_sandbox_root,
    get_session_files_dir,
    remap_path,
    remap_tool_path,
    parse_sandbox_posture,
    resolve_sandbox_posture,
    scrubbed_child_env,
    spawn_confined,
    spawn_confined_shell,
    spawn_plain,
)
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
    list_processes,
    pid_exists,
    read_process_cmdline,
    read_process_start_time,
    run_oneshot,
    run_oneshot_text,
    terminate_process_tree,
    windows_hide_flags,
)
from encre.capabilities.process.shell_manager import (
    BackgroundShellManager,
    list_background_shells,
)
from encre.capabilities.process.shell_discovery import (
    default_shell_name,
    default_shell_path,
    discover_shells,
    marker_cmd,
    resolve_shell,
    shell_available,
    shell_executable,
    shell_launch_argv,
    shell_one_shot_argv,
)
from encre.capabilities.process.terminal_manager import TerminalSessionManager

__all__ = [
    "CREATE_NEW_PROCESS_GROUP",
    "DEVNULL",
    "PIPE",
    "STDOUT",
    "TimeoutExpired",
    "BackgroundShellManager",
    "ConfinedProcess",
    "OneshotResult",
    "TerminalSessionManager",
    "default_shell_name",
    "default_shell_path",
    "discover_shells",
    "create_popen",
    "create_subprocess_exec",
    "create_subprocess_run",
    "create_subprocess_shell",
    "get_sandbox_root",
    "get_session_files_dir",
    "hidden_subprocess_kwargs",
    "kill_process_tree",
    "kill_tree",
    "list_background_shells",
    "list_processes",
    "marker_cmd",
    "pid_exists",
    "read_process_cmdline",
    "read_process_start_time",
    "remap_path",
    "remap_tool_path",
    "resolve_shell",
    "run_oneshot",
    "run_oneshot_text",
    "shell_available",
    "shell_executable",
    "shell_launch_argv",
    "shell_one_shot_argv",
    "terminate_process_tree",
    "windows_hide_flags",
    "spawn_plain",
    "spawn_confined",
    "spawn_confined_shell",
    "SandboxPosture",
    "parse_sandbox_posture",
    "resolve_sandbox_posture",
]
