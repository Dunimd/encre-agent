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

"""Telegram Bot API platform adapter for Encre's gateway layer.

This module composes :class:`TelegramAdapter` from per-responsibility mixins
that live in this package:

* :mod:`.core` -- adapter state, configuration coercion, send routing, and
  error classification;
* :mod:`.auth_gating` -- user/callback authorization and group trigger rules;
* :mod:`.polling` -- connect/disconnect lifecycle, long-polling resilience,
  heartbeat probes, and post-connect housekeeping;
* :mod:`.dm_topics` -- private-chat DM topic creation, lookup, and persistence;
* :mod:`.rich_messages` -- Bot API 10.x rich message delivery and drafts;
* :mod:`.keyboards_callbacks` -- inline keyboards and callback-query handling;
* :mod:`.media` -- outbound media delivery and inbound media caching;
* :mod:`.inbound` -- inbound update handlers, batching, and event building;
* :mod:`.messaging` -- text send/edit/split paths, drafts, typing, and reactions.

Shared helpers and the direct ``python-telegram-bot`` imports live in
:mod:`.common`. Public exports stay in this module so existing plugin imports
keep working.

Dependencies:
    - ``python-telegram-bot`` (PTB) 22.x+ for the Bot API SDK.
    - ``httpx`` for the fallback transport (via :mod:`telegram_network`).
    - ``encre.pluginapi.gateway`` for the adapter interface, media caching,
      session-source helpers, and rich-message table conversion.
"""

import os

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector, apply_yaml_env_fields, set_env_value_if_absent

from encre.pluginapi.gateway import BasePlatformAdapter

from .core import TelegramCoreMixin
from .auth_gating import TelegramAuthGatingMixin
from .polling import TelegramPollingMixin
from .dm_topics import TelegramDmTopicsMixin
from .rich_messages import TelegramRichMessagesMixin
from .keyboards_callbacks import TelegramKeyboardsCallbacksMixin
from .media import TelegramMediaMixin
from .inbound import TelegramInboundMixin
from .messaging import TelegramMessagingMixin

from .common import (
    logger as logger,
    _CHUNK_INDICATOR_ON_FENCE_RE as _CHUNK_INDICATOR_ON_FENCE_RE,
    _DRAIN_TIMEOUT as _DRAIN_TIMEOUT,
    _LOOP_BLOCKED_DUMP_GRACE as _LOOP_BLOCKED_DUMP_GRACE,
    _MDV2_ESCAPE_RE as _MDV2_ESCAPE_RE,
    _POLLING_ERROR_TASK_STUCK_TIMEOUT as _POLLING_ERROR_TASK_STUCK_TIMEOUT,
    _POLLING_GENERATION_CONTEXT as _POLLING_GENERATION_CONTEXT,
    _POLLING_PROGRESS_TIMEOUT as _POLLING_PROGRESS_TIMEOUT,
    _PollingLifecycleAbort as _PollingLifecycleAbort,
    _RICH_PROTECTED_REGION_RE as _RICH_PROTECTED_REGION_RE,
    _TELEGRAM_IMAGE_EXTENSIONS as _TELEGRAM_IMAGE_EXTENSIONS,
    _TELEGRAM_IMAGE_EXT_TO_MIME as _TELEGRAM_IMAGE_EXT_TO_MIME,
    _TELEGRAM_IMAGE_MIME_TO_EXT as _TELEGRAM_IMAGE_MIME_TO_EXT,
    _UPDATER_START_TIMEOUT as _UPDATER_START_TIMEOUT,
    _UPDATER_STOP_TIMEOUT as _UPDATER_STOP_TIMEOUT,
    _await_with_thread_deadline as _await_with_thread_deadline,
    _coerce_duration_seconds as _coerce_duration_seconds,
    _consume_abandoned_task as _consume_abandoned_task,
    _dump_loop_blocked_diagnostics as _dump_loop_blocked_diagnostics,
    _escape_mdv2 as _escape_mdv2,
    _probe_voice_duration_seconds as _probe_voice_duration_seconds,
    _redact_telegram_error_text as _redact_telegram_error_text,
    _rich_normalize_linebreaks as _rich_normalize_linebreaks,
    _run_abandon_cleanup as _run_abandon_cleanup,
    _separate_chunk_indicator_from_fence as _separate_chunk_indicator_from_fence,
    _shutdown_abandoned_app as _shutdown_abandoned_app,
    _strip_mdv2 as _strip_mdv2,
    atomic_replace as atomic_replace,
    check_telegram_requirements as check_telegram_requirements,
    env_float as env_float,
    env_int as env_int,
)


