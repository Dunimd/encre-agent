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

"""Adapter state, configuration coercion, shared send routing, and error classification.

Part of the Telegram connector; composed into :class:`TelegramAdapter` in
:mod:`ea_connector_telegram.adapter`.
"""

import asyncio
import os
from typing import Any, Dict, List, Optional, Set

from telegram import Bot, LinkPreviewOptions

from telegram.error import BadRequest, Forbidden, InvalidToken, NetworkError, RetryAfter, TimedOut

from telegram.ext import Application

from encre.pluginapi import Platform, PlatformConfig

from encre.pluginapi.gateway import MessageEvent, utf16_len

from .telegram_network import parse_fallback_ip_env

from .common import (
    _redact_telegram_error_text,
    env_float,
    logger,
)


class TelegramCoreMixin:
    """Adapter state, configuration coercion, shared send routing, and error classification."""

    @staticmethod
    def _env_float_clamped(
        name: str,
        default: float,
        *,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
    ) -> float:
        """Read a float env var, rejecting non-finite values and clamping to bounds.

        Guarantees a finite number usable directly in ``asyncio.sleep()`` and
        similar APIs that reject NaN/Inf.
        """
        import math

        raw = os.getenv(name)
        try:
            value = float(raw) if raw is not None else float(default)
        except (TypeError, ValueError):
            value = float(default)
        if not math.isfinite(value):
            value = float(default)
        if min_value is not None:
            value = max(value, min_value)
        if max_value is not None:
            value = min(value, max_value)
        return value

    @property
    def message_len_fn(self):
        """Return the UTF-16 code-unit length function Telegram enforces its limits with."""
        return utf16_len

    def __init__(self, config: PlatformConfig):
        """Initialize the Telegram adapter with platform configuration.

        Reads ``config.yaml`` extra settings and environment variables to
        configure all mutable state. The constructor sets up batching
        delays, notification mode, rich-message flags, DM topic caches,
        polling lifecycle counters, and media size limits. No I/O or
        network calls are made; the adapter stays disconnected until
        :meth:`connect` is called.

        Args:
            config: A ``PlatformConfig`` instance holding the bot token,
                display settings, and extra configuration keys (e.g.
                ``disable_link_previews``, ``rich_messages``, ``dm_topics``,
                ``base_url``).
        """
        super().__init__(config, Platform.TELEGRAM)
        self._app: Optional[Application] = None
        self._bot: Optional[Bot] = None
        self._webhook_mode: bool = False
        self._mention_patterns = self._compile_mention_patterns()
        self._reply_to_mode: str = getattr(config, "reply_to_mode", "first") or "first"
        self._disable_link_previews: bool = self._coerce_bool_extra("disable_link_previews", False)
        # Bot API 10.1 Rich Messages: when the MarkdownV2 path would degrade
        # richer constructs (tables → bullet lists, task lists, <details>,
        # block math), the raw agent markdown is sent via sendRichMessage /
        # editMessageText's rich_message param instead. Disabled by default so
        # Telegram messages stay easy to copy as plain text; users opt in via
        # the rich_messages config key. Keep this opt-in: current Telegram
        # clients can make rich messages difficult to copy as plain text, which
        # is worse than degraded table/task-list rendering for command snippets
        # and mobile handoffs.
        self._rich_messages_enabled: bool = self._coerce_bool_extra("rich_messages", False)
        # Rich draft previews use a separate opt-in. Telegram macOS / Desktop
        # can leave Bot API 10.1 rich draft frames visually overlaid until the
        # chat is redrawn, while final rich messages stay useful.
        self._rich_drafts_enabled: bool = self._coerce_bool_extra("rich_drafts", False)
        # Latched off after a capability failure on sendRichMessage /
        # sendRichMessageDraft (e.g. a PTB build without the endpoint) so
        # later sends skip the failing rich attempt entirely.
        self._rich_send_disabled: bool = False
        self._rich_draft_disabled: bool = False
        # Transient Telegram sendChatAction failures (network blips, 429/5xx)
        # can occur on every keep-typing tick while the agent waits on a long
        # model call. Back off per chat so a short Telegram-side outage does
        # not spam the API/logs or consume the keep-typing budget.
        self._telegram_typing_cooldown_until: Dict[str, float] = {}
        self._telegram_typing_cooldown_seconds: float = self._coerce_float_extra(
            "typing_cooldown_seconds",
            30.0,
            min_value=1.0,
            max_value=300.0,
        )
        # Buffer rapid/album photo updates so Telegram image bursts arrive as a
        # single MessageEvent instead of interrupting each other across turns.
        self._media_batch_delay_seconds = env_float("ENCRE_TELEGRAM_MEDIA_BATCH_DELAY_SECONDS", 0.8)
        self._pending_photo_batches: Dict[str, MessageEvent] = {}
        self._pending_photo_batch_tasks: Dict[str, asyncio.Task] = {}
        self._media_group_events: Dict[str, MessageEvent] = {}
        self._media_group_tasks: Dict[str, asyncio.Task] = {}
        # Buffer rapid text messages so Telegram client-side splits of long
        # messages are aggregated into a single MessageEvent. Lower defaults
        # (0.3s / 1.0s) let short replies stream without a noticeable wait —
        # combined with the adaptive fast-path in ``_calc_text_batch_delay``,
        # ≤320-codepoint replies settle in ~180ms. All bounds stay
        # conservative for Telegram's ~1 edit/s flood envelope.
        self._text_batch_delay_seconds = self._env_float_clamped(
            "ENCRE_TELEGRAM_TEXT_BATCH_DELAY_SECONDS",
            0.3,
            min_value=0.08,
            max_value=2.0,
        )
        self._text_batch_split_delay_seconds = self._env_float_clamped(
            "ENCRE_TELEGRAM_TEXT_BATCH_SPLIT_DELAY_SECONDS",
            1.0,
            min_value=self._text_batch_delay_seconds,
            max_value=4.0,
        )
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}
        self._drop_delayed_deliveries = False
        self._polling_error_task: Optional[asyncio.Task] = None
        self._polling_conflict_count: int = 0
        self._polling_network_error_count: int = 0
        self._polling_generation: int = 0
        self._polling_progress_event = asyncio.Event()
        self._polling_progress_accepting: bool = False
        self._polling_progress_verifier_task: Optional[asyncio.Task] = None
        self._polling_teardown_started: bool = False
        self._polling_error_callback_ref = None
        self._polling_heartbeat_task: Optional[asyncio.Task] = None
        # Consecutive heartbeat probes that saw queued updates the running
        # poller is not consuming. get_me() cannot detect this — the send path
        # is healthy while the getUpdates consumer is wedged — so the heartbeat
        # also probes get_webhook_info().pending_update_count and escalates to
        # recovery after two consecutive stuck probes.
        self._polling_pending_stuck_count: int = 0
        # Consecutive heartbeat probes that found the updater stopped entirely
        # (running=False) while in polling mode with no reconnect in flight.
        # Distinct from the wedged-but-running case above: the long-poll task
        # is simply gone, so neither the connectivity probe nor PTB's
        # error_callback ever fires and the gateway silently stops receiving
        # messages while the process stays alive.
        self._polling_not_running_count: int = 0
        # A polling generation stays degraded until the dedicated getUpdates
        # request makes successful progress. start_polling() returning and
        # getMe() succeeding on the general request path are not polling-health
        # signals. While this is True, send() short-circuits to failure so
        # callers (cron live-adapter branch) fall through to standalone delivery.
        self._send_path_degraded: bool = False
        self._general_request_drain_lock = asyncio.Lock()
        # DM Topics: cache of topic_name -> message_thread_id (filled at startup)
        self._dm_topics: Dict[str, int] = {}
        # Track forum chats where bot commands have already been registered
        self._forum_command_registered: set[int] = set()
        # Lock to serialize command registration in forum supergroups
        self._forum_lock = asyncio.Lock()
        # Status indicator: when enabled, the bot's short description (the line
        # shown under its name in the profile) is set to "Online" on connect and
        # "Offline" on clean disconnect, so users can tell whether the gateway is
        # up. Telegram bots have no real presence/online dot (that is a
        # user-account feature), so the short description is the closest available
        # surface. Off by default — this mutates the bot's GLOBAL profile, visible
        # to all users. Opt in via extra.status_indicator: true, or set custom
        # strings via extra.status_online / extra.status_offline.
        self._status_indicator_enabled: bool = bool(self.config.extra.get("status_indicator", False))
        self._status_online_text: str = str(self.config.extra.get("status_online", "Online"))
        self._status_offline_text: str = str(self.config.extra.get("status_offline", "Offline"))
        # DM topic configuration from extra.dm_topics
        self._dm_topics_config: List[Dict[str, Any]] = self.config.extra.get("dm_topics", [])
        # Precomputed chat_ids that have DM topics configured (for O(1) root-DM ignore check)
        self._dm_topic_chat_ids: Set[str] = {str(e["chat_id"]) for e in self._dm_topics_config if "chat_id" in e}
        # Document size limit. Telegram's public Bot API caps getFile at 20MB;
        # a locally-hosted telegram-bot-api server (configured via
        # extra.base_url) raises that to 2GB, so base_url presence is the
        # opt-in.
        self._max_doc_bytes: int = 2 * 1024 * 1024 * 1024 if self.config.extra.get("base_url") else 20 * 1024 * 1024
        # Per-chat interactive model picker state
        self._model_picker_state: Dict[str, dict] = {}
        self._choice_picker_state: Dict[str, dict] = {}
        # Approval button state: message_id → session_key
        self._approval_state: Dict[int, str] = {}
        # Slash-confirm button state: confirm_id → session_key (for /reload-mcp
        # and any other slash-confirm prompts; see GatewayRunner._request_slash_confirm).
        self._slash_confirm_state: Dict[str, str] = {}
        # Clarify button state: clarify_id → session_key (for the clarify tool's
        # multiple-choice prompts; see GatewayRunner clarify_callback wiring).
        self._clarify_state: Dict[str, str] = {}
        # Notification mode for message sends.
        # "important" — only final responses, approvals, and slash confirmations
        #               trigger notifications; tool progress, streaming, status
        #               messages are delivered silently via disable_notification.
        #               This is the default — Telegram users found per-tool-call
        #               push notifications too noisy.
        # "all"       — every message triggers a push notification (opt-in via
        #               display.platforms.telegram.notifications).
        self._notifications_mode: str = "important"
        # send_or_update_status() bookkeeping: {(chat_id, status_key) -> bot message_id}
        # Tracks status bubbles owned by this adapter so subsequent calls with the
        # same key edit the same message instead of appending new ones.
        self._status_message_ids: Dict[tuple, str] = {}
        # Last truncated mid-stream preview delivered per (chat_id, message_id).
        # Once an oversized streaming edit saturates at the 4096 preview cap,
        # every subsequent progressive edit truncates to the SAME text; sending
        # it again is a no-op that still burns Telegram's flood budget (~1
        # edit/0.8s × the rest of the stream ⇒ flood control with 200s+
        # penalties, hanging final delivery). Dedup here so a saturated preview
        # goes quiet until finalize. Bounded: entries are dropped on finalize.
        self._last_overflow_preview: Dict[tuple, str] = {}
        # Background task that runs post-connect housekeeping (command-menu
        # registration + DM-topic setup) off the connect path so a slow Bot
        # API call (e.g. a set_my_commands stall for certain tokens) cannot
        # blow the gateway's connect timeout.
        self._post_connect_task: Optional[asyncio.Task] = None

    def _mark_connected(self) -> None:
        """Mark the adapter as connected and clear the delayed-delivery drop guard.

        Invoked by the base class after a successful :meth:`connect`.
        Resets ``_drop_delayed_deliveries`` to ``False`` so that buffered
        text/photo/media-group flush tasks resume dispatching after a
        reconnect.

        Returns:
            None.
        """
        self._drop_delayed_deliveries = False
        super()._mark_connected()

    def _mark_disconnected(self) -> None:
        """Mark the adapter as disconnected and set the delayed-delivery drop guard.

        Invoked by the base class during disconnect. Sets
        ``_drop_delayed_deliveries`` to ``True`` so that any buffered flush
        tasks still pending after disconnect drop their payloads instead of
        dispatching into a torn-down session.

        Returns:
            None.
        """
        self._drop_delayed_deliveries = True
        super()._mark_disconnected()

    def _set_fatal_error(self, code: str, message: str, *, retryable: bool) -> None:
        """Set a fatal error and raise the delayed-delivery drop guard.

        Invoked by the base class when a fatal error is detected. Sets
        ``_drop_delayed_deliveries`` to ``True`` so that buffered flush
        tasks drop their payloads instead of dispatching.

        Args:
            code: A string error code (e.g. ``"telegram_network_error"``,
                ``"telegram_connect_error"``).
            message: A human-readable error message.
            retryable: When ``True``, the error is retryable and the
                gateway runner may attempt a reconnect.

        Returns:
            None.
        """
        self._drop_delayed_deliveries = True
        super()._set_fatal_error(code, message, retryable=retryable)

    def _should_drop_delayed_delivery(self) -> bool:
        """True once teardown/fatal-error started — delayed flushes must drop.

        Buffered text/photo/media-group flushes sit behind an ``asyncio.sleep``.
        If disconnect wins the race, dispatching them spawns an agent on a
        torn-down session, yielding stale/duplicate deliveries.
        """
        return bool(getattr(self, "_drop_delayed_deliveries", False))

    def _notification_kwargs(self, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Return ``disable_notification`` kwargs when the adapter is in silent mode.

        In "important" mode, all message sends go out silently
        (``disable_notification=True``) unless the caller explicitly requests a
        notification by setting ``metadata["notify"] = True``.
        """
        if getattr(self, "_notifications_mode", "important") != "important":
            return {}
        if (metadata or {}).get("notify"):
            return {}
        return {"disable_notification": True}

    @classmethod
    def _metadata_thread_id(cls, metadata: Optional[Dict[str, Any]]) -> Optional[str]:
        """Read the message thread ID from send metadata.

        Reads the thread ID from either ``thread_id`` or
        ``message_thread_id`` in the metadata dict. Used to route outbound
        messages to the correct forum topic or DM topic lane.

        Args:
            metadata: The send metadata dict, or ``None``.

        Returns:
            The thread ID as a string, or ``None`` if not present.
        """
        if not metadata:
            return None
        thread_id = metadata.get("thread_id") or metadata.get("message_thread_id")
        return str(thread_id) if thread_id is not None else None

    @classmethod
    def _metadata_direct_messages_topic_id(cls, metadata: Optional[Dict[str, Any]]) -> Optional[str]:
        """Read the direct-messages topic ID from send metadata.

        Reads the direct-messages topic ID from either
        ``direct_messages_topic_id`` or
        ``telegram_direct_messages_topic_id`` in the metadata dict. Used
        for Bot API Direct Messages topic routing in private chats.

        Args:
            metadata: The send metadata dict, or ``None``.

        Returns:
            The direct-messages topic ID as a string, or ``None`` if not
            present.
        """
        if not metadata:
            return None
        topic_id = metadata.get("direct_messages_topic_id") or metadata.get("telegram_direct_messages_topic_id")
        return str(topic_id) if topic_id is not None else None

    @classmethod
    def _metadata_reply_to_message_id(cls, metadata: Optional[Dict[str, Any]]) -> Optional[int]:
        """Read the reply-to message ID from send metadata.

        Reads the reply-to message ID from ``telegram_reply_to_message_id``
        in the metadata dict. Used as a reply anchor for DM topic sends that
        require both a thread ID and a reply target to route to the correct
        topic lane.

        Args:
            metadata: The send metadata dict, or ``None``.

        Returns:
            The reply-to message ID as an ``int``, or ``None`` if not
            present or not convertible to an integer.
        """
        if not metadata:
            return None
        reply_to = metadata.get("telegram_reply_to_message_id")
        return int(reply_to) if reply_to is not None else None

    @classmethod
    def _is_private_dm_topic_send(
        cls,
        chat_id: str,
        thread_id: Optional[str],
        metadata: Optional[Dict[str, Any]],
    ) -> bool:
        """Tell whether this is a private DM topic send that needs a reply anchor.

        Returns ``True`` when the send is targeting a private DM topic lane
        and metadata indicates a reply-fallback path. In this case, the send
        has to include both a ``message_thread_id`` and a
        ``reply_to_message_id`` anchor to route to the correct topic.

        Args:
            chat_id: The chat ID string.
            thread_id: The thread ID string, or ``None``.
            metadata: The send metadata dict, or ``None``.

        Returns:
            ``True`` if this is a private DM topic send requiring a reply
            anchor, ``False`` otherwise.
        """
        if cls._metadata_direct_messages_topic_id(metadata) is not None:
            return bool(
                metadata and metadata.get("telegram_dm_topic_reply_fallback") and cls._metadata_reply_to_message_id(metadata) is not None
            )
        if metadata and metadata.get("telegram_dm_topic_created_for_send"):
            return False
        return bool(thread_id and metadata and metadata.get("telegram_dm_topic_reply_fallback"))

    @staticmethod
    def _dm_topic_missing_anchor_error() -> str:
        """Return the error message for a DM topic send lacking a reply anchor.

        This error is raised when a private DM topic send is attempted without
        the required reply-to message anchor. The Bot API requires both a
        ``message_thread_id`` and a ``reply_to_message_id`` to route to the
        correct topic lane in a private chat.

        Returns:
            A human-readable error message string.
        """
        return "Telegram DM topic delivery requires a reply anchor; refusing to send outside the requested topic"

    @classmethod
    def _reply_to_message_id_for_send(
        cls,
        reply_to: Optional[str],
        metadata: Optional[Dict[str, Any]] = None,
        reply_to_mode: Optional[str] = None,
    ) -> Optional[int]:
        """Determine the reply-to message ID for an outbound send.

        If an explicit ``reply_to`` is provided, it is converted to an
        integer and returned. Otherwise, for DM topic fallback sends,
        the reply-to ID is extracted from metadata unless
        ``reply_to_mode`` is ``"off"``.

        Args:
            reply_to: An explicit reply-to message ID string, or
                ``None``.
            metadata: The send metadata dict, or ``None``.
            reply_to_mode: The reply threading mode (``"first"``,
                ``"all"``, or ``"off"``), or ``None``.

        Returns:
            The reply-to message ID as an ``int``, or ``None`` if no
            reply anchor should be included.
        """
        if reply_to:
            return int(reply_to)
        if metadata and metadata.get("telegram_dm_topic_reply_fallback"):
            if reply_to_mode == "off":
                return None
            return cls._metadata_reply_to_message_id(metadata)
        return None

    @classmethod
    def _thread_kwargs_for_send(
        cls,
        chat_id: str,
        thread_id: Optional[str],
        metadata: Optional[Dict[str, Any]] = None,
        reply_to_message_id: Optional[int] = None,
        reply_to_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return Telegram send kwargs for forum and DM topic routing.

        Supergroup/forum topics use ``message_thread_id``. True Bot API Direct
        Messages topics can opt in with explicit ``direct_messages_topic_id``
        metadata. Encre-created private-chat topic lanes are marked with
        ``telegram_dm_topic_reply_fallback``. Live replies send the private
        topic thread id together with a reply anchor; synthetic/resumed sends
        without an anchor use ``direct_messages_topic_id`` when metadata has it.
        ``message_thread_id`` alone can render outside the visible lane.

        When ``reply_to_mode`` is ``"off"``, the reply anchor is suppressed for
        DM-topic fallback sends while preserving the ``message_thread_id`` so
        the message still lands in the correct topic.
        """
        if metadata and metadata.get("telegram_dm_topic_reply_fallback"):
            if reply_to_mode == "off":
                return {"message_thread_id": cls._message_thread_id_for_send(thread_id)}
            if reply_to_message_id is None:
                reply_to_message_id = cls._metadata_reply_to_message_id(metadata)
            if reply_to_message_id is None:
                direct_topic_id = cls._metadata_direct_messages_topic_id(metadata)
                if direct_topic_id is not None:
                    return {
                        "message_thread_id": None,
                        "direct_messages_topic_id": int(direct_topic_id),
                    }
                return {}
            return {"message_thread_id": cls._message_thread_id_for_send(thread_id)}
        direct_topic_id = cls._metadata_direct_messages_topic_id(metadata)
        if direct_topic_id is not None:
            return {
                "message_thread_id": None,
                "direct_messages_topic_id": int(direct_topic_id),
            }
        return {"message_thread_id": cls._message_thread_id_for_send(thread_id)}

    @classmethod
    def _message_thread_id_for_send(cls, thread_id: Optional[str]) -> Optional[int]:
        """Convert a thread ID string to an int for sendMessage calls.

        Telegram's Bot API rejects ``message_thread_id=1`` for sends in the
        forum General topic. This method maps the General topic ID ``"1"`` to
        ``None`` so the parameter is dropped entirely.

        Args:
            thread_id: The thread ID string, or ``None``.

        Returns:
            The thread ID as an ``int``, or ``None`` if the thread ID is
            empty, ``None``, or the General topic ID ``"1"``.
        """
        if not thread_id or str(thread_id) == cls._GENERAL_TOPIC_THREAD_ID:
            return None
        return int(thread_id)

    @classmethod
    def _message_thread_id_for_typing(cls, thread_id: Optional[str]) -> Optional[int]:
        """Convert a thread ID string to an int for sendChatAction calls.

        Asymmetric with ``_message_thread_id_for_send``: sends map General
        topic ``"1"`` to ``None``, while typing indicators need the real ID to
        appear in the right topic.

        Args:
            thread_id: The thread ID string, or ``None``.

        Returns:
            The thread ID as an ``int``, or ``None`` if empty.
        """
        if not thread_id:
            return None
        return int(thread_id)

    @staticmethod
    def _is_thread_not_found_error(error: Exception) -> bool:
        """Check whether an exception is a Telegram "thread not found" error.

        Triggers the DM topic reply-anchor retry logic that falls back to a
        send without the thread ID.

        Args:
            error: The exception to inspect.

        Returns:
            ``True`` if the error message contains "thread not found"
            (case-insensitive), ``False`` otherwise.
        """
        return "thread not found" in str(error).lower()

    @staticmethod
    def _is_bad_request_error(error: Exception) -> bool:
        """Check whether an exception is a Telegram BadRequest error.

        These are permanent errors (e.g. "message not modified",
        "thread not found") that should not be retried.

        Args:
            error: The exception to inspect.

        Returns:
            ``True`` if the exception class name contains "badrequest"
            (case-insensitive) or is an instance of
            ``telegram.error.BadRequest``, ``False`` otherwise.
        """
        name = error.__class__.__name__.lower()
        if name == "badrequest" or name.endswith("badrequest"):
            return True
        return isinstance(error, BadRequest)

    @classmethod
    def _should_retry_without_dm_topic_reply_anchor(
        cls,
        error: Exception,
        metadata: Optional[Dict[str, Any]],
        reply_to_message_id: Optional[int],
    ) -> bool:
        """True when a DM-topic send should be retried with routing stripped.

        Two scenarios trigger the retry:

        1. The original anchor-stale case — the reply target was deleted, so
           Bot API returns "message to be replied not found". The retry drops
           the reply anchor and the topic id together.

        2. The synthetic-event case (introduced with the
           ``direct_messages_topic_id`` fallback for sends without an anchor):
           if Bot API rejects the topic id itself with any BadRequest that
           mentions topic/thread routing, the send is retried without routing
           rather than dropping the message.
        """
        if not (metadata and metadata.get("telegram_dm_topic_reply_fallback")):
            return False
        if not cls._is_bad_request_error(error):
            return False
        err_lower = str(error).lower()
        if reply_to_message_id is not None and "message to be replied not found" in err_lower:
            return True
        # Synthetic / resumed sends route via ``direct_messages_topic_id``
        # instead of a reply anchor. If Telegram rejects the topic id, fall
        # back to an unthreaded DM send.
        if metadata.get("direct_messages_topic_id"):
            topic_markers = (
                "direct_messages_topic",
                "message thread not found",
                "thread not found",
                "topic_closed",
                "topic_deleted",
                "topic not found",
            )
            if any(marker in err_lower for marker in topic_markers):
                return True
        return False

    async def _send_with_dm_topic_reply_anchor_retry(
        self,
        send_fn: Any,
        send_kwargs: Dict[str, Any],
        metadata: Optional[Dict[str, Any]],
        reply_to_message_id: Optional[int],
        media_label: str,
        reset_media: Optional[Any] = None,
    ) -> Any:
        """Retry a stale private-topic media reply once without the topic anchor.

        When a DM-topic send fails because the reply target was deleted (Bot
        API "message to be replied not found") or the topic id itself was
        rejected, this strips the ``reply_to_message_id`` and topic routing
        from the kwargs and re-sends once. A failed cleanup must not turn into
        a failed user-facing send, so only the anchor is dropped and the
        message is delivered unthreaded rather than lost.
        """
        try:
            return await send_fn(**send_kwargs)
        except Exception as send_err:
            if not self._should_retry_without_dm_topic_reply_anchor(
                send_err,
                metadata,
                reply_to_message_id,
            ):
                raise
            logger.warning(
                "[%s] Reply target deleted for Telegram %s, retrying without reply/topic anchor: %s",
                self.name,
                media_label,
                _redact_telegram_error_text(send_err),
            )
            if reset_media is not None:
                reset_media()
            retry_kwargs = dict(send_kwargs)
            retry_kwargs["reply_to_message_id"] = None
            retry_kwargs.pop("message_thread_id", None)
            retry_kwargs.pop("direct_messages_topic_id", None)
            return await send_fn(**retry_kwargs)

    def _fallback_ips(self) -> list[str]:
        """Return validated fallback IPs from config (filled by ``_apply_env_overrides``)."""
        configured = self.config.extra.get("fallback_ips", []) if getattr(self.config, "extra", None) else []
        if isinstance(configured, str):
            configured = configured.split(",")
        return parse_fallback_ip_env(",".join(str(v) for v in configured) if configured else None)

    @staticmethod
    def _looks_like_polling_conflict(error: Exception) -> bool:
        """Check whether an exception indicates a polling conflict.

        Telegram returns a Conflict error when two getUpdates requests
        are active simultaneously (e.g. two bot instances running with
        the same token). This is a permanent error that requires
        stopping one of the instances rather than retrying.

        Args:
            error: The exception to inspect.

        Returns:
            ``True`` if the error class name is "conflict" or the
            message contains conflict-related text, ``False`` otherwise.
        """
        text = str(error).lower()
        return (
            error.__class__.__name__.lower() == "conflict"
            or "terminated by other getupdates request" in text
            or "another bot instance is running" in text
        )

    @staticmethod
    def _looks_like_network_error(error: Exception) -> bool:
        """Return True for transient transport failures that warrant a reconnect."""
        name = error.__class__.__name__.lower()
        if name in {"badrequest", "invalidtoken", "forbidden", "retryafter"}:
            return False
        if name in {"networkerror", "timedout", "connectionerror"}:
            return True
        if isinstance(error, (BadRequest, InvalidToken, Forbidden, RetryAfter)):
            return False
        if isinstance(error, (NetworkError, TimedOut)):
            return True
        return isinstance(error, OSError)

    @staticmethod
    def _looks_like_connect_timeout(error: Exception) -> bool:
        """Return True when a Telegram TimedOut wraps a connect-timeout.

        A plain Telegram TimedOut may mean the request reached Telegram and
        must not be re-sent. A ConnectTimeout means the TCP connection was
        never established, so re-sending is safe and avoids silent drops.
        """
        seen: set[int] = set()
        stack: list[BaseException] = [error]
        while stack:
            cur = stack.pop()
            ident = id(cur)
            if ident in seen:
                continue
            seen.add(ident)
            name = cur.__class__.__name__.lower()
            text = str(cur).lower()
            if "connecttimeout" in name or "connect timeout" in text or "connect timed out" in text:
                return True
            cause = getattr(cur, "__cause__", None)
            context = getattr(cur, "__context__", None)
            if cause is not None:
                stack.append(cause)
            if context is not None:
                stack.append(context)
        return False

    @staticmethod
    def _looks_like_pool_timeout(error: Exception) -> bool:
        """Return True when a Telegram TimedOut wraps an httpx pool timeout.

        PTB converts ``httpx.PoolTimeout`` into ``telegram.error.TimedOut`` with
        a message that explicitly states the request was *not* sent
        (``"Pool timeout: All connections in the connection pool are occupied.
        Request was *not* sent to Telegram."``). Because the request never left
        the process, re-sending is safe and cannot duplicate -- the opposite of
        a generic TimedOut, which may already have reached Telegram. We match
        the wrapped ``httpx.PoolTimeout`` class as well as the message string so
        the check survives PTB message-wording changes.
        """
        seen: set[int] = set()
        stack: list[BaseException] = [error]
        while stack:
            cur = stack.pop()
            ident = id(cur)
            if ident in seen:
                continue
            seen.add(ident)
            name = cur.__class__.__name__.lower()
            text = str(cur).lower()
            if "pooltimeout" in name or "pool timeout" in text or ("connection pool" in text and "occupied" in text):
                return True
            cause = getattr(cur, "__cause__", None)
            context = getattr(cur, "__context__", None)
            if cause is not None:
                stack.append(cause)
            if context is not None:
                stack.append(context)
        return False

    def _coerce_bool_extra(self, key: str, default: bool = False) -> bool:
        """Read a boolean config extra, coercing string values.

        Handles common truthy/falsy string forms ("true", "1", "yes", "on",
        "false", "0", "no", "off") in addition to native booleans.

        Args:
            key: The extra config key to look up.
            default: The value to return if the key is absent or unparseable.

        Returns:
            A boolean value.
        """
        value = self.config.extra.get(key) if getattr(self.config, "extra", None) else None
        if value is None:
            return default
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "yes", "on"}:
                return True
            if lowered in {"false", "0", "no", "off"}:
                return False
            return default
        return bool(value)

    def _coerce_float_extra(
        self,
        key: str,
        default: float,
        *,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
    ) -> float:
        """Read a float config extra, clamping it to optional bounds.

        Parses the value as a float, returning the default if parsing fails.
        Optionally clamps within ``min_value`` and ``max_value`` bounds.

        Args:
            key: The extra config key to look up.
            default: The value to return if the key is absent or unparseable.
            min_value: Minimum allowed value, or ``None``.
            max_value: Maximum allowed value, or ``None``.

        Returns:
            A float value, clamped to bounds if specified.
        """
        value = self.config.extra.get(key) if getattr(self.config, "extra", None) else None
        if value is None:
            return default
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return default
        if min_value is not None:
            parsed = max(parsed, min_value)
        if max_value is not None:
            parsed = min(parsed, max_value)
        return parsed

    def _link_preview_kwargs(self) -> Dict[str, Any]:
        """Return kwargs to disable link previews on outgoing messages.

        When ``_disable_link_previews`` is enabled, this returns either the
        modern ``LinkPreviewOptions(is_disabled=True)`` (PTB 20+) or the
        older ``disable_web_page_preview=True`` kwarg for PTB builds that do
        not expose ``LinkPreviewOptions``.

        Returns:
            A dict of kwargs to pass to the send call, or ``{}`` if link
            previews stay enabled.
        """
        if not getattr(self, "_disable_link_previews", False):
            return {}
        if LinkPreviewOptions is not None:
            return {"link_preview_options": LinkPreviewOptions(is_disabled=True)}
        return {"disable_web_page_preview": True}
