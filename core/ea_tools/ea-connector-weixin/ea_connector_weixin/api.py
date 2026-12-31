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

"""iLink HTTP API and CDN media transfer helpers."""

import asyncio


import json


import mimetypes


from typing import Any, Dict, Optional

from urllib.parse import quote

import aiohttp


from .common import (
    ILINK_APP_ID,
    ILINK_APP_CLIENT_VERSION,
    EP_GET_UPDATES,
    EP_SEND_MESSAGE,
    EP_SEND_TYPING,
    EP_GET_CONFIG,
    EP_GET_UPLOAD_URL,
    API_TIMEOUT_MS,
    CONFIG_TIMEOUT_MS,
    ITEM_TEXT,
    MSG_TYPE_BOT,
    MSG_STATE_FINISH,
    _json_dumps,
)
from encre.pluginapi.system import get_logger
from .crypto import (
    _aes128_ecb_decrypt,
    _base_info,
    _headers,
    _parse_aes_key,
    _assert_weixin_cdn_url,
)

logger = get_logger(__name__)


def _cdn_download_url(cdn_base_url: str, encrypted_query_param: str) -> str:
    """Build a CDN download URL from an ``encrypted_query_param``.

    The parameter must be fully percent-encoded because it is itself a signed
    base64-ish token that may contain characters invalid in a query string.

    Args:
        cdn_base_url: CDN root, trailing slash tolerated.
        encrypted_query_param: Signed download token from the iLink item.

    Returns:
        The absolute download URL.
    """
    return f"{cdn_base_url.rstrip('/')}/download?encrypted_query_param={quote(encrypted_query_param, safe='')}"


def _cdn_upload_url(cdn_base_url: str, upload_param: str, filekey: str) -> str:
    """Build a CDN upload URL when the API returns only ``upload_param``.

    ``getuploadurl`` prefers to hand back a ready ``upload_full_url``; when it
    does not, this reconstructs the equivalent endpoint so the caller has one
    code path regardless of which form the server chose.

    Args:
        cdn_base_url: CDN root.
        upload_param: Signed upload credential.
        filekey: Client-chosen opaque file key.

    Returns:
        The absolute upload URL.
    """
    return f"{cdn_base_url.rstrip('/')}/upload?encrypted_query_param={quote(upload_param, safe='')}&filekey={quote(filekey, safe='')}"


async def _api_post(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    endpoint: str,
    payload: Dict[str, Any],
    token: Optional[str],
    timeout_ms: int,
) -> Dict[str, Any]:
    """POST a JSON body to one iLink endpoint and return the parsed envelope.

    Timeout is enforced with `asyncio.wait_for` rather than aiohttp's
    ``ClientTimeout`` because these calls are sometimes awaited from another
    thread via ``asyncio.run_coroutine_threadsafe()`` (cron pushes); aiohttp's
    client timeout context then raises
    "Timeout context manager should be used inside a task". Bounding the call
    with ``wait_for`` works identically from either entry point.

    Args:
        session: The caller-owned ``ClientSession``.
        base_url: iLink host for this account.
        endpoint: Relative endpoint from the ``EP_*`` constants.
        payload: Request body, merged with ``base_info``.
        token: Bearer token, or ``None`` for unauthenticated calls.
        timeout_ms: Timeout in milliseconds.

    Returns:
        The parsed JSON response envelope, including error codes for the caller
        to inspect.

    Raises:
        RuntimeError: On a non-2xx HTTP status, with a truncated body excerpt.
        asyncio.TimeoutError: When the call exceeds *timeout_ms*.
    """
    body = _json_dumps({**payload, "base_info": _base_info()})
    url = f"{base_url.rstrip('/')}/{endpoint}"

    # Use asyncio.wait_for() instead of aiohttp ClientTimeout to avoid
    # "Timeout context manager should be used inside a task" errors when
    # invoked via asyncio.run_coroutine_threadsafe() from cron jobs.
    async def _do() -> Dict[str, Any]:
        """Issue the POST and return the decoded envelope.

        Isolated into a closure so `asyncio.wait_for` bounds the whole
        request-plus-decode exchange with one deadline, instead of racing the
        body read against the connect timeout.
        """
        async with session.post(url, data=body, headers=_headers(token, body)) as response:
            raw = await response.text()
            if not response.ok:
                raise RuntimeError(f"iLink POST {endpoint} HTTP {response.status}: {raw[:200]}")
            return json.loads(raw)

    return await asyncio.wait_for(_do(), timeout=timeout_ms / 1000)


