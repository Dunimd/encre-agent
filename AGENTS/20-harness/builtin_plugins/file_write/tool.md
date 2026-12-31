# `harness/encre/builtin_plugins/file_write/tool.py`

**Purpose** — EA File Write Tool - mandatory builtin package.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.file_write` |
| Size | 118 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/file_write/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_DIFF_ADD_RE`, `_DIFF_DEL_RE`, `_file_write_execute`

## Module constants

| Name | Value |
|---|---|
| `_DIFF_ADD_RE` | `re.compile('^\\+(?!\\+\\+)', re.MULTILINE)` |
| `_DIFF_DEL_RE` | `re.compile('^-(?!--)', re.MULTILINE)` |
| `file_write_tool` | `build_tool(name='file_write', description='Create a new file or overwrite an ex…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_file_write_execute` | `async def _file_write_execute(**kwargs: Any) -> str` | Write content to a file, overwriting if it exists. Returns a diff summary. | INTERNAL |
