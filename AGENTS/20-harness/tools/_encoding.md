# `harness/encre/tools/_encoding.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 29 lines |
| Tag | — |
| `__all__` | decode_bytes, encode_text, get_windows_acp |
| Source | [_encoding.py](../../../harness/encre/tools/_encoding.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_windows_acp` | function | `def get_windows_acp() -> str \| None` | Return the system ANSI code page as a Python codec name (e.g. ``cp936``). | EXPOSED |
| `decode_bytes` | function | `def decode_bytes(raw: bytes) -> str` | Best-effort, encoding-neutral decode of subprocess output bytes. | EXPOSED |
| `encode_text` | function | `def encode_text(text: str, *, terminal: str \| None=None) -> bytes` | Encode text for a shell stdin stream. | EXPOSED |

## Module constants

| Name | Value |
|---|---|

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_windows_acp` | `def get_windows_acp() -> str \| None` | Return the system ANSI code page as a Python codec name (e.g. ``cp936``). | EXPOSED |
| `decode_bytes` | `def decode_bytes(raw: bytes) -> str` | Best-effort, encoding-neutral decode of subprocess output bytes. | EXPOSED |
| `encode_text` | `def encode_text(text: str, *, terminal: str \| None=None) -> bytes` | Encode text for a shell stdin stream. | EXPOSED |