class TelegramAdapter(
    TelegramCoreMixin,
    TelegramAuthGatingMixin,
    TelegramPollingMixin,
    TelegramDmTopicsMixin,
    TelegramRichMessagesMixin,
    TelegramKeyboardsCallbacksMixin,
    TelegramMediaMixin,
    TelegramInboundMixin,
    TelegramMessagingMixin,
    BasePlatformConnector,
    BasePlatformAdapter,
):
    """
    Telegram Bot API platform adapter for Encre's gateway layer.

    Implements the complete Telegram adapter satisfying the
    ``BasePlatformAdapter`` interface. Manages the entire lifecycle of a
    Telegram bot connection: polling or webhook initialization, message
    dispatch, send/edit operations, media upload/download, inline-keyboard
    interactions, and graceful teardown.

    Invariants maintained:
        - ``_bot`` is ``None`` when disconnected and a live PTB ``Bot``
          instance when connected. Every public send/receive method checks
          this guard and returns a failure ``SendResult`` or ``False`` while
          disconnected.
        - ``_send_path_degraded`` is ``True`` during polling recovery or
          after a fatal error. When set, :meth:`send` short-circuits to a
          retryable failure so callers (cron live-adapter branch) fall
          through to standalone delivery.
        - ``_polling_teardown_started`` is set during disconnect and prevents
          background recovery tasks from restarting polling. Only an explicit
          :meth:`connect` call clears this fence.
        - ``_polling_generation`` is incremented on every polling start and
          teardown. Generation-bound progress tracking ensures stale verifier
          tasks from a prior generation do not gate or recover a new one.
        - ``_drop_delayed_deliveries`` is set during disconnect so that
          buffered text/photo/media-group flush tasks drop their payloads
          instead of dispatching into a torn-down session.

    Lifecycle:
        1. Construct via ``_build_adapter`` (factory) or a direct
           ``TelegramAdapter`` instantiation. The constructor reads
           ``config.yaml`` extra settings and sets up all mutable state.
        2. :meth:`connect` builds the PTB application, configures the HTTP
           request transport (proxy/fallback/direct), registers message
           handlers, starts polling or webhook mode, and launches deferred
           post-connect housekeeping (command menu, status indicator, DM
           topic setup).
        3. During the connected phase, PTB callbacks
           (``_handle_text_message``, ``_handle_command``,
           ``_handle_media_message``, ``_handle_location_message``,
           ``_handle_callback_query``) receive updates, map them to
           ``MessageEvent`` instances, and dispatch through
           ``BasePlatformAdapter.handle_message``.
        4. Agent output flows back through :meth:`send` or
           :meth:`edit_message`, producing ``SendResult`` values consumed by
           the gateway stream consumer.
        5. :meth:`disconnect` tears down the polling/webhook lifecycle,
           cancels pending delivery tasks, stops the PTB application, and
           resets all mutable state.

    Thread-safety:
        - The adapter is not thread-safe; every public method must run on
          the same event loop that was active during construction.
        - The fallback transport's sticky lock is an ``asyncio.Lock`` and
          must be acquired only from within a running event loop.
        - Background tasks (polling heartbeat, progress verifier, recovery
          tasks) are managed via ``_background_tasks`` and cancelled during
          disconnect.

    Key collaborators:
        - ``encre.gateway.run.GatewayRunner`` -- drives the adapter lifecycle
          and dispatches agent output.
        - ``encre.gateway.stream_consumer.GatewayStreamConsumer`` -- consumes
          outbound ``SendResult`` values.
        - ``telegram_network.TelegramFallbackTransport`` -- network fallback
          transport for restricted environments.
        - ``telegram_ids`` module -- chat-id parsing and normalization.

    Attributes:
        _app: The PTB ``Application`` instance, or ``None`` while disconnected.
        _bot: The PTB ``Bot`` instance, or ``None`` while disconnected.
        _webhook_mode: ``True`` in webhook mode rather than polling.
        _mention_patterns: Compiled regex patterns that act as group wake-word
            triggers.
        _reply_to_mode: Reply threading mode (``"first"``, ``"all"``, or
            ``"off"``).
        _disable_link_previews: When ``True``, disables link previews on
            every outbound message.
        _rich_messages_enabled: When ``True``, opts into Bot API 10.1
            rich-message delivery for final sends.
        _rich_drafts_enabled: When ``True``, opts into rich draft streaming.
        _rich_send_disabled: Latched off after a capability failure on
            sendRichMessage.
        _rich_draft_disabled: Latched off after a capability failure on
            sendRichMessageDraft.
        _telegram_typing_cooldown_until: Per-chat cooldown timestamps for
            typing-indicator sends after transient failures.
        _telegram_typing_cooldown_seconds: Cooldown duration for typing
            failures (clamped to 1-300 seconds).
        _media_batch_delay_seconds: Delay for buffering photo bursts.
        _pending_photo_batches: In-flight photo-batch buffers keyed by
            batch key.
        _pending_photo_batch_tasks: Flush tasks for photo batches.
        _media_group_events: In-flight media-group buffers keyed by
            media_group_id.
        _media_group_tasks: Flush tasks for media groups.
        _text_batch_delay_seconds: Delay for buffering text message splits.
        _text_batch_split_delay_seconds: Longer delay when a split chunk is
            close to the 4096-character threshold.
        _pending_text_batches: In-flight text-batch buffers keyed by
            session key.
        _pending_text_batch_tasks: Flush tasks for text batches.
        _drop_delayed_deliveries: When ``True``, buffered flushes drop
            their payloads instead of dispatching them.
        _polling_error_task: The current polling recovery task, or ``None``.
        _polling_conflict_count: Consecutive 409 Conflict retries.
        _polling_network_error_count: Consecutive network-error retries.
        _polling_generation: Monotonic counter for polling starts.
        _polling_progress_event: Generation-bound progress signal.
        _polling_progress_accepting: When ``True``, progress events are
            accepted for the current generation.
        _polling_progress_verifier_task: The current progress verifier task.
        _polling_teardown_started: When ``True``, polling teardown is in
            progress and recovery is fenced.
        _polling_error_callback_ref: Reference to the polling error callback
            for retry use.
        _polling_heartbeat_task: The persistent heartbeat probe task.
        _polling_pending_stuck_count: Consecutive heartbeat probes that saw
            queued updates the running poller is not consuming.
        _polling_not_running_count: Consecutive heartbeat probes that found
            the updater stopped entirely.
        _send_path_degraded: When ``True``, send() short-circuits to a
            retryable failure.
        _general_request_drain_lock: Lock guarding the general-request pool
            drain after a pool timeout.
        _dm_topics: Cache of topic_name -> message_thread_id.
        _forum_command_registered: Set of chat IDs where forum commands
            have been lazy-registered.
        _forum_lock: Lock for secure command registration in forum
            supergroups.
        _status_indicator_enabled: When ``True``, the bot's short
            description switches to Online/Offline on connect/disconnect.
        _status_online_text: Text for the online status indicator.
        _status_offline_text: Text for the offline status indicator.
        _dm_topics_config: DM topic configuration from config.yaml.
        _dm_topic_chat_ids: Precomputed set of chat IDs with DM topics
            configured (for O(1) root-DM ignore check).
        _max_doc_bytes: Document size cap in bytes (20 MB for the public API,
            2 GB for a locally-hosted telegram-bot-api).
        _model_picker_state: Per-chat model picker state.
        _choice_picker_state: Per-chat choice picker state.
        _approval_state: Approval button state (message_id to session_key).
        _slash_confirm_state: Slash-confirm button state (confirm_id ->
            session_key).
        _clarify_state: Clarify button state (clarify_id -> session_key).
        _notifications_mode: Notification mode (``"important"`` or
            ``"all"``).
        _status_message_ids: Status bubble tracking (key to message_id).
        _last_overflow_preview: Dedup cache for saturated streaming
            overflow previews.
        _post_connect_task: Background post-connect housekeeping task.
    """

    # Telegram message limits (Bot API hard caps)
    MAX_MESSAGE_LENGTH = 4096
    supports_code_blocks = True  # MarkdownV2 renders fenced code blocks natively.
    splits_long_messages = True  # send() splits via truncate_message(MAX_MESSAGE_LENGTH).
    # Bot API 10.1 Rich Messages cap the raw markdown/html text at 32,768
    # UTF-8 characters; content above that uses the chunking path.
    RICH_MESSAGE_MAX_CHARS = 32768
    # Alias kept so callers using a byte-based name stay valid. The API
    # limit is character-based, not bytes.
    RICH_MESSAGE_MAX_BYTES = RICH_MESSAGE_MAX_CHARS
    # Threshold for detecting Telegram client-side message splits.
    # A chunk at this limit almost certainly has a continuation coming.
    _SPLIT_THRESHOLD = 4000
    MEDIA_GROUP_WAIT_SECONDS = 0.8
    _GENERAL_TOPIC_THREAD_ID = "1"
    text_batch_drop_after_disconnect = True

    # Telegram's edit_message applies MarkdownV2 formatting only on the
    # finalize=True path. Without this flag, stream_consumer._send_or_edit
    # short-circuits when the raw text is unchanged between the last streamed
    # edit and the final edit, skipping the plain-text to MarkdownV2 conversion.
    REQUIRES_EDIT_FINALIZE: bool = True
    # Retrying a turn-final edit consumes more of the same Telegram flood
    # budget while the completed answer stays undelivered. Move straight to
    # the final fallback path instead.
    FALLBACK_ON_FINAL_EDIT_FLOOD: bool = True
    # A failed final edit can leave Telegram clients with only a partial or
    # non-durable preview. Commit empty-tail fallbacks as a fresh final message
    # instead of trusting the preview as completed delivery.
    RESEND_FINAL_ON_EMPTY_STREAM_FALLBACK: bool = True

    # Adaptive text-batch ingress: short messages need a tighter delay so the
    # first token reaches the agent fast. Numbers tuned to feel instant:
    # ≤320 codepoints (one short paragraph) settles in ~180ms; ≤1024
    # (a normal paragraph) in ~240ms; longer waits the configured cap.
    # Always clamped to ``_text_batch_delay_seconds`` so an operator can lower
    # the cap further through an env var.
    _TEXT_BATCH_FAST_LEN = 320
    _TEXT_BATCH_FAST_DELAY_S = 0.18
    _TEXT_BATCH_SHORT_LEN = 1024
    _TEXT_BATCH_SHORT_DELAY_S = 0.24


