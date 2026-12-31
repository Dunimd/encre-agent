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
Matrix inbound access control and mention/thread gating.

"""

import os
from typing import Optional
from encre.pluginapi.system import get_logger


logger = get_logger(__name__)


class _MatrixGatingMixin:
    """Sender, room allowlist and mention/thread gating for inbound events."""

    @staticmethod
    def _parse_require_mention(config) -> bool:
        """Resolve the room require-mention flag from config or environment.

        A YAML boolean passes through unchanged; string values are accepted in
        their usual forms ("true", "false", "yes", "no", "on", "off", "1",
        "0"), and anything else falls back to plain truthiness. When
        ``config.extra`` carries no ``require_mention`` entry,
        ``MATRIX_REQUIRE_MENTION`` is read instead, defaulting to ``true``.

        Args:
            config: Platform configuration carrying an ``extra`` mapping.

        Returns:
            True when an @mention is required in rooms.
        """

        configured = config.extra.get("require_mention")

        if configured is not None:
            if isinstance(configured, bool):
                return configured

            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}

            return bool(configured)

        return os.getenv("MATRIX_REQUIRE_MENTION", "true").lower() not in {"false", "0", "no", "off"}

    @staticmethod
    def _parse_thread_require_mention(config) -> bool:
        """Resolve the thread require-mention flag from config or environment.

        Accepts the same string forms as :meth:`_parse_require_mention`, but is
        off by default: ``MATRIX_THREAD_REQUIRE_MENTION`` falls back to
        ``false``, so an @mention is only required inside a thread when the
        operator explicitly turns the setting on.

        Args:
            config: Platform configuration carrying an ``extra`` mapping.

        Returns:
            True when an @mention is required inside a thread.
        """

        configured = config.extra.get("thread_require_mention")

        if configured is not None:
            if isinstance(configured, bool):
                return configured

            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}

            # Any other scalar (int, float, ...) falls back to plain truthiness.

            return bool(configured)

        return os.getenv("MATRIX_THREAD_REQUIRE_MENTION", "false").lower() in {"true", "1", "yes", "on"}

    def _is_self_sender(self, sender: str) -> bool:
        """Return True when *sender* refers to the bot's own account.

        Comparison is case-insensitive after trimming whitespace because some
        homeservers normalise the localpart case differently at different API
        surfaces; a case-sensitive equality check has been observed letting the
        bot's own account slip through and feed an echo loop.

        When ``self._user_id`` is still empty (whoami has not resolved, or login
        failed) we cannot prove a sender is *not* us, so this returns True
        defensively: dropping our own events is always preferable to a reply
        loop.

        Args:
            sender: Sender user id of the inbound event.

        Returns:
            True when the sender is, or cannot be proved not to be, us.
        """

        own = (self._user_id or "").strip().lower()

        if not own:
            return True

        return sender.strip().lower() == own

    @staticmethod
    def _is_system_or_bridge_sender(sender: str) -> bool:
        """Return True when the sender is a system, bridge, or appservice identity.

        Appservice namespaces on Matrix conventionally prefix bot and puppet user
        IDs with an underscore (``@_telegram_12345:server``,
        ``@_discord_999:server``, ``@_slack_...:server``); server-notices bots and
        bridge controllers on many homeservers use the same convention.

        Such identities must never be offered a pairing code: an operator
        approving one would hand the bridge permanent authorization, and every
        message it then relays would loop back into the agent as an "authorized
        user message".

        Matches:

            ``@_something:server``   appservice namespace convention
            ``@:server``            malformed / empty localpart
            ``:server``             malformed, no leading ``@``

        Args:
            sender: Sender user id to classify.

        Returns:
            True when the identity is a system/bridge identity or is malformed.
        """

        s = (sender or "").strip()

        if not s:
            return True

        # Isolate the localpart: what sits between a leading '@' and the ':'

        if s.startswith("@"):
            s = s[1:]

        if ":" in s:
            localpart, _, _ = s.partition(":")

        else:
            localpart = s

        if not localpart:
            return True

        return localpart.startswith("_")

    def _matches_ignored_user_pattern(self, sender: str) -> bool:
        """Return True when *sender* matches a configured ignore pattern.

        Args:
            sender: Sender user id to test.

        Returns:
            True when any compiled ``MATRIX_IGNORE_USER_PATTERNS`` regex matches.
        """

        return any(pattern.search(sender or "") for pattern in self._ignored_user_patterns)

    def _is_allowed_matrix_room(self, room_id: str) -> bool:
        """Return True when the room allowlist permits *room_id*.

        An empty allowlist permits every room.

        Args:
            room_id: Room id to test.

        Returns:
            True when the allowlist is empty or lists the room.
        """

        return not self._allowed_room_ids or room_id in self._allowed_room_ids

    async def _is_allowed_matrix_room_event(self, room_id: str) -> bool:
        """Return True when a room event may proceed past the intake filters.

        The room allowlist constrains shared rooms only: DMs are exempt, so
        personal chats still work while operators use the allowlist for project
        rooms. A room that is neither allowlisted nor resolvable as a DM is
        rejected.

        Args:
            room_id: Room the event arrived in.

        Returns:
            True when the event may continue.
        """

        if self._is_allowed_matrix_room(room_id):
            return True

        try:
            return await self._is_dm_room(room_id)

        except Exception as exc:
            logger.debug(
                "Matrix: could not resolve room identity for allowlist check in %s: %s",
                room_id,
                exc,
            )

            return False

    async def _resolve_message_context(
        self,
        room_id: str,
        sender: str,
        event_id: str,
        body: str,
        source_content: dict,
        relates_to: dict,
    ) -> Optional[tuple]:
        """Apply shared mention/thread/DM gating for text and media handlers.

        Args:
            room_id: Room the message arrived in.
            sender: Sender user id.
            event_id: Event id of the inbound message.
            body: Message body text.
            source_content: Content dict used for relation and mention extraction.
            relates_to: The ``m.relates_to`` relation, if any.

        Returns:
            ``(body, is_dm, chat_type, thread_id, display_name, source)``, or
            ``None`` when the message is dropped by mention gating.
        """

        identity = await self._resolve_room_identity(room_id)

        is_dm = await self._is_dm_room(room_id)

        chat_type = "dm" if is_dm else "group"

        thread_id = None

        if relates_to.get("rel_type") == "m.thread":
            thread_id = relates_to.get("event_id")

        formatted_body = source_content.get("formatted_body")

        # m.mentions.user_ids (MSC3952 / Matrix v1.7) is the authoritative
        # mention signal, so it is read before falling back to text patterns.

        mentions_block = source_content.get("m.mentions") or {}

        mention_user_ids = mentions_block.get("user_ids") if isinstance(mentions_block, dict) else None

        is_mentioned = self._is_bot_mentioned(body, formatted_body, mention_user_ids)

        # Enforce the require-mention policy for non-DM rooms.

        if not is_dm:
            # The room whitelist is checked first, before any other gating, so
            # a message from a room outside it is dropped even when @mentioned.
            # DMs never reach this branch.

            if self._allowed_rooms and room_id not in self._allowed_rooms:
                logger.debug(
                    "Matrix: ignoring message %s in %s —room not in MATRIX_ALLOWED_ROOMS whitelist",
                    event_id,
                    room_id,
                )

                return None

            is_free_room = room_id in self._free_rooms

            in_bot_thread = bool(thread_id and thread_id in self._threads)

            is_command = body.startswith("/")

            if self._require_mention and not is_free_room and not in_bot_thread:
                if not is_mentioned and not is_command:
                    logger.debug(
                        "Matrix: ignoring message %s in %s —no @mention (set MATRIX_REQUIRE_MENTION=false to disable)",
                        event_id,
                        room_id,
                    )

                    return None

            # Thread-level @mention gating. Threads the bot has already joined
            # would otherwise keep triggering replies, and in a shared room with
            # several agents that becomes a reply loop, so a mention is required
            # inside the thread when thread_require_mention is enabled.

            elif self._thread_require_mention and in_bot_thread and not is_free_room:
                if not is_mentioned:
                    logger.debug(
                        "Matrix: ignoring message %s in thread %s —no @mention (thread_require_mention=true)",
                        event_id,
                        thread_id,
                    )

                    return None

        # In a DM, an @mention starts a new thread root.

        if is_dm and not thread_id and self._dm_mention_threads and is_mentioned:
            thread_id = event_id

            self._threads.mark(thread_id)

        # Remove the @mention from the body, but only while mention gating is active.

        if is_mentioned and self._require_mention:
            body = self._strip_mention(body)

        # Synthetic thread roots come from policy; genuine Matrix thread roots
        # were already resolved above and are preserved.

        if not thread_id:
            if is_dm:
                if self._dm_auto_thread:
                    thread_id = event_id

                    self._threads.mark(thread_id)

            elif self._matrix_session_scope == "room":
                thread_id = None

            elif self._matrix_session_scope == "thread":
                thread_id = event_id

                self._threads.mark(thread_id)

            elif self._auto_thread:
                thread_id = event_id

                self._threads.mark(thread_id)

        display_name = await self._get_display_name(room_id, sender)

        source = self.build_source(
            chat_id=room_id,
            chat_name=identity.display_name,
            chat_type=chat_type,
            user_id=sender,
            user_name=display_name,
            thread_id=thread_id,
            chat_topic=identity.room_topic,
            guild_id=identity.server_name,
            parent_chat_id=room_id if thread_id else None,
            message_id=event_id,
        )

        if thread_id:
            self._threads.mark(thread_id)

        self._background_read_receipt(room_id, event_id)

        return body, is_dm, chat_type, thread_id, display_name, source
