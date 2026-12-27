# `core/encre_agent/host_tools/skills_tool.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 118 lines |
| Tag | — |
| `__all__` | — |
| Source | [skills_tool.py](../../../core/encre_agent/host_tools/skills_tool.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_coerce_entry`, `_find_all_skills`, `_sort_skills`

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_coerce_entry` | `def _coerce_entry(skill: Any) -> dict[str, Any]` | Normalise a skill object into a JSON-serialisable dict. | INTERNAL |
| `_find_all_skills` | `def _find_all_skills(skip_disabled: bool=False, workspace_path: str \| None=None) -> list[dict[str, Any]]` | Return every known skill as a list of dicts. | INTERNAL |
| `_sort_skills` | `def _sort_skills(skills: list[dict[str, Any]]) -> list[dict[str, Any]]` | Return *skills* sorted by id/name for stable API output. | INTERNAL |
