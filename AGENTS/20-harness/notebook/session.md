# `harness/encre/notebook/session.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.notebook` |
| Size | 320 lines |
| Tag | — |
| `__all__` | — |
| Source | [session.py](../../../harness/encre/notebook/session.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreNotebookSession` | class | `class EncreNotebookSession` | A notebook-like session backed by an out-of-process Python kernel. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CellData`

## Classes

### `_CellData`

Visibility: **INTERNAL** · Internal per-cell state (code, output, status, timing).

| Field | Type | Default |
|---|---|---|
| `code` | `str` | `` |
| `cell_type` | `str` | `` |
| `output` | `str` | `''` |
| `error` | `str` | `''` |
| `status` | `str` | `'idle'` |
| `execution_time` | `float` | `0.0` |

### `EncreNotebookSession`

Visibility: **PUBLIC** · A notebook-like session backed by an out-of-process Python kernel.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(kernel_name: str='python3', safety: Any=None, telemetry: Any=None) -> None` | Create a fresh session (kernel lazily started on first execute). | PUBLIC |
| `_ensure_kernel` | `def _ensure_kernel() -> None` | Start the kernel subprocess if it is not already running. | INTERNAL |
| `create_cell` | `def create_cell(code: str, cell_type: str='code') -> str` | Create a new idle cell and return its id. | PUBLIC |
| `edit_cell` | `def edit_cell(cell_id: str, code: str) -> bool` | Replace a cell's code (resetting its output/status). | PUBLIC |
| `_arbitrate_cell` | `async def _arbitrate_cell(code: str) -> str` | Gate one cell through the unified permission engine. | INTERNAL |
| `_audit` | `def _audit(tool: str, effect: str, source: str) -> None` | Audit one notebook execution decision (telemetry + log line). | INTERNAL |
| `execute_cell` | `async def execute_cell(cell_id: str, timeout: int=60) -> dict[str, str \| float]` | Run one cell in the kernel; return its output/error/time. | PUBLIC |
| `execute_all` | `async def execute_all(timeout: int=300) -> list[dict[str, str \| float]]` | Execute every cell in order, returning per-cell results. | PUBLIC |
| `get_state` | `def get_state() -> dict` | Return a serialisable snapshot of the whole session. | PUBLIC |
| `get_output` | `def get_output(cell_id: str) -> str` | Return the last captured stdout for a cell. | PUBLIC |
| `get_error` | `def get_error(cell_id: str) -> str` | Return the last captured stderr/traceback for a cell. | PUBLIC |
| `delete_cell` | `def delete_cell(cell_id: str) -> bool` | Remove a cell from the session; return True if it existed. | PUBLIC |
| `close` | `def close() -> None` | Shut the kernel down and release the subprocess. | PUBLIC |