async def _api_get(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    endpoint: str,
    timeout_ms: int,
) -> Dict[str, Any]:
    """GET one iLink endpoint and return the parsed envelope.

    Used only by the unauthenticated QR flow, which needs no bearer token and
    therefore omits the auth headers entirely. Timeout handling mirrors
    `_api_post` for the same threading reason.

    Args:
        session: The caller-owned ``ClientSession``.
        base_url: iLink host.
        endpoint: Relative endpoint, optionally with a query string already
            appended by the caller.
        timeout_ms: Timeout in milliseconds.

    Returns:
        The parsed JSON response envelope.

    Raises:
        RuntimeError: On a non-2xx HTTP status.
        asyncio.TimeoutError: When the call exceeds *timeout_ms*.
    """
    url = f"{base_url.rstrip('/')}/{endpoint}"
    headers = {
        "iLink-App-Id": ILINK_APP_ID,
        "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
    }

    # Use asyncio.wait_for() instead of aiohttp ClientTimeout to avoid
    # "Timeout context manager should be used inside a task" errors when
    # invoked via asyncio.run_coroutine_threadsafe() from cron jobs.
    async def _do() -> Dict[str, Any]:
        """Issue the GET and return the decoded envelope.

        Same closure-and-deadline rationale as the POST variant.
        """
        async with session.get(url, headers=headers) as response:
            raw = await response.text()
            if not response.ok:
                raise RuntimeError(f"iLink GET {endpoint} HTTP {response.status}: {raw[:200]}")
            return json.loads(raw)

    return await asyncio.wait_for(_do(), timeout=timeout_ms / 1000)


async def _get_updates(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    token: str,
    sync_buf: str,
    timeout_ms: int,
) -> Dict[str, Any]:
    """Long-poll for new messages, resuming from *sync_buf*.

    ``get_updates_buf`` is the server's cursor. Passing it back unchanged means
    the server only returns messages received after the previous poll, which is
    what makes this a push-style loop on top of a pull API.

    A timeout is not an error here: it means "no new messages within the hold",
    so the cursor is echoed back unchanged and the caller continues immediately
    rather than sleeping.

    Args:
        session: The poll ``ClientSession``.
        base_url: iLink host.
        token: Bearer token.
        sync_buf: Cursor from the previous successful poll.
        timeout_ms: Hold time in milliseconds.

    Returns:
        The response envelope, or a synthetic empty envelope on timeout.
    """
    try:
        return await _api_post(
            session,
            base_url=base_url,
            endpoint=EP_GET_UPDATES,
            payload={"get_updates_buf": sync_buf},
            token=token,
            timeout_ms=timeout_ms,
        )
    except asyncio.TimeoutError:
        return {"ret": 0, "msgs": [], "get_updates_buf": sync_buf}


async def _send_message(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    token: str,
    to: str,
    text: str,
    context_token: Optional[str],
    client_id: str,
) -> Dict[str, Any]:
    """Send a text message via the iLink ``sendmessage`` endpoint.

    ``message_type`` must be ``MSG_TYPE_BOT`` and ``message_state`` must be
    ``MSG_STATE_FINISH``; partial states are reserved for server-side streaming
    that this adapter does not implement. ``from_user_id`` is deliberately left
    empty because the server derives the sender from the bearer token.

    Args:
        session: The send ``ClientSession``.
        base_url: iLink host.
        token: Bearer token.
        to: Destination peer id.
        text: Message body, guaranteed non-empty by the caller.
        context_token: Peer token to echo, or ``None`` to send tokenless.
        client_id: Client-generated idempotency id.

    Returns:
        The raw response envelope, which callers inspect for ``ret`` and
        ``errcode`` because iLink reports failures in-band rather than over HTTP.

    Raises:
        ValueError: When *text* is empty or whitespace-only.
    """
    if not text or not text.strip():
        raise ValueError("_send_message: text must not be empty")
    message: Dict[str, Any] = {
        "from_user_id": "",
        "to_user_id": to,
        "client_id": client_id,
        "message_type": MSG_TYPE_BOT,
        "message_state": MSG_STATE_FINISH,
        "item_list": [{"type": ITEM_TEXT, "text_item": {"text": text}}],
    }
    if context_token:
        message["context_token"] = context_token
    return await _api_post(
        session,
        base_url=base_url,
        endpoint=EP_SEND_MESSAGE,
        payload={"msg": message},
        token=token,
        timeout_ms=API_TIMEOUT_MS,
    )


