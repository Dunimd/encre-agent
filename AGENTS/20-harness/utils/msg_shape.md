# `harness/encre/utils/msg_shape.py`

**Purpose** — Message-shape predicates over the model-visible conversation.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 150 lines |
| Tag | — |
| `__all__` | is_synthetic_user_message, normalize_tool_call_arguments, sanitize_tool_calls_for_model, sanitize_messages_for_model |
| Source | [msg_shape.py](../../../harness/encre/utils/msg_shape.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_synthetic_user_message` | function | `def is_synthetic_user_message(msg: dict[str, Any]) -> bool` | Return ``True`` for compaction-generated user messages. | EXPOSED |
| `normalize_tool_call_arguments` | function | `def normalize_tool_call_arguments(arguments: Any) -> str` | Return an OpenAI-compatible JSON-object ``arguments`` string; malformed/truncated values become ``{}``. | EXPOSED |
| `sanitize_tool_calls_for_model` | function | `def sanitize_tool_calls_for_model(tool_calls: Any) -> list[dict[str, Any]]` | Strip renderer-only keys and repair tool-call arguments on assistant tool calls. | EXPOSED |
| `sanitize_messages_for_model` | function | `def sanitize_messages_for_model(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Project messages to provider-safe copies at the model boundary. | EXPOSED |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_synthetic_user_message` | `def is_synthetic_user_message(msg: dict[str, Any]) -> bool` | Return ``True`` for compaction-generated user messages. | EXPOSED |
