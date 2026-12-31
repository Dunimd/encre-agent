# `harness/encre/pluginapi/process.py`

**Purpose** — Sandbox-aware process capability SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 72 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 36 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [process.py](../../../harness/encre/pluginapi/process.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `BackgroundShellManager` | `encre.capabilities.process` |
| `CREATE_NEW_PROCESS_GROUP` | `encre.capabilities.process` |
| `ConfinedProcess` | `encre.capabilities.process` |
| `DEVNULL` | `encre.capabilities.process` |
| `OneshotResult` | `encre.capabilities.process` |
| `PIPE` | `encre.capabilities.process` |
| `STDOUT` | `encre.capabilities.process` |
| `TerminalSessionManager` | `encre.capabilities.process` |
| `TimeoutExpired` | `encre.capabilities.process` |
| `create_popen` | `encre.capabilities.process` |
| `create_subprocess_exec` | `encre.capabilities.process` |
| `create_subprocess_run` | `encre.capabilities.process` |
| `create_subprocess_shell` | `encre.capabilities.process` |
| `default_shell_name` | `encre.capabilities.process` |
| `default_shell_path` | `encre.capabilities.process` |
| `discover_shells` | `encre.capabilities.process` |
| `get_sandbox_root` | `encre.capabilities.process` |
| `get_session_files_dir` | `encre.capabilities.process` |
| `hidden_subprocess_kwargs` | `encre.capabilities.process` |
| `kill_process_tree` | `encre.capabilities.process` |
| `kill_tree` | `encre.capabilities.process` |
| `list_processes` | `encre.capabilities.process` |
| `marker_cmd` | `encre.capabilities.process` |
| `pid_exists` | `encre.capabilities.process` |
| `remap_path` | `encre.capabilities.process` |
| `remap_tool_path` | `encre.capabilities.process` |
| `resolve_shell` | `encre.capabilities.process` |
| `run_oneshot` | `encre.capabilities.process` |
| `run_oneshot_text` | `encre.capabilities.process` |
| `shell_available` | `encre.capabilities.process` |
| `shell_executable` | `encre.capabilities.process` |
| `shell_launch_argv` | `encre.capabilities.process` |
| `shell_one_shot_argv` | `encre.capabilities.process` |
| `spawn_confined` | `encre.capabilities.process` |
| `spawn_confined_shell` | `encre.capabilities.process` |
| `terminate_process_tree` | `encre.capabilities.process` |

## Notes

Also re-exports `BackgroundShellManager`, `TerminalSessionManager`,
`discover_shells`, `default_shell_name`, `default_shell_path`, `resolve_shell`
and `get_session_files_dir` from `encre.capabilities.process` for the built-in
terminal tool and product adapters.
