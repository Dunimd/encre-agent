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
Durable missed-message recovery and response ledger for Discord.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import discord
import json
import os
import re
import time
from contextlib import suppress
from encre.pluginapi.gateway import MessageEvent, ProcessingOutcome, SendResult
from pathlib import Path as _Path
from typing import Any, Optional
from ._common import _is_obfuscated_channel, logger


class DiscordBackfillMixin:
    """Missed-message recovery sweeps and durable response-ledger helpers."""

    def _missed_message_backfill_enabled(self) -> bool:
        """Whether to reconcile Discord messages missed while the gateway was down.

        Read from the ``missed_message_backfill`` profile setting, falling back
        to the ``DISCORD_MISSED_MESSAGE_BACKFILL`` environment variable and then
        to a default of True.

        Returns:
            bool: True when missed-message recovery is enabled.
        """
        configured = self.config.extra.get("missed_message_backfill")
        if isinstance(configured, dict) and "enabled" in configured:
            value = configured["enabled"]
            if isinstance(value, str):
                return value.strip().lower() in ("true", "1", "yes", "on")
            return bool(value)
        raw = os.getenv("DISCORD_MISSED_MESSAGE_BACKFILL", "false")
        return str(raw).strip().lower() in ("true", "1", "yes", "on")

    def _missed_message_backfill_channels(self) -> set[str]:
        """Channels to scan for missed messages after Discord reconnects.

        Defaults to the union of allowed and free-response channels so both
        mention-gated requests and mention-free work can be recovered.
        Operators can set ``channels: "*"`` to scan every reachable text
        channel, but the safe default is scoped.
        """
        configured = self.config.extra.get("missed_message_backfill")
        if isinstance(configured, dict) and "channels" in configured:
            raw = configured.get("channels")
            if isinstance(raw, list):
                return {str(item).strip() for item in raw if str(item).strip()}
            raw = str(raw or "")
            if raw.strip():
                return {item.strip() for item in raw.split(",") if item.strip()}
        raw = os.getenv("DISCORD_MISSED_MESSAGE_BACKFILL_CHANNELS", "")
        if not raw.strip():
            allowed = {item.strip() for item in os.getenv("DISCORD_ALLOWED_CHANNELS", "").split(",") if item.strip()}
            return allowed | self._discord_free_response_channels()
        return {item.strip() for item in raw.split(",") if item.strip()}

    def _missed_message_backfill_window_seconds(self) -> float:
        """Return the lookback window for the missed-message recovery sweep.

        ``config.yaml`` under ``discord.missed_message_backfill.window_seconds``
        wins over the ``DISCORD_MISSED_MESSAGE_BACKFILL_WINDOW_SECONDS``
        environment variable.  The 60-second floor keeps a typo from shrinking
        the window to the point where nothing is ever recovered, which would be
        indistinguishable from the feature being broken.

        Returns:
            float: Seconds of history to scan, at least 60.
        """
        configured = self.config.extra.get("missed_message_backfill")
        raw = (
            configured.get("window_seconds", 21600)
            if isinstance(configured, dict)
            else os.getenv("DISCORD_MISSED_MESSAGE_BACKFILL_WINDOW_SECONDS", "21600")
        )
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = 21600.0
        return max(60.0, value)

    def _missed_message_backfill_limit(self) -> int:
        """Return the maximum number of messages a single sweep may read.

        Bounded to ``[1, 500]``.  The upper bound caps the REST request volume
        of one recovery pass; Discord paginates history at 100 per request, so
        500 already implies five paginated fetches per channel.

        Returns:
            int: Message read cap for the sweep.
        """
        configured = self.config.extra.get("missed_message_backfill")
        raw = configured.get("limit", 100) if isinstance(configured, dict) else os.getenv("DISCORD_MISSED_MESSAGE_BACKFILL_LIMIT", "100")
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = 100
        return max(1, min(value, 500))

    def _missed_message_backfill_max_dispatches(self) -> int:
        """Return the maximum number of recovered messages to hand to the agent.

        Read cap and dispatch cap are deliberately separate: scanning many
        messages is cheap, while dispatching each one starts a full agent turn
        with its own cost.  Clamped to ``[1, 100]`` so a stray value cannot
        either disable recovery or trigger a burst of agent runs on restart.

        Returns:
            int: Upper bound on agent turns started by one sweep.
        """
        configured = self.config.extra.get("missed_message_backfill")
        raw = (
            configured.get("max_dispatches", 10)
            if isinstance(configured, dict)
            else os.getenv("DISCORD_MISSED_MESSAGE_BACKFILL_MAX_DISPATCHES", "10")
        )
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = 10
        return max(1, min(value, 100))

    def _ensure_missed_message_backfill_task(self) -> Optional[asyncio.Task]:
        """Return the active recovery task, or start one when none is running.

        A completed or cancelled task is replaced by a fresh sweep. When the
        gateway is mid startup-restore, the new task is registered with the
        runner's restore set so shutdown waits for it.

        Returns:
            Optional[asyncio.Task]: The running missed-message recovery task.
        """
        task = self._missed_message_backfill_task
        if task is not None and not task.done():
            return task
        task = self._spawn_task(self._run_missed_message_backfill(), name="discord-missed-backfill")
        self._missed_message_backfill_task = task
        if task is None:
            logger.error("[%s] No running event loop to start missed-message backfill", self.name)
            return None
        runner = getattr(self, "gateway_runner", None)
        if runner is not None and getattr(runner, "_startup_restore_in_progress", False):
            tasks = getattr(runner, "_startup_restore_tasks", None)
            if tasks is None:
                tasks = []
                runner._startup_restore_tasks = tasks
            tasks.append(task)
        return task

    async def _run_missed_message_backfill(self) -> None:
        """Find and enqueue recent Discord messages missed while the bot was down.

        Discord gateway events are not replayed for messages sent while the bot
        is offline. Normal startup resume only handles sessions already marked
        resume_pending; this pass scans recent channel/thread history, records
        what it saw durably, and reuses the normal message handler for messages
        that lack a substantive non-outage Encre response. Emoji-only acks are
        deliberately not sufficient completion evidence.
        """
        if not self._client:
            return
        channels = self._missed_message_backfill_channels()
        ledger_ok = await self._with_discord_recovery_db_async(
            lambda conn: conn.execute("SELECT 1").fetchone() is not None,
            False,
        )
        if not ledger_ok:
            logger.error(
                "[%s] Missed-message recovery aborted: durable ledger unavailable",
                self.name,
            )
            return
        scan_id = await asyncio.to_thread(
            self._record_recovery_scan_start,
            channels,
        )
        if not channels:
            logger.info("[%s] Missed-message backfill enabled but no channels configured", self.name)
            await asyncio.to_thread(
                self._record_recovery_scan_complete,
                scan_id,
                status="skipped",
                scanned=0,
                missed=0,
                dispatched=0,
            )
            return

        max_dispatches = self._missed_message_backfill_max_dispatches()
        dispatched = 0
        scanned = 0
        missed = 0
        try:
            async for message in self._iter_missed_message_backfill_candidates(channels):
                scanned += 1
                message_id = str(getattr(message, "id", ""))
                await asyncio.to_thread(self._record_discord_message_seen, message, status="discovered")
                # A live gateway event may race this REST scan. Check without
                # claiming the ID; the shared ingress helper owns the dedup
                # write immediately before normal auth/filter dispatch.
                if self._dedup.contains(message_id):
                    continue
                if not await self._should_backfill_discord_message(message):
                    continue
                missed += 1
                logger.info(
                    "[%s] Backfilling missed Discord message %s in channel %s",
                    self.name,
                    getattr(message, "id", "unknown"),
                    getattr(getattr(message, "channel", None), "id", "unknown"),
                )
                await asyncio.to_thread(self._record_recovery_attempt, message, status="queued")
                try:
                    admitted = await self._dispatch_recovered_message(message)
                    if admitted:
                        dispatched += 1
                except asyncio.CancelledError:
                    self._dedup.discard(message_id)
                    await asyncio.to_thread(self._record_recovery_attempt, message, status="cancelled")
                    raise
                except Exception as exc:
                    self._dedup.discard(message_id)
                    await asyncio.to_thread(self._record_recovery_attempt, message, status="failed", error=str(exc))
                    raise
                if dispatched >= max_dispatches:
                    break
            await asyncio.to_thread(
                self._record_recovery_scan_complete,
                scan_id,
                status="success",
                scanned=scanned,
                missed=missed,
                dispatched=dispatched,
            )
            logger.info(
                "[%s] Missed-message backfill complete: scanned=%d missed=%d dispatched=%d",
                self.name,
                scanned,
                missed,
                dispatched,
            )
        except asyncio.CancelledError:
            await asyncio.to_thread(
                self._record_recovery_scan_complete,
                scan_id,
                status="cancelled",
                scanned=scanned,
                missed=missed,
                dispatched=dispatched,
            )
            raise
        except Exception as exc:  # pragma: no cover - defensive logging
            await asyncio.to_thread(
                self._record_recovery_scan_complete,
                scan_id,
                status="failed",
                scanned=scanned,
                missed=missed,
                dispatched=dispatched,
                error=str(exc),
            )
            logger.warning("[%s] Missed-message backfill failed: %s", self.name, exc, exc_info=True)

    async def _dispatch_recovered_message(self, message: Any) -> bool:
        """Run one recovered message through the live Discord ingress gates.

        Reapplies the same mention / free-channel and admission policy as a
        live event, but claims the dedup id only after the gates pass so a
        rejected message can be retried by a later sweep.

        Args:
            message: A discord.py message recovered from channel history.

        Returns:
            bool: True when the message reached the runner.
        """
        if not isinstance(message.channel, discord.DMChannel):
            parent_id = self._get_parent_channel_id(message.channel)
            channel_keys = self._discord_channel_keys(message, parent_id)
            free_channels = self._discord_free_response_channels()
            in_bot_thread = (
                isinstance(message.channel, discord.Thread)
                and str(message.channel.id) in self._threads
                and not self._discord_thread_require_mention()
            )
            if (
                self._discord_require_mention()
                and "*" not in free_channels
                and not (channel_keys & free_channels)
                and not in_bot_thread
                and not self._self_is_explicitly_mentioned(message)
            ):
                return False
        admitted, role_authorized = self._discord_message_admission(
            message,
            claim=False,
        )
        if not admitted:
            return False
        return await self._handle_message(
            message,
            role_authorized=role_authorized,
            recovered=True,
        )

    async def _iter_missed_message_backfill_candidates(self, channel_ids: set[str]):
        """Yield recent messages from the configured recovery channels.

        Channels are resolved from the local cache first and then fetched
        lazily, so a channel id the bot cannot see costs one failed lookup and
        nothing more.  When ``"*"`` is present every text channel of every
        joined guild is considered, which is the operator's explicit
        opt-in to a broad scan.

        Candidates are drawn round-robin from all channels up to the shared
        read limit rather than draining one channel first, so a single busy
        channel cannot starve the rest of the sweep.

        Args:
            channel_ids: Channel ids to scan, or ``{"*"}`` for every reachable
                text channel.

        Yields:
            Any: Discord message objects, newest first within each channel.
        """
        if not self._client:
            return
        after = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=self._missed_message_backfill_window_seconds())
        limit = self._missed_message_backfill_limit()
        seen: set[str] = set()

        candidate_channels = []
        if "*" in channel_ids:
            for guild in getattr(self._client, "guilds", []) or []:
                for channel in getattr(guild, "text_channels", []) or []:
                    if not _is_obfuscated_channel(channel):
                        candidate_channels.append(channel)
        else:
            for channel_id in sorted(channel_ids):
                channel = None
                try:
                    channel = self._client.get_channel(int(channel_id))
                except Exception:
                    channel = None
                if channel is None:
                    try:
                        channel = await self._client.fetch_channel(int(channel_id))
                    except Exception as exc:
                        logger.debug("[%s] Cannot fetch backfill channel %s: %s", self.name, channel_id, exc)
                        continue
                if _is_obfuscated_channel(channel):
                    logger.debug("[%s] Skipping obfuscated backfill channel %s", self.name, channel_id)
                    continue
                candidate_channels.append(channel)

        iterators = [
            self._iter_channel_and_thread_messages(
                channel,
                limit=limit,
                after=after,
                seen_channels=seen,
            ).__aiter__()
            for channel in candidate_channels
        ]
        yielded = 0
        while iterators and yielded < limit:
            next_round = []
            for iterator in iterators:
                try:
                    item = await iterator.__anext__()
                except StopAsyncIteration:
                    continue
                yield item
                yielded += 1
                next_round.append(iterator)
                if yielded >= limit:
                    return
            iterators = next_round

    async def _iter_channel_and_thread_messages(self, channel: Any, *, limit: int, after: Any, seen_channels: set[str]):
        """Yield history from a channel plus active/recent archived child threads.

        Reads the channel's history window newest-first (so a bounded limit
        cannot starve newer messages), yields it in chronological order, then
        recurses into each child thread's own history window. Already-seen
        channels are skipped so shared thread objects are not double-walked.

        Args:
            channel: Discord channel or thread to read.
            limit: Maximum messages to yield across this subtree.
            after: Earliest timestamp/snowflake boundary for the window.
            seen_channels: Set of channel ids already walked this sweep.

        Yields:
            Any: Discord message objects, oldest first within each channel.
        """
        channel_key = str(getattr(channel, "id", ""))
        if not channel_key or channel_key in seen_channels or _is_obfuscated_channel(channel):
            return
        seen_channels.add(channel_key)

        cursor = await asyncio.to_thread(self._discord_recovery_cursor, channel_key)
        if cursor:
            with suppress(ValueError, TypeError):
                after = discord.Object(id=int(cursor))
        history = getattr(channel, "history", None)
        if callable(history):
            try:
                # Fetch the latest N messages in the window, then restore
                # chronological dispatch order. With oldest_first=True the API
                # returns the earliest N and can permanently starve newer work.
                history_iter = history(
                    limit=limit,
                    after=after,
                    oldest_first=False,
                )
                messages = []
                async for message in history_iter:  # type: ignore[attr-defined]
                    messages.append(message)
                for message in reversed(messages):
                    yield message
            except Exception as exc:
                logger.debug("[%s] Cannot read history for %s: %s", self.name, channel_key, exc)

        child_threads = list(getattr(channel, "threads", []) or [])
        archived_threads = getattr(channel, "archived_threads", None)
        if callable(archived_threads):
            try:
                async for thread in archived_threads(limit=limit):
                    child_threads.append(thread)
            except Exception as exc:
                logger.debug("[%s] Cannot list archived threads for %s: %s", self.name, channel_key, exc)

        for thread in child_threads:
            thread_key = str(getattr(thread, "id", ""))
            if not thread_key or thread_key in seen_channels:
                continue
            async for message in self._iter_channel_and_thread_messages(thread, limit=limit, after=after, seen_channels=seen_channels):
                yield message

    def _discord_recovery_cursor(self, channel_id: str) -> Optional[str]:
        """Return the last committed recovery cursor for a channel.

        A cursor lets a resumed sweep start after the message it previously
        processed instead of re-reading the whole window and re-evaluating
        messages that are already recorded as responded.

        Args:
            channel_id: Channel whose cursor is requested.

        Returns:
            Optional[str]: Last processed message id, or ``None`` when the
            channel has never been scanned or the ledger is unavailable.
        """
        if not channel_id:
            return None

        def _op(conn):
            """Read the stored cursor for one channel from the ledger.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                Optional[str]: Last message id, or ``None`` when the channel
                has no cursor row.
            """
            row = conn.execute(
                "SELECT last_message_id FROM discord_recovery_cursors WHERE channel_id=?",
                (channel_id,),
            ).fetchone()
            return str(row[0]) if row else None

        return self._with_discord_recovery_db(_op)

    def _advance_discord_recovery_cursor(self, channel_id: str, message_id: str) -> None:
        """Persist that *message_id* has been handled for *channel_id*.

        Uses an upsert keyed on the channel id, so re-scanning a channel only
        ever moves the cursor forward and never accumulates rows.

        Args:
            channel_id: Channel the cursor belongs to.
            message_id: Message id that has now been fully processed.

        Returns:
            None.
        """
        if not channel_id or not message_id:
            return
        now = self._utc_now_iso()

        def _op(conn):
            """Upsert the channel cursor to the message just processed.

            The ``ON CONFLICT`` clause keeps one row per channel and makes the
            write idempotent, which matters because a resume can revisit the
            same message.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                """
                INSERT INTO discord_recovery_cursors (channel_id, last_message_id, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    last_message_id=excluded.last_message_id,
                    updated_at=excluded.updated_at
                """,
                (channel_id, message_id, now),
            )

        self._with_discord_recovery_db(_op)

    async def _should_backfill_discord_message(self, message: Any) -> bool:
        """Return True when a recent Discord message still needs Encre work.

        A message is already handled when it is bot-authored, durably recorded
        as complete, has an active in-flight claim, or has a substantive
        non-outage bot reply. Emoji-only acks are not enough.

        Args:
            message: Discord message being considered for backfill.

        Returns:
            bool: True when the message still needs an agent turn.
        """
        if not self._client or not getattr(self._client, "user", None):
            return False
        if getattr(getattr(message, "author", None), "id", None) == getattr(self._client.user, "id", None):
            return False
        message_id = str(getattr(message, "id", ""))
        if await asyncio.to_thread(self._discord_message_is_persistently_complete, message_id):
            return False
        if await asyncio.to_thread(self._discord_message_has_active_claim, message_id):
            return False
        # A success reaction alone is only an acknowledgement.  It is not
        # enough evidence that the substantive response/action completed.
        if await self._message_has_non_down_bot_response(message):
            return False
        return True

    def _is_down_notice_content(self, content: str) -> bool:
        """Recognize only explicit Encre/gateway outage notices.

        Matches a narrow subject/state/condition phrase such as "Encre is
        offline" or "the gateway was down", so a bot post that merely mentions
        one of these words is not mistaken for an outage apology.

        Args:
            content: Text to inspect.

        Returns:
            bool: True when the text is an explicit outage notice.
        """
        text = (content or "").lower()
        subject = r"(?:encre|the agent|agent|the gateway|gateway|bmo)"
        state = r"(?:is|was|appears to be|is currently|was currently)"
        condition = r"(?:down|offline|unavailable|not running)"
        return re.search(rf"\b{subject}\s+{state}\s+{condition}\b", text) is not None

    async def _message_has_non_down_bot_response(self, message: Any) -> bool:
        """Detect an already-addressed message without trusting down notices.

        Scans recent history (and the message's thread) for a bot reply whose
        ``reference.message_id`` matches this message's id. Only an explicit
        reply reference proves which input a response completed; a later bot
        post can otherwise mask several unanswered requests. Outage-notice text
        is skipped because it is an apology, not an answer.

        Args:
            message: Discord message being checked for completion.

        Returns:
            bool: True when a matching, non-outage bot reply exists.
        """
        bot_user = getattr(self._client, "user", None) if self._client else None
        bot_id = getattr(bot_user, "id", None)
        if bot_id is None:
            return False

        async def _scan_history(channel: Any) -> bool:
            """Look for a bot reply that explicitly references the trigger.

            Only a reply whose ``reference.message_id`` matches the trigger's
            id counts as completion evidence.  A bot message that merely
            appears later in the channel is not sufficient, because in a
            shared channel or thread it can mask several unanswered requests.

            Down-notice text ("Encre is offline") is skipped, since that is an
            outage apology rather than an answer.

            Args:
                channel: Channel or thread to scan.

            Returns:
                bool: True when a matching, non-outage bot reply exists.
            """
            history = getattr(channel, "history", None)
            if not callable(history):
                return False
            try:
                async for candidate in history(limit=25, after=getattr(message, "created_at", None), oldest_first=True):
                    author = getattr(candidate, "author", None)
                    if getattr(author, "id", None) != bot_id:
                        continue
                    if self._is_down_notice_content(getattr(candidate, "content", "")):
                        continue
                    reference = getattr(candidate, "reference", None)
                    ref_id = str(getattr(reference, "message_id", "") or "")
                    if ref_id == str(getattr(message, "id", "")):
                        return True
            except Exception:
                return False
            return False

        message_channel = getattr(message, "channel", None)
        # Only an explicit reply reference proves which input a bot response
        # completed. An arbitrary later bot post can otherwise mask multiple
        # unanswered requests in the same parent channel or thread.
        if await _scan_history(message_channel):
            return True

        thread = getattr(message, "thread", None)
        if thread is not None and await _scan_history(thread):
            return True
        return False

    def _discord_recovery_db_path(self) -> _Path:
        """Return the path of the backing recovery ledger database.

        Delegates to
        :meth:`ea_connector_discord.recovery.DiscordRecoveryStore.path`
        so the adapter never duplicates the directory convention.

        Returns:
            _Path: Absolute path of the SQLite ledger.
        """
        return self._discord_recovery_store.path()

    def _with_discord_recovery_db(self, fn, default=None):
        """Run *fn* against the recovery ledger synchronously.

        Thin pass-through kept separate from the async variant so call sites
        make it explicit whether they are on the event loop or off it.

        Args:
            fn: Operation receiving the live SQLite connection.
            default: Fallback value when the ledger is unavailable.

        Returns:
            Any: Result of *fn*, or *default*.
        """
        return self._discord_recovery_store.call(fn, default)

    async def _with_discord_recovery_db_async(self, fn, default=None):
        """Run *fn* against the recovery ledger off the event loop.

        The SQLite driver blocks, and Discord's WebSocket reader shares this
        loop, so every call is dispatched through ``asyncio.to_thread``.  All
        adapter code that touches the ledger goes through this wrapper.

        Args:
            fn: Operation receiving the live SQLite connection.
            default: Fallback value when the ledger is unavailable.

        Returns:
            Any: Result of *fn*, or *default*.
        """
        return await asyncio.to_thread(
            self._discord_recovery_store.call,
            fn,
            default,
        )

    @staticmethod
    def _utc_now_iso() -> str:
        """Return the current UTC time as an ISO-8601 string.

        Stored as text rather than epoch seconds so the ledger stays readable
        when inspected directly, and so the lexicographic ordering matches
        chronological ordering used by the retention and staleness queries.

        Returns:
            str: UTC timestamp in ISO-8601 form.
        """
        import datetime as _dt

        return _dt.datetime.now(_dt.timezone.utc).isoformat()

    def _message_channel_ids(self, message: Any) -> tuple[str, Optional[str], Optional[str]]:
        """Split a message's location into channel, thread and parent ids.

        The tuple distinguishes the id a thread message is posted in (the
        thread) from the id of the text channel it belongs to, which the
        recovery cursor is keyed on.  Plain channel messages report ``None``
        for both the thread and parent slots.

        Args:
            message: Discord message object.

        Returns:
            tuple: ``(channel_id, thread_id, parent_id)`` as strings.
        """
        channel = getattr(message, "channel", None)
        channel_id = str(getattr(channel, "id", "") or "")
        parent_id = str(getattr(channel, "parent_id", "") or "") or None
        thread_id = channel_id if parent_id else None
        return channel_id, thread_id, parent_id

    def _record_discord_message_seen(self, message: Any, *, status: str) -> None:
        """Insert or refresh the ledger row for one observed message.

        Every scan, queue, and processing transition funnels through here, so
        the row is always present before a more specific status update is
        written against it.  An existing ``responded`` row is never downgraded
        back to the caller's status, which protects a completed delivery from
        being re-dispatched by a later sweep.

        Args:
            message: Discord message that was observed.
            status: New handling status to record.

        Returns:
            None.
        """
        if not self._missed_message_backfill_enabled():
            return
        message_id = str(getattr(message, "id", "") or "")
        if not message_id:
            return
        channel_id, thread_id, parent_id = self._message_channel_ids(message)
        author_id = str(getattr(getattr(message, "author", None), "id", "") or "")
        created_at = getattr(message, "created_at", None)
        created_text = created_at.isoformat() if hasattr(created_at, "isoformat") else None
        now = self._utc_now_iso()

        def _op(conn):
            """Upsert the message row, preserving an existing responded state.

            ``created_at`` is only ever filled on first insert via
            ``COALESCE``, so a later scan does not overwrite the original
            timestamp.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            existing = conn.execute("SELECT status FROM discord_messages WHERE message_id=?", (message_id,)).fetchone()
            final_status = existing[0] if existing and existing[0] == "responded" else status
            conn.execute(
                """
                INSERT INTO discord_messages (message_id, channel_id, thread_id, parent_channel_id, author_id, created_at, status, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    channel_id=excluded.channel_id,
                    thread_id=excluded.thread_id,
                    parent_channel_id=excluded.parent_channel_id,
                    author_id=excluded.author_id,
                    created_at=COALESCE(discord_messages.created_at, excluded.created_at),
                    status=?,
                    updated_at=excluded.updated_at
                """,
                (message_id, channel_id, thread_id, parent_id, author_id, created_text, final_status, now, final_status),
            )

        self._with_discord_recovery_db(_op)

    def _record_recovery_attempt(self, message: Any, *, status: str, error: Optional[str] = None) -> None:
        """Record one dispatch attempt and its outcome for a recovered message.

        Increments the attempt counter and stamps the last attempt time and
        error, so an operator can see whether a message was retried and why it
        failed.  The row must already exist, which is why this always follows
        :meth:`_record_discord_message_seen`.

        Args:
            message: Discord message the attempt belongs to.
            status: Outcome of the attempt, such as ``queued``, ``failed`` or
                ``cancelled``.
            error: Failure text when the attempt raised.

        Returns:
            None.
        """
        if not self._missed_message_backfill_enabled():
            return
        self._record_discord_message_seen(message, status=status)
        message_id = str(getattr(message, "id", "") or "")
        if not message_id:
            return
        now = self._utc_now_iso()

        def _op(conn):
            """Bump the attempt counter and record the attempt outcome.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                """
                UPDATE discord_messages
                   SET status=?, attempts=attempts+1, last_attempt_at=?, last_error=?, updated_at=?
                  WHERE message_id=?
                """,
                (status, now, error, now, message_id),
            )

        self._with_discord_recovery_db(_op)

    def _record_discord_processing_start(self, event: MessageEvent, *, emoji_ack: bool) -> None:
        """Mark an in-flight message as processing in the ledger.

        Records whether a reaction acknowledgement was posted, which matters
        later: a row with an emoji ack but no reply is not treated as complete,
        because an acknowledgement alone proves nothing about the answer.

        Args:
            event: Message event being processed.
            emoji_ack: Whether the in-progress reaction was added.

        Returns:
            None.
        """
        if not self._missed_message_backfill_enabled():
            return
        message = event.raw_message
        self._record_discord_message_seen(message, status="processing")
        message_id = str(getattr(message, "id", "") or getattr(event, "message_id", "") or "")
        if not message_id:
            return
        now = self._utc_now_iso()

        def _op(conn):
            """Set the processing status and the emoji-ack flag.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                "UPDATE discord_messages SET status='processing', emoji_ack=?, updated_at=? WHERE message_id=?",
                (1 if emoji_ack else 0, now, message_id),
            )

        self._with_discord_recovery_db(_op)

    def _record_discord_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Record the terminal outcome of a live processing run.

        The ``responded`` status written by :meth:`_record_discord_response`
        is never overwritten by an outcome status, because a delivered reply is
        stronger evidence of completion than the outcome of the surrounding
        agent turn.

        Args:
            event: Message event whose processing finished.
            outcome: Terminal outcome of the agent run.

        Returns:
            None.
        """
        if not self._missed_message_backfill_enabled():
            return
        message_id = str(getattr(getattr(event, "raw_message", None), "id", "") or getattr(event, "message_id", "") or "")
        if not message_id:
            return
        status = (
            "processed" if outcome == ProcessingOutcome.SUCCESS else ("cancelled" if outcome == ProcessingOutcome.CANCELLED else "failed")
        )
        now = self._utc_now_iso()

        def _op(conn):
            """Apply the outcome status unless the row is already responded.

            The ``CASE`` guard preserves an existing ``responded`` status, so
            completion evidence recorded by a later write is not erased.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                "UPDATE discord_messages SET status=CASE WHEN status='responded' THEN status ELSE ? END, updated_at=? WHERE message_id=?",
                (status, now, message_id),
            )

        self._with_discord_recovery_db(_op)

    def _record_discord_response(
        self,
        *,
        reply_to: Optional[str],
        result: SendResult,
        content: str,
        final: bool,
    ) -> None:
        """Record that a reply was posted for a specific inbound message.

        Only the final chunk of a split or streaming delivery marks the source
        message as ``responded``; intermediate chunks update the row without
        claiming completion, which is what stops a partially delivered reply
        from looking finished to the recovery sweep.  On completion the
        per-channel cursor is advanced past the trigger message so the next
        sweep starts after it.

        Args:
            reply_to: Inbound message id the reply answers, or ``None`` when
                the send is not tied to a specific request.
            result: Delivery result carrying the outbound message id.
            content: Text that was sent, retained for diagnostics.
            final: Whether this chunk closes the delivery.

        Returns:
            None.
        """
        if not self._missed_message_backfill_enabled() or not reply_to:
            return
        now = self._utc_now_iso()
        completed = bool(final and result.success)
        status = "responded" if completed else "failed"

        def _op(conn):
            """Upsert the completion record for the answered message.

            Every conditional column uses a ``CASE`` keyed on the ``completed``
            flag so a non-final chunk cannot flip a row back to ``responded``
            or clear the outage marker.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                """
                INSERT INTO discord_messages (message_id, status, replied, outage_response, response_message_id, updated_at)
                VALUES (?, ?, ?, 0, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    status=CASE WHEN ? THEN 'responded' ELSE discord_messages.status END,
                    replied=CASE WHEN ? THEN 1 ELSE discord_messages.replied END,
                    outage_response=CASE WHEN ? THEN 0 ELSE discord_messages.outage_response END,
                    response_message_id=COALESCE(?, response_message_id),
                    updated_at=?
                """,
                (
                    reply_to,
                    status,
                    1 if completed else 0,
                    result.message_id,
                    now,
                    1 if completed else 0,
                    1 if completed else 0,
                    1 if completed else 0,
                    result.message_id,
                    now,
                ),
            )

        self._with_discord_recovery_db(_op)
        if completed:

            def _channel_for_message(conn):
                """Resolve the cursor key for the answered message.

                Threaded messages advance the cursor of the thread they live
                in, falling back to the parent channel id when the row was
                recorded without a thread slot.

                Args:
                    conn: Live SQLite connection owned by the store.

                Returns:
                    Optional[str]: Channel id the cursor should advance, or
                    ``None`` when the message has no recorded location.
                """
                row = conn.execute(
                    "SELECT COALESCE(thread_id, channel_id) FROM discord_messages WHERE message_id=?",
                    (reply_to,),
                ).fetchone()
                return str(row[0]) if row and row[0] else None

            channel_id = self._with_discord_recovery_db(_channel_for_message)
            if channel_id:
                self._advance_discord_recovery_cursor(channel_id, reply_to)

    def _discord_message_is_persistently_complete(self, message_id: str) -> bool:
        """Decide whether a message has a durable completed-delivery record.

        Requires all three: a ``responded`` status, a reply actually posted,
        and no outage-response marker.  The outage marker matters because a
        "I'm back online" apology would otherwise be counted as an answer.

        Args:
            message_id: Discord message id to check.

        Returns:
            bool: True when the ledger proves the message was answered.
        """
        if not message_id:
            return False

        def _op(conn):
            """Read the three completion columns for one message.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                bool: True when status, reply and outage columns agree.
            """
            row = conn.execute("SELECT status, replied, outage_response FROM discord_messages WHERE message_id=?", (message_id,)).fetchone()
            if not row:
                return False
            status, replied, outage = row
            return status == "responded" and bool(replied) and not bool(outage)

        return bool(self._with_discord_recovery_db(_op, default=False))

    def _discord_message_has_active_claim(self, message_id: str) -> bool:
        """Detect a concurrent in-flight claim on a message.

        A row in ``queued`` or ``processing`` that was updated within the last
        ten minutes means another recovery pass or a live dispatch owns the
        message, so this sweep skips it.  Claims older than that are stale:
        the gateway likely died mid-processing, which is exactly the case
        recovery exists to fix.

        Args:
            message_id: Discord message id to check.

        Returns:
            bool: True when another worker holds a live claim.  Defaults to
            True when the ledger is unavailable, so an unreadable ledger never
            causes a duplicate agent run.
        """
        if not message_id:
            return False
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10)).isoformat()

        def _op(conn):
            """Test the claim status against the staleness cutoff.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                bool: True when the row is queued or processing and fresh.
            """
            row = conn.execute(
                "SELECT status, updated_at FROM discord_messages WHERE message_id=?",
                (message_id,),
            ).fetchone()
            return bool(row and row[0] in {"queued", "processing"} and row[1] >= cutoff)

        return bool(self._with_discord_recovery_db(_op, default=True))

    def _record_recovery_scan_start(self, channels: set[str]) -> str:
        """Open a scan audit row and return its id.

        The scan id combines a millisecond timestamp with the process id, so
        overlapping sweeps from different gateway processes cannot collide on
        the primary key and overwrite each other's audit trail.

        Args:
            channels: Channel ids the sweep is configured to cover.

        Returns:
            str: Opaque scan id to pass to
            :meth:`_record_recovery_scan_complete`.
        """
        scan_id = f"{int(time.time() * 1000)}-{os.getpid()}"
        now = self._utc_now_iso()

        def _op(conn):
            """Insert the running scan row with its configured parameters.

            The channels list is sorted before serialising so identical
            configurations produce identical rows, which keeps the audit table
            readable.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                "INSERT OR REPLACE INTO discord_recovery_scans (scan_id, started_at, status, channels, window_seconds, limit_count) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    scan_id,
                    now,
                    "running",
                    json.dumps(sorted(channels)),
                    self._missed_message_backfill_window_seconds(),
                    self._missed_message_backfill_limit(),
                ),
            )

        self._with_discord_recovery_db(_op)
        return scan_id

    def _record_recovery_scan_complete(
        self, scan_id: str, *, status: str, scanned: int, missed: int, dispatched: int, error: Optional[str] = None
    ) -> None:
        """Close a scan audit row with its final counters.

        Always called, including from the cancellation and failure paths, so a
        sweep that is interrupted still leaves a row showing how far it got
        rather than disappearing from the record.

        Args:
            scan_id: Id returned by :meth:`_record_recovery_scan_start`.
            status: Final state, such as ``success``, ``failed``, ``cancelled``
                or ``skipped``.
            scanned: Messages examined.
            missed: Messages that had no substantive prior response.
            dispatched: Messages handed to the agent.
            error: Failure text when the sweep raised.

        Returns:
            None.
        """
        now = self._utc_now_iso()

        def _op(conn):
            """Stamp the terminal counters onto the scan row.

            Args:
                conn: Live SQLite connection owned by the store.

            Returns:
                None.
            """
            conn.execute(
                "UPDATE discord_recovery_scans SET completed_at=?, status=?, scanned=?, missed=?, dispatched=?, error=? WHERE scan_id=?",
                (now, status, scanned, missed, dispatched, error, scan_id),
            )

        self._with_discord_recovery_db(_op)
