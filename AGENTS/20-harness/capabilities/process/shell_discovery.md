# `harness/encre/capabilities/process/shell_discovery.py`

**Purpose** — Live host shell discovery and dialect launch helpers.  Available shells, executable paths and the default shell are probed from the running OS (`PATH`, `/etc/shells`, `SHELL`/`COMSPEC`, environment-derived install roots); `_SHELL_SPECS` only describes dialect flags/marker syntax and never makes an absent executable available.  No static fallback chain or hardcoded path list exists.

| Field | Value |
|---|---|
| Package | `encre.capabilities.process` |
| Size | 400 lines |
| Tag | — |
| `__all__` | — |
| Source | [shell_discovery.py](../../../../harness/encre/capabilities/process/shell_discovery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `discover_shells` | function | `def discover_shells() -> list[dict[str, Any]]` | Probe the live host and return available shells (`id`, `name`, `path`, `args`). | PUBLIC |
| `default_shell_name` | function | `def default_shell_name() -> str` | Return the host-discovered preferred shell (`SHELL`/`COMSPEC` when present, else first probed shell; `""` when none). | PUBLIC |
| `default_shell_path` | function | `def default_shell_path() -> str` | Return the executable path of the discovered default shell, or `""`. | PUBLIC |
| `shell_executable` | function | `def shell_executable(name: str) -> str \| None` | Probe the host for a shell name/path and return its executable path. | PUBLIC |
| `shell_available` | function | `def shell_available(name: str) -> bool` | Return True when probing finds an executable. | PUBLIC |
| `resolve_shell` | function | `def resolve_shell(terminal: str) -> str` | Resolve `auto`/explicit selector against probed availability; returns `""` when unavailable (no silent fallback). | PUBLIC |
| `shell_launch_argv` | function | `def shell_launch_argv(terminal: str) -> list[str]` | Build interactive launch argv from the probed executable plus dialect flags. | PUBLIC |
| `shell_one_shot_argv` | function | `def shell_one_shot_argv(terminal: str, command: str) -> list[str] \| None` | Build one-shot command argv from the probed executable plus dialect flags. | PUBLIC |
| `marker_cmd` | function | `def marker_cmd(terminal: str, marker: str) -> str` | Return the shell command that prints *marker* (plus exit code) using the probed dialect. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_ShellSpec`, `_SHELL_SPECS`, `_system_shell_paths`, `_probe_search_dirs`, `_probe_search_path`, `_spec_for`, `_probe_spec`

## Module constants

| Name | Value |
|---|---|
| `_SHELL_SPECS` | tuple of dialect metadata entries (availability still probed per call) |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `discover_shells` | `def discover_shells() -> list[dict[str, Any]]` | Enumerate probed shells, deduplicated by real path, plus OS-declared shells from `/etc/shells`. | PUBLIC |
| `default_shell_name` | `def default_shell_name() -> str` | Resolve preferred shell from `SHELL`/`COMSPEC` only when present, else first probed shell. | PUBLIC |
| `default_shell_path` | `def default_shell_path() -> str` | Probed executable path for the default shell. | PUBLIC |
| `shell_executable` | `def shell_executable(name: str) -> str \| None` | Handle explicit paths, `auto`, dialect specs and raw PATH lookup. | PUBLIC |
| `shell_available` | `def shell_available(name: str) -> bool` | Boolean wrapper over `shell_executable`. | PUBLIC |
| `resolve_shell` | `def resolve_shell(terminal: str) -> str` | Return canonical dialect name or raw available selector; `""` when unavailable. | PUBLIC |
| `shell_launch_argv` | `def shell_launch_argv(terminal: str) -> list[str]` | Raise `FileNotFoundError` when no usable shell exists. | PUBLIC |
| `shell_one_shot_argv` | `def shell_one_shot_argv(terminal: str, command: str) -> list[str] \| None` | Return `None` when no usable shell exists. | PUBLIC |
| `marker_cmd` | `def marker_cmd(terminal: str, marker: str) -> str` | Fallback marker uses POSIX `echo {}` only for unknown-but-present executables. | PUBLIC |
