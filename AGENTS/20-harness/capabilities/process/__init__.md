# `harness/encre/capabilities/process/__init__.py`

**Purpose** — Process capability seam.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 109 lines |
| Tag | — |
| `__all__` | CREATE_NEW_PROCESS_GROUP, DEVNULL, PIPE, SHELL_LAUNCH, STDOUT, TimeoutExpired, BackgroundShellManager, ConfinedProcess, OneshotResult, TerminalSessionManager, default_shell_argv, default_shell_name, create_popen, create_subprocess_exec, create_subprocess_run, create_subprocess_shell, get_sandbox_root, get_session_files_dir, hidden_subprocess_kwargs, kill_process_tree, kill_tree, marker_cmd, pid_exists, remap_path, remap_tool_path, run_oneshot, run_oneshot_text, spawn_plain, spawn_confined, spawn_confined_shell |
| Source | [__init__.py](../../../../harness/encre/capabilities/process/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._

## Flagship hardening (2026-12-27)

- Exports `read_process_cmdline` alongside `pid_exists`.
