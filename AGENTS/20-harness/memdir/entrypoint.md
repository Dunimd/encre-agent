# `harness/encre/memdir/entrypoint.py`

**Purpose** — Load, store, and truncate the `MEMORY.md` entrypoint of a memory directory.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 93 lines |
| Tag | — |
| `__all__` | — |
| Source | [entrypoint.py](../../../harness/encre/memdir/entrypoint.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `load_entrypoint_raw` | function | `def load_entrypoint_raw(memory_dir: str) -> dict` | Read the MEMORY.md entrypoint, capping lines and bytes for prompts. | PUBLIC |
| `write_entrypoint` | function | `def write_entrypoint(memory_dir: str, content: str) -> None` | Persist entrypoint content to MEMORY.md (encrypted on disk). | PUBLIC |

## Internal-only symbols

None.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_entrypoint_raw` | `def load_entrypoint_raw(memory_dir: str) -> dict` | Read the MEMORY.md entrypoint, capping lines and bytes for prompts. | PUBLIC |
| `write_entrypoint` | `def write_entrypoint(memory_dir: str, content: str) -> None` | Persist entrypoint content to MEMORY.md (encrypted on disk). | PUBLIC |
