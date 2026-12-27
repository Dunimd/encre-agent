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

import logging

"""Inbound activity handling for the Microsoft Teams adapter."""

import os
import httpx
from microsoft_teams.apps import ActivityContext
from microsoft_teams.api import MessageActivity, ConversationReference as ConversationReference
from microsoft_teams.api.activities.invoke.adaptive_card import AdaptiveCardInvokeActivity
from microsoft_teams.api.models.adaptive_card import (
    AdaptiveCardActionCardResponse,
    AdaptiveCardActionMessageResponse,
)
from microsoft_teams.api.models.invoke_response import InvokeResponse, AdaptiveCardInvokeResponse as AdaptiveCardInvokeResponse
from microsoft_teams.cards import AdaptiveCard, TextBlock
from encre_agent.gateway.platforms.connector_common import (
    is_csv_entry_allowed,
    markdown_code_block,
    map_approval_action,
)

from encre.pluginapi.gateway import (
    MessageEvent,
    MessageType,
    cache_image_from_url,
    cache_media_bytes,
)


logger = logging.getLogger(__name__)


class _TeamsInboundMixin:
    async def _fetch_attachment_bytes(self, url: str, timeout: float = 30.0) -> bytes:
        """Download attachment bytes with SSRF protection.

        Teams file attachments carry pre-authenticated SharePoint download
        URLs (no extra auth header needed). Validates the URL against the
        SSRF guard and follows redirects through the shared redirect guard,
        matching the cache_*_from_url helpers in encre.gateway.platforms.base.
        """
        from encre.pluginapi.web import is_safe_url
        from encre.pluginapi.gateway import ssrf_redirect_guard

        if not is_safe_url(url):
            raise ValueError("Blocked unsafe attachment URL (SSRF protection)")

        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            event_hooks={"response": [ssrf_redirect_guard]},
        ) as client:
            response = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; EncreAgent/1.0)"},
            )
            response.raise_for_status()
            return response.content

    async def _on_message(self, ctx: ActivityContext[MessageActivity]) -> None:
        """Normalise one inbound Teams message into a gateway event.

        Runs the self-message and duplicate filters, caches the conversation
        reference for proactive sends, strips @mention markup, maps the
        Bot Framework conversation type onto the gateway's chat types, and
        downloads attachments into the gateway media cache.

        Args:
            ctx: The SDK activity context for a ``MessageActivity``.

        Returns:
            Nothing; the normalised event is handed to
            :meth:`encre.gateway.platforms.base.BasePlatformAdapter.handle_message`.
        """
        activity = ctx.activity

        # Self-message filter
        bot_id = self._app.id if self._app else None
        if bot_id and getattr(activity.from_, "id", None) == bot_id:
            return

        # Deduplication
        msg_id = getattr(activity, "id", None)
        if msg_id and self._dedup.is_duplicate(msg_id):
            return

        # Cache the conversation reference for proactive sends (approval cards, etc.)
        conv_id = getattr(activity.conversation, "id", None)
        if conv_id:
            self._conv_refs[conv_id] = ctx.conversation_ref

        # Extract the message body, then strip bot @mentions.
        text = ""
        if hasattr(activity, "text") and activity.text:
            text = activity.text
        # Strip <at>BotName</at> HTML tags that Teams prepends for @mentions
        if "<at>" in text:
            import re

            text = re.sub(r"<at>[^<]*</at>\s*", "", text).strip()

        # Determine chat type from conversation
        conv = activity.conversation
        conv_type = getattr(conv, "conversation_type", None) or ""
        if conv_type == "personal":
            chat_type = "dm"
        elif conv_type == "groupChat":
            chat_type = "group"
        elif conv_type == "channel":
            chat_type = "channel"
        else:
            chat_type = "dm"

        # Build source
        from_account = activity.from_
        user_id = getattr(from_account, "aad_object_id", None) or getattr(from_account, "id", "")
        user_name = getattr(from_account, "name", None) or ""

        source = self.build_source(
            chat_id=conv.id,
            chat_name=getattr(conv, "name", None) or "",
            chat_type=chat_type,
            user_id=str(user_id),
            user_name=user_name,
            guild_id=getattr(conv, "tenant_id", None) or self._tenant_id,
        )

        # Handle attachments (images, documents, video, audio)
        media_urls = []
        media_types = []
        media_kinds = []
        for att in getattr(activity, "attachments", None) or []:
            content_url = getattr(att, "content_url", None)
            content_type = (getattr(att, "content_type", None) or "").lower()
            att_name = getattr(att, "name", None) or ""

            # Skip non-file payloads: Teams mirrors the message body as a
            # text/html attachment on every message, and adaptive/hero cards
            # arrive as application/vnd.microsoft.card.* attachments.
            if content_type in ("text/html", "text/plain") and not content_url:
                continue
            if content_type.startswith("application/vnd.microsoft.card"):
                continue

            if content_type == "application/vnd.microsoft.teams.file.download.info":
                # File consent-free download: content carries a pre-authed
                # SharePoint downloadUrl plus the real file type.
                content = getattr(att, "content", None)
                if not isinstance(content, dict):
                    content = getattr(content, "__dict__", None) or {}
                download_url = content.get("downloadUrl") or content.get("download_url")
                file_type = (content.get("fileType") or content.get("file_type") or "").lstrip(".")
                if not download_url:
                    continue
                filename = att_name or (f"document.{file_type}" if file_type else "document")
                try:
                    data = await self._fetch_attachment_bytes(download_url)
                    cached = cache_media_bytes(data, filename=filename, mime_type="")
                    if cached:
                        media_urls.append(cached.path)
                        media_types.append(cached.media_type)
                        media_kinds.append(cached.kind)
                    else:
                        logger.warning(
                            "[teams] Unsupported document type for attachment '%s', skipping",
                            filename,
                        )
                except Exception as e:
                    logger.warning("[teams] Failed to cache file attachment '%s': %s", filename, e)
                continue

            if content_url and content_type.startswith("image/"):
                try:
                    cached = await cache_image_from_url(content_url)
                    if cached:
                        media_urls.append(cached)
                        media_types.append(content_type)
                        media_kinds.append("image")
                except Exception as e:
                    logger.warning("[teams] Failed to cache image attachment: %s", e)
                continue

            if content_url:
                # Direct-URL non-image attachment (video/audio/document).
                try:
                    data = await self._fetch_attachment_bytes(content_url)
                    cached = cache_media_bytes(data, filename=att_name, mime_type=content_type)
                    if cached:
                        media_urls.append(cached.path)
                        media_types.append(cached.media_type)
                        media_kinds.append(cached.kind)
                except Exception as e:
                    logger.warning(
                        "[teams] Failed to cache attachment '%s' (%s): %s",
                        att_name or content_url,
                        content_type,
                        e,
                    )

        # Classification precedence: DOCUMENT beats PHOTO, VIDEO and AUDIO
        # for mixed attachments.  run.py's image handling keys off the
        # per-path image/* mime types regardless of message_type, but
        # document-context injection gates strictly on MessageType.DOCUMENT
        # (same precedence as Email/Signal, PR #44695).
        if "document" in media_kinds:
            msg_type = MessageType.DOCUMENT
        elif "image" in media_kinds:
            msg_type = MessageType.PHOTO
        elif "video" in media_kinds:
            msg_type = MessageType.VIDEO
        elif "audio" in media_kinds:
            msg_type = MessageType.AUDIO
        else:
            msg_type = MessageType.TEXT

        event = MessageEvent(
            text=text,
            source=source,
            message_type=msg_type,
            media_urls=media_urls,
            media_types=media_types,
            message_id=msg_id,
        )
        await self.handle_message(event)

    async def _on_card_action(
        self, ctx: "ActivityContext[AdaptiveCardInvokeActivity]"
    ) -> "InvokeResponse[AdaptiveCardActionMessageResponse]":
        """Resolve one adaptive card approval button click.

        Validates the action payload, enforces the allowlist, resolves the
        gateway approval, and returns a card describing the outcome so the
        clicker sees the result in the same conversation.

        Args:
            ctx: The SDK activity context for an
                ``AdaptiveCardInvokeActivity``.

        Returns:
            An ``InvokeResponse`` carrying an adaptive card or a plain
            message describing what happened.
        """
        action = ctx.activity.value.action
        data = action.data or {}
        encre_action = data.get("encre_action", "")
        session_key = data.get("session_key", "")

        if not encre_action or not session_key:
            return InvokeResponse(
                status=200,
                body=AdaptiveCardActionMessageResponse(value="Unknown action."),
            )

        # Only authorized users may click approval buttons.  Default deny:
        # require either TEAMS_ALLOWED_USERS or an explicit
        # TEAMS_ALLOW_ALL_USERS=true opt-in.  Without one of those set the
        # bot would treat every clicker as authorized, meaning any Teams
        # user who could message the bot could approve dangerous commands.
        allowed_csv = os.getenv("TEAMS_ALLOWED_USERS", "").strip()
        allow_all = os.getenv("TEAMS_ALLOW_ALL_USERS", "").strip().lower() in {"1", "true", "yes"}

        if not allow_all:
            if not allowed_csv:
                logger.warning(
                    "[teams] card action rejected: TEAMS_ALLOWED_USERS not configured and TEAMS_ALLOW_ALL_USERS not set —default deny"
                )
                return InvokeResponse(
                    status=200,
                    body=AdaptiveCardActionMessageResponse(value="⚠️ Approval buttons require TEAMS_ALLOWED_USERS to be configured."),
                )
            from_account = ctx.activity.from_
            clicker_id = getattr(from_account, "aad_object_id", None) or getattr(from_account, "id", "")
            if not is_csv_entry_allowed(allowed_csv, clicker_id):
                logger.warning("[teams] Unauthorized card action by %s —ignoring", clicker_id)
                return InvokeResponse(
                    status=200,
                    body=AdaptiveCardActionMessageResponse(value="⚠️ Not authorized."),
                )

        choice = map_approval_action(encre_action)
        if not choice:
            return InvokeResponse(
                status=200,
                body=AdaptiveCardActionMessageResponse(value="Unknown action."),
            )

        if not self.has_pending_exec_approval(session_key):
            return InvokeResponse(
                status=200,
                body=AdaptiveCardActionCardResponse(
                    value=AdaptiveCard()
                    .with_version("1.4")
                    .with_body([TextBlock(text="⚠️ Approval already resolved or expired.", wrap=True)])
                ),
            )

        self.resolve_exec_approval(session_key, choice)

        label_map = {
            "once": "✅Allowed (once)",
            "session": "✅Allowed (session)",
            "always": "✅Always allowed",
            "deny": "❌Denied",
        }
        cmd = data.get("cmd", "")
        desc = data.get("desc", "")
        body = []
        if cmd:
            body.append(TextBlock(text="⚠️ Command Approval Required", wrap=True, weight="Bolder"))
            body.append(TextBlock(text=markdown_code_block(cmd), wrap=True))
        if desc:
            body.append(TextBlock(text=f"Reason: {desc}", wrap=True, isSubtle=True))
        body.append(TextBlock(text=label_map[choice], wrap=True, weight="Bolder"))

        return InvokeResponse(
            status=200,
            body=AdaptiveCardActionCardResponse(value=AdaptiveCard().with_version("1.4").with_body(body)),
        )
