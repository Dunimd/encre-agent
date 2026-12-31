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
Matrix room state, identity caching, history and moderation helpers.

"""

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Set

from mautrix.types import (
    EventID,
    PaginationDirection,
    PresenceState,
    RoomCreatePreset,
    RoomID,
    SyncToken,
    UserID,
)


from .common import _matrix_event_timestamp_seconds
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class MatrixRoomIdentity:
    """Room identity resolved for routing decisions and prompt context."""

    room_id: str

    room_name: str | None

    room_topic: str | None

    canonical_alias: str | None

    server_name: str | None

    joined_member_count: int | None

    is_direct_account_data: bool

    display_name: str

    has_explicit_name: bool

    chat_type: str

    conflict: bool = False


class _MatrixRoomMixin:
    """Room identity, DM detection, history, members and room admin helpers."""

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return the room's display name and whether it is a DM or a group.

        Args:
            chat_id: Room id to look up.

        Returns:
            A dict with ``name`` and ``type`` (``"dm"`` or ``"group"``).
        """

        identity = await self._resolve_room_identity(chat_id)

        chat_type = "dm" if identity.chat_type == "dm" else "group"

        return {"name": identity.display_name, "type": chat_type}

    def _background_read_receipt(self, room_id: str, event_id: str) -> None:
        """Fire and forget a read receipt, logging any delivery failure.

        Args:
            room_id: Room to mark as read.
            event_id: Event that was read.
        """

        async def _send() -> None:
            """Deliver the read receipt without surfacing delivery failures.

            Read receipts are a fire-and-forget courtesy: a homeserver that rejects
            one (typically an unknown event id) must not produce an unhandled task
            exception, so every failure is demoted to a debug log line.

            """

            try:
                await self.send_read_receipt(room_id, event_id)

            except Exception as exc:  # pragma: no cover -- defensive
                logger.debug("Matrix: background read receipt failed: %s", exc)

        self._spawn_task(_send(), name="matrix-read-receipt")

    async def send_read_receipt(self, room_id: str, event_id: str) -> bool:
        """Send a read receipt (m.read) for an event.

        Falls back through the read-marker APIs exposed by each mautrix build, since
        the method name differs between versions.

        Args:
            room_id: Room to mark.
            event_id: Event that was read.

        Returns:
            True when the receipt was sent.
        """

        if not self._client:
            return False

        try:
            room = RoomID(room_id)

            event = EventID(event_id)

            if hasattr(self._client, "set_fully_read_marker"):
                await self._client.set_fully_read_marker(room, event, event)

            elif hasattr(self._client, "send_receipt"):
                await self._client.send_receipt(room, event)

            else:
                logger.debug("Matrix: client has no read receipt method")

                return False

            logger.debug("Matrix: sent read receipt for %s in %s", event_id, room_id)

            return True

        except Exception as exc:
            logger.debug("Matrix: read receipt failed: %s", exc)

            return False

    async def redact_message(
        self,
        room_id: str,
        event_id: str,
        reason: str = "",
    ) -> bool:
        """Redact (delete) a message or event from a room.

        Args:
            room_id: Room containing the event.
            event_id: Event to redact.
            reason: Optional reason stored with the redaction.

        Returns:
            True when the redaction succeeded.
        """

        if not self._client:
            return False

        try:
            await self._client.redact(
                RoomID(room_id),
                EventID(event_id),
                reason=reason or None,
            )

            logger.info("Matrix: redacted %s in %s", event_id, room_id)

            return True

        except Exception as exc:
            logger.warning("Matrix: redact error: %s", exc)

            return False

    async def create_room(
        self,
        name: str = "",
        topic: str = "",
        invite: Optional[list] = None,
        is_direct: bool = False,
        preset: str = "private_chat",
    ) -> Optional[str]:
        """Create a new Matrix room.

        Public rooms are refused unless ``MATRIX_ALLOW_PUBLIC_ROOMS=true`` is set,
        because a public room on a federated homeserver is visible to the whole
        network by default.

        Args:
            name: Room name, or empty for an unnamed room.
            topic: Room topic.
            invite: User ids to invite on creation.
            is_direct: Whether the room is a direct (one-to-one) room.
            preset: Room preset: ``private_chat``, ``public_chat``, or
                ``trusted_private_chat``.

        Returns:
            The new room id, or ``None`` on failure or a refused public preset.
        """

        if not self._client:
            return None

        if preset == "public_chat" and os.getenv("MATRIX_ALLOW_PUBLIC_ROOMS", "").lower() not in (
            "true",
            "1",
            "yes",
        ):
            logger.warning("Matrix: refusing to create public room without MATRIX_ALLOW_PUBLIC_ROOMS=true")

            return None

        try:
            preset_enum = {
                "private_chat": RoomCreatePreset.PRIVATE,
                "public_chat": RoomCreatePreset.PUBLIC,
                "trusted_private_chat": RoomCreatePreset.TRUSTED_PRIVATE,
            }.get(preset, RoomCreatePreset.PRIVATE)

            invitees = [UserID(u) for u in (invite or [])]

            room_id = await self._client.create_room(
                name=name or None,
                topic=topic or None,
                invitees=invitees,
                is_direct=is_direct,
                preset=preset_enum,
            )

            room_id_str = str(room_id)

            self._joined_rooms.add(room_id_str)

            logger.info("Matrix: created room %s (%s)", room_id_str, name or "unnamed")

            return room_id_str

        except Exception as exc:
            logger.warning("Matrix: create_room error: %s", exc)

            return None

    async def invite_user(self, room_id: str, user_id: str) -> bool:
        """Invite a user to a room.

        Args:
            room_id: Room to invite into.
            user_id: User id to invite.

        Returns:
            True when the invitation was sent.
        """

        if not self._client:
            return False

        try:
            await self._client.invite_user(RoomID(room_id), UserID(user_id))

            logger.info("Matrix: invited %s to %s", user_id, room_id)

            return True

        except Exception as exc:
            logger.warning("Matrix: invite error: %s", exc)

            return False

    async def fetch_history(
        self,
        room_id: str,
        limit: int = 20,
        from_token: str = "",
    ) -> list[dict[str, Any]]:
        """Fetch recent Matrix room history using the live client.

        Args:
            room_id: Room to read.
            limit: Maximum number of events, clamped to 1..100.
            from_token: Pagination token to continue from.

        Returns:
            A list of event dicts, newest first.
        """

        if not self._client:
            return []

        limit = max(1, min(int(limit or 20), 100))

        try:
            direction = getattr(PaginationDirection, "BACKWARD", "b")

            response = await self._client.get_messages(
                RoomID(room_id),
                direction=direction,
                from_token=SyncToken(from_token) if from_token else None,
                limit=limit,
            )

            chunk = getattr(response, "chunk", None)

            if chunk is None and isinstance(response, dict):
                chunk = response.get("chunk")

            return [self._serialize_history_event(evt) for evt in (chunk or [])]

        except Exception as exc:
            logger.warning("Matrix: fetch history error: %s", exc)

            return []

    def _serialize_history_event(self, event: Any) -> dict[str, Any]:
        """Flatten one history event into a small plain dict for the caller.

        The homeserver history endpoint can hand back typed mautrix objects or raw
        dicts depending on the client version in use, so every field is read
        defensively.  The ``getattr(..., "") or ...`` form falls through to the dict
        lookup when the SDK object exposes no value, which is what makes both shapes
        work without :meth:`fetch_history` or its callers needing to know the event
        type.

        Only the fields a session history actually needs are extracted, and the
        text fields are coerced to ``str`` so callers can join the results without a
        second isinstance dance.  Encrypted or unsupported payloads degrade to empty
        strings rather than raising, because one unreadable event must not break the
        rest of the history window.

        Args:
            event: A history event, either an SDK object or a raw dict.

        Returns:
            A dict with ``event_id``, ``sender``, ``timestamp``, ``msgtype``, and
            ``body``.

        """

        content = getattr(event, "content", None)

        if content is None and isinstance(event, dict):
            content = event.get("content", {})

        if not isinstance(content, dict):
            content = dict(content) if hasattr(content, "items") else {}

        return {
            "event_id": str(getattr(event, "event_id", "") or (event.get("event_id", "") if isinstance(event, dict) else "")),
            "sender": str(getattr(event, "sender", "") or (event.get("sender", "") if isinstance(event, dict) else "")),
            "timestamp": _matrix_event_timestamp_seconds(event),
            "msgtype": str(content.get("msgtype", "")),
            "body": str(content.get("body", "")),
        }

    _VALID_PRESENCE_STATES = frozenset(("online", "offline", "unavailable"))

    async def set_presence(self, state: str = "online", status_msg: str = "") -> bool:
        """Set the bot's presence status.

        Args:
            state: One of ``online``, ``offline``, ``unavailable``.
            status_msg: Optional status text shown to other users.

        Returns:
            True when the presence update was accepted.
        """

        if not self._client:
            return False

        if state not in self._VALID_PRESENCE_STATES:
            logger.warning("Matrix: invalid presence state %r", state)

            return False

        try:
            presence_map = {
                "online": PresenceState.ONLINE,
                "offline": PresenceState.OFFLINE,
                "unavailable": PresenceState.UNAVAILABLE,
            }

            await self._client.set_presence(
                presence=presence_map[state],
                status=status_msg or None,
            )

            logger.debug("Matrix: presence set to %s", state)

            return True

        except Exception as exc:
            logger.debug("Matrix: set_presence failed: %s", exc)

            return False

    @staticmethod
    def _state_event_value(event: Any, key: str) -> Optional[str]:
        """Extract a value from a Matrix state event object or dict.

        Args:
            event: State event, either an SDK object or a raw dict.
            key: Field name to look up.

        Returns:
            The value as a string, or ``None`` when it is not present.
        """

        if event is None:
            return None

        value = getattr(event, key, None)

        if value:
            return str(value)

        if isinstance(event, dict):
            if event.get(key):
                return str(event[key])

            content = event.get("content")

            if isinstance(content, dict) and content.get(key):
                return str(content[key])

        content = getattr(event, "content", None)

        if isinstance(content, dict) and content.get(key):
            return str(content[key])

        if content is not None and getattr(content, key, None):
            return str(getattr(content, key))

        return None

    async def _get_room_member_count(self, room_id: str) -> Optional[int]:
        """Resolve how many members are in a room, cache first and API second.

        The member count feeds room display strings and prompt context, so it is
        worth one round trip but not worth blocking sync.  Tier 1 reads the SDK's
        state store, which is already populated by the running sync; tier 2 falls
        back to a direct ``joined_members`` query only when the cache is empty,
        which happens right after an invite lands before the first state sync.

        Args:
            room_id: Room to count.

        Returns:
            The member count, or ``None`` when neither tier could determine it.

        """

        # Tier 1: state_store (fast, cache-backed).

        state_store = getattr(self._client, "state_store", None) if self._client else None

        if state_store:
            try:
                members = await state_store.get_members(room_id)

                if members is not None:
                    return len(members)

            except Exception:
                pass

        # Tier 2: API fallback (direct server query) when the cache is empty.

        client = getattr(self, "_client", None)

        if client is not None and hasattr(client, "joined_members"):
            try:
                resp = await client.joined_members(room_id)

                if getattr(resp, "members", None) is not None:
                    return len(resp.members)

            except Exception:
                pass

        return None

    async def _get_room_name(self, room_id: str) -> Optional[str]:
        """Read the room's ``m.room.name`` state event.

        The stored name is the human label used in room identity resolution, so an
        empty string is normalized to ``None`` -- callers distinguish "no name set"
        from a genuine name and fall back to the canonical alias or display name.

        Args:
            room_id: Room to read.

        Returns:
            The non-empty room name, or ``None`` when unset or unreadable.

        """

        if not self._client or not hasattr(self._client, "get_state_event"):
            return None

        try:
            event = await self._client.get_state_event(
                RoomID(room_id),
                "m.room.name",
            )

        except Exception:
            return None

        value = self._state_event_value(event, "name")

        return value.strip() if value and value.strip() else None

    async def _get_room_canonical_alias(self, room_id: str) -> Optional[str]:
        """Read the room's ``m.room.canonical_alias`` state event.

        The canonical alias is the public ``#name:server`` form Matrix clients show,
        so it is the preferred display label when no explicit room name is set.  As
        with :meth:`_get_room_name`, a blank value normalizes to ``None``.

        Args:
            room_id: Room to read.

        Returns:
            The non-empty alias, or ``None`` when unset or unreadable.

        """

        if not self._client or not hasattr(self._client, "get_state_event"):
            return None

        try:
            event = await self._client.get_state_event(
                RoomID(room_id),
                "m.room.canonical_alias",
            )

        except Exception:
            return None

        value = self._state_event_value(event, "alias")

        return value.strip() if value and value.strip() else None

    async def _get_room_topic(self, room_id: str) -> Optional[str]:
        """Read the room's ``m.room.topic`` state event.

        Stored on :class:`MatrixRoomIdentity` and handed to
        :meth:`build_source` as ``chat_topic`` for the message's session context.
        Like the other identity fields, a blank topic normalizes to ``None`` rather
        than contributing an empty line to the context block.

        Args:
            room_id: Room to read.

        Returns:
            The non-empty topic, or ``None`` when unset or unreadable.

        """

        if not self._client or not hasattr(self._client, "get_state_event"):
            return None

        try:
            event = await self._client.get_state_event(
                RoomID(room_id),
                "m.room.topic",
            )

        except Exception:
            return None

        value = self._state_event_value(event, "topic")

        return value.strip() if value and value.strip() else None

    @staticmethod
    def _room_server_name(room_id: str) -> Optional[str]:
        """Extract the server part of a room id.

        Matrix room ids are ``!opaque:server``; the server name identifies the
        homeserver that owns the room and is stored as ``guild_id`` on the session
        source so downstream routing can tell which server a chat belongs to.

        Args:
            room_id: Room id in ``!id:server`` form.

        Returns:
            The server name, or ``None`` when the id has no ``:`` separator or the
            part after it is blank.

        """

        if ":" not in room_id:
            return None

        server = room_id.rsplit(":", 1)[-1].strip()

        return server or None

    def _cache_room_identity(self, room_id: str, identity: MatrixRoomIdentity) -> None:
        """Store a resolved identity, evicting the oldest entry at capacity.

        Room identity resolution costs several state-event reads, most of which are
        redundant between messages in the same room.  The cache is bounded by
        ``_room_identity_cache_max`` with oldest-first eviction rather than LRU,
        because per-entry bookkeeping would be more code than the resolution it
        saves.  Timestamps are monotonic so cache validity is unaffected by
        wall-clock adjustments.

        Args:
            room_id: Room the identity belongs to.
            identity: The resolved :class:`MatrixRoomIdentity` to store.

        """

        if len(self._room_identities) >= self._room_identity_cache_max:
            oldest = min(
                self._room_identity_cached_at,
                key=self._room_identity_cached_at.get,
                default=None,
            )

            if oldest:
                self._room_identities.pop(oldest, None)

                self._room_identity_cached_at.pop(oldest, None)

        self._room_identities[room_id] = identity

        self._room_identity_cached_at[room_id] = time.monotonic()

    async def _resolve_room_identity(
        self,
        room_id: str,
        *,
        force_refresh: bool = False,
    ) -> MatrixRoomIdentity:
        """Resolve Matrix room identity without member-count DM heuristics.

        Matrix ``m.direct`` account data is the authoritative DM signal, but
        explicitly named rooms win over stale or conflicting DM account data.

        Args:
            room_id: Room to resolve.
            force_refresh: Bypass the cache and re-read state events.

        Returns:
            A :class:`MatrixRoomIdentity` describing the room.
        """

        cached = self._room_identities.get(room_id)

        cached_at = self._room_identity_cached_at.get(room_id, 0.0)

        cache_fresh = self._room_identity_ttl_seconds <= 0 or time.monotonic() - cached_at <= self._room_identity_ttl_seconds

        if cached is not None and cache_fresh and not force_refresh:
            return cached

        room_name = await self._get_room_name(room_id)

        room_topic = await self._get_room_topic(room_id)

        canonical_alias = await self._get_room_canonical_alias(room_id)

        member_count = await self._get_room_member_count(room_id)

        has_explicit_name = bool(room_name)

        is_direct = bool(self._dm_rooms.get(room_id, False))

        # Member count is the primary DM signal: two or fewer members means this
        # is necessarily a 1:1 conversation (or a self-DM), regardless of
        # m.direct or room name. Most Matrix clients auto-name DM rooms (for
        # example "Alice & Bot"), so a check that required the absence of an
        # explicit name misclassified virtually all client-created DMs as rooms.
        # Falls back to the m.direct + name heuristic when the count is
        # unavailable, for example when both the state_store and the API query
        # fail. A room that has grown to three or more members but still appears
        # in stale m.direct data is correctly classified as a room.

        is_likely_dm = (member_count is not None and member_count <= 2) or (is_direct and not has_explicit_name)

        conflict = bool(is_direct and has_explicit_name and (member_count is None or member_count > 2))

        chat_type = "dm" if is_likely_dm else "room"

        display_name = room_name or canonical_alias or room_id

        identity = MatrixRoomIdentity(
            room_id=room_id,
            room_name=room_name,
            room_topic=room_topic,
            canonical_alias=canonical_alias,
            server_name=self._room_server_name(room_id),
            joined_member_count=member_count,
            is_direct_account_data=is_direct,
            display_name=display_name,
            has_explicit_name=has_explicit_name,
            chat_type=chat_type,
            conflict=conflict,
        )

        self._cache_room_identity(room_id, identity)

        return identity

    async def _is_dm_room(self, room_id: str) -> bool:
        """Check if a room is a DM.

        Args:
            room_id: Room to test.

        Returns:
            True when the resolved identity classifies the room as a DM.
        """

        return (await self._resolve_room_identity(room_id)).chat_type == "dm"

    async def _refresh_dm_cache(self) -> None:
        """Refresh the DM room cache from m.direct account data.

        Reads the ``m.direct`` account data entry and rebuilds
        ``self._dm_rooms`` for every joined room, then invalidates the cached
        room identities so the next resolution picks up the new signal.
        """

        if not self._client:
            return

        dm_data: Optional[Dict] = None

        try:
            resp = await self._client.get_account_data("m.direct")

            if hasattr(resp, "content"):
                dm_data = resp.content

            elif isinstance(resp, dict):
                dm_data = resp

        except Exception as exc:
            logger.debug("Matrix: get_account_data('m.direct') failed: %s", exc)

        if dm_data is None:
            return

        dm_room_ids: Set[str] = set()

        for user_id, rooms in dm_data.items():
            if isinstance(rooms, list):
                dm_room_ids.update(str(r) for r in rooms if isinstance(r, str))

        self._dm_rooms = {rid: (rid in dm_room_ids) for rid in self._joined_rooms}

        self._room_identities.clear()

        self._room_identity_cached_at.clear()

    async def _record_dm_room(self, room_id: str, inviter: str) -> None:
        """Persist a room as DM in m.direct account data after an invite.

        When the bot account has never been used for DMs, ``m.direct`` is
        absent (404). This method fetches the current mapping (if any),
        appends *room_id* under the *inviter*'s entry, and writes it back
        so that subsequent ``_refresh_dm_cache`` calls treat the room as a
        DM without requiring manual ``m.direct`` setup.

        Args:
            room_id: Room to record as a DM.
            inviter: User id of the inviter, used as the mapping key.
        """

        if not self._client:
            return

        dm_data: Dict[str, list] = {}

        try:
            resp = await self._client.get_account_data("m.direct")

            if hasattr(resp, "content") and isinstance(resp.content, dict):
                dm_data = resp.content

            elif isinstance(resp, dict):
                dm_data = resp

        except Exception:
            pass  # m.direct doesn't exist yet -- start fresh

        rooms_for_user = dm_data.get(inviter, [])

        if not isinstance(rooms_for_user, list):
            rooms_for_user = []

        if room_id not in rooms_for_user:
            rooms_for_user.append(room_id)

            dm_data[inviter] = rooms_for_user

            try:
                await self._client.set_account_data("m.direct", dm_data)

                logger.info("Matrix: recorded %s as DM room (inviter=%s)", room_id, inviter)

            except Exception as exc:
                logger.warning("Matrix: failed to update m.direct: %s", exc)

        # Update the local cache so _resolve_room_identity sees it immediately.

        self._dm_rooms[room_id] = True

        self._room_identities.pop(room_id, None)

        self._room_identity_cached_at.pop(room_id, None)

    async def _get_display_name(self, room_id: str, user_id: str) -> str:
        """Get a user's display name in a room, falling back to the user id.

        Args:
            room_id: Room whose member state is consulted.
            user_id: User id to resolve.

        Returns:
            The display name, or the bare localpart / user id as a fallback.
        """

        state_store = getattr(self._client, "state_store", None) if self._client else None

        if state_store:
            try:
                member = await state_store.get_member(room_id, user_id)

                if member and getattr(member, "displayname", None):
                    return member.displayname

            except Exception:
                pass

        # Fall back to the localpart of the user id.

        if user_id.startswith("@") and ":" in user_id:
            return user_id[1:].split(":")[0]

        return user_id
