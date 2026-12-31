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
SimpleX Chat platform adapter (Encre plugin).

Connects to a ``simplex-chat`` daemon running in WebSocket mode. Inbound
messages arrive over a persistent WebSocket connection; outbound messages use
the same WebSocket with JSON ``corrId`` / ``cmd`` commands. The daemon models
each conversation as ephemeral, pairwise message queues identified by numeric
contact/group IDs rather than long-lived server accounts.

This adapter ships as an Encre gateway connector under
``core/ea_tools/ea-connector-simplex/`` and registers a
``GatewayAdapterSpec`` through the plugin context's ``gateway_adapters``
surface; the gateway runner bridges it into the platform registry as a
first-class ``PlatformEntry``.

SimpleX chat daemon setup:
    simplex-chat -p 5225          # start daemon on port 5225
    # or via Docker:
    # docker run -p 5225:5225 simplexchat/simplex-chat-cli -p 5225

Configuration (``PlatformConfig.extra``, with environment fallbacks):
    ws_url                    WebSocket URL of the daemon, default
                              ``ws://127.0.0.1:5225`` (env: ``SIMPLEX_WS_URL``)
    auto_accept               Auto-accept contact requests (default true; env:
                              ``SIMPLEX_AUTO_ACCEPT``)
    group_allowed             Comma-separated group IDs to monitor, or ``*``
                              for any group; empty disables groups (env:
                              ``SIMPLEX_GROUP_ALLOWED``)

Additional optional environment variables:
    SIMPLEX_HOME_CHANNEL       Default contact/group ID for cron delivery
    SIMPLEX_HOME_CHANNEL_NAME  Human label for the home channel
    ENCRE_SIMPLEX_TEXT_BATCH_DELAY
                               Quiet-period seconds (default: 0.8) used to
                               concatenate rapid-fire inbound text messages
                               into a single MessageEvent.

