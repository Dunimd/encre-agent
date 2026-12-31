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

"""Slack platform adapter.

Bridges Encre conversations to Slack over slack-bolt (Python) in Socket Mode.
The adapter is composed from single-responsibility mixins that live next to
this module in the same package:

* ``connection`` -- Socket Mode transport, reconnect watchdog and clients.
* ``inbound`` -- Events API routing into the message pipeline.
* ``threads`` -- thread history and assistant-thread metadata.
* ``outbound`` -- replies, edits, typing status and reactions.
* ``files`` -- attachment uploads and authenticated media downloads.
* ``interactions`` -- approvals, slash commands and Block Kit actions.
* ``gating`` -- mention, channel and sender authorization gates.
* ``setup`` -- bundled-plugin hooks, setup wizard and standalone sender.

Shared pure helpers and retry policies live in ``common``.
"""

import asyncio
from typing import Any, Dict, Optional, Tuple

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import MessageDeduplicator
from encre_agent.gateway.platforms.connector_common import BasePlatformConnector
from encre.pluginapi.gateway import BasePlatformAdapter

from .block_kit import render_blocks
from .common import (
    _SLACK_AUDIO_MIME_TO_EXT,
    _SLACK_EXT_TO_AUDIO_MIME,
    _SLACK_PROXY_HOSTS,
    _SLACK_STT_SUPPORTED_EXTS,
    _ThreadContextCache,
    _apply_slack_proxy,
    _extract_text_from_slack_blocks,
    _is_slack_voice_clip,
    _resolve_slack_audio_ext,
    _resolve_slack_proxy_url,
    _serialize_slack_blocks_for_agent,
    _slash_user_id,
    check_slack_requirements,
    is_retryable_slack_error,
    slack_retry_after,
    slack_retry_delay,
    slack_retry_handlers,
    slack_response_error,
    slack_response_status,
)
from .connection import _SlackConnectionMixin
from .files import _SlackFilesMixin
from .gating import _SlackGatingMixin
from .inbound import _SlackInboundMixin
from .interactions import _SlackInteractionsMixin
from .outbound import _SlackOutboundMixin
from .setup import (
    _apply_yaml_config,
    _build_adapter,
    _is_connected,
    _standalone_send,
    interactive_setup,
)
from .threads import _SlackThreadsMixin
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

__all__ = [
    "SlackAdapter",
    "check_slack_requirements",
    "interactive_setup",
    "_standalone_send",
    "_apply_yaml_config",
    "_is_connected",
    "_build_adapter",
    "_extract_text_from_slack_blocks",
    "_serialize_slack_blocks_for_agent",
    "_apply_slack_proxy",
    "_SLACK_PROXY_HOSTS",
    "_resolve_slack_proxy_url",
    "_SLACK_AUDIO_MIME_TO_EXT",
    "_SLACK_STT_SUPPORTED_EXTS",
    "_SLACK_EXT_TO_AUDIO_MIME",
    "_resolve_slack_audio_ext",
    "_is_slack_voice_clip",
    "_ThreadContextCache",
    "_slash_user_id",
    "is_retryable_slack_error",
    "slack_retry_after",
    "slack_retry_delay",
    "slack_retry_handlers",
    "slack_response_error",
    "slack_response_status",
    "render_blocks",
]


