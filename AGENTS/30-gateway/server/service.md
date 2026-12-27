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

Do not import these across components: `_setup_logging`, `_write_pid`, `_remove_pid`, `_check_stale_pid`, `_shutdown`

## Module constants

| Name | Value |
|---|---|
| `ENCRE_DATA_DIR` | `Path(os.environ.get('ENCRE_DATA_DIR', Path.home() / '.dunimd' / 'encre'))` |
| `PID_FILE` | `ENCRE_DATA_DIR / 'encre.pid'` |
| `LOG_FILE` | `ENCRE_DATA_DIR / 'encre.log'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_setup_logging` | `def _setup_logging(log_level: str) -> None` | Point the root logger at the persistent log file and attach the harness loguru sink to the same file. | INTERNAL |
| `_write_pid` | `def _write_pid() -> None` | Publish this process's PID so operators and supervisors can find it. | INTERNAL |
| `_remove_pid` | `def _remove_pid() -> None` | Clear the PID file, tolerating both a missing file and I/O errors. | INTERNAL |
| `_check_stale_pid` | `def _check_stale_pid() -> None` | Drop a PID file left behind by a daemon that died without cleaning up. | INTERNAL |
| `_shutdown` | `def _shutdown(signum: int, _frame) -> None` | Signal handler that converts a stop request into loop termination. | INTERNAL |
| `run_service` | `def run_service(host: str='localhost', port: int=7110, config_file: str \| None=None, max_concurrent: int=20, log_level: str='INFO', tls: bool=False) -> None` | Run the Encre server as a detached background daemon. | PUBLIC |
| `main` | `def main() -> None` | CLI entry point for the daemon mode. | PUBLIC |
