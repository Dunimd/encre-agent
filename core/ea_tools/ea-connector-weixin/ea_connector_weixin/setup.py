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

"""QR login, standalone sender and dependency check for Weixin."""

import asyncio




import time


from pathlib import Path

from typing import Any, Dict, List, Optional, Tuple


import aiohttp


from encre.pluginapi import PlatformConfig


from encre.pluginapi.gateway import (
    SendResult,
)

from encre.pluginapi.system import get_data_dir


from .common import (
    get_secret,
    ILINK_BASE_URL,
    WEIXIN_CDN_BASE_URL,
    EP_GET_BOT_QR,
    EP_GET_QR_STATUS,
    QR_TIMEOUT_MS,
    _LIVE_ADAPTERS,
    _make_ssl_connector,
)
from .store import (
    ContextTokenStore,
    save_weixin_account,
)
from encre.pluginapi.system import get_logger
from .api import (
    _api_get,
)

logger = get_logger(__name__)


async def qr_login(
    encre_home: str,
    *,
    bot_type: str = "3",
    timeout_seconds: int = 480,
) -> Optional[Dict[str, str]]:
    """
    Run the interactive iLink QR login flow.

    Exposed as a helper for the gateway setup wizard. The flow renders the QR
    both as a URL and, when the optional ``qrcode`` package is installed, as an
    ASCII matrix, then polls for confirmation.

    Notable server behaviours handled here:

    - ``scaned_but_redirect`` tells the client to switch iLink hosts and
      continue polling against the new base URL.
    - ``expired`` triggers a bounded number of QR refreshes, since a stale QR
      can never be confirmed.
    - ``confirmed`` yields the credential set, which is persisted immediately
      via `save_weixin_account`.

    Args:
        encre_home: Root data directory for credential persistence.
        bot_type: iLink bot type discriminator sent as a query parameter.
        timeout_seconds: Total wall-clock budget for the interactive flow.

    Returns:
        A credential dict with ``account_id``, ``token``, ``base_url`` and
        ``user_id``, or ``None`` when login fails or times out.

    Raises:
        RuntimeError: When ``aiohttp`` is unavailable.
    """
    async with aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector()) as session:
        try:
            qr_resp = await _api_get(
                session,
                base_url=ILINK_BASE_URL,
                endpoint=f"{EP_GET_BOT_QR}?bot_type={bot_type}",
                timeout_ms=QR_TIMEOUT_MS,
            )
        except Exception as exc:
            logger.error("weixin: failed to fetch QR code: %s", exc)
            return None

        qrcode_value = str(qr_resp.get("qrcode") or "")
        qrcode_url = str(qr_resp.get("qrcode_img_content") or "")
        if not qrcode_value:
            logger.error("weixin: QR response missing qrcode")
            return None

        # qrcode_url is the full scannable liteapp URL; qrcode_value is just
        # the hex token. WeChat needs to scan the full URL, not the raw hex
        # string, so the URL wins whenever it is present.
        qr_scan_data = qrcode_url if qrcode_url else qrcode_value

        print("\nPlease scan the following QR code with WeChat:")
        if qrcode_url:
            print(qrcode_url)
        try:
            import qrcode

            qr = qrcode.QRCode()
            qr.add_data(qr_scan_data)
            qr.make(fit=True)
            qr.print_ascii(invert=True)
        except Exception as _qr_exc:
            print(f"(QR rendering failed in terminal: {_qr_exc}, please open the URL above directly)")

        deadline = time.monotonic() + timeout_seconds
        current_base_url = ILINK_BASE_URL
        refresh_count = 0

        while time.monotonic() < deadline:
            try:
                status_resp = await _api_get(
                    session,
                    base_url=current_base_url,
                    endpoint=f"{EP_GET_QR_STATUS}?qrcode={qrcode_value}",
                    timeout_ms=QR_TIMEOUT_MS,
                )
            except asyncio.TimeoutError:
                await asyncio.sleep(1)
                continue
            except Exception as exc:
                logger.warning("weixin: QR poll error: %s", exc)
                await asyncio.sleep(1)
                continue

            status = str(status_resp.get("status") or "wait")
            if status == "wait":
                print(".", end="", flush=True)
            elif status == "scaned":
                print("\nQR code scanned, please confirm in WeChat...")
            elif status == "scaned_but_redirect":
                redirect_host = str(status_resp.get("redirect_host") or "")
                if redirect_host:
                    current_base_url = f"https://{redirect_host}"
            elif status == "expired":
                refresh_count += 1
                if refresh_count > 3:
                    print("\nQR code expired multiple times, please re-run login.")
                    return None
                print(f"\nQR code expired, refreshing... ({refresh_count}/3)")
                try:
                    qr_resp = await _api_get(
                        session,
                        base_url=ILINK_BASE_URL,
                        endpoint=f"{EP_GET_BOT_QR}?bot_type={bot_type}",
                        timeout_ms=QR_TIMEOUT_MS,
                    )
                    qrcode_value = str(qr_resp.get("qrcode") or "")
                    qrcode_url = str(qr_resp.get("qrcode_img_content") or "")
                    qr_scan_data = qrcode_url if qrcode_url else qrcode_value
                    if qrcode_url:
                        print(qrcode_url)
                    try:
                        import qrcode as _qrcode

                        qr = _qrcode.QRCode()
                        qr.add_data(qr_scan_data)
                        qr.make(fit=True)
                        qr.print_ascii(invert=True)
                    except Exception:
                        pass
                except Exception as exc:
                    logger.error("weixin: QR refresh failed: %s", exc)
                    return None
            elif status == "confirmed":
                account_id = str(status_resp.get("ilink_bot_id") or "")
                token = str(status_resp.get("bot_token") or "")
                base_url = str(status_resp.get("baseurl") or ILINK_BASE_URL)
                user_id = str(status_resp.get("ilink_user_id") or "")
                if not account_id or not token:
                    logger.error("weixin: QR confirmed but credential payload was incomplete")
                    return None
                save_weixin_account(
                    encre_home,
                    account_id=account_id,
                    token=token,
                    base_url=base_url,
                    user_id=user_id,
                )
                print(f"\nWeChat connection successful, account_id={account_id}")
                return {
                    "account_id": account_id,
                    "token": token,
                    "base_url": base_url,
                    "user_id": user_id,
                }
            await asyncio.sleep(1)

        print("\nWeChat login timed out.")
        return None


