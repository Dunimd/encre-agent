# `harness/encre/tools/tool_ui.py`

**Purpose** — Tool UI metadata — the authoritative, data-driven description of how each

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 451 lines |
| Tag | — |
| `__all__` | — |
| Source | [tool_ui.py](../../../harness/encre/tools/tool_ui.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolUi` | class | `class ToolUi` | Presentation record for a single tool. | PUBLIC |
| `ui_dict` | function | `def ui_dict(*, icon: str \| None=None, label: str \| None=None, card: str=CARD_STRIP, body: str=BODY_PRE, hidden: bool=False, prefix: bool=False, result: str=RESULT_TEXT, keys: tuple[str, ...] \| list[str] \| None=None, terminal_labels: dict[str, str] \| None=None, hint: str \| None=None) -> ToolUi` | Declarative constructor used by tool modules and plugin manifests. | PUBLIC |
| `get_builtin_ui` | function | `def get_builtin_ui(name: str) -> ToolUi \| None` | Resolve a catalog entry: exact keys win, else the longest prefix family. | PUBLIC |
| `title_case_tool_name` | function | `def title_case_tool_name(name: str) -> str` | Fallback display name: ``fine_tuning_api`` -> ``Fine Tuning Api``. | PUBLIC |
| `resolve_label` | function | `def resolve_label(ui: ToolUi, name: str, terminal: str \| None=None) -> str` | Display name: terminal labels win, then the catalog label, then title-case. | PUBLIC |
| `all_ui_entries` | function | `def all_ui_entries() -> list[dict[str, Any]]` | Every catalog entry as a wire record, keyed by tool name. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TERMINAL_KEYS`, `_terminal`

## Module constants

| Name | Value |
|---|---|
| `CARD_STRIP` | `'strip'` |
| `CARD_ITEM` | `'item'` |
| `CARD_FILE` | `'file'` |
| `CARD_AGENT` | `'agent'` |
| `CARD_QUESTION` | `'question'` |
| `CARD_INFO` | `'info'` |
| `CARD_PEER` | `'peer'` |
| `CARD_HIDDEN` | `'hidden'` |
| `CARD_PLUGIN_ERROR` | `'plugin-error'` |
| `CARDS` | `frozenset({CARD_STRIP, CARD_ITEM, CARD_FILE, CARD_AGENT, CARD_QUESTION, CARD_INFO, CARD_PEER, CARD_HIDDEN, CARD_PLUGIN_ERROR})` |
| `BODY_PRE` | `'pre'` |
| `BODY_TERMINAL` | `'terminal'` |
| `BODY_DIFF` | `'diff'` |
| `BODY_WEB_RESULTS` | `'web-results'` |
| `BODY_WEB_FETCHED` | `'web-fetched'` |
| `BODIES` | `frozenset({BODY_PRE, BODY_TERMINAL, BODY_DIFF, BODY_WEB_RESULTS, BODY_WEB_FETCHED})` |
| `RESULT_TEXT` | `'text'` |
| `RESULT_JSON` | `'json'` |
| `RESULT_FILE` | `'file'` |
| `RESULT_MATCH_COUNT` | `'match_count'` |
| `RESULT_FILE_COUNT` | `'file_count'` |
| `RESULT_DISCOVER` | `'discover'` |
| `RESULT_URL` | `'url'` |
| `RESULT_PATH` | `'path'` |
| `_TERMINAL_KEYS` | `['command', 'cmd', 'input', 'shell_command', 'script']` |

## Classes

### `ToolUi`

Visibility: **PUBLIC** · Presentation record for a single tool.

| Field | Type | Default |
|---|---|---|
| `icon` | `str \| None` | `None` |
| `label` | `str \| None` | `None` |
| `card` | `str` | `CARD_STRIP` |
| `body` | `str` | `BODY_PRE` |
| `hidden` | `bool` | `False` |
| `prefix` | `bool` | `False` |
| `result` | `str` | `RESULT_TEXT` |
| `keys` | `tuple[str, ...]` | `()` |
| `terminal_labels` | `dict[str, str] \| None` | `None` |
| `hint` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `as_dict` | `def as_dict() -> dict[str, Any]` | Wire form. ``None`` fields are dropped so the payload stays small. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `ui_dict` | `def ui_dict(*, icon: str \| None=None, label: str \| None=None, card: str=CARD_STRIP, body: str=BODY_PRE, hidden: bool=False, prefix: bool=False, result: str=RESULT_TEXT, keys: tuple[str, ...] \| list[str] \| None=None, terminal_labels: dict[str, str] \| None=None, hint: str \| None=None) -> ToolUi` | Declarative constructor used by tool modules and plugin manifests. | PUBLIC |
| `get_builtin_ui` | `def get_builtin_ui(name: str) -> ToolUi \| None` | Resolve a catalog entry: exact keys win, else the longest prefix family. | PUBLIC |
| `title_case_tool_name` | `def title_case_tool_name(name: str) -> str` | Fallback display name: ``fine_tuning_api`` -> ``Fine Tuning Api``. | PUBLIC |
| `resolve_label` | `def resolve_label(ui: ToolUi, name: str, terminal: str \| None=None) -> str` | Display name: terminal labels win, then the catalog label, then title-case. | PUBLIC |
| `all_ui_entries` | `def all_ui_entries() -> list[dict[str, Any]]` | Every catalog entry as a wire record, keyed by tool name. | PUBLIC |
