# `harness/encre/plugins/_deps.py`

**Purpose** — Shared dependency-constraint helpers for the plugin registry.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 134 lines |
| Tag | — |
| `__all__` | — |
| Source | [_deps.py](../../../harness/encre/plugins/_deps.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_version_tuple`, `_parse_dependency`, `_dependency_satisfied`, `_engine_satisfied`, `_tier_to_source`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_version_tuple` | `def _version_tuple(version: str) -> tuple[int, ...]` | Parse a version string into a comparable int tuple ("0.5.0" -> (0, 4, 3)). | INTERNAL |
| `_parse_dependency` | `def _parse_dependency(spec: Any) -> tuple[str, str, str] \| None` | Parse ``name`` or ``name>=1.2`` into ``(name, op, version)``. | INTERNAL |
| `_dependency_satisfied` | `def _dependency_satisfied(op: str, wanted: str, actual: str) -> bool` |  | INTERNAL |
| `_engine_satisfied` | `def _engine_satisfied(spec: str, current: str) -> bool` | Check a manifest engine spec (``>=0.4``, ``0.5.0``, ``>0.3``...) against *current*. | INTERNAL |
| `_tier_to_source` | `def _tier_to_source(tier: str) -> PluginSource` | Map an EA package tier (from ``[tool.ea]`` metadata) to a plugin source. | INTERNAL |
