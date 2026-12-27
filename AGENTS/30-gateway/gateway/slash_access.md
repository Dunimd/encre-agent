# `core/encre_agent/gateway/slash_access.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 195 lines |
| Tag | — |
| `__all__` | _coerce_id_list, coerce_id_list, is_id_allowed |
| Source | [slash_access.py](../../../core/encre_agent/gateway/slash_access.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `coerce_id_list` | function | `def coerce_id_list(value: Any) -> set[str]` | Public alias for :func:`_coerce_id_list` for new call sites. | EXPOSED |
| `is_id_allowed` | function | `def is_id_allowed(candidate: Any, allowed: Any) -> bool` | Return whether *candidate* is present in the *allowed* access list. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_ID_SPLIT_RE`, `_MAX_DEPTH`, `_MAX_IDS`, `_coerce_id_list`, `_collect_ids`

## Module constants

| Name | Value |
|---|---|
| `_ID_SPLIT_RE` | `re.compile('[,\\s;]+')` |
| `_MAX_DEPTH` | `4` |
| `_MAX_IDS` | `100000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_coerce_id_list` | `def _coerce_id_list(value: Any) -> set[str]` | Normalise any stored access list to a set of non-empty string ids. | INTERNAL |
| `_collect_ids` | `def _collect_ids(value: Any, out: set[str], depth: int) -> None` | Recursive worker for :func:`_coerce_id_list` sharing one output set. | INTERNAL |
| `coerce_id_list` | `def coerce_id_list(value: Any) -> set[str]` | Public alias for :func:`_coerce_id_list` for new call sites. | EXPOSED |
| `is_id_allowed` | `def is_id_allowed(candidate: Any, allowed: Any) -> bool` | Return whether *candidate* is present in the *allowed* access list. | EXPOSED |
