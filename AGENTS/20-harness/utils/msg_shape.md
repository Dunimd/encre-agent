# `harness/encre/utils/msg_shape.py`

**Purpose** — Message-shape predicates over the model-visible conversation.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 60 lines |
| Tag | — |
| `__all__` | is_synthetic_user_message |
| Source | [msg_shape.py](../../../harness/encre/utils/msg_shape.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_synthetic_user_message` | function | `def is_synthetic_user_message(msg: dict[str, Any]) -> bool` | Return ``True`` for compaction-generated user messages. | EXPOSED |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_synthetic_user_message` | `def is_synthetic_user_message(msg: dict[str, Any]) -> bool` | Return ``True`` for compaction-generated user messages. | EXPOSED |
