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

"""Channel, mention and sender authorization gating for ``SlackAdapter``."""

import logging
import os
import re
from typing import List, Optional

from encre.pluginapi import Platform
from encre.pluginapi.gateway import SessionSource

logger = logging.getLogger(__name__)


class _SlackGatingMixin:
    """Inbound ACL and mention-gating helpers for ``SlackAdapter``."""

    def _is_sender_authorized(
        self,
        user_id: str,
        *,
        chat_type: str = "group",
        chat_id: str = "",
    ) -> Optional[bool]:
        """Return whether ``user_id`` is authorized to speak in this conversation.

        Delegates to the gateway runner's authorization callback when one is
        attached via ``_message_handler``. Returns ``None`` when no callback is
        available so callers can avoid tagging senders as unverified without
        evidence.
        """
        normalized = str(user_id or "").strip()
        if not normalized:
            return False

        runner = getattr(getattr(self, "_message_handler", None), "__self__", None)
        auth_fn = getattr(runner, "_is_user_authorized", None)
        if not callable(auth_fn):
            return None

        try:
            source = SessionSource(
                platform=Platform.SLACK,
                chat_id=str(chat_id or normalized),
                chat_type=chat_type,
                user_id=normalized,
            )
            return bool(auth_fn(source))
        except Exception:
            logger.debug(
                "[Slack] Could not evaluate sender authorization for %s",
                normalized,
                exc_info=True,
            )
            return None

    def _dm_top_level_threads_as_sessions(self) -> bool:
        """Whether top-level Slack DMs get per-message session threads.

        True by default, so each visible DM reply thread is isolated as its
        own Encre session -- matching the per-thread behaviour channels already
        have. Set ``platforms.slack.extra.dm_top_level_threads_as_sessions`` to
        ``false`` in config.yaml to make all top-level DMs share one continuous
        session instead.
        """
        raw = self.config.extra.get("dm_top_level_threads_as_sessions")
        if raw is None:
            return True  # default: every DM thread is its own session
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}

    def _cron_continuable_surface(self) -> str:
        """Resolve this platform's continuable-cron delivery surface.

        Values: ``"thread"`` (the default -- a continuable cron job opens its
        own hidden thread and seeds it) or ``"in_channel"`` (deliver FLAT into
        the channel timeline; the shared-channel session
        ``(slack, channel_id, None)`` is the continuation surface). Set
        ``platforms.slack.extra.cron_continuable_surface: in_channel`` in
        config.yaml. Pair it with ``reply_in_thread: false`` so the user's
        reply is answered flat in the channel and keyed to that same shared
        session -- see ``_warn_if_inchannel_without_flat_reply``. Any other
        value coerces to ``"thread"`` (fail safe).
        """
        raw = self.config.extra.get("cron_continuable_surface")
        if raw is None:
            return "thread"
        val = str(raw).strip().lower()
        return "in_channel" if val == "in_channel" else "thread"

    def _warn_if_inchannel_without_flat_reply(self, team_name: str) -> None:
        """Warn when ``in_channel`` is set without the required ``reply_in_thread: false`` pairing.

        The two knobs are orthogonal (D4/D5): ``cron_continuable_surface:
        in_channel`` skips thread creation at delivery time, and
        ``reply_in_thread: false`` makes the bot answer inbound channel messages
        flat and key them to the whole-channel session
        ``(slack, channel_id, None)``. For a continuable in-channel cron to
        actually continue on a plain reply, BOTH must hold: the seed has to
        land in the shared-channel session, and the reply has to resolve to
        (and be answered in) that same flat session.

        Enforcement is WARN rather than hard-require (D5): the misconfiguration
        fails SAFE -- ``in_channel`` without ``reply_in_thread: false`` yields a
            threaded continuation, never a dropped or orphaned session -- so
        rejecting the config at load time would be heavier than warranted and
        would also make the two knobs non-orthogonal. This follows the same
        connect-time warning pattern as ``_warn_if_missing_group_dm_scopes``
        and ``_warn_if_not_bot_token``.
        """
        try:
            if self._cron_continuable_surface() != "in_channel":
                return
            # reply_in_thread defaults to True: replies land in a thread.
            if self.config.extra.get("reply_in_thread", True):
                logger.warning(
                    "[Slack] %s: cron_continuable_surface=in_channel is set "
                    "WITHOUT reply_in_thread=false. A continuable in-channel "
                    "cron job will deliver flat, but the bot will still reply "
                    "to your continuation in a thread —so it falls back to a "
                    "threaded continuation (\u2248 default behaviour), not the "
                    "flat channel session you asked for. Set "
                    "platforms.slack.extra.reply_in_thread: false to pair them.",
                    team_name,
                )
        except Exception:
            pass

    def _has_active_session_for_thread(
        self,
        channel_id: str,
        thread_ts: str,
        user_id: str,
        team_id: str = "",
    ) -> bool:
        """Report whether a session for this thread is already active.

        Used to decide whether an unmentioned thread reply should be
        processed (it should, if a session exists).

        Key construction goes through `build_session_key()` as the single
        source of truth, which also keeps `thread_sessions_per_user` and
        `group_sessions_per_user` being honoured.
        """
        session_store = getattr(self, "_session_store", None)
        if not session_store:
            return False

        try:
            from encre.pluginapi.gateway import SessionSource, build_session_key

            source = SessionSource(
                platform=Platform.SLACK,
                chat_id=channel_id,
                chat_type="group",
                user_id=user_id,
                thread_id=thread_ts,
                scope_id=team_id or None,
            )

            # Read session isolation settings from the store's config
            store_cfg = getattr(session_store, "config", None)
            gspu = getattr(store_cfg, "group_sessions_per_user", True) if store_cfg else True
            tspu = getattr(store_cfg, "thread_sessions_per_user", False) if store_cfg else False

            session_key = build_session_key(
                source,
                group_sessions_per_user=gspu,
                thread_sessions_per_user=tspu,
            )

            session_store._ensure_loaded()
            return session_key in session_store._entries
        except Exception:
            return False

    def _slack_require_mention(self) -> bool:
        """Return whether channel messages require an explicit bot mention.

        Parses an explicit "false" instead of treating the value as truthy,
        as the Discord and Matrix adapters do, because the safe default is
        True (gating on).  Empty or unrecognised values therefore leave
        gating enabled.
        """
        configured = self.config.extra.get("require_mention")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() not in {"false", "0", "no", "off"}
            return bool(configured)
        return os.getenv("SLACK_REQUIRE_MENTION", "true").lower() not in {
            "false",
            "0",
            "no",
            "off",
        }

    def _slack_strict_mention(self) -> bool:
        """Return whether channel threads need an @mention on every message.

        When true, all auto-triggers are disabled (mentioned-thread memory,
        bot-message follow-up, session presence). Defaults to False.
        """
        configured = self.config.extra.get("strict_mention")
        if configured is not None:
            if isinstance(configured, str):
                return configured.lower() in {"true", "1", "yes", "on"}
            return bool(configured)
        return os.getenv("SLACK_STRICT_MENTION", "false").lower() in {
            "true",
            "1",
            "yes",
            "on",
        }

    def _slack_free_response_channels(self) -> set:
        """Return the channel IDs that do not require an @mention."""
        raw = self.config.extra.get("free_response_channels")
        if raw is None:
            raw = os.getenv("SLACK_FREE_RESPONSE_CHANNELS", "")
        if isinstance(raw, list):
            return {str(part).strip() for part in raw if str(part).strip()}
        # Coerce a scalar to str before splitting.  A bare numeric YAML value
        # (`free_response_channels: 1234567890`) loads as an int and would
        # miss the string branch, yielding an empty set; str() accepts any
        # scalar the YAML loader produces while keeping the existing string
        # and CSV semantics.
        s = str(raw).strip() if raw is not None else ""
        if s:
            return {part.strip() for part in s.split(",") if part.strip()}
        return set()

    def _slack_allowed_channels(self) -> set:
        """Return the set of channel IDs the bot answers in.

        When non-empty, messages from any channel outside the set are ignored
        silently -- even when the bot is @mentioned.  DMs are never filtered,
        and an empty set imposes no restriction.
        """
        raw = self.config.extra.get("allowed_channels")
        if raw is None:
            raw = os.getenv("SLACK_ALLOWED_CHANNELS", "")
        if isinstance(raw, list):
            return {str(part).strip() for part in raw if str(part).strip()}
        if isinstance(raw, str) and raw.strip():
            return {part.strip() for part in raw.split(",") if part.strip()}
        return set()

    def _slack_mention_patterns(self) -> List["re.Pattern"]:
        """Compile the optional regex wake-word patterns that trigger in channels.

        Keeps parity with the Telegram, DingTalk, Mattermost, WhatsApp,
        BlueBubbles and Photon adapters: while ``require_mention`` is on, a
        channel message matching one of these patterns triggers the bot even
        without a literal ``<@BOTUID>`` mention.  Reads ``slack.mention_patterns``
        (a list or single string) or ``SLACK_MENTION_PATTERNS`` (a JSON list, or
        newline/comma-separated values).  Compiled patterns are cached on the
        instance so the configured field is always honoured.
        """
        cached = getattr(self, "_compiled_mention_patterns", None)
        if cached is not None:
            return cached

        patterns = self.config.extra.get("mention_patterns") if self.config.extra else None
        if patterns is None:
            raw = os.getenv("SLACK_MENTION_PATTERNS", "").strip()
            if raw:
                try:
                    import json as _json

                    patterns = _json.loads(raw)
                except Exception:
                    patterns = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]

        if isinstance(patterns, str):
            patterns = [patterns]

        compiled: List["re.Pattern"] = []
        if isinstance(patterns, list):
            for pat in patterns:
                if not isinstance(pat, str) or not pat.strip():
                    continue
                try:
                    compiled.append(re.compile(pat, re.IGNORECASE))
                except re.error as exc:
                    logger.warning("[Slack] Invalid mention pattern %r: %s", pat, exc)
        elif patterns is not None:
            logger.warning(
                "[Slack] mention_patterns must be a list or string; got %s",
                type(patterns).__name__,
            )

        if compiled:
            logger.info("[Slack] Loaded %d mention pattern(s)", len(compiled))
        self._compiled_mention_patterns = compiled
        return compiled

    def _slack_message_matches_mention_patterns(self, text: str) -> bool:
        """Return True when ``text`` matches a configured wake-word pattern."""
        if not text:
            return False
        return any(pattern.search(text) for pattern in self._slack_mention_patterns())
