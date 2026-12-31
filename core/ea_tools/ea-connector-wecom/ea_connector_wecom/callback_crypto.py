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

"""_WeComCallbackCryptoMixin extracted from callback_adapter.py."""




import time

from typing import Any, Dict, Optional

import defusedxml.ElementTree as ET


from encre.pluginapi.gateway import MessageEvent, MessageType

from .wecom_crypto import WXBizMsgCrypt
from encre.pluginapi.system import get_logger


logger = get_logger(__name__)

DEFAULT_HOST = "0.0.0.0"

DEFAULT_PORT = 8645

DEFAULT_PATH = "/wecom/callback"

_MAX_BODY = 65_536

ACCESS_TOKEN_TTL_SECONDS = 7200

MESSAGE_DEDUP_TTL_SECONDS = 300


class _WeComCallbackCryptoMixin:
    """WeCom self-built-app callback adapter backed by a local HTTP server.

    Responsibilities:

    * Bind an aiohttp server on a configurable host, port and path that
      receives WeCom's encrypted XML callbacks and URL-verification GETs.
    * Verify each callback signature, decrypt the body, and turn it into a
      `MessageEvent` placed on an internal asyncio queue.
    * Deduplicate retried callbacks and remember which app each user belongs to
      so outbound replies route to the right app and agent id.
    * Send agent replies proactively through WeCom's ``message/send`` API,
      managing a per-app access-token cache with lazy refresh.

    Configuration comes from `PlatformConfig.extra`, which may hold either a
    single-app mapping (``corp_id``, ``corp_secret``, ``agent_id``, ``token``,
    ``encoding_aes_key``) or a list under ``apps``.

    Lifecycle: `WecomCallbackAdapter.__init__` parses config only and never
    opens sockets, so an adapter may be constructed even when its dependencies
    are missing; `WecomCallbackAdapter.connect` performs the real checks, binds
    the port and starts the poll loop; `WecomCallbackAdapter.disconnect` cancels
    the poll loop and releases both the aiohttp runner and the httpx client.

    Thread and async safety: ``_seen_messages`` is touched from the HTTP
    handler task only, but is guarded by a threading lock because aiohttp may
    run the request handler on a different executor thread; the access-token
    cache is only ever read and written from the single event-loop thread.

    Attributes:
        _apps: One dict per configured self-built app.
        _runner, _site, _app: The aiohttp server components, ``None`` until
            ``connect``.
        _http_client: Shared httpx client used for all outbound WeCom calls.
        _message_queue: Inbound events waiting to be dispatched.
        _seen_messages: ``{message_id: monotonic-free wall clock seconds}``
            deduplication cache, bounded and time-windowed.
        _user_app_map: ``{corp_id:user_id: app_name}`` routing table for
            outbound replies.
        _access_tokens: ``{app_name: {"token", "expires_at"}}`` token cache."""

    def _decrypt_request(
        self,
        app: Dict[str, Any],
        body: str,
        msg_signature: str,
        timestamp: str,
        nonce: str,
    ) -> str:
        """Parse the envelope and decrypt its ``Encrypt`` child.

        The envelope is plain (unencrypted) XML that WeCom wraps the ciphertext
        in; only the ``Encrypt`` element is encrypted. Extraction is done with
        the defused parser because this runs before authentication.

        Args:
            app: The app dict whose credentials to use.
            body: The raw callback XML body as text.
            msg_signature: WeCom-supplied signature query parameter.
            timestamp: WeCom-supplied timestamp query parameter.
            nonce: WeCom-supplied nonce query parameter.

        Returns:
            str: The decrypted plaintext XML.

        Raises:
            WeComCryptoError: Signature verification or decryption failed.
        """
        root = ET.fromstring(body)
        encrypt = root.findtext("Encrypt", default="")
        crypt = self._crypt_for_app(app)
        return crypt.decrypt(msg_signature, timestamp, nonce, encrypt).decode("utf-8")

    def _build_event(self, app: Dict[str, Any], xml_text: str) -> Optional[MessageEvent]:
        """Convert decrypted WeCom XML into an Encre `MessageEvent`.

        Lifecycle callbacks such as ``enter_agent`` and ``subscribe`` carry no
        content; they are acknowledged silently by returning ``None``. Only
        ``text`` and ``event`` message types are materialised, everything else is
        ignored. When WeCom omits a message id (common for event messages) one
        is synthesised from the sender and create time so deduplication still
        has a stable key.

        Args:
            app: The app dict that received the message; supplies the corp id
                fallback when the payload omits ``ToUserName``.
            xml_text: The decrypted XML plaintext.

        Returns:
            Optional[MessageEvent]: The constructed event, or ``None`` when the
            message should be acknowledged but ignored.
        """
        root = ET.fromstring(xml_text)
        msg_type = (root.findtext("MsgType") or "").lower()
        # Nothing to do for these lifecycle events; just ack them upstream.
        if msg_type == "event":
            event_name = (root.findtext("Event") or "").lower()
            if event_name in {"enter_agent", "subscribe"}:
                return None
        if msg_type not in {"text", "event"}:
            return None

        user_id = root.findtext("FromUserName", default="")
        corp_id = root.findtext("ToUserName", default=app.get("corp_id", ""))
        scoped_chat_id = self._user_app_key(corp_id, user_id)
        content = root.findtext("Content", default="").strip()
        if not content and msg_type == "event":
            content = "/start"
        msg_id = root.findtext("MsgId") or f"{user_id}:{root.findtext('CreateTime', default='0')}"
        source = self.build_source(
            chat_id=scoped_chat_id,
            chat_name=user_id,
            chat_type="dm",
            user_id=user_id,
            user_name=user_id,
        )
        return MessageEvent(
            text=content,
            message_type=MessageType.TEXT,
            source=source,
            raw_message=xml_text,
            message_id=msg_id,
        )

    def _crypt_for_app(self, app: Dict[str, Any]) -> WXBizMsgCrypt:
        """Build a crypto helper bound to one app's credentials.

        A fresh instance is created per callback rather than cached because
        construction is cheap (one base64 decode) and the object holds no state
        that would benefit from reuse.

        Args:
            app: The app dict holding ``token``, ``encoding_aes_key`` and
                ``corp_id``.

        Returns:
            WXBizMsgCrypt: A helper bound to those credentials.
        """
        return WXBizMsgCrypt(
            token=str(app.get("token") or ""),
            encoding_aes_key=str(app.get("encoding_aes_key") or ""),
            receive_id=str(app.get("corp_id") or ""),
        )

    def _get_app_by_name(self, name: Optional[str]) -> Optional[Dict[str, Any]]:
        """Look up a configured app by its ``name`` field.

        Args:
            name: The app name to find, or ``None``.

        Returns:
            Optional[Dict[str, Any]]: The matching app dict, or ``None``.
        """
        if not name:
            return None
        for app in self._apps:
            if app.get("name") == name:
                return app
        return None

    async def _get_access_token(self, app: Dict[str, Any]) -> str:
        """Return a valid access token for ``app``, refreshing a stale one.

        Reads the in-memory cache first. A cached token expiring within the next
        60 seconds is treated as stale so the send path never presents a token
        WeCom is about to reject.

        Args:
            app: The app dict whose token is requested.

        Returns:
            str: A usable access token.
        """
        cached = self._access_tokens.get(app["name"])
        now = time.time()
        if cached and cached.get("expires_at", 0) > now + 60:
            return cached["token"]
        return await self._refresh_access_token(app)

    async def _refresh_access_token(self, app: Dict[str, Any]) -> str:
        """Fetch a fresh access token from WeCom's ``gettoken`` endpoint.

        The token is cached keyed by app name with an absolute expiry so
        concurrent senders reuse one fetch. The 60-second margin in
        `WecomCallbackAdapter._get_access_token` plus this cache is what keeps
        outbound sends free of per-message authentication round trips.

        Args:
            app: The app dict providing ``corp_id`` and ``corp_secret``.

        Returns:
            str: The newly issued access token.

        Raises:
            RuntimeError: WeCom returned a non-zero ``errcode``.
        """
        resp = await self._http_client.get(
            "https://qyapi.weixin.qq.com/cgi-bin/gettoken",
            params={
                "corpid": app.get("corp_id"),
                "corpsecret": app.get("corp_secret"),
            },
        )
        data = resp.json()
        if data.get("errcode") != 0:
            raise RuntimeError(f"WeCom token refresh failed: {data}")
        token = data["access_token"]
        expires_in = int(data.get("expires_in", ACCESS_TOKEN_TTL_SECONDS))
        self._access_tokens[app["name"]] = {
            "token": token,
            "expires_at": time.time() + expires_in,
        }
        logger.info(
            "Token refreshed for app '%s' (corp=%s), expires in %ss",
            app.get("name", "default"),
            app.get("corp_id", ""),
            expires_in,
        )
        return token
