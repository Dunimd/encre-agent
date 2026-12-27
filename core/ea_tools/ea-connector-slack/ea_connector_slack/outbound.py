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

"""Outbound message, formatting, typing and reaction mixin for ``SlackAdapter``."""

import logging
import os
import re
import time
from typing import Any, Dict, Optional

import aiohttp

from encre.pluginapi.gateway import (
    MessageEvent,
    ProcessingOutcome,
    SendResult,
)

from .block_kit import render_blocks
from .common import _slash_user_id

logger = logging.getLogger(__name__)


class _SlackOutboundMixin:
    """Outbound delivery, editing, typing and reaction helpers for ``SlackAdapter``."""

    _SLASH_CTX_TTL = 120.0  # seconds; a response_url stays valid for 30 min, but
    # a much shorter TTL keeps unrelated messages from being routed
    # ephemerally when the command handler was slow or dropped.

    def _pop_slash_context(
        self,
        chat_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Return and delete the slash-command context for ``chat_id``, when it is fresh.

        Contexts older than ``_SLASH_CTX_TTL`` seconds are discarded without
        comment.

        Uses the ``_slash_user_id`` ContextVar (written by
        ``_handle_slash_command``) to match the exact ``(channel_id, user_id)``
        key, so a concurrent slash command from a different user in the same
        channel cannot steal another user's ephemeral context. Returns ``None``
        when the ContextVar is unset, so ordinary messages never consume
        another user's slash-command response URL.

        Args:
            chat_id: The channel to look the context up in.

        Returns:
            The matching ``{"response_url", "ts"}`` dict, or ``None``.
        """
        now = time.monotonic()
        # Purge stale entries on every lookup -- the dict is small enough to scan.
        stale_keys = [k for k, v in self._slash_command_contexts.items() if now - v["ts"] > self._SLASH_CTX_TTL]
        for k in stale_keys:
            self._slash_command_contexts.pop(k, None)

        # Exact (channel_id, user_id) match, user_id taken from the ContextVar.
        uid = _slash_user_id.get()
        if not uid:
            return None
        return self._slash_command_contexts.pop((chat_id, uid), None)

    async def _send_slash_ephemeral(
        self,
        ctx: Dict[str, Any],
        content: str,
    ) -> "SendResult":
        """Swap the initial ephemeral ack in place via ``response_url``.

        Slack's ``response_url`` accepts a POST with ``replace_original``
        for up to 30 minutes after the slash command was invoked, which is
        what lets us replace the "Running /cmd..." placeholder with the real
        reply while keeping the message ephemeral ("Only visible to you").

        Falls back to a plain ``True`` SendResult when the POST fails -- the
        user already saw the initial ack, so a failure here is not critical.

        Args:
            ctx: The stashed ``{"response_url", "ts"}`` slash context.
            content: The command reply text.

        Returns:
            A successful ``SendResult``; failing to deliver is treated as
            non-fatal.
        """
        formatted = self.format_message(content)
        # Slack's response_url shares chat_postMessage's ~40k character limit.
        # Truncate to MAX_MESSAGE_LENGTH and take only the first chunk --
        # response_url replaces one ephemeral ack, so it cannot carry several
        # chunks. Long replies are rare for commands.
        chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)
        text = chunks[0] if chunks else formatted
        payload = {
            "response_type": "ephemeral",
            "replace_original": True,
            "text": text,
        }
        try:
            async with aiohttp.ClientSession(trust_env=True) as session:
                async with session.post(
                    ctx["response_url"],
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        return SendResult(success=True, message_id=None)
                    body = await resp.text()
                    logger.warning(
                        "[Slack] response_url POST returned %s: %s",
                        resp.status,
                        body[:200],
                    )
        except Exception as e:
            logger.warning(
                "[Slack] response_url POST failed: %s",
                e,
            )
        # Not fatal here: the user already saw the initial ack, so report success.
        return SendResult(success=True, message_id=None)

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Post one reply to a Slack channel or DM."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        thread_ts = None
        try:
            # Look for a pending slash-command context. When the user typed a native
            # slash command (e.g. /q, /stop, /model), the initial ack already
            # showed an ephemeral "Running /cmd…" message. If a response_url is
            # stashed for this channel, replace that ack with the real command
            # reply ephemerally instead of posting it publicly.
            slash_ctx = self._pop_slash_context(chat_id)
            if slash_ctx:
                return await self._send_slash_ephemeral(
                    slash_ctx,
                    content,
                )

            # Translate standard markdown into Slack mrkdwn
            formatted = self.format_message(content)

            # Chunk long messages, keeping code-block boundaries intact
            chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)

            thread_ts = self._resolve_thread_ts(reply_to, metadata)
            last_result = None

            # reply_broadcast additionally mirrors thread replies into the
            # main channel. Toggled by platform config:
            # encre.gateway.slack.reply_broadcast
            broadcast = self.config.extra.get("reply_broadcast", False)

            # Block Kit (opt-in): render the primary message as structured
            # blocks. Applied only to single-chunk messages -- a >39k reply
            # that had to be split is pathological against Block Kit's
            # 50-block / 3000-char limits, so those degrade to plain text. The
            # ``text`` field is always kept as the notification/accessibility
            # fallback.
            blocks = self._maybe_blocks(content) if len(chunks) == 1 else None

            for i, chunk in enumerate(chunks):
                kwargs = {
                    "channel": chat_id,
                    "text": chunk,
                    "mrkdwn": True,
                }
                if blocks and i == 0:
                    kwargs["blocks"] = blocks
                if thread_ts:
                    kwargs["thread_ts"] = thread_ts
                    # Broadcast only the first chunk of the first reply, so later chunks do
                    # not duplicate the mirror in the main channel.
                    if broadcast and i == 0:
                        kwargs["reply_broadcast"] = True

                last_result = await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).chat_postMessage(**kwargs)

            # Clear the Slack Assistant status once the final message is posted.
            if thread_ts:
                await self.stop_typing(chat_id, metadata=metadata)

            # Remember the message ts so thread replies to it are answered
            # automatically, without an @mention.
            sent_ts = last_result.get("ts") if last_result else None
            if sent_ts:
                self._bot_message_ts.add(sent_ts)
                # Register the thread root too, so replies to our replies work
                if thread_ts:
                    self._bot_message_ts.add(thread_ts)
                if len(self._bot_message_ts) > self._BOT_TS_MAX:
                    excess = len(self._bot_message_ts) - self._BOT_TS_MAX // 2
                    for old_ts in list(self._bot_message_ts)[:excess]:
                        self._bot_message_ts.discard(old_ts)

            return SendResult(
                success=True,
                message_id=sent_ts,
                raw=last_result,
            )

        except Exception as e:  # pragma: no cover - defensive logging
            if thread_ts:
                await self.stop_typing(chat_id, metadata=metadata)
            logger.error("[Slack] Send error: %s", e, exc_info=True)
            return SendResult(success=False, error=str(e))

    async def send_private_notice(
        self,
        chat_id: str,
        user_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Post a Slack ephemeral message visible to exactly one user."""
        if not self._app:
            return SendResult(success=False, error="Not connected")
        if not chat_id or not user_id:
            return SendResult(success=False, error="chat_id and user_id are required")

        try:
            formatted = self.format_message(content)
            thread_ts = self._resolve_thread_ts(reply_to, metadata)
            kwargs = {
                "channel": chat_id,
                "user": user_id,
                "text": formatted,
            }
            if thread_ts:
                kwargs["thread_ts"] = thread_ts

            result = await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).chat_postEphemeral(**kwargs)
            return SendResult(
                success=True,
                message_id=result.get("message_ts") or result.get("ts"),
                raw=result,
            )
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[Slack] Ephemeral send error: %s", e, exc_info=True)
            return SendResult(success=False, error=str(e))

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Rewrite a Slack message that was already posted."""
        if not self._app:
            return SendResult(success=False, error="Not connected")
        try:
            formatted = self.format_message(content)
            # chat.update enforces the same 40k character cap as
            # chat.postMessage; a long streaming finalize must be clipped or
            # Slack rejects the whole edit with msg_too_long.
            if len(formatted) > self.MAX_MESSAGE_LENGTH:
                formatted = formatted[: self.MAX_MESSAGE_LENGTH - 1].rstrip() + "…"
            update_kwargs: Dict[str, Any] = {
                "channel": chat_id,
                "ts": message_id,
                "text": formatted,
            }
            # Render Block Kit only on the FINAL edit. Intermediate streaming
            # edits stay plain mrkdwn -- re-deriving a full block layout on
            # every progressive flush would be wasteful and jittery. ``text``
            # is retained as the fallback in both cases.
            if finalize:
                blocks = self._maybe_blocks(content)
                if blocks:
                    update_kwargs["blocks"] = blocks
            await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).chat_update(**update_kwargs)
            if finalize:
                await self.stop_typing(chat_id, metadata=metadata)
            return SendResult(success=True, message_id=message_id)
        except Exception as e:  # pragma: no cover - defensive logging
            if finalize:
                await self.stop_typing(chat_id, metadata=metadata)
            logger.error(
                "[Slack] Failed to edit message %s in channel %s: %s",
                message_id,
                chat_id,
                e,
                exc_info=True,
            )
            return SendResult(success=False, error=str(e))

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """Show the typing/status indicator through assistant.threads.setStatus.

        Displays "is thinking..." next to the bot name inside a thread, or the
        platform's ``typing_status_text`` config value when one is set. Needs
        the assistant:write or chat:write scope. Clears itself as soon as the
        bot posts a reply to the thread.
        """
        if not self._app:
            return

        thread_ts = None
        if metadata:
            thread_ts = metadata.get("thread_id") or metadata.get("thread_ts")

        if not thread_ts:
            return  # A status can only be set inside a thread context

        team_id = self._metadata_team_id(metadata)
        if not team_id:
            team_id = self._channel_team.get(chat_id, "")

        status_key = self._workspace_thread_key(team_id, chat_id, str(thread_ts))
        if status_key:
            self._active_status_threads[status_key] = {
                "thread_ts": str(thread_ts),
                "team_id": str(team_id) if team_id else "",
            }
        try:
            _status = (
                getattr(self, "_status_text", {}).get(str(chat_id)) or getattr(self.config, "typing_status_text", None) or "is thinking..."
            )
            await self._get_client(chat_id, team_id=team_id).assistant_threads_setStatus(
                channel_id=chat_id,
                thread_ts=thread_ts,
                status=_status,
            )
        except Exception as e:
            # Fail silently: the app may lack assistant:write scope or the thread may
            # not be in an assistant-enabled context. Reaction status takes
            # over instead.
            logger.debug("[Slack] assistant.threads.setStatus failed: %s", e)

    async def stop_typing(self, chat_id: str, metadata=None) -> None:
        """Clear the Assistant thread status indicator."""
        if not self._app:
            return
        requested_thread_ts = ""
        if metadata:
            requested_thread_ts = str(metadata.get("thread_id") or metadata.get("thread_ts") or "")
        requested_team_id = self._metadata_team_id(metadata)
        active = None
        ambiguous_tracked = False
        if requested_thread_ts:
            if requested_team_id:
                active_key = self._workspace_thread_key(requested_team_id, chat_id, requested_thread_ts)
                if active_key:
                    active = self._active_status_threads.pop(active_key, None)
            else:
                # Never trust the mutable channel-only workspace fallback for a
                # thread-specific cleanup: Slack Connect workspaces can share a
                # channel ID. Clear the uniquely matching tracked status and
                # let the team stored with it select the right client.
                matching_keys = [key for key in self._active_status_threads if key[1] == str(chat_id) and key[2] == requested_thread_ts]
                if len(matching_keys) == 1:
                    active = self._active_status_threads.pop(matching_keys[0], None)
                ambiguous_tracked = len(matching_keys) > 1
        else:
            # A metadata-free cleanup is only safe when exactly one status is
            # active for this channel; otherwise it could clear another Slack
            # Connect workspace's Assistant status.
            matching_keys = [key for key in self._active_status_threads if key[1] == str(chat_id)]
            if len(matching_keys) == 1:
                active = self._active_status_threads.pop(matching_keys[0], None)
        if isinstance(active, str):
            thread_ts = active
            team_id = ""
        else:
            active = active or {}
            thread_ts = active.get("thread_ts", "")
            team_id = active.get("team_id", "")
        if metadata:
            team_id = self._metadata_team_id(metadata) or team_id
        if not thread_ts and requested_thread_ts and not ambiguous_tracked:
            # No tracked entry (gateway restart, eviction, or a status set before this
            # process started), but the caller named the exact thread to clear.
            # Issue the clear anyway so a stuck "is thinking..." can always be
            # dismissed -- clearing an unset status is a harmless no-op on
            # Slack's side. Skipped when MULTIPLE workspaces track this
            # channel+thread (ambiguous_tracked): a team-less clear there
            # could hit the wrong Slack Connect workspace. Client routing uses
            # the caller's team when given, else the channel->team fallback.
            thread_ts = requested_thread_ts
            team_id = requested_team_id or team_id
        if not thread_ts:
            return
        try:
            await self._get_client(chat_id, team_id=team_id).assistant_threads_setStatus(
                channel_id=chat_id,
                thread_ts=thread_ts,
                status="",
            )
        except Exception as e:
            logger.debug("[Slack] assistant.threads.setStatus clear failed: %s", e)

    def _resolve_thread_ts(
        self,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Work out the thread_ts a Slack API call should use.

        Prefers metadata's thread_id (the thread parent's ts, set by the
        gateway) over reply_to (which can be a child message's ts).

        With ``reply_in_thread`` set to ``false`` in the platform extra config,
        top-level channel messages get direct channel replies instead of thread
        replies. Messages that already originate inside a thread are still
        answered in-thread, to preserve conversation context.
        """
        # With reply_in_thread disabled (the default is True), only thread
        # messages that already belong to a real thread. For top-level channel
        # messages the inbound handler sets metadata.thread_id to the message's
        # own ts as a session-keying fallback (see the
        # `thread_ts = event.get("thread_ts") or ts` branch), so metadata alone
        # cannot tell a genuine thread reply from a top-level message. reply_to
        # is the incoming message's own id, so when thread_id == reply_to the
        # "thread" is synthetic and we reply straight into the channel instead.
        if not self.config.extra.get("reply_in_thread", True):
            md = metadata or {}
            existing_thread = md.get("thread_id") or md.get("thread_ts")
            if existing_thread and reply_to and existing_thread == reply_to:
                existing_thread = None
            return existing_thread or None

        if metadata:
            if metadata.get("thread_id"):
                return metadata["thread_id"]
            if metadata.get("thread_ts"):
                return metadata["thread_ts"]
        return reply_to

    def _rich_blocks_enabled(self) -> bool:
        """Whether outbound agent messages render as Slack Block Kit blocks.

        Opt-in through ``platforms.slack.extra.rich_blocks`` (config.yaml). Off
        by default: messages still go out as flat mrkdwn ``text``. Switched on,
        the *final* agent message is rendered with real structural primitives
        (headers, dividers, true nested lists via ``rich_text``, and native
        Block Kit ``table`` blocks with per-column alignment); tables that
        exceed the limits degrade to aligned monospace.
        """
        raw = self.config.extra.get("rich_blocks")
        if raw is None:
            return False
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}

    def _feedback_buttons_enabled(self) -> bool:
        """Whether the final responses carry Slack AI feedback buttons."""
        raw = self.config.extra.get("feedback_buttons")
        if raw is None:
            return False
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}

    def _feedback_block(self) -> Dict[str, Any]:
        """Return the Slack AI feedback controls documented in the Agent docs."""
        return {
            "type": "context_actions",
            "elements": [
                {
                    "type": "feedback_buttons",
                    "action_id": "encre_feedback",
                    "positive_button": {
                        "text": {"type": "plain_text", "text": "Good Response"},
                        "accessibility_label": ("Submit positive feedback on this response"),
                        "value": "positive",
                    },
                    "negative_button": {
                        "text": {"type": "plain_text", "text": "Bad Response"},
                        "accessibility_label": ("Submit negative feedback on this response"),
                        "value": "negative",
                    },
                }
            ],
        }

    def _append_feedback_block(self, blocks: Optional[list]) -> Optional[list]:
        """Append response feedback controls while they are enabled and the block budget allows."""
        if not blocks or not self._feedback_buttons_enabled():
            return blocks
        if len(blocks) >= 50:
            return blocks
        return [*blocks, self._feedback_block()]

    def _maybe_blocks(self, content: str) -> Optional[list]:
        """Render ``content`` as Block Kit blocks when the feature is enabled.

        Returns ``None`` when rich blocks are disabled, or when the renderer
        declines the input (empty, too complex, unexpected shape) -- the caller
        then uses the plain ``text`` payload instead. A ``text`` fallback is
        ALWAYS sent alongside the blocks, so this can safely return ``None`` at
        any point.
        """
        if not self._rich_blocks_enabled():
            return None
        try:
            blocks = render_blocks(content, mrkdwn_fn=self.format_message)
            return self._append_feedback_block(blocks)
        except Exception:  # pragma: no cover - renderer already guards itself
            logger.debug("[Slack] block render failed; using plain text", exc_info=True)
            return None

    def format_message(self, content: str) -> str:
        """Convert standard markdown into Slack mrkdwn.

        Protected regions (code blocks, inline code) are pulled out first so
        their contents are never altered. Standard markdown constructs
        (headers, bold, italic, links) are then translated into mrkdwn syntax.
        """
        if not content:
            return content

        placeholders: dict = {}
        counter = [0]

        def _ph(value: str) -> str:
            """Hide a value behind a placeholder that later passes leave alone."""
            key = f"\x00SL{counter[0]}\x00"
            counter[0] += 1
            placeholders[key] = value
            return key

        text = content

        # 1) Pull fenced code blocks (``` ... ```) out of the way
        text = re.sub(
            r"(```(?:[^\n]*\n)?[\s\S]*?```)",
            lambda m: _ph(m.group(0)),
            text,
        )

        # 2) Pull inline code (`...`) out of the way
        text = re.sub(r"(`[^`]+`)", lambda m: _ph(m.group(0)), text)

        # 3) Rewrite markdown links [text](url) as <url|text>
        def _convert_markdown_link(m):
            """Rewrite one markdown link match into protected Slack mrkdwn.

            Args:
                m: The regex match for ``[label](url)`` produced by
                    :meth:`format_message`.

            Returns:
                A placeholder standing in for ``<url|label>``, stashed via
                :func:`_ph` so the escaping pass cannot turn the angle brackets
                into ``&lt;`` / ``&gt;``.

            Note:
                URLs already wrapped in angle brackets are unwrapped first,
                because Slack rejects a doubled delimiter in the mrkdwn form.
            """
            label = m.group(1)
            url = m.group(2).strip()
            if url.startswith("<") and url.endswith(">"):
                url = url[1:-1].strip()
            return _ph(f"<{url}|{label}>")

        text = re.sub(
            r"(?<!!)\[([^\]]+)\]\(([^()]*(?:\([^()]*\)[^()]*)*)\)",
            _convert_markdown_link,
            text,
        )

        # 4) Pull existing Slack entities / manual links out of the way so the
        #    escaping and later formatting passes cannot break them.
        text = re.sub(
            r"(<(?:[@#!]|(?:https?|mailto|tel):)[^>\n]+>)",
            lambda m: _ph(m.group(1)),
            text,
        )

        # 5) Pull blockquote markers out of the way before escaping
        text = re.sub(r"^(>+\s)", lambda m: _ph(m.group(0)), text, flags=re.MULTILINE)

        # 6) Escape Slack control characters in the remaining plain text.
        # Unescape first, so input that is already escaped is not escaped twice.
        text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        # 7) Convert headers (## Title) into *Title* (bold)
        def _convert_header(m):
            """Convert one markdown header match into Slack bold mrkdwn.

            Args:
                m: The regex match for ``#{1,6} title`` produced by
                    :meth:`format_message`.

            Returns:
                A placeholder standing in for ``*inner*``, stashed via
                :func:`_ph` so the escaping pass cannot mangle the delimiters.

            Note:
                Nested ``**bold**`` markers are removed first, because Slack has
                no header concept and a bold-inside-bold run renders as literal
                asterisks.
            """
            inner = m.group(1).strip()
            # Remove the redundant bold markers inside a header
            inner = re.sub(r"\*\*(.+?)\*\*", r"\1", inner)
            return _ph(f"*{inner}*")

        text = re.sub(r"^#{1,6}\s+(.+)$", _convert_header, text, flags=re.MULTILINE)

        # 8) Convert bold+italic: ***text*** into *_text_* (Slack bold wrapping italic)
        text = re.sub(
            r"\*\*\*(.+?)\*\*\*",
            lambda m: _ph(f"*_{m.group(1)}_*"),
            text,
        )

        # 9) Convert bold: **text** into *text* (Slack bold)
        text = re.sub(
            r"\*\*(.+?)\*\*",
            lambda m: _ph(f"*{m.group(1)}*"),
            text,
        )

        # 10) Italic: _text_ stays _text_ (already Slack italic). A single
        #     *text* becomes _text_ (Slack italic), but only when the emphasised
        #     text touches non-whitespace on both sides, so literal delimiters
        #     such as "a * b * c" are preserved.
        text = re.sub(
            r"(?<!\*)\*(\S(?:[^*\n]*?\S)?)\*(?!\*)",
            lambda m: _ph(f"_{m.group(1)}_"),
            text,
        )

        # 11) Convert strikethrough: ~~text~~ into ~text~
        text = re.sub(
            r"~~(.+?)~~",
            lambda m: _ph(f"~{m.group(1)}~"),
            text,
        )

        # 12) Blockquotes: the > prefix was already protected in step 5 above.

        # 13) Restore the placeholders, in reverse order
        for key in reversed(placeholders):
            text = text.replace(key, placeholders[key])

        return text

    # ----- Reactions -----

    async def _add_reaction(self, channel: str, timestamp: str, emoji: str, team_id: str = "") -> bool:
        """Add an emoji reaction to a message; returns True on success."""
        if not self._app:
            return False
        try:
            await self._get_client(channel, team_id=team_id or None).reactions_add(channel=channel, timestamp=timestamp, name=emoji)
            return True
        except Exception as e:
            # Not logged as an error -- this can fail when the emoji is already
            # present or the required scope is missing.
            logger.debug("[Slack] reactions.add failed (%s): %s", emoji, e)
            return False

    async def _remove_reaction(self, channel: str, timestamp: str, emoji: str, team_id: str = "") -> bool:
        """Remove an emoji reaction from a message; returns True on success."""
        if not self._app:
            return False
        try:
            await self._get_client(channel, team_id=team_id or None).reactions_remove(channel=channel, timestamp=timestamp, name=emoji)
            return True
        except Exception as e:
            logger.debug("[Slack] reactions.remove failed (%s): %s", emoji, e)
            return False

    def _reactions_enabled(self) -> bool:
        """Whether message reactions are switched on in config / the environment."""
        return os.getenv("SLACK_REACTIONS", "true").lower() not in {"false", "0", "no"}

    async def on_processing_start(self, event: MessageEvent) -> None:
        """Attach the in-progress reaction once message processing starts."""
        if not self._reactions_enabled():
            return
        ts = getattr(event, "message_id", None)
        if not ts or ts not in self._reacting_message_ids:
            return
        channel_id = getattr(event.source, "chat_id", None)
        if channel_id:
            await self._add_reaction(channel_id, ts, "eyes", str(getattr(event.source, "scope_id", "") or ""))

    async def on_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Swap the in-progress reaction for a final success or failure reaction."""
        if not self._reactions_enabled():
            return
        ts = getattr(event, "message_id", None)
        if not ts or ts not in self._reacting_message_ids:
            return
        self._reacting_message_ids.discard(ts)
        channel_id = getattr(event.source, "chat_id", None)
        if not channel_id:
            return
        team_id = str(getattr(event.source, "scope_id", "") or "")
        await self._remove_reaction(channel_id, ts, "eyes", team_id)
        if outcome == ProcessingOutcome.SUCCESS:
            await self._add_reaction(channel_id, ts, "white_check_mark", team_id)
        elif outcome == ProcessingOutcome.FAILURE:
            await self._add_reaction(channel_id, ts, "x", team_id)

    # ----- Resolving user identity -----

    async def _resolve_user_name(self, user_id: str, chat_id: str = "", team_id: str = "") -> str:
        """Resolve a workspace-local Slack user ID into a display name."""
        if not user_id:
            return ""
        team_id = str(team_id or self._channel_team.get(chat_id, ""))
        cache_key = (team_id, str(user_id))
        cached_name = self._user_name_cache.get(cache_key)
        if cached_name is not None:
            return cached_name

        if not self._app:
            return user_id

        try:
            client = self._get_client(chat_id, team_id=team_id or None) if chat_id else self._app.client
            result = await client.users_info(user=user_id)
            user = result.get("user", {})
            # Preference order: display_name -> real_name -> user_id
            profile = user.get("profile", {})
            name = profile.get("display_name") or profile.get("real_name") or user.get("real_name") or user.get("name") or user_id
            self._user_name_cache[cache_key] = name
            return name
        except Exception as e:
            logger.debug("[Slack] users.info failed for %s: %s", user_id, e)
            self._user_name_cache[cache_key] = user_id
            return user_id