SimpleX has no message-editing API through the CLI WebSocket commands, so
``SUPPORTS_MESSAGE_EDITING`` is ``False``; streaming replies are sent once
rather than rewritten in place. ``websockets`` and Pillow are declared in the
package's ``all`` extra and imported directly.
"""

import asyncio
import base64
import io
import json
import os
import random
import re
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import websockets
from PIL import Image
from websockets.exceptions import ConnectionClosed

from encre_agent.gateway.platforms.connector_common import BasePlatformConnector
from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
)
from encre.pluginapi.system import get_env_value, save_env_value
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MAX_MESSAGE_LENGTH = 8000  # SimpleX has no hard limit; chunk for sanity
DEFAULT_WS_URL = "ws://127.0.0.1:5225"
WS_RETRY_DELAY_INITIAL = 2.0
WS_RETRY_DELAY_MAX = 60.0
HEALTH_CHECK_INTERVAL = 30.0
HEALTH_CHECK_STALE_THRESHOLD = 300.0

# Correlation ID prefix for requests we send so we can ignore our own echoes.
_CORR_PREFIX = "encre-"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_comma_list(value: str) -> List[str]:
    """Split a comma-separated string into a stripped list."""
    return [v.strip() for v in value.split(",") if v.strip()]


def _redact_id(contact_id: str) -> str:
    """Redact a contact/group ID for logging."""
    if not contact_id:
        return "<none>"
    s = str(contact_id)
    if len(s) <= 4:
        return s
    return s[:2] + "**" + s[-2:]


def _send_command_for(chat_id: str, composed_messages: List[dict]) -> str:
    """Build the structured ``/_send`` command that addresses a chat by id.

    ``/<contact>`` is not reliable for numeric ids and ``#[name]`` is parsed
    as a display-name lookup, so every outbound message uses the structured
    ``/_send @<id> json [...]`` (direct) or ``/_send #<id> json [...]``
    (group) form. The JSON payload carries the composed messages including
    optional ``quotedItemId`` reply references.

    Args:
        chat_id: Target conversation id (``group:`` prefix for groups).
        composed_messages: List of composed message objects.

    Returns:
        The full command string for the daemon WebSocket.
    """
    if chat_id.startswith("group:"):
        target = f"#{chat_id[6:]}"
    else:
        target = f"@{chat_id}"
    return f"/_send {target} json {json.dumps(composed_messages)}"


def _is_image_ext(ext: str) -> bool:
    """Return True if *ext* is an image format SimpleX can render inline.

    Args:
        ext: A file extension, with or without the leading dot, in any case.

    Returns:
        True when *ext* is one of the inline-renderable image formats.
    """
    return ext.lower() in {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _is_audio_ext(ext: str) -> bool:
    """Return True if *ext* is an audio format treated as a voice/file note.

    Args:
        ext: A file extension, with or without the leading dot, in any case.

    Returns:
        True when *ext* is one of the recognised audio formats.
    """
    return ext.lower() in {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".opus"}


# ---------------------------------------------------------------------------
# SimpleX Adapter
# ---------------------------------------------------------------------------


class SimplexAdapter(BasePlatformConnector, BasePlatformAdapter):
    """SimpleX Chat adapter backed by the simplex-chat daemon WebSocket API.

    Responsibilities:
        * Maintain a persistent WebSocket connection to the daemon, including
          automatic reconnect with exponential backoff plus jitter.
        * Translate inbound daemon events (``newChatItems``, ``rcvFile*``,
          ``contactRequest`` -- into Encre ``MessageEvent`` objects and feed
          them to :meth:`BasePlatformAdapter.handle_message`.
        * Send text, images, documents, video and voice notes using the
          daemon's structured ``/_send`` JSON command form.
        * Batch rapid-fire inbound text into a single event (mirroring
          Telegram) so quick multi-line pastes read as one message.
        * Auto-accept contact requests and gate group traffic against an
          allowlist.

    Key instance attributes:
        ws_url: The daemon WebSocket URL.
        auto_accept: Whether incoming contact requests are auto-accepted.
        group_allow_from: Set of allowed group IDs (``"*"`` means any group).
        _ws / _ws_task / _health_task: Live connection and background tasks.
        _pending_corr_ids / _pending_responses: Echo filtering and command
            correlation bookkeeping.
        _pending_text_batches / _pending_text_batch_tasks: Text batching state.

    Instantiated by the ``adapter_factory`` passed to ``ctx.register_platform()``
    in :func:`register`.
    """

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH
    # SimpleX CLI WebSocket commands expose no message edit/update RPC, so
    # progressive streaming edits are disabled; replies are sent once.
    SUPPORTS_MESSAGE_EDITING = False

    def __init__(self, config: PlatformConfig, **kwargs):
        """Construct the adapter and read its configuration.

        ``config.extra`` takes precedence over environment fallbacks for the
        daemon URL, contact-request auto-accept, group allowlist and DM
        allowlist; text-batching delay is environment-only. Background tasks
        are started later in :meth:`connect`.

        Args:
            config: The platform configuration object supplied by the registry.
            kwargs: Extra keyword arguments forwarded by the registry factory.
        """
        platform = Platform("simplex")
        super().__init__(config=config, platform=platform)

        extra = getattr(config, "extra", {}) or {}
        self.ws_url = (extra.get("ws_url") or os.getenv("SIMPLEX_WS_URL") or DEFAULT_WS_URL).rstrip("/")

        # Contact-request auto-accept (on by default -- matches the way most
        # bot deployments expect to behave).
        if "auto_accept" in extra:
            self.auto_accept = bool(extra.get("auto_accept"))
        else:
            env_auto = os.getenv("SIMPLEX_AUTO_ACCEPT")
            self.auto_accept = True if env_auto is None else env_auto.strip().lower() not in {"0", "false", "no", ""}

        # Group allowlist. Without ``group_allowed``, group messages are
        # ignored entirely (safer default -- a bot in a group otherwise
        # processes every member's traffic). Use ``*`` to accept any group.
        group_allowed_str = extra.get("group_allowed") or os.getenv("SIMPLEX_GROUP_ALLOWED", "")
        self.group_allow_from = set(_parse_comma_list(group_allowed_str))

        # Direct-chat allowlist: contact ids or display names. Empty means no
        # direct messages are processed unless SIMPLEX_ALLOW_ALL_USERS is set.
        allowed_users_str = extra.get("allowed_users") or os.getenv("SIMPLEX_ALLOWED_USERS", "")
        self.allowed_users = set(_parse_comma_list(allowed_users_str))
        self.allow_all_users = bool(extra.get("allow_all_users")) or os.getenv("SIMPLEX_ALLOW_ALL_USERS", "").strip().lower() in {
            "1",
            "true",
            "yes",
        }

        # Running state
        self._ws = None  # websockets connection
        self._ws_task: Optional[asyncio.Task] = None
        self._health_task: Optional[asyncio.Task] = None
        self._running = False
        self._last_ws_activity = 0.0

        # Bounded ordered set of correlation IDs we minted so the daemon's
        # echo of our own commands is dropped without a second code path.
        self._pending_corr_ids: "OrderedDict[str, None]" = OrderedDict()
        self._max_pending_corr = 200

        # File transfers awaiting rcvFileComplete (keyed by fileId). Populated
        # when a newChatItems event carries an unfinished rcvFileTransfer,
        # consumed when the file finishes downloading.
        self._pending_file_transfers: Dict[int, dict] = {}

        # Correlation tracking for ``_send_command``. Separate from
        # ``_pending_corr_ids`` (which is the upstream cosmetic echo filter)
        # because we actually await responses to commands we send.
        self._pending_responses: Dict[str, asyncio.Future] = {}
        self._corr_counter = 0

        # Text message batching -- concatenate rapid-fire messages into one
        # event before dispatching, mirroring Telegram's batching.
        self._text_batch_delay = float(os.getenv("ENCRE_SIMPLEX_TEXT_BATCH_DELAY", "0.8"))
        self._pending_text_batches: Dict[str, MessageEvent] = {}
        self._pending_text_batch_tasks: Dict[str, asyncio.Task] = {}

        logger.info(
            "SimpleX adapter initialized: url=%s auto_accept=%s groups=%s",
            self.ws_url,
            self.auto_accept,
            "enabled" if self.group_allow_from else "disabled",
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Connect to the simplex-chat daemon and start the WebSocket listener.

        Performs a lazy import of ``websockets``, verifies the daemon URL is
        configured, does a quick open/close connectivity probe, then launches
        the listener and health-monitor background tasks.

        Args:
            is_reconnect: Hint that this is a reconnection attempt; currently
                used only for logging/semantics, the connect path is identical.

        Returns:
            True when the listener and health tasks were started; False when
            ``websockets`` is missing or the daemon is unreachable.
        """
        if not self.ws_url:
            logger.error("SimpleX: SIMPLEX_WS_URL is required")
            return False

        # Quick connectivity check -- try to open and immediately close
        try:
            async with websockets.connect(self.ws_url, open_timeout=10):
                pass
        except Exception as e:
            logger.error("SimpleX: cannot reach daemon at %s: %s", self.ws_url, e)
            return False

        self._running = True
        self._last_ws_activity = time.time()
        self._ws_task = asyncio.create_task(self._ws_listener())
        self._health_task = asyncio.create_task(self._health_monitor())

        self._mark_connected()
        logger.info("SimpleX: connected to %s", self.ws_url)
        return True

    async def disconnect(self) -> None:
        """Stop the WebSocket listener and clean up all background state.

        Cancels the listener and health tasks, closes the live socket, and
        cancels any pending text-batch flush timers and outstanding command
        futures so the event loop can shut down without dangling work.
        """
        self._running = False

        if self._ws_task:
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass

        if self._health_task:
            self._health_task.cancel()
            try:
                await self._health_task
            except asyncio.CancelledError:
                pass

        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

        # Cancel pending text-batch flush timers
        for task in list(self._pending_text_batch_tasks.values()):
            if not task.done():
                task.cancel()
        self._pending_text_batch_tasks.clear()
        self._pending_text_batches.clear()

        # Cancel pending command futures
        for fut in self._pending_responses.values():
            if not fut.done():
                fut.cancel()
        self._pending_responses.clear()

        self._mark_disconnected()
        logger.info("SimpleX: disconnected")

    # ------------------------------------------------------------------
    # WebSocket listener
    # ------------------------------------------------------------------

    async def _ws_listener(self) -> None:
        """Maintain a persistent WebSocket connection to the daemon."""
        backoff = WS_RETRY_DELAY_INITIAL

        while self._running:
            try:
                logger.debug("SimpleX WS: connecting to %s", self.ws_url)
                async with websockets.connect(
                    self.ws_url,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=10,
                ) as ws:
                    self._ws = ws
                    backoff = WS_RETRY_DELAY_INITIAL
                    self._last_ws_activity = time.time()
                    logger.info("SimpleX WS: connected")

                    async for raw in ws:
                        if not self._running:
                            break
                        self._last_ws_activity = time.time()
                        try:
                            msg = json.loads(raw)
                            await self._handle_event(msg)
                        except json.JSONDecodeError:
                            logger.debug("SimpleX WS: invalid JSON: %.100s", raw)
                        except Exception:
                            logger.exception("SimpleX WS: error handling event")

            except asyncio.CancelledError:
                break
            except ConnectionClosed as e:
                if self._running:
                    logger.warning(
                        "SimpleX WS: connection closed: %s (reconnecting in %.0fs)",
                        e,
                        backoff,
                    )
            except Exception as e:
                if self._running:
                    logger.warning(
                        "SimpleX WS: unexpected error: %s (reconnecting in %.0fs)",
                        e,
                        backoff,
                    )
            finally:
                self._ws = None
                # Fail commands that were awaiting a response on the dead
                # socket so callers return immediately instead of burning
                # their full 30-second timeout.
                for fut in list(self._pending_responses.values()):
                    if not fut.done():
                        fut.set_result(None)
                self._pending_responses.clear()

            if self._running:
                jitter = backoff * 0.2 * random.random()
                await asyncio.sleep(backoff + jitter)
                backoff = min(backoff * 2, WS_RETRY_DELAY_MAX)

    # ------------------------------------------------------------------
    # Health monitor
    # ------------------------------------------------------------------

    async def _health_monitor(self) -> None:
        """Observe WebSocket idleness without reconnecting healthy quiet links.

        simplex-chat can legitimately stay application-silent for long periods
        when no messages arrive. The websockets client already sends protocol
        pings (see _ws_listener ping_interval/ping_timeout), so treating lack of
        chat events as a stale connection causes needless reconnect churn.
        """
        while self._running:
            await asyncio.sleep(HEALTH_CHECK_INTERVAL)
            if not self._running:
                break
            elapsed = time.time() - self._last_ws_activity
            if elapsed > HEALTH_CHECK_STALE_THRESHOLD:
                logger.debug("SimpleX: WS application-idle for %.0fs", elapsed)

    # ------------------------------------------------------------------
    # Inbound event handling
    # ------------------------------------------------------------------

    async def _handle_event(self, event: dict) -> None:
        """Dispatch a daemon event to the appropriate handler."""
        # simplex-chat WebSocket messages are usually shaped as:
        #   {"corrId": "...", "resp": {"type": "newChatItems", ...}}
        # Older/examples may put the response fields at top-level. Normalize
        # both forms before dispatching, otherwise inbound chatItems are lost.
        resp = event.get("resp") if isinstance(event.get("resp"), dict) else event
        corr_id = event.get("corrId")

        # Handle correlated responses (replies to our own commands)
        if corr_id and corr_id in self._pending_responses:
            fut = self._pending_responses.pop(corr_id)
            if not fut.done():
                fut.set_result(resp)
            return

        # Cosmetic echo filter: prefixed corrIds are ours but didn't make it
        # into _pending_responses (e.g. fire-and-forget).
        if corr_id and isinstance(corr_id, str) and corr_id.startswith(_CORR_PREFIX):
            self._pending_corr_ids.pop(corr_id, None)
            return

        resp_type = resp.get("type") or event.get("type", "")

        # Auto-accept contact requests
        if resp_type == "contactRequest" and self.auto_accept:
            contact_req = resp.get("contactRequest", {}) or {}
            contact_req_id = contact_req.get("contactRequestId")
            if contact_req_id is not None:
                logger.info(
                    "SimpleX: auto-accepting contact request %s",
                    _redact_id(str(contact_req_id)),
                )
                await self._send_command(f"/accept {contact_req_id}")
            return

        # Early file-descriptor ready: simplex fires this before newChatItems
        # for some file types (especially large files and voice messages
        # transferred via XFTP). Send /freceive immediately so the download
        # starts; the chat item arrives in a subsequent newChatItems event.
        if resp_type == "rcvFileDescrReady":
            rcv_file = resp.get("rcvFileTransfer", {}) or {}
            file_id = rcv_file.get("fileId") if isinstance(rcv_file, dict) else None
            if file_id is not None:
                logger.debug(
                    "SimpleX: rcvFileDescrReady for fileId=%s —sending /freceive",
                    file_id,
                )
                await self._send_fire_and_forget(f"/freceive {file_id}")
            return

        # New messages -- simplex-chat sends "newChatItems" with an array
        if resp_type == "newChatItems":
            chat_items = resp.get("chatItems", []) or []
            if not isinstance(chat_items, list):
                chat_items = [chat_items]
            for item in chat_items:
                try:
                    await self._handle_chat_item(item)
                except Exception:
                    logger.exception("SimpleX: error processing chat item")
            return

        # File transfer completion -- deliver any deferred chat item
        if resp_type == "rcvFileComplete":
            chat_item = resp.get("chatItem", {}) or {}
            chat_item_data = chat_item.get("chatItem", {}) or {}
            file_info = chat_item_data.get("file", {}) or {}
            file_id = file_info.get("fileId") if isinstance(file_info, dict) else None
            if file_id is not None and file_id in self._pending_file_transfers:
                pending = self._pending_file_transfers.pop(file_id)
                file_source = file_info.get("fileSource", {}) or {}
                file_path = file_source.get("filePath") if isinstance(file_source, dict) else None
                if file_path:
                    pending_item_data = pending.get("chatItem", {}) or {}
                    pending_item_data.setdefault("file", {})["fileSource"] = {"filePath": file_path}
                    pending["chatItem"] = pending_item_data
                    try:
                        await self._handle_chat_item(pending)
                    except Exception:
                        logger.exception("SimpleX: error processing deferred file message")
            return

        if resp_type:
            logger.debug("SimpleX: unhandled event type: %s", resp_type)

    async def _handle_chat_item(self, chat_item: dict) -> None:
        """Process a single chat item from a newChatItems event."""
        chat_info = chat_item.get("chatInfo", {}) or {}
        chat_item_data = chat_item.get("chatItem", {}) or {}

        chat_type = chat_info.get("type", "")

        meta = chat_item_data.get("meta", {}) or {}
        content = chat_item_data.get("content", {}) or {}
        msg_content = content.get("msgContent", {}) or {}

        # Filter out our own messages
        item_direction = chat_item_data.get("chatDir", {}) or {}
        direction_type = item_direction.get("type", "") if isinstance(item_direction, dict) else ""
        if direction_type in ("directSnd", "groupSnd"):
            return

        # Only process received messages
        content_type = content.get("type", "") if isinstance(content, dict) else ""
        if content_type != "rcvMsgContent":
            return

        # Text content
        text = ""
        msg_type_str = msg_content.get("type", "") if isinstance(msg_content, dict) else ""
        if msg_type_str in ("text", "file", "image", "voice", "link", "video"):
            text = msg_content.get("text", "")

        if not text and msg_type_str not in ("image", "file", "voice"):
            return

        # Sender + chat IDs
        sender_id = ""
        sender_name = ""
        chat_id = ""
        is_group = False

        if chat_type == "direct":
            contact = chat_info.get("contact", {}) or {}
            sender_id = str(contact.get("contactId", ""))
            sender_name = contact.get("localDisplayName", "") or contact.get("profile", {}).get("displayName", "")
            chat_id = sender_id

            # Direct-chat allowlist: match by contact id or display name;
            # `*` or SIMPLEX_ALLOW_ALL_USERS opens direct messages entirely.
            if not self.allow_all_users and "*" not in self.allowed_users:
                if sender_id not in self.allowed_users and sender_name not in self.allowed_users:
                    logger.debug("SimpleX: ignoring DM from non-allowed contact %s", _redact_id(sender_id))
                    return
        elif chat_type == "group":
            group_info = chat_info.get("groupInfo", {}) or {}
            group_id = str(group_info.get("groupId", ""))
            chat_id = f"group:{group_id}"
            is_group = True

            member = item_direction.get("groupMember", {}) or {}
            sender_id = str(member.get("memberId", ""))
            sender_name = member.get("localDisplayName", "") or member.get("memberProfile", {}).get("displayName", "")

            # Group allowlist
            if self.group_allow_from:
                if "*" not in self.group_allow_from and group_id not in self.group_allow_from:
                    logger.debug(
                        "SimpleX: group %s not in allowlist",
                        _redact_id(group_id),
                    )
                    return
            else:
                logger.debug("SimpleX: ignoring group message (no SIMPLEX_GROUP_ALLOWED)")
                return
        else:
            logger.debug("SimpleX: unhandled chat type: %s", chat_type)
            return

        if not sender_id:
            logger.debug("SimpleX: ignoring message with no sender")
            return

        # File / image / voice attachment handling. File info is at
        # chatItem.chatItem.file (sibling of meta, content, chatDir).
        media_urls: List[str] = []
        media_types: List[str] = []
        file_info = chat_item_data.get("file")

        if file_info and isinstance(file_info, dict):
            file_source = file_info.get("fileSource", {}) or {}
            file_path = file_source.get("filePath") if isinstance(file_source, dict) else None
            file_name = file_info.get("fileName", "")
            file_id = file_info.get("fileId")

            ext = ""
            if file_path:
                ext = Path(file_path).suffix.lower()
            if not ext and file_name:
                ext = Path(file_name).suffix.lower()

            # Voice notes typically arrive before the file finishes
            # downloading. Defer the message until rcvFileComplete fires.
            if not file_path and _is_audio_ext(ext) and file_id is not None:
                logger.info(
                    "SimpleX: voice file %d not yet received, accepting transfer",
                    file_id,
                )
                self._pending_file_transfers[file_id] = chat_item
                # Fire-and-forget: simplex-chat does not return a corrId reply
                # for /freceive, so awaiting one would block the event loop.
                await self._send_fire_and_forget(f"/freceive {file_id}")
                return

            if file_path:
                ext = Path(file_path).suffix.lower() or (Path(file_name).suffix.lower() if file_name else "")
                if _is_image_ext(ext):
                    media_urls.append(file_path)
                    media_types.append(f"image/{ext.lstrip('.')}")
                elif _is_audio_ext(ext):
                    media_urls.append(file_path)
                    media_types.append(f"audio/{ext.lstrip('.')}")
                else:
                    media_urls.append(file_path)
                    media_types.append("application/octet-stream")

        # Source
        chat_name = sender_name
        if is_group:
            group_info = chat_info.get("groupInfo", {}) or {}
            chat_name = group_info.get("localDisplayName", "") or group_info.get("groupProfile", {}).get("displayName", chat_id)

        source = self.build_source(
            chat_id=chat_id,
            chat_name=chat_name,
            chat_type="group" if is_group else "dm",
            user_id=sender_id,
            user_name=sender_name or sender_id,
        )

        # Message type
        msg_type = MessageType.TEXT
        if media_types:
            if any(mt.startswith("audio/") for mt in media_types):
                msg_type = MessageType.VOICE
            elif any(mt.startswith("image/") for mt in media_types):
                msg_type = MessageType.PHOTO
            else:
                # Catch-all: non-image/non-audio files (tagged
                # application/octet-stream above) are documents so run.py's
                # document-context injection surfaces the file to the agent.
                msg_type = MessageType.DOCUMENT

        # Timestamp
        ts_str = meta.get("itemTs") or meta.get("createdAt", "")
        try:
            if ts_str:
                timestamp = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            else:
                timestamp = datetime.now(tz=timezone.utc)
        except (ValueError, AttributeError):
            timestamp = datetime.now(tz=timezone.utc)

        item_id = meta.get("itemId")
        msg_event = MessageEvent(
            source=source,
            text=text or "",
            message_type=msg_type,
            media_urls=media_urls,
            media_types=media_types,
            timestamp=timestamp,
            message_id=str(item_id) if item_id is not None else None,
            raw_message=chat_item,
        )

        logger.debug(
            "SimpleX: message from %s in %s: %s",
            _redact_id(sender_id),
            chat_id[:20],
            (text or "")[:50],
        )

        # Batch consecutive text messages so the agent sees one combined
        # message instead of dropping earlier ones when the user pastes
        # several lines in quick succession.
        if msg_type == MessageType.TEXT and text:
            self._enqueue_text_event(msg_event)
        else:
            await self.handle_message(msg_event)

    # ------------------------------------------------------------------
    # Text message batching
    # ------------------------------------------------------------------

    text_batch_session_key = False
    text_batch_track_chunk_len = False

    async def _flush_text_batch(self, key: str) -> None:
        """Wait for the quiet period then dispatch the aggregated text."""
        current_task = asyncio.current_task()
        try:
            await asyncio.sleep(self._text_batch_delay)
            event = self._pending_text_batches.pop(key, None)
            if not event:
                return
            logger.info(
                "Flushing text batch %s (%d chars)",
                key,
                len(event.text or ""),
            )
            await self.handle_message(event)
        finally:
            if self._pending_text_batch_tasks.get(key) is current_task:
                self._pending_text_batch_tasks.pop(key, None)

    # ------------------------------------------------------------------
    # Command interface
    # ------------------------------------------------------------------

    def _make_corr_id(self) -> str:
        """Mint a new correlation ID and remember it for echo-filtering.

        We add every minted id to ``_pending_corr_ids`` so the inbound event
        loop can drop the daemon's echo of our own commands without
        ever invoking ``_handle_chat_item``. The ordered set is bounded --
        when it grows past ``_max_pending_corr``, the oldest ids are evicted.
        """
        self._corr_counter += 1
        corr_id = f"{_CORR_PREFIX}{self._corr_counter}-{int(time.time() * 1000)}"
        self._pending_corr_ids[corr_id] = None
        while len(self._pending_corr_ids) > self._max_pending_corr:
            self._pending_corr_ids.popitem(last=False)
        return corr_id

    async def _send_ws(self, payload: dict) -> None:
        """Fire-and-forget JSON payload write.

        Drops cleanly when the WebSocket is missing or already closed; the
        caller never has to handle reconnection -- the ``_ws_listener``
        loop does that out of band.
        """
        ws = self._ws
        if not ws:
            logger.debug("SimpleX: WS send dropped (not connected)")
            return
        try:
            await ws.send(json.dumps(payload))
        except Exception as e:
            logger.warning("SimpleX: WS send error: %s", e)

    async def _send_command(self, command: str, timeout: float = 30.0) -> Optional[dict]:
        """Send a command and await the correlated daemon response.

        A correlation ID is minted and registered in ``_pending_responses`` so
        the listener can resolve the matching future when the daemon replies.

        Args:
            command: The simplex-chat command string to send.
            timeout: Maximum seconds to wait for the correlated response.

        Returns:
            The daemon's response dict, or ``None`` on timeout / not-connected /
            send failure (a warning is logged in those cases).
        """
        ws = self._ws
        if not ws:
            logger.warning("SimpleX: command sent but WebSocket not connected")
            return None

        corr_id = self._make_corr_id()
        payload = json.dumps({"corrId": corr_id, "cmd": command})

        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending_responses[corr_id] = fut

        try:
            await ws.send(payload)
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("SimpleX: command timed out: %s", command[:50])
            return None
        except Exception as e:
            logger.warning("SimpleX: command failed: %s -- %s", command[:50], e)
            return None
        finally:
            self._pending_responses.pop(corr_id, None)
            self._pending_corr_ids.pop(corr_id, None)

    async def _send_fire_and_forget(self, command: str) -> None:
        """Send a command without waiting for a correlated response.

        Use this for commands the daemon never sends a corrId reply for,
        such as ``/freceive``. Awaiting a corr-id reply on those would
        stall the event loop for the full command timeout.
        """
        corr_id = self._make_corr_id()
        await self._send_ws({"corrId": corr_id, "cmd": command})

    # ------------------------------------------------------------------
    # Outbound -- text
    # ------------------------------------------------------------------

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a text message.

        If *content* contains ``MEDIA:<path>`` tags (embedded by TTS / audio
        tools to signal file attachments), they are stripped from the text
        body and sent as native voice notes or documents.

        Text goes through the structured ``/_send @<id> json [...]`` (direct)
        or ``/_send #<id> json [...]`` (group) form built by
        :func:`_send_command_for`, which addresses numeric ids reliably and
        carries native ``quotedItemId`` reply references when ``reply_to``
        names a received chat item id.

        The text call is fire-and-forget at the WebSocket level: the daemon
        doesn't always return a corrId reply for chat commands, and waiting
        for one would serialise all outbound traffic behind a 30-second
        timeout.

        Args:
            chat_id: Target conversation ID. Group IDs are prefixed ``group:``;
                everything else is treated as a direct contact ID.
            content: The text body. ``MEDIA:<path>`` tags are expanded into
                native voice/document attachments and then stripped from text.
            reply_to: Received chat item id to quote as a native SimpleX reply.
            metadata: Optional arbitrary metadata map (currently unused).

        Returns:
            A :class:`SendResult` describing success or the first attachment
            failure encountered.
        """
        _voice_exts = {".ogg", ".mp3", ".wav", ".m4a", ".opus"}
        media_paths = re.findall(r"MEDIA:(\S+)", content)
        if media_paths:
            content = re.sub(r"MEDIA:\S+", "", content).strip()

        if content:
            composed: Dict[str, Any] = {"msgContent": {"type": "text", "text": content}}
            try:
                quoted_item_id = int(str(reply_to).strip()) if reply_to else None
            except (TypeError, ValueError):
                quoted_item_id = None
            if quoted_item_id is not None:
                composed["quotedItemId"] = quoted_item_id
            await self._send_fire_and_forget(_send_command_for(chat_id, [composed]))

        for path in media_paths:
            is_voice = os.path.splitext(path)[1].lower() in _voice_exts
            if is_voice:
                media_result = await self.send_voice(chat_id, path)
            else:
                media_result = await self.send_document(chat_id, path)
            if not media_result.success:
                return media_result

        return SendResult(success=True)

    @staticmethod
    def _resp_error(resp: Optional[dict]) -> Optional[str]:
        """Return a human-readable error when *resp* is a daemon error reply.

        Args:
            resp: Response dict returned by `_send_command`.

        Returns:
            An error string for ``chatCmdError`` / ``chatError`` replies,
            otherwise ``None``.
        """
        if not isinstance(resp, dict):
            return None
        chat_error = resp.get("chatError")
        if resp.get("type") in ("chatCmdError", "chatError") or chat_error:
            return json.dumps(chat_error if chat_error is not None else resp)[:300]
        return None

    @staticmethod
    def _new_item_id(resp: Optional[dict]) -> Optional[str]:
        """Extract the sent chat item id from a ``newChatItems`` response."""
        if not isinstance(resp, dict):
            return None
        items = resp.get("chatItems")
        if isinstance(items, list) and items:
            item = items[0].get("chatItem", {}) if isinstance(items[0], dict) else {}
            item_id = (item.get("meta") or {}).get("itemId") if isinstance(item, dict) else None
            if item_id is not None:
                return str(item_id)
        return None

    # ------------------------------------------------------------------
    # Outbound -- media
    # ------------------------------------------------------------------

    @staticmethod
    def _prepare_image(file_path: str) -> tuple[str, str]:
        """Ensure *file_path* is a PNG and return ``(png_path, thumb_data_uri)``.

        SimpleX clients can't display WebP and a few other formats inline.
        This converts to PNG when needed and generates a small JPEG thumbnail
        for the ``image`` field in the ``/_send`` payload so the chat shows
        an inline preview.

        Args:
            file_path: Path to the source image on the local filesystem.

        Returns:
            A ``(png_path, thumb_data_uri)`` tuple where ``png_path`` is the
            (possibly converted) PNG file to upload and ``thumb_data_uri`` is a
            ``data:`` URI of the inline preview.
        """
        p = Path(file_path)
        png_path = file_path

        img = Image.open(file_path)
        if p.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            png_path = str(p.with_suffix(".png"))
            img.save(png_path, "PNG")
        thumb = img.copy()
        thumb.thumbnail((128, 128))

        buf = io.BytesIO()
        thumb.save(buf, "JPEG", quality=70)
        thumb_uri = "data:image/jpg;base64," + base64.b64encode(buf.getvalue()).decode()

        return png_path, thumb_uri

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send an image. Supports ``file://`` URLs and ``http(s)://`` URLs.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).
            image_url: Source image, either ``file://<path>`` or an
                ``http(s)://`` URL that will be downloaded and cached.
            caption: Optional text caption shown beneath the image.
            kwargs: Forwarded for signature parity with the base adapter.

        Returns:
            A :class:`SendResult` reporting success or the failure reason.
        """
        from urllib.parse import unquote

        if image_url.startswith("file://"):
            file_path = unquote(image_url[7:])
        else:
            try:
                from encre.pluginapi.gateway import cache_image_from_url

                file_path = await cache_image_from_url(image_url)
            except Exception as e:
                logger.warning("SimpleX: failed to download image: %s", e)
                return SendResult(success=False, error=str(e))

        if not file_path or not Path(file_path).exists():
            return SendResult(success=False, error="Image file not found")

        png_path, thumb_uri = self._prepare_image(file_path)

        # /_send addresses by numeric ID, unlike /f which accepts display names.
        composed = [
            {
                "filePath": png_path,
                "msgContent": {
                    "type": "image",
                    "image": thumb_uri,
                    "text": caption or "",
                },
            }
        ]

        result = await self._send_command(_send_command_for(chat_id, composed))
        error = self._resp_error(result)
        if result is not None and error is None:
            return SendResult(success=True, message_id=self._new_item_id(result))
        return SendResult(success=False, error=error or "Failed to send image")

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a local image file via SimpleX.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).
            image_path: Filesystem path of the image to send.
            caption: Optional text caption.
            reply_to: Accepted for signature parity; media messages do not quote replies.
            kwargs: Forwarded to :meth:`send_image`.

        Returns:
            A :class:`SendResult` reporting success or the failure reason.
        """
        return await self.send_image(chat_id, f"file://{image_path}", caption=caption, **kwargs)

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a video file via SimpleX (as a file attachment).

        SimpleX has no dedicated video message type, so the video is delivered
        as a generic file attachment.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).
            video_path: Filesystem path of the video to send.
            caption: Optional text caption.
            reply_to: Accepted for signature parity; media messages do not quote replies.
            kwargs: Forwarded to :meth:`send_document`.

        Returns:
            A :class:`SendResult` reporting success or the failure reason.
        """
        return await self.send_document(chat_id, video_path, caption=caption)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        filename: Optional[str] = None,
        **kwargs,
    ) -> SendResult:
        """Send a document/file attachment.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).
            file_path: Filesystem path of the file to send.
            caption: Optional text caption shown with the file.
            filename: Optional explicit filename; defaults to the path's name.
            kwargs: Forwarded for signature parity with the base adapter.

        Returns:
            A :class:`SendResult` reporting success or the failure reason.
        """
        if not Path(file_path).exists():
            return SendResult(success=False, error="File not found")

        composed = [
            {
                "filePath": file_path,
                "msgContent": {"type": "file", "text": caption or ""},
            }
        ]
        result = await self._send_command(_send_command_for(chat_id, composed))
        error = self._resp_error(result)
        if result is not None and error is None:
            return SendResult(success=True, message_id=self._new_item_id(result))
        return SendResult(success=False, error=error or "Failed to send document")

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        duration: int = 0,
        **kwargs,
    ) -> SendResult:
        """Send an audio file as a SimpleX voice note (plays inline).

        SimpleX distinguishes a generic file attachment (``type: "file"``)
        from an inline voice note (``type: "voice"``). ``/f`` would deliver
        a downloadable file; the structured ``/_send`` form with
        ``msgContent.type == "voice"`` produces the voice-note player.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).
            audio_path: Filesystem path of the audio file to send.
            caption: Optional text caption shown with the voice note.
            reply_to: Accepted for signature parity; media messages do not quote replies.
            duration: Duration of the clip in seconds, for the player UI.
            kwargs: Forwarded for signature parity with the base adapter.

        Returns:
            A :class:`SendResult` reporting success or the failure reason.
        """
        if not Path(audio_path).exists():
            return SendResult(success=False, error="Voice file not found")

        composed = [
            {
                "msgContent": {
                    "type": "voice",
                    "text": caption or "",
                    "duration": duration,
                },
                "fileSource": {"filePath": audio_path},
            }
        ]
        result = await self._send_command(_send_command_for(chat_id, composed))
        error = self._resp_error(result)
        if result is not None and error is None:
            return SendResult(success=True, message_id=self._new_item_id(result))
        return SendResult(success=False, error=error or "Failed to send voice message")

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """No-op typing indicator.

        SimpleX's protocol exposes no typing-indicator API, so this method
        exists only to satisfy the base adapter's interface.

        Args:
            chat_id: Target conversation ID (ignored).
            metadata: Optional metadata map (ignored).
        """

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Return basic chat info for a conversation.

        Args:
            chat_id: Target conversation ID (``group:`` prefix for groups).

        Returns:
            A dict with ``chat_id``, ``type`` (``"group"`` or ``"dm"``) and a
            best-effort ``name``.
        """
        if chat_id.startswith("group:"):
            return {"chat_id": chat_id, "type": "group", "name": chat_id[6:]}
        return {"chat_id": chat_id, "type": "dm", "name": chat_id}


# ---------------------------------------------------------------------------
# Plugin entry-point hooks
# ---------------------------------------------------------------------------


def _resolve_ws_url(config) -> str:
    """Resolve the daemon WebSocket URL from config, env, or the local default."""
    extra = getattr(config, "extra", {}) or {}
    return (extra.get("ws_url") or os.getenv("SIMPLEX_WS_URL") or DEFAULT_WS_URL).rstrip("/")


def check_requirements() -> bool:
    """Report whether the SimpleX runtime dependencies are available.

    ``websockets`` and Pillow are imported at module load, so reaching this
    probe means both loaded.
    """
    return True


def validate_config(config) -> bool:
    """Validate that the platform config has enough info to connect."""
    return bool(_resolve_ws_url(config))


def is_connected(config) -> bool:
    """Check whether SimpleX is configured (env or config.yaml)."""
    return bool(_resolve_ws_url(config))


async def _standalone_send(
    pconfig,
    chat_id: str,
    message: str,
    *,
    thread_id: Optional[str] = None,
    media_files: Optional[List[str]] = None,
    force_document: bool = False,
) -> Dict[str, Any]:
    """Open an ephemeral WebSocket to the daemon, send, and close.

    Args:
        pconfig: The platform configuration carrying the daemon URL.
        chat_id: Target conversation ID (``group:`` prefix for groups).
        message: The text body to deliver.
        thread_id: Accepted for signature parity; not used by SimpleX.
        media_files: Accepted for parity; only the text body is delivered,
            because file transfers need the daemon's filesystem-backed flow.
        force_document: Accepted for parity; not used here.

    Returns:
        A dict with ``{"success": True, "platform": "simplex", "chat_id": ...}``
        on success, or ``{"error": "<reason>"}`` on failure.
    """

    extra = getattr(pconfig, "extra", {}) or {}
    ws_url = (extra.get("ws_url") or os.getenv("SIMPLEX_WS_URL") or DEFAULT_WS_URL).rstrip("/")

    try:
        composed = [{"msgContent": {"type": "text", "text": message}}]
        cmd_str = _send_command_for(chat_id, composed)

        payload = {
            "corrId": f"{_CORR_PREFIX}snd-{int(time.time() * 1000)}",
            "cmd": cmd_str,
        }

        async with websockets.connect(ws_url, open_timeout=10, close_timeout=5) as ws:
            await ws.send(json.dumps(payload))
            # Give the daemon a moment to process the command before closing.
            await asyncio.sleep(0.5)

        return {"success": True, "platform": "simplex", "chat_id": chat_id}
    except Exception as e:
        return {"error": f"SimpleX send failed: {e}"}


def interactive_setup() -> None:
    """Minimal stdin wizard for ``encre setup gateway`` -> SimpleX.

    Prompts for the WebSocket URL and the optional allowlist / groups /
    auto-accept / home channel. Writes to ``data dir/.env`` via
    ``encre.config``.
    """
    print()
    print("SimpleX Chat setup")
    print("------------------")
    print("Requirements:")
    print("  1. simplex-chat daemon running (e.g. `simplex-chat -p 5225`).")
    print("  2. Python package `websockets` installed (`pip install websockets`).")
    print()

    def _prompt(var: str, prompt: str, *, secret: bool = False) -> None:
        """Read one env-var value from stdin and persist it.

        Used to drive the SimpleX interactive setup wizard: each call
        prints the supplied prompt followed by a "keep current" hint when a
        value already exists, reads one line, and only overwrites the env
        var when the user supplied a non-empty answer.  A ``secret`` field
        is routed through :func:`encre.secret_prompt.masked_secret_prompt`
        so the daemon token (or connection URL with an embedded token) is
        not echoed on the terminal.  ``EOFError`` and ``KeyboardInterrupt``
        during a read abort the wizard cleanly by returning ``None`` --
        the outer ``interactive_setup`` proceeds with whatever values were
        collected so far, so a mid-wizard Ctrl-C never leaves the env
        store half-updated beyond the point of interruption.

        Args:
            var: Environment-variable name to write.
            prompt: Prompt text shown to the user.
            secret: When ``True``, use masked input.
        """
        existing = get_env_value(var) if callable(get_env_value) else None
        suffix = " [keep current]" if existing else ""
        try:
            if secret:
                from encre.pluginapi.system import masked_secret_prompt

                value = masked_secret_prompt(f"{prompt}{suffix}: ")
            else:
                value = input(f"{prompt}{suffix}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if value:
            save_env_value(var, value)

    _prompt("SIMPLEX_WS_URL", "Daemon WebSocket URL (default ws://127.0.0.1:5225)")
    _prompt("SIMPLEX_ALLOWED_USERS", "Allowed contactIds or display names (comma-separated; blank=skip)")
    _prompt(
        "SIMPLEX_GROUP_ALLOWED",
        "Allowed group IDs (comma-separated, or '*' for any; blank=disable groups)",
    )
    _prompt(
        "SIMPLEX_AUTO_ACCEPT",
        "Auto-accept incoming contact requests? (true/false, default true)",
    )
    _prompt("SIMPLEX_HOME_CHANNEL", "Home channel contact/group ID (or empty)")
    print("Done. Make sure the simplex-chat daemon is running before starting the encre.gateway.")


def _build_adapter(config):
    """Registry factory that constructs a :class:`SimplexAdapter`.

    Args:
        config: The platform configuration object supplied by the registry.

    Returns:
        A fully constructed :class:`SimplexAdapter` instance.
    """
    return SimplexAdapter(config)
