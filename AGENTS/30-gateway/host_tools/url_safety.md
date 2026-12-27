# `core/encre_agent/host_tools/url_safety.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.host_tools` |
| Size | 95 lines |
| Tag | — |
| `__all__` | — |
| Source | [url_safety.py](../../../core/encre_agent/host_tools/url_safety.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_safe_url` | function | `def is_safe_url(url: str) -> bool` | Return ``True`` when *url* is safe to fetch (no SSRF risk). | PUBLIC |
| `redirect_target_from_response` | function | `def redirect_target_from_response(response: object) -> str \| None` | Extract the redirect target from an HTTP response, if any. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_guard` | `EncreSSRFGuard()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `is_safe_url` | `def is_safe_url(url: str) -> bool` | Return ``True`` when *url* is safe to fetch (no SSRF risk). | PUBLIC |
| `redirect_target_from_response` | `def redirect_target_from_response(response: object) -> str \| None` | Extract the redirect target from an HTTP response, if any. | PUBLIC |
