# `harness/encre/memdir/_layers_part5.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 268 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_part5.py](../../../harness/encre/memdir/_layers_part5.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MemoryLayerStore_Part5`

## Classes

### `_MemoryLayerStore_Part5`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `export_markdown` | `def export_markdown() -> str` | Render the visible graph to ``<root>/_graph.md`` (projection view). | PUBLIC |
| `ingest_memory_dir` | `def ingest_memory_dir(directory: str \| Path \| None=None) -> int` | Ingest every memory ``.md`` file of ``directory`` as an entry. | PUBLIC |
| `_memory_file_content` | `@staticmethod def _memory_file_content(file_path: str, description: str \| None) -> str` | Return the retrievable content of one memory file. | INTERNAL |
| `attach` | `def attach(bus: Any) -> None` | Subscribe to ``memory_candidate`` events and intake them. | PUBLIC |
| `detach` | `def detach(bus: Any \| None=None) -> None` | Detach from one bus (or all attached buses) via SubscriptionRegistry. | PUBLIC |
| `_on_candidate_event` | `def _on_candidate_event(event: Any) -> None` | Bus observer: convert a ``memory_candidate`` event into an intake. | INTERNAL |
