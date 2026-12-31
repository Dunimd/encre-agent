# `harness/encre/plugins/_trust_store.py`

**Purpose** — HMAC-authenticated host trust ledger for deployed bundled EA packages.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 199 lines |
| Tag | — |
| `__all__` | — |
| Source | [_trust_store.py](../../../harness/encre/plugins/_trust_store.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `trust_dir` | function | `def trust_dir() -> Path` | Directory holding the host-only trust key and signed ledger. | PUBLIC |
| `guard_scope_active` | function | `def guard_scope_active() -> bool` | True when the current context runs under an active plugin guard policy. | PUBLIC |
| `load_trust` | function | `def load_trust() -> dict[str, Any]` | Return ``{"names": [...], "digests": {}}`` verified by HMAC, else empty (fail-closed). | PUBLIC |
| `save_trust` | function | `def save_trust(names: Iterable[str], digests: dict[str, str]) -> bool` | Persist an HMAC-signed trust ledger outside plugin guard scopes. | PUBLIC |
| `verified_package_digest` | function | `def verified_package_digest(pkg_dir: Path) -> str` | Fresh, uncached SHA-256 over package file bytes (``signing.package_digest``). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TRUST_SCHEMA`, `_KEY_FILENAME`, `_LEDGER_FILENAME`, `_LOCK`, `_key_path`, `_ledger_path`, `_empty_trust`, `_canonical_body`, `_mac_hex`, `_key`

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.plugins.trust_store')` |
| `_TRUST_SCHEMA` | `1` |
| `_KEY_FILENAME` | `'hmac_secret'` |
| `_LEDGER_FILENAME` | `'bundled_trust.json'` |
| `_LOCK` | `threading.RLock()` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `trust_dir` | `def trust_dir() -> Path` | Directory holding the host-only trust key and signed ledger. | PUBLIC |
| `guard_scope_active` | `def guard_scope_active() -> bool` | True when the current context runs under an active plugin guard policy. | PUBLIC |
| `_key_path` | `def _key_path() -> Path` |  | INTERNAL |
| `_ledger_path` | `def _ledger_path() -> Path` |  | INTERNAL |
| `_empty_trust` | `def _empty_trust() -> dict[str, Any]` |  | INTERNAL |
| `_canonical_body` | `def _canonical_body(names: Iterable[str], digests: dict[str, str]) -> dict[str, Any]` |  | INTERNAL |
| `_mac_hex` | `def _mac_hex(key: bytes, body: dict[str, Any]) -> str` |  | INTERNAL |
| `_key` | `def _key(create: bool) -> bytes` |  | INTERNAL |
| `load_trust` | `def load_trust() -> dict[str, Any]` | Return ``{"names": [...], "digests": {}}`` verified by HMAC, else empty (fail-closed). | PUBLIC |
| `save_trust` | `def save_trust(names: Iterable[str], digests: dict[str, str]) -> bool` | Persist an HMAC-signed trust ledger outside plugin guard scopes. | PUBLIC |
| `verified_package_digest` | `def verified_package_digest(pkg_dir: Path) -> str` | Fresh, uncached SHA-256 over package file bytes (``signing.package_digest``). | PUBLIC |
