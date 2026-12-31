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


"""Outbound messaging and media handling for the Microsoft Teams adapter."""


from typing import Any, Dict, Optional


from microsoft_teams.api import ConversationReference as ConversationReference

from microsoft_teams.api.activities.typing import TypingActivityInput


from microsoft_teams.api.models.invoke_response import AdaptiveCardInvokeResponse as AdaptiveCardInvokeResponse


from microsoft_teams.cards import AdaptiveCard, ExecuteAction, TextBlock


from encre.pluginapi.fs import read_bytes


from encre_agent.gateway.platforms.connector_common import (
    SMART_DENY_NOTICE,
    markdown_code_block,
    truncate_text_preview,
)

from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    SendResult,
)


logger = get_logger(__name__)


class _TeamsOutboundMixin:
    async def _send_card(self, chat_id: str, card: "AdaptiveCard") -> "Any":
        """Send an adaptive card to a conversation.

        A cached :class:`ConversationReference` is used when available,
        because a reference preserves the conversation type and is what the
        SDK needs to deliver a card to a channel or group chat.  Without
        one the card is sent by chat id, which is correct for personal
        chats.

        Args:
            chat_id: Conversation or chat identifier.
            card: The adaptive card to send.

        Returns:
            The SDK send result, or ``None`` when no app is available.
        """
        from microsoft_teams.api import MessageActivityInput

        conv_ref = self._conv_refs.get(chat_id)
        if conv_ref and self._app:
            activity = MessageActivityInput().add_card(card)
            return await self._app.activity_sender.send(activity, conv_ref)
        elif self._app:
            return await self._app.send(chat_id, card)
        return None

    def _exec_approval_connection_error(self) -> Optional[str]:
        return None if self._app else "Teams app not initialized"

    def _exec_approval_failure(self, exc: Exception) -> SendResult:
        logger.error("send_exec_approval failed: %s", exc, exc_info=True)
        return SendResult(success=False, error=str(exc), retryable=True)

    async def _send_exec_approval_prompt(
        self,
        *,
        chat_id: str,
        command: str,
        session_key: str,
        description: str,
        metadata: Optional[Dict[str, Any]],
        choices: list[str],
        allow_permanent: bool,
        smart_denied: bool,
    ) -> SendResult:
        """Send an adaptive card approval prompt with Allow and Deny buttons."""
        del metadata
        cmd_preview = truncate_text_preview(command, 2000)
        btn_data_base = {
            "session_key": session_key,
            "cmd": truncate_text_preview(command, 200),
            "desc": description,
        }

        action_specs = {
            "once": ("Allow Once", "approve_once", "positive"),
            "session": ("Allow Session", "approve_session", None),
            "always": ("Always Allow", "approve_always", None),
            "deny": ("Deny", "deny", "destructive"),
        }
        actions = []
        for key in choices:
            title, encre_action, style = action_specs[key]
            actions.append(
                ExecuteAction(
                    title=title,
                    verb="encre_approve",
                    data={**btn_data_base, "encre_action": encre_action},
                    style=style,
                )
            )
        body = [
            TextBlock(text="⚠️ Command Approval Required", wrap=True, weight="Bolder"),
            TextBlock(text=markdown_code_block(cmd_preview), wrap=True),
            TextBlock(text=f"Reason: {description}", wrap=True, isSubtle=True),
        ]
        if smart_denied:
            body.append(TextBlock(text=SMART_DENY_NOTICE, wrap=True))
        card = AdaptiveCard().with_version("1.4").with_body(body).with_actions(actions)

        result = await self._send_card(chat_id, card)
        message_id = getattr(result, "id", None) if result else None
        return SendResult(success=True, message_id=message_id)

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send agent output to ``chat_id``, chunked to the message limit.

        This is the method called by
        :class:`encre.gateway.stream_consumer.GatewayStreamConsumer`.  Content
        is markdown-formatted and chunked against
        :attr:`MAX_MESSAGE_LENGTH`, then each chunk is posted as a separate
        activity.

        Args:
            chat_id: Conversation or chat identifier.
            content: Agent output, still containing markdown.
            reply_to: Optional numeric message id to thread the reply
                under.  When threading fails the adapter falls back to a
                flat send rather than dropping the message.
            metadata: Accepted for contract parity; unused.

        Returns:
            A :class:`SendResult`; ``message_id`` is the id of the last
            chunk sent, since Teams assigns one id per activity.

        Raises:
            Nothing; a failed send is returned as a retryable failure.
        """
        if not self._app:
            return SendResult(success=False, error="Teams app not initialized")

        formatted = self.format_message(content)
        chunks = self.truncate_message(formatted)
        last_message_id = None

        for chunk in chunks:
            try:
                if reply_to and reply_to.isdigit() and reply_to != "0":
                    try:
                        result = await self._app.reply(chat_id, reply_to, chunk)
                    except Exception as reply_err:
                        # Group chats 400 on threaded sends; the Teams SDK
                        # doesn't expose typed HTTP errors, so fall back on
                        # any exception and log for diagnostics.
                        logger.debug(
                            "Teams reply() failed, falling back to flat send: %s",
                            reply_err,
                        )
                        result = await self._app.send(chat_id, chunk)
                else:
                    result = await self._app.send(chat_id, chunk)
                last_message_id = getattr(result, "id", None)
            except Exception as e:
                return SendResult(success=False, error=str(e), retryable=True)

        return SendResult(success=True, message_id=last_message_id)

    async def send_typing(self, chat_id: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Send a Teams typing indicator.

        Args:
            chat_id: Conversation or chat identifier.
            metadata: Accepted for contract parity; unused.

        Returns:
            Nothing.  A failed indicator is swallowed: a typing signal is a
            best-effort nicety and must never fail the caller's turn.
        """
        if not self._app:
            return
        try:
            await self._app.send(chat_id, TypingActivityInput())
        except Exception:
            pass

    async def _send_media_attachment(
        self,
        chat_id: str,
        source: str,
        default_mime: str,
        caption: Optional[str] = None,
        media_label: str = "media",
    ) -> SendResult:
        """Send any media file/URL as a Teams attachment.

        Remote ``http(s)://`` URLs are attached by reference; local paths
        (with optional ``file://`` prefix) are base64-encoded into a data
        URI. MIME type is guessed from the path/extension, falling back to
        ``default_mime``. Shared by send_image / send_video / send_voice /
        send_document so every media kind uses the same Attachment path.
        """
        if not self._app:
            return SendResult(success=False, error="Teams app not initialized")

        try:
            import base64
            import mimetypes
            from microsoft_teams.api import Attachment, MessageActivityInput

            if source.startswith("http://") or source.startswith("https://"):
                content_url = source
                mime_type = mimetypes.guess_type(source.split("?")[0])[0] or default_mime
            else:
                # Local path: inline the bytes as a base64 data URI so the
                # attachment carries no external URL.
                path = source.removeprefix("file://")
                mime_type = mimetypes.guess_type(path)[0] or default_mime
                content_url = f"data:{mime_type};base64,{base64.b64encode(read_bytes(path)).decode()}"

            attachment = Attachment(content_type=mime_type, content_url=content_url)
            activity = MessageActivityInput().add_attachments(attachment)
            if caption:
                activity = activity.add_text(caption)

            conv_ref = self._conv_refs.get(chat_id)
            if conv_ref:
                result = await self._app.activity_sender.send(activity, conv_ref)
            else:
                result = await self._app.send(chat_id, activity)

            return SendResult(success=True, message_id=getattr(result, "id", None))
        except Exception as e:
            logger.error("send_%s failed: %s", media_label, e, exc_info=True)
            return SendResult(success=False, error=str(e), retryable=True)

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image by URL or local path.

        Args:
            chat_id: Conversation or chat identifier.
            image_url: http(s) URL or local path.
            caption: Optional text accompanying the image.
            reply_to: Accepted for contract parity; unused.
            metadata: Accepted for contract parity; unused.

        Returns:
            A :class:`SendResult`.
        """
        return await self._send_media_attachment(
            chat_id=chat_id,
            source=image_url,
            default_mime="image/png",
            caption=caption,
            media_label="image",
        )

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send an image from a local file path.

        Thin wrapper over :meth:`send_image`, which already handles local
        paths by base64-encoding them into a data URI.

        Args:
            chat_id: Conversation or chat identifier.
            image_path: Local file path.
            caption: Optional accompanying text.
            reply_to: Accepted for contract parity; unused.
            **kwargs: Accepted and ignored.

        Returns:
            A :class:`SendResult`.
        """
        return await self.send_image(
            chat_id=chat_id,
            image_url=image_path,
            caption=caption,
            reply_to=reply_to,
        )

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send a video attachment.

        Args:
            chat_id: Conversation or chat identifier.
            video_path: http(s) URL or local path.
            caption: Optional accompanying text.
            reply_to: Accepted for contract parity; unused.
            metadata: Accepted for contract parity; unused.
            **kwargs: Accepted and ignored.

        Returns:
            A :class:`SendResult`.
        """
        return await self._send_media_attachment(
            chat_id=chat_id,
            source=video_path,
            default_mime="video/mp4",
            caption=caption,
            media_label="video",
        )

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send an audio attachment.

        Args:
            chat_id: Conversation or chat identifier.
            audio_path: http(s) URL or local path.
            caption: Optional accompanying text.
            reply_to: Accepted for contract parity; unused.
            metadata: Accepted for contract parity; unused.
            **kwargs: Accepted and ignored.

        Returns:
            A :class:`SendResult`.
        """
        return await self._send_media_attachment(
            chat_id=chat_id,
            source=audio_path,
            default_mime="audio/mpeg",
            caption=caption,
            media_label="voice",
        )

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send an arbitrary document attachment.

        Args:
            chat_id: Conversation or chat identifier.
            file_path: http(s) URL or local path.
            caption: Optional accompanying text.
            file_name: Accepted for contract parity; the real name comes
                from the source path or URL.
            reply_to: Accepted for contract parity; unused.
            metadata: Accepted for contract parity; unused.
            **kwargs: Accepted and ignored.

        Returns:
            A :class:`SendResult`.
        """
        return await self._send_media_attachment(
            chat_id=chat_id,
            source=file_path,
            default_mime="application/octet-stream",
            caption=caption,
            media_label="document",
        )

    async def get_chat_info(self, chat_id: str) -> dict:
        """Return a minimal chat descriptor.

        The adapter does not cache conversation metadata beyond the reference
        map, so the identifier is echoed back with an unknown type.

        Args:
            chat_id: Conversation or chat identifier.

        Returns:
            Dict with ``name``, ``type`` and ``chat_id``.
        """
        return {"name": chat_id, "type": "unknown", "chat_id": chat_id}
