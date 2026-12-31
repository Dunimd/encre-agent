# `harness/encre/backends/_anthropic_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 55 lines |
| Tag | — |
| `__all__` | — |
| Source | [_anthropic_common.py](../../../harness/encre/backends/_anthropic_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.backends.anthropic')` |

## Internal functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `parse_anthropic_timestamp` | `def parse_anthropic_timestamp(value: Any) -> int` | Parse Anthropic RFC3339 timestamps or numeric epochs to integer seconds. | INTERNAL |
