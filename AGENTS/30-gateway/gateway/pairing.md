# `core/encre_agent/gateway/pairing.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 360 lines |
| Tag | — |
| `__all__` | — |
| Source | [pairing.py](../../../core/encre_agent/gateway/pairing.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PairingCode` | class | `class PairingCode` | A pending (un-redeemed) pairing code. | PUBLIC |
| `PairedUser` | class | `class PairedUser` | A user binding created by redeeming a pairing code. | PUBLIC |
| `PairingStore` | class | `class PairingStore` | Persisted pairing state: pending codes plus authorized user bindings. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_PAIRING_ALPHABET`, `_binding_key`

## Module constants

| Name | Value |
|---|---|
| `PAIRING_CODE_TTL` | `600.0` |
| `PAIRING_CODE_LEN` | `6` |
| `_PAIRING_ALPHABET` | `'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'` |

## Classes

### `PairingCode`

Visibility: **PUBLIC** · A pending (un-redeemed) pairing code.

| Field | Type | Default |
|---|---|---|
| `code` | `str` | `` |
| `created_at` | `float` | `` |
| `expires_at` | `float` | `` |
| `redeemed` | `bool` | `False` |

### `PairedUser`

Visibility: **PUBLIC** · A user binding created by redeeming a pairing code.

| Field | Type | Default |
|---|---|---|
| `platform` | `str` | `` |
| `user_id` | `str` | `` |
| `paired_at` | `float` | `` |

### `PairingStore`

Visibility: **PUBLIC** · Persisted pairing state: pending codes plus authorized user bindings.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(path: str \| Path \| None=None) -> None` | Open the store at ``path`` and load any persisted state into memory. | PUBLIC |
| `_load` | `def _load() -> None` | Load codes and bindings from disk into memory. | INTERNAL |
| `_save` | `def _save() -> None` | Persist both maps to disk. | INTERNAL |
| `create_code` | `def create_code(ttl: float=PAIRING_CODE_TTL) -> str` | Mint a fresh pairing code valid for ``ttl`` seconds. | PUBLIC |
| `redeem` | `def redeem(code: str, platform: str, user_id: str) -> bool` | Redeem a pending code, binding ``(platform, user_id)``. | PUBLIC |
| `is_paired` | `def is_paired(platform: str, user_id: str) -> bool` | True if ``(platform, user_id)`` was bound by a prior redeem. | PUBLIC |
| `unpair` | `def unpair(platform: str, user_id: str) -> bool` | Remove a user binding. Returns True if a binding was removed. | PUBLIC |
| `list_paired` | `def list_paired() -> list[PairedUser]` | Return all authorized user bindings (for status/debug). | PUBLIC |
| `list_pending_codes` | `def list_pending_codes() -> list[PairingCode]` | Return all pending (un-redeemed, un-expired) codes. | PUBLIC |
| `close` | `def close() -> None` | No-op (state is persisted on every mutation). | PUBLIC |

