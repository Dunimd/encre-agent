# `harness/encre/backends/_anthropic_batch.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 70 lines |
| Tag | — |
| `__all__` | — |
| Source | [_anthropic_batch.py](../../../harness/encre/backends/_anthropic_batch.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_parse_anthropic_batch`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_parse_anthropic_batch` | `def _parse_anthropic_batch(data: dict[str, Any], provider: str)` | Convert an Anthropic Messages Batch payload into our shape, parsing RFC3339 created/expires timestamps. | INTERNAL |
