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

"""
Matrix adapter state initialization from layered configuration.

"""

import asyncio
import os
import re
from typing import Any, Dict, Optional, Set

from encre.pluginapi.gateway import MessageEvent, ThreadParticipationTracker, resolve_proxy_url

from .common import _resolve_max_message_length
from .crypto import _resolve_e2ee_mode
from .interactions import _MatrixApprovalPrompt, _MatrixChoicePickerPrompt, _MatrixModelPickerPrompt
from .rooms import MatrixRoomIdentity
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _MatrixConfigurationMixin:
    """Resolve every runtime setting from config.extra, env vars and defaults."""

    def _init_matrix_config(self, config) -> None:
        """Populate adapter runtime state from the layered Matrix configuration."""

        self.max_message_length = _resolve_max_message_length(config)

        # Expose the resolved chunk size under the historical uppercase name too,
        # for tooling that reads MAX_MESSAGE_LENGTH off an adapter instance.

        self.MAX_MESSAGE_LENGTH = self.max_message_length

        # A chunk this close to the outbound limit is almost certainly split, so
        # splitting starts here rather than at the hard ceiling.

        self._split_threshold = max(100, self.max_message_length - 100)

        self._homeserver: str = (config.extra.get("homeserver", "") or os.getenv("MATRIX_HOMESERVER", "")).rstrip("/")

        self._access_token: str = config.token or os.getenv("MATRIX_ACCESS_TOKEN", "")

        self._user_id: str = config.extra.get("user_id", "") or os.getenv("MATRIX_USER_ID", "")

        self._password: str = config.extra.get("password", "") or os.getenv("MATRIX_PASSWORD", "")

        self._e2ee_mode: str = _resolve_e2ee_mode(config.extra)

        self._encryption: bool = self._e2ee_mode != "off"

        self._device_id: str = config.extra.get("device_id", "") or os.getenv("MATRIX_DEVICE_ID", "")

        self._device_id_unverified: bool = False

        self._refresh_token: str = config.extra.get("refresh_token", "") or os.getenv("MATRIX_REFRESH_TOKEN", "")

        self._access_token_expires_at: float = 0.0

        self._client: Any = None  # mautrix.client.Client

        self._crypto_db: Any = None  # mautrix.util.async_db.Database

        self._sync_task: Optional[asyncio.Task] = None

        self._invite_join_tasks: Dict[str, asyncio.Task] = {}

        self._closing = False

        self._startup_ts: float = 0.0

        # Clock-skew detection. If the host's system clock runs ahead of real
        # time, the startup grace check `event_ts < startup_ts - 5` silently
        # drops every live message and the symptom is "bot joins rooms but never
        # replies". Only drops that happen well after startup (i.e. not initial-
        # sync backfill) are counted, and a drop only counts when its skew matches
        # the first sampled one within 60s, so backfill from freshly-invited
        # rooms -- which spans hours or days -- does not trip the heuristic.

        self._late_grace_drops: int = 0

        self._late_grace_skew: float = 0.0

        self._clock_skew_warned: bool = False

        self._last_sync_ts: float = 0.0

        # Cached DM status keyed by room id.

        self._dm_rooms: Dict[str, bool] = {}

        self._room_identities: Dict[str, MatrixRoomIdentity] = {}

        self._room_identity_cached_at: Dict[str, float] = {}

        try:
            self._room_identity_ttl_seconds = float(os.getenv("MATRIX_ROOM_IDENTITY_TTL_SECONDS", "60"))

        except ValueError:
            self._room_identity_ttl_seconds = 60.0

        self._room_identity_cache_max = 256

        # Room ids the bot is currently joined to.

        self._joined_rooms: Set[str] = set()

        # Event deduplication: the bounded deque keeps the newest ids while the
        # set gives O(1) membership tests.

        from collections import deque

        self._processed_events: deque = deque(maxlen=1000)

        self._processed_events_set: set = set()

        # Thread participation tracker: marks thread roots the bot takes part in
        # so require_mention can be bypassed inside them.

        self._threads = ThreadParticipationTracker("matrix")

        # Mention/thread gating flags, parsed once from config.extra or env vars.

        self._require_mention: bool = self._parse_require_mention(config)

        self._thread_require_mention: bool = self._parse_thread_require_mention(config)

        free_rooms_raw = config.extra.get("free_response_rooms")

        if free_rooms_raw is None:
            free_rooms_raw = os.getenv("MATRIX_FREE_RESPONSE_ROOMS", "")

        if isinstance(free_rooms_raw, list):
            self._free_rooms: Set[str] = {str(r).strip() for r in free_rooms_raw if str(r).strip()}

        else:
            self._free_rooms: Set[str] = {r.strip() for r in str(free_rooms_raw).split(",") if r.strip()}

        # When non-empty this is a room whitelist: the bot responds only in these
        # rooms. DMs are exempt so personal chats keep working.

        allowed_rooms_raw = config.extra.get("allowed_rooms")

        if allowed_rooms_raw is None:
            allowed_rooms_raw = os.getenv("MATRIX_ALLOWED_ROOMS", "")

        if isinstance(allowed_rooms_raw, list):
            self._allowed_rooms: Set[str] = {str(r).strip() for r in allowed_rooms_raw if str(r).strip()}

        else:
            self._allowed_rooms: Set[str] = {r.strip() for r in str(allowed_rooms_raw).split(",") if r.strip()}

        self._allow_room_mentions: bool = os.getenv("MATRIX_ALLOW_ROOM_MENTIONS", "false").lower() in ("true", "1", "yes")

        self._auto_thread: bool = os.getenv("MATRIX_AUTO_THREAD", "true").lower() in (
            "true",
            "1",
            "yes",
        )

        self._dm_auto_thread: bool = os.getenv("MATRIX_DM_AUTO_THREAD", "false").lower() in {"true", "1", "yes"}

        self._dm_mention_threads: bool = os.getenv("MATRIX_DM_MENTION_THREADS", "false").lower() in ("true", "1", "yes")

        raw_session_scope = os.getenv("MATRIX_SESSION_SCOPE", "auto").strip().lower()

        self._matrix_session_scope = raw_session_scope if raw_session_scope in {"auto", "room", "thread"} else "auto"

        self._process_notices: bool = os.getenv("MATRIX_PROCESS_NOTICES", "false").lower() in ("true", "1", "yes")

        # Lifecycle reactions (eyes/checkmark/cross), toggled by MATRIX_REACTIONS.

        self._reactions_enabled: bool = os.getenv("MATRIX_REACTIONS", "true").lower() not in {"false", "0", "no"}

        self._pending_reactions: dict[tuple[str, str], str] = {}

        # Delay before redacting reactions: it lets homeservers deliver the final
        # message event without tripping "missing event" errors in some clients.
        # 5s is empirically safe. Deliberately not user-tunable -- if it ever
        # needs tuning, add a config.yaml entry rather than an env var.

        self._reaction_redaction_delay_seconds = 5.0

        # Proxy: resolved once here and reused for every Matrix HTTP request.

        self._proxy_url: str | None = resolve_proxy_url(platform_env_var="MATRIX_PROXY")

        if self._proxy_url:
            logger.info("Matrix: proxy configured —%s", self._proxy_url)

        try:
            self._max_media_bytes = int(os.getenv("MATRIX_MAX_MEDIA_BYTES", str(100 * 1024 * 1024)))

        except ValueError:
            self._max_media_bytes = 100 * 1024 * 1024

        # Text batching merges rapid successive messages into one turn
        # (Telegram-style). Matrix clients split long messages around 4000 chars,
        # so a second delay covers messages arriving as several chunks.

        self._text_batch_delay_seconds = float(os.getenv("ENCRE_MATRIX_TEXT_BATCH_DELAY_SECONDS", "0.6"))

        self._text_batch_split_delay_seconds = float(os.getenv("ENCRE_MATRIX_TEXT_BATCH_SPLIT_DELAY_SECONDS", "2.0"))

        self._pending_text_batches: Dict[str, MessageEvent] = {}

        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}

        # Reactions that drive the dangerous-command approval prompt, mapped to
        # the approval scope they grant ("once" for this prompt only, "always"
        # for repeated execution of the same command).

        self._approval_reaction_map = {
            "\u2705": "once",  # — approve this single prompt
            "\U0001f501": "always",  # 🔁 repeat forever
            "\U0001f502": "always",  # 🔂 repeat once-always
            "\u267e\ufe0f": "always",  # ♾️ infinite approval
            "\u267e": "always",  # ♾️ infinite approval
            "\u274c": "deny",  # ❌ deny
            "\U0001f6ab": "deny",  # 🚫 deny
        }

        self._approval_prompts_by_event: Dict[str, _MatrixApprovalPrompt] = {}

        self._approval_prompt_by_session: Dict[str, str] = {}

        self._approval_require_sender: bool = os.getenv("MATRIX_APPROVAL_REQUIRE_SENDER", "true").lower() in ("true", "1", "yes")

        try:
            self._approval_timeout_seconds = int(os.getenv("MATRIX_APPROVAL_TIMEOUT_SECONDS", "300"))

        except ValueError:
            self._approval_timeout_seconds = 300

        self._model_picker_prompts_by_event: Dict[str, _MatrixModelPickerPrompt] = {}

        self._choice_picker_prompts_by_event: Dict[str, _MatrixChoicePickerPrompt] = {}

        allowed_users_raw = os.getenv("MATRIX_ALLOWED_USERS", "")

        self._allowed_user_ids: Set[str] = {u.strip() for u in allowed_users_raw.split(",") if u.strip()}

        self._allowed_room_ids: Set[str] = set(self._allowed_rooms)

        ignore_patterns_raw = os.getenv("MATRIX_IGNORE_USER_PATTERNS", "")

        self._ignored_user_patterns: list[re.Pattern[str]] = []

        for pattern in (p.strip() for p in ignore_patterns_raw.split(",") if p.strip()):
            try:
                self._ignored_user_patterns.append(re.compile(pattern))

            except re.error as exc:
                logger.warning(
                    "Matrix: ignoring invalid MATRIX_IGNORE_USER_PATTERNS entry %r: %s",
                    pattern,
                    exc,
                )
