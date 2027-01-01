# `harness/encre/contracts/tools.py`

**Purpose** — Versioned tool specification (ToolSpec v1).

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 212 lines |
| Tag | — |
| `__all__` | ToolSpec, anthropic_tool_schema, openai_tool_schema, tool_discovery_card |
| Source | [tools.py](../../../harness/encre/contracts/tools.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ToolSpec` | class | `class ToolSpec` | The contract every registrable tool must satisfy. | EXPOSED |
| `openai_tool_schema` | function | `def openai_tool_schema(name: str, description: str, parameters: dict[str, Any]) -> dict[str, Any]` | Return the canonical OpenAI function-tool schema for a tool. | PUBLIC |
| `anthropic_tool_schema` | function | `def anthropic_tool_schema(name: str, description: str, parameters: dict[str, Any]) -> dict[str, Any]` | Return the canonical Anthropic tool schema for a tool. | PUBLIC |
| `tool_discovery_card` | function | `def tool_discovery_card(*, name: str, category: str, description: str, parameters: dict[str, Any], semantic_type: str, cost_level: str, retryability: str, safe_fallback: str) -> dict[str, Any]` | Return the canonical discovery-card payload for a tool. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_NAME_RE` | `re.compile('^[A-Za-z][A-Za-z0-9_.:-]{0,127}$')` |

## Classes

### `ToolSpec`

Visibility: **EXPOSED** · The contract every registrable tool must satisfy.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `` |
| `input_schema` | `dict[str, Any]` | `field(default_factory=lambda: {'type': 'object', 'properties': {}})` |
| `permissions` | `tuple[str, ...]` | `()` |
| `timeout_s` | `float` | `60.0` |
| `cancellable` | `bool` | `True` |
| `idempotent` | `bool` | `False` |
| `concurrency_safe` | `bool` | `False` |
| `concurrency_key` | `str` | `''` |
| `version` | `str` | `'1.0'` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `spec_version` | `int` | `TOOL_SPEC_VERSION` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `validate` | `def validate() -> None` | Raise :class:`ValueError` when the spec cannot be registered. | PUBLIC |
| `to_openai_schema` | `def to_openai_schema() -> dict[str, Any]` | Return the model-facing function schema (OpenAI tool format). | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-native dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> ToolSpec` | Build a spec from :meth:`to_dict` output (unknown keys ignored). | PUBLIC |
