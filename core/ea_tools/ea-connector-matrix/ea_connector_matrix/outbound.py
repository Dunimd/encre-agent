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
Matrix outbound text delivery: send, edit and typing notices.

"""

import asyncio
from typing import Any, Dict, Optional
from uuid import uuid4

from mautrix.types import (
    EventType,
    RoomID,
)

from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    SendResult,
)


logger = get_logger(__name__)


class _MatrixOutboundMixin:
    """Outbound text sending, editing and typing notifications."""

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a text message to a Matrix room, chunked if necessary.

        The content is formatted, split into :attr:`max_message_length` chunks,
        and sent one event at a time. When E2EE is active a failed send is
        retried once after forcing a key share, which recovers most
        "unable to encrypt" failures without user intervention.

        Args:
            chat_id: Room id to send into.
            content: Plain-text content; empty content returns success as a no-op.
            reply_to: Optional event id to reply to.
            metadata: Optional extra event metadata.

        Returns:
            A :class:`SendResult` with the last event id on success, or the error
            text on failure.
        """

        if not content:
            return SendResult(success=True)

        if not self._client:
            return SendResult(success=False, error="Matrix client is not connected")

        formatted = self.format_message(content)

        chunks = self.truncate_message(formatted, self.max_message_length)

        last_event_id = None

        for chunk in chunks:
            msg_content = self._build_text_message_content(chunk)

            self._apply_relation_metadata(msg_content, reply_to=reply_to, metadata=metadata)

            # Reusing the same txn id makes the homeserver deduplicate a
            # retried request, preventing duplicate messages after timeouts.

            txn_id = f"encre-{uuid4().hex}"

            try:
                event_id = await asyncio.wait_for(
                    self._send_room_message(chat_id, msg_content, txn_id),
                    timeout=45,
                )

                last_event_id = str(event_id)

                logger.info("Matrix: sent event %s to %s", last_event_id, chat_id)

            except Exception as exc:
                # With encryption on, retry the chunk once after re-sharing keys.

                if self._encryption and getattr(self._client, "crypto", None):
                    try:
                        await self._client.crypto.share_keys()

                        event_id = await asyncio.wait_for(
                            self._send_room_message(chat_id, msg_content, txn_id),
                            timeout=45,
                        )

                        last_event_id = str(event_id)

                        logger.info(
                            "Matrix: sent event %s to %s (after key share)",
                            last_event_id,
                            chat_id,
                        )

                        continue

                    except Exception as retry_exc:
                        logger.error(
                            "Matrix: failed to send to %s after retry: %s",
                            chat_id,
                            retry_exc,
                        )

                        return SendResult(success=False, error=str(retry_exc))

                logger.error("Matrix: failed to send to %s: %s", chat_id, exc)

                return SendResult(success=False, error=str(exc))

        return SendResult(success=True, message_id=last_event_id)

    async def send_typing(self, chat_id: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Mark the bot as typing in a room for 30 seconds.

        Failures are swallowed: a typing indicator is cosmetic.

        Args:
            chat_id: Room to signal in.
            metadata: Accepted for interface compatibility; unused here.
        """

        if self._client:
            try:
                await self._client.set_typing(RoomID(chat_id), timeout=30000)

            except Exception:
                pass

    async def stop_typing(self, chat_id: str) -> None:
        """Clear the typing indicator for a room.

        Failures are swallowed: a typing indicator is cosmetic.

        Args:
            chat_id: Room to stop typing in.
        """

        if self._client:
            try:
                await self._client.set_typing(RoomID(chat_id), timeout=0)

            except Exception:
                pass

    async def _send_room_message(self, chat_id: str, msg_content: Dict[str, Any], txn_id: str):
        """Send one room message event with the given transaction id."""

        assert self._client is not None

        return await self._client.send_message_event(
            RoomID(chat_id),
            EventType.ROOM_MESSAGE,
            msg_content,
            txn_id=txn_id,
        )

    @staticmethod
    def _build_edit_content(formatted: str, new_content: Dict[str, Any], message_id: str) -> Dict[str, Any]:
        """Build an ``m.replace`` event content for a replacement body."""

        msg_content: Dict[str, Any] = {
            "msgtype": "m.text",
            "body": f"* {formatted}",
            "m.new_content": new_content,
        }

        if "m.mentions" in new_content:
            msg_content["m.mentions"] = new_content["m.mentions"]

        if "formatted_body" in new_content:
            msg_content["format"] = "org.matrix.custom.html"

            msg_content["formatted_body"] = f"* {new_content['formatted_body']}"

        msg_content["m.relates_to"] = {
            "rel_type": "m.replace",
            "event_id": message_id,
        }

        return msg_content

    async def edit_message(self, chat_id: str, message_id: str, content: str, *, finalize: bool = False) -> SendResult:
        """Edit an existing message using an ``m.replace`` relation.

        The replacement body and formatted body are prefixed with ``"* "`` so
        Matrix clients render them as an edit marker, and the new content's
        mentions and HTML format are carried over into the replacement event.
        Content longer than :attr:`max_message_length` is split: the first
        chunk replaces the original event and the remaining chunks are sent as
        follow-up messages so the full answer still arrives.

        Args:
            chat_id: Room containing the message.
            message_id: Event id of the message being replaced.
            content: New content.
            finalize: Accepted for interface compatibility; Matrix has no
                distinct stream-finalize frame, the replacement is final.

        Returns:
            A :class:`SendResult` for the edit event, with the last follow-up
            chunk id when the content was split.
        """

        if not self._client:
            return SendResult(success=False, error="Matrix client is not connected")

        formatted = self.format_message(content)

        chunks = self.truncate_message(formatted, self.max_message_length)

        first_chunk = chunks[0] if chunks else ""

        new_content = self._build_text_message_content(first_chunk)

        msg_content = self._build_edit_content(first_chunk, new_content, message_id)

        try:
            event_id = await asyncio.wait_for(
                self._send_room_message(chat_id, msg_content, f"encre-{uuid4().hex}"),
                timeout=45,
            )

            last_event_id = str(event_id)

            for chunk in chunks[1:]:
                follow_up = self._build_text_message_content(chunk)

                follow_id = await asyncio.wait_for(
                    self._send_room_message(chat_id, follow_up, f"encre-{uuid4().hex}"),
                    timeout=45,
                )

                last_event_id = str(follow_id)

            return SendResult(success=True, message_id=last_event_id)

        except Exception as exc:
            return SendResult(success=False, error=str(exc))

    async def _send_simple_message(
        self,
        chat_id: str,
        text: str,
        msgtype: str,
    ) -> SendResult:
        """Send a simple message (emote, notice) with optional HTML formatting.

        Args:
            chat_id: Room to send into.
            text: Message body.
            msgtype: Matrix message type, for example ``m.emote``.

        Returns:
            A :class:`SendResult`; failure when there is no client or no text.
        """

        if not self._client or not text:
            return SendResult(success=False, error="No client or empty text")

        msg_content = self._build_text_message_content(text, msgtype=msgtype)

        try:
            event_id = await asyncio.wait_for(
                self._send_room_message(chat_id, msg_content, f"encre-{uuid4().hex}"),
                timeout=45,
            )

            return SendResult(success=True, message_id=str(event_id))

        except Exception as exc:
            return SendResult(success=False, error=str(exc))
