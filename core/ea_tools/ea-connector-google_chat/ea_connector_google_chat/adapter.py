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

"""Google Chat platform adapter.

The implementation is split across mixin modules in this package:

- ``auth.py``      -- service-account / per-user OAuth clients and ID-token checks
- ``connection.py`` -- connect/disconnect, Pub/Sub supervisor, bot-id resolution
- ``inbound.py``   -- Pub/Sub / HTTP event parsing, dedup, MessageEvent building
- ``commands.py``  -- in-chat ``/setup-files`` attachment-consent command
- ``outbound.py``  -- text send/edit/delete, typing cards, retry, metadata
- ``cards.py``     -- ``cardsV2`` conversion and card/clarification outbound
- ``media.py``     -- attachment download and native media upload
- ``setup.py``     -- registry hooks, setup wizard, standalone REST sender

This module keeps the thin composed adapter class plus the public module-level
exports the plugin entry point and registry rely on.
"""

import asyncio
import os
from pathlib import Path as _Path
from typing import Any, Dict, List, Optional

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import BasePlatformAdapter, MessageDeduplicator
from encre.pluginapi.system import get_data_dir

from .auth import _GoogleChatAuthMixin
from .cards import _GoogleChatCardsMixin, card_spec_to_cards_v2
from .commands import _GoogleChatSetupFilesMixin
from .common import (
    _MAX_TEXT_LENGTH,
    _ThreadCountStore,
    _resolve_env_setting,
    check_google_chat_requirements,
)
from .connection import _GoogleChatConnectionMixin
from .inbound import _GoogleChatInboundMixin
from .media import _GoogleChatMediaMixin
from .outbound import _GoogleChatOutboundMixin
from .setup import (
    _check_for_registry,
    _check_requirements,
    _env_enablement,
    _is_connected,
    _standalone_send,
    _validate_config,
    interactive_setup,
)

__all__ = [
    "GoogleChatAdapter",
    "_build_adapter",
    "_check_for_registry",
    "_check_requirements",
    "_env_enablement",
    "_is_connected",
    "_standalone_send",
    "_validate_config",
    "card_spec_to_cards_v2",
    "check_google_chat_requirements",
    "interactive_setup",
]


