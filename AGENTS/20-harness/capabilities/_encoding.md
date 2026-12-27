# `harness/encre/capabilities/_encoding.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 119 lines |
| Tag | — |
| `__all__` | decode_bytes, encode_text, get_windows_acp |
| Source | [_encoding.py](../../../harness/encre/capabilities/_encoding.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `get_windows_acp` | function | `def get_windows_acp() -> str \| None` | Return the system ANSI code page as a Python codec name (e.g. ``cp936``). | PUBLIC |
| `decode_bytes` | function | `def decode_bytes(raw: bytes) -> str` | Best-effort, encoding-neutral decode of subprocess output bytes. | PUBLIC |
| `encode_text` | function | `def encode_text(text: str, *, terminal: str \| None=None) -> bytes` | Encode text for a shell stdin stream. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |
| `_LEGACY_FALLBACKS` | `('gb18030', 'big5', 'shift_jis', 'euc_kr', 'cp1251', 'cp1252')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `get_windows_acp` | `def get_windows_acp() -> str \| None` | Return the system ANSI code page as a Python codec name (e.g. ``cp936``). | PUBLIC |
| `decode_bytes` | `def decode_bytes(raw: bytes) -> str` | Best-effort, encoding-neutral decode of subprocess output bytes. | PUBLIC |
| `encode_text` | `def encode_text(text: str, *, terminal: str \| None=None) -> bytes` | Encode text for a shell stdin stream. | PUBLIC |
