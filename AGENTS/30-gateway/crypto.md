# `core/encre_agent/crypto.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 589 lines |
| Tag | — |
| `__all__` | DecryptionError, decrypt, decrypt_bytes, encrypt, encrypt_bytes, ensure_keyfile, keyfile_path, migrate_keyfile |
| Source | [crypto.py](../../core/encre_agent/crypto.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `keyfile_path` | function | `def keyfile_path() -> pathlib.Path` | Return the canonical keyfile location: ``<data_dir>/keys/keyfile``. | EXPOSED |
| `migrate_keyfile` | function | `def migrate_keyfile() -> pathlib.Path` | Move a legacy ``~/.encre/keyfile`` into the data tree. Idempotent. | EXPOSED |
| `ensure_keyfile` | function | `def ensure_keyfile() -> bytes` | Return the active master key, creating the keyfile if missing. | EXPOSED |
| `encrypt` | function | `def encrypt(plaintext: str) -> str` | Encrypt a UTF‑8 string with AES‑256‑GCM. | EXPOSED |
| `decrypt` | function | `def decrypt(ciphertext: str) -> str` | Decrypt a base64 ciphertext back to the original UTF‑8 string. | EXPOSED |
| `encrypt_bytes` | function | `def encrypt_bytes(plaintext: str \| bytes) -> str` | Encrypt bytes (or a string treated as UTF‑8) -> base64 string. | EXPOSED |
| `DecryptionError` | class | `class DecryptionError` | Raised when ciphertext cannot be authenticated or decrypted. | EXPOSED |
| `decrypt_bytes` | function | `def decrypt_bytes(ciphertext: str) -> bytes` | Decrypt a base64 ciphertext -> raw bytes. | EXPOSED |
| `encrypt_raw` | function | `def encrypt_raw(plain_bytes: bytes) -> bytes` | Encrypt raw bytes -> nonce \|\| ciphertext \|\| tag. | PUBLIC |
| `decrypt_raw` | function | `def decrypt_raw(packed: bytes) -> bytes` | Decrypt nonce \|\| ciphertext \|\| tag -> raw bytes. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_LEGACY_KEYFILE_PATH`, `_KEYFILE_MODE`, `_KEY_LENGTH`, `_NONCE_LENGTH`, `_TAG_LENGTH`, `_GCM_IV_LENGTH`, `_HKDF_SALT`, `_HKDF_SALT_SHA256`, `_WRAP_CTX_AAD`, `_KEYFILE_VERSION`, `_KEYFILE_HEADER`, `_DEV_APP_SECRET`, `_APP_SECRET_ENV`, `_read_machine_id`, `_hkdf_extract`, `_hkdf_expand`, `_HKDF_INFO`, `_read_app_secret`, `_derive_wrapping_key`, `_generate_master_key`, `_wrap_master_key`, `_unwrap_master_key`, `_candidate_keyfiles`, `_create_keyfile`, `_load_keyfile`, `_get_aesgcm`

## Module constants

| Name | Value |
|---|---|
| `_LEGACY_KEYFILE_PATH` | `pathlib.Path('~/.encre/keyfile').expanduser()` |
| `_KEYFILE_MODE` | `stat.S_IRUSR \| stat.S_IWUSR` |
| `_KEY_LENGTH` | `32` |
| `_NONCE_LENGTH` | `12` |
| `_TAG_LENGTH` | `16` |
| `_GCM_IV_LENGTH` | `12` |
| `_HKDF_SALT` | `b'encre-crypto-hkdf-v3'` |
| `_HKDF_SALT_SHA256` | `hashlib.sha256(_HKDF_SALT).digest()[:32]` |
| `_WRAP_CTX_AAD` | `b'encre-keywrap-v1'` |
| `_KEYFILE_VERSION` | `3` |
| `_KEYFILE_HEADER` | `bytes([_KEYFILE_VERSION])` |
| `_DEV_APP_SECRET` | `b'encre-dev-app-secret-public-dev-fallback'` |
| `_APP_SECRET_ENV` | `'ENCRE_EA_SECRET'` |
| `_HKDF_INFO` | `b'encre-machine-binding-wrapping-key-v3'` |

## Classes

### `DecryptionError` (ValueError)

Visibility: **EXPOSED** · Raised when ciphertext cannot be authenticated or decrypted.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `keyfile_path` | `def keyfile_path() -> pathlib.Path` | Return the canonical keyfile location: ``<data_dir>/keys/keyfile``. | EXPOSED |
| `migrate_keyfile` | `def migrate_keyfile() -> pathlib.Path` | Move a legacy ``~/.encre/keyfile`` into the data tree. Idempotent. | EXPOSED |
| `ensure_keyfile` | `def ensure_keyfile() -> bytes` | Return the active master key, creating the keyfile if missing. | EXPOSED |
| `encrypt` | `def encrypt(plaintext: str) -> str` | Encrypt a UTF‑8 string with AES‑256‑GCM. | EXPOSED |
| `decrypt` | `def decrypt(ciphertext: str) -> str` | Decrypt a base64 ciphertext back to the original UTF‑8 string. | EXPOSED |
| `encrypt_bytes` | `def encrypt_bytes(plaintext: str \| bytes) -> str` | Encrypt bytes (or a string treated as UTF‑8) -> base64 string. | EXPOSED |
| `decrypt_bytes` | `def decrypt_bytes(ciphertext: str) -> bytes` | Decrypt a base64 ciphertext -> raw bytes. | EXPOSED |
| `encrypt_raw` | `def encrypt_raw(plain_bytes: bytes) -> bytes` | Encrypt raw bytes -> nonce \|\| ciphertext \|\| tag. | PUBLIC |
| `decrypt_raw` | `def decrypt_raw(packed: bytes) -> bytes` | Decrypt nonce \|\| ciphertext \|\| tag -> raw bytes. | PUBLIC |
