# `harness/encre/tools/registry.py`

**Purpose** — Executable tool registry and OpenAI/Anthropic schema conversion. Model-facing visibility is owned by `discovery.ToolDiscovery`.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 131 lines |
| Tag | — |
| `__all__` | — |
| Source | [registry.py](../../../harness/encre/tools/registry.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `tool_to_openai_format` | function | `def tool_to_openai_format(tool: Any) -> dict[str, Any]` | OpenAI function format; duck-typed fallback for third-party tools. | PUBLIC |
| `tool_to_anthropic_format` | function | `def tool_to_anthropic_format(tool: Any) -> dict[str, Any]` | Anthropic tool format; duck-typed fallback for third-party tools. | PUBLIC |
| `ToolRegistry` | class | `class ToolRegistry` | Registry of executable tools; registration is not model activation. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_tool_schema`

## Classes

### `ToolRegistry`

Visibility: **PUBLIC** · Registry of executable tools; registration does not expose them to the model.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `_validate_tool` | `def _validate_tool(tool: EncreTool) -> None` | Validate that a tool has all required fields before registration. | INTERNAL |
| `register` | `def register(tool: EncreTool) -> None` | Register a tool and replace any same-name implementation. | PUBLIC |
| `register_many` | `def register_many(tools: list[EncreTool]) -> None` | Register multiple tools in sequence. | PUBLIC |
| `unregister` | `def unregister(name: str) -> EncreTool \| None` | Remove a tool by name. Returns the removed tool, or None. | PUBLIC |
| `get` | `def get(name: str) -> EncreTool \| None` | Look up a registered tool for execution. | PUBLIC |
| `list_tools` | `def list_tools() -> dict[str, EncreTool]` | Return a copy of all registered tools keyed by name. | PUBLIC |
| `all` | `def all() -> list[EncreTool]` | Return a list of all registered tools. | PUBLIC |
| `count` | `@property def count() -> int` | Number of registered tools. | PUBLIC |
| `revision` | `@property def revision() -> int` | Monotonic registration counter used to invalidate derived caches. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `tool_to_openai_format` | `def tool_to_openai_format(tool: Any) -> dict[str, Any]` | OpenAI function format; duck-typed fallback for third-party tools. | PUBLIC |
| `tool_to_anthropic_format` | `def tool_to_anthropic_format(tool: Any) -> dict[str, Any]` | Anthropic tool format; duck-typed fallback for third-party tools. | PUBLIC |
