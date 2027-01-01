# `core/encre_agent/headless.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 765 lines |
| Tag | — |
| `__all__` | — |
| Source | [headless.py](../../core/encre_agent/headless.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `HeadlessSession` | class | `class HeadlessSession` | One agent runtime speaking the JSONL protocol on a pair of streams. | PUBLIC |
| `build_arg_parser` | function | `def build_arg_parser() -> argparse.ArgumentParser` | Build the CLI parser for the headless entry point. | PUBLIC |
| `main` | function | `def main(argv: list[str] \| None=None) -> int` | Run the headless JSONL transport. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_Request`

## Module constants

| Name | Value |
|---|---|
| `PROTOCOL_VERSION` | `1` |
| `REQ_RUN` | `'run'` |
| `REQ_PERMISSION` | `'permission'` |
| `REQ_QUESTION` | `'question'` |
| `REQ_ENGINE_INSTALL` | `'engine_install'` |
| `REQ_CANCEL` | `'cancel'` |
| `REQ_CLOSE` | `'close'` |
| `ERR_BAD_JSON` | `'bad_json'` |
| `ERR_BAD_REQUEST` | `'bad_request'` |
| `ERR_UNKNOWN_TYPE` | `'unknown_type'` |
| `ERR_BUSY` | `'busy'` |
| `ERR_INTERNAL` | `'internal'` |

## Classes

### `_Request`

Visibility: **INTERNAL** · A parsed stdin line.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `data` | `dict[str, Any]` | `` |

### `HeadlessSession`

Visibility: **PUBLIC** · One agent runtime speaking the JSONL protocol on a pair of streams.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(config: EncreConfig \| None=None, *, tools: Any=None, mode: Any=None, stdin: TextIO \| None=None, stdout: TextIO \| None=None, register_builtins: bool=True, **sdk_collaborators: Any) -> None` | Build the runtime and bind the request/response streams; installs the product-layer `run_code` tool on `self.sdk.tool_registry`. | PUBLIC |
| `session_id` | `@property def session_id() -> str` | Return the id of the session this process serves. | PUBLIC |
| `_write` | `def _write(message: dict[str, Any]) -> None` | Write one response frame as a single JSON line. | INTERNAL |
| `_emit_error` | `def _emit_error(code: str, message: str) -> None` | Write an ``error`` frame. | INTERNAL |
| `_snapshot` | `def _snapshot(*, renderer: bool) -> SessionSnapshot` | Build the session snapshot for a snapshot-bearing frame. | INTERNAL |
| `_emit` | `def _emit(event: Any) -> None` | Project one agent event and write its frame. | INTERNAL |
| `_emit_engine_event` | `async def _emit_engine_event(event: Any) -> None` | Immediate-emit hook for the engine installer. | INTERNAL |
| `_start_reader` | `def _start_reader(event_loop: asyncio.AbstractEventLoop) -> None` | Pump stdin lines into the asyncio queue from a helper thread. | INTERNAL |
| `_parse` | `def _parse(line: str) -> _Request \| None` | Parse one stdin line into a request, reporting failures itself. | INTERNAL |
| `_handle` | `async def _handle(request: _Request) -> bool` | Dispatch one request. | INTERNAL |
| `_handle_run` | `def _handle_run(data: dict[str, Any]) -> None` | Validate a ``run`` request and start its turn. | INTERNAL |
| `_run_turn` | `async def _run_turn(prompt: str, system_prompt: str \| None, *, custom_instructions: str, slash_command_mode: str \| None) -> None` | Stream one turn to the client. | INTERNAL |
| `_emit_ready` | `def _emit_ready() -> None` | Announce the runtime to the client. | INTERNAL |
| `serve` | `async def serve() -> int` | Serve requests until ``close`` or EOF on stdin. | PUBLIC |
| `handle_line` | `async def handle_line(line: str) -> bool` | Parse and dispatch one protocol line. | PUBLIC |
| `wait_turn` | `async def wait_turn() -> None` | Wait for the in-flight turn to finish. | PUBLIC |
| `_shutdown` | `async def _shutdown() -> None` | Stop the running turn and release the runtime's resources. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `build_arg_parser` | `def build_arg_parser() -> argparse.ArgumentParser` | Build the CLI parser for the headless entry point. | PUBLIC |
| `main` | `def main(argv: list[str] \| None=None) -> int` | Run the headless JSONL transport. | PUBLIC |

## Notes

`main()` installs the product durable storage (`encre_agent.file_store.install_storage()`) before constructing the session.
