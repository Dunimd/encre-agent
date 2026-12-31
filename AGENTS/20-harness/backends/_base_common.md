# `harness/encre/backends/_base_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 353 lines |
| Tag | — |
| `__all__` | — |
| Source | [_base_common.py](../../../harness/encre/backends/_base_common.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `format_backend_error` | function | `def format_backend_error(exc: BaseException, prefix: str='') -> str` | Render a backend/HTTP exception into a human-readable message, including provider response bodies. | PUBLIC |
| `normalize_usage` | function | `def normalize_usage(raw: dict[str, Any] \| None, *, input_excludes_cache: bool=False) -> dict[str, Any]` | Normalize provider-specific usage fields to the canonical token/cache key set, de-duplicating duplicate cache aliases with `max`. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_USAGE_STANDARD_KEYS` | `('input_tokens', 'input_tokens_total', 'output_tokens', 'total_tokens', 'cache_read_input_tokens', 'c…` |
