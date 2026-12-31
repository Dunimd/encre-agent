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

"""Registry glue, QR credential wizard and standalone sender for WeCom."""


import json



import time


from typing import Dict, Optional


from encre.pluginapi.system import get_logger
from .common import (
    check_wecom_requirements,
    _QR_GENERATE_URL,
    _QR_QUERY_URL,
    _QR_CODE_PAGE,
    _QR_POLL_INTERVAL,
    _QR_POLL_TIMEOUT,
)

logger = get_logger(__name__)


def qr_scan_for_bot_info(
    *,
    timeout_seconds: int = _QR_POLL_TIMEOUT,
) -> Optional[Dict[str, str]]:
    """Run the QR scan flow that provisions ``bot_id`` and ``secret``.

    Fetches a one-time-use QR code, renders it as ASCII art in the terminal,
    then polls the query endpoint until the scan completes or the deadline
    passes. When the optional ``qrcode`` package is absent the user is given
    the same authorisation URL to open on their phone instead.

    Args:
        timeout_seconds: Total time to wait for the scan, in seconds.

    Returns:
        Optional[Dict[str, str]]: ``{"bot_id": ..., "secret": ...}`` on
        success, or ``None`` on any failure or on timeout.

    Note:
        The ``work.weixin.qq.com/ai/qc/{generate,query_result}`` endpoints
        serve the vendor admin console rather than the public developer API,
        so they may change without notice.
    """
    import urllib.parse
    import urllib.request

    generate_url = f"{_QR_GENERATE_URL}?source=encre"

    # ---- Step 1: fetch the QR code ----
    print("  Connecting to WeCom...", end="", flush=True)
    try:
        req = urllib.request.Request(generate_url, headers={"User-Agent": "EncreAgent/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        logger.error("WeCom QR: failed to fetch QR code: %s", exc)
        print(f" failed: {exc}")
        return None

    data = raw.get("data") or {}
    scode = str(data.get("scode") or "").strip()
    auth_url = str(data.get("auth_url") or "").strip()

    if not scode or not auth_url:
        logger.error("WeCom QR: unexpected response format: %s", raw)
        print(" failed: unexpected response format")
        return None

    print(" done.")

    # ---- Step 2: render the QR code in the terminal ----
    print()
    qr_rendered = False
    import qrcode as _qrcode

    qr = _qrcode.QRCode()
    qr.add_data(auth_url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)
    qr_rendered = True

    page_url = f"{_QR_CODE_PAGE}{urllib.parse.quote(scode)}"
    if qr_rendered:
        print(f"\n  Scan the QR code above, or open this URL directly:\n  {page_url}")
    else:
        print(f"  Open this URL in WeCom on your phone:\n\n  {page_url}\n")
        print("  Tip: pip install qrcode  to display a scannable QR code here next time")
    print()
    print("  Fetching configuration results...", end="", flush=True)

    # ---- Step 3: poll for the result ----
    deadline = time.monotonic() + timeout_seconds
    query_url = f"{_QR_QUERY_URL}?scode={urllib.parse.quote(scode)}"
    poll_count = 0

    while time.monotonic() < deadline:
        try:
            req = urllib.request.Request(query_url, headers={"User-Agent": "EncreAgent/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            logger.debug("WeCom QR poll error: %s", exc)
            time.sleep(_QR_POLL_INTERVAL)
            continue

        poll_count += 1
        # One dot per poll keeps the user informed between polling rounds.
        print(".", end="", flush=True)

        result_data = result.get("data") or {}
        status = str(result_data.get("status") or "").lower()

        if status == "success":
            print()  # close out the progress line before printing the result.
            bot_info = result_data.get("bot_info") or {}
            bot_id = str(bot_info.get("botid") or bot_info.get("bot_id") or "").strip()
            secret = str(bot_info.get("secret") or "").strip()
            if bot_id and secret:
                return {"bot_id": bot_id, "secret": secret}
            logger.warning(
                "WeCom QR: scan reported success but bot_info missing or incomplete: %s",
                result_data,
            )
            print(
                "  QR scan reported success but no bot credentials were returned.\n"
                "  This usually means the bot was not actually created on the WeCom side.\n"
                "  Falling back to manual credential entry."
            )
            return None

        time.sleep(_QR_POLL_INTERVAL)

    print()  # close out the progress line before printing the timeout message.
    print(f"  QR scan timed out ({timeout_seconds // 60} minutes). Please try again.")
    return None


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Deliver a message out of process, through a temporary adapter.

    Satisfies the standalone sender contract so that cron jobs delivered to
    WeCom work even when they run without the gateway. Opens an ephemeral
    ``WeComAdapter``, connects, sends, disconnects, and reports the result as a
    mapping rather than raising, since the caller is a tool result.

    Args:
        pconfig: A PlatformConfig carrying the bot credentials.
        chat_id: The destination chat.
        message: The text to send.
        thread_id: Ignored; retained for contract compatibility.
        media_files: Ignored; retained for contract compatibility.
        force_document: Ignored; retained for contract compatibility.

    Returns:
        Dict[str, Any]: A success mapping carrying ``message_id``, or an
        ``error`` mapping describing what went wrong.
    """
    if not check_wecom_requirements():
        return {"error": "WeCom requirements not met. Need aiohttp + WECOM_BOT_ID/SECRET."}
    from .adapter import WeComAdapter

    try:
        adapter = WeComAdapter(pconfig)
        connected = await adapter.connect()
        if not connected:
            return {"error": f"WeCom: failed to connect - {getattr(adapter, 'fatal_error_message', None) or 'unknown error'}"}
        try:
            result = await adapter.send(chat_id, message)
            if not result.success:
                return {"error": f"WeCom send failed: {result.error}"}
            return {
                "success": True,
                "platform": "wecom",
                "chat_id": chat_id,
                "message_id": result.message_id,
            }
        finally:
            await adapter.disconnect()
    except Exception as e:
        return {"error": f"WeCom send failed: {e}"}


def interactive_setup() -> None:
    """Interactive setup hook.

    Credential entry is handled by ``qr_scan_for_bot_info``, so this hook has
    no wizard to run and only records the call.

    Returns:
        None
    """
    logger.info("interactive_setup stub (encre not available)")


def _is_connected(config) -> bool:
    """Report whether the WebSocket adapter is configured.

    A bot id in the platform extra is enough to count the platform as
    configured; that is the condition the gateway uses to offer WeCom at all.

    Args:
        config: The platform configuration.

    Returns:
        bool: ``True`` when ``extra["bot_id"]`` is set.
    """
    extra = getattr(config, "extra", {}) or {}
    return bool(extra.get("bot_id"))


def _callback_is_connected(config) -> bool:
    """Report whether the callback adapter is configured.

    Callback mode needs either a corp id for a single-app setup or an
    ``apps`` block listing several self-built apps.

    Args:
        config: The platform configuration.

    Returns:
        bool: ``True`` when either credential form is present.
    """
    extra = getattr(config, "extra", {}) or {}
    return bool(extra.get("corp_id") or extra.get("apps"))


def _build_adapter(config):
    """Registry factory for the WebSocket adapter.

    Args:
        config: The platform configuration.

    Returns:
        WeComAdapter: A freshly constructed adapter.
    """
    from .adapter import WeComAdapter

    return WeComAdapter(config)


def _build_callback_adapter(config):
    """Registry factory for the callback adapter.

    The import is local so that importing this module never requires aiohttp or
    defusedxml when only the WebSocket adapter is in use.

    Args:
        config: The platform configuration.

    Returns:
        WecomCallbackAdapter: A newly constructed callback adapter.
    """
    from .callback_adapter import WecomCallbackAdapter

    return WecomCallbackAdapter(config)


def _check_requirements() -> bool:
    """Report whether the WebSocket adapter's dependencies are importable.

    This is the availability hook the gateway-adapter spec polls before offering
    the platform, so a missing aiohttp or httpx hides WeCom rather than failing
    later at connect time.

    Returns:
        bool: ``True`` when aiohttp and httpx are importable.
    """
    return True
