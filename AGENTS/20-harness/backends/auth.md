# `harness/encre/backends/auth.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 205 lines |
| Tag | — |
| `__all__` | — |
| Source | [auth.py](../../../harness/encre/backends/auth.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AuthHealth` | class | `class AuthHealth` | Tracks authentication health for a credential source. | PUBLIC |
| `AuthManager` | class | `class AuthManager` | Manages API credential lifecycle for a provider. | PUBLIC |

## Classes

### `AuthHealth`

Visibility: **PUBLIC** · Tracks authentication health for a credential source.

| Field | Type | Default |
|---|---|---|
| `last_auth_error` | `float` | `0.0` |
| `consecutive_auth_failures` | `int` | `0` |
| `total_auth_failures` | `int` | `0` |
| `last_refresh_time` | `float` | `0.0` |
| `refresh_count` | `int` | `0` |

### `AuthManager`

Visibility: **PUBLIC** · Manages API credential lifecycle for a provider.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(provider: str='', api_key: str='', fallback_keys: list[str] \| None=None, max_consecutive_auth_failures: int=5) -> None` | Initialize the auth manager. | PUBLIC |
| `api_key` | `@property def api_key() -> str` | Return the currently active API key. | PUBLIC |
| `set_api_key` | `def set_api_key(key: str) -> None` | Set a new primary API key (resets to primary). | PUBLIC |
| `add_fallback_key` | `def add_fallback_key(key: str) -> None` | Add a fallback key to the rotation. | PUBLIC |
| `record_auth_failure` | `def record_auth_failure() -> None` | Record a 401/403 auth failure and rotate to next key. | PUBLIC |
| `record_auth_success` | `def record_auth_success() -> None` | Record a successful auth after previous failures. | PUBLIC |
| `_rotate_to_next_key` | `def _rotate_to_next_key() -> None` | Advance to the next key in the rotation. | INTERNAL |
| `refresh` | `async def refresh() -> None` | Async callback for ``RetryConfig.on_auth_required``. | PUBLIC |
| `is_auth_degraded` | `def is_auth_degraded() -> bool` | Return ``True`` if consecutive auth failures exceed threshold. | PUBLIC |
| `get_health` | `def get_health() -> dict[str, Any]` | Return auth health diagnostics. | PUBLIC |
