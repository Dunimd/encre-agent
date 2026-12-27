# `harness/encre/capabilities/host.py`

**Purpose** — Host seam: the only place the project asks the machine who it is.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 90 lines |
| Tag | — |
| `__all__` | fqdn, hostname, system_ansi_codepage |
| Source | [host.py](../../../harness/encre/capabilities/host.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `hostname` | function | `def hostname() -> str` | The machine's short hostname, or ``"unknown"`` when unavailable. | PUBLIC |
| `fqdn` | function | `def fqdn() -> str` | The machine's fully qualified name, falling back to :func:`hostname`. | PUBLIC |
| `system_ansi_codepage` | function | `def system_ansi_codepage() -> str \| None` | The system ANSI code page as a Python codec name (``"cp936"``). | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger(__name__)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `hostname` | `def hostname() -> str` | The machine's short hostname, or ``"unknown"`` when unavailable. | PUBLIC |
| `fqdn` | `def fqdn() -> str` | The machine's fully qualified name, falling back to :func:`hostname`. | PUBLIC |
| `system_ansi_codepage` | `def system_ansi_codepage() -> str \| None` | The system ANSI code page as a Python codec name (``"cp936"``). | PUBLIC |