async def _send_typing(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    token: str,
    to_user_id: str,
    typing_ticket: str,
    status: int,
) -> None:
    """Emit a typing indicator for a peer.

    Requires a ticket from `_get_config`; iLink ignores typing requests
    without one. The call is fire-and-forget from the caller's perspective and
    therefore uses the shorter config timeout rather than the message timeout.

    Args:
        session: The send ``ClientSession``.
        base_url: iLink host.
        token: Bearer token.
        to_user_id: Peer to signal.
        typing_ticket: Ticket minted by ``getconfig``.
        status: ``TYPING_START`` or ``TYPING_STOP``.
    """
    await _api_post(
        session,
        base_url=base_url,
        endpoint=EP_SEND_TYPING,
        payload={
            "ilink_user_id": to_user_id,
            "typing_ticket": typing_ticket,
            "status": status,
        },
        token=token,
        timeout_ms=CONFIG_TIMEOUT_MS,
    )


async def _get_config(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    token: str,
    user_id: str,
    context_token: Optional[str],
) -> Dict[str, Any]:
    """Fetch per-peer config, which is where typing tickets are minted.

    Args:
        session: The caller-owned ``ClientSession``.
        base_url: iLink host.
        token: Bearer token.
        user_id: Peer to fetch config for.
        context_token: Peer token when one is known; echoing it improves the
            chance the server issues a valid ticket.

    Returns:
        The response envelope, from which the caller reads ``typing_ticket``.
    """
    payload: Dict[str, Any] = {"ilink_user_id": user_id}
    if context_token:
        payload["context_token"] = context_token
    return await _api_post(
        session,
        base_url=base_url,
        endpoint=EP_GET_CONFIG,
        payload=payload,
        token=token,
        timeout_ms=CONFIG_TIMEOUT_MS,
    )


async def _get_upload_url(
    session: "aiohttp.ClientSession",
    *,
    base_url: str,
    token: str,
    to_user_id: str,
    media_type: int,
    filekey: str,
    rawsize: int,
    rawfilemd5: str,
    filesize: int,
    aeskey_hex: str,
) -> Dict[str, Any]:
    """Request a pre-signed CDN upload slot for one media object.

    The server needs the plaintext digest and size up front so it can verify
    the ciphertext it receives is the expected payload. ``filesize`` must be
    the *post-padding* length, computed by `_aes_padded_size`, not the
    plaintext size, or the subsequent upload is rejected as a length mismatch.

    Args:
        session: The send ``ClientSession``.
        base_url: iLink host.
        token: Bearer token.
        to_user_id: Destination peer.
        media_type: One of the ``MEDIA_*`` discriminants.
        filekey: Opaque client-chosen key.
        rawsize: Plaintext byte count.
        rawfilemd5: MD5 of the plaintext.
        filesize: Padded ciphertext byte count.
        aeskey_hex: Hex representation of the freshly generated AES key.

    Returns:
        The response envelope containing ``upload_param`` and/or
        ``upload_full_url``.
    """
    return await _api_post(
        session,
        base_url=base_url,
        endpoint=EP_GET_UPLOAD_URL,
        payload={
            "filekey": filekey,
            "media_type": media_type,
            "to_user_id": to_user_id,
            "rawsize": rawsize,
            "rawfilemd5": rawfilemd5,
            "filesize": filesize,
            "no_need_thumb": True,
            "aeskey": aeskey_hex,
        },
        token=token,
        timeout_ms=API_TIMEOUT_MS,
    )


async def _upload_ciphertext(
    session: "aiohttp.ClientSession",
    *,
    ciphertext: bytes,
    upload_url: str,
) -> str:
    """POST encrypted media to the CDN and return the download reference.

    Both possible URL shapes (a constructed CDN endpoint or a direct
    ``upload_full_url``) are consumed the same way: a POST with the raw
    ciphertext as the body. The CDN answers with the
    ``x-encrypted-param`` response header, which is the token that later gets
    embedded in the message item, so a 200 without that header is a protocol
    failure rather than a success.

    Args:
        session: The send ``ClientSession``.
        ciphertext: AES-128-ECB ciphertext to upload.
        upload_url: Either a constructed CDN URL or the server-provided direct
            URL.

    Returns:
        The ``x-encrypted-param`` value from the CDN response.

    Raises:
        RuntimeError: On a non-200 status or when the reference header is absent.
        asyncio.TimeoutError: After 120 seconds, generous because media uploads
            can be large.
    """

    # Use asyncio.wait_for() instead of aiohttp ClientTimeout to avoid
    # "Timeout context manager should be used inside a task" errors when
    # invoked via asyncio.run_coroutine_threadsafe() from cron jobs.
    async def _do_upload() -> str:
        """POST the ciphertext and return the CDN download reference.

        The ``x-encrypted-param`` header is extracted before the body is
        drained so a header-only success is not mistaken for a body error, and
        the body is still fully read to keep the connection reusable.
        """
        async with session.post(upload_url, data=ciphertext, headers={"Content-Type": "application/octet-stream"}) as response:
            if response.status == 200:
                encrypted_param = response.headers.get("x-encrypted-param")
                if encrypted_param:
                    await response.read()
                    return encrypted_param
                raw = await response.text()
                raise RuntimeError(f"CDN upload missing x-encrypted-param header: {raw[:200]}")
            raw = await response.text()
            raise RuntimeError(f"CDN upload HTTP {response.status}: {raw[:200]}")

    return await asyncio.wait_for(_do_upload(), timeout=120)


