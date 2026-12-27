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

"""Socket Mode connection lifecycle mixin for ``SlackAdapter``."""

import asyncio
import logging
import os
from typing import Any, Dict, Optional

from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
from slack_bolt.async_app import AsyncApp
from slack_sdk.web.async_client import AsyncWebClient

from encre.pluginapi.gateway import safe_url_for_log

from .common import (
    _apply_slack_proxy,
    _resolve_slack_proxy_url,
    slack_retry_handlers,
)

logger = logging.getLogger(__name__)


class _SlackConnectionMixin:
    """Socket Mode transport, multi-workspace clients and lifecycle for ``SlackAdapter``."""

    def _start_socket_mode_handler(self) -> None:
        """Bring up the Slack Socket Mode background task.

        Raises:
            RuntimeError: If the app or the app token has not been set up yet.
        """
        if not self._app or not self._app_token:
            raise RuntimeError("Socket Mode requires an initialized app and app token")

        self._handler = AsyncSocketModeHandler(self._app, self._app_token, proxy=self._proxy_url)
        _apply_slack_proxy(self._handler.client, self._proxy_url)

        task = self._spawn_task(self._handler.start_async(), name="slack-socket-mode")
        if task is None:
            raise RuntimeError("Socket Mode task could not be started")
        self._socket_mode_task = task
        task.add_done_callback(self._on_socket_mode_task_done)

    async def _stop_socket_mode_handler(self) -> None:
        """Shut down the Socket Mode handler and its task.

        Closes the handler, cancels the background task and waits for it to
        finish so a stale connection cannot keep dispatching events.
        """
        handler = self._handler
        task = self._socket_mode_task
        self._handler = None
        self._socket_mode_task = None

        if handler is not None:
            try:
                await handler.close_async()
            except Exception as e:  # pragma: no cover - defensive logging
                logger.warning(
                    "[Slack] Error while closing Socket Mode handler: %s",
                    e,
                    exc_info=True,
                )

        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # pragma: no cover - defensive logging
                logger.debug("[Slack] Socket Mode task failed while stopping", exc_info=True)

    async def _socket_transport_connected(self) -> Optional[bool]:
        """Best-effort probe of the current Socket Mode transport state.

        Returns:
            True/False when the transport state can be determined, ``None``
            when the handler, its client or the state probe is unavailable.
        """
        client = getattr(self._handler, "client", None)
        if client is None:
            return None

        state = getattr(client, "is_connected", None)
        if state is None:
            return None

        try:
            value = state() if callable(state) else state
            if asyncio.iscoroutine(value):
                value = await value
            return bool(value)
        except Exception:  # pragma: no cover - optional client API
            logger.debug("[Slack] Could not inspect Socket Mode transport state", exc_info=True)
            return None

    async def _restart_socket_mode(self, reason: str) -> None:
        """Reconnect Socket Mode without rebuilding the adapter's other state.

        Args:
            reason: A short human-readable cause that gets logged with the
                reconnect.
        """
        if not self._running:
            return

        async with self._socket_reconnect_lock:
            if not self._running or not self._app or not self._app_token:
                return

            # A queued duplicate restart may acquire the lock after an earlier
            # caller already replaced the transport; skip if the new task is
            # alive and healthy.
            current = self._socket_mode_task
            if current is not None and not current.done():
                if await self._socket_transport_connected() is not False:
                    return

            logger.warning("[Slack] Socket Mode unhealthy (%s); reconnecting", reason)
            await self._stop_socket_mode_handler()

            attempts = int(getattr(self, "_socket_reconnect_attempts", 0))
            if attempts > 0:
                delay = min(2.0 * (2 ** (attempts - 1)), 60.0)
                logger.info(
                    "[Slack] Socket Mode reconnect attempt %d in %.1fs",
                    attempts + 1,
                    delay,
                )
                await asyncio.sleep(delay)
                if not self._running:
                    return
            self._socket_reconnect_attempts = attempts + 1

            try:
                self._start_socket_mode_handler()
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.error("[Slack] Socket Mode reconnect failed: %s", exc, exc_info=True)

    async def _socket_watchdog_loop(self) -> None:
        """Watch Socket Mode and reconnect if its task or transport dies.

        The body is wrapped in a broad except so a transient bug in
        ``_restart_socket_mode`` or in the transport probe cannot permanently
        disable self-healing; the loop logs the error and keeps polling.
        """
        while self._running:
            try:
                await asyncio.sleep(self._socket_watchdog_interval_s)
                if not self._running:
                    break

                task = self._socket_mode_task
                if task is None:
                    await self._restart_socket_mode("socket task missing")
                    continue

                if task.done():
                    await self._restart_socket_mode("socket task stopped")
                    continue

                connected = await self._socket_transport_connected()
                if connected is True:
                    self._socket_reconnect_attempts = 0
                    self._socket_disconnect_streak = 0
                elif connected is False:
                    # The SDK reconnects internally; only force a restart after
                    # several consecutive failed probes so we do not fight its
                    # own reconnect loop.
                    self._socket_disconnect_streak = int(getattr(self, "_socket_disconnect_streak", 0)) + 1
                    if self._socket_disconnect_streak >= 3:
                        self._socket_disconnect_streak = 0
                        await self._restart_socket_mode("transport disconnected")
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - defensive logging
                logger.warning(
                    "[Slack] Socket Mode watchdog iteration failed; continuing",
                    exc_info=True,
                )

    def _on_socket_watchdog_done(self, task: asyncio.Task) -> None:
        """Done-callback that respawns a crashed Socket Mode watchdog.

        Args:
            task: The finished watchdog task; compared by identity against
                ``_socket_watchdog_task`` so a stale callback left over from a
                replaced watchdog is ignored.

        Note:
            Cancellation counts as an intentional shutdown and is not
            restarted. Every other exit -- including a clean return -- counts
            as a failure and re-arms via :meth:`_ensure_socket_watchdog`, so
            self-healing cannot silently stop.
        """
        if task is not self._socket_watchdog_task:
            return
        if task.cancelled() or not self._running:
            return
        try:
            exc = task.exception()
        except (asyncio.CancelledError, Exception):  # pragma: no cover
            exc = None
        if exc is not None:
            logger.warning(
                "[Slack] Socket Mode watchdog exited with error; restarting: %s",
                exc,
                exc_info=True,
            )
        else:
            logger.warning("[Slack] Socket Mode watchdog exited; restarting")
        self._socket_watchdog_task = None
        self._ensure_socket_watchdog()

    def _ensure_socket_watchdog(self) -> None:
        """Create the Socket Mode watchdog task when none is currently alive.

        Idempotent: a healthy watchdog keeps running and only a missing or
        finished task is replaced. The new task is wired to
        :meth:`_on_socket_watchdog_done` straight away so a failure restarts
        the loop.

        Note:
            Called from both :meth:`connect` and from the watchdog's own
            done-callback, which is why the liveness check has to be race-free
            by identity rather than by a boolean flag.
        """
        if self._socket_watchdog_task is None or self._socket_watchdog_task.done():
            task = self._spawn_task(self._socket_watchdog_loop(), name="slack-socket-watchdog")
            if task is None:
                return
            self._socket_watchdog_task = task
            task.add_done_callback(self._on_socket_watchdog_done)

    def _on_socket_mode_task_done(self, task: asyncio.Task) -> None:
        """Done-callback that reconnects when the Socket Mode task dies.

        Args:
            task: The finished ``AsyncSocketModeHandler.start_async`` task.

        Note:
            Stale tasks, cancelled tasks and tasks that finish after
            ``_running`` cleared are all ignored, so a deliberate shutdown never
            triggers a reconnect. A genuine failure schedules
            :meth:`_restart_socket_mode` on the running loop and then returns,
            because a done-callback is synchronous.
        """
        # Ignore stale tasks left behind by an intentional reconnect or shutdown.
        if task is not self._socket_mode_task:
            return
        if task.cancelled():
            return
        if not self._running:
            return

        exc = None
        try:
            exc = task.exception()
        except asyncio.CancelledError:
            return
        except Exception:  # pragma: no cover - defensive logging
            logger.debug("[Slack] Could not inspect Socket Mode task exception", exc_info=True)

        if exc is not None:
            logger.warning("[Slack] Socket Mode task exited with error: %s", exc, exc_info=True)
        else:
            logger.warning("[Slack] Socket Mode task exited unexpectedly")

        self._spawn_task(
            self._restart_socket_mode("socket task exited"),
            name="slack-socket-reconnect",
        )

    def _warn_if_missing_group_dm_scopes(self, auth_response, team_name: str) -> None:
        """Warn an existing install to reinstall when the group-DM scopes are missing.

        Group DMs reach the bot only if the app subscribes to ``message.mpim``
        and is granted ``mpim:history`` (see the ``encre slack`` manifest). A
        missing event delivers nothing at all -- there is no runtime API error
        to catch -- so the only chance to spot a misconfigured install is at
        connect time, by reading the ``x-oauth-scopes`` header that Slack's
        ``auth.test`` response carries. When the app clearly handles 1:1 DMs
        (``im:history`` present) but not ``mpim:history``, log exactly what to
        add and that a reinstall is required.

        Args:
            auth_response: The ``auth.test`` response carrying the
                ``x-oauth-scopes`` header.
            team_name: The workspace name, used to label the warning and to
                deduplicate nudges per workspace.
        """
        try:
            # Remember which workspaces were warned so the nudge fires once per
            # process per team rather than on every reconnect. The
            # getattr default keeps bare ``object.__new__`` test instances
            # (which skip __init__) from crashing.
            warned = getattr(self, "_group_dm_scope_warned", None)
            if warned is None:
                warned = set()
                self._group_dm_scope_warned = warned
            headers = getattr(auth_response, "headers", None) or {}
            raw = headers.get("x-oauth-scopes") or headers.get("X-OAuth-Scopes") or ""
            if not raw:
                return  # Header absent (e.g. some proxies); do not guess.
            granted = {s.strip() for s in raw.split(",") if s.strip()}
            team_key = team_name or ""
            if team_key in warned:
                return
            # Only nudge installs that genuinely support DMs: "im:history" present with
            # "mpim:history" missing means the manifest is out of date.
            if "im:history" in granted and "mpim:history" not in granted:
                warned.add(team_key)
                logger.warning(
                    "[Slack] Group DMs (multi-person DMs) will not work in "
                    "workspace %s: the app is missing the 'mpim:history' scope "
                    "and 'message.mpim' event. Add 'mpim:history' (and "
                    "'mpim:read') to bot scopes, add 'message.mpim' to event "
                    "subscriptions, then REINSTALL the app to the workspace. "
                    "Regenerating the app from `encre slack` produces a "
                    "manifest with these already included.",
                    team_key or "this workspace",
                )
        except Exception:  # pragma: no cover - diagnostics must never break connect
            pass

    def _warn_if_not_bot_token(self, auth_response, team_name: str) -> None:
        """Warn when the configured token authenticates as a human rather than a bot.

        ``auth.test`` reports the ``user_id`` of *whoever owns the token*. For
        a real Bot User OAuth token (``xoxb-...``) that identity is the app's
        bot user and the response carries a ``bot_id``. For a *user* token
        (``xoxp-...``, a personal OAuth token) it is the *installing
        human's* member ID and there is **no** ``bot_id``.

        In that case ``self._bot_user_id`` ends up holding a human's member ID,
        and every downstream "is this the bot?" test misfires: that person's
        ``<@MEMBERID>`` mentions wake the bot (``is_mentioned`` in
        ``_handle_slack_message``) and get stripped as though they were the
        bot's own mention -- so the agent is genuinely told it was @mentioned
        and replies to messages merely *addressed to that human*. No runtime
        API error surfaces the problem; the only detectable moment is here, at
        connect time, when ``auth.test`` carries no ``bot_id``.

        Warning-only: a user token can still send and receive, and a working
        but misconfigured install should not hard-fail on connect. Log exactly
        what is wrong and how to fix it, once per workspace per process.
        """
        try:
            warned = getattr(self, "_user_token_warned", None)
            if warned is None:
                warned = set()
                self._user_token_warned = warned
            team_key = team_name or ""
            if team_key in warned:
                return
            # ``auth.test`` carries ``bot_id`` only for bot tokens, so its
            # absence (with a user_id still resolved) marks a user-scoped token.
            bot_id = ""
            user_id = ""
            try:
                bot_id = auth_response.get("bot_id", "") or ""
                user_id = auth_response.get("user_id", "") or ""
            except Exception:
                # Some response shapes are attribute-only, so fall back to .data.
                data = getattr(auth_response, "data", None) or {}
                bot_id = data.get("bot_id", "") or ""
                user_id = data.get("user_id", "") or ""
            if not user_id:
                return  # Nothing resolved -- do not guess.
            if not bot_id:
                warned.add(team_key)
                logger.warning(
                    "[Slack] The configured Slack token for workspace %s "
                    "authenticated as a USER (member %s), not a bot —the "
                    "auth.test response has no 'bot_id'. This is almost "
                    "certainly a user token (xoxp-...) instead of a Bot User "
                    "OAuth Token (xoxb-...). The bot's identity is now bound "
                    "to that member's ID, so mentions OF THAT PERSON will be "
                    "misrouted as mentions of the bot (the bot replies to "
                    "messages merely addressed to them). Use the 'Bot User "
                    "OAuth Token' (xoxb-...) from your Slack app's 'OAuth & "
                    "Permissions' page in SLACK_BOT_TOKEN.",
                    team_key or "this workspace",
                    user_id,
                )
        except Exception:  # pragma: no cover - diagnostics must never break connect
            pass

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Open the Socket Mode connection to Slack.

        Resolves the bot and app tokens (from the configuration or from the
        ``SLACK_BOT_TOKEN`` / ``SLACK_APP_TOKEN`` environment variables), builds
        the slack-bolt ``AsyncApp`` and the Socket Mode handler, registers the
        inbound event and slash-command handlers, then starts the handler in
        the background.

        Args:
            is_reconnect: Hints that this is a reconnection attempt; the
                connect path itself is the same either way.

        Returns:
            True when the Socket Mode handler started successfully, False when
            the slack-bolt dependency is missing or a required token is absent.
        """
        raw_token = (self.config.token or "").strip()
        extra = getattr(self.config, "extra", None) or {}
        app_token = str(extra.get("app_token") or os.getenv("SLACK_APP_TOKEN") or "").strip()

        if not raw_token:
            logger.error("[Slack] SLACK_BOT_TOKEN not set")
            return False
        if not app_token:
            logger.error("[Slack] SLACK_APP_TOKEN not set")
            return False

        proxy_url = _resolve_slack_proxy_url()
        if proxy_url:
            logger.info(
                "[Slack] Using proxy for Slack transport: %s",
                safe_url_for_log(proxy_url),
            )

        # Support comma-separated bot tokens for multi-workspace installs
        bot_tokens = [t.strip() for t in raw_token.split(",") if t.strip()]

        # Tokens saved by the OAuth flow are picked up too
        from encre.pluginapi.system import get_data_dir

        tokens_file = get_data_dir("gateway", "connectors", "slack") / "slack_tokens.json"
        if tokens_file.exists():
            try:
                from encre.pluginapi.system import read_json

                saved = read_json(tokens_file, default={})
                for team_id, entry in saved.items():
                    tok = entry.get("token", "") if isinstance(entry, dict) else ""
                    if tok and tok not in bot_tokens:
                        bot_tokens.append(tok)
                        team_label = entry.get("team_name", team_id) if isinstance(entry, dict) else team_id
                        logger.info("[Slack] Loaded saved token for workspace %s", team_label)
            except Exception as e:
                logger.warning("[Slack] Failed to read %s: %s", tokens_file, e)

        try:
            self._running = False

            # Tear down any leftover reconnect state before ``_running`` goes back on.
            # The existing watchdog must be cancelled and awaited (not merely
            # checked with ``task.done()`` later), otherwise it can observe
            # ``_running=False``, exit on its own, and leave no monitor behind
            # by the time ``_ensure_socket_watchdog`` runs ahead of the new
            # task becoming visible.
            watchdog_task = self._socket_watchdog_task
            self._socket_watchdog_task = None
            if watchdog_task is not None and not watchdog_task.done():
                watchdog_task.cancel()
                try:
                    await watchdog_task
                except asyncio.CancelledError:
                    pass
                except Exception:  # pragma: no cover - defensive logging
                    logger.debug(
                        "[Slack] Prior watchdog task failed while stopping",
                        exc_info=True,
                    )

            # Close any previous handler before building a new one, so calling
            # connect() a second time (a gateway restart, or an in-process
            # reconnect attempt) cannot leave a zombie Socket Mode connection
            # alive. Two live connections would each receive every Slack event
            # and dispatch it twice, producing double responses -- the same bug
            # that hit DiscordAdapter (#18187).
            await self._stop_socket_mode_handler()
            self._app = None
            self._app_token = app_token
            self._proxy_url = proxy_url

            # Reset multi-workspace state before re-populating it, so a reconnect
            # that loses a workspace (or rotates the primary bot token) does
            # not carry stale ``_bot_user_id`` / ``_team_clients`` /
            # ``_team_bot_user_ids`` entries from the earlier session.
            self._bot_user_id = None
            self._team_clients = {}
            self._team_bot_user_ids = {}

            # The first token is the primary one -- it drives AsyncApp / Socket Mode
            primary_token = bot_tokens[0]
            self._app = AsyncApp(client=AsyncWebClient(token=primary_token, retry_handlers=slack_retry_handlers()))
            _apply_slack_proxy(self._app.client, proxy_url)

            # Register every bot token and map team_id -> client
            for token in bot_tokens:
                client = AsyncWebClient(token=token, retry_handlers=slack_retry_handlers())
                _apply_slack_proxy(client, proxy_url)
                auth_response = await client.auth_test()
                team_id = auth_response.get("team_id", "")
                bot_user_id = auth_response.get("user_id", "")
                bot_name = auth_response.get("user", "unknown")
                team_name = auth_response.get("team", "unknown")

                self._team_clients[team_id] = client
                self._team_bot_user_ids[team_id] = bot_user_id

                # The first token always wins as the primary bot user id; ``_bot_user_id``
                # was cleared above, so this picks up the current token's
                # identity even on reconnect.
                if self._bot_user_id is None:
                    self._bot_user_id = bot_user_id

                logger.info(
                    "[Slack] Authenticated as @%s in workspace %s (team: %s)",
                    bot_name,
                    team_name,
                    team_id,
                )

                self._warn_if_missing_group_dm_scopes(auth_response, team_name)
                self._warn_if_not_bot_token(auth_response, team_name)
                self._warn_if_inchannel_without_flat_reply(team_name)

            self._register_event_handlers(self._app)
            self._register_command_handlers(self._app)
            self._register_action_handlers(self._app)

            # Bring up the handler and the watchdog as one unit. ``_running`` only
            # flips to True once the handler is alive, so the watchdog loop
            # sees the live task immediately; if anything here fails we tear
            # down whatever was started, leave ``_running=False``, and let the
            # ``finally`` block release the platform lock cleanly.
            self._socket_reconnect_attempts = 0
            self._socket_disconnect_streak = 0
            try:
                self._start_socket_mode_handler()
                self._running = True
                self._ensure_socket_watchdog()
            except Exception:
                self._running = False
                try:
                    await self._stop_socket_mode_handler()
                except Exception:  # pragma: no cover - defensive logging
                    logger.debug("[Slack] Cleanup after failed start raised", exc_info=True)
                raise

            self._mark_connected()
            logger.info(
                "[Slack] Socket Mode connected (%d workspace(s))",
                len(self._team_clients),
            )
            return True

        except Exception as e:  # pragma: no cover - defensive logging
            self._mark_disconnected()
            logger.error("[Slack] Connection failed: %s", e, exc_info=True)
            return False

    async def create_handoff_thread(
        self,
        parent_chat_id: str,
        name: str,
    ) -> Optional[str]:
        """Create a Slack thread anchor for a session handoff.

        Slack threads attach to a parent message (``thread_ts``); there is no
        channel-level thread object. So a seed message is posted into the home
        channel and its ``ts`` returned -- the watcher uses that as the
        ``thread_id`` for everything it sends afterwards.

        Returns:
            The seed message's ts as a string, or ``None`` on failure.
        """
        if not self._app:
            return None
        try:
            client = self._get_client(parent_chat_id)
            if client is None:
                return None
            seed_text = f":thread: Encre handoff —*{(name or 'session').strip()[:80]}*"
            result = await client.chat_postMessage(
                channel=parent_chat_id,
                text=seed_text,
            )
            ts = result.get("ts") if isinstance(result, dict) else getattr(result, "get", lambda _k, _d=None: None)("ts")
            if ts:
                return str(ts)
        except Exception as exc:
            logger.warning(
                "[%s] Handoff thread: seed-post failed for channel %s: %s",
                self.name,
                parent_chat_id,
                exc,
            )
        return None

    async def disconnect(self) -> None:
        """Drop the Socket Mode connection and release every Slack resource."""
        self._running = False

        watchdog_task = self._socket_watchdog_task
        self._socket_watchdog_task = None
        if watchdog_task is not None and not watchdog_task.done():
            watchdog_task.cancel()
            try:
                await watchdog_task
            except asyncio.CancelledError:
                pass
            except Exception:  # pragma: no cover - defensive logging
                # The watchdog may have lost the cancellation race and exited with an
                # unrelated exception instead. Log it and carry on so handler
                # cleanup and lock release still happen.
                logger.debug("[Slack] Watchdog task raised during disconnect", exc_info=True)

        await self._stop_socket_mode_handler()
        await self._cancel_background_tasks()
        self._app = None
        self._app_token = None
        self._proxy_url = None
        self._mark_disconnected()

        logger.info("[Slack] Disconnected")

    @staticmethod
    def _metadata_team_id(metadata: Optional[Dict[str, Any]]) -> str:
        """Return the Slack workspace id from generic or Slack-specific metadata."""
        if not metadata:
            return ""
        return str(metadata.get("team_id") or metadata.get("team") or metadata.get("slack_team_id") or "")

    def _get_client(self, chat_id: str, team_id: Optional[str] = None) -> Any:
        """Return the workspace-specific WebClient that owns a channel."""
        if team_id and team_id in self._team_clients:
            return self._team_clients[team_id]
        team_id = self._channel_team.get(chat_id)
        if team_id and team_id in self._team_clients:
            return self._team_clients[team_id]
        return self._app.client  # primary client as the fallback