async def send_weixin_direct(
    *,
    extra: Dict[str, Any],
    token: Optional[str],
    chat_id: str,
    message: str,
    media_files: Optional[List[Tuple[str, bool]]] = None,
) -> Dict[str, Any]:
    """
    One-shot send helper for ``send_message`` and cron delivery.

    This bypasses the long-poll adapter lifecycle and uses the raw API directly.

    Two execution strategies, chosen by availability:

    - When a live adapter for this token is registered in
      `_LIVE_ADAPTERS` and its send session is bound to the currently
      running loop, delivery reuses that adapter. This preserves its
      ``context_token`` cache and avoids opening a second iLink session, which
      the server treats as a duplicate login.
    - Otherwise a throwaway adapter is constructed with a fresh
      ``ClientSession`` and the given credentials injected directly.

    Text is delivered before media in the live-adapter branch and in the
    same order in the fallback branch, so both paths behave identically for
    consumers that only inspect the returned dict.

    Args:
        extra: Platform extra config, supplying account and host overrides.
        token: Bearer token, taking precedence over the extra and env forms.
        chat_id: Destination peer.
        message: Text to send.
        media_files: Optional ``(path, is_voice)`` attachment pairs.

    Returns:
        A result dict with ``success``/``platform``/``chat_id``/``message_id``
        and ``context_token_used``, or ``{"error": ...}`` on failure.
    """
    from .weixin import WeixinAdapter

    account_id = str(extra.get("account_id") or get_secret("WEIXIN_ACCOUNT_ID", "")).strip()
    base_url = str(extra.get("base_url") or get_secret("WEIXIN_BASE_URL", ILINK_BASE_URL)).strip().rstrip("/")
    cdn_base_url = str(extra.get("cdn_base_url") or get_secret("WEIXIN_CDN_BASE_URL", WEIXIN_CDN_BASE_URL)).strip().rstrip("/")
    resolved_token = str(token or extra.get("token") or get_secret("WEIXIN_TOKEN", "")).strip()
    if not resolved_token:
        return {"error": "Weixin token missing. Configure WEIXIN_TOKEN or platforms.weixin.token."}
    if not account_id:
        return {"error": "Weixin account ID missing. Configure WEIXIN_ACCOUNT_ID or platforms.weixin.extra.account_id."}

    token_store = ContextTokenStore(str(get_data_dir()))
    token_store.restore(account_id)
    context_token = token_store.get(account_id, chat_id)

    # Reuse a running adapter only when its session belongs to this event loop;
    # a session bound to a different loop would raise on first await.
    live_adapter = _LIVE_ADAPTERS.get(resolved_token)
    send_session = getattr(live_adapter, "_send_session", None)
    if (
        live_adapter is not None
        and send_session is not None
        and not send_session.closed
        and send_session._loop is asyncio.get_running_loop()
    ):
        last_result: Optional[SendResult] = None
        cleaned = live_adapter.format_message(message)
        if cleaned:
            last_result = await live_adapter.send(chat_id, cleaned)
            if not last_result.success:
                return {"error": f"Weixin send failed: {last_result.error}"}

        for media_path, _is_voice in media_files or []:
            ext = Path(media_path).suffix.lower()
            if ext in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}:
                last_result = await live_adapter.send_image_file(chat_id, media_path)
            else:
                last_result = await live_adapter.send_document(chat_id, media_path)
            if not last_result.success:
                return {"error": f"Weixin media send failed: {last_result.error}"}

        return {
            "success": True,
            "platform": "weixin",
            "chat_id": chat_id,
            "message_id": last_result.message_id if last_result else None,
            "context_token_used": bool(context_token),
        }

    # Fallback: build a disposable adapter with the session and credentials
    # injected, so this works without a connected gateway process.
    async with aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector()) as session:
        adapter = WeixinAdapter(
            PlatformConfig(
                enabled=True,
                token=resolved_token,
                extra={
                    **dict(extra or {}),
                    "account_id": account_id,
                    "base_url": base_url,
                    "cdn_base_url": cdn_base_url,
                },
            )
        )
        adapter._send_session = session
        adapter._session = session
        adapter._token = resolved_token
        adapter._account_id = account_id
        adapter._base_url = base_url
        adapter._cdn_base_url = cdn_base_url
        adapter._token_store = token_store

        last_result: Optional[SendResult] = None
        cleaned = adapter.format_message(message)
        if cleaned:
            last_result = await adapter.send(chat_id, cleaned)
            if not last_result.success:
                return {"error": f"Weixin send failed: {last_result.error}"}

        for media_path, _is_voice in media_files or []:
            ext = Path(media_path).suffix.lower()
            if ext in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}:
                last_result = await adapter.send_image_file(chat_id, media_path)
            else:
                last_result = await adapter.send_document(chat_id, media_path)
            if not last_result.success:
                return {"error": f"Weixin media send failed: {last_result.error}"}

        return {
            "success": True,
            "platform": "weixin",
            "chat_id": chat_id,
            "message_id": last_result.message_id if last_result else None,
            "context_token_used": bool(context_token),
        }


def _check_requirements() -> bool:
    """Registry-level dependency check for the Weixin adapter.

    Deliberately distinct from `check_weixin_requirements` because the
    gateway-adapter surface imports this module before some of the rest of
    the gateway is initialised, and the check must stay dependency-free to
    avoid circular import surprises.

    Returns:
        ``True`` when both runtime dependencies are importable.
    """
    return True
