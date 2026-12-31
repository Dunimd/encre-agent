#!/usr/bin/env python3

# Copyright (c) 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

__doc__ = """Plugin integrity verification.

Two verification sources, in priority order:

1. **Ed25519 signature** — a package that ships ``encre-plugin.sig`` is
   verified against the trusted public keys (:mod:`encre.plugins.signing`)
   and the current package digest.  A bad signature is fatal.
2. **Digest baseline** — an unsigned package falls back to a persisted
   SHA-256 baseline keyed by ``name@version`` (stored at the logical
   ``cache/integrity.json`` key through the active host store).  The
   first run records the digest; later runs must match it.

No tier is skipped: mandatory and system-default packages are verified with
exactly the same rules as third-party ones.  Integrity checking can be
disabled with ``ENCRE_INTEGRITY_CHECK=0``.
"""


import atexit
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.plugins import signing
from encre.storage.io import read_json, write_text
from encre.storage.keys import storage_key

logger = get_logger("encre.plugins.integrity")

def _cache_paths() -> tuple[str, str]:
    """Resolve the baseline and hash-memo logical keys.

    The hash memo is keyed by a cheap ``(relpath, mtime_ns, size)``
    fingerprint: any content/size/rename change invalidates the entry, so
    unchanged packages are not re-read and re-hashed on every startup — the
    dominant discovery cost for user-tier plugins.
    """
    return (
        storage_key("cache", "integrity.json"),
        storage_key("cache", "integrity_hash_cache.json"),
    )


#: In-process memos (loaded once, flushed on write; skipped at interpreter exit).
_BASELINE_MEM: dict[str, str] | None = None
_HASH_MEM: dict[str, dict[str, str]] | None = None
_HASH_DIRTY = False
_SHUTTING_DOWN = False


def _load_json_cache(path: str) -> dict[str, Any]:
    """Load a JSON cache document through the active store ({} on failure)."""
    try:
        data = read_json(path, default=None)
        if isinstance(data, dict):
            return data
    except Exception:
        logger.debug("Failed to load cache %s", path, exc_info=True)
    return {}


def _guard_scope_active() -> bool:
    import sys

    guard = sys.modules.get("encre.sandbox.guard")
    is_active = getattr(guard, "is_active", None) if guard is not None else None
    return bool(is_active()) if callable(is_active) else False


def _flush_hash_cache() -> None:
    """Persist the computed-hash memo through the store when it has new entries."""
    global _HASH_DIRTY
    if _SHUTTING_DOWN or _guard_scope_active() or not _HASH_DIRTY or _HASH_MEM is None:
        return
    try:
        _baseline_file, hash_file = _cache_paths()
        write_text(hash_file, json.dumps(_HASH_MEM))
        _HASH_DIRTY = False
    except Exception:
        logger.debug("Failed to save integrity hash cache", exc_info=True)


def _on_atexit() -> None:
    """Mark interpreter shutdown so caches never flush during exit."""
    global _SHUTTING_DOWN
    _SHUTTING_DOWN = True


atexit.register(_on_atexit)


def _hash_fingerprint(files: list[tuple[str, Path]]) -> str:
    """Cheap validity digest over each file's (relpath, mtime_ns, size)."""
    fingerprint = hashlib.sha1()
    for rel, path in files:
        try:
            stat = path.stat()
            fingerprint.update(f"{rel}\0{stat.st_mtime_ns}\0{stat.st_size}\n".encode())
        except OSError:
            fingerprint.update(f"{rel}\0missing\n".encode())
    return fingerprint.hexdigest()


def compute_package_hash(pkg_dir: Path) -> str:
    """Return the canonical SHA-256 digest of *pkg_dir*.

    The digest itself is produced by
    :func:`encre.plugins.signing.package_digest` — the single implementation
    shared with signing — and memoised per process and on disk, keyed by a
    fingerprint over each file's (relpath, mtime_ns, size): stat-ing the
    package is orders of magnitude cheaper than streaming every byte, so
    unchanged packages skip the read entirely.
    """
    global _HASH_DIRTY, _HASH_MEM
    key = str(pkg_dir)
    files = signing.iter_package_files(pkg_dir)
    fp = _hash_fingerprint(files)
    if _HASH_MEM is None:
        _, hash_file = _cache_paths()
        _HASH_MEM = _load_json_cache(hash_file)
    entry = _HASH_MEM.get(key)
    if isinstance(entry, dict) and entry.get("fp") == fp and entry.get("hash"):
        return str(entry["hash"])
    digest = signing.package_digest(pkg_dir)
    _HASH_MEM[key] = {"fp": fp, "hash": digest}
    _HASH_DIRTY = True
    return digest


