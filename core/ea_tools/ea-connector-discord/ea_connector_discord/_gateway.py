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

"""
Gateway connection, lifecycle, liveness probing, and teardown for the Discord adapter.
"""

from __future__ import annotations

import asyncio
import discord
import math
import os
import sys
import time
from contextlib import suppress
from discord import Intents, Message as DiscordMessage
from discord.ext import commands
from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import MessageDeduplicator, MessageEvent, ThreadParticipationTracker
from typing import Any, Callable, Dict, Optional
from ._common import (
    _DISCORD_COMMAND_SYNC_MAX_RATE_LIMIT_SLEEP_SECONDS,
    _DiscordNonConversationalMessageTracker,
    _abort_discord_websocket_transport,
    _build_allowed_mentions,
    _clean_discord_id,
    _discord_ready_timeout_seconds,
    _find_discord_windows_bundled_opus,
    _wait_for_ready_or_bot_exit,
    env_float,
    logger,
)
from ._voice import VoiceReceiver


def _consume_task_result(task: asyncio.Task) -> None:
    """Retrieve a finished task's outcome so asyncio emits no unhandled warning."""
    if task.cancelled():
        return
    with suppress(Exception):
        task.exception()


class DiscordGatewayMixin:
    """Connection lifecycle, liveness probing, and teardown helpers."""

    def __init__(self, config: PlatformConfig):
        """Build an unconnected adapter for one Discord profile.

        Every field is initialized here so the instance is fully formed before
        :meth:`connect` runs; nothing in this constructor performs network or
        filesystem I/O beyond loading the voice-effect settings and warming the
        two persistent trackers. Construction is deliberately side-effect free
        apart from building the
        :class:`encre.gateway.platforms.base.ThreadParticipationTracker` and
        :class:`_DiscordNonConversationalMessageTracker`, both of which read
        their own state files.

        The WebSocket liveness knobs are resolved through
        :meth:`_finite_positive_config_float` / :meth:`_config_int`, which map
        ``0`` and non-finite values to "disabled" so a malformed config entry
        cannot disable the whole gateway instead of just the probe.

        Args:
            config: Platform configuration for this profile, whose ``extra``
                mapping carries Discord-specific settings such as
                ``slash_commands``, ``voice_fx`` and ``missed_message_backfill``.

        Returns:
            None.
        """
        super().__init__(config, Platform.DISCORD)
        self._client: Optional[commands.Bot] = None
        self._ready_event = asyncio.Event()
        self._allowed_user_ids: set = set()  # For button approval authorization
        self._allowed_role_ids: set = set()  # For DISCORD_ALLOWED_ROLES filtering
        self.gateway_runner = None  # Set by gateway/run.py for cross-platform delivery
        # Voice channel state (per-guild)
        self._voice_clients: Dict[int, Any] = {}  # guild_id -> VoiceClient
        self._voice_locks: Dict[int, asyncio.Lock] = {}  # guild_id -> serialize join/leave
        # Text batching: merge rapid successive messages
        self._text_batch_delay_seconds = env_float("ENCRE_DISCORD_TEXT_BATCH_DELAY_SECONDS", 0.6)
        self._text_batch_split_delay_seconds = env_float("ENCRE_DISCORD_TEXT_BATCH_SPLIT_DELAY_SECONDS", 2.0)
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}
        self._voice_text_channels: Dict[int, int] = {}  # guild_id -> text_channel_id
        self._voice_sources: Dict[int, Dict[str, Any]] = {}  # guild_id -> linked text channel source metadata
        self._voice_timeout_tasks: Dict[int, asyncio.Task] = {}  # guild_id -> timeout task
        # Phase 2: voice listening
        self._voice_receivers: Dict[int, VoiceReceiver] = {}  # guild_id -> VoiceReceiver
        self._voice_listen_tasks: Dict[int, asyncio.Task] = {}  # guild_id -> listen loop
        self._voice_input_callback: Optional[Callable] = None  # set by run.py
        self._on_voice_disconnect: Optional[Callable] = None  # set by run.py
        # Resolves the current voice-reply mode ("off"|"voice_only"|"all") for a
        # linked text-channel id; set by run.py. Lets the inactivity timer leave
        # the bot in the channel when the user deliberately picked text-only
        # (/voice off) instead of leaving (/voice leave).
        self._voice_mode_getter: Optional[Callable] = None  # set by run.py
        # Phase 3: continuous voice mixer (ambient idle bed + ducked speech).
        # Installed once per guild on join; lets acks / TTS / the "thinking"
        # loop overlap in one outgoing stream instead of stop-and-swap.
        self._voice_mixers: Dict[int, Any] = {}  # guild_id -> VoiceMixer
        self._ambient_pcm_cache: Optional[bytes] = None  # decoded ambient bed
        self._voice_fx_cfg: Dict[str, Any] = self._load_voice_fx_config()
        # Track threads where the bot has participated so follow-up messages
        # in those threads don't require @mention. Persisted to disk so the
        # set survives gateway restarts.
        self._threads = ThreadParticipationTracker("discord")
        # Persistent typing indicator loops per channel (DMs don't reliably
        # show the standard typing gateway event for bots)
        self._typing_tasks: Dict[str, asyncio.Task] = {}
        self._bot_task: Optional[asyncio.Task] = None
        self._post_connect_task: Optional[asyncio.Task] = None
        # WebSocket-level liveness probe. Discord REST and Gateway are distinct
        # transports: a REST 200 cannot prove that this client is still receiving
        # Gateway events. Sample the current Discord WebSocket's ready/open/ACK
        # state and heartbeat latency instead; after consecutive unhealthy samples
        # use the retryable-fatal path so GatewayRunner rebuilds a fresh adapter.
        # The values are config inputs; zero disables the probe without changing
        # the rest of the adapter lifecycle.
        self._liveness_interval_seconds = self._finite_positive_config_float(
            "websocket_liveness_interval_seconds",
            15.0,
            env_key="ENCRE_DISCORD_LIVENESS_INTERVAL_SECONDS",
        )
        self._liveness_failure_threshold = self._config_int(
            "websocket_liveness_failure_threshold",
            2,
            env_key="ENCRE_DISCORD_LIVENESS_FAILURE_THRESHOLD",
        )
        self._heartbeat_ack_max_age_seconds = self._finite_positive_config_float(
            "websocket_heartbeat_ack_max_age_seconds",
            60.0,
        )
        self._max_latency_seconds = self._finite_positive_config_float(
            "websocket_max_latency_seconds",
            30.0,
        )
        self._liveness_task: Optional[asyncio.Task] = None
        # True while disconnect() is intentionally closing discord.py. The
        # bot task's done callback uses this flag to tell an operator/service
        # shutdown apart from a runtime websocket crash.
        self._disconnecting = False
        self._missed_message_backfill_task: Optional[asyncio.Task] = None
        from encre.pluginapi.system import get_data_dir
        from .recovery import DiscordRecoveryStore

        self._discord_recovery_store = DiscordRecoveryStore(get_data_dir())
        # Dedup cache: prevents duplicate bot responses when Discord RESUME
        # replays gateway events after a reconnect.
        self._dedup = MessageDeduplicator()
        # Reply threading mode: "off" (no replies), "first" (reply-reference on
        # the first chunk only, default), "all" (reply-reference on every chunk).
        self._reply_to_mode: str = getattr(config, "reply_to_mode", "first") or "first"
        self._slash_commands: bool = self.config.extra.get("slash_commands", True)
        # In-memory cache of the bot's last message ID per channel, used by
        # history backfill to skip the full scan on hot paths. Falls back to
        # scanning channel.history() on cache miss (cold start / restart).
        self._last_self_message_id: Dict[str, str] = {}
        # Persistent set of bot-authored lifecycle/status message IDs that are
        # excluded from acting as conversational history boundaries.
        self._nonconversational_messages = _DiscordNonConversationalMessageTracker()
        # Last truncated mid-stream preview delivered per (chat_id, message_id).
        # Once an oversized streaming edit saturates at the 2000-char preview
        # cap, every subsequent progressive edit truncates to the SAME text;
        # re-sending it is a no-op that still counts against Discord's edit
        # rate limit (~1 edit per stream tick for the rest of a long reply).
        # Entries are dropped on finalize.
        self._last_overflow_preview: Dict[tuple, str] = {}
        self._warned_fail_closed_default = False

    def _config_value(self, key: str, default: Any, *, env_key: Optional[str] = None) -> Any:
        """Resolve a liveness value from profile config, env fallback, or default.

        Prefers the value under ``config.extra[key]``; when that is unset and an
        ``env_key`` is supplied, reads the environment variable. Empty values
        fall through to *default*.
        """
        extra = self.config.extra if isinstance(getattr(self.config, "extra", None), dict) else {}
        value = extra.get(key)
        if value is None and env_key:
            value = os.getenv(env_key)
        return default if value is None or value == "" else value

    def _finite_positive_config_float(self, key: str, default: float, *, env_key: Optional[str] = None) -> float:
        """Resolve a finite positive liveness duration; invalid values disable it.

        Non-numeric, non-finite and non-positive results map to ``0.0`` so a
        bad config entry disables the probe rather than the whole adapter.

        Returns:
            float: Positive duration, or ``0.0`` when invalid/disabled.
        """
        try:
            value = float(self._config_value(key, default, env_key=env_key))
        except (TypeError, ValueError):
            return 0.0
        return value if math.isfinite(value) and value > 0 else 0.0

    def _config_int(self, key: str, default: int, *, env_key: Optional[str] = None) -> int:
        """Resolve a positive liveness count; invalid values disable it.

        Booleans and non-numeric values map to ``0`` so a malformed threshold
        cannot silently raise inside the watchdog loop.

        Returns:
            int: Positive count, or ``0`` when invalid/disabled.
        """
        value = self._config_value(key, default, env_key=env_key)
        if isinstance(value, bool):
            return 0
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def _handle_bot_task_done(self, task: asyncio.Task) -> None:
        """Surface post-startup discord.py task exits to the gateway supervisor.

        discord.py reconnects normal gateway interruptions internally. When its
        top-level ``Bot.start()`` task actually exits after the adapter has been
        marked running, the Discord websocket is dead while the Encre gateway
        process can remain alive. Treat that split-brain state as a retryable
        fatal adapter error so ``GatewayRunner._handle_adapter_fatal_error`` can
        remove this adapter and queue Discord for the reconnect watcher.
        """
        if getattr(self, "_disconnecting", False):
            # Intentional service/operator shutdown. Drain the task result so
            # asyncio doesn't emit "exception was never retrieved" warnings.
            with suppress(asyncio.CancelledError, Exception):
                task.exception()
            return

        # Ignore stale callbacks from a previous client if a reconnect already
        # installed a newer Bot.start() task on this adapter instance.
        if self._bot_task is not None and task is not self._bot_task:
            with suppress(asyncio.CancelledError, Exception):
                task.exception()
            return

        if not self._running:
            # Startup failures are handled by _wait_for_ready_or_bot_exit() in
            # connect(); this callback is only for post-startup split-brain.
            with suppress(asyncio.CancelledError, Exception):
                task.exception()
            return

        try:
            exc = task.exception()
        except asyncio.CancelledError:
            return
        except Exception as err:  # pragma: no cover - defensive
            exc = err

        if exc is None:
            message = "Discord gateway task exited without an exception"
        else:
            message = f"Discord gateway task exited: {exc}"

        logger.error("[%s] %s", self.name, message, exc_info=exc if exc else False)
        # ``_set_fatal_error`` records the error and spawns the tracked
        # notification task itself, so the supervisor is notified exactly once.
        self._set_fatal_error("discord_gateway_task_exited", message, retryable=True)

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Connect to Discord and start receiving events.

        Loads the opus codec, resolves allowlists and intents, creates the bot
        client, registers the event handlers and slash commands, then waits for
        READY (racing against the background ``Bot.start()`` task so startup
        failures surface fast). Returns ``True`` once the adapter is marked
        running, ``False`` on any setup or timeout failure.

        Args:
            is_reconnect: Whether this is a reconnect attempt. Kept for
                signature parity with the base adapter.

        Returns:
            bool: True on success, False on failure.
        """
        # Load opus codec for voice channel support
        if not discord.opus.is_loaded():
            import ctypes.util

            opus_candidates = []
            bundled_opus = _find_discord_windows_bundled_opus(discord)
            if bundled_opus:
                opus_candidates.append(bundled_opus)
            opus_path = ctypes.util.find_library("opus")
            if opus_path:
                opus_candidates.append(opus_path)
            # ctypes.util.find_library fails on macOS with Homebrew-installed libs,
            # so fall back to known Homebrew paths if needed.
            if not opus_path:
                _homebrew_paths = (
                    "/opt/homebrew/lib/libopus.dylib",  # Apple Silicon
                    "/usr/local/lib/libopus.dylib",  # Intel Mac
                )
                if sys.platform == "darwin":
                    for _hp in _homebrew_paths:
                        if os.path.isfile(_hp):
                            opus_candidates.append(_hp)
                            break
            for opus_path in opus_candidates:
                try:
                    discord.opus.load_opus(opus_path)
                    if discord.opus.is_loaded():
                        break
                except Exception:
                    logger.warning("Opus codec found at %s but failed to load", opus_path)
            if not discord.opus.is_loaded():
                logger.warning("Opus codec not found — voice channel playback disabled")

        if not self.config.token:
            logger.error("[%s] No bot token configured", self.name)
            return False

        try:
            # Parse allowed user entries (may contain usernames or IDs)
            allowed_env = os.getenv("DISCORD_ALLOWED_USERS", "")
            if allowed_env:
                self._allowed_user_ids = {_clean_discord_id(uid) for uid in allowed_env.split(",") if uid.strip()}

            # Parse DISCORD_ALLOWED_ROLES — comma-separated role IDs.
            # Users with ANY of these roles can interact with the bot.
            roles_env = os.getenv("DISCORD_ALLOWED_ROLES", "")
            if roles_env:
                self._allowed_role_ids = {int(rid.strip()) for rid in roles_env.split(",") if rid.strip().isdigit()}

            # Set up intents.
            # Message Content is a privileged intent required for normal text
            # replies; it must be enabled in the Developer Portal (Discord
            # requires privileged-intent review once the app reaches its
            # unique-user threshold). Server Members is only needed when the
            # allowlist contains usernames that must be resolved to numeric IDs.
            # Requesting privileged intents that aren't enabled in the Developer
            # Portal can prevent the bot from coming online at all (gateway
            # close code 4014), so avoid requesting members intent unless it is
            # actually necessary.
            intents = Intents.default()
            intents.message_content = True
            intents.dm_messages = True
            intents.guild_messages = True
            intents.members = (
                # ``"*"`` is the open-mode wildcard (honored in _is_allowed_user),
                # not a username to resolve, so it must not pull in the privileged
                # Server Members intent. A numeric-only or wildcard-only allowlist
                # does not need members intent; only name entries that must be
                # resolved to IDs do, and requesting that privileged intent without
                # it being enabled in the Developer Portal can keep the bot offline.
                any(entry != "*" and not entry.isdigit() for entry in self._allowed_user_ids)
                or bool(self._allowed_role_ids)  # Need members intent for role lookup
            )
            intents.voice_states = True

            # Resolve proxy (DISCORD_PROXY > generic env vars > macOS system proxy)
            from encre.pluginapi.gateway import resolve_proxy_url, proxy_kwargs_for_bot

            proxy_url = resolve_proxy_url(platform_env_var="DISCORD_PROXY")
            if proxy_url:
                logger.info("[%s] Using proxy for Discord: %s", self.name, proxy_url)

            # Create bot — proxy= for HTTP, connector= for SOCKS.
            # allowed_mentions is set with safe defaults (no @everyone/roles)
            # so LLM output or echoed user content can't ping the whole
            # server; override per DISCORD_ALLOW_MENTION_* env vars or the
            # discord.allow_mentions.* block in config.yaml.

            # Close any existing client to prevent zombie websocket connections
            # on reconnect. Without this, the previous client stays connected to
            # the Discord gateway and both clients fire on_message, producing
            # duplicate responses.
            if self._client is not None:
                try:
                    if not self._client.is_closed():
                        await self._client.close()
                except Exception:
                    logger.debug("[%s] Failed to close previous Discord client", self.name)
                finally:
                    self._client = None
                    self._ready_event.clear()

            self._client = commands.Bot(
                command_prefix="!",  # Not really used, we handle raw messages
                intents=intents,
                allowed_mentions=_build_allowed_mentions(),
                **proxy_kwargs_for_bot(proxy_url),
            )
            adapter_self = self  # capture for closure

            # Register event handlers
            @self._client.event
            async def on_ready():
                """Discord READY handler: resolve usernames and unlock startup.

                Fires once the gateway handshake completes. It resolves any
                display-name entries in the allowlist to numeric ids, signals
                the :attr:`_ready_event` that :meth:`connect` is awaiting, and
                schedules the non-critical post-connect work (slash command
                sync, missed-message backfill) so it cannot delay the connect
                call itself.

                Returns:
                    None.
                """
                logger.info("[%s] Connected as %s", adapter_self.name, adapter_self._client.user)

                # Resolve any usernames in the allowlist to numeric IDs
                await adapter_self._resolve_allowed_usernames()
                adapter_self._ready_event.set()

                if adapter_self._post_connect_task and not adapter_self._post_connect_task.done():
                    adapter_self._post_connect_task.cancel()
                adapter_self._post_connect_task = adapter_self._spawn_task(
                    adapter_self._run_post_connect_initialization(),
                    name="discord-post-connect",
                )
                if adapter_self._missed_message_backfill_enabled():
                    adapter_self._ensure_missed_message_backfill_task()

            @self._client.event
            async def on_message(message: DiscordMessage):
                """Discord message gateway event: single ingress funnel.

                Every inbound guild and DM message arrives here, so this is the
                one place the adapter applies its dedup, allowlist, bot-mention
                and channel policies before anything reaches the agent core.

                Args:
                    message: The raw discord.py message object.

                Returns:
                    None.
                """
                await adapter_self._dispatch_discord_message(message)

            @self._client.event
            async def on_voice_state_update(member, before, after):
                """Track voice channel join/leave events.

                Logs membership transitions only in guilds where the bot is
                connected to a voice channel, ignoring the bot's own moves.

                Args:
                    member: Discord member whose voice state changed.
                    before: Prior voice state.
                    after: New voice state.
                """
                # Only track channels where the bot is connected
                bot_guild_ids = set(adapter_self._voice_clients.keys())
                if not bot_guild_ids:
                    return
                guild_id = member.guild.id
                if guild_id not in bot_guild_ids:
                    return
                # Ignore the bot's own state change
                if member == adapter_self._client.user:
                    return

                joined = before.channel is None and after.channel is not None
                left = before.channel is not None and after.channel is None
                switched = before.channel is not None and after.channel is not None and before.channel != after.channel

                if joined or left or switched:
                    logger.info(
                        "Voice state: %s (%d) %s (guild %d)",
                        member.display_name,
                        member.id,
                        "joined " + after.channel.name
                        if joined
                        else "left " + before.channel.name
                        if left
                        else f"moved {before.channel.name} -> {after.channel.name}",
                        guild_id,
                    )

            # Register slash commands
            if self._slash_commands:
                self._register_slash_commands()

            # Start the bot in background
            self._disconnecting = False
            self._bot_task = self._spawn_task(self._client.start(self.config.token), name="discord-bot")
            if self._bot_task is None:
                logger.error("[%s] No running event loop to start Discord client", self.name)
                return False
            self._bot_task.add_done_callback(self._handle_bot_task_done)

            ready_timeout = _discord_ready_timeout_seconds()
            # Wait for ready, but fail fast if discord.py's background startup
            # task dies first (for example on SOCKS/proxy connect errors).
            await _wait_for_ready_or_bot_exit(
                self._ready_event,
                self._bot_task,
                timeout=None if ready_timeout <= 0 else ready_timeout,
            )

            self._running = True
            self._start_liveness_probe()
            return True

        except asyncio.TimeoutError:
            logger.error("[%s] Timeout waiting for connection to Discord", self.name, exc_info=True)
            # Cancel the background bot task so it cannot fire on_message after
            # this adapter is discarded.  Without this, the task keeps running and
            # a later successful reconnect leaves two active Discord clients that
            # each process every message, producing duplicate threads/responses.
            await self._cancel_bot_task()
            return False
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to connect to Discord: %s", self.name, e, exc_info=True)
            # Same zombie-client hazard as the timeout branch: the background
            # client.start() task may already be running when a later setup
            # step raises. Cancel it so the discarded adapter cannot connect.
            await self._cancel_bot_task()
            return False

    async def _cancel_bot_task(self) -> None:
        """Cancel and await the background ``client.start()`` task, if running.

        Used on connect failure so a discarded adapter cannot keep a live
        Discord client that would process messages after a reconnect. The task
        reference is cleared whether or not it was running.

        Returns:
            None.
        """
        if self._bot_task and not self._bot_task.done():
            self._bot_task.cancel()
            try:
                await self._bot_task
            except (asyncio.CancelledError, Exception):
                pass
        self._bot_task = None

    def _start_liveness_probe(self) -> None:
        """Start the periodic Discord Gateway WebSocket health probe.

        REST success does not prove Gateway event delivery. Sample the active
        Gateway WebSocket's ready/open/ACK state and heartbeat latency instead.
        A disabled knob (any value <= 0) or an already-running loop short-
        circuits without spawning a duplicate task.

        Returns:
            None.
        """
        if (
            self._liveness_interval_seconds <= 0
            or self._liveness_failure_threshold <= 0
            or self._heartbeat_ack_max_age_seconds <= 0
            or self._max_latency_seconds <= 0
        ):
            return
        if self._liveness_task and not self._liveness_task.done():
            return
        self._liveness_task = self._spawn_task(self._liveness_loop(), name="discord-liveness")

    def _read_websocket_health(self, client: Any) -> tuple[bool, str]:
        """Return current Discord Gateway health without making a REST request.

        Samples the live client and its WebSocket in order: READY state, closed
        state, socket open flag, heartbeat ACK age, and heartbeat latency. Each
        failure returns ``(False, reason)`` with a short machine-readable
        reason string; only a fully healthy sample returns ``(True,
        "healthy")``.

        Args:
            client: Active ``discord.Client`` to sample.

        Returns:
            tuple[bool, str]: ``(healthy, reason)``.
        """
        try:
            ready = bool(client.is_ready())
        except Exception:
            return False, "not_ready"
        if not ready:
            return False, "not_ready"

        try:
            if client.is_closed():
                return False, "client_closed"
        except Exception:
            return False, "client_closed"

        websocket = getattr(client, "ws", None)
        try:
            socket_open = bool(websocket is not None and getattr(websocket, "open", False))
        except Exception:
            # A transport object that cannot report its open state is not a
            # usable event stream. Treat it as unhealthy rather than letting
            # the periodic liveness task crash silently.
            return False, "socket_state_unavailable"
        if not socket_open:
            return False, "socket_closed"

        keep_alive = getattr(websocket, "_keep_alive", None)
        last_ack = getattr(keep_alive, "_last_ack", None)
        if not isinstance(last_ack, (int, float)):
            return False, "ack_unavailable"
        ack_age = time.perf_counter() - last_ack
        if not math.isfinite(ack_age) or ack_age > self._heartbeat_ack_max_age_seconds:
            return False, "ack_stale"

        latency = getattr(client, "latency", None)
        if not isinstance(latency, (int, float)) or not math.isfinite(latency):
            return False, "latency_non_finite"
        if latency > self._max_latency_seconds:
            return False, "latency_exceeded"
        return True, "healthy"

    async def _liveness_loop(self) -> None:
        """Force a reconnect after repeated unhealthy Discord Gateway samples.

        Runs until the adapter stops or the probe is disabled. Each unhealthy
        sample increments a counter; once it reaches the failure threshold the
        adapter marks itself retryable-fatal so the runner tears it down and
        builds a replacement, rather than leaving a live-looking but dead
        WebSocket in place.

        Returns:
            None.
        """
        interval = self._liveness_interval_seconds
        threshold = self._liveness_failure_threshold
        failures = 0
        while self._running:
            try:
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                return
            client = self._client
            if not self._running or client is None or self._disconnecting:
                return
            try:
                healthy, reason = self._read_websocket_health(client)
            except Exception:
                # Health sampling must fail closed: an unexpected discord.py
                # attribute change cannot be allowed to kill this watchdog
                # task and leave an apparently-running adapter unrecovered.
                healthy = False
                reason = "health_check_error"
            if healthy:
                failures = 0
                continue

            failures += 1
            logger.warning(
                "[%s] Discord Gateway WebSocket unhealthy (%s, %d/%d)",
                self.name,
                reason,
                failures,
                threshold,
            )
            if failures < threshold:
                continue
            # Mark intentional recovery before closing the client. Closing a
            # healthy-looking but stale transport can complete Bot.start(); its
            # done callback must not overwrite this more specific fatal reason.
            self._disconnecting = True
            logger.error(
                "[%s] Discord Gateway WebSocket remained unhealthy (%s); forcing reconnect",
                self.name,
                reason,
            )
            self._liveness_task = self._spawn_task(
                self._handle_unhealthy_client(client, reason),
                name="discord-liveness-fatal",
            )
            return

    async def _handle_unhealthy_client(self, client: Any, reason: str) -> None:
        """Close the unhealthy client, then record the retryable fatal error.

        The sampler must not await itself through ``disconnect()``, so the
        close and fatal-error recording run in this tracked sibling task.
        Recording the fatal error after the close attempt lets the runner own
        the bounded full teardown once the stale transport is gone, and
        ``_set_fatal_error`` spawns the single tracked supervisor notification.

        Args:
            client: Unhealthy ``discord.Client`` to close.
            reason: Machine-readable health failure reason.

        Returns:
            None.
        """
        failed_websocket = getattr(client, "ws", None)
        try:
            close_task = self._spawn_task(client.close(), name="discord-liveness-close")
            if close_task is not None:
                try:
                    done, _pending = await asyncio.wait({close_task}, timeout=1.0)
                    if close_task not in done:
                        raise asyncio.TimeoutError
                    await close_task
                except asyncio.TimeoutError:
                    logger.warning("[%s] Timed out closing unhealthy Discord client", self.name)
                    close_task.cancel()
                    closing_task = getattr(client, "_closing_task", None)
                    if isinstance(closing_task, asyncio.Task) and closing_task is not close_task:
                        closing_task.cancel()
                        closing_task.add_done_callback(_consume_task_result)
                        # discord.Client.close() caches this task. Clear the cache
                        # before the runner's bounded disconnect makes another
                        # cleanup attempt; the stale task remains owned by its
                        # done callback until it actually exits.
                        client._closing_task = None
                    try:
                        if _abort_discord_websocket_transport(failed_websocket):
                            logger.warning(
                                "[%s] Aborted unresponsive Discord WebSocket transport",
                                self.name,
                            )
                    except Exception:
                        logger.debug(
                            "[%s] Error aborting unhealthy Discord WebSocket transport",
                            self.name,
                            exc_info=True,
                        )
                except Exception:
                    logger.debug("[%s] Error closing unhealthy Discord client", self.name, exc_info=True)
        except Exception:
            logger.debug("[%s] Fatal-error handler raised", self.name, exc_info=True)
        self._set_fatal_error(
            "discord_websocket_health_stale",
            f"Discord Gateway WebSocket health check failed: {reason}",
            retryable=True,
        )

    async def _cancel_background_tasks(self) -> None:
        """Cancel background tasks, but first flush any pending text-batch sends.

        Discord keeps its own ``_pending_text_batch_tasks`` mapping for the
        message-merge logic, outside the base class's ``_background_tasks``.
        Cancelling those without delivering them would drop in-flight replies
        before Discord sends them, leaving the user with tool-log-only output.
        This override awaits every pending batch task before delegating to the
        base cancel, and clamps the flush deadline below the gateway's
        per-adapter disconnect budget
        (``ENCRE_GATEWAY_ADAPTER_DISCONNECT_TIMEOUT``, default 5s) so the outer
        ``wait_for`` cannot hard-cancel mid-flush.

        A tracked task may run the runner's teardown path (the fatal-error
        notifier calls ``disconnect()``); dropping the current task from the
        base tracking set prevents ``gather`` from awaiting itself.

        Returns:
            None.
        """
        pending = list(self._pending_text_batch_tasks.values())
        try:
            if pending:
                logger.info(
                    "[%s] Flushing %d pending text-batch task(s) before shutdown",
                    self.name,
                    len(pending),
                )
                try:
                    await asyncio.wait_for(
                        asyncio.gather(*pending, return_exceptions=True),
                        timeout=self._text_batch_flush_deadline_seconds(),
                    )
                except asyncio.TimeoutError:
                    logger.warning(
                        "[%s] Text-batch flush timed out; cancelling remaining tasks",
                        self.name,
                    )
                    for task in pending:
                        if not task.done():
                            task.cancel()
        finally:
            self._pending_text_batch_tasks.clear()
            self._pending_text_batches.clear()
            current = asyncio.current_task()
            if current is not None:
                self._background_tasks.discard(current)
            await super()._cancel_background_tasks()

    def _text_batch_flush_deadline_seconds(self) -> float:
        """Deadline for flushing pending text batches during shutdown.

        Kept strictly below the gateway's per-adapter disconnect budget so the
        gateway's outer ``asyncio.wait_for`` (which wraps this whole method) does
        not cancel an in-progress flush before we get a chance to cancel our own
        stragglers gracefully. Mirrors the env var the gateway reads in
        ``GatewayRunner._adapter_disconnect_timeout_secs``.
        """
        budget = 5.0  # mirrors gateway _ADAPTER_DISCONNECT_TIMEOUT_SECS_DEFAULT
        raw = os.getenv("ENCRE_GATEWAY_ADAPTER_DISCONNECT_TIMEOUT", "").strip()
        if raw:
            try:
                parsed = float(raw)
                if parsed > 0:
                    budget = parsed
            except ValueError:
                pass
        # Stay strictly below the budget so the gateway's outer wait_for can't
        # pre-empt our own straggler cancellation. Reserve ~20% (min 0.5s) of
        # headroom, and never let the floor push us back up to/over the budget
        # on tiny budgets — cap at 90% of the budget as a hard ceiling.
        headroom = max(0.5, budget * 0.2)
        deadline = max(1.0, budget - headroom)
        return min(deadline, budget * 0.9)

    async def disconnect(self) -> None:
        """Disconnect from Discord and release all gateway resources.

        Cancels every tracked background task (liveness probe, the background
        ``client.start()`` task, post-connect sync, missed-message backfill,
        typing, voice timers, and pending text-batch flushes), leaves every
        active voice channel, closes the client, and clears runtime state.
        Idempotent: safe to call more than once.

        Returns:
            None.
        """
        self._disconnecting = True
        # Cancel all background work first so none of it can dispatch events or
        # fire a fatal error while we tear down. If connect() timed out, the
        # client.start() task may still be running; client.close() alone is not
        # enough because discord.py's reconnect loop can ignore the closed flag
        # while a WebSocket handshake is in flight.
        await self._cancel_background_tasks()
        # Clean up all active voice connections before closing the client
        for guild_id in list(self._voice_clients.keys()):
            try:
                await self.leave_voice_channel(guild_id)
            except Exception as e:  # pragma: no cover - defensive logging
                logger.debug("[%s] Error leaving voice channel %s: %s", self.name, guild_id, e)

        if self._client:
            try:
                await self._client.close()
            except Exception as e:  # pragma: no cover - defensive logging
                logger.warning("[%s] Error during disconnect: %s", self.name, e, exc_info=True)

        self._running = False
        self._client = None
        self._ready_event.clear()
        self._bot_task = None
        self._post_connect_task = None
        self._liveness_task = None
        self._missed_message_backfill_task = None

        logger.info("[%s] Disconnected", self.name)

    async def _run_post_connect_initialization(self) -> None:
        """Finish non-critical startup work after Discord is connected.

        Runs the slash-command sync policy (off / bulk / safe) and persists its
        outcome. A 429 is recorded for backoff, a timeout is logged, and any
        other failure is reported without re-raising so post-connect work can
        never keep the gateway from serving messages.

        Returns:
            None.
        """
        if not self._client:
            return
        try:
            sync_policy = self._get_discord_command_sync_policy()
            if sync_policy == "off":
                logger.info("[%s] Skipping Discord slash command sync (policy=off)", self.name)
                return

            if sync_policy == "bulk":
                synced = await asyncio.wait_for(self._client.tree.sync(), timeout=30)
                logger.info("[%s] Synced %d slash command(s) via bulk tree sync", self.name, len(synced))
                return

            app_id = getattr(self._client, "application_id", None) or getattr(getattr(self._client, "user", None), "id", None)
            fingerprint = self._desired_command_sync_fingerprint()
            skip_reason = self._command_sync_skip_reason(app_id, fingerprint)
            if skip_reason:
                logger.info("[%s] Skipping Discord slash command sync: %s", self.name, skip_reason)
                return
            self._record_command_sync_attempt(app_id, fingerprint)

            http = getattr(self._client, "http", None)
            has_ratelimit_timeout = http is not None and hasattr(http, "max_ratelimit_timeout")
            previous_ratelimit_timeout = getattr(http, "max_ratelimit_timeout", None) if has_ratelimit_timeout else None
            if has_ratelimit_timeout:
                http.max_ratelimit_timeout = _DISCORD_COMMAND_SYNC_MAX_RATE_LIMIT_SLEEP_SECONDS

            try:
                # Discord's per-app command-management bucket is small, and
                # discord.py can otherwise sit inside one long retry sleep
                # before surfacing the 429. Keep the whole sync bounded and
                # persist Discord's retry-after when it refuses the batch.
                summary = await asyncio.wait_for(self._safe_sync_slash_commands(), timeout=600)
            except Exception as e:
                if not self._is_discord_rate_limit(e):
                    raise
                retry_after = self._extract_discord_retry_after(e)
                if retry_after is None:
                    # Rate-limited but no retry-after signal — back off for a
                    # conservative default so we don't slam the bucket again.
                    retry_after = _DISCORD_COMMAND_SYNC_MAX_RATE_LIMIT_SLEEP_SECONDS
                self._record_command_sync_rate_limit(app_id, fingerprint, retry_after)
                logger.warning(
                    "[%s] Discord rate-limited slash command sync; retrying after %.0fs",
                    self.name,
                    retry_after,
                )
                return
            finally:
                if has_ratelimit_timeout:
                    http.max_ratelimit_timeout = previous_ratelimit_timeout

            self._record_command_sync_success(app_id, fingerprint, summary)
            logger.info(
                "[%s] Safely reconciled %d slash command(s): unchanged=%d updated=%d recreated=%d created=%d deleted=%d",
                self.name,
                summary["total"],
                summary["unchanged"],
                summary["updated"],
                summary["recreated"],
                summary["created"],
                summary["deleted"],
            )
        except asyncio.TimeoutError:
            logger.warning(
                "[%s] Slash command sync timed out — Discord rate-limit bucket may be saturated; will retry on next reconnect",
                self.name,
            )
        except asyncio.CancelledError:
            raise
        except Exception as e:  # pragma: no cover - defensive logging
            logger.warning("[%s] Slash command sync failed: %s", self.name, e, exc_info=True)

    async def _resolve_allowed_usernames(self) -> None:
        """
        Resolve non-numeric entries in DISCORD_ALLOWED_USERS to Discord user IDs.

        Users can specify usernames (e.g. "teknium") or display names instead of
        raw numeric IDs.  After resolution, the env var and internal set are updated
        so authorization checks work with IDs only.
        """
        if not self._allowed_user_ids or not self._client:
            return

        numeric_ids = set()
        to_resolve = set()

        for entry in self._allowed_user_ids:
            if entry.isdigit():
                numeric_ids.add(entry)
            elif entry == "*":
                # Preserve the open-mode wildcard verbatim. It is not a
                # username to resolve; without this branch it would land in
                # ``to_resolve``, fail to match any guild member, and then be
                # silently dropped from both ``self._allowed_user_ids`` and
                # ``DISCORD_ALLOWED_USERS`` by the rewrite below — quietly
                # undoing the wildcard fix in ``_is_allowed_user`` after the
                # first ``on_ready``.
                numeric_ids.add(entry)
            else:
                to_resolve.add(entry.lower())

        if not to_resolve:
            return

        print(f"[{self.name}] Resolving {len(to_resolve)} username(s): {', '.join(to_resolve)}")
        resolved_count = 0

        for guild in self._client.guilds:
            # Fetch full member list (requires members intent)
            try:
                members = guild.members
                member_count = getattr(guild, "member_count", None)
                if isinstance(member_count, int) and len(members) < member_count:
                    members = [m async for m in guild.fetch_members(limit=None)]
            except Exception as e:
                logger.warning("Failed to fetch members for guild %s: %s", guild.name, e)
                continue

            for member in members:
                name_lower = member.name.lower()
                display_lower = member.display_name.lower()
                global_lower = (member.global_name or "").lower()

                matched = name_lower in to_resolve or display_lower in to_resolve or global_lower in to_resolve
                if matched:
                    uid = str(member.id)
                    numeric_ids.add(uid)
                    resolved_count += 1
                    matched_name = (
                        name_lower if name_lower in to_resolve else (display_lower if display_lower in to_resolve else global_lower)
                    )
                    to_resolve.discard(matched_name)
                    print(f"[{self.name}] Resolved '{matched_name}' -> {uid} ({member.name}#{member.discriminator})")

            if not to_resolve:
                break

        if to_resolve:
            print(f"[{self.name}] Could not resolve usernames: {', '.join(to_resolve)}")

        # Update internal set and env var so gateway auth checks use IDs
        self._allowed_user_ids = numeric_ids
        os.environ["DISCORD_ALLOWED_USERS"] = ",".join(sorted(numeric_ids))
        if resolved_count:
            print(f"[{self.name}] Updated DISCORD_ALLOWED_USERS with {resolved_count} resolved ID(s)")