# ──────────────────────────────────────────────────────────────────────────
# Plugin entry points
#
# This section exposes the gateway-facing contract for the Telegram adapter
# bundled as a plugin: a register(ctx) entry point plus hook implementations
# that fill the per-platform touchpoints — the Platform.TELEGRAM branch in
# gateway/run.py, the telegram_cfg YAML→env/extra translation, the Telegram
# setup wizard, and the _send_telegram dispatch. Telegram uses the generic
# token connected check, so no is_connected override is needed beyond the
# token-presence probe in _is_connected.
# ──────────────────────────────────────────────────────────────────────────


def _resolve_notifications_mode() -> str:
    """Resolve the Telegram notification mode (all/important) from env or
    config.yaml display.platforms.telegram.notifications, defaulting to
    'important'. Mirrors the post-construction step that gateway/run.py's
    adapter creation applies to every platform."""
    mode = os.getenv("ENCRE_TELEGRAM_NOTIFICATIONS", "")
    if not mode:
        try:
            from encre.pluginapi.gateway import cfg_get
            from encre.pluginapi import load_gateway_config

            _gw_cfg = load_gateway_config()
            _raw = cfg_get(_gw_cfg, "display", "platforms", "telegram", "notifications")
            if _raw not in {None, ""}:
                mode = str(_raw).strip().lower()
        except Exception:
            pass
    mode = mode or "important"
    if mode not in {"all", "important"}:
        logger.warning(
            "Unknown telegram notifications mode '%s', defaulting to 'important' (valid: all, important)",
            mode,
        )
        mode = "important"
    return mode


