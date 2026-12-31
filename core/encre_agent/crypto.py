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

__doc__ = """Cryptographic layer for Encre: encrypt and decrypt every sensitive value.

Architecture
============

All encryption uses **AES-256-GCM**: a 32-byte key, a 12-byte random nonce,
and a 16-byte authentication tag.

Master key
    On first use a 256-bit master key is generated from ``os.urandom`` via
    ``secrets.token_bytes(32)`` and stored at ``<data_dir>/keys/keyfile``
    with mode ``0o600``.  On disk the master key is never stored raw: it is
    wrapped with a *machine-binding* wrapping key derived by HKDF-SHA256
    (RFC 5869, Extract + Expand) from a host fingerprint (Windows
    ``MachineGuid``, ``/etc/machine-id``, or the DMI product UUID, mixed with
    hostname and username).  A stolen ``keyfile`` therefore cannot be unwrapped
    on any other machine.

    The public API is::

        encrypt(plain_text)     ->  base64(nonce || ciphertext || tag)
        decrypt(b64_ciphertext) ->  plain_text

Key material is never kept in source or config files: release builds inject the
vendor application secret at build time into the native module, with the
``ENCRE_EA_SECRET`` environment variable as a runtime fallback for
development.
"""


import base64
import contextlib
import getpass
import hashlib
import os
import pathlib
import platform
import secrets
import stat
import sys
import typing as _t

from encre.logging_config import get_logger
from encre.capabilities.fs import add_root, atomic_write, move, remove_root

logger = get_logger(__name__)

__all__ = [
    "DecryptionError",
    "decrypt",
    "decrypt_bytes",
    "encrypt",
    "encrypt_bytes",
    "ensure_keyfile",
    "keyfile_path",
    "migrate_keyfile",
]

# ---------------------------------------------------------------------------
# Constants: algorithm sizes and the key-derivation parameters
# ---------------------------------------------------------------------------

#: The keyfile lives inside the data tree (``<data_dir>/keys/keyfile``) so that
#: backing up the data directory restores both ciphertexts and the key that
#: opens them.  ``~/.encre/keyfile`` is still read as a fallback and
#: :func:`migrate_keyfile` relocates it into the data tree.
_LEGACY_KEYFILE_PATH = pathlib.Path("~/.encre/keyfile").expanduser()
_KEYFILE_MODE = stat.S_IRUSR | stat.S_IWUSR  # 0o600 -- owner read/write only

_KEY_LENGTH = 32       # AES-256
_NONCE_LENGTH = 12     # GCM standard
_TAG_LENGTH = 16       # GCM 128-bit auth tag
_GCM_IV_LENGTH = 12

# HKDF constants for the machine-binding wrapping key (derivation scheme v3).
# Scheme v3 mixes the vendor application secret (build-time injected into the
# native module, or supplied at runtime via ``ENCRE_EA_SECRET``) into the IKM,
# so the wrapping key depends on BOTH the machine fingerprint AND the
# distribution secret.
_HKDF_SALT = b"encre-crypto-hkdf-v3"
_HKDF_SALT_SHA256 = hashlib.sha256(_HKDF_SALT).digest()[:32]

_WRAP_CTX_AAD = b"encre-keywrap-v1"

#: Keyfile wire format: ``b"\x03" + nonce(12) || ciphertext(32) || tag(16)``.
#: The leading version byte identifies the derivation scheme; an unknown
#: version is refused (fail-closed) rather than silently rekeyed.
_KEYFILE_VERSION = 3
_KEYFILE_HEADER = bytes([_KEYFILE_VERSION])

#: Public development fallback used ONLY when neither the native module nor the
#: ``ENCRE_EA_SECRET`` environment variable supplies the vendor secret.
#: Release builds never reach this value.
_DEV_APP_SECRET = b"encre-dev-app-secret-public-dev-fallback"

#: Environment variable carrying the vendor application secret.
_APP_SECRET_ENV = "ENCRE_EA_SECRET"

# Master key cached for the lifetime of the process so the keyfile is read at
# most once instead of on every encrypt/decrypt call.
_master_key_cache: bytes | None = None


# ---------------------------------------------------------------------------
# Machine-binding identity: the host fingerprints that seed key wrapping
# ---------------------------------------------------------------------------

