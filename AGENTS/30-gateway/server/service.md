# `core/encre_agent/server/service.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 289 lines |
| Tag | — |
| `__all__` | — |
| Source | [service.py](../../../core/encre_agent/server/service.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `run_service` | function | `def run_service(host: str='localhost', port: int=7110, config_file: str \| None=None, max_concurrent: int=20, log_level: str='INFO', tls: bool=False) -> None` | Run the Encre server as a detached background daemon. | PUBLIC |
| `main` | function | `def main() -> None` | CLI entry point for the daemon mode. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_pid_file`, `_setup_logging`, `_write_pid`, `_remove_pid`, `_check_stale_pid`, `_shutdown`

## Path ownership

Data root, log file and PID path resolve through `encre_agent.paths`
(`data_root()`, `get_data_dir()`, `get_log_file()`), the single product path
source; this module defines no duplicate path constants.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_setup_logging` | `def _setup_logging(log_level: str) -> None` | Configure the single canonical logging pipeline (stderr + rotating <data_root>/encre.log, stdlib interception, native sink) via encre.logging_config.setup_logging. | INTERNAL |
| `_write_pid` | `def _write_pid() -> None` | Publish this process's PID so operators and supervisors can find it. | INTERNAL |
| `_remove_pid` | `def _remove_pid() -> None` | Clear the PID file, tolerating both a missing file and I/O errors. | INTERNAL |
| `_check_stale_pid` | `def _check_stale_pid() -> None` | Drop a PID file left behind by a daemon that died without cleaning up. | INTERNAL |
| `_shutdown` | `def _shutdown(signum: int, _frame) -> None` | Signal handler that converts a stop request into loop termination. | INTERNAL |
| `run_service` | `def run_service(host: str='localhost', port: int=7110, config_file: str \| None=None, max_concurrent: int=20, log_level: str='INFO', tls: bool=False) -> None` | Run the Encre server as a detached background daemon. | PUBLIC |
| `main` | `def main() -> None` | CLI entry point for the daemon mode. | PUBLIC |
