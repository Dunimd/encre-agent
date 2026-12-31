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

"""AES/ECB transport helpers for the iLink protocol."""


import base64




import secrets

import struct


from typing import Any, Dict, Optional

from urllib.parse import urlparse


from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


from encre.pluginapi.system import get_logger
from .common import (
    ILINK_APP_ID,
    CHANNEL_VERSION,
    ILINK_APP_CLIENT_VERSION,
    _WEIXIN_CDN_ALLOWLIST,
)

logger = get_logger(__name__)


def _pkcs7_pad(data: bytes, block_size: int = 16) -> bytes:
    """Apply PKCS#7 padding to a multiple of *block_size*.

    AES operates on 16-byte blocks and iLink's CDN expects PKCS#7 padding even
    when the input already lands on a block boundary, in which case a full
    extra block of 0x10 is appended.

    Args:
        data: Plaintext to pad.
        block_size: Cipher block size, 16 for AES.

    Returns:
        Padded plaintext, always a positive multiple of ``block_size``.
    """
    pad_len = block_size - (len(data) % block_size)
    return data + bytes([pad_len] * pad_len)


def _aes128_ecb_encrypt(plaintext: bytes, key: bytes) -> bytes:
    """Encrypt *plaintext* with AES-128 in ECB mode.

    ECB is mandated by the WeChat CDN protocol rather than chosen here: every
    block is encrypted independently with no chaining, which means identical
    plaintext blocks produce identical ciphertext blocks. That is a deliberate
    trade-off made by the protocol, so callers must not assume semantic
    security beyond what the server's own ``encrypted_query_param`` provides.

    Args:
        plaintext: Bytes to encrypt; padded internally.
        key: 16-byte AES key.

    Returns:
        Padded then encrypted ciphertext.
    """
    cipher = Cipher(algorithms.AES(key), modes.ECB(), backend=default_backend())
    encryptor = cipher.encryptor()
    return encryptor.update(_pkcs7_pad(plaintext)) + encryptor.finalize()


def _aes128_ecb_decrypt(ciphertext: bytes, key: bytes) -> bytes:
    """Decrypt AES-128 ECB ciphertext and strip PKCS#7 padding.

    Padding is only stripped when it is well-formed (length in range and every
    padding byte equal to that length). Anything else is returned untouched, so
    a malformed or non-padded payload degrades to raw bytes instead of raising
    and losing the whole download.

    Args:
        ciphertext: Ciphertext from the CDN.
        key: 16-byte AES key.

    Returns:
        Decrypted plaintext, with padding removed when it validates.
    """
    cipher = Cipher(algorithms.AES(key), modes.ECB(), backend=default_backend())
    decryptor = cipher.decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    if not padded:
        return padded
    pad_len = padded[-1]
    if 1 <= pad_len <= 16 and padded.endswith(bytes([pad_len]) * pad_len):
        return padded[:-pad_len]
    return padded


def _aes_padded_size(size: int) -> int:
    """Return the ciphertext length for a plaintext of *size* bytes.

    ``getuploadurl`` requires the caller to declare ``filesize`` up front, and
    the server rejects the upload when it disagrees with the actual ciphertext
    length. Predicting the post-padding length locally avoids an upload round
    trip that would already have been rejected.

    Args:
        size: Plaintext byte count.

    Returns:
        The padded ciphertext length, always a multiple of 16.
    """
    return ((size + 1 + 15) // 16) * 16


def _random_wechat_uin() -> str:
    """Generate the random per-request ``X-WECHAT-UIN`` header value.

    iLink correlates requests by this header. Reusing one value across calls
    looks like a single device replaying traffic and invites throttling, so a
    fresh random 32-bit identifier is minted for every request and encoded as a
    base64 decimal string, matching what native WeChat clients send.

    Returns:
        A base64-encoded random UIN suitable for the header.
    """
    value = struct.unpack(">I", secrets.token_bytes(4))[0]
    return base64.b64encode(str(value).encode("utf-8")).decode("ascii")


def _base_info() -> Dict[str, Any]:
    """Return the ``base_info`` block merged into every iLink request.

    iLink reads ``channel_version`` to decide which server-side features a
    client may use. It is injected here rather than at each call site so the
    value cannot drift between endpoints.

    Returns:
        The envelope fragment merged into outgoing payloads.
    """
    return {"channel_version": CHANNEL_VERSION}


def _headers(token: Optional[str], body: str) -> Dict[str, str]:
    """Build the header set for one iLink request.

    Two properties matter here. First, ``Content-Length`` is computed from the
    already-serialised *body* rather than letting aiohttp infer it, so the body
    and headers can never disagree. Second, ``X-WECHAT-UIN`` is randomised per
    request, see `_random_wechat_uin`.

    Args:
        token: Bearer token, or ``None`` for unauthenticated QR endpoints.
        body: The serialised request body, used for length calculation.

    Returns:
        The header mapping for `_api_post`.
    """
    headers = {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "Content-Length": str(len(body.encode("utf-8"))),
        "X-WECHAT-UIN": _random_wechat_uin(),
        "iLink-App-Id": ILINK_APP_ID,
        "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _parse_aes_key(aes_key_b64: str) -> bytes:
    """Decode an iLink ``aes_key`` field into 16 raw key bytes.

    The protocol is inconsistent about encoding: image items embed the key as a
    hex string inside ``image_item.aeskey``, while ``media.aes_key`` carries a
    base64 blob that is either the raw 16 bytes or a 32-character hex string.
    Both shapes are accepted so a change in server encoding does not break media
    download.

    Args:
        aes_key_b64: Base64-encoded key material from the message item.

    Returns:
        The 16-byte AES key.

    Raises:
        ValueError: When the decoded length is neither 16 nor a 32-char hex
            string, meaning the key is malformed rather than merely re-encoded.
    """
    decoded = base64.b64decode(aes_key_b64)
    if len(decoded) == 16:
        return decoded
    if len(decoded) == 32:
        text = decoded.decode("ascii", errors="ignore")
        if text and all(ch in "0123456789abcdefABCDEF" for ch in text):
            return bytes.fromhex(text)
    raise ValueError(f"unexpected aes_key format ({len(decoded)} decoded bytes)")


def _assert_weixin_cdn_url(url: str) -> None:
    """Refuse to fetch from a host outside the WeChat CDN allowlist.

    Only ``full_url`` fetches need this guard, since the constructed
    ``encrypted_query_param`` path is derived from the configured CDN base.
    The check is applied before any network I/O so an SSRF attempt never opens
    a socket.

    Args:
        url: Candidate media URL to validate.

    Raises:
        ValueError: When the URL is unparseable, uses a non-http(s) scheme, or
            names a host outside `_WEIXIN_CDN_ALLOWLIST`.
    """
    try:
        parsed = urlparse(url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Unparseable media URL: {url!r}") from exc

    if scheme not in {"http", "https"}:
        raise ValueError(f"Media URL has disallowed scheme {scheme!r}; only http/https are permitted.")
    if host not in _WEIXIN_CDN_ALLOWLIST:
        raise ValueError(f"Media URL host {host!r} is not in the WeChat CDN allowlist. Refusing to fetch to prevent SSRF.")