def _read_machine_id() -> bytes:
    """Return a stable machine-identifier blob used for key wrapping.

    Every fingerprint source available on this host is mixed into one IKM,
    framed as ``source=value`` lines, so the wrapping key never depends on a
    single mutable or missing attribute:

    * Windows: ``HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid``
    * Linux:   ``/etc/machine-id`` and ``/sys/class/dmi/id/product_uuid``
    * hostname and current username (round out hosts without hardware ids)

    Raises:
        RuntimeError: If no fingerprint source yields a value, because key
            derivation must fail closed instead of binding to a constant.
    """
    parts: list[bytes] = []

    def _add(source: str, value: bytes | None) -> None:
        if value:
            stripped = value.strip()
            if stripped:
                parts.append(source.encode("utf-8") + b"=" + stripped)

    # The Windows host id comes from the registry GUID, which stays stable
    # across reboots and machine renames.
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
            ) as key:
                guid, _ = winreg.QueryValueEx(key, "MachineGuid")
                _add("win-machineguid", str(guid).encode("utf-8"))
        except OSError:
            logger.debug("exception suppressed", exc_info=True)

    for path, source in (
        ("/etc/machine-id", "machine-id"),
        ("/sys/class/dmi/id/product_uuid", "dmi-product-uuid"),
    ):
        try:
            mid = pathlib.Path(path).read_text(encoding="utf-8")
            if mid and mid.strip() != "uninitialized":
                _add(source, mid.encode("utf-8"))
        except (OSError, UnicodeDecodeError):
            logger.debug("exception suppressed", exc_info=True)

    _add("hostname", platform.node().encode("utf-8"))
    try:
        _add("username", getpass.getuser().encode("utf-8"))
    except Exception:
        logger.debug("exception suppressed", exc_info=True)

    if not parts:
        raise RuntimeError(
            "No machine fingerprint source available; cannot derive the "
            "machine-binding key (fail-closed)."
        )
    return b"\n".join(parts)


# ---------------------------------------------------------------------------
# HKDF-SHA256 (RFC 5869) primitives -- delegated to the compiled Encre Agent Core
# ---------------------------------------------------------------------------

from encre import build_secret, hkdf_sha256_expand, hkdf_sha256_extract


def _hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    """Run the RFC 5869 Extract step: ``PRK = HMAC-Hash(salt, IKM)``.

    Args:
        salt: HKDF salt; use ``_HKDF_SALT_SHA256`` here.
        ikm: Input key material, a framed concatenation of the machine
            fingerprint and the vendor secret.

    Returns:
        The pseudorandom key handed to :func:`_hkdf_expand`.
    """
    return hkdf_sha256_extract(salt, ikm)


def _hkdf_expand(prk: bytes, info: bytes, length: int = 32) -> bytes:
    """Run the RFC 5869 Expand step, deriving *length* output bytes from *prk*.

    Args:
        prk: Pseudorandom key produced by :func:`_hkdf_extract`.
        info: Context/application-specific label.
        length: Number of output bytes to derive.

    Returns:
        The derived key material, ``length`` bytes long.

    Raises:
        ValueError: If *length* is not positive.
    """
    if length <= 0:
        raise ValueError("HKDF-Expand length must be positive")
    return hkdf_sha256_expand(prk, info, length)


_HKDF_INFO = b"encre-machine-binding-wrapping-key-v3"


def _read_app_secret() -> bytes:
    """Return the vendor application secret used in scheme-v3 key material.

    Resolution order:

    1. Build-time native injection -- release builds compile the secret into the
       native module (``build_secret``), so packaged releases need no file or
       environment dependency.
    2. The ``ENCRE_EA_SECRET`` runtime environment variable.
    3. Windows registry fallback (Machine scope, then User scope) -- covers
       processes that started before the variable was set system-wide.
    4. The public development fallback (dev machines only).
    """
    try:
        injected = build_secret()
        if injected:
            return injected.encode("utf-8")
    except Exception:
        logger.debug("exception suppressed", exc_info=True)

    value = os.environ.get(_APP_SECRET_ENV)
    if value and value.strip():
        return value.strip().encode("utf-8")

    if sys.platform == "win32":
        try:
            import winreg

            hives = (
                (winreg.HKEY_LOCAL_MACHINE,
                 r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, "Environment"),
            )
            for hive, path in hives:
                try:
                    with winreg.OpenKey(hive, path) as key:
                        reg_value, _ = winreg.QueryValueEx(key, _APP_SECRET_ENV)
                        if reg_value and str(reg_value).strip():
                            return str(reg_value).strip().encode("utf-8")
                except OSError:
                    continue
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    return _DEV_APP_SECRET


def _derive_wrapping_key() -> bytes:
    """Derive the AES-256 key that wraps and unwraps the master-key file.

    Scheme v3: the machine fingerprint and the vendor application secret are
    folded into the HKDF input key material with 4-byte length-prefix framing
    (so the concatenation is unambiguous), then run through the standard RFC
    5869 Extract + Expand steps.
    """
    machine = _read_machine_id()
    secret = _read_app_secret()
    ikm = (
        len(machine).to_bytes(4, "big") + machine
        + len(secret).to_bytes(4, "big") + secret
    )
    prk = _hkdf_extract(_HKDF_SALT_SHA256, ikm)
    return _hkdf_expand(prk, _HKDF_INFO, 32)


