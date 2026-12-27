# `harness/encre/capabilities/search/lsp/manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `capabilities.search.lsp` |
| Size | 462 lines |
| Tag | — |
| `__all__` | — |
| Source | [manager.py](../../../../../harness/encre/capabilities/search/lsp/manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreLSPManager` | class | `class EncreLSPManager` | Multi-language LSP manager with auto-discovery. | PUBLIC |

## Classes

### `EncreLSPManager`

Visibility: **PUBLIC** · Multi-language LSP manager with auto-discovery.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Create a manager with no active clients or documents. | PUBLIC |
| `initialize_for_workspace` | `async def initialize_for_workspace(workspace: str) -> None` | Detect workspace languages and start available LSP servers. | PUBLIC |
| `_try_start_servers` | `async def _try_start_servers(lang: str, candidates: list[tuple[str, list[str], str]], workspace: str) -> tuple[EncreLSPClient \| None, str]` | Try each candidate server for a language, return the first that works. | INTERNAL |
| `get_diagnostics` | `async def get_diagnostics(file_path: str) -> list[Diagnostic]` | Return diagnostics for a file from its language's LSP server. | PUBLIC |
| `go_to_definition` | `async def go_to_definition(file_path: str, line: int, char: int) -> list[Location]` | Query the definition of the symbol at the given position. | PUBLIC |
| `find_references` | `async def find_references(file_path: str, line: int, char: int) -> list[Location]` | Query all references to the symbol at the given position. | PUBLIC |
| `hover` | `async def hover(file_path: str, line: int, char: int) -> HoverResult \| None` | Return hover information (docs/type) at the given position. | PUBLIC |
| `document_symbols` | `async def document_symbols(file_path: str) -> list[dict[str, Any]]` | Return the document-symbol outline for a file. | PUBLIC |
| `close` | `async def close() -> None` | Close every active client and reset the manager state. | PUBLIC |
| `_get_client` | `def _get_client(file_path: str) -> EncreLSPClient \| None` | Pick the active LSP client matching *file_path*'s language. | INTERNAL |
| `_send_position_request` | `async def _send_position_request(file_path: str, line: int, char: int, method: str) -> list[Location]` |  | INTERNAL |
| `_send_position_request_raw` | `async def _send_position_request_raw(file_path: str, line: int, char: int, method: str) -> Any` |  | INTERNAL |
| `_ensure_document_opened` | `async def _ensure_document_opened(client: EncreLSPClient, file_uri: str, file_path: str) -> None` |  | INTERNAL |
| `_detect_languages` | `def _detect_languages(workspace: str) -> list[str]` |  | INTERNAL |
| `_path_to_uri` | `@staticmethod def _path_to_uri(path: str) -> str` |  | INTERNAL |
| `_parse_locations` | `@staticmethod def _parse_locations(data: Any) -> list[Location]` |  | INTERNAL |
| `_parse_hover` | `@staticmethod def _parse_hover(data: Any) -> HoverResult \| None` |  | INTERNAL |
| `_parse_diagnostics` | `@staticmethod def _parse_diagnostics(data: Any) -> list[Diagnostic]` |  | INTERNAL |
