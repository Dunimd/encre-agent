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
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Ed25519 signing for plugin packages.

A signed package ships an ``encre-plugin.sig`` sidecar next to its sources.
The sidecar records the canonical package digest, the signing key id and the
Ed25519 signature over that digest.  The runtime verifies the sidecar against
a trusted public-key table (``trust/plugin_keys.json`` merged with the
``ENCRE_TRUSTED_PLUGIN_KEYS`` file) before accepting the package.

``cryptography`` is a declared harness dependency; its import stays inside
the verification function so importing this module does not load the crypto
stack until a signature is actually checked.
"""


import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path

from encre.capabilities.fs import atomic_write, write_bytes

#: Sidecar filename holding the signature payload (next to the package root).
SIGNATURE_FILENAME = "encre-plugin.sig"

#: Runtime trust root written at build/publish time; read-only at run time.
_TRUST_FILE = Path(__file__).resolve().parent / "trust" / "plugin_keys.json"

_CHUNK = 65536


def _is_excluded(parts: tuple[str, ...]) -> bool:
    """True when a package-relative path must stay out of the digest."""
    if parts[-1] == SIGNATURE_FILENAME:
        return True
    if "__pycache__" in parts:
        return True
    # Installed Node dependencies are generated artefacts (like build output)
    # and live beside package.json; they are not part of the package trust
    # boundary or the signed source digest.
    if "node_modules" in parts:
        return True
    # Build output is never part of the trust boundary: ``dist/`` at any
    # level and ``*.egg-info/`` directories are generated artifacts.
    if "dist" in parts:
        return True
    return any(part.endswith(".egg-info") for part in parts)


def iter_package_files(pkg_dir: Path) -> list[tuple[str, Path]]:
    """Return the digest file list as sorted ``(posix_relpath, path)`` pairs.

    Ordering is by POSIX relative path so the digest is identical on every
    platform.  ``encre-plugin.sig``, ``__pycache__``, ``node_modules/``,
    ``dist/`` and ``*.egg-info/`` are excluded.
    """
    root = Path(pkg_dir)
    entries: list[tuple[str, Path]] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if _is_excluded(rel.parts):
            continue
        entries.append((rel.as_posix(), path))
    entries.sort(key=lambda item: item[0])
    return entries


def package_digest(pkg_dir: Path) -> str:
    """Return the canonical SHA-256 of a package directory (hex).

    Each file contributes its POSIX relative path, a NUL separator, then its
    raw bytes, in sorted path order — deterministic across platforms.
    """
    digest = hashlib.sha256()
    for rel, path in iter_package_files(pkg_dir):
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        try:
            with open(path, "rb") as handle:
                while chunk := handle.read(_CHUNK):
                    digest.update(chunk)
        except OSError:
            continue
    return digest.hexdigest()


def sign_package(pkg_dir: Path, private_key_pem: bytes, key_id: str) -> dict:
    """Sign *pkg_dir* and write its ``encre-plugin.sig`` sidecar.

    The sidecar is ``{"alg": "ed25519", "key_id", "digest", "signature"}``
    where ``signature`` is base64 of the Ed25519 signature over the UTF-8
    digest.  Returns the written payload.
    """
    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_private_key(private_key_pem, password=None)
    digest = package_digest(pkg_dir)
    signature = key.sign(digest.encode("utf-8"))
    payload = {
        "alg": "ed25519",
        "key_id": key_id,
        "digest": digest,
        "signature": base64.b64encode(signature).decode("ascii"),
    }
    sidecar = Path(pkg_dir) / SIGNATURE_FILENAME
    atomic_write(sidecar, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    return payload


def verify_package_signature(pkg_dir: Path, trusted_keys: dict[str, str]) -> tuple[bool, str]:
    """Verify the sidecar of *pkg_dir* against *trusted_keys*.

    Returns ``(ok, reason)``; ``reason`` is a concrete, log-ready sentence.
    """
    sidecar = Path(pkg_dir) / SIGNATURE_FILENAME
    if not sidecar.is_file():
        return False, "signature sidecar is missing"
    try:
        payload = json.loads(sidecar.read_text("utf-8"))
    except (OSError, ValueError):
        return False, "signature sidecar is not valid JSON"
    if not isinstance(payload, dict):
        return False, "signature sidecar is not a JSON object"
    key_id = str(payload.get("key_id") or "")
    if not key_id:
        return False, "signature sidecar has no key_id"
    public_pem = trusted_keys.get(key_id)
    if not public_pem:
        return False, f"unknown signing key {key_id!r}"

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization

    declared = str(payload.get("digest") or "")
    try:
        signature = base64.b64decode(str(payload.get("signature") or ""))
        public_key = serialization.load_pem_public_key(public_pem.encode("utf-8"))
        public_key.verify(signature, declared.encode("utf-8"))
    except InvalidSignature:
        return False, "signature is invalid"
    except Exception as exc:
        return False, f"signature verification failed: {exc}"

    actual = package_digest(pkg_dir)
    if actual != declared:
        return False, (
            f"digest mismatch (declared {declared[:16]}, actual {actual[:16]})"
        )
    return True, "signature verified"


def load_trusted_keys() -> dict[str, str]:
    """Load the trusted public-key table (key id -> PEM public key).

    Reads the bundled ``trust/plugin_keys.json`` first, then merges the JSON
    file named by ``ENCRE_TRUSTED_PLUGIN_KEYS`` (same ``{"keys": {...}}``
    shape).  Missing or malformed files are skipped; never raises.
    """
    sources = [_TRUST_FILE]
    env_path = os.environ.get("ENCRE_TRUSTED_PLUGIN_KEYS", "").strip()
    if env_path:
        sources.append(Path(env_path).expanduser())
    keys: dict[str, str] = {}
    for source in sources:
        try:
            data = json.loads(source.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        table = data.get("keys") if isinstance(data, dict) else None
        if not isinstance(table, dict):
            continue
        for key_id, pem in table.items():
            if key_id and isinstance(pem, str) and pem.strip():
                keys[str(key_id)] = pem
    return keys


def load_or_create_private_key(path: Path) -> tuple[str, bytes, bytes]:
    """Load an Ed25519 PEM private key, generating it on first use.

    Returns ``(key_id, private_pem, public_pem)`` where ``key_id`` is the
    first 16 hex characters of the SHA-256 of the public PEM.  A freshly
    generated key file is written with owner-only permissions where the
    platform allows it.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    key_path = Path(path)
    if key_path.is_file():
        private_pem = key_path.read_bytes()
        key = serialization.load_pem_private_key(private_pem, password=None)
        if not isinstance(key, ed25519.Ed25519PrivateKey):
            raise ValueError(f"{key_path} does not hold an Ed25519 private key")
    else:
        key = ed25519.Ed25519PrivateKey.generate()
        private_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        key_path.parent.mkdir(parents=True, exist_ok=True)
        write_bytes(key_path, private_pem, mode=0o600)
        with contextlib.suppress(OSError):
            os.chmod(key_path, 0o600)

    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    key_id = hashlib.sha256(public_pem).hexdigest()[:16]
    return key_id, private_pem, public_pem
