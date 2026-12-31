# `harness/encre/memdir/entrypoint.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 109 lines |
| Tag | — |
| `__all__` | — |
| Source | [entrypoint.py](../../../harness/encre/memdir/entrypoint.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `load_entrypoint_raw` | function | `def load_entrypoint_raw(memory_dir: str) -> dict` | Read the MEMORY.md entrypoint, capping lines and bytes for prompts. | PUBLIC |
| `write_entrypoint` | function | `def write_entrypoint(memory_dir: str, content: str) -> None` | Persist entrypoint content to MEMORY.md (encrypted on disk). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_read_file`, `_write_file`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_read_file` | `def _read_file(filepath: str) -> str` | Read a file, decrypting if encrypted. | INTERNAL |
| `_write_file` | `def _write_file(filepath: str, content: str) -> None` | Write a file with encryption (fail closed: no plaintext fallback). | INTERNAL |
| `load_entrypoint_raw` | `def load_entrypoint_raw(memory_dir: str) -> dict` | Read the MEMORY.md entrypoint, capping lines and bytes for prompts. | PUBLIC |
| `write_entrypoint` | `def write_entrypoint(memory_dir: str, content: str) -> None` | Persist entrypoint content to MEMORY.md (encrypted on disk). | PUBLIC |
