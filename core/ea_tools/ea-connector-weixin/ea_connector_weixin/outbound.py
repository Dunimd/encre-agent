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

"""Outbound delivery and media mixin for ``WeixinAdapter``."""

import asyncio




import time

import uuid


from pathlib import Path

from typing import Any, Dict, List, Optional


from encre.pluginapi.gateway import (
    SendResult,
)


from .common import (
    SESSION_EXPIRED_ERRCODE,
    RATE_LIMIT_ERRCODE,
    _is_stale_session_ret,
    TYPING_START,
    TYPING_STOP,
    _safe_id,
)
from .api import (
    _send_message,
    _send_typing,
    _get_config,
)
from .markdown import (
    _normalize_markdown_blocks,
    _wrap_copy_friendly_lines_for_weixin,
    _split_text_for_weixin_delivery,
)
from .media import _WeixinMediaMixin
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class _WeixinOutboundMixin(_WeixinMediaMixin):
    """Outbound delivery and media mixin for ``WeixinAdapter``."""

    async def _maybe_fetch_typing_ticket(self, user_id: str, context_token: Optional[str]) -> None:
        """Pre-fetch a typing ticket for a peer that just messaged.

        Fetching ahead of need means `send_typing` can fire without an
        extra round trip while the agent is still thinking. The call is best
        effort and failures are debug-logged only.

        Args:
            user_id: Peer that sent the inbound message.
            context_token: Token carried by that message, when present.
        """
        if not self._poll_session or not self._token:
            return
        if self._typing_cache.get(user_id):
            return
        try:
            response = await _get_config(
                self._poll_session,
                base_url=self._base_url,
                token=self._token,
                user_id=user_id,
                context_token=context_token,
            )
            typing_ticket = str(response.get("typing_ticket") or "")
            if typing_ticket:
                self._typing_cache.set(user_id, typing_ticket)
        except Exception as exc:
            logger.debug('%s getConfig failed for %s: %s', self.name, _safe_id(user_id), exc)

    def _split_text(self, content: str) -> List[str]:
        """Split content using this adapter's configured delivery mode.

        Thin binding from the instance configuration onto
        `_split_text_for_weixin_delivery`, which owns all the splitting
        policy.

        Args:
            content: Assistant output to split.

        Returns:
            The ordered chunks, each within `MAX_MESSAGE_LENGTH`.
        """
        return _split_text_for_weixin_delivery(
            content,
            self.MAX_MESSAGE_LENGTH,
            self._split_multiline_messages,
        )

    def _rate_limit_cooldown_remaining(self) -> float:
        """Seconds left on the outbound rate-limit circuit breaker.

        Args:
            No arguments; reads monotonic state.

        Returns:
            Non-negative seconds until the breaker closes.
        """
        return max(0.0, self._rate_limit_circuit_until - time.monotonic())

    def _rate_limit_error(self) -> RuntimeError:
        """Build a descriptive error for a send blocked by the breaker.

        Args:
            No arguments; reads the current cooldown.

        Returns:
            A `RuntimeError` naming how long the caller must wait.
        """
        return RuntimeError(f"iLink sendmessage rate limited; cooldown active for {self._rate_limit_cooldown_remaining():.1f}s")

    def _open_rate_limit_circuit(self) -> None:
        """Open the outbound breaker for the configured cooldown window.

        Uses ``max`` rather than assignment so that overlapping rate-limit
        signals never shorten an already-running cooldown.

        Disabled when the configured open duration is non-positive.
        """
        if self._rate_limit_circuit_open_seconds <= 0:
            return
        self._rate_limit_circuit_until = max(
            self._rate_limit_circuit_until,
            time.monotonic() + self._rate_limit_circuit_open_seconds,
        )

    def _record_rate_limit_event(self) -> bool:
        """Record a genuine iLink rate limit and report whether the breaker opened.

        Only events inside a sliding window are considered, so a trickle of
        isolated limits does not accumulate. The threshold comparison is
        inclusive, so hitting the threshold exactly opens the circuit.

        Returns:
            ``True`` when this call opened the breaker.
        """
        now = time.monotonic()
        window_start = now - self._rate_limit_circuit_window_seconds
        self._rate_limit_events = [ts for ts in self._rate_limit_events if ts >= window_start]
        self._rate_limit_events.append(now)
        if len(self._rate_limit_events) >= self._rate_limit_circuit_threshold:
            self._open_rate_limit_circuit()
            return self._rate_limit_cooldown_remaining() > 0
        return False

    def _reset_rate_limit_circuit(self) -> None:
        """Close the breaker after a successful send.

        Clearing both the event window and the deadline on success is what
        keeps a brief burst from permanently throttling the adapter.
        """
        self._rate_limit_events.clear()
        self._rate_limit_circuit_until = 0.0

    async def _send_text_chunk(
        self,
        *,
        chat_id: str,
        chunk: str,
        context_token: Optional[str],
        client_id: str,
    ) -> None:
        """Send one text chunk under the adapter-wide outbound gate.

        Serialising all outbound text through a single lock keeps the two
        concurrent senders common in Encre -- the stream consumer and a
        cron-triggered push -- from racing iLink's per-session limits.

        On session-expired errors, automatically retries
        *without* ``context_token``: iLink accepts tokenless sends as a
        degraded fallback, which keeps cron-initiated push messages working
        even when no user message has refreshed the session recently.

        Args:
            chat_id: Destination peer.
            chunk: One already-split text chunk.
            context_token: Token to echo, or ``None``.
            client_id: Client idempotency id.
        """
        async with self._send_text_gate:
            await self._send_text_chunk_locked(
                chat_id=chat_id,
                chunk=chunk,
                context_token=context_token,
                client_id=client_id,
            )

    async def _send_text_chunk_locked(
        self,
        *,
        chat_id: str,
        chunk: str,
        context_token: Optional[str],
        client_id: str,
    ) -> None:
        """Send a chunk while the adapter-wide outbound text gate is held.

        Retry policy per attempt:

        - Check the breaker first; a send attempted during cooldown is
          pointless and only extends it.
        - Session-expired (``-14`` or the stale sentinel) triggers exactly one
          retry without the ``context_token``, and the poisoned token is
          evicted from the store so it is not reused.
        - Genuine rate limit (``-2``) backs off by a fixed 3x multiplier and
          records the event against the sliding-window breaker. The error is
          recorded before breaking so an exhausted loop raises a descriptive
          `RuntimeError` instead of falling through to the assertion.
        - Any other exception uses linear backoff scaled by attempt number.

        On success the breaker is reset, so a clean send immediately restores
        full throughput.

        Raises:
            RuntimeError: When retries are exhausted or the breaker is open.
        """
        last_error: Optional[Exception] = None
        retried_without_token = False
        for attempt in range(self._send_chunk_retries + 1):
            if self._rate_limit_cooldown_remaining() > 0:
                raise self._rate_limit_error()
            try:
                resp = await _send_message(
                    self._send_session,
                    base_url=self._base_url,
                    token=self._token,
                    to=chat_id,
                    text=chunk,
                    context_token=context_token,
                    client_id=client_id,
                )
                # Check iLink response for session-expired error
                if resp and isinstance(resp, dict):
                    ret = resp.get("ret")
                    errcode = resp.get("errcode")
                    if (
                        ret is not None
                        and ret
                        not in {
                            0,
                        }
                    ) or (
                        errcode is not None
                        and errcode
                        not in {
                            0,
                        }
                    ):
                        is_session_expired = (
                            ret == SESSION_EXPIRED_ERRCODE
                            or errcode == SESSION_EXPIRED_ERRCODE
                            or _is_stale_session_ret(ret, errcode, resp.get("errmsg"))
                        )
                        # Session expired: strip token and retry once.
                        if is_session_expired and not retried_without_token and context_token:
                            retried_without_token = True
                            context_token = None
                            # The token is known-bad, so drop it from the
                            # store rather than retrying with it later.
                            self._token_store._cache.pop(self._token_store._key(self._account_id, chat_id), None)
                            logger.warning(
                                '%s session expired for %s; retrying without context_token',
                                self.name,
                                _safe_id(chat_id),
                            )
                            continue
                        # Rate limit (-2): backoff and retry.
                        is_rate_limited = ret == RATE_LIMIT_ERRCODE or errcode == RATE_LIMIT_ERRCODE
                        if is_rate_limited:
                            errmsg = resp.get("errmsg") or resp.get("msg") or "rate limited"
                            # Record the error so we raise a descriptive
                            # RuntimeError (instead of AssertionError) if the
                            # loop exhausts with the server still rate-limiting.
                            last_error = RuntimeError(f"iLink sendmessage rate limited: ret={ret} errcode={errcode} errmsg={errmsg}")
                            if self._record_rate_limit_event():
                                last_error = self._rate_limit_error()
                                break
                            if attempt >= self._send_chunk_retries:
                                break
                            wait = self._send_chunk_retry_delay_seconds * 3  # 3x backoff for rate limit
                            logger.warning(
                                '%s rate limited for %s; backing off %.1fs before retry',
                                self.name,
                                _safe_id(chat_id),
                                wait,
                            )
                            await asyncio.sleep(wait)
                            continue
                        errmsg = resp.get("errmsg") or resp.get("msg") or "unknown error"
                        raise RuntimeError(f"iLink sendmessage error: ret={ret} errcode={errcode} errmsg={errmsg}")
                self._reset_rate_limit_circuit()
                return
            except Exception as exc:
                last_error = exc
                if attempt >= self._send_chunk_retries:
                    break
                wait = self._send_chunk_retry_delay_seconds * (attempt + 1)
                logger.warning(
                    '%s send chunk failed to=%s attempt=%d/%d, retrying in %.2fs: %s',
                    self.name,
                    _safe_id(chat_id),
                    attempt + 1,
                    self._send_chunk_retries + 1,
                    wait,
                    exc,
                )
                if wait > 0:
                    await asyncio.sleep(wait)
        assert last_error is not None
        raise last_error

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a message to a peer, delivering media before text.

        This is the outbound entry point whose
        `SendResult` is consumed by
        `GatewayStreamConsumer`.

        Order of work: resolve the peer token, extract inline ``MEDIA:`` tags
        and bare local paths, deliver attachments first, then the text
        split into chunks. Delivering media first matches WeChat's rendering
        order for human-authored messages, where an attachment precedes its
        caption.

        Attachment failures are logged and skipped rather than aborting the
        whole send: losing one image should not prevent the accompanying text
        from arriving. A text failure, by contrast, propagates as a failed
        `SendResult` so the consumer can
        report it.

        Args:
            chat_id: Destination peer id.
            content: Raw assistant output, which may embed media references.
            reply_to: Quoted message id; unused, since iLink reply threading
                is not available on this path.
            metadata: Caller metadata, passed through to media sends.

        Returns:
            A successful result carrying the last client id, or a failed result
            naming the error.
        """
        if not self._send_session or not self._token:
            return SendResult(success=False, error="Not connected")
        context_token = self._token_store.get(self._account_id, chat_id)
        last_message_id: Optional[str] = None

        # Extract MEDIA: tags and bare local file paths before text delivery.
        media_files, cleaned_content = self.extract_media(content)
        media_files = self.filter_media_delivery_paths(media_files)
        _, image_cleaned = self.extract_images(cleaned_content)
        local_files, final_content = self.extract_local_files(image_cleaned)
        local_files = self.filter_local_delivery_paths(local_files)

        # Extension buckets decide which send helper handles each attachment,
        # since iLink needs a distinct media_type per shape.
        _AUDIO_EXTS = {".ogg", ".opus", ".mp3", ".wav", ".m4a", ".flac"}
        _VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".3gp"}
        _IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

        async def _deliver_media(path: str, is_voice: bool = False) -> None:
            """Route one local attachment to the matching send helper.

            Args:
                path: Local file path to deliver.
                is_voice: Marks a voice attachment, which overrides the
                    extension-based guess.
            """
            ext = Path(path).suffix.lower()
            if is_voice or ext in _AUDIO_EXTS:
                await self.send_voice(chat_id=chat_id, audio_path=path, metadata=metadata)
            elif ext in _VIDEO_EXTS:
                await self.send_video(chat_id=chat_id, video_path=path, metadata=metadata)
            elif ext in _IMAGE_EXTS:
                await self.send_image_file(chat_id=chat_id, image_path=path, metadata=metadata)
            else:
                await self.send_document(chat_id=chat_id, file_path=path, metadata=metadata)

        try:
            # Deliver extracted MEDIA: attachments first.
            for media_path, is_voice in media_files:
                try:
                    await _deliver_media(media_path, is_voice)
                except Exception as exc:
                    logger.warning('%s media delivery failed for %s: %s', self.name, media_path, exc)

            # Deliver bare local file paths.
            for file_path in local_files:
                try:
                    await _deliver_media(file_path, is_voice=False)
                except Exception as exc:
                    logger.warning('%s local file delivery failed for %s: %s', self.name, file_path, exc)

            # Deliver text content.
            chunks = [c for c in self._split_text(self.format_message(final_content)) if c and c.strip()]
            for idx, chunk in enumerate(chunks):
                client_id = f"encre-weixin-{uuid.uuid4().hex}"
                await self._send_text_chunk(
                    chat_id=chat_id,
                    chunk=chunk,
                    context_token=context_token,
                    client_id=client_id,
                )
                last_message_id = client_id
                # Inter-chunk pacing avoids tripping the per-session frequency
                # limiter on long replies.
                if idx < len(chunks) - 1 and self._send_chunk_delay_seconds > 0:
                    await asyncio.sleep(self._send_chunk_delay_seconds)
            return SendResult(success=True, message_id=last_message_id)
        except Exception as exc:
            logger.error('%s send failed to=%s: %s', self.name, _safe_id(chat_id), exc)
            return SendResult(success=False, error=str(exc))

    async def _ensure_typing_ticket(self, chat_id: str) -> Optional[str]:
        """Return a valid typing ticket, refreshing from getConfig if expired.

        The iLink typing ticket has a 600-second TTL.  When a long-running
        session exceeds that window the cached ticket evicts, and both
        ``send_typing`` and ``stop_typing`` silently no-op: leaving the
        WeChat client stuck showing the typing indicator forever.  This
        method transparently refreshes the ticket so the stop signal can
        always be delivered.

        Args:
            chat_id: Peer the ticket is needed for.

        Returns:
            A usable ticket, or ``None`` when it could not be obtained.
        """
        ticket = self._typing_cache.get(chat_id)
        if ticket:
            return ticket
        if not self._send_session or not self._token:
            return None
        # Ticket expired or never fetched: refresh via getConfig.
        # Use the most recent context_token for this peer if available.
        context_token = self._token_store.get(self._account_id, chat_id)
        try:
            response = await _get_config(
                self._send_session,
                base_url=self._base_url,
                token=self._token,
                user_id=chat_id,
                context_token=context_token,
            )
            typing_ticket = str(response.get("typing_ticket") or "")
            if typing_ticket:
                self._typing_cache.set(chat_id, typing_ticket)
                return typing_ticket
        except Exception as exc:
            logger.debug(
                '%s typing ticket refresh failed for %s: %s',
                self.name,
                _safe_id(chat_id),
                exc,
            )
        return None

    async def send_typing(self, chat_id: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Signal to a peer that the bot is composing.

        No-ops silently when disconnected or when no ticket can be obtained,
        because typing feedback is purely cosmetic and must never raise on the
        agent's critical path.

        Args:
            chat_id: Peer to signal.
            metadata: Unused, accepted for interface compatibility.
        """
        if not self._send_session or not self._token:
            return
        typing_ticket = await self._ensure_typing_ticket(chat_id)
        if not typing_ticket:
            return
        try:
            await _send_typing(
                self._send_session,
                base_url=self._base_url,
                token=self._token,
                to_user_id=chat_id,
                typing_ticket=typing_ticket,
                status=TYPING_START,
            )
        except Exception as exc:
            logger.debug('%s typing start failed for %s: %s', self.name, _safe_id(chat_id), exc)

    async def stop_typing(self, chat_id: str) -> None:
        """Clear the typing indicator for a peer.

        Mirrors `send_typing` in its failure posture. Stopping matters
        more than starting, since a stranded typing indicator reads as a hung
        bot to the recipient.

        Args:
            chat_id: Peer whose indicator is being cleared.
        """
        if not self._send_session or not self._token:
            return
        typing_ticket = await self._ensure_typing_ticket(chat_id)
        if not typing_ticket:
            return
        try:
            await _send_typing(
                self._send_session,
                base_url=self._base_url,
                token=self._token,
                to_user_id=chat_id,
                typing_ticket=typing_ticket,
                status=TYPING_STOP,
            )
        except Exception as exc:
            logger.debug('%s typing stop failed for %s: %s', self.name, _safe_id(chat_id), exc)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Report minimal chat metadata for a peer.

        iLink exposes no chat metadata endpoint, so the type is inferred from
        the well-known room suffix and the name falls back to the id itself.

        Args:
            chat_id: Peer id to describe.

        Returns:
            A mapping with ``name``, ``type`` and ``chat_id``.
        """
        chat_type = "group" if chat_id.endswith("@chatroom") else "dm"
        return {"name": chat_id, "type": chat_type, "chat_id": chat_id}

    def format_message(self, content: Optional[str]) -> str:
        """Apply the WeChat-specific display normalisation to outbound text.

        Composes block normalisation with line wrapping so the text arrives
        already shaped for a mobile chat surface. ``None`` collapses to an
        empty string rather than the literal word ``None``.

        Args:
            content: Raw assistant output.

        Returns:
            The display-ready text.
        """
        if content is None:
            return ""
        return _wrap_copy_friendly_lines_for_weixin(_normalize_markdown_blocks(content))
