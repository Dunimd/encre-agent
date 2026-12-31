# `harness/encre/builtin_plugins/file_edit/tool.py`

**Purpose** — EA File Edit Tool - mandatory builtin package.

| Field | Value |
|---|---|
| Package | `harness.encre.builtin_plugins.file_edit` |
| Size | 225 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool.py](../../../../harness/encre/builtin_plugins/file_edit/tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_WS_RE`, `_DIFF_ADD_RE`, `_DIFF_DEL_RE`, `_normalize_ws`, `_map_norm_to_orig`, `_find_with_fallback`, `_apply_one_edit`, `_file_edit_execute`

## Module constants

| Name | Value |
|---|---|
| `_WS_RE` | `re.compile('[ \\t]+')` |
| `_DIFF_ADD_RE` | `re.compile('^\\+(?!\\+\\+)', re.MULTILINE)` |
| `_DIFF_DEL_RE` | `re.compile('^-(?!--)', re.MULTILINE)` |
| `file_edit_tool` | `build_tool(name='file_edit', description="Apply search-and-replace edits to an …` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_normalize_ws` | `def _normalize_ws(text: str) -> str` |  | INTERNAL |
| `_map_norm_to_orig` | `def _map_norm_to_orig(orig: str, norm_pos: int) -> int \| None` |  | INTERNAL |
| `_find_with_fallback` | `def _find_with_fallback(haystack: str, needle: str) -> tuple[int, int, str] \| None` |  | INTERNAL |
| `_apply_one_edit` | `def _apply_one_edit(content: str, old_str: str, new_str: str, replace_all: bool) -> tuple[str, int, str]` |  | INTERNAL |
| `_file_edit_execute` | `async def _file_edit_execute(**kwargs: Any) -> str` |  | INTERNAL |
