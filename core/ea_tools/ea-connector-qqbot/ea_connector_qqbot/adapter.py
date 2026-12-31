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

"""QQ Bot adapter composed from transport, inbound, media, interaction, outbound and bind mixins."""

import asyncio




import os


from typing import Any, Awaitable, Callable, Dict, Optional


import aiohttp

import httpx


from encre.pluginapi import Platform, PlatformConfig


from encre_agent.gateway.platforms.connector_common import (
    BasePlatformConnector,
)

from encre.pluginapi.gateway import (
    BasePlatformAdapter,
)


from .constants import (
    MAX_MESSAGE_LENGTH,
)

from .keyboards import (
    InteractionEvent,
)


from .connection import _QQConnectionMixin
from .inbound import _QQInboundMixin
from .media import _QQMediaMixin
from .interactions import _QQInteractionMixin
from .outbound import _QQOutboundMixin
from .bind import _QQBindMixin
from encre.pluginapi.system import get_logger
from .common import (
    QQCloseError,
    check_qq_requirements,
    _validate_qq_config,
    QQ_BIND_BASE_URL,
    EP_CREATE_BIND_TASK,
    EP_POLL_BIND_RESULT,
    QQ_BIND_CONNECT_URL,
    QQ_BIND_TIMEOUT_SECONDS,
    QQ_BIND_STATUS_NONE,
    QQ_BIND_STATUS_PENDING,
    QQ_BIND_STATUS_COMPLETED,
    QQ_BIND_STATUS_EXPIRED,
)

logger = get_logger(__name__)

__all__ = [
    "QQAdapter",
    "QQCloseError",
    "check_qq_requirements",
    "_validate_qq_config",
    "MAX_MESSAGE_LENGTH",
    "QQ_BIND_BASE_URL",
    "EP_CREATE_BIND_TASK",
    "EP_POLL_BIND_RESULT",
    "QQ_BIND_CONNECT_URL",
    "QQ_BIND_TIMEOUT_SECONDS",
    "QQ_BIND_STATUS_NONE",
    "QQ_BIND_STATUS_PENDING",
    "QQ_BIND_STATUS_COMPLETED",
    "QQ_BIND_STATUS_EXPIRED",
]


