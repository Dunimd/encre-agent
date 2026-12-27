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
Matrix inbound event handling: room messages, media, invites and joins.

"""

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict

from mautrix.crypto.attachments import decrypt_attachment
from mautrix.types import (
    ContentURI,
    RoomID,
)

from encre.pluginapi.gateway import (
    MessageEvent,
    MessageType,
)


logger = logging.getLogger(__name__)

from .common import (
    _STARTUP_GRACE_SECONDS,
    _looks_like_matrix_image_filename,
    _matrix_event_timestamp_seconds,
)
from .rendering import _normalize_matrix_bang_command


class _MatrixInboundMixin:
    """Inbound room events, media messages, invites and text batch dispatch."""

    async def _on_room_message(self, event: Any) -> None:
        """Handle an inbound room message event (text or media).

        Applies, in order: self-sender filtering, system/bridge sender filtering,
        configured user ignore patterns, the room allowlist, event-id
        deduplication, and the startup grace window, then dispatches on msgtype.

        Args:
            event: Matrix room message event delivered by the sync loop.
        """

        room_id = str(getattr(event, "room_id", ""))

        sender = str(getattr(event, "sender", ""))

        # Confirm at DEBUG level that inbound events reach the handler at all;
        # the first check when the bot appears to be silent.

        logger.debug(
            "Matrix: callback fired —event %s from %s in %s",
            getattr(event, "event_id", "?"),
            sender,
            room_id,
        )

        # Drop our own messages; the test is case-insensitive and also fires
        # while our own user_id is still unresolved (see _is_self_sender).

        if self._is_self_sender(sender):
            return

        # Never let appservice, bridge, or system identities trigger pairing;
        # once such a user is paired, every message it relays would loop back as
        # an authorized user message.

        if self._is_system_or_bridge_sender(sender):
            logger.debug(
                "Matrix: ignoring system/bridge sender %s in %s",
                sender,
                room_id,
            )

            return

        if self._matches_ignored_user_pattern(sender):
            logger.debug(
                "Matrix: ignoring sender %s in %s due to configured ignore pattern",
                sender,
                room_id,
            )

            return

        if not await self._is_allowed_matrix_room_event(room_id):
            logger.info(
                "Matrix: ignoring message from unauthorized room %s",
                room_id,
            )

            return

        # Drop events already handled, keyed by event id.

        event_id = str(getattr(event, "event_id", ""))

        if self._is_duplicate_event(event_id):
            return

        # Discard messages older than the startup grace window, which filters
        # the historical backlog replayed by the initial sync.

        event_ts = _matrix_event_timestamp_seconds(event)

        if event_ts and event_ts < self._startup_ts - _STARTUP_GRACE_SECONDS:
            # Drops that happen well after startup are the signature of a host
            # clock set ahead of real time: every live event then looks "older
            # than startup". Warn once so the operator can fix NTP rather than
            # chasing a silent bot.
            #
            # Backfill (legitimately old events from a freshly joined room) is
            # excluded by requiring both that we are more than 30s past startup
            # (the initial-sync replay window has closed) and that the skew is
            # *consistent* across consecutive drops. A constant offset is the
            # fingerprint of clock skew; a freshly invited room can deliver events
            # spanning hours or days, and those varying skews reset the counter.

            if not self._clock_skew_warned and (time.time() - self._startup_ts > 30):
                skew = self._startup_ts - event_ts

                # Malformed events with negative or absurdly large skews are
                # ignored so they cannot trip the heuristic.

                if 5 < skew < 86400:
                    if self._late_grace_drops == 0:
                        self._late_grace_skew = skew

                        self._late_grace_drops = 1

                    elif abs(skew - self._late_grace_skew) < 60:
                        # A steady offset matching the first sample points to real clock skew.

                        self._late_grace_drops += 1

                    else:
                        # Varying offset is characteristic of backfill; restart sampling.

                        self._late_grace_skew = skew

                        self._late_grace_drops = 1

                    if self._late_grace_drops >= 3:
                        logger.warning(
                            "Matrix: dropped %d consecutive live events as "
                            "'too old' more than 30s after startup (skew "
                            "—%.0fs). The host system clock is likely set "
                            "ahead of real time, which causes the startup "
                            "grace filter to silently discard every incoming "
                            "message. Run `timedatectl set-ntp true` (or "
                            "sync NTP) and restart the bot.",
                            self._late_grace_drops,
                            skew,
                        )

                        self._clock_skew_warned = True

            return

        # Pull the event body out of the content payload.

        content = getattr(event, "content", None)

        if content is None:
            return

        # Read the msgtype from the content object or from a raw dict.

        if hasattr(content, "msgtype"):
            msgtype = str(content.msgtype)

        elif isinstance(content, dict):
            msgtype = content.get("msgtype", "")

        else:
            msgtype = ""

        # Normalise content into a dict for relation and thread extraction.

        if isinstance(content, dict):
            source_content = content

        elif hasattr(content, "serialize"):
            source_content = content.serialize()

        else:
            source_content = {}

        relates_to = source_content.get("m.relates_to", {})

        # Ignore message edits, which arrive as m.replace relations.

        if relates_to.get("rel_type") == "m.replace":
            return

        # m.notice is the conventional msgtype for bot replies, so processing
        # it would create a bot-to-bot loop; it is skipped unless explicitly enabled.

        if msgtype == "m.notice" and not self._process_notices:
            return

        # Route to the media or text handler based on msgtype.

        media_msgtypes = ("m.image", "m.audio", "m.video", "m.file")

        if msgtype in media_msgtypes:
            await self._handle_media_message(room_id, sender, event_id, event_ts, source_content, relates_to, msgtype)

        elif msgtype in ("m.text", "m.notice"):
            await self._handle_text_message(room_id, sender, event_id, event_ts, source_content, relates_to)

    async def _handle_text_message(
        self,
        room_id: str,
        sender: str,
        event_id: str,
        event_ts: float,
        source_content: dict,
        relates_to: dict,
    ) -> None:
        """Process an inbound text message event.

        Normalises ``!command`` text, applies mention and thread gating, strips
        the reply fallback, and either batches the event for delivery or handles
        it immediately.

        Args:
            room_id: Room the message arrived in.
            sender: Sender user id.
            event_id: Event id of the inbound message.
            event_ts: Event timestamp in seconds, used for batching.
            source_content: Content dict of the event.
            relates_to: The ``m.relates_to`` relation, if any.
        """

        body = source_content.get("body", "") or ""

        if not body:
            return

        body = _normalize_matrix_bang_command(body)

        ctx = await self._resolve_message_context(
            room_id,
            sender,
            event_id,
            body,
            source_content,
            relates_to,
        )

        if ctx is None:
            return

        body, is_dm, chat_type, thread_id, display_name, source = ctx

        # Detect a reply-to relation.

        reply_to = None

        in_reply_to = relates_to.get("m.in_reply_to", {})

        if in_reply_to:
            reply_to = in_reply_to.get("event_id")

        # Remove the quoted-reply fallback lines from the body.

        if reply_to and body.startswith("> "):
            lines = body.split("\n")

            stripped = []

            past_fallback = False

            for line in lines:
                if not past_fallback:
                    if line.startswith("> ") or line == ">":
                        continue

                    if line == "":
                        past_fallback = True

                        continue

                    past_fallback = True

                stripped.append(line)

            body = "\n".join(stripped) if stripped else body

        # Run bang normalisation again after reply-fallback stripping so that a
        # quoted reply whose real content is a bang command (for example
        # ``> quoted\n\n!model``) is still recognised as a command, just like a
        # leading ``/command`` would be.

        body = _normalize_matrix_bang_command(body)

        msg_type = MessageType.TEXT

        if body.startswith("/"):
            msg_type = MessageType.COMMAND

        msg_event = MessageEvent(
            text=body,
            message_type=msg_type,
            source=source,
            raw_message=source_content,
            message_id=event_id,
            reply_to_message_id=reply_to,
        )

        if msg_type == MessageType.TEXT and self._text_batch_delay_seconds > 0:
            self._enqueue_text_event(msg_event)

        else:
            await self.handle_message(msg_event)

    async def _handle_media_message(
        self,
        room_id: str,
        sender: str,
        event_id: str,
        event_ts: float,
        source_content: dict,
        relates_to: dict,
        msgtype: str,
    ) -> None:
        """Process an inbound media message event (image, audio, video, file).

        Rejects non-MXC URLs and oversized payloads, resolves the HTTP URL,
        caches the media locally when downstream tools need a real file path,
        and hands the result to :meth:`_resolve_message_context`.

        Args:
            room_id: Room the message arrived in.
            sender: Sender user id.
            event_id: Event id of the inbound message.
            event_ts: Event timestamp in seconds.
            source_content: Content dict of the event.
            relates_to: The ``m.relates_to`` relation, if any.
            msgtype: Matrix message type (``m.image``, ``m.audio``, ...).
        """

        body = source_content.get("body", "") or ""

        url = source_content.get("url", "")

        if url and not str(url).startswith("mxc://"):
            logger.warning(
                "[Matrix] Rejecting inbound media %s with non-MXC URL",
                event_id,
            )

            return

        # Convert an mxc:// URI to the HTTP media URL for downstream processing.

        http_url = ""

        if url and url.startswith("mxc://"):
            http_url = self._mxc_to_http(url)

        # Read the MIME type and size from the content info block.

        content_info = source_content.get("info", {})

        if not isinstance(content_info, dict):
            content_info = {}

        event_mimetype = content_info.get("mimetype", "")

        event_size = content_info.get("size")

        try:
            event_size_int = int(event_size) if event_size is not None else 0

        except (TypeError, ValueError):
            event_size_int = 0

        if event_size_int and event_size_int > self._max_media_bytes:
            logger.warning(
                "[Matrix] Rejecting oversized inbound media %s (%d > %d bytes)",
                event_id,
                event_size_int,
                self._max_media_bytes,
            )

            return

        # Encrypted media carry their download URL under file.url instead.

        file_content = source_content.get("file", {})

        if not url and isinstance(file_content, dict):
            url = file_content.get("url", "") or ""

            if url and not str(url).startswith("mxc://"):
                logger.warning(
                    "[Matrix] Rejecting inbound encrypted media %s with non-MXC URL",
                    event_id,
                )

                return

            if url and url.startswith("mxc://"):
                http_url = self._mxc_to_http(url)

        is_encrypted_media = bool(file_content and isinstance(file_content, dict) and file_content.get("url"))

        media_type = "application/octet-stream"

        msg_type = MessageType.DOCUMENT

        is_voice_message = False

        if msgtype == "m.image":
            msg_type = MessageType.PHOTO

            media_type = event_mimetype or "image/png"

        elif msgtype == "m.audio":
            if source_content.get("org.matrix.msc3245.voice") is not None:
                is_voice_message = True

                msg_type = MessageType.VOICE

            else:
                msg_type = MessageType.AUDIO

            media_type = event_mimetype or "audio/ogg"

        elif msgtype == "m.video":
            msg_type = MessageType.VIDEO

            media_type = event_mimetype or "video/mp4"

        elif event_mimetype:
            media_type = event_mimetype

        # Cache the media locally when downstream tools need a real file path.

        cached_path = None

        should_cache_locally = (
            msg_type
            in {
                MessageType.PHOTO,
                MessageType.AUDIO,
                MessageType.VIDEO,
                MessageType.DOCUMENT,
            }
            or is_voice_message
            or is_encrypted_media
        )

        if should_cache_locally and url:
            if not self._client:
                logger.warning("[Matrix] Cannot download media %s: client is not connected", event_id)

            else:
                try:
                    file_bytes = await asyncio.wait_for(
                        self._client.download_media(ContentURI(url)),
                        timeout=60.0,
                    )

                    if file_bytes is not None and len(file_bytes) > self._max_media_bytes:
                        logger.warning(
                            "[Matrix] Rejecting oversized inbound media %s (> %d bytes)",
                            event_id,
                            self._max_media_bytes,
                        )

                        file_bytes = None

                    if file_bytes is not None and is_encrypted_media:
                        hashes_value = file_content.get("hashes") if isinstance(file_content, dict) else None

                        hash_value = hashes_value.get("sha256") if isinstance(hashes_value, dict) else None

                        key_value = file_content.get("key") if isinstance(file_content, dict) else None

                        if isinstance(key_value, dict):
                            key_value = key_value.get("k")

                        iv_value = file_content.get("iv") if isinstance(file_content, dict) else None

                        if key_value and hash_value and iv_value:
                            file_bytes = await asyncio.to_thread(
                                decrypt_attachment,
                                file_bytes,
                                key_value,
                                hash_value,
                                iv_value,
                            )

                            if len(file_bytes) > self._max_media_bytes:
                                logger.warning(
                                    "[Matrix] Rejecting oversized decrypted media %s (> %d bytes)",
                                    event_id,
                                    self._max_media_bytes,
                                )

                                file_bytes = None

                        else:
                            logger.warning(
                                "[Matrix] Encrypted media event missing decryption metadata for %s",
                                event_id,
                            )

                            file_bytes = None

                    if file_bytes is not None:
                        from encre.pluginapi.gateway import (
                            cache_audio_from_bytes,
                            cache_document_from_bytes,
                            cache_image_from_bytes,
                        )

                        if msg_type == MessageType.PHOTO:
                            ext_map = {
                                "image/jpeg": ".jpg",
                                "image/png": ".png",
                                "image/gif": ".gif",
                                "image/webp": ".webp",
                            }

                            ext = ext_map.get(media_type, ".jpg")

                            cached_path = await asyncio.to_thread(cache_image_from_bytes, file_bytes, ext=ext)

                            logger.info("[Matrix] Cached user image at %s", cached_path)

                        elif msg_type in {MessageType.AUDIO, MessageType.VOICE}:
                            ext = Path(body or ("voice.ogg" if is_voice_message else "audio.ogg")).suffix or ".ogg"

                            cached_path = await asyncio.to_thread(cache_audio_from_bytes, file_bytes, ext=ext)

                        else:
                            filename = body or ("video.mp4" if msg_type == MessageType.VIDEO else "document")

                            cached_path = await asyncio.to_thread(cache_document_from_bytes, file_bytes, filename)

                except Exception as e:
                    logger.warning("[Matrix] Failed to cache media: %s", e)

        ctx = await self._resolve_message_context(
            room_id,
            sender,
            event_id,
            body,
            source_content,
            relates_to,
        )

        if ctx is None:
            return

        body, is_dm, chat_type, thread_id, display_name, source = ctx

        if msgtype == "m.image" and _looks_like_matrix_image_filename(body):
            body = ""

        allow_http_fallback = bool(http_url) and not is_encrypted_media

        media_urls = [cached_path] if cached_path else ([http_url] if allow_http_fallback else None)

        media_types = [media_type] if media_urls else None

        msg_event = MessageEvent(
            text=body,
            message_type=msg_type,
            source=source,
            raw_message=source_content,
            message_id=event_id,
            media_urls=media_urls,
            media_types=media_types,
        )

        await self.handle_message(msg_event)

    async def _on_invite(self, event: Any) -> None:
        """Auto-join rooms on invitation, recording DM rooms in m.direct.

        Only joins when the inviter is an authorized user; otherwise the invite
        is rejected, because an unauthorized inviter could otherwise pull the
        bot into arbitrary federated rooms and expose its presence.

        Args:
            event: Membership event carrying the invitation.
        """

        room_id = str(getattr(event, "room_id", ""))

        content = getattr(event, "content", None)

        is_direct = bool(getattr(content, "is_direct", False))

        inviter = str(getattr(event, "sender", ""))

        # Require an authorized inviter. Without this gate any federated Matrix
        # user could invite the bot into arbitrary rooms, exposing its presence
        # and metadata; this mirrors the allow-list used on the message and
        # reaction paths.

        allow_all = os.getenv("GATEWAY_ALLOW_ALL_USERS", "").lower() in {
            "true",
            "1",
            "yes",
        }

        if not allow_all and not (self._allowed_user_ids and inviter in self._allowed_user_ids):
            logger.warning(
                "Matrix: rejecting invite to %s from unauthorized user %s",
                room_id,
                inviter,
            )

            return

        logger.info(
            "Matrix: invited to %s —joining (is_direct=%s)",
            room_id,
            is_direct,
        )

        # When the invite declares a DM, record it in m.direct once the join
        # completes. The join itself runs off the sync path so the sync loop is
        # never blocked, and _resolve_room_identity then classifies the room
        # correctly even when this account has no prior DM history.

        self._schedule_invite_join(
            room_id,
            is_direct=is_direct and bool(inviter),
            inviter=inviter,
        )

    async def _join_room_by_id(self, room_id: str) -> bool:
        """Join a room by id and refresh local caches on success.

        Args:
            room_id: Room to join.

        Returns:
            True when the room is joined, False when it is empty or the join
            fails.
        """

        if not room_id:
            return False

        if room_id in self._joined_rooms:
            return True

        try:
            await self._client.join_room(RoomID(room_id))

            self._joined_rooms.add(room_id)

            self._room_identities.pop(room_id, None)

            self._room_identity_cached_at.pop(room_id, None)

            logger.info("Matrix: joined %s", room_id)

            await self._refresh_dm_cache()

            return True

        except Exception as exc:
            logger.warning("Matrix: error joining %s: %s", room_id, exc)

            # An abandoned room with no current members surfaces as "no servers
            # in the room have been provided" or "room not found". Leave it so
            # the pending invite stops retrying on every startup. The match is
            # deliberately narrow so transient failures leave the invite intact
            # for the next attempt.

            msg = str(exc).lower()

            if ("no servers" in msg) or ("room not found" in msg):
                try:
                    await self._client.leave_room(RoomID(room_id))

                    logger.info("Matrix: declined dead invite to %s", room_id)

                except Exception:
                    pass

            return False

    def _schedule_invite_join(
        self,
        room_id: str,
        *,
        is_direct: bool = False,
        inviter: str = "",
    ) -> None:
        """Schedule an invite join without blocking sync or gateway readiness.

        Jumps are dispatched as background tasks, one per room, so a slow homeserver
        never stalls the sync loop.

        Args:
            room_id: Room being invited.
            is_direct: Whether the invite declared a DM.
            inviter: User id of the inviter.
        """

        if not room_id or room_id in self._joined_rooms:
            return

        existing = self._invite_join_tasks.get(room_id)

        if existing and not existing.done():
            return

        async def _join_invite() -> None:
            """Join an invited room in the background and record its DM signal.

            Called from :meth:`_schedule_invite_join`, which deliberately does not
            await this coroutine: an unresponsive homeserver must not stall the sync
            loop or delay gateway readiness just because one invite is slow to join.

            On success with ``is_direct`` the invite's ``m.direct`` relationship is
            persisted immediately, so the DM flag survives a restart even on a fresh
            bot account that has not yet seen the room in a normal sync.

            Note: never raises. ``asyncio.TimeoutError`` is swallowed with a
            warning, and the ``finally`` clause always clears the task entry so a
            second invite for the same room can be scheduled again.

            """

            try:
                joined = await asyncio.wait_for(self._join_room_by_id(room_id), timeout=45.0)

                # Persist the DM signal from the invite as soon as the join lands,

                # so m.direct is authoritative even on a fresh bot account.

                if joined and is_direct and inviter:
                    await self._record_dm_room(room_id, inviter)

            except asyncio.TimeoutError:
                logger.warning("Matrix: timed out joining invite %s", room_id)

            finally:
                self._invite_join_tasks.pop(room_id, None)

        task = self._spawn_task(_join_invite(), name=f"matrix-join-{room_id}")

        if task is not None:
            self._invite_join_tasks[room_id] = task

    def _schedule_pending_invite_joins(self, sync_data: Dict[str, Any]) -> None:
        """Join rooms still present in rooms.invite after sync processing.

        Reconciles invites that did not go through the membership dispatcher, for
        example because the dispatcher had not registered them yet.

        Args:
            sync_data: Raw sync response.
        """

        rooms = sync_data.get("rooms", {}) if isinstance(sync_data, dict) else {}

        invites = rooms.get("invite", {})

        if not isinstance(invites, dict):
            return

        for room_id in invites:
            if room_id in self._joined_rooms:
                continue

            logger.info("Matrix: reconciling pending invite for %s", room_id)

            self._schedule_invite_join(str(room_id))
