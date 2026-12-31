# `harness/encre/capabilities/search/lsp/client.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `capabilities.search.lsp` |
| Size | 263 lines |
| Tag | — |
| `__all__` | — |
| Source | [client.py](../../../../../harness/encre/capabilities/search/lsp/client.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreLSPClient` | class | `class EncreLSPClient` | Low-level JSON-RPC client for a single Language Server Protocol server. | PUBLIC |

## Classes

### `EncreLSPClient`

Visibility: **PUBLIC** · Low-level JSON-RPC client for a single Language Server Protocol server.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(server_name: str) -> None` | Create a client wrapper for the named server (used in logs). | PUBLIC |
| `start` | `async def start(command: str, args: list[str], cwd: str) -> None` | Spawn the server subprocess and launch the response reader task. | PUBLIC |
| `initialize` | `async def initialize(root_uri: str) -> dict[str, Any]` | Send the ``initialize`` request and the ``initialized`` notification. | PUBLIC |
| `send_request` | `async def send_request(method: str, params: dict[str, Any]) -> Any` | Send a JSON-RPC request and await its matching response (30s timeout). | PUBLIC |
| `send_notification` | `async def send_notification(method: str, params: dict[str, Any]) -> None` | Send a JSON-RPC notification (no response expected). | PUBLIC |
| `close` | `async def close() -> None` | Terminate the LSP subprocess, cancel reader task, close pipes. | PUBLIC |
| `_write_message` | `def _write_message(message: dict[str, Any]) -> None` | Serialise and write a framed LSP message to the server stdin (the `Content-Length` header comes from `encre.native_api.build_content_length_header`). | INTERNAL |
| `_read_responses` | `async def _read_responses() -> None` | Background loop that reads, frames, and dispatches server messages. | INTERNAL |
| `_handle_message` | `def _handle_message(message: dict[str, Any]) -> None` | Resolve a pending request future from a result/error response. | INTERNAL |