async def _download_bytes(
    session: "aiohttp.ClientSession",
    *,
    url: str,
    timeout_seconds: float = 60.0,
) -> bytes:
    """Fetch raw bytes from a URL without content-type negotiation.

    Timeout is enforced with `asyncio.wait_for` for the same threading
    reason as the iLink calls.

    Args:
        session: The caller-owned ``ClientSession``.
        url: Fully qualified media URL.
        timeout_seconds: Per-call deadline in seconds.

    Returns:
        The downloaded bytes.

    Raises:
        aiohttp.ClientResponseError: On a non-2xx HTTP status.
        asyncio.TimeoutError: When the download exceeds the deadline.
    """

    # Use asyncio.wait_for() instead of aiohttp ClientTimeout to avoid
    # "Timeout context manager should be used inside a task" errors.
    async def _do_download() -> bytes:
        """Fetch the URL and return the full body.

        ``raise_for_status`` is used here rather than a manual status check so
        the resulting `aiohttp.ClientResponseError` carries the URL and
        status that the media-download callers log.
        """
        async with session.get(url) as response:
            response.raise_for_status()
            return await response.read()

    return await asyncio.wait_for(_do_download(), timeout=timeout_seconds)


def _media_reference(item: Dict[str, Any], key: str) -> Dict[str, Any]:
    """Safely reach the nested ``media`` sub-object of a message item.

    Items are shaped inconsistently across media types and some fields are
    absent on older payloads, so the chain is flattened with fallbacks instead
    of raising on a missing key.

    Args:
        item: Raw message item.
        key: Item sub-key such as ``"image_item"``.

    Returns:
        The ``media`` mapping, or an empty dict when absent.
    """
    return (item.get(key) or {}).get("media") or {}


async def _download_and_decrypt_media(
    session: "aiohttp.ClientSession",
    *,
    cdn_base_url: str,
    encrypted_query_param: Optional[str],
    aes_key_b64: Optional[str],
    full_url: Optional[str],
    timeout_seconds: float,
) -> bytes:
    """Fetch and decrypt one inbound media object.

    Two delivery forms exist and both are supported: the preferred CDN path
    built from ``encrypted_query_param``, and the legacy ``full_url`` form that
    requires the SSRF allowlist check first. Decryption only runs when a key is
    present, so unencrypted legacy payloads pass through untouched.

    Args:
        session: The poll ``ClientSession``, reused because this runs on the
            inbound path.
        cdn_base_url: CDN root used to build the preferred URL.
        encrypted_query_param: Signed CDN download token.
        aes_key_b64: Base64 key material, or ``None`` for plaintext payloads.
        full_url: Legacy direct URL, validated before fetch.
        timeout_seconds: Download deadline.

    Returns:
        Decrypted media bytes.

    Raises:
        RuntimeError: When neither download form is available.
        ValueError: When the key is malformed or the URL is not allowlisted.
    """
    if encrypted_query_param:
        raw = await _download_bytes(
            session,
            url=_cdn_download_url(cdn_base_url, encrypted_query_param),
            timeout_seconds=timeout_seconds,
        )
    elif full_url:
        _assert_weixin_cdn_url(full_url)
        raw = await _download_bytes(session, url=full_url, timeout_seconds=timeout_seconds)
    else:
        raise RuntimeError("media item had neither encrypt_query_param nor full_url")
    if aes_key_b64:
        raw = _aes128_ecb_decrypt(raw, _parse_aes_key(aes_key_b64))
    return raw


def _mime_from_filename(filename: str) -> str:
    """Guess a MIME type from a filename, defaulting to opaque binary.

    Args:
        filename: Uploaded or received file name.

    Returns:
        The guessed MIME type, or ``application/octet-stream`` when unknown.
    """
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"
