#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

__doc__ = """HMAC-authenticated host trust ledger for deployed bundled EA packages.

The ledger lives in ``<data>/plugin_trust/`` (outside ``<data>/plugins``, which
plugins must never write) and is authenticated with a 32-byte HMAC-SHA256 key
created by the host on first deployment.  Plaintext files inside the install
directory (``.bundled.names`` / ``.bundled.stamp``) are never consulted for
trust decisions, deletion pruning or package tiers.

Also provides ``verified_package_digest``: uncached, real byte SHA-256
package digests matching ``signing.package_digest`` (never memoised on mutable
file metadata such as ``mtime``/``ctime``, which ``os.utime`` or filesystem
semantics can preserve across content edits).
"""


import hashlib
import hmac
import json
import secrets
import sys
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from encre.capabilities.fs import atomic_write, ensure_private_dir, read_bytes, read_text
from encre.logging_config import get_logger
from encre.storage.io import local_path
from encre.storage.keys import storage_key

logger = get_logger("encre.plugins.trust_store")

_TRUST_SCHEMA = 1
_KEY_FILENAME = "hmac_secret"
_LEDGER_FILENAME = "bundled_trust.json"
_LOCK = threading.RLock()


def trust_dir() -> Path:
    """Directory holding the host-only trust key and signed ledger."""
    path = local_path(storage_key("plugin_trust"))
    if path is None:
        raise RuntimeError("plugin trust store requires a local host store")
    return path


def guard_scope_active() -> bool:
    """True when the current context runs under an active plugin guard policy."""
    guard = sys.modules.get("encre.sandbox.guard")
    is_active = getattr(guard, "is_active", None) if guard is not None else None
    return bool(is_active()) if callable(is_active) else False


def _key_path() -> Path:
    return trust_dir() / _KEY_FILENAME


def _ledger_path() -> Path:
    return trust_dir() / _LEDGER_FILENAME


def _empty_trust() -> dict[str, Any]:
    return {"names": [], "digests": {}}


def _canonical_body(names: Iterable[str], digests: dict[str, str]) -> dict[str, Any]:
    candidates = sorted(
        {
            str(n).strip()
            for n in names
            if str(n).strip() and "/" not in str(n) and "\\" not in str(n) and str(n).strip() not in (".", "..")
        }
    )
    # A package without a recorded digest can never pass integrity binding.
    clean_names = [name for name in candidates if str(digests.get(name, "")).strip()]
    clean_digests = {name: str(digests[name]) for name in clean_names}
    return {"version": _TRUST_SCHEMA, "names": clean_names, "digests": clean_digests}


def _mac_hex(key: bytes, body: dict[str, Any]) -> str:
    payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _key(create: bool) -> bytes:
    path = _key_path()
    try:
        existing = read_bytes(path)
        if len(existing) >= 32:
            return existing
        logger.warning("Plugin trust key has invalid length (%d bytes); failing closed", len(existing))
    except (OSError, ValueError) as exc:
        logger.debug("Plugin trust key not readable yet: %s", exc)
    if not create or guard_scope_active():
        return b""
    with _LOCK:
        # Re-check under lock in case another thread just wrote it.
        try:
            existing = read_bytes(path)
            if len(existing) >= 32:
                return existing
        except (OSError, ValueError) as exc:
            logger.debug("Plugin trust key re-check skipped: %s", exc)
        candidate = secrets.token_bytes(32)
        ensure_private_dir(trust_dir())
        atomic_write(path, candidate, mode=0o600)
        # Read back the persisted winner so concurrent processes converge.
        stored = read_bytes(path)
        if len(stored) >= 32:
            return stored
        return candidate


def load_trust() -> dict[str, Any]:
    """Return ``{"names": [...], "digests": {}}`` verified by HMAC, else empty (fail-closed)."""
    try:
        raw = read_text(_ledger_path(), encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("version") != _TRUST_SCHEMA:
            return _empty_trust()
        names = data.get("names")
        digests = data.get("digests")
        mac = data.get("mac")
        if not isinstance(names, list) or not isinstance(digests, dict) or not isinstance(mac, str):
            return _empty_trust()
        key = _key(create=False)
        if not key:
            return _empty_trust()
        body = _canonical_body(
            [str(n) for n in names],
            {str(k): str(v) for k, v in digests.items()},
        )
        if not hmac.compare_digest(_mac_hex(key, body), mac):
            logger.warning("Plugin trust ledger MAC mismatch; refusing to trust ledger contents")
            return _empty_trust()
        return body
    except Exception as exc:  # noqa: BLE001 - fail-closed on unreadable/corrupt ledger
        logger.debug("Plugin trust ledger load failed (fail-closed): %s", exc)
        return _empty_trust()


def save_trust(names: Iterable[str], digests: dict[str, str]) -> bool:
    """Persist an HMAC-signed trust ledger outside plugin guard scopes."""
    if guard_scope_active():
        logger.warning("Refusing to write plugin trust ledger from inside a plugin guard scope")
        return False
    body = _canonical_body(names, digests)
    with _LOCK:
        try:
            key = _key(create=True)
            if not key:
                return False
            payload = dict(body)
            payload["mac"] = _mac_hex(key, body)
            ensure_private_dir(trust_dir())
            atomic_write(
                _ledger_path(),
                json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8"),
                mode=0o600,
            )
            return True
        except Exception as exc:  # noqa: BLE001 - deployment logs and retries later
            logger.warning("Could not persist plugin trust ledger: %s", exc)
            return False


def verified_package_digest(pkg_dir: Path) -> str:
    """Fresh, uncached SHA-256 over package file bytes (``signing.package_digest``).

    Never memoised on file metadata: on Windows ``st_ctime`` is creation time
    and does not change on write, so metadata-keyed caches are unsound against
    tampering with restored ``mtime``.  Computing the digest directly from
    file bytes on each trust decision is the only sound binding.
    """
    from encre.plugins import signing

    return signing.package_digest(Path(pkg_dir))