class GoogleChatAdapter(
    _GoogleChatAuthMixin,
    _GoogleChatConnectionMixin,
    _GoogleChatInboundMixin,
    _GoogleChatSetupFilesMixin,
    _GoogleChatOutboundMixin,
    _GoogleChatCardsMixin,
    _GoogleChatMediaMixin,
    BasePlatformAdapter,
):
    """Google Chat bot adapter built on Cloud Pub/Sub pull + the Chat REST API.

    Inbound events arrive through one of two transports: a Pub/Sub
    subscription (the default) or an authenticated HTTP callback for
    deployments with no public Pub/Sub consumer. Outbound Chat REST calls go
    through the synchronous ``googleapiclient`` discovery client, so every
    call is wrapped in ``asyncio.to_thread`` to keep the event loop free.

    Required configuration (see the Google Chat block in gateway/config.py):

      GOOGLE_CHAT_PROJECT_ID
      GOOGLE_CHAT_SUBSCRIPTION_NAME
      GOOGLE_CHAT_SERVICE_ACCOUNT_JSON (or GOOGLE_APPLICATION_CREDENTIALS)

    Optional:

      GOOGLE_CHAT_ALLOWED_USERS, GOOGLE_CHAT_ALLOW_ALL_USERS
      GOOGLE_CHAT_HOME_CHANNEL
      GOOGLE_CHAT_MAX_MESSAGES (Pub/Sub FlowControl, default 1)
      GOOGLE_CHAT_MAX_BYTES    (Pub/Sub FlowControl, default 16_777_216 = 16 MiB)

    Attributes:
        MAX_MESSAGE_LENGTH: Hard outbound text cap (see ``_MAX_TEXT_LENGTH``);
            messages longer than this are split by ``_chunk_text``.
        max_message_length: Snake-case capability attribute read by the
            gateway delivery / stream consumer to enable in-place streaming
            edits.
        splits_long_messages: The adapter splits long content itself, so the
            delivery layer must pass the full text through unsplit.
    """

    MAX_MESSAGE_LENGTH = _MAX_TEXT_LENGTH
    max_message_length = _MAX_TEXT_LENGTH
    splits_long_messages = True

    def __init__(self, config: PlatformConfig):
        """Construct the adapter and initialise every piece of outbound state.

        Runs BEFORE ``connect()`` is ever called, so it must not touch the
        network. The google-cloud and googleapiclient dependencies are
        declared in pyproject.toml and imported eagerly by the mixin modules.

        Notable state initialised here:

        * A ``_ThreadCountStore`` is constructed against the data dir (with a
          ``~/.dunimd/encre`` fallback) so the DM main-flow vs side-thread
          heuristic survives restarts.
        * Flow-control knobs and the HTTP-callback URL/audience are resolved
          from ``config.extra`` with env fallbacks, and stripped so a trailing
          space never breaks the bearer-token audience match.

        Args:
            config: This platform's ``PlatformConfig``; Google Chat specifics
                live under ``config.extra`` and the optional home space under
                ``config.home_channel``.

        Invariant:
            ``_typing_card_inflight`` and ``_orphan_typing_messages`` start
            empty, which is what makes the first ``send_typing`` call per chat
            take the create path rather than the wait-for-inflight path.
        """
        # ``Platform("google_chat")`` resolves through ``_missing_()`` to a
        # pseudo-member cached in ``_value2member_map_``. No enum attribute is
        # added to the config ``Platform`` on purpose: bundled platform plugins
        # are looked up by value, not by attribute (same as Teams and IRC).
        super().__init__(config, Platform("google_chat"))
        self._subscriber: Optional[Any] = None
        self._chat_api: Optional[Any] = None
        # User-authed Chat API client built lazily from the OAuth refresh token
        # persisted by the plugin's ``oauth.py`` helper. Required for native
        # ``media.upload`` (bot identity is rejected by that endpoint).
        #
        # Multi-user mode: each user runs ``/setup-files`` ONCE in their own
        # DM and the resulting refresh token is stored under their email.
        # ``_send_file`` looks up the requesting user's email via
        # ``_last_sender_by_chat`` and uses THAT user's token, so when
        # User B asks for a file in B's DM the bot uploads as B (not as
        # whoever first set up files long ago).
        #
        # ``_user_credentials`` / ``_user_chat_api`` hold the single-user
        # token (if any) -- used as a last-ditch fallback when the requesting
        # user has no per-user token yet, which keeps pre-multi-user
        # installs working.
        self._user_chat_api: Optional[Any] = None
        self._user_credentials: Optional[Any] = None
        # Per-email caches. Populated lazily by ``_load_per_user_chat_api``.
        self._user_creds_by_email: Dict[str, Any] = {}
        self._user_chat_api_by_email: Dict[str, Any] = {}
        # chat_id -> most-recent inbound sender's email. Populated in
        # ``_build_message_event`` whenever the inbound event carries a
        # non-empty ``sender.email``. Drives the per-user token lookup
        # in ``_send_file`` so the bot uploads as the user who triggered
        # the request, not as some other authorized user.
        self._last_sender_by_chat: Dict[str, str] = {}
        self._credentials: Optional[Any] = None
        self._project_id: Optional[str] = None
        self._subscription_path: Optional[str] = None
        self._streaming_pull_future: Optional[Any] = None
        self._supervisor_task: Optional[asyncio.Task] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._bot_user_id: Optional[str] = None  # users/{id}
        self._dedup = MessageDeduplicator()
        self._typing_messages: Dict[str, str] = {}
        self._clarify_state: Dict[str, str] = {}
        self._shutting_down = False
        self._rate_limit_hits: Dict[str, int] = {}
        # Most recent inbound thread name per chat_id (space). Google Chat DMs
        # create a NEW thread per top-level user message, but the user
        # views them as one logical conversation. So we:
        #   (a) drop thread_id from the source for DMs (so session_key
        #       stays stable across top-level messages -- see
        #       gateway/session.py:build_session_key).
        #   (b) cache the most recent inbound thread name here so outbound
        #       replies still land in the right visual thread without
        #       re-coupling sessions to threads.
        self._last_inbound_thread: Dict[str, str] = {}
        # Inbound message count per (chat_id, thread_name). Drives the
        # DM main-flow vs side-thread heuristic in _build_message_event
        # and the outbound thread routing in _resolve_thread_id.
        # Persisted to ${data dir}/google_chat_thread_counts.json so active
        # side-threads still resolve as side-threads after a gateway restart.
        try:
            _data_dir = get_data_dir()
        except Exception:
            _data_dir = _Path.home() / ".dunimd" / "encre"
        self._thread_count_store = _ThreadCountStore(_data_dir / "google_chat_thread_counts.json")
        # In-flight typing-card creates per chat_id. send_typing() reserves
        # an Event here BEFORE starting the API call so concurrent calls wait
        # instead of duplicating cards. Cleared in the create_and_record
        # finally block.
        self._typing_card_inflight: Dict[str, asyncio.Event] = {}
        # Orphaned typing cards (created by background tasks that lost a
        # race with send() / another concurrent create). Cleaned up at
        # end-of-turn by on_processing_complete via patch-to-empty so
        # they don't sit in the chat forever as "Encre is thinking".
        self._orphan_typing_messages: Dict[str, List[str]] = {}
        # Pub/Sub FlowControl knobs (env-configurable).
        try:
            self._max_messages = int(os.getenv("GOOGLE_CHAT_MAX_MESSAGES", "1"))
        except (ValueError, TypeError):
            self._max_messages = 1
        try:
            self._max_bytes = int(os.getenv("GOOGLE_CHAT_MAX_BYTES", str(16 * 1024 * 1024)))
        except (ValueError, TypeError):
            self._max_bytes = 16 * 1024 * 1024
        self._http_events_url = _resolve_env_setting(
            self.config.extra,
            "http_events_url",
            "GOOGLE_CHAT_HTTP_EVENTS_URL",
        )
        self._http_events_audience = (
            _resolve_env_setting(self.config.extra, "http_events_audience", "GOOGLE_CHAT_HTTP_EVENTS_AUDIENCE") or self._http_events_url
        )
        self._http_events_service_account_email = _resolve_env_setting(
            self.config.extra,
            "http_events_service_account_email",
            "GOOGLE_CHAT_HTTP_EVENTS_SERVICE_ACCOUNT_EMAIL",
        ).lower()


def _build_adapter(config: PlatformConfig) -> GoogleChatAdapter:
    """Adapter factory: construct an adapter from a platform config.

    Wired into ``GatewayAdapterSpec.adapter_factory`` by ``plugin.py`` and
    invoked by the gateway runner on lookup, so it must stay synchronous and
    cheap -- no network calls, no credential parsing. The real work happens
    in ``connect()``.

    Args:
        config: The ``PlatformConfig`` to build the adapter from.

    Returns:
        A ready-to-connect ``GoogleChatAdapter`` instance.
    """
    return GoogleChatAdapter(config)
