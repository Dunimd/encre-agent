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

"""WeCom AI Bot adapter composed from transport, inbound and outbound mixins."""

import asyncio




import os


import uuid


from typing import Dict, Optional


import aiohttp

import httpx

from encre.pluginapi import Platform, PlatformConfig


from encre_agent.gateway.platforms.connector_common import BasePlatformConnector

from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageDeduplicator,
    MessageEvent,
)

from .connection import _WeComConnectionMixin
from .inbound import _WeComInboundMixin
from .outbound import _WeComOutboundMixin
from .common import (
    env_float,
    DEFAULT_WS_URL,
    MAX_MESSAGE_LENGTH,
    DEDUP_MAX_SIZE,
)
from .common import (
    check_wecom_requirements,
    CONNECT_TIMEOUT_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    HEARTBEAT_INTERVAL_SECONDS,
    RECONNECT_BACKOFF,
    IMAGE_MAX_BYTES,
    VIDEO_MAX_BYTES,
    VOICE_MAX_BYTES,
    FILE_MAX_BYTES,
    ABSOLUTE_MAX_BYTES,
    UPLOAD_CHUNK_SIZE,
    MAX_UPLOAD_CHUNKS,
    VOICE_SUPPORTED_MIMES,
    APP_CMD_SUBSCRIBE,
    APP_CMD_CALLBACK,
    APP_CMD_LEGACY_CALLBACK,
    APP_CMD_EVENT_CALLBACK,
    APP_CMD_SEND,
    APP_CMD_RESPONSE,
    APP_CMD_PING,
    APP_CMD_UPLOAD_MEDIA_INIT,
    APP_CMD_UPLOAD_MEDIA_CHUNK,
    APP_CMD_UPLOAD_MEDIA_FINISH,
    CALLBACK_COMMANDS,
    NON_RESPONSE_COMMANDS,
)
from encre.pluginapi.system import get_logger
from .setup import (
    qr_scan_for_bot_info,
    _standalone_send,
    interactive_setup,
    _is_connected,
    _callback_is_connected,
    _build_adapter,
    _build_callback_adapter,
    _check_requirements,
)

logger = get_logger(__name__)

__all__ = [
    "WeComAdapter",
    "check_wecom_requirements",
    "qr_scan_for_bot_info",
    "_standalone_send",
    "interactive_setup",
    "_is_connected",
    "_callback_is_connected",
    "_build_adapter",
    "_build_callback_adapter",
    "_check_requirements",
    "DEFAULT_WS_URL",
    "MAX_MESSAGE_LENGTH",
    "CONNECT_TIMEOUT_SECONDS",
    "REQUEST_TIMEOUT_SECONDS",
    "HEARTBEAT_INTERVAL_SECONDS",
    "RECONNECT_BACKOFF",
    "DEDUP_MAX_SIZE",
    "IMAGE_MAX_BYTES",
    "VIDEO_MAX_BYTES",
    "VOICE_MAX_BYTES",
    "FILE_MAX_BYTES",
    "ABSOLUTE_MAX_BYTES",
    "UPLOAD_CHUNK_SIZE",
    "MAX_UPLOAD_CHUNKS",
    "VOICE_SUPPORTED_MIMES",
    "APP_CMD_SUBSCRIBE",
    "APP_CMD_CALLBACK",
    "APP_CMD_LEGACY_CALLBACK",
    "APP_CMD_EVENT_CALLBACK",
    "APP_CMD_SEND",
    "APP_CMD_RESPONSE",
    "APP_CMD_PING",
    "APP_CMD_UPLOAD_MEDIA_INIT",
    "APP_CMD_UPLOAD_MEDIA_CHUNK",
    "APP_CMD_UPLOAD_MEDIA_FINISH",
    "CALLBACK_COMMANDS",
    "NON_RESPONSE_COMMANDS",
]


