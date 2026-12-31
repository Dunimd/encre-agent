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

"""Weixin (iLink) adapter composed from transport, inbound and outbound mixins."""

import asyncio




import os


from typing import Dict, List, Optional


import aiohttp


from encre.pluginapi import Platform, PlatformConfig


from encre.pluginapi.gateway import MessageDeduplicator

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector

from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
)

from encre.pluginapi.system import get_data_dir


from .connection import _WeixinConnectionMixin
from .inbound import _WeixinInboundMixin
from .outbound import _WeixinOutboundMixin
from .common import (
    get_secret,
    ILINK_BASE_URL,
    WEIXIN_CDN_BASE_URL,
    MESSAGE_DEDUP_TTL_SECONDS,
    MESSAGE_CONTENT_DEDUP_TTL_SECONDS,
    _coerce_bool,
)
from .store import (
    ContextTokenStore,
    TypingTicketCache,
    load_weixin_account,
)
from .common import (
    atomic_json_write,
    check_weixin_requirements,
    ILINK_APP_ID,
    CHANNEL_VERSION,
    ILINK_APP_CLIENT_VERSION,
    EP_GET_UPDATES,
    EP_SEND_MESSAGE,
    EP_SEND_TYPING,
    EP_GET_CONFIG,
    EP_GET_UPLOAD_URL,
    EP_GET_BOT_QR,
    EP_GET_QR_STATUS,
    LONG_POLL_TIMEOUT_MS,
    API_TIMEOUT_MS,
    CONFIG_TIMEOUT_MS,
    QR_TIMEOUT_MS,
    MAX_CONSECUTIVE_FAILURES,
    RETRY_DELAY_SECONDS,
    BACKOFF_DELAY_SECONDS,
    SESSION_EXPIRED_ERRCODE,
    RATE_LIMIT_ERRCODE,
    WEIXIN_COPY_LINE_WIDTH,
    MEDIA_IMAGE,
    MEDIA_VIDEO,
    MEDIA_FILE,
    MEDIA_VOICE,
    ITEM_TEXT,
    ITEM_IMAGE,
    ITEM_VOICE,
    ITEM_FILE,
    ITEM_VIDEO,
    MSG_TYPE_USER,
    MSG_TYPE_BOT,
    MSG_STATE_FINISH,
    TYPING_START,
    TYPING_STOP,
)
from .store import (
    save_weixin_account,
)
from encre.pluginapi.system import get_logger
from .setup import (
    _check_requirements,
    qr_login,
    send_weixin_direct,
)

logger = get_logger(__name__)

__all__ = [
    "ContextTokenStore",
    "TypingTicketCache",
    "WeixinAdapter",
    "_check_requirements",
    "atomic_json_write",
    "check_weixin_requirements",
    "load_weixin_account",
    "save_weixin_account",
    "qr_login",
    "send_weixin_direct",
    "ILINK_BASE_URL",
    "WEIXIN_CDN_BASE_URL",
    "ILINK_APP_ID",
    "CHANNEL_VERSION",
    "ILINK_APP_CLIENT_VERSION",
    "EP_GET_UPDATES",
    "EP_SEND_MESSAGE",
    "EP_SEND_TYPING",
    "EP_GET_CONFIG",
    "EP_GET_UPLOAD_URL",
    "EP_GET_BOT_QR",
    "EP_GET_QR_STATUS",
    "LONG_POLL_TIMEOUT_MS",
    "API_TIMEOUT_MS",
    "CONFIG_TIMEOUT_MS",
    "QR_TIMEOUT_MS",
    "MAX_CONSECUTIVE_FAILURES",
    "RETRY_DELAY_SECONDS",
    "BACKOFF_DELAY_SECONDS",
    "SESSION_EXPIRED_ERRCODE",
    "RATE_LIMIT_ERRCODE",
    "MESSAGE_DEDUP_TTL_SECONDS",
    "MESSAGE_CONTENT_DEDUP_TTL_SECONDS",
    "WEIXIN_COPY_LINE_WIDTH",
    "MEDIA_IMAGE",
    "MEDIA_VIDEO",
    "MEDIA_FILE",
    "MEDIA_VOICE",
    "ITEM_TEXT",
    "ITEM_IMAGE",
    "ITEM_VOICE",
    "ITEM_FILE",
    "ITEM_VIDEO",
    "MSG_TYPE_USER",
    "MSG_TYPE_BOT",
    "MSG_STATE_FINISH",
    "TYPING_START",
    "TYPING_STOP",
]