def _load_cache() -> dict[str, str]:
    """Load the integrity hash baseline cache (memoised per process)."""
    global _BASELINE_MEM
    if _BASELINE_MEM is None:
        baseline_file, _ = _cache_paths()
        _BASELINE_MEM = {str(k): str(v) for k, v in _load_json_cache(baseline_file).items()}
    return _BASELINE_MEM


def _save_cache(cache: dict[str, str]) -> None:
    """Persist the integrity hash baseline cache and refresh the memo."""
    global _BASELINE_MEM
    _BASELINE_MEM = dict(cache)
    try:
        baseline_file, _ = _cache_paths()
        write_text(baseline_file, json.dumps(cache, indent=2))
    except Exception:
        logger.debug("Failed to save integrity cache", exc_info=True)


def forget_integrity_many(names: list[str] | set[str] | tuple[str, ...]) -> None:
    """Drop every stored baseline hash for each plugin in *names*, in one write.

    Baselines are keyed by ``name@version``; this removes each such entry
    (and any legacy plain-``name`` key) so the next discovery re-baselines.
    Used by the hot-reload path and by bundled deployment: both re-establish
    the package content from a trusted source, so a fresh baseline is the
    correct outcome instead of rejecting the (now guaranteed) mismatch.
    """
    if not names:
        return
    cache = _load_cache()
    removed: list[str] = []
    for name in names:
        removed.extend(key for key in cache if key == name or key.startswith(f"{name}@"))
    if not removed:
        return
    for key in removed:
        cache.pop(key, None)
    _save_cache(cache)
    logger.debug("Dropped %d integrity baseline(s)", len(removed))


def forget_integrity(name: str) -> None:
    """Drop every stored baseline hash for plugin *name*.

    Thin single-name wrapper over :func:`forget_integrity_many` so both the
    hot-reload path and bundled deployment share one implementation.
    """
    forget_integrity_many([name])


def verify_integrity(manifest: Any, pkg_dir: Path) -> bool:
    """Verify that *pkg_dir* is intact and trusted for *manifest*.

    Checks, in order:

    1. ``ENCRE_INTEGRITY_CHECK=0`` disables verification entirely.
    2. A package carrying ``encre-plugin.sig`` must pass signature
       verification against the trusted key table; any failure is fatal.
    3. An unsigned package falls back to the ``name@version`` digest
       baseline: the first run records the digest, later runs must match.

    Tiers are irrelevant here — every plugin goes through the same checks.
    Returns ``False`` and logs a warning when verification fails.
    """
    if os.environ.get("ENCRE_INTEGRITY_CHECK", "1") == "0":
        return True
    name = getattr(manifest, "name", "?")
    version = str(getattr(manifest, "version", "") or "")
    pkg_path = Path(pkg_dir)
    if (pkg_path / signing.SIGNATURE_FILENAME).is_file():
        ok, reason = signing.verify_package_signature(pkg_path, signing.load_trusted_keys())
        if not ok:
            logger.warning(
                "Signature verification failed for plugin '%s': %s", name, reason
            )
            return False
        return True
    try:
        computed = compute_package_hash(pkg_path)
    except Exception:
        logger.warning(
            "Integrity digest could not be computed for %s; refusing the plugin (fail-closed)",
            pkg_dir,
            exc_info=True,
        )
        return False
    cache_key = f"{name}@{version}"
    cache = _load_cache()
    stored = cache.get(cache_key, "")
    if not stored:
        cache[cache_key] = computed
        _save_cache(cache)
        return True
    if computed != stored:
        logger.warning(
            "Integrity mismatch for plugin '%s': expected %s, got %s",
            cache_key,
            stored[:16],
            computed[:16],
        )
        return False
    return True