class WeComAdapter(_WeComConnectionMixin, _WeComInboundMixin, _WeComOutboundMixin, BasePlatformConnector, BasePlatformAdapter):
    """WeCom AI Bot adapter over a persistent WebSocket connection."""

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    SUPPORTS_MESSAGE_EDITING = True

    REQUIRES_EDIT_FINALIZE = True

    _SPLIT_THRESHOLD = 3900

    _allowlist_prefixes = ("wecom:", "user:", "group:")
    _dm_allow_all_env = "WECOM_ALLOW_ALL_USERS"

    def __init__(self, config: PlatformConfig):
        """Parse configuration and initialise runtime state.

        Reads every field from ``PlatformConfig.extra`` with environment
        variable fallbacks, so a deployment can be configured entirely through
        env vars. No sockets are opened here; ``connect`` does that.

        Args:
            config: The platform configuration carrying credentials, endpoint
                and access policy.

        Raises:
            ValueError: An integer field such as ``port`` is not parseable.
        """
        super().__init__(config, Platform.WECOM)

        extra = config.extra or {}
        self._bot_id = str(extra.get("bot_id") or os.getenv("WECOM_BOT_ID", "")).strip()
        self._secret = str(extra.get("secret") or os.getenv("WECOM_SECRET", "")).strip()
        self._ws_url = str(extra.get("websocket_url") or os.getenv("WECOM_WEBSOCKET_URL", DEFAULT_WS_URL)).strip() or DEFAULT_WS_URL

        self._dm_policy = str(extra.get("dm_policy") or os.getenv("WECOM_DM_POLICY", "pairing")).strip().lower()
        # dm_policy falls back to WECOM_DM_POLICY, so the allowlist must fall
        # back to WECOM_ALLOWED_USERS for exactly the same reason. Without it
        # an env-only deployment (dm_policy=allowlist set via env, no config
        # extra) would run with an empty allowlist and drop every authorized
        # DM at intake.
        self._allow_from = self._coerce_list(extra.get("allow_from") or os.getenv("WECOM_ALLOWED_USERS", ""))

        self._group_policy = str(extra.get("group_policy") or os.getenv("WECOM_GROUP_POLICY", "pairing")).strip().lower()
        self._group_allow_from = self._coerce_list(extra.get("group_allow_from"))
        self._groups = extra.get("groups") if isinstance(extra.get("groups"), dict) else {}

        self._session: Optional["aiohttp.ClientSession"] = None
        self._ws: Optional["aiohttp.ClientWebSocketResponse"] = None
        self._http_client: Optional["httpx.AsyncClient"] = None
        self._listen_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._pending_responses: Dict[str, asyncio.Future] = {}
        self._dedup = MessageDeduplicator(max_size=DEDUP_MAX_SIZE)
        self._reply_req_ids: Dict[str, str] = {}
        # Active streaming replies: stream id -> inbound req_id it answers.
        self._stream_req_ids: Dict[str, str] = {}
        # Reverse map so a placeholder stream opened on inbound can be reused
        # by the first real answer frame instead of opening a second stream.
        self._active_streams_by_req: Dict[str, str] = {}
        # Monotonic time of the last heartbeat acknowledgement. The heartbeat
        # loop uses it to detect half-open sockets that still look writable
        # but no longer deliver callbacks.
        self._last_pong_at: float = 0.0

        # Text batching merges rapid successive callbacks into a single event.
        # It exists because WeCom clients split long messages around 4000
        # characters, so one user message usually arrives as several callbacks
        # that must be reassembled before dispatch.
        self._text_batch_delay_seconds = env_float("ENCRE_WECOM_TEXT_BATCH_DELAY_SECONDS", 0.6)
        self._text_batch_split_delay_seconds = env_float("ENCRE_WECOM_TEXT_BATCH_SPLIT_DELAY_SECONDS", 2.0)
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}
        self._device_id = uuid.uuid4().hex
        self._last_chat_req_ids: Dict[str, str] = {}
