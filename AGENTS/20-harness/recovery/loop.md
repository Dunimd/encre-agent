# `harness/encre/recovery/loop.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.recovery` |
| Size | 110 lines |
| Tag | — |
| `__all__` | — |
| Source | [loop.py](../../../harness/encre/recovery/loop.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_withheld_max_output_tokens` | function | `def is_withheld_max_output_tokens(event: Any) -> bool` |  | PUBLIC |
| `yield_missing_tool_result_blocks` | function | `def yield_missing_tool_result_blocks(assistant_tool_calls: list[dict[str, Any]], error_message: str) -> list[dict[str, Any]]` |  | PUBLIC |
| `build_max_tokens_recovery_message` | function | `def build_max_tokens_recovery_message() -> str` |  | PUBLIC |
| `build_slot_escalation_message` | function | `def build_slot_escalation_message() -> str` |  | PUBLIC |
| `can_fallback` | function | `def can_fallback(config: Any) -> bool` | Whether a model fallback is possible. | PUBLIC |
| `build_fallback_system_message` | function | `def build_fallback_system_message(original_model: str, fallback_model: str) -> str` |  | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `MAX_OUTPUT_TOKENS_RECOVERY_LIMIT` | `3` |
| `ESCALATED_MAX_TOKENS` | `64000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_withheld_max_output_tokens` | `def is_withheld_max_output_tokens(event: Any) -> bool` |  | PUBLIC |
| `yield_missing_tool_result_blocks` | `def yield_missing_tool_result_blocks(assistant_tool_calls: list[dict[str, Any]], error_message: str) -> list[dict[str, Any]]` |  | PUBLIC |
| `build_max_tokens_recovery_message` | `def build_max_tokens_recovery_message() -> str` |  | PUBLIC |
| `build_slot_escalation_message` | `def build_slot_escalation_message() -> str` |  | PUBLIC |
| `can_fallback` | `def can_fallback(config: Any) -> bool` | Whether a model fallback is possible. | PUBLIC |
| `build_fallback_system_message` | `def build_fallback_system_message(original_model: str, fallback_model: str) -> str` |  | PUBLIC |