class SlackAdapter(
    _SlackConnectionMixin,
    _SlackInboundMixin,
    _SlackThreadsMixin,
    _SlackOutboundMixin,
    _SlackFilesMixin,
    _SlackInteractionsMixin,
    _SlackGatingMixin,
    BasePlatformConnector,
    BasePlatformAdapter,
):
    """Slack bot adapter, speaking to Slack over Socket Mode.

    Needs two tokens:

    * ``SLACK_BOT_TOKEN`` (``xoxb-...``) authorises Web API calls.
    * ``SLACK_APP_TOKEN`` (``xapp-...``) authorises the Socket Mode
      connection.

    Capabilities:

    * Direct messages and channel messages (mention-gated in channels).
    * Threaded conversations.
    * File, image, audio, document and video attachments.
    * Native Slack slash commands (``/btw``, ``/stop``, ``/model``, ...).
    * Assistant-thread typing status through ``assistant.threads.setStatus``.

    Multi-workspace note: Slack Connect can surface identical channel and
    thread IDs in more than one workspace, so every cache keyed by a Slack ID
    is additionally keyed by ``team_id``.
    """

    MAX_MESSAGE_LENGTH = 39000  # Slack API caps messages at 40,000 chars; leave margin
    supports_code_blocks = True  # Slack mrkdwn understands fenced code blocks
    # Slack's typing indicator is a text status line (``assistant.threads
    # .setStatus``), so the gateway pushes it a live per-tool phrase.
    supports_status_text = True
    splits_long_messages = True  # send() chunks long messages via truncate_message(MAX_MESSAGE_LENGTH)
    # Slack refuses typed native slash commands inside threads ("/approve is
    # not supported in threads. Sorry!"). The adapter rewrites a leading
    # "!" to "/" for known commands (see _handle_slack_message), so "!" is
    # the prefix that works everywhere -- instruction text has to advertise it.
    typed_command_prefix = "!"

    # Slack supplies both halves the ``in_channel`` continuable-cron feature
    # relies on: a flat-reply outbound gate (``reply_in_thread: false`` makes
    # ``_resolve_thread_ts`` return None for top-level channel messages) AND a
    # whole-channel inbound session bucket keyed ``(platform, channel_id, None)``
    # (the same ``reply_in_thread: false`` path in ``_handle_slack_message``).
    # A continuable cron delivered flat here therefore continues in context on
    # a plain reply.
    supports_inchannel_continuable = True

    def __init__(self, config: PlatformConfig):
        """Set up Slack adapter state from its platform configuration.

        Builds every cache the handlers depend on before any token is checked:
        the per-workspace client and bot-id maps, the channel-to-workspace
        routing table, the Socket Mode dedup guard, the approval and mention
        trackers, the thread context cache and the slash-command context stash.

        Args:
            config: The ``platforms.slack`` :class:`PlatformConfig`; its
                ``extra`` mapping supplies the opt-in knobs read by the
                ``_*_enabled`` / ``_slack_*`` helpers.

        Invariant:
            Every cache keyed by a Slack ID is also keyed by ``team_id``
            (directly or via ``_channel_team``), because Slack Connect can
            expose identical channel and thread IDs in more than one workspace.

        Note:
            Each unbounded set has a ``*_MAX`` constant and is trimmed to half
            of that cap, so a long-lived process cannot grow it without limit.
        """
        super().__init__(config, Platform.SLACK)
        self._app: Optional[Any] = None
        self._handler: Optional[Any] = None
        self._bot_user_id: Optional[str] = None
        # Slack user IDs are scoped to a workspace, so names are cached per
        # workspace too; otherwise a multi-workspace Socket Mode process
        # could show one tenant's display name for another tenant's user.
        self._user_name_cache: Dict[Tuple[str, str], str] = {}
        self._socket_mode_task: Optional[asyncio.Task] = None
        # Multi-workspace routing state
        self._team_clients: Dict[str, Any] = {}  # team_id -> WebClient
        self._team_bot_user_ids: Dict[str, str] = {}  # team_id -> bot_user_id
        self._channel_team: Dict[str, str] = {}  # channel_id -> team_id
        # Dedup guard: Socket Mode redelivers events across reconnects, and
        # without this the bot would answer them twice.
        self._dedup = MessageDeduplicator()
        # message_ts of a pending approval message -> whether it has been
        # resolved; guards against double-clicking an approval button.
        self._approval_resolved: Dict[str, bool] = {}
        # Timestamps of messages the bot itself sent, so a reply inside one of
        # those threads gets answered even without an explicit @mention.
        self._bot_message_ts: set = set()
        self._BOT_TS_MAX = 5000  # cap on _bot_message_ts to avoid unbounded growth
        # Threads in which the bot was @mentioned -- once mentioned, every
        # later message in that thread is answered automatically.
        self._mentioned_threads: set = set()
        self._MENTIONED_THREADS_MAX = 5000
        # Assistant thread metadata, keyed (team_id, channel_id, thread_ts).
        # Slack's AI Assistant lifecycle events can arrive before or alongside
        # the message events and carry the identity needed to scope sessions
        # stably.
        self._assistant_threads: Dict[Tuple[str, str, str], Dict[str, str]] = {}
        self._ASSISTANT_THREADS_MAX = 5000
        # Agent-view context is scoped per workspace and user (never global): a
        # context change from one person's Slack split view must not leak into
        # another person's prompt. Slack also repeats this in later DM events,
        # but the cache covers the gap while lifecycle and message delivery
        # orders differ.
        self._agent_view_contexts: Dict[Tuple[str, str], Dict[str, str]] = {}
        self._AGENT_VIEW_CONTEXTS_MAX = 5000
        # Results of _fetch_thread_context, keyed by cache_key -> _ThreadContextCache
        self._thread_context_cache: Dict[str, _ThreadContextCache] = {}
        self._THREAD_CACHE_TTL = 60.0
        # Message IDs that should get reaction lifecycle (DMs / @mentions).
        self._reacting_message_ids: set = set()
        self._REACTING_MESSAGE_IDS_MAX = 5000
        # Live Assistant statuses by (team_id, channel_id, thread_ts), so a
        # cleanup cannot clear an Assistant thread in an overlapping Slack
        # Connect workspace.
        self._active_status_threads: Dict[Tuple[str, str, str], Dict[str, str]] = {}
        # Best-effort guard so Slack's automatic AI thread title is set once
        # per visible DM thread rather than on every reply.
        self._titled_assistant_threads: set = set()
        self._TITLED_ASSISTANT_THREADS_MAX = 5000
        # Slash-command contexts: stash response_url + user_id so send() can
        # deliver the first reply ephemerally. Keyed (channel_id, user_id) to
        # avoid cross-user collisions. Each value is
        # {"response_url": str, "ts": float}.
        self._slash_command_contexts: Dict[Tuple[str, str], Dict[str, Any]] = {}
        # Socket Mode resilience: record runtime connection state so the
        # adapter can self-heal when Slack silently drops the websocket.
        self._app_token: Optional[str] = None
        self._proxy_url: Optional[str] = None
        self._socket_watchdog_task: Optional[asyncio.Task] = None
        self._socket_reconnect_lock = asyncio.Lock()
        self._socket_watchdog_interval_s = 15.0
        self._socket_reconnect_attempts = 0
        self._socket_disconnect_streak = 0
