# `core/encre_agent/gateway/authz.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 349 lines |
| Tag | — |
| `__all__` | — |
| Source | [authz.py](../../../core/encre_agent/gateway/authz.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AuthzResult` | class | `class AuthzResult` | Outcome of one authorization decision. | PUBLIC |
| `AuthorizationChecker` | class | `class AuthorizationChecker` | Stateless five-layer (plus default) authorization checker. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `LAYER_PLATFORM_ALLOW_ALL` | `'platform_allow_all'` |
| `LAYER_ALLOWLIST` | `'allowlist'` |
| `LAYER_PAIRING` | `'pairing'` |
| `LAYER_GLOBAL_ALLOW_ALL` | `'global_allow_all'` |
| `LAYER_DENY` | `'deny'` |
| `LAYER_DEFAULT_ALLOW` | `'default_allow'` |
| `_TRUE` | `{'1', 'true', 'yes', 'on'}` |

## Classes

### `AuthzResult`

Visibility: **PUBLIC** · Outcome of one authorization decision.

| Field | Type | Default |
|---|---|---|
| `authorized` | `bool` | `` |
| `reason` | `str` | `` |
| `layer` | `str` | `` |

### `AuthorizationChecker`

Visibility: **PUBLIC** · Stateless five-layer (plus default) authorization checker.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(pairing: PairingStore \| None=None, config_fn: Callable[[], dict] \| None=None) -> None` | Capture the pairing store and the settings reader for later cascade steps. | PUBLIC |
| `_settings` | `def _settings() -> dict` | Return the current settings mapping, or an empty mapping on failure. | INTERNAL |
| `_truthy` | `@staticmethod def _truthy(value: str \| None) -> bool` | Return ``True`` for a config value in the accepted true spellings. | INTERNAL |
| `_split_ids` | `@staticmethod def _split_ids(raw: str) -> list[str]` | Split a comma-separated allowlist into trimmed, non-empty ids. | INTERNAL |
| `_cfg` | `def _cfg(key: str, default: str='') -> str` | Read a config value with environment override. | INTERNAL |
| `_any_auth_configured` | `def _any_auth_configured(adapter_name: str, upper: str) -> bool` | Return whether any authorization policy is in effect. | INTERNAL |
| `is_authorized` | `def is_authorized(source: SessionSource, adapter_name: str) -> AuthzResult` | Evaluate the authorization cascade for one inbound message. | PUBLIC |