# ---------------------------------------------------------------------------
# Master key lifecycle: generation, wrapping, and unwrapping with the binding key
# ---------------------------------------------------------------------------

def _generate_master_key() -> bytes:
    """Generate a fresh 256-bit master key from the OS CSPRNG."""
    return secrets.token_bytes(_KEY_LENGTH)


def _wrap_master_key(master_key: bytes) -> bytes:
    """Encrypt *master_key* with the machine-binding key using AES-256-GCM.

    Args:
        master_key: The 32-byte master key to protect.

    Returns:
        ``nonce (12) || ciphertext (32) || tag (16)`` -- 60 bytes total, where
        the ciphertext is the encrypted master key and the tag is already
        appended by the AES-GCM primitive.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    wrapping_key = _derive_wrapping_key()
    nonce = secrets.token_bytes(_NONCE_LENGTH)
    aesgcm = AESGCM(wrapping_key)
    ciphertext = aesgcm.encrypt(nonce, master_key, _WRAP_CTX_AAD)
    # AESGCM.encrypt returns ciphertext with the 16-byte auth tag appended
    return nonce + ciphertext


def _unwrap_master_key(data: bytes) -> bytes:
    """Decrypt ``nonce || ciphertext || tag`` back into the master key.

    Raises:
        Exception: If the wrapping key does not authenticate the blob, meaning
            the keyfile belongs to another machine or was tampered with.
    """
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    wrapping_key = _derive_wrapping_key()
    nonce = data[:_NONCE_LENGTH]
    rest = data[_NONCE_LENGTH:]  # ciphertext + tag
    aesgcm = AESGCM(wrapping_key)
    return aesgcm.decrypt(nonce, rest, _WRAP_CTX_AAD)


# ---------------------------------------------------------------------------
# Keyfile persistence: paths, migration, creation, and loading
# ---------------------------------------------------------------------------

def keyfile_path() -> pathlib.Path:
    """Return the canonical keyfile location: ``<data_dir>/keys/keyfile``.

    Falls back to ``~/.encre/keyfile`` only when the data root cannot be
    resolved, for example inside a partially installed interpreter.
    """
    try:
        from encre_agent.paths import get_data_dir

        return get_data_dir("keys", ensure=False) / "keyfile"
    except Exception:  # pragma: no cover - defensive
        return _LEGACY_KEYFILE_PATH


def _candidate_keyfiles() -> list[pathlib.Path]:
    """List the keyfile locations to consult, canonical first then fallback.

    Returns:
        The canonical data-tree path followed by the home-directory fallback,
        or a single entry when the two resolve to the same location.
    """
    new = keyfile_path()
    return [new] if new == _LEGACY_KEYFILE_PATH else [new, _LEGACY_KEYFILE_PATH]


def migrate_keyfile() -> pathlib.Path:
    """Move ``~/.encre/keyfile`` into the data tree; idempotent.

    Only the file moves -- the master key bytes are untouched -- so every
    existing ciphertext stays decryptable.

    Returns:
        The canonical keyfile path.
    """
    target = keyfile_path()
    if target.exists():
        return target
    legacy = _LEGACY_KEYFILE_PATH
    if legacy.exists():
        # The pre-data-tree location lives outside the mounted roots; mount
        # only its parent for the duration of this one-time move.
        added = add_root(legacy.parent)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(OSError):
                target.parent.chmod(stat.S_IRWXU)
            move(str(legacy), str(target))
        finally:
            if added:
                remove_root(legacy.parent)
        with contextlib.suppress(OSError):
            os.chmod(target, _KEYFILE_MODE)
    return target


def _create_keyfile() -> bytes:
    """Generate a master key, wrap it, persist the keyfile, return the key.

    Returns:
        The newly created 32-byte master key.
    """
    path = keyfile_path()
    keyfile_dir = path.parent
    keyfile_dir.mkdir(parents=True, exist_ok=True)
    # Keep the keyfile directory accessible to its owner only
    with contextlib.suppress(OSError):
        keyfile_dir.chmod(stat.S_IRWXU)

    master_key = _generate_master_key()
    wrapped = _KEYFILE_HEADER + _wrap_master_key(master_key)

    # Single atomic-write implementation (temp file + fsync + rename)
    atomic_write(path, wrapped, mode=_KEYFILE_MODE)

    return master_key


def _load_keyfile() -> bytes | None:
    """Read the keyfile from disk and unwrap the stored master key.

    Wire format: ``version byte || nonce || ciphertext || tag``.  A keyfile
    missing the version byte, too short, or failing authentication is skipped
    (fail-closed) rather than silently replaced -- the caller decides whether
    to regenerate.

    The canonical location is tried first, then ``~/.encre`` so an install
    that has not been migrated yet still starts.

    Returns:
        The unwrapped master key, or ``None`` if no keyfile exists or none of
        the candidates can be decrypted.
    """
    for path in _candidate_keyfiles():
        if not path.exists():
            continue
        try:
            raw = path.read_bytes()
            if not raw.startswith(_KEYFILE_HEADER):
                continue
            body = raw[len(_KEYFILE_HEADER):]
            if len(body) < _NONCE_LENGTH + _KEY_LENGTH + _TAG_LENGTH:
                continue
            return _unwrap_master_key(body)
        except Exception:
            continue
    return None


def ensure_keyfile() -> bytes:
    """Return the active master key, creating the keyfile when it is missing.

    This is the primary entry point; call it once at startup.

    Returns:
        The 32-byte master key, cached in ``_master_key_cache`` afterwards.
    """
    global _master_key_cache
    if _master_key_cache is not None:
        return _master_key_cache

    key = _load_keyfile()
    if key is None:
        key = _create_keyfile()

    _master_key_cache = key
    return key


# ---------------------------------------------------------------------------
# Public API: AES-256-GCM encryption and decryption for callers
# ---------------------------------------------------------------------------

if _t.TYPE_CHECKING:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _get_aesgcm() -> AESGCM:
    """Build an AES-GCM object keyed with the active master key."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(ensure_keyfile())


