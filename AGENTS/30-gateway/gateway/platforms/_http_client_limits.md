# `core/encre_agent/gateway/platforms/_http_client_limits.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.platforms` |
| Size | 159 lines |
| Tag | — |
| `__all__` | — |
| Source | [_http_client_limits.py](../../../../core/encre_agent/gateway/platforms/_http_client_limits.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `platform_httpx_limits` | function | `def platform_httpx_limits() -> 'httpx.Limits \| None'` | Build the connection-pool limits used by every long-lived platform client. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_KEEPALIVE_EXPIRY_S` | `2.0` |
| `_DEFAULT_MAX_KEEPALIVE` | `10` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `platform_httpx_limits` | `def platform_httpx_limits() -> 'httpx.Limits \| None'` | Build the connection-pool limits used by every long-lived platform client. | PUBLIC |
