# `harness/encre/plugins/signing.py`

**Purpose** — Ed25519 signing for plugin packages.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 237 lines |
| Tag | — |
| `__all__` | — |
| Source | [signing.py](../../../harness/encre/plugins/signing.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `iter_package_files` | function | `def iter_package_files(pkg_dir: Path) -> list[tuple[str, Path]]` | Return the digest file list as sorted ``(posix_relpath, path)`` pairs. | PUBLIC |
| `package_digest` | function | `def package_digest(pkg_dir: Path) -> str` | Return the canonical SHA-256 of a package directory (hex). | PUBLIC |
| `sign_package` | function | `def sign_package(pkg_dir: Path, private_key_pem: bytes, key_id: str) -> dict` | Sign *pkg_dir* and write its ``encre-plugin.sig`` sidecar. | PUBLIC |
| `verify_package_signature` | function | `def verify_package_signature(pkg_dir: Path, trusted_keys: dict[str, str]) -> tuple[bool, str]` | Verify the sidecar of *pkg_dir* against *trusted_keys*. | PUBLIC |
| `load_trusted_keys` | function | `def load_trusted_keys() -> dict[str, str]` | Load the trusted public-key table (key id -> PEM public key). | PUBLIC |
| `load_or_create_private_key` | function | `def load_or_create_private_key(path: Path) -> tuple[str, bytes, bytes]` | Load an Ed25519 PEM private key, generating it on first use. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TRUST_FILE`, `_CHUNK`, `_is_excluded`

## Module constants

| Name | Value |
|---|---|
| `SIGNATURE_FILENAME` | `'encre-plugin.sig'` |
| `_TRUST_FILE` | `Path(__file__).resolve().parent / 'trust' / 'plugin_keys.json'` |
| `_CHUNK` | `65536` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_is_excluded` | `def _is_excluded(parts: tuple[str, ...]) -> bool` | True when a package-relative path must stay out of the digest (signature sidecar, ``__pycache__``, ``node_modules/``, ``dist/``, ``*.egg-info/``). | INTERNAL |
| `iter_package_files` | `def iter_package_files(pkg_dir: Path) -> list[tuple[str, Path]]` | One sorted ``(posix_relpath, path)`` pair per file, identical ordering on every platform. | PUBLIC |
| `package_digest` | `def package_digest(pkg_dir: Path) -> str` | SHA-256 over each file's POSIX relative path, a NUL separator, then its raw bytes, in sorted path order. | PUBLIC |
| `sign_package` | `def sign_package(pkg_dir: Path, private_key_pem: bytes, key_id: str) -> dict` | Write ``{"alg", "key_id", "digest", "signature"}`` (Ed25519 over the UTF-8 digest, base64) and return the payload. | PUBLIC |
| `verify_package_signature` | `def verify_package_signature(pkg_dir: Path, trusted_keys: dict[str, str]) -> tuple[bool, str]` | Load the sidecar, resolve its ``key_id``, verify the signature, then compare the recomputed digest; returns ``(ok, reason)``. | PUBLIC |
| `load_trusted_keys` | `def load_trusted_keys() -> dict[str, str]` | Merge the bundled trust root with the ``ENCRE_TRUSTED_PLUGIN_KEYS`` file; missing or malformed sources are skipped. | PUBLIC |
| `load_or_create_private_key` | `def load_or_create_private_key(path: Path) -> tuple[str, bytes, bytes]` | Return ``(key_id, private_pem, public_pem)``; ``key_id`` is the first 16 hex chars of the public-PEM SHA-256. | PUBLIC |
