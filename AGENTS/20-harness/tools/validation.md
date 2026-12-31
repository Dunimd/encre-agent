# `harness/encre/tools/validation.py`

**Purpose** — Tool argument schema validation and untrusted-result wrapping.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 251 lines |
| Tag | — |
| `__all__` | — |
| Source | [validation.py](../../../harness/encre/tools/validation.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_plugin_tool_names` | function | `def set_plugin_tool_names(names: Any) -> None` | Replace the set of plugin-provided tool names treated as untrusted. | PUBLIC |
| `validate_tool_args` | function | `def validate_tool_args(schema: Any, args: Any) -> str \| None` | Validate tool call arguments against the registry's JSON Schema. | PUBLIC |
| `unpack_tool_result` | function | `def unpack_tool_result(raw: Any) -> tuple[str, Any, Any, list[Any], bool, str]` | Single decoder for tool results (`content`, `messages`, `session_id`, `references`, `failed`, `error`). Recognizes dict failure flags (`failed`, truthy/string `error`, `error_message`, `status == "failed"`) and turns an empty failed result into `Error: <reason>`. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_is_untrusted_source`, `_UNTRUSTED_DELIMITER_OPEN`, `_UNTRUSTED_DELIMITER_CLOSE`, `_wrap_untrusted_result`, `_MAX_SCHEMA_DEPTH`, `_MAX_SCHEMA_ERRORS`, `_schema_type_ok`, `_schema_node_errors`

## Module constants

| Name | Value |
|---|---|
| `_UNTRUSTED_TOOL_RESULT_TOOLS` | `frozenset({'web_search', 'web_fetch', 'browser', 'computer', 'read', 'pdf', 'sp…` |
| `_UNTRUSTED_TOOL_RESULT_PREFIXES` | `('mcp__', 'plugin__')` |
| `_PLUGIN_TOOL_NAMES` | `frozenset()` |
| `_UNTRUSTED_DELIMITER_OPEN` | `'<untrusted_tool_result>'` |
| `_UNTRUSTED_DELIMITER_CLOSE` | `'</untrusted_tool_result>'` |
| `_MAX_SCHEMA_DEPTH` | `16` |
| `_MAX_SCHEMA_ERRORS` | `5` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_plugin_tool_names` | `def set_plugin_tool_names(names: Any) -> None` | Replace the set of plugin-provided tool names treated as untrusted. | PUBLIC |
| `_is_untrusted_source` | `def _is_untrusted_source(tool_name: str) -> bool` | Whether a tool's output originates from an external, untrusted source. | INTERNAL |
| `_wrap_untrusted_result` | `def _wrap_untrusted_result(tool_name: str, content: str) -> str` | Wrap tool output in untrusted-result delimiters, defanging embedded tokens. | INTERNAL |
| `_schema_type_ok` | `def _schema_type_ok(value: Any, expected: str) -> bool` | JSON-Schema type check for one expected type name. | INTERNAL |
| `_schema_node_errors` | `def _schema_node_errors(schema: dict[str, Any], value: Any, path: str, depth: int) -> list[str]` | Collect validation errors for *value* against one schema node. | INTERNAL |
| `validate_tool_args` | `def validate_tool_args(schema: Any, args: Any) -> str \| None` | Validate tool call arguments against the registry's JSON Schema. | PUBLIC |
