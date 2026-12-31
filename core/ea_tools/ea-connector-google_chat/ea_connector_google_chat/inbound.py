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

"""Inbound event parsing, Pub/Sub callback, and HTTP callback mixin."""

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from encre.pluginapi.gateway import MessageEvent, MessageType

from .auth import _verify_google_id_token
from .common import _mime_for_message_type, _redact_sensitive, logger


def _space_name_from_message_name(message_name: str) -> str:
    """Derive ``spaces/{space}`` from a ``spaces/{space}/messages/{message}`` name."""
    if not message_name:
        return ""
    head, sep, _tail = message_name.partition("/messages/")
    if sep and head.startswith("spaces/"):
        return head
    return ""


def _normalize_space(space: Dict[str, Any], msg: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure the space dict carries a name, deriving it from the message if needed."""
    if space.get("name"):
        return space
    derived = _space_name_from_message_name(str(msg.get("name") or ""))
    if derived:
        enriched = dict(space)
        enriched["name"] = derived
        return enriched
    return space


class _GoogleChatInboundMixin:
    """Inbound envelope handling for Pub/Sub and HTTP callback transports."""

    @staticmethod
    def _extract_message_payload(envelope: Dict[str, Any], ce_type: str = "") -> Optional[Tuple[Dict[str, Any], Dict[str, Any], str]]:
        """Detect the Pub/Sub envelope format and return ``(message, space, format_name)``.

        Three envelope shapes are accepted. Returns ``None`` when the
        envelope is unrecognised, is a non-MESSAGE event, or otherwise
        should be silently dropped.

        Format 1 -- Workspace Add-ons (canonical, ce-type-driven)::

            {"chat": {"messagePayload": {"message": {...}, "space": {...}}}}

        Format 2 -- Native Chat API Pub/Sub / Workspace Events CloudEvent::

            {"type": "MESSAGE", "message": {...}, "space": {...}}

        Format 3 -- Relay / flat (a custom Cloud Run relay that flattens the
        Chat event into top-level fields)::

            {"event_type": "MESSAGE", "sender_email": "...", "text": "...",
             "space_name": "spaces/X", "thread_name": "spaces/X/threads/Y",
             "message_name": "spaces/X/messages/M.M"}
        """
        # Format 1: Workspace Add-ons. The chat block carries one of
        # messagePayload / membershipPayload / cardClickedPayload depending
        # on the ce-type.
        chat_block = envelope.get("chat") or {}
        msg_payload_wrapper = chat_block.get("messagePayload") if chat_block else None
        if msg_payload_wrapper:
            msg = msg_payload_wrapper.get("message") or {}
            space = msg_payload_wrapper.get("space") or msg.get("space") or {}
            return msg, _normalize_space(space, msg), "workspace_addons"

        # Format 2: Native Chat API Pub/Sub Event (``type`` + ``message``) or
        # Google Workspace Events CloudEvent data (``{"message": {...}}`` with
        # ce-type ``google.workspace.chat.message.v1.created`` and no ``type``
        # field). Only message events reach this branch.
        if isinstance(envelope.get("message"), dict):
            event_type = str(envelope.get("type") or "").upper()
            if event_type and event_type != "MESSAGE":
                return None
            msg = envelope["message"]
            space = envelope.get("space") or msg.get("space") or {}
            return msg, _normalize_space(space, msg), "native_chat_api"

        # Format 3: Relay / flat. A relay such as a Cloud Run function
        # typically forwards Chat events in this flattened shape so the bot
        # can run without direct GCP credentials.
        if "event_type" in envelope or "sender_email" in envelope:
            if envelope.get("event_type", "MESSAGE") != "MESSAGE":
                return None
            sender_email = (envelope.get("sender_email") or "").strip()
            sender_display = envelope.get("sender_display_name") or sender_email or "Unknown"
            # Relay envelopes carry no Chat resource name for the sender, so
            # derive a stable surrogate from the email: dedup keys and session
            # ids then stay deterministic across redelivery.
            sender_name_surrogate = "users/relay-" + (sender_email or "unknown").replace("@", "_at_").replace(".", "_")
            text = envelope.get("text", "") or ""
            # Trust the relay's declared sender_type when present, so the
            # downstream BOT self-filter (sender_type == "BOT") fires for
            # bot-originated messages that the relay forwards.
            sender_type_raw = envelope.get("sender_type") or "HUMAN"
            sender_type = str(sender_type_raw).strip().upper() or "HUMAN"
            if sender_type not in {"HUMAN", "BOT"}:
                sender_type = "HUMAN"
            msg: Dict[str, Any] = {
                "name": envelope.get("message_name", "") or "",
                "sender": {
                    "name": sender_name_surrogate,
                    "email": sender_email,
                    "displayName": sender_display,
                    "type": sender_type,
                },
                "text": text,
                "argumentText": text,
            }
            thread_name = envelope.get("thread_name") or ""
            if thread_name:
                msg["thread"] = {"name": thread_name}
            space = {
                "name": envelope.get("space_name", "") or "",
                "spaceType": envelope.get("space_type", "SPACE"),
            }
            return msg, _normalize_space(space, msg), "relay_flat"

        return None

    def _on_pubsub_message(self, message: Any) -> None:
        """Pub/Sub callback -- parse the envelope and hand it to the asyncio loop.

        Runs on a Pub/Sub SubscriberClient worker thread, NOT the event loop.
        It must never block and never raise: an exception out of this
        callback nacks the message and triggers infinite redelivery.
        """
        if self._shutting_down:
            message.nack()
            return
        try:
            envelope = json.loads(message.data.decode("utf-8"))
        except Exception:
            logger.exception("Could not parse Pub/Sub envelope")
            message.ack()
            return

        attrs = dict(getattr(message, "attributes", {}) or {})
        ce_type = attrs.get("ce-type") or ""
        logger.debug(
            "Envelope keys=%s, ce-type=%s",
            list(envelope.keys()),
            ce_type,
        )
        if os.getenv("GOOGLE_CHAT_DEBUG_RAW"):
            # Dangerous flag: the dump contains message text and sender
            # emails, so the dump is always redacted and gated at DEBUG.
            logger.debug("RAW envelope (redacted): %s", _redact_sensitive(json.dumps(envelope))[:2000])

        try:
            chat_block = envelope.get("chat") or {}
            native_type = str(envelope.get("type") or "").upper()

            # --- Native Chat API space-lifecycle / interaction events ---
            if native_type in {"ADDED_TO_SPACE", "REMOVED_FROM_SPACE"}:
                space = envelope.get("space") or {}
                logger.info("%s %s", native_type, space.get("name", "?"))
                message.ack()
                return
            if native_type == "CARD_CLICKED":
                logger.info("Card/widget event ack'd (v2 feature, deferred)")
                message.ack()
                return

            # --- Membership (space add/remove) events ---
            if "membership" in ce_type or "MEMBERSHIP" in ce_type:
                mpl = chat_block.get("membershipPayload") or envelope.get("membershipPayload") or {}
                space = mpl.get("space") or envelope.get("space") or {}
                membership = mpl.get("membership") or envelope.get("membership") or {}
                if "created" in ce_type:
                    # ADDED_TO_SPACE for this bot -- resolve our own user_id.
                    member = membership.get("member") or {}
                    if member.get("type") == "BOT" and not self._bot_user_id:
                        name = member.get("name")
                        if name:
                            self._bot_user_id = name
                            self._save_cached_bot_id(name)
                    logger.info("ADDED_TO_SPACE %s", space.get("name", "?"))
                else:
                    logger.info("REMOVED_FROM_SPACE %s", space.get("name", "?"))
                message.ack()
                return

            # --- Card / widget click events (v2 follow-up) ---
            if "widget" in ce_type or "card" in ce_type.lower():
                logger.info("Card/widget event ack'd (v2 feature, deferred)")
                message.ack()
                return

            # --- Message events: extract the payload and dispatch it ---
            extracted = self._extract_message_payload(envelope, ce_type)
            if extracted is None:
                logger.debug(
                    "Envelope did not match a known message format; ce-type=%s, keys=%s", ce_type, list(envelope.keys())
                )
                message.ack()
                return

            msg, space, _fmt = extracted
            sender = msg.get("sender") or {}
            sender_type = sender.get("type") or ""

            # Self-filter: drop messages originating from a bot (our own
            # replies and other bots' traffic).
            if sender_type == "BOT":
                message.ack()
                return

            # Dedup guard -- Pub/Sub delivery is at-least-once.
            msg_name = msg.get("name") or ""
            space_name = str(space.get("name") or "")
            if msg_name and self._dedup.is_duplicate(space_name, msg_name):
                logger.debug("Dedup drop for %s", msg_name)
                message.ack()
                return

            # Attach the parent-level space to the message dict so
            # _build_message_event can always find it.
            msg_with_space = dict(msg)
            if "space" not in msg_with_space and space:
                msg_with_space["space"] = space

            # Add a synthetic top-level "space" field to the envelope so the
            # dispatch path sees one consistent shape regardless of format.
            enriched_env = dict(envelope)
            if "space" not in enriched_env and space:
                enriched_env["space"] = space

            if not self._submit_on_loop(self._dispatch_message(msg_with_space, enriched_env)):
                message.nack()
                return
            message.ack()
        except Exception:
            logger.exception("Error in _on_pubsub_message")
            try:
                message.ack()
            except Exception:
                pass

    async def dispatch_http_event(self, envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Handle one inbound Chat event delivered over an HTTP callback.

        Returns ``{}`` so the HTTP responder replies ``204 No Content``.
        """
        native_type = str(envelope.get("type") or "").upper()
        if native_type in {"ADDED_TO_SPACE", "REMOVED_FROM_SPACE", "CARD_CLICKED"}:
            return {}
        extracted = self._extract_message_payload(envelope)
        if extracted is None:
            return {}

        msg, space, _fmt = extracted
        sender = msg.get("sender") or {}
        if sender.get("type") == "BOT":
            return {}

        msg_name = msg.get("name") or ""
        space_name = str(space.get("name") or "")
        if msg_name and self._dedup.is_duplicate(space_name, msg_name):
            return {}

        msg_with_space = dict(msg)
        if "space" not in msg_with_space and space:
            msg_with_space["space"] = space

        enriched_env = dict(envelope)
        if "space" not in enriched_env and space:
            enriched_env["space"] = space

        await self._dispatch_message(msg_with_space, enriched_env)
        return {}

    def verify_http_event_request(self, auth_header: str) -> Tuple[bool, str]:
        """Authenticate an inbound HTTP webhook by its Google bearer token.

        Returns:
            ``(True, "")`` when the token is valid and the identity is
            allowlisted, otherwise ``(False, <reason_code>)``.
        """
        if not self._http_events_audience or not self._http_events_service_account_email:
            return False, "google_chat_http_events_not_configured"

        if not auth_header.startswith("Bearer "):
            return False, "missing_google_bearer"

        token = auth_header[7:].strip()
        if not token:
            return False, "missing_google_bearer"

        try:
            claims = _verify_google_id_token(token, self._http_events_audience)
        except Exception as exc:
            logger.warning(
                "HTTP event bearer verification failed: %s",
                _redact_sensitive(str(exc)),
            )
            return False, "invalid_google_bearer"

        expected = {item.strip().lower() for item in self._http_events_service_account_email.split(",") if item.strip()}
        claim_email = str(claims.get("email") or "").strip().lower()
        if not claim_email or claim_email not in expected:
            return False, "unexpected_google_bearer_identity"

        return True, ""

    async def _dispatch_message(self, msg: Dict[str, Any], envelope: Dict[str, Any]) -> None:
        """Translate a Chat message payload into a MessageEvent and hand it off.

        Intercepts the ``/setup-files`` admin command BEFORE the agent sees
        it, because that is a bot-local OAuth setup flow rather than a prompt.
        """
        try:
            event = await self._build_message_event(msg, envelope)
            if event is None:
                return

            # Short-circuit /setup-files ahead of the agent dispatch.
            text = (event.text or "").strip()
            if text.startswith("/setup-files") and event.source is not None:
                sender_email = event.source.user_id_alt if event.source and event.source.user_id_alt else None
                handled = await self._handle_setup_files_command(
                    chat_id=event.source.chat_id,
                    thread_id=event.source.thread_id,
                    raw_text=text,
                    sender_email=sender_email,
                )
                if handled:
                    return

            await self.handle_message(event)
        except Exception:
            logger.exception("_dispatch_message failed")

    async def _build_message_event(self, msg: Dict[str, Any], envelope: Dict[str, Any]) -> Optional[MessageEvent]:
        """Parse a Chat API message into an Encre MessageEvent."""
        space = envelope.get("space") or msg.get("space") or {}
        space = _normalize_space(space, msg)
        space_name = space.get("name") or ""  # "spaces/XXX"
        if not space_name:
            logger.warning("Dropping inbound message without a space resource name")
            return None
        space_type = (space.get("type") or space.get("spaceType") or "").upper()
        thread = msg.get("thread") or {}
        thread_name = thread.get("name") or None
        sender = msg.get("sender") or {}
        sender_name = sender.get("name") or ""
        sender_display = sender.get("displayName") or sender.get("email") or sender_name
        sender_email = sender.get("email") or ""

        # Remember the asker's email per chat_id so _send_file can pick the
        # correct per-user OAuth token when the agent later wants to send an
        # attachment in this conversation.
        if sender_email and space_name:
            self._last_sender_by_chat[space_name] = sender_email.strip().lower()

        chat_type = "dm" if space_type in {"DIRECT_MESSAGE", "DM"} else "group"
        text = msg.get("argumentText") or msg.get("text") or ""
        text = text.strip()

        # Slash command: emit MessageType.COMMAND with normalised text.
        slash = msg.get("slashCommand") or {}
        is_slash = bool(slash)
        if is_slash:
            command_id = str(slash.get("commandId") or "")
            if command_id and not text.startswith("/"):
                text = f"/cmd_{command_id} {text}".strip()

        # Attachments: download each one and cache it locally.
        media_urls: List[str] = []
        media_types: List[str] = []
        message_type = MessageType.TEXT
        attachments = msg.get("attachment") or []
        for att in attachments:
            try:
                local_path, mime = await self._download_attachment(att)
            except Exception:
                logger.exception("attachment download failed")
                continue
            if not local_path:
                continue
            media_urls.append(local_path)
            media_types.append(mime or "application/octet-stream")
            if message_type == MessageType.TEXT and not text:
                message_type = _mime_for_message_type(mime or "")

        if is_slash:
            message_type = MessageType.COMMAND

        # Increment the persistent inbound count for this thread. The
        # PRE-increment value drives the main-flow vs side-thread heuristic.
        prev_thread_count = 0
        if thread_name and space_name:
            prev_thread_count = self._thread_count_store.incr(space_name, thread_name)

        # Session-thread + outbound-thread routing for DMs vs groups.
        if chat_type == "dm":
            is_side_thread = prev_thread_count > 0
            session_thread_id = thread_name if is_side_thread else None
            if thread_name and space_name and is_side_thread:
                self._last_inbound_thread[space_name] = thread_name
            elif space_name:
                self._last_inbound_thread.pop(space_name, None)
        else:
            session_thread_id = thread_name
            if thread_name and space_name:
                self._last_inbound_thread[space_name] = thread_name

        source = self.build_source(
            chat_id=space_name,
            chat_name=space.get("displayName") or space.get("name") or "",
            chat_type=chat_type,
            # ``user_id`` is the canonical identity used by allowlists, session keys,
            # and audit. Operators configure ``GOOGLE_CHAT_ALLOWED_USERS`` with email
            # addresses, so the email is the natural canonical id.
            user_id=(sender_email or sender_name),
            user_name=sender_display,
            thread_id=session_thread_id,
            user_id_alt=(sender_name or None),
        )
        return MessageEvent(
            text=text,
            message_type=message_type,
            source=source,
            raw_message=msg,
            message_id=msg.get("name") or None,
            media_urls=media_urls,
            media_types=media_types,
        )