def _build_adapter(config):
    """Factory wrapper that constructs TelegramAdapter and applies the
    resolved notification mode to it."""
    adapter = TelegramAdapter(config)
    try:
        adapter._notifications_mode = _resolve_notifications_mode()
    except Exception:
        adapter._notifications_mode = "important"
    return adapter


def _is_connected(config) -> bool:
    """Telegram is connected when a bot token is configured.

    check_telegram_requirements() only verifies the python-telegram-bot SDK is
    importable, NOT that a token is set — so without this is_connected the
    registry-driven plugin-enable pass in gateway/config.py would enable
    Telegram on any machine that merely has the SDK installed. Gate on the
    token (env or PlatformConfig.token).
    """
    token = getattr(config, "token", None)
    if not token:
        from encre.pluginapi.system import get_env_value

        token = get_env_value("TELEGRAM_BOT_TOKEN") or ""
    return bool(str(token).strip())


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Out-of-process Telegram delivery for cron jobs.

    Implements the standalone_sender_fn contract so ``deliver=telegram`` cron
    jobs have a callable when cron runs separately from the gateway.  The
    local ``_send_telegram`` hook returns ``None`` (no REST sender is wired),
    so no message is produced.
    """
    token = getattr(pconfig, "token", None) or os.getenv("TELEGRAM_BOT_TOKEN", "")
    disable_link_previews = bool(getattr(pconfig, "extra", {}) and pconfig.extra.get("disable_link_previews"))

    async def _send_telegram(*a, **kw):
        """Standalone REST send hook.

        Currently returns ``None`` (no REST sender is wired), so the caller
        produces no message.
        """
        return None

    return await _send_telegram(
        token,
        chat_id,
        message,
        media_files=media_files,
        thread_id=thread_id,
        disable_link_previews=disable_link_previews,
        force_document=force_document,
    )


def interactive_setup() -> None:
    """Configure Telegram bot credentials and allowlist.

    The CLI setup wizard is not invoked by this entry point; the function
    only logs that it is unavailable and returns.
    """
    logger.info("[Telegram] interactive_setup stub (encre not available)")


def _apply_yaml_config(yaml_cfg: dict, telegram_cfg: dict) -> dict | None:
    """Translate config.yaml telegram: keys into TELEGRAM_* env vars and
    PlatformConfig.extra entries.

    Implements the apply_yaml_config_fn contract. Env vars take
    precedence over YAML. Returns a dict of extras to merge into
    PlatformConfig.extra (disable_topic_auto_rename + runtime flags), or None.
    """
    extras: dict = {}

    if "disable_topic_auto_rename" in telegram_cfg:
        extras.setdefault("disable_topic_auto_rename", telegram_cfg["disable_topic_auto_rename"])

    set_env_value_if_absent(
        "TELEGRAM_REQUIRE_MENTION",
        telegram_cfg.get("require_mention", yaml_cfg.get("require_mention")),
        lower=True,
    )
    apply_yaml_env_fields(
        telegram_cfg,
        (
            ("mention_patterns", "TELEGRAM_MENTION_PATTERNS", "json"),
            ("exclusive_bot_mentions", "TELEGRAM_EXCLUSIVE_BOT_MENTIONS", "bool"),
            ("allow_bots", "TELEGRAM_ALLOW_BOTS", "bool"),
            ("guest_mode", "TELEGRAM_GUEST_MODE", "bool"),
            ("observe_unmentioned_group_messages", "TELEGRAM_OBSERVE_UNMENTIONED_GROUP_MESSAGES", "bool"),
            ("free_response_chats", "TELEGRAM_FREE_RESPONSE_CHATS", "csv"),
            ("free_response_topics", "TELEGRAM_FREE_RESPONSE_TOPICS", "csv"),
            ("allowed_chats", "TELEGRAM_ALLOWED_CHATS", "csv"),
            ("allowed_topics", "TELEGRAM_ALLOWED_TOPICS", "csv"),
            ("ignored_threads", "TELEGRAM_IGNORED_THREADS", "csv"),
            ("reactions", "TELEGRAM_REACTIONS", "bool"),
            ("proxy_url", "TELEGRAM_PROXY", "strip"),
            ("reply_to_mode", "TELEGRAM_REPLY_TO_MODE", "rtm"),
            ("allow_from", "TELEGRAM_ALLOWED_USERS", "csv"),
            ("group_allow_from", "TELEGRAM_GROUP_ALLOWED_USERS", "csv"),
            ("group_allowed_chats", "TELEGRAM_GROUP_ALLOWED_CHATS", "csv"),
        ),
    )
    _telegram_extra = telegram_cfg.get("extra") if isinstance(telegram_cfg.get("extra"), dict) else {}
    for _key in ("guest_mode", "disable_link_previews", "observe_unmentioned_group_messages", "free_response_topics"):
        if _key in telegram_cfg:
            extras.setdefault(_key, telegram_cfg[_key])
    # Pass through telegram-specific extra keys (e.g. base_url proxy override),
    # but EXCLUDE the generic shared-config keys that _merge_platform_map in
    # gateway/config.py already merges with correct top-level-over-nested
    # precedence. The apply_yaml_config_fn dispatch merges our return via
    # dict.update() (clobber), so re-emitting those generic keys here would
    # undo that precedence (top-level losing to a nested-fallback block).
    _GENERIC_MERGE_KEYS = {
        "reply_prefix",
        "reply_in_thread",
        "reply_to_mode",
        "unauthorized_dm_behavior",
        "notice_delivery",
        "require_mention",
        "channel_skill_bindings",
        "channel_prompts",
        "gateway_restart_notification",
        "allow_from",
        "allow_admin_from",
        "dm_policy",
        "group_policy",
    }
    for _k, _v in _telegram_extra.items():
        if _k not in _GENERIC_MERGE_KEYS:
            extras.setdefault(_k, _v)

    return extras or None
