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

"""DingTalk adapter composed from transport, inbound and outbound mixins."""

import asyncio
import os
import re
from typing import Any, Dict, List, Optional, Set

import httpx

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import BasePlatformAdapter, MessageDeduplicator

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector

from .common import (
    DINGTALK_TYPE_MAPPING,
    MAX_MESSAGE_LENGTH,
    RECONNECT_BACKOFF,
    _SafeLogFormatFilter,
    _install_safe_log_filter,
    check_dingtalk_requirements,
)
from .connection import _DingTalkConnectionMixin
from .inbound import _DingTalkInboundMixin, _IncomingHandler
from .outbound import _DingTalkOutboundMixin
from encre.pluginapi.system import get_logger
from .setup import (
    _apply_yaml_config,
    _build_adapter,
    _check_requirements,
    _is_connected,
    _manual_credential_entry,
    _standalone_send,
    interactive_setup,
)

logger = get_logger(__name__)

__all__ = [
    "DingTalkAdapter",
    "MAX_MESSAGE_LENGTH",
    "RECONNECT_BACKOFF",
    "DINGTALK_TYPE_MAPPING",
    "_SafeLogFormatFilter",
    "_install_safe_log_filter",
    "check_dingtalk_requirements",
    "_IncomingHandler",
    "_standalone_send",
    "interactive_setup",
    "_manual_credential_entry",
    "_apply_yaml_config",
    "_is_connected",
    "_build_adapter",
    "_check_requirements",
]


class DingTalkAdapter(_DingTalkConnectionMixin, _DingTalkInboundMixin, _DingTalkOutboundMixin, BasePlatformConnector, BasePlatformAdapter):
    """DingTalk chatbot adapter using Stream Mode."""

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    @property
    def SUPPORTS_MESSAGE_EDITING(self) -> bool:  # noqa: N802
        """Edits only meaningful when AI Cards are configured.

        The gateway gates streaming cursor + edit behaviour on this flag,
        so we must reflect the actual adapter capability at runtime.
        """
        return bool(self._card_template_id and self._card_sdk)

    @property
    def REQUIRES_EDIT_FINALIZE(self) -> bool:  # noqa: N802
        """AI Card lifecycle requires an explicit ``finalize=True`` edit
        to close the streaming indicator, even when the final content is
        identical to the last streamed update.  Enabled only when cards
        are configured -- webhook-only DingTalk doesn't need it.
        """
        return bool(self._card_template_id and self._card_sdk)

    def __init__(self, config: PlatformConfig):
        """Initialise state for one DingTalk Stream-mode adapter.

        Reads credentials and group-chat gating from ``config.extra`` first and
        the ``DINGTALK_*`` environment variables second, so a
        :class:`encre.gateway.config.PlatformConfig` produced from
        ``config.yaml`` wins over process-level env where the two disagree.
        No SDK clients or tasks are created here; :meth:`connect` builds them
        lazily so an adapter that never connects (e.g. registered but
        unenabled) does not allocate sockets or import-time state.

        Args:
            config: The per-platform config block; ``config.extra`` carries
                ``client_id``, ``client_secret``, ``card_template_id`` and
                ``robot_code`` alongside the group-gating keys.
        """
        super().__init__(config, Platform.DINGTALK)

        extra = config.extra or {}
        self._client_id: str = extra.get("client_id") or os.getenv("DINGTALK_CLIENT_ID", "")
        self._client_secret: str = extra.get("client_secret") or os.getenv("DINGTALK_CLIENT_SECRET", "")

        # Group-chat gating (mirrors Slack/Telegram/Discord/WhatsApp conventions).
        # Mention state is the structured ``is_in_at_list`` attribute from the
        # dingtalk-stream SDK (set from the callback's ``isInAtList`` flag),
        # not text parsing.
        self._mention_patterns: List[re.Pattern] = self._compile_mention_patterns()
        self._allowed_users: Set[str] = self._load_allowed_users()

        self._stream_client: Any = None
        self._stream_task: Optional[asyncio.Task] = None
        self._http_client: Optional["httpx.AsyncClient"] = None
        self._card_sdk: Optional[Any] = None
        self._robot_sdk: Optional[Any] = None
        self._robot_code: str = extra.get("robot_code") or self._client_id

        # Message deduplication
        self._dedup = MessageDeduplicator(max_size=1000)
        # Map chat_id -> (session_webhook, expired_time_ms) for reply routing
        self._session_webhooks: Dict[str, tuple[str, int]] = {}
        # Map chat_id -> last inbound ChatbotMessage. Keyed by chat_id instead
        # of a single class attribute to avoid cross-message clobbering when
        # multiple conversations run concurrently.
        self._message_contexts: Dict[str, Any] = {}
        self._card_template_id: Optional[str] = extra.get("card_template_id")

        # Chats for which we've already fired the Done reaction -- prevents
        # double-firing across segment boundaries or parallel flows
        # (tool-progress + stream-consumer both finalizing their cards).
        # Reset each inbound message.
        self._done_emoji_fired: Set[str] = set()
        # Cards in streaming state per chat: chat_id -> { out_track_id -> last_content }.
        # Every `send()` creates+finalizes a card (closed state).  A subsequent
        # `edit_message(finalize=False)` re-opens the card (DingTalk's API
        # allows streaming_update on a finalized card -- it flips back to
        # streaming).  We track those reopened cards so the next `send()` can
        # auto-close them as siblings -- otherwise tool-progress cards get
        # stuck in streaming state forever.
        self._streaming_cards: Dict[str, Dict[str, str]] = {}
        # Track fire-and-forget emoji/reaction coroutines so Python's GC
        # doesn't drop them mid-flight, and we can cancel them on disconnect.