class QQAdapter(
    _QQConnectionMixin,
    _QQInboundMixin,
    _QQMediaMixin,
    _QQInteractionMixin,
    _QQOutboundMixin,
    _QQBindMixin,
    BasePlatformConnector,
    BasePlatformAdapter,
):
    """QQ Bot adapter backed by the official QQ Bot WebSocket Gateway + REST API."""

    SUPPORTS_MESSAGE_EDITING = True

    REQUIRES_EDIT_FINALIZE = True

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    _TYPING_INPUT_SECONDS = 60  # seconds the typing indicator stays visible

    _TYPING_DEBOUNCE_SECONDS = 50  # seconds before the indicator may be re-sent

    _dm_allow_all_env = "QQ_ALLOW_ALL_USERS"

    _APPROVAL_BUTTON_TO_CHOICE = {
        "allow-once": "once",
        "allow-always": "always",
        "deny": "deny",
    }

    _RECONNECT_WAIT_SECONDS = 15.0

    _RECONNECT_POLL_INTERVAL = 0.5

    def supports_message_editing_for(self, chat_id: str) -> bool:
        """Only QQ C2C chats have the official ``stream_messages`` endpoint."""
        return self._guess_chat_type(chat_id) == "c2c"

    def __init__(self, config: PlatformConfig):
        """Configure the QQ Bot adapter from platform configuration.

        Extracts credentials, ACL policies, and initializes all connection state
        variables. Does NOT connect -- that happens in ``connect()``.

        Args:
            config: Platform configuration containing app_id, client_secret,
                dm_policy, group_policy, STT settings, etc.

        State initialized here:
            - Credentials (app_id, client_secret) from config or env vars.
            - Auth/ACL policies (dm_policy, group_policy, allowlists).
            - Connection objects (ws, session, http_client) set to None.
            - Token cache (access_token, token_expires_at, token_lock).
            - Message dedup window and chat type mapping.
            - Interaction callback (defaults to _default_interaction_dispatch).
        """
        super().__init__(config, Platform.QQ)

        # Read application credentials from config.extra or the environment.
        extra = config.extra or {}
        self._app_id = str(extra.get("app_id") or os.getenv("QQ_APP_ID", "")).strip()
        self._client_secret = str(extra.get("client_secret") or os.getenv("QQ_CLIENT_SECRET", "")).strip()

        # --- Auth/ACL policies ---
        # DM intake policy: "disabled" | "allowlist" | "pairing" | "open"
        self._dm_policy = str(extra.get("dm_policy", "pairing")).strip().lower()
        self._allow_from = self._coerce_list(extra.get("allow_from"))
        # Group intake policy: same options as DM.
        self._group_policy = str(extra.get("group_policy", "pairing")).strip().lower()
        self._group_allow_from = self._coerce_list(extra.get("group_allow_from"))

        # --- Connection state ---
        # aiohttp session drives the WebSocket; httpx client drives REST calls.
        self._session: Optional[aiohttp.ClientSession] = None
        self._ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self._http_client: Optional[httpx.AsyncClient] = None
        # Background tasks for event listening and heartbeat sending.
        self._listen_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        # Heartbeat interval received from server via Hello event (default 30s).
        self._heartbeat_interval: float = 30.0  # seconds, updated by Hello
        # Session id stored on READY and used to resume after a reconnect.
        self._session_id: Optional[str] = None
        # Latest gateway sequence number, sent back on Resume.
        self._last_seq: Optional[int] = None
        # chat_id -> "c2c"|"group"|"guild"|"dm" from the last inbound message.
        self._chat_type_map: Dict[str, str] = {}  # chat_id -> "c2c"|"group"|"guild"|"dm"

        # --- Request/response correlation ---
        # Futures for HTTP requests still waiting on a matching WS reply.
        self._pending_responses: Dict[str, asyncio.Future] = {}
        # Message-id dedup: msg_id -> seen timestamp (pruned on each check).
        self._seen_messages: Dict[str, float] = {}
        # Content dedup: short window, separate from the msg_id dedup.
        self._seen_content: Dict[str, float] = {}
        self._content_dedup_lock: asyncio.Lock = asyncio.Lock()

        # --- Passive-reply sequence state ---
        # reply key (msg_id or chat id) -> last msg_seq; QQ deduplicates
        # passive replies by msg_id + msg_seq, so the sequence must increment.
        self._msg_seq: Dict[str, int] = {}

        # --- Native C2C stream state ---
        # stream_msg_id -> {chat_id, msg_id, msg_seq, index}.
        self._streams: Dict[str, Dict[str, Any]] = {}

        # --- Typing indicator state ---
        # chat_id -> id of the last inbound message (reply reference for typing).
        self._last_msg_id: Dict[str, str] = {}
        # chat_id -> last send_typing timestamp, for debouncing.
        self._typing_sent_at: Dict[str, float] = {}

        # --- Token cache ---
        # OAuth2 access token and its absolute expiry time (Unix seconds).
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0
        # Serializes token refreshes so only one request runs at a time.
        self._token_lock = asyncio.Lock()
        # Serializes the msg-id dedup check so concurrent tasks don't all pass.
        self._dedup_lock = asyncio.Lock()

        # --- Upload cache ---
        # Content hash -> {file_info, file_uuid, expires_at}; repeated uploads
        # of the same bytes reuse the prior result within the expiry window.
        self._upload_cache: Dict[str, Dict[str, Any]] = {}

        # --- QR bind state ---
        # task_id -> AES key minted at bind-task creation; the poll step needs
        # it to decrypt the bot secret returned by the server.
        self._qr_keys: Dict[str, str] = {}

        # --- Inline-keyboard interaction routing ---
        # Callback invoked for every INTERACTION_CREATE event after ACK.
        # Callers register via set_interaction_callback().
        self._interaction_callback: Optional[Callable[[InteractionEvent], Awaitable[None]]] = None

        # Default interaction dispatcher: routes approval-button clicks to
        # tools.approval.resolve_gateway_approval() and update-prompt clicks to
        # <data_dir>/.update_response. Installed here so the cross-adapter
        # gateway contract (send_exec_approval / send_update_prompt) works out
        # of the box; callers can override with set_interaction_callback(None)
        # or register a custom handler.
        self._interaction_callback = self._default_interaction_dispatch
