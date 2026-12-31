# `harness/encre/plugins/integrity.py`

**Purpose** — Plugin integrity verification: signature first, digest baseline as the unsigned fallback.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 257 lines |
| Tag | — |
| `__all__` | — |
| Source | [integrity.py](../../../harness/encre/plugins/integrity.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `compute_package_hash` | function | `def compute_package_hash(pkg_dir: Path) -> str` | Return the canonical SHA-256 digest of *pkg_dir* (delegated to ``signing.package_digest``, memoised). | PUBLIC |
| `forget_integrity` | function | `def forget_integrity(name: str) -> None` | Drop every stored baseline hash for plugin *name* (single-name wrapper over `forget_integrity_many`). | PUBLIC |
| `forget_integrity_many` | function | `def forget_integrity_many(names: list[str] \| set[str] \| tuple[str, ...]) -> None` | Drop the baselines for several plugins in one write; used by hot reload and bundled deployment. | PUBLIC |
| `verify_integrity` | function | `def verify_integrity(manifest: Any, pkg_dir: Path) -> bool` | Verify that *pkg_dir* is intact and trusted for *manifest*. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_cache_paths`, `_HASH_DIRTY`, `_SHUTTING_DOWN`, `_load_json_cache`, `_guard_scope_active`, `_flush_hash_cache`, `_on_atexit`, `_hash_fingerprint`, `_load_cache`, `_save_cache`

## Module constants

| Name | Value |
|---|---|
| `_HASH_DIRTY` | `False` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_cache_paths` | `def _cache_paths() -> tuple[Path, Path]` | Resolve the baseline and hash-memo files through the data root. | INTERNAL |
| `_load_json_cache` | `def _load_json_cache(path: Path) -> dict[str, Any]` | Load a JSON cache file, returning {} on any failure. | INTERNAL |
| `_flush_hash_cache` | `def _flush_hash_cache() -> None` | Persist the computed-hash memo to disk when it has new entries. | INTERNAL |
| `_hash_fingerprint` | `def _hash_fingerprint(files: list[tuple[str, Path]]) -> str` | Cheap validity digest over each file's (relpath, mtime_ns, size). | INTERNAL |
| `compute_package_hash` | `def compute_package_hash(pkg_dir: Path) -> str` | Digest via ``signing.package_digest``, memoised per process and on disk by fingerprint. | PUBLIC |
| `_load_cache` | `def _load_cache() -> dict[str, str]` | Load the integrity hash baseline cache (memoised per process). | INTERNAL |
| `_save_cache` | `def _save_cache(cache: dict[str, str]) -> None` | Persist the integrity hash baseline cache and refresh the memo. | INTERNAL |
| `forget_integrity_many` | `def forget_integrity_many(names: list[str] \| set[str] \| tuple[str, ...]) -> None` | Remove every ``name@version`` baseline for the given names and persist once. | PUBLIC |
| `forget_integrity` | `def forget_integrity(name: str) -> None` | Drop each ``name@version`` (and legacy plain-``name``) baseline so the next discovery re-baselines. | PUBLIC |
| `verify_integrity` | `def verify_integrity(manifest: Any, pkg_dir: Path) -> bool` | ``ENCRE_INTEGRITY_CHECK=0`` disables checks; a package with ``encre-plugin.sig`` must pass signature verification (fatal on failure); an unsigned package must match its ``name@version`` digest baseline (first run records it). Tiers are not special-cased. | PUBLIC |

## Behaviour notes

- The single digest implementation is `encre.plugins.signing.package_digest`; this module only
  memoises it (in-process dict + `integrity_hash_cache.json` keyed by a
  `(relpath, mtime_ns, size)` fingerprint).
- The unsigned fallback baseline lives in `<data_root>/integrity.json` (resolved through
  the logical key under `cache/` through `StorePort`), keyed `name@version`; a digest it cannot compute is
  fail-closed (the plugin is refused).
- A malformed or untrusted signature is fatal — there is no hash fallback for a package that
  ships a sidecar.
- Bundled deployment calls `forget_integrity_many` for every package it (re)wrote, because the
  deployment itself re-establishes the content from the shipped tree; keeping the previous
  baseline would reject every redeployed plugin as tampered.
