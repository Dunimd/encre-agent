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

"""Inbound event dispatch and message conversion mixin for ``QQAdapter``."""




import time


from typing import Any, Dict, Optional


from encre.pluginapi.gateway import (
    MessageEvent,
)


from .constants import (
    DEDUP_CONTENT_WINDOW_SECONDS,
    DEDUP_MAX_SIZE,
    DEDUP_WINDOW_SECONDS,
)

from .attachments import _QQAttachmentsMixin
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _QQInboundMixin(_QQAttachmentsMixin):
    """Inbound event dispatch and message conversion mixin for ``QQAdapter``."""

    async def handle_message(self, event: MessageEvent) -> None:
        """Cache the last message ID per chat, then delegate to base.

        The cached ``_last_msg_id`` is used by:
            - ``send_typing()`` to reference the originating message.
            - ``send_exec_approval()`` for reply-to context.
            - ``send_update_prompt()`` for reply-to context.

        Args:
            event: The processed message event from a handler method.
        """
        if event.message_id and event.source.chat_id:
            self._last_msg_id[event.source.chat_id] = event.message_id
        await super().handle_message(event)

    async def _on_message(self, event_type: str, d: Any) -> None:
        """Process an inbound QQ Bot message event.

        Extracts common fields (msg_id, content, author, timestamp), checks for
        duplicates, then dispatches to the appropriate per-type handler based on
        the event type string.

        Args:
            event_type: One of "C2C_MESSAGE_CREATE", "GROUP_AT_MESSAGE_CREATE",
                "DIRECT_MESSAGE_CREATE", "GUILD_MESSAGE_CREATE",
                "GUILD_AT_MESSAGE_CREATE".
            d: Raw event data dict from the WebSocket dispatch payload.
        """
        if not isinstance(d, dict):
            return

        msg_id = str(d.get("id", ""))
        content = str(d.get("content", "")).strip()
        author = d.get("author") if isinstance(d.get("author"), dict) else {}
        author_id = str(author.get("id", "")) if author else ""
        timestamp = str(d.get("timestamp", ""))

        # Primary dedup by msg_id.
        if msg_id and await self._is_duplicate(msg_id):
            logger.debug('%s Duplicate msg_id: %s', self._log_tag, msg_id)
            return

        # Secondary dedup by content fingerprint (QQ Bot may dispatch the same
        # message under multiple event types with different IDs).  The full
        # timestamp is part of the key so two identical messages the user sends
        # in the same minute are not collapsed into one; the short window below
        # bounds the fingerprint's lifetime.
        if author_id and content:
            fingerprint = f"{author_id}:{content}:{timestamp}"
            if await self._is_content_duplicate(fingerprint):
                logger.debug('%s Duplicate content from %s: %s', self._log_tag, author_id, content[:50])
                return

        # Route by event type to the appropriate handler.
        if event_type == "C2C_MESSAGE_CREATE":
            await self._handle_c2c_message(d, msg_id, content, author, timestamp)
        elif event_type in {
            "GROUP_AT_MESSAGE_CREATE",
        }:
            await self._handle_group_message(d, msg_id, content, author, timestamp)
        elif event_type in {"GUILD_MESSAGE_CREATE", "GUILD_AT_MESSAGE_CREATE"}:
            await self._handle_guild_message(d, msg_id, content, author, timestamp)
        elif event_type == "DIRECT_MESSAGE_CREATE":
            await self._handle_dm_message(d, msg_id, content, author, timestamp)

    @staticmethod
    def _parse_gateway_session_key(session_key: str) -> Optional[Dict[str, str]]:
        """Parse ``agent:main:<platform>:<chat_type>:<chat_id>[:<user_id>]``."""
        parts = str(session_key or "").split(":")
        if len(parts) < 5 or parts[0] != "agent" or parts[1] != "main":
            return None
        parsed = {
            "platform": parts[2],
            "chat_type": parts[3],
            "chat_id": parts[4],
        }
        if len(parts) > 5:
            parsed["user_id"] = parts[5]
        return parsed

    async def _handle_c2c_message(
        self,
        d: Dict[str, Any],
        msg_id: str,
        content: str,
        author: Dict[str, Any],
        timestamp: str,
    ) -> None:
        """Handle a C2C (private) message event."""
        user_openid = str(author.get("user_openid", ""))
        if not user_openid:
            return
        if not self._is_dm_intake_allowed(user_openid):
            return

        text = content
        attachments_raw = d.get("attachments")
        logger.info(
            '%s C2C message: id=%s content=%r attachments=%s',
            self._log_tag,
            msg_id,
            content[:50] if content else "",
            (f"{len(attachments_raw) if isinstance(attachments_raw, list) else 0} items" if attachments_raw else "None"),
        )
        if attachments_raw and isinstance(attachments_raw, list):
            for _i, _att in enumerate(attachments_raw):
                if isinstance(_att, dict):
                    logger.info(
                        '%s attachment[%d]: content_type=%s url=%s filename=%s',
                        self._log_tag,
                        _i,
                        _att.get("content_type", ""),
                        str(_att.get("url", ""))[:80],
                        _att.get("filename", ""),
                    )

        # Process all attachments uniformly (images, voice, files)
        att_result = await self._process_attachments(attachments_raw)
        image_urls = att_result["image_urls"]
        image_media_types = att_result["image_media_types"]
        voice_transcripts = att_result["voice_transcripts"]
        attachment_info = att_result["attachment_info"]

        # Append voice transcripts to the text body
        if voice_transcripts:
            voice_block = "\n".join(voice_transcripts)
            text = (text + "\n\n" + voice_block).strip() if text.strip() else voice_block
        # Append non-media attachment info
        if attachment_info:
            text = (text + "\n\n" + attachment_info).strip() if text.strip() else attachment_info

        logger.info(
            '%s After processing: images=%d, voice=%d',
            self._log_tag,
            len(image_urls),
            len(voice_transcripts),
        )

        # Merge any quoted-message context (message_type=103 -> msg_elements[0]).
        quoted = await self._process_quoted_context(d)
        text = self._merge_quote_into(text, quoted["quote_block"])
        if quoted["image_urls"]:
            image_urls = image_urls + quoted["image_urls"]
            image_media_types = image_media_types + quoted["image_media_types"]

        if not text.strip() and not image_urls:
            return

        self._chat_type_map[user_openid] = "c2c"
        event = MessageEvent(
            source=self.build_source(
                chat_id=user_openid,
                user_id=user_openid,
                chat_type="dm",
            ),
            text=text,
            message_type=self._detect_message_type(image_urls, image_media_types),
            raw_message=d,
            message_id=msg_id,
            media_urls=image_urls,
            media_types=image_media_types,
            timestamp=self._parse_qq_timestamp(timestamp),
        )
        await self.handle_message(event)

    async def _handle_group_message(
        self,
        d: Dict[str, Any],
        msg_id: str,
        content: str,
        author: Dict[str, Any],
        timestamp: str,
    ) -> None:
        """Handle a group @-message event."""
        group_openid = str(d.get("group_openid", ""))
        if not group_openid:
            return
        if not self._is_group_allowed(group_openid, str(author.get("member_openid", ""))):
            return

        # Strip the @bot mention prefix from content
        text = self._strip_at_mention(content)
        att_result = await self._process_attachments(d.get("attachments"))
        image_urls = att_result["image_urls"]
        image_media_types = att_result["image_media_types"]
        voice_transcripts = att_result["voice_transcripts"]
        attachment_info = att_result["attachment_info"]

        # Append voice transcripts
        if voice_transcripts:
            voice_block = "\n".join(voice_transcripts)
            text = (text + "\n\n" + voice_block).strip() if text.strip() else voice_block
        if attachment_info:
            text = (text + "\n\n" + attachment_info).strip() if text.strip() else attachment_info

        # Merge any quoted-message context (message_type=103 -> msg_elements[0]).
        quoted = await self._process_quoted_context(d)
        text = self._merge_quote_into(text, quoted["quote_block"])
        if quoted["image_urls"]:
            image_urls = image_urls + quoted["image_urls"]
            image_media_types = image_media_types + quoted["image_media_types"]

        if not text.strip() and not image_urls:
            return

        self._chat_type_map[group_openid] = "group"
        event = MessageEvent(
            source=self.build_source(
                chat_id=group_openid,
                user_id=str(author.get("member_openid", "")),
                chat_type="group",
            ),
            text=text,
            message_type=self._detect_message_type(image_urls, image_media_types),
            raw_message=d,
            message_id=msg_id,
            media_urls=image_urls,
            media_types=image_media_types,
            timestamp=self._parse_qq_timestamp(timestamp),
        )
        await self.handle_message(event)

    async def _handle_guild_message(
        self,
        d: Dict[str, Any],
        msg_id: str,
        content: str,
        author: Dict[str, Any],
        timestamp: str,
    ) -> None:
        """Handle a guild/channel message event."""
        channel_id = str(d.get("channel_id", ""))
        if not channel_id:
            return

        # Apply group_policy ACL -- guild channels are group-like contexts.
        # Without this check any member of any guild the bot is in could
        # bypass the configured allowlist.
        guild_id = str(d.get("guild_id", ""))
        author_id = str(author.get("id", ""))
        if not self._is_group_allowed(guild_id or channel_id, author_id):
            logger.debug(
                '%s Guild message blocked by ACL: channel=%s user=%s',
                self._log_tag,
                channel_id,
                author_id,
            )
            return

        member = d.get("member") if isinstance(d.get("member"), dict) else {}
        nick = str(member.get("nick", "")) or str(author.get("username", ""))

        text = content
        att_result = await self._process_attachments(d.get("attachments"))
        image_urls = att_result["image_urls"]
        image_media_types = att_result["image_media_types"]
        voice_transcripts = att_result["voice_transcripts"]
        attachment_info = att_result["attachment_info"]

        if voice_transcripts:
            voice_block = "\n".join(voice_transcripts)
            text = (text + "\n\n" + voice_block).strip() if text.strip() else voice_block
        if attachment_info:
            text = (text + "\n\n" + attachment_info).strip() if text.strip() else attachment_info

        # Merge any quoted-message context (message_type=103 -> msg_elements[0]).
        quoted = await self._process_quoted_context(d)
        text = self._merge_quote_into(text, quoted["quote_block"])
        if quoted["image_urls"]:
            image_urls = image_urls + quoted["image_urls"]
            image_media_types = image_media_types + quoted["image_media_types"]

        if not text.strip() and not image_urls:
            return

        self._chat_type_map[channel_id] = "guild"
        event = MessageEvent(
            source=self.build_source(
                chat_id=channel_id,
                user_id=str(author.get("id", "")),
                user_name=nick or None,
                chat_type="group",
            ),
            text=text,
            message_type=self._detect_message_type(image_urls, image_media_types),
            raw_message=d,
            message_id=msg_id,
            media_urls=image_urls,
            media_types=image_media_types,
            timestamp=self._parse_qq_timestamp(timestamp),
        )
        await self.handle_message(event)

    async def _handle_dm_message(
        self,
        d: Dict[str, Any],
        msg_id: str,
        content: str,
        author: Dict[str, Any],
        timestamp: str,
    ) -> None:
        """Handle a guild DM message event."""
        guild_id = str(d.get("guild_id", ""))
        if not guild_id:
            return

        # Apply dm_policy ACL -- without this check any member of any guild the
        # bot is in could bypass the configured allowlist via direct messages.
        author_id = str(author.get("id", ""))
        if not self._is_dm_intake_allowed(author_id):
            logger.debug(
                '%s Guild DM blocked by ACL: guild=%s user=%s',
                self._log_tag,
                guild_id,
                author_id,
            )
            return

        text = content
        att_result = await self._process_attachments(d.get("attachments"))
        image_urls = att_result["image_urls"]
        image_media_types = att_result["image_media_types"]
        voice_transcripts = att_result["voice_transcripts"]
        attachment_info = att_result["attachment_info"]

        if voice_transcripts:
            voice_block = "\n".join(voice_transcripts)
            text = (text + "\n\n" + voice_block).strip() if text.strip() else voice_block
        if attachment_info:
            text = (text + "\n\n" + attachment_info).strip() if text.strip() else attachment_info

        # Merge any quoted-message context (message_type=103 -> msg_elements[0]).
        quoted = await self._process_quoted_context(d)
        text = self._merge_quote_into(text, quoted["quote_block"])
        if quoted["image_urls"]:
            image_urls = image_urls + quoted["image_urls"]
            image_media_types = image_media_types + quoted["image_media_types"]

        if not text.strip() and not image_urls:
            return

        self._chat_type_map[guild_id] = "dm"
        event = MessageEvent(
            source=self.build_source(
                chat_id=guild_id,
                user_id=str(author.get("id", "")),
                chat_type="dm",
            ),
            text=text,
            message_type=self._detect_message_type(image_urls, image_media_types),
            raw_message=d,
            message_id=msg_id,
            media_urls=image_urls,
            media_types=image_media_types,
            timestamp=self._parse_qq_timestamp(timestamp),
        )
        await self.handle_message(event)

    async def _is_duplicate(self, msg_id: str) -> bool:
        """Record and report a msg_id seen within the dedup window.

        QQ can redeliver the same message after a reconnect or resume, and
        duplicate deliveries would otherwise produce doubled replies. The dict
        is pruned whenever it grows past DEDUP_MAX_SIZE rather than on a timer,
        so memory stays bounded even when pruning is never triggered.

        Args:
            msg_id: QQ message id from the event payload.

        Returns:
            True when this id was already recorded (caller should drop the
            message), False the first time it is seen.
        """
        async with self._dedup_lock:
            now = time.time()
            if len(self._seen_messages) > DEDUP_MAX_SIZE:
                cutoff = now - DEDUP_WINDOW_SECONDS
                self._seen_messages = {key: ts for key, ts in self._seen_messages.items() if ts > cutoff}
            if msg_id in self._seen_messages:
                return True
            self._seen_messages[msg_id] = now
            return False

    async def _is_content_duplicate(self, fingerprint: str) -> bool:
        """Content-based dedup with a short (5s) window.

        QQ Bot may dispatch the same message under multiple event types (C2C,
        DIRECT, GUILD) with different ``msg_id`` values.  This method catches
        those by fingerprinting ``author_id + content + timestamp``.
        """
        async with self._content_dedup_lock:
            now = time.time()
            cutoff = now - DEDUP_CONTENT_WINDOW_SECONDS
            # Prune stale entries
            self._seen_content = {k: v for k, v in self._seen_content.items() if v > cutoff}
            if fingerprint in self._seen_content:
                return True
            self._seen_content[fingerprint] = now
            return False