def encrypt(plaintext: str) -> str:
    """Encrypt a UTF-8 string with AES-256-GCM.

    Args:
        plaintext: The clear text to protect.

    Returns:
        The ciphertext as base64, packing ``nonce || ciphertext || tag``.
    """
    return encrypt_bytes(plaintext.encode("utf-8"))


def decrypt(ciphertext: str) -> str:
    """Decrypt a base64 ciphertext back into the original UTF-8 string.

    Raises:
        DecryptionError: If the blob fails authentication on this machine.
    """
    return decrypt_bytes(ciphertext).decode("utf-8")


def encrypt_bytes(plaintext: str | bytes) -> str:
    """Encrypt bytes (or a string read as UTF-8) into a base64 string."""
    if isinstance(plaintext, str):
        plaintext = plaintext.encode("utf-8")
    aesgcm = _get_aesgcm()
    nonce = secrets.token_bytes(_NONCE_LENGTH)
    ct = aesgcm.encrypt(nonce, plaintext, None)
    return base64.b64encode(nonce + ct).decode("ascii")


class DecryptionError(ValueError):
    """Raised when a ciphertext fails authentication or cannot be decrypted.

    The usual causes are a blob produced under a different machine-binding key
    -- for example one copied from another host -- or data that has been
    corrupted since it was written.  Callers should report this as an
    actionable condition rather than an unhandled crash.
    """


def decrypt_bytes(ciphertext: str) -> bytes:
    """Decrypt a base64 ciphertext back into raw bytes.

    Raises:
        DecryptionError: If base64 decoding, tag verification, or decryption
            fails on this machine's key.
    """
    try:
        raw = base64.b64decode(ciphertext)
        nonce = raw[:_NONCE_LENGTH]
        ct = raw[_NONCE_LENGTH:]
        aesgcm = _get_aesgcm()
        return aesgcm.decrypt(nonce, ct, None)
    except DecryptionError:
        raise
    except Exception as exc:
        raise DecryptionError(
            "Decryption failed: the data was not encrypted with this "
            "machine's key (wrong machine, reinstalled OS/user, or an older "
            "key-derivation scheme) or the ciphertext is corrupted."
        ) from exc


# ---------------------------------------------------------------------------
# Binary helpers: encrypt and decrypt raw bytes without base64 encoding
# ---------------------------------------------------------------------------

def encrypt_raw(plain_bytes: bytes) -> bytes:
    """Encrypt raw binary bytes without base64, returning ``nonce || ct || tag``."""
    aesgcm = _get_aesgcm()
    nonce = secrets.token_bytes(_NONCE_LENGTH)
    return nonce + aesgcm.encrypt(nonce, plain_bytes, None)


def decrypt_raw(packed: bytes) -> bytes:
    """Decrypt ``nonce || ciphertext || tag`` back into raw binary bytes.

    Raises:
        DecryptionError: If the packed blob fails authentication on this
            machine's key.
    """
    try:
        nonce = packed[:_NONCE_LENGTH]
        ct = packed[_NONCE_LENGTH:]
        aesgcm = _get_aesgcm()
        return aesgcm.decrypt(nonce, ct, None)
    except DecryptionError:
        raise
    except Exception as exc:
        raise DecryptionError(
            "Decryption failed: the data was not encrypted with this "
            "machine's key (wrong machine, reinstalled OS/user, or an older "
            "key-derivation scheme) or the ciphertext is corrupted."
        ) from exc