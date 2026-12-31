# `harness/encre/builtin_plugins/file_read/tool.py`

**Purpose** — EA File Read Tool - mandatory builtin package.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.file_read` |
| Size | 211 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/file_read/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_is_pdf`, `_slice_lines`, `_read_pdf_text`, `_file_read_execute`

## Module constants

| Name | Value |
|---|---|
| `file_read_tool` | `build_tool(name='file_read', description='Read a file from the local filesystem…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_is_pdf` | `def _is_pdf(path: str) -> bool` |  | INTERNAL |
| `_slice_lines` | `def _slice_lines(text: str, offset: int, limit: int) -> str` |  | INTERNAL |
| `_read_pdf_text` | `def _read_pdf_text(data: bytes, max_pages: int \| None) -> str` |  | INTERNAL |
| `_file_read_execute` | `async def _file_read_execute(**kwargs: Any) -> str` |  | INTERNAL |
