# `harness/encre/session/persistence_export.py`

**Purpose** — Search and Markdown export mixin for :class:`SessionPersistence`.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 175 lines |
| `__all__` | — |
| Source | [persistence_export.py](../../../harness/encre/session/persistence_export.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `SessionExportMixin` | class | `class SessionExportMixin` | Turn search and human-readable transcript export. |

## `SessionExportMixin` members

| Member | Signature | Purpose |
|---|---|---|
| `search_turns` | `@staticmethod def search_turns(dirpath: str, query_lower: str) -> list[dict[str, Any]]` | Search the canonical transcript (turn files, or `view.json` fallback) for a query string. |
| `export_to_markdown` | `@staticmethod def export_to_markdown(dirpath: str, session_name: str \| None=None) -> str` | Export a session directory as a clean Markdown conversation transcript using the canonical transcript loader. |