class WeixinAdapter(_WeixinConnectionMixin, _WeixinInboundMixin, _WeixinOutboundMixin, BasePlatformConnector, BasePlatformAdapter):
    """Native adapter for Weixin personal accounts over the iLink API."""

    def _is_dm_allowed(self, sender_id: str) -> bool:
        """Decide whether a peer may converse with the bot at all."""
        return self._dm_policy_allows(sender_id, for_intake=False, strip_principal=False)

    def _is_dm_intake_allowed(self, sender_id: str) -> bool:
        """Decide whether a peer's message should be accepted for processing."""
        return self._dm_policy_allows(sender_id, for_intake=True, strip_principal=False)

    supports_code_blocks = True  # Weixin renders fenced code blocks

    splits_long_messages = True  # send() chunks via _split_text()

    MAX_MESSAGE_LENGTH = 2000

    SUPPORTS_MESSAGE_EDITING = False

    _SPLIT_THRESHOLD = 1800  # iLink chunks at ~2048 chars

    text_batch_key_profile = False

    _allowlist_prefixes = ("weixin:", "user:", "group:")
    _dm_allow_all_env = "WEIXIN_ALLOW_ALL_USERS"

    def __init__(self, config: PlatformConfig):
        """Build the adapter from platform config.

        Resolution order for credentials is config first, then environment,
        then a previously persisted account file. That ordering lets a QR login
        from `qr_login` be picked up automatically on the next start
        without any additional configuration.

        Every tunable is read through a coercing helper so a malformed
        ``config.yaml`` value degrades to the default rather than raising, which
        would prevent the whole gateway from starting.

        Args:
            config: The ``weixin`` platform entry from ``config.yaml``.
        """
        super().__init__(config, Platform.WEIXIN)
        extra = config.extra or {}
        encre_home = str(get_data_dir())
        self._encre_home = encre_home
        self._token_store = ContextTokenStore(encre_home)
        self._typing_cache = TypingTicketCache()
        self._poll_session: Optional[aiohttp.ClientSession] = None
        self._send_session: Optional[aiohttp.ClientSession] = None
        self._poll_task: Optional[asyncio.Task] = None
        self._dedup = MessageDeduplicator(ttl_seconds=MESSAGE_DEDUP_TTL_SECONDS)
        self._content_dedup = MessageDeduplicator(ttl_seconds=MESSAGE_CONTENT_DEDUP_TTL_SECONDS)

        self._account_id = str(extra.get("account_id") or get_secret("WEIXIN_ACCOUNT_ID", "")).strip()
        self._token = str(config.token or extra.get("token") or get_secret("WEIXIN_TOKEN", "")).strip()
        self._base_url = str(extra.get("base_url") or get_secret("WEIXIN_BASE_URL", ILINK_BASE_URL)).strip().rstrip("/")
        self._cdn_base_url = str(extra.get("cdn_base_url") or get_secret("WEIXIN_CDN_BASE_URL", WEIXIN_CDN_BASE_URL)).strip().rstrip("/")
        # Delay inserted between chunks. Too aggressive a cadence trips iLink's
        # frequency limiter, so the default is generous.
        self._send_chunk_delay_seconds = float(extra.get("send_chunk_delay_seconds") or os.getenv("WEIXIN_SEND_CHUNK_DELAY_SECONDS", "1.5"))
        self._send_chunk_retries = int(extra.get("send_chunk_retries") or os.getenv("WEIXIN_SEND_CHUNK_RETRIES", "4"))
        self._send_chunk_retry_delay_seconds = float(
            extra.get("send_chunk_retry_delay_seconds") or os.getenv("WEIXIN_SEND_CHUNK_RETRY_DELAY_SECONDS", "1.0")
        )
        # Serialises outbound text across all callers of this adapter, so two
        # concurrent sends cannot both hit the server rate limit at once.
        self._send_text_gate = asyncio.Lock()
        self._rate_limit_circuit_threshold = max(
            1,
            int(extra.get("rate_limit_circuit_threshold") or os.getenv("WEIXIN_RATE_LIMIT_CIRCUIT_THRESHOLD", "1")),
        )
        self._rate_limit_circuit_window_seconds = float(
            extra.get("rate_limit_circuit_window_seconds") or os.getenv("WEIXIN_RATE_LIMIT_CIRCUIT_WINDOW_SECONDS", "30.0")
        )
        self._rate_limit_circuit_open_seconds = float(
            extra.get("rate_limit_circuit_open_seconds") or os.getenv("WEIXIN_RATE_LIMIT_CIRCUIT_OPEN_SECONDS", "30.0")
        )
        # Monotonic deadline at which the breaker closes. Zero means closed.
        self._rate_limit_circuit_until = 0.0
        self._rate_limit_events: List[float] = []
        self._dm_policy = str(extra.get("dm_policy") or os.getenv("WEIXIN_DM_POLICY", "pairing")).strip().lower()
        self._group_policy = str(extra.get("group_policy") or os.getenv("WEIXIN_GROUP_POLICY", "disabled")).strip().lower()
        allow_from = extra.get("allow_from")
        if allow_from is None:
            allow_from = os.getenv("WEIXIN_ALLOWED_USERS", "")
        group_allow_from = extra.get("group_allow_from")
        if group_allow_from is None:
            group_allow_from = os.getenv("WEIXIN_GROUP_ALLOWED_USERS", "")
        self._allow_from = self._coerce_list(allow_from)
        self._group_allow_from = self._coerce_list(group_allow_from)
        self._split_multiline_messages = _coerce_bool(
            extra.get("split_multiline_messages") or os.getenv("WEIXIN_SPLIT_MULTILINE_MESSAGES"),
            default=False,
        )

        # Text debounce batching. iLink delivers messages individually, so a
        # rapid burst (forwarded batches, paste-splits) would otherwise fire a
        # separate agent invocation per message. Batching concatenates them and
        # dispatches once the sender goes quiet. Defaults are tuned to iLink's
        # typical delivery cadence and are tunable via config.yaml under
        # ``platforms.weixin.extra.text_batch_delay_seconds`` and
        # ``text_batch_split_delay_seconds``.
        self._text_batch_delay_seconds = self._coerce_float_extra("text_batch_delay_seconds", 3.0)
        self._text_batch_split_delay_seconds = self._coerce_float_extra("text_batch_split_delay_seconds", 5.0)
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}

        if self._account_id and not self._token:
            persisted = load_weixin_account(encre_home, self._account_id)
            if persisted:
                self._token = str(persisted.get("token") or "").strip()
                self._base_url = str(persisted.get("base_url") or self._base_url).strip().rstrip("/")
