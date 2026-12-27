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

"""Poll-loop transport mixin for ``WeixinAdapter``."""

import asyncio

import base64


import logging


import aiohttp


from .common import (
    ILINK_BASE_URL,
    EP_GET_BOT_QR,
    EP_GET_QR_STATUS,
    LONG_POLL_TIMEOUT_MS,
    QR_TIMEOUT_MS,
    MAX_CONSECUTIVE_FAILURES,
    RETRY_DELAY_SECONDS,
    BACKOFF_DELAY_SECONDS,
    SESSION_EXPIRED_ERRCODE,
    _is_stale_session_ret,
    _LIVE_ADAPTERS,
    _make_ssl_connector,
    check_weixin_requirements,
    _safe_id,
)
from .store import (
    _load_sync_buf,
    _save_sync_buf,
)
from .api import (
    _api_get,
    _get_updates,
)

logger = logging.getLogger(__name__)


class _WeixinConnectionMixin:
    """Poll-loop transport mixin for ``WeixinAdapter``."""

    async def get_qrcode_url(self) -> tuple[str, str]:
        """Fetch a fresh login QR code for a non-interactive frontend.

        The raw ``qrcode_img_content`` is a scannable liteapp URL, not an image,
        so it is rendered into an SVG and embedded as a base64 data URI. That
        lets a web frontend display it in a plain ``<img>`` tag with no extra
        backend endpoint. When the optional ``qrcode`` package is absent the
        URL is returned as-is and only a warning is logged, degrading the UX
        rather than failing the call.

        Returns:
            A ``(display_url, qrcode_token)`` pair, where the second element is
            the opaque token used later by `poll_qrcode_status`.

        Raises:
            RuntimeError: When ``aiohttp`` is unavailable or the response
                carries no qrcode value.
        """
        async with aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector()) as session:
            qr_resp = await _api_get(
                session,
                base_url=ILINK_BASE_URL,
                endpoint=f"{EP_GET_BOT_QR}?bot_type=3",
                timeout_ms=QR_TIMEOUT_MS,
            )
            qrcode_value = str(qr_resp.get("qrcode") or "")
            qrcode_url = str(qr_resp.get("qrcode_img_content") or "")
            if not qrcode_value:
                raise RuntimeError("QR response missing qrcode")
            url = qrcode_url if qrcode_url else qrcode_value
            # Bind every qrcode name before first use: importing a submodule
            # (``qrcode.image.*``) binds ``qrcode`` as a *local* name for this
            # whole function, so doing it after the constructor below would
            # raise UnboundLocalError on the earlier reference.
            import io

            import qrcode
            import qrcode.image.styledpil
            import qrcode.image.styles.moduledrawers.pil
            import qrcode.image.styles.colormasks

            # Render the liteapp URL to an image so the frontend can display it
            # in an <img> tag (the raw URL is not an image).
            qr = qrcode.QRCode(
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=10,
                border=2,
            )
            qr.add_data(url)
            # Styled PIL image (WeChat/QQ "custom" style): rounded modules on a clean
            # white field.  pyzbar-verified: native size, 240×240 downscale
            # and center-logo occlusion all decode correctly.

            img = qr.make_image(
                image_factory=qrcode.image.styledpil.StyledPilImage,
                module_drawer=qrcode.image.styles.moduledrawers.pil.RoundedModuleDrawer(),
                color_mask=qrcode.image.styles.colormasks.SolidFillColorMask(back_color=(255, 255, 255), front_color=(0, 0, 0)),
            )
            # ── WeChat-style circular finder eyes + centered brand mark ──
            # Geometry pyzbar-verified: blank the stock 7x7 square corner
            # blocks, then redraw (outer 3.5m ring / 2.5m hole / 1.5m dot)
            # keeping the 1:1:3:1:1 ratio scannable. The Encre mark is punched
            # into the center (white clearance pad + alpha blend) instead of a
            # DOM overlay, so it travels with every exported copy of the QR.
            from PIL import Image, ImageDraw
            from pathlib import Path

            eye = (0, 0, 0)
            blank = (255, 255, 255)
            pil = img.get_image()
            module = 10  # box_size
            border = 2
            rank = qr.modules_count
            draw = ImageDraw.Draw(pil)
            for cx, cy in ((3.5, 3.5), (rank - 3.5, 3.5), (3.5, rank - 3.5)):
                px, py = (cx + border) * module, (cy + border) * module
                draw.rectangle(
                    [
                        (cx - 3.5 + border) * module,
                        (cy - 3.5 + border) * module,
                        (cx + 3.5 + border) * module,
                        (cy + 3.5 + border) * module,
                    ],
                    fill=blank,
                )
                draw.ellipse([px - 3.5 * module, py - 3.5 * module, px + 3.5 * module, py + 3.5 * module], fill=eye)
                draw.ellipse([px - 2.5 * module, py - 2.5 * module, px + 2.5 * module, py + 2.5 * module], fill=blank)
                draw.ellipse([px - 1.5 * module, py - 1.5 * module, px + 1.5 * module, py + 1.5 * module], fill=eye)

            mark = Image.open(Path(__file__).parent / "assets" / "Encre.ico").convert("RGBA")
            side = min(8 * module, rank * module // 3)
            pad = max(4, module * 3 // 4)
            qx, qy = pil.width // 2, pil.height // 2
            draw.rounded_rectangle(
                [qx - side // 2 - pad, qy - side // 2 - pad, qx + side // 2 + pad, qy + side // 2 + pad], radius=pad, fill=blank
            )
            fitted = mark.resize((side, side), Image.Resampling.LANCZOS)
            pil.paste(fitted, (qx - side // 2, qy - side // 2), fitted)

            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
            url = f"data:image/png;base64,{b64}"
            return url, qrcode_value

    async def poll_qrcode_status(self, qrcode_token: str) -> dict | None:
        """Poll the confirmation state of one pending QR code.

        Complemented `get_qrcode_url` for frontends that poll on their own
        timer instead of running `qr_login` in-process.

        Args:
            qrcode_token: Opaque token returned as the second tuple element by
                `get_qrcode_url`.

        Returns:
            A credential dict on ``confirmed`` status, ``{"scanned": True}``
            on the intermediate ``scanned`` status (QR scanned but the
            confirmation is still pending on the phone), otherwise ``None`` --
            including for an incomplete credential payload, which the caller
            must treat as not-yet-confirmed rather than as success.
        """
        async with aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector()) as session:
            status_resp = await _api_get(
                session,
                base_url=ILINK_BASE_URL,
                endpoint=f"{EP_GET_QR_STATUS}?qrcode={qrcode_token}",
                timeout_ms=QR_TIMEOUT_MS,
            )
            status = str(status_resp.get("status") or "wait")
            if status == "confirmed":
                account_id = str(status_resp.get("ilink_bot_id") or "")
                token = str(status_resp.get("bot_token") or "")
                base_url = str(status_resp.get("baseurl") or ILINK_BASE_URL)
                if not account_id or not token:
                    return None
                return {
                    "ilink_bot_id": account_id,
                    "bot_token": token,
                    "baseurl": base_url,
                    "ilink_user_id": str(status_resp.get("ilink_user_id") or ""),
                }
            if status == "scanned":
                return {"scanned": True}
            return None

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Start the adapter: open sessions, restore tokens, spawn the poller.

        Preconditions are checked and reported through
        `BasePlatformAdapter._set_fatal_error` with ``retryable=False``
        so the runner does not spin on a permanently misconfigured platform.

        Args:
            is_reconnect: Accepted for interface compatibility with the base
                class; iLink has no distinct reconnect handshake, so the flag
                does not change behaviour here.

        Returns:
            ``True`` when the adapter is running, ``False`` when a precondition
            failed.
        """
        if not check_weixin_requirements():
            message = "Weixin startup failed: aiohttp and cryptography are required"
            self._set_fatal_error("weixin_missing_dependency", message, retryable=False)
            logger.warning("[%s] %s", self.name, message)
            return False
        if not self._token:
            message = "Weixin startup failed: WEIXIN_TOKEN is required"
            self._set_fatal_error("weixin_missing_token", message, retryable=False)
            logger.warning("[%s] %s", self.name, message)
            return False
        if not self._account_id:
            message = "Weixin startup failed: WEIXIN_ACCOUNT_ID is required"
            self._set_fatal_error("weixin_missing_account", message, retryable=False)
            logger.warning("[%s] %s", self.name, message)
            return False

        self._poll_session = aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector())
        # Disable aiohttp's built-in ClientTimeout (total=None) to prevent
        # "Timeout context manager should be used inside a task" errors when
        # send() is invoked via asyncio.run_coroutine_threadsafe() from cron.
        # Timeout is managed externally via asyncio.wait_for() in _api_post/_api_get.
        _no_aiohttp_timeout = aiohttp.ClientTimeout(total=None, connect=None, sock_connect=None, sock_read=None)
        self._send_session = aiohttp.ClientSession(trust_env=True, connector=_make_ssl_connector(), timeout=_no_aiohttp_timeout)
        self._token_store.restore(self._account_id)
        self._poll_task = asyncio.create_task(self._poll_loop(), name="weixin-poll")
        self._mark_connected()
        _LIVE_ADAPTERS[self._token] = self
        logger.info("[%s] Connected account=%s base=%s", self.name, _safe_id(self._account_id), self._base_url)
        if self._group_policy != "disabled":
            logger.warning(
                "[%s] WEIXIN_GROUP_POLICY=%s is set, but QR-login connects an iLink bot "
                "identity (e.g. ...@im.bot) which typically cannot be invited into ordinary "
                "WeChat groups. iLink usually does not deliver ordinary-group events for "
                "these accounts, so group messages may never reach Encre regardless of this "
                "policy. If group delivery doesn't work, the limitation is on the iLink side, "
                "not in Encre.",
                self.name,
                self._group_policy,
            )
        return True

    async def disconnect(self) -> None:
        """Shut the adapter down cleanly.

        Ordering matters: the poll task is cancelled and awaited before the
        sessions it holds are closed, and pending text batches are cancelled
        before their dictionaries are cleared, so no task can observe a closed
        session or a torn-down batch entry.

        Safe to call repeatedly and after a failed `connect`.
        """
        _LIVE_ADAPTERS.pop(self._token, None)
        self._running = False
        await self._cancel_background_tasks()
        for task in self._pending_text_batch_tasks.values():
            if not task.done():
                task.cancel()
        self._pending_text_batches.clear()
        self._pending_text_batch_tasks.clear()
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        self._poll_task = None
        if self._poll_session and not self._poll_session.closed:
            await self._poll_session.close()
        self._poll_session = None
        if self._send_session and not self._send_session.closed:
            await self._send_session.close()
        self._send_session = None
        self._mark_disconnected()
        logger.info("[%s] Disconnected", self.name)

    async def _poll_loop(self) -> None:
        """Drive the ``getupdates`` long-poll for the adapter's lifetime.

        Loop properties:

        - The server may suggest a new hold duration via
          ``longpolling_timeout_ms``; that value is adopted so the client never
          polls more aggressively than the server wants.
        - An expired session is unrecoverable without a new QR login: the
          adapter records a fatal error so the UI can prompt for re-login
          instead of silently retrying a dead token forever.
        - Other failures use a short retry delay, escalating to a long backoff
          once the consecutive-failure count saturates, and then reset the
          counter so a single recovered cycle cannot wedge the loop.
        - The cursor is persisted on every successful poll, which is what
          prevents re-delivering history across a restart.
        - Each message is processed in its own task so one slow media download
          cannot stall the poll and drop subsequent messages.

        Exits only on cancellation, which is how `disconnect` stops it.
        """
        assert self._poll_session is not None
        sync_buf = _load_sync_buf(self._encre_home, self._account_id)
        timeout_ms = LONG_POLL_TIMEOUT_MS
        consecutive_failures = 0

        while self._running:
            try:
                response = await _get_updates(
                    self._poll_session,
                    base_url=self._base_url,
                    token=self._token,
                    sync_buf=sync_buf,
                    timeout_ms=timeout_ms,
                )
                suggested_timeout = response.get("longpolling_timeout_ms")
                if isinstance(suggested_timeout, int) and suggested_timeout > 0:
                    timeout_ms = suggested_timeout

                ret = response.get("ret", 0)
                errcode = response.get("errcode", 0)
                if ret not in {0, None} or errcode not in {0, None}:
                    if (
                        ret == SESSION_EXPIRED_ERRCODE
                        or errcode == SESSION_EXPIRED_ERRCODE
                        or _is_stale_session_ret(ret, errcode, response.get("errmsg"))
                    ):
                        logger.error("[%s] Session expired; a new QR login is required", self.name)
                        self._set_fatal_error(
                            "weixin_session_expired",
                            "Weixin session expired — re-scan the QR code to log in again",
                            retryable=True,
                        )
                        for session in (self._poll_session, self._send_session):
                            if session and not session.closed:
                                await session.close()
                        return
                    consecutive_failures += 1
                    logger.warning(
                        "[%s] getUpdates failed ret=%s errcode=%s errmsg=%s (%d/%d)",
                        self.name,
                        ret,
                        errcode,
                        response.get("errmsg", ""),
                        consecutive_failures,
                        MAX_CONSECUTIVE_FAILURES,
                    )
                    await asyncio.sleep(BACKOFF_DELAY_SECONDS if consecutive_failures >= MAX_CONSECUTIVE_FAILURES else RETRY_DELAY_SECONDS)
                    if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                        consecutive_failures = 0
                    continue

                consecutive_failures = 0
                new_sync_buf = str(response.get("get_updates_buf") or "")
                if new_sync_buf:
                    sync_buf = new_sync_buf
                    _save_sync_buf(self._encre_home, self._account_id, sync_buf)

                for message in response.get("msgs") or []:
                    self._spawn_task(self._process_message_safe(message), name="weixin-inbound")
            except asyncio.CancelledError:
                break
            except Exception as exc:
                consecutive_failures += 1
                logger.error("[%s] poll error (%d/%d): %s", self.name, consecutive_failures, MAX_CONSECUTIVE_FAILURES, exc)
                await asyncio.sleep(BACKOFF_DELAY_SECONDS if consecutive_failures >= MAX_CONSECUTIVE_FAILURES else RETRY_DELAY_SECONDS)
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    consecutive_failures = 0
