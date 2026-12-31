# `harness/encre/capabilities/process/__init__.py`

**Purpose** — Process capability seam.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 140 lines |
| Tag | — |
| `__all__` | CREATE_NEW_PROCESS_GROUP, DEVNULL, PIPE, STDOUT, TimeoutExpired, BackgroundShellManager, ConfinedProcess, OneshotResult, TerminalSessionManager, SandboxPosture, parse_sandbox_posture, resolve_sandbox_posture, default_shell_name, default_shell_path, discover_shells, create_popen, create_subprocess_exec, create_subprocess_run, create_subprocess_shell, get_sandbox_root, get_session_files_dir, hidden_subprocess_kwargs, kill_process_tree, kill_tree, list_background_shells, list_processes, marker_cmd, pid_exists, read_process_cmdline, read_process_start_time, remap_path, remap_tool_path, resolve_shell, run_oneshot, run_oneshot_text, shell_available, shell_executable, shell_launch_argv, shell_one_shot_argv, terminate_process_tree, windows_hide_flags, spawn_plain, spawn_confined, spawn_confined_shell |
| Source | [__init__.py](../../../../harness/encre/capabilities/process/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._

## Core hardening (2026-12-27)

- Exports `read_process_cmdline` and `read_process_start_time` alongside `pid_exists`; psutil-backed process inspection lives only in `spawn.py` (the capability seam owns its `device` grant), and product helpers delegate here.
- Exports `discover_shells`, `default_shell_path`, `list_processes`, `terminate_process_tree`, `shell_executable`, `shell_available`, `resolve_shell`, `shell_launch_argv` and `shell_one_shot_argv`; plugins consume them through `encre.pluginapi.process` and the product layer through `encre`, instead of hardcoding shell lists or importing low-level modules.
