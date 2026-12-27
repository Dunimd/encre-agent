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

"""
Outbound message, edit, media upload, and typing support for Discord.
"""

from __future__ import annotations

import aiohttp
import asyncio
import discord
import io
import os
from encre.pluginapi.fs import read_bytes
from encre.pluginapi.gateway import SendResult, convert_table_to_bullets, proxy_kwargs_for_aiohttp, resolve_proxy_url
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote
from ._common import (
    _derive_forum_thread_name,
    _is_obfuscated_channel,
    _looks_like_nonconversational_history_message,
    _metadata_marks_nonconversational,
    is_safe_url,
    logger,
)


def _image_extension_from_content_type(content_type: str) -> str:
    """Map an HTTP content type to the Discord attachment image extension."""
    if "jpeg" in content_type or "jpg" in content_type:
        return "jpg"
    for ext in ("gif", "webp"):
        if ext in content_type:
            return ext
    return "png"


class DiscordOutboundMixin:
    """Outbound send, edit, media, and typing helpers."""

    async def send(
        self, chat_id: str, content: str, reply_to: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None
    ) -> SendResult:
        """Send a message to a Discord channel or thread.

        When metadata contains a ``thread_id``, the message is sent to that
        thread instead of the parent channel identified by *chat_id*. The
        content is formatted and split against Discord's 2000-char limit, and
        a ``notify`` metadata flag marks the final chunk of a split delivery
        for the recovery ledger.

        Forum channels (type 15) reject direct messages — a thread post is
        created automatically.

        Args:
            chat_id: Parent channel id, or the thread id when *metadata*
                supplies ``thread_id``.
            content: Text to send.
            reply_to: Optional inbound message id to reply-reference.
            metadata: Optional send options (``thread_id``, ``notify``,
                ``non_conversational``).

        Returns:
            SendResult: Delivery outcome carrying the outbound message id.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")

        try:
            # Determine target channel: thread_id in metadata takes precedence.
            thread_id = None
            if metadata and metadata.get("thread_id"):
                thread_id = metadata["thread_id"]
            nonconversational = _metadata_marks_nonconversational(metadata)
            final_delivery = bool(metadata and metadata.get("notify"))

            if thread_id:
                # Fetch the thread directly — threads are addressed by their own ID.
                channel = self._client.get_channel(int(thread_id))
                if not channel:
                    channel = await self._client.fetch_channel(int(thread_id))
                if not channel:
                    return SendResult(success=False, error=f"Thread {thread_id} not found")
            else:
                # Get the parent channel
                channel = self._client.get_channel(int(chat_id))
                if not channel:
                    channel = await self._client.fetch_channel(int(chat_id))
                if not channel:
                    return SendResult(success=False, error=f"Channel {chat_id} not found")

            # Forum channels reject channel.send() — create a thread post instead.
            if self._is_forum_parent(channel):
                result = await self._send_to_forum(channel, content)
                await asyncio.to_thread(
                    self._record_discord_response,
                    reply_to=reply_to,
                    result=result,
                    content=content,
                    final=final_delivery,
                )
                return result

            # Format and split message if needed
            formatted = self.format_message(content)
            chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)

            message_ids = []
            reference = None

            if reply_to and self._reply_to_mode != "off":
                try:
                    ref_msg = await channel.fetch_message(int(reply_to))
                    if hasattr(ref_msg, "to_reference"):
                        reference = ref_msg.to_reference(fail_if_not_exists=False)
                    else:
                        reference = ref_msg
                except Exception as e:
                    logger.debug("Could not fetch reply-to message: %s", e)

            for i, chunk in enumerate(chunks):
                if self._reply_to_mode == "all":
                    chunk_reference = reference
                else:  # "first" (default) or "off"
                    chunk_reference = reference if i == 0 else None
                try:
                    msg = await channel.send(
                        content=chunk,
                        reference=chunk_reference,
                    )
                except Exception as e:
                    err_text = str(e)
                    if chunk_reference is not None and (
                        ("error code: 50035" in err_text and "Cannot reply to a system message" in err_text)
                        or "error code: 10008" in err_text
                    ):
                        logger.warning(
                            "[%s] Reply target %s rejected the reply reference; retrying send without reply reference",
                            self.name,
                            reply_to,
                        )
                        reference = None
                        msg = await channel.send(
                            content=chunk,
                            reference=None,
                        )
                    else:
                        raise
                message_ids.append(str(msg.id))

            # Record the last message id sent per channel so history backfill
            # can skip the full channel.history() scan on hot paths.
            if message_ids:
                _target_id = thread_id or chat_id
                if nonconversational:
                    self._nonconversational_messages.mark_many(message_ids)
                elif not _looks_like_nonconversational_history_message(content):
                    self._last_self_message_id[_target_id] = message_ids[-1]

            result = SendResult(success=True, message_id=message_ids[0] if message_ids else None, raw={"message_ids": message_ids})
            await asyncio.to_thread(
                self._record_discord_response,
                reply_to=reply_to,
                result=result,
                content=content,
                final=final_delivery,
            )
            return result

        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to send Discord message: %s", self.name, e, exc_info=True)
            result = SendResult(success=False, error=str(e))
            await asyncio.to_thread(
                self._record_discord_response,
                reply_to=reply_to,
                result=result,
                content=content,
                final=bool(metadata and metadata.get("notify")),
            )
            return result

    async def _send_to_forum(self, forum_channel: Any, content: str) -> SendResult:
        """Create a thread post in a forum channel with the message as starter content.

        Forum channels (type 15) don't support direct messages.  Instead we
        POST to /channels/{forum_id}/threads with a thread name derived from
        the first line of the message.  Any follow-up chunk failures are
        reported in ``raw_response['warnings']`` so the caller can surface
        partial-send issues.
        """
        # _derive_forum_thread_name is defined further down in this same
        # module — no cross-module import needed.

        formatted = self.format_message(content)
        chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)

        thread_name = _derive_forum_thread_name(content)

        starter_content = chunks[0] if chunks else thread_name

        try:
            thread = await forum_channel.create_thread(
                name=thread_name,
                content=starter_content,
            )
        except Exception as e:
            logger.error("[%s] Failed to create forum thread in %s: %s", self.name, forum_channel.id, e)
            return SendResult(success=False, error=f"Forum thread creation failed: {e}")

        thread_channel = thread if hasattr(thread, "send") else getattr(thread, "thread", None)
        thread_id = str(getattr(thread_channel, "id", getattr(thread, "id", "")))
        starter_msg = getattr(thread, "message", None)
        message_id = str(getattr(starter_msg, "id", thread_id)) if starter_msg else thread_id

        # Send remaining chunks into the newly created thread.  Track any
        # per-chunk failures so the caller sees partial-send outcomes.
        message_ids = [message_id]
        warnings: list[str] = []
        for chunk in chunks[1:]:
            try:
                msg = await thread_channel.send(content=chunk)
                message_ids.append(str(msg.id))
            except Exception as e:
                warning = f"Failed to send follow-up chunk to forum thread {thread_id}: {e}"
                logger.warning("[%s] %s", self.name, warning)
                warnings.append(warning)

        raw_response: Dict[str, Any] = {"message_ids": message_ids, "thread_id": thread_id}
        if warnings:
            raw_response["warnings"] = warnings

        return SendResult(
            success=True,
            message_id=message_ids[0],
            raw=raw_response,
        )

    async def _forum_post_file(
        self,
        forum_channel: Any,
        *,
        thread_name: Optional[str] = None,
        content: str = "",
        file: Any = None,
        files: Optional[list] = None,
    ) -> SendResult:
        """Create a forum thread whose starter message carries file attachments.

        Used by the send_voice / send_image_file / send_document paths when
        the target channel is a forum (type 15).  ``create_thread`` on a
        ForumChannel accepts the same file/files/content kwargs as
        ``channel.send``, creating the thread and starter message atomically.
        """
        # _derive_forum_thread_name is defined further down in this same
        # module — no cross-module import needed.

        if not thread_name:
            # Prefer the text content, fall back to the first attached
            # filename, fall back to the generic default.
            hint = content or ""
            if not hint.strip():
                if file is not None:
                    hint = getattr(file, "filename", "") or ""
                elif files:
                    hint = getattr(files[0], "filename", "") or ""
            thread_name = _derive_forum_thread_name(hint) if hint.strip() else "New Post"

        kwargs: Dict[str, Any] = {"name": thread_name}
        if content:
            kwargs["content"] = content
        if file is not None:
            kwargs["file"] = file
        if files:
            kwargs["files"] = files

        try:
            thread = await forum_channel.create_thread(**kwargs)
        except Exception as e:
            logger.error(
                "[%s] Failed to create forum thread with file in %s: %s",
                self.name,
                getattr(forum_channel, "id", "?"),
                e,
            )
            return SendResult(success=False, error=f"Forum thread creation failed: {e}")

        thread_channel = thread if hasattr(thread, "send") else getattr(thread, "thread", None)
        thread_id = str(getattr(thread_channel, "id", getattr(thread, "id", "")))
        starter_msg = getattr(thread, "message", None)
        message_id = str(getattr(starter_msg, "id", thread_id)) if starter_msg else thread_id

        return SendResult(
            success=True,
            message_id=message_id,
            raw={"thread_id": thread_id},
        )

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Edit a previously sent Discord message.

        Discord caps single-message text at 2,000 chars. Edits that grow past
        this limit must not be silently truncated (the stream consumer would
        believe the full reply was delivered and stop) and must not return
        failure (the consumer would re-send and create a duplicate).

        Mid-stream (``finalize=False``) the original message is kept with a
        truncated preview, because splitting mid-stream would move the edit
        target to a continuation and the next accumulated-token tick would
        re-split forever. The complete text is delivered when ``finalize=True``
        via :meth:`_edit_overflow_split`.

        Args:
            chat_id: Channel id holding the message.
            message_id: Message id to edit.
            content: Full replacement text.
            finalize: When True, deliver the complete text, splitting it if it
                overflows the single-message cap.
            metadata: Optional send options; unused by the edit path.

        Returns:
            SendResult: Edit outcome carrying the message id.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")
        try:
            channel = self._client.get_channel(int(chat_id))
            if not channel:
                channel = await self._client.fetch_channel(int(chat_id))
            msg = await channel.fetch_message(int(message_id))
            formatted = self.format_message(content)

            _preview_key = (str(chat_id), str(message_id))
            _saturated_preview = False
            if finalize:
                # Any saturation state for this message is finished with —
                # the final edit always delivers real (full) content.
                self._last_overflow_preview.pop(_preview_key, None)

            # Pre-flight: oversized payload.  Final edits split-and-deliver;
            # streaming edits truncate a one-message preview in place.
            if len(formatted) > self.MAX_MESSAGE_LENGTH:
                if finalize:
                    result = await self._edit_overflow_split(
                        channel,
                        msg,
                        message_id,
                        content,
                    )
                    if result.success:
                        await asyncio.to_thread(
                            self._record_discord_response,
                            reply_to=(metadata or {}).get("reply_to_message_id"),
                            result=result,
                            content=content,
                            final=True,
                        )
                    return result
                formatted = self.truncate_message(
                    formatted,
                    self.MAX_MESSAGE_LENGTH,
                )[0]
                _saturated_preview = True
                # Saturated-preview dedup: past the cap, every progressive
                # edit truncates to the same text. Re-sending it is a visual
                # no-op that still counts against Discord's edit rate limit,
                # so it is skipped silently until finalize.
                if self._last_overflow_preview.get(_preview_key) == formatted:
                    return SendResult(success=True, message_id=message_id)
            elif not finalize:
                # Content shrank back under the cap (segment break / new
                # message id) — clear stale saturation state so dedup can't
                # mask a real edit later.
                self._last_overflow_preview.pop(_preview_key, None)

            try:
                await msg.edit(content=formatted)
                if _saturated_preview:
                    self._last_overflow_preview[_preview_key] = formatted
            except Exception as edit_err:
                # Reactive split-and-deliver: format_message inflation (or a
                # server-side rule change) can push the payload past 2,000
                # even when the pre-flight check passed.  Discord reports this
                # as "error code: 50035 ... Must be 2000 or fewer in length".
                if self._is_length_overflow_error(edit_err):
                    if finalize:
                        result = await self._edit_overflow_split(
                            channel,
                            msg,
                            message_id,
                            content,
                        )
                        if result.success:
                            await asyncio.to_thread(
                                self._record_discord_response,
                                reply_to=(metadata or {}).get("reply_to_message_id"),
                                result=result,
                                content=content,
                                final=True,
                            )
                        return result
                    # Mid-stream: truncate and retry in place (no split).
                    truncated = self.truncate_message(
                        formatted,
                        self.MAX_MESSAGE_LENGTH,
                    )[0]
                    if self._last_overflow_preview.get(_preview_key) == truncated:
                        # Saturated-preview dedup (see pre-flight path above).
                        return SendResult(success=True, message_id=message_id)
                    await msg.edit(content=truncated)
                    self._last_overflow_preview[_preview_key] = truncated
                else:
                    raise
            result = SendResult(success=True, message_id=message_id)
            if finalize:
                await asyncio.to_thread(
                    self._record_discord_response,
                    reply_to=(metadata or {}).get("reply_to_message_id"),
                    result=result,
                    content=content,
                    final=True,
                )
            return result
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to edit Discord message %s: %s", self.name, message_id, e, exc_info=True)
            return SendResult(success=False, error=str(e))

    @staticmethod
    def _is_length_overflow_error(err: Exception) -> bool:
        """True when a Discord edit/send failed because text exceeded 2,000.

        Discord returns ``error code: 50035`` with a ``Must be 2000 or fewer
        in length`` validation detail.  We match on the stable error code plus
        the length phrasing so unrelated 50035 validation errors (e.g. a bad
        reply reference) don't get mistaken for an overflow.
        """
        text = str(err).lower()
        return "error code: 50035" in text and ("2000 or fewer" in text or "fewer in length" in text)

    async def _edit_overflow_split(
        self,
        channel: Any,
        msg: Any,
        message_id: str,
        content: str,
    ) -> SendResult:
        """Deliver an oversized final edit across message + continuations.

        Edit the original ``message_id`` with chunk 1 (fence-aware, with the
        usual ``(1/N)`` indicator), then send chunks 2..N as new messages each
        threaded as a reply to the previous chunk so Discord groups them
        visually.  Returns ``SendResult(success=True, message_id=<last-id>,
        raw={"continuation_message_ids": (...), ...})`` so the stream consumer
        keeps editing the most recent visible message and can clean up every
        chunk on a fresh-final.

        On a mid-stream continuation send failure we still report success with
        however many continuations landed AND a ``partial_overflow``
        raw_response so the consumer can deliver the missing tail rather than
        treating a clipped reply as complete — dropping chunks the user already
        saw would be the worse outcome.  Only a first-chunk edit failure
        returns ``success=False`` (a real adapter problem, not overflow).
        """
        formatted = self.format_message(content)
        chunks = self.truncate_message(formatted, self.MAX_MESSAGE_LENGTH)
        if len(chunks) <= 1:
            # Defensive: caller's pre-flight should guarantee >1 chunk, but if
            # not, just edit normally.
            await msg.edit(content=chunks[0] if chunks else formatted)
            return SendResult(success=True, message_id=message_id)

        # Step 1 — edit the existing message with the first chunk.
        try:
            await msg.edit(content=chunks[0])
        except Exception as e:
            logger.error(
                "[%s] Overflow split: first-chunk edit failed: %s",
                self.name,
                e,
                exc_info=True,
            )
            return SendResult(success=False, error=str(e))

        # Step 2 — send each remaining chunk threaded as a reply to the prior.
        continuation_ids: list[str] = []
        delivered = 1
        prev_msg = msg
        for chunk in chunks[1:]:
            reference = None
            if hasattr(prev_msg, "to_reference"):
                try:
                    reference = prev_msg.to_reference(fail_if_not_exists=False)
                except Exception:
                    reference = None
            try:
                sent = await channel.send(content=chunk, reference=reference)
            except Exception as send_err:
                # Drop the reply anchor and retry once — a deleted/expired
                # anchor (10008) or system-message reply (50035) shouldn't lose
                # the chunk.
                logger.warning(
                    "[%s] Overflow continuation send failed (%s); retrying without reply reference",
                    self.name,
                    send_err,
                )
                try:
                    sent = await channel.send(content=chunk, reference=None)
                except Exception as retry_err:
                    logger.warning(
                        "[%s] Overflow split: stopped at %d/%d chunks delivered: %s",
                        self.name,
                        delivered,
                        len(chunks),
                        retry_err,
                    )
                    last_id = continuation_ids[-1] if continuation_ids else message_id
                    return SendResult(
                        success=True,
                        message_id=last_id,
                        raw={
                            "partial_overflow": True,
                            "delivered_chunks": delivered,
                            "total_chunks": len(chunks),
                            "last_message_id": last_id,
                            "continuation_message_ids": tuple(continuation_ids),
                        },
                    )
            new_id = str(sent.id)
            continuation_ids.append(new_id)
            delivered += 1
            prev_msg = sent

        last_id = continuation_ids[-1] if continuation_ids else message_id
        # Keep the history-backfill fast path pointed at the final visible
        # chunk so a later non-streaming send threads below the full reply.
        if not _looks_like_nonconversational_history_message(content):
            self._last_self_message_id[str(channel.id)] = last_id
        logger.debug(
            "[%s] Overflow split delivered %d chunks; last_id=%s",
            self.name,
            delivered,
            last_id,
        )
        return SendResult(
            success=True,
            message_id=last_id,
            raw={"continuation_message_ids": tuple(continuation_ids)},
        )

    async def _send_file_attachment(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
    ) -> SendResult:
        """Send a local file as a Discord attachment.

        Forum channels (type 15) get a new thread whose starter message
        carries the file — they reject direct POST /messages.
        """
        if not self._client:
            return SendResult(success=False, error="Not connected")

        channel = self._client.get_channel(int(chat_id))
        if not channel:
            channel = await self._client.fetch_channel(int(chat_id))
        if not channel:
            return SendResult(success=False, error=f"Channel {chat_id} not found")

        filename = file_name or os.path.basename(file_path)
        file = discord.File(io.BytesIO(read_bytes(file_path)), filename=filename)
        if self._is_forum_parent(channel):
            return await self._forum_post_file(
                channel,
                content=(caption or "").strip(),
                file=file,
            )
        msg = await channel.send(content=caption if caption else None, file=file)
        return SendResult(success=True, message_id=str(msg.id))

    async def send_multiple_images(
        self,
        chat_id: str,
        images: List[Tuple[str, str]],
        metadata: Optional[Dict[str, Any]] = None,
        human_delay: float = 0.0,
    ) -> None:
        """Send a batch of images as a single Discord message with multiple attachments.

        Discord permits up to 10 file attachments per message. Batches are
        chunked accordingly. URL images are downloaded into memory and
        uploaded as inline attachments (same pattern as ``send_image`` so
        they render inline, not as bare links). Local files are opened
        directly. On per-chunk failure the remaining images in that chunk
        fall back to the base per-image loop.
        """
        if not self._client:
            return
        if not images:
            return

        try:
            channel = self._client.get_channel(int(chat_id))
            if not channel:
                channel = await self._client.fetch_channel(int(chat_id))
            if not channel:
                logger.warning("[%s] Channel %s not found for multi-image send", self.name, chat_id)
                return
        except Exception as e:
            logger.warning("[%s] Failed to resolve channel for multi-image send: %s", self.name, e)
            await super().send_multiple_images(chat_id, images, metadata, human_delay)
            return

        CHUNK = 10
        chunks = [images[i : i + CHUNK] for i in range(0, len(images), CHUNK)]
        session_kwargs, request_kwargs = proxy_kwargs_for_aiohttp(resolve_proxy_url(platform_env_var="DISCORD_PROXY"))

        for chunk_idx, chunk in enumerate(chunks):
            if human_delay > 0 and chunk_idx > 0:
                await asyncio.sleep(human_delay)

            files: List[Any] = []
            captions: List[str] = []
            aiohttp_session = None
            try:
                for image_url, alt_text in chunk:
                    if alt_text:
                        captions.append(alt_text)
                    if image_url.startswith("file://"):
                        local_path = unquote(image_url[7:])
                        if not os.path.exists(local_path):
                            logger.warning("[%s] Skipping missing image: %s", self.name, local_path)
                            continue
                        files.append(discord.File(local_path, filename=os.path.basename(local_path)))
                    else:
                        if not is_safe_url(image_url):
                            logger.warning("[%s] Blocked unsafe image URL in batch", self.name)
                            continue
                        # Download to BytesIO so it renders inline
                        try:
                            if aiohttp_session is None:
                                aiohttp_session = aiohttp.ClientSession(**session_kwargs)
                            async with aiohttp_session.get(
                                image_url,
                                timeout=aiohttp.ClientTimeout(total=30),
                                **request_kwargs,
                            ) as resp:
                                if resp.status != 200:
                                    logger.warning(
                                        "[%s] Failed to download image (HTTP %d) in batch: %s",
                                        self.name,
                                        resp.status,
                                        image_url[:80],
                                    )
                                    continue
                                data = await resp.read()
                                ext = _image_extension_from_content_type(resp.headers.get("content-type", "image/png"))
                                files.append(discord.File(io.BytesIO(data), filename=f"image_{len(files)}.{ext}"))
                        except Exception as dl_err:
                            logger.warning("[%s] Download failed for %s: %s", self.name, image_url[:80], dl_err)
                            continue

                if not files:
                    continue

                # Use the first caption if any (Discord only has one message body for the group)
                content = captions[0] if captions else None
                logger.info(
                    "[%s] Sending %d image(s) as single Discord message (chunk %d/%d)",
                    self.name,
                    len(files),
                    chunk_idx + 1,
                    len(chunks),
                )

                if self._is_forum_parent(channel):
                    await self._forum_post_file(
                        channel,
                        content=(content or "").strip(),
                        files=files,
                    )
                else:
                    await channel.send(content=content, files=files)
            except Exception as e:
                logger.warning(
                    "[%s] Multi-image Discord send failed (chunk %d/%d), falling back to per-image: %s",
                    self.name,
                    chunk_idx + 1,
                    len(chunks),
                    e,
                    exc_info=True,
                )
                await super().send_multiple_images(chat_id, chunk, metadata, human_delay=human_delay)
            finally:
                if aiohttp_session is not None:
                    try:
                        await aiohttp_session.close()
                    except Exception:
                        pass

    async def play_tts(
        self,
        chat_id: str,
        audio_path: str,
        **kwargs,
    ) -> SendResult:
        """Play auto-TTS audio.

        When the bot is in a voice channel for this chat's guild, play
        directly in the VC instead of sending as a file attachment.
        """
        for gid, text_ch_id in self._voice_text_channels.items():
            if str(text_ch_id) == str(chat_id) and self.is_in_voice_channel(gid):
                logger.info("[%s] Playing TTS in voice channel (guild=%d)", self.name, gid)
                success = await self.play_in_voice_channel(gid, audio_path)
                return SendResult(success=success)
        return await self.send_voice(chat_id=chat_id, audio_path=audio_path, **kwargs)

    async def send_voice(
        self,
        chat_id: str,
        audio_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> SendResult:
        """Send audio as a Discord file attachment."""
        try:
            import io

            channel = self._client.get_channel(int(chat_id))
            if not channel:
                channel = await self._client.fetch_channel(int(chat_id))
            if not channel:
                return SendResult(success=False, error=f"Channel {chat_id} not found")

            if not os.path.exists(audio_path):
                return SendResult(success=False, error=f"Audio file not found: {audio_path}")

            filename = os.path.basename(audio_path)

            file_data = read_bytes(audio_path)

            # Forum channels (type 15) reject direct POST /messages — the
            # native voice flag path also targets /messages so it would fail
            # too.  Create a thread post with the audio as the starter
            # attachment instead.
            if self._is_forum_parent(channel):
                forum_file = discord.File(io.BytesIO(file_data), filename=filename)
                return await self._forum_post_file(
                    channel,
                    content=(caption or "").strip(),
                    file=forum_file,
                )

            # Try sending as a native voice message via raw API (flags=8192).
            try:
                import base64

                duration_secs = 5.0
                try:
                    from mutagen.oggopus import OggOpus

                    info = OggOpus(audio_path)
                    duration_secs = info.info.length
                except Exception:
                    duration_secs = max(1.0, len(file_data) / 2000.0)

                waveform_bytes = bytes([128] * 256)
                waveform_b64 = base64.b64encode(waveform_bytes).decode()

                import json as _json

                payload = _json.dumps(
                    {
                        "flags": 8192,
                        "attachments": [
                            {
                                "id": "0",
                                "filename": "voice-message.ogg",
                                "duration_secs": round(duration_secs, 2),
                                "waveform": waveform_b64,
                            }
                        ],
                    }
                )
                form = [
                    {"name": "payload_json", "value": payload},
                    {
                        "name": "files[0]",
                        "value": file_data,
                        "filename": "voice-message.ogg",
                        "content_type": "audio/ogg",
                    },
                ]
                msg_data = await self._client.http.request(
                    discord.http.Route("POST", "/channels/{channel_id}/messages", channel_id=channel.id),
                    form=form,
                )
                return SendResult(success=True, message_id=str(msg_data["id"]))
            except Exception as voice_err:
                logger.debug("Voice message flag failed, falling back to file: %s", voice_err)
                file = discord.File(io.BytesIO(file_data), filename=filename)
                msg = await channel.send(file=file)
                return SendResult(success=True, message_id=str(msg.id))
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to send audio, falling back to base adapter: %s", self.name, e, exc_info=True)
            return await super().send_voice(chat_id, audio_path, caption, reply_to, metadata=metadata)

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a local image file natively as a Discord file attachment."""
        try:
            return await self._send_file_attachment(chat_id, image_path, caption)
        except FileNotFoundError:
            return SendResult(success=False, error=f"Image file not found: {image_path}")
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to send local image, falling back to base adapter: %s", self.name, e, exc_info=True)
            return await super().send_image_file(chat_id, image_path, caption, reply_to, metadata=metadata)

    async def _download_url_as_file(
        self,
        url: str,
        *,
        fallback_filename: str,
        detect_image_extension: bool,
        label: str,
    ) -> discord.File:
        """Download a remote media URL into an in-memory Discord attachment."""
        session_kwargs, request_kwargs = proxy_kwargs_for_aiohttp(resolve_proxy_url(platform_env_var="DISCORD_PROXY"))
        async with aiohttp.ClientSession(**session_kwargs) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30), **request_kwargs) as resp:
                if resp.status != 200:
                    raise Exception(f"Failed to download {label}: HTTP {resp.status}")
                data = await resp.read()
                filename = fallback_filename
                if detect_image_extension:
                    ext = _image_extension_from_content_type(resp.headers.get("content-type", "image/png"))
                    filename = f"image.{ext}"
                return discord.File(io.BytesIO(data), filename=filename)

    async def _send_remote_media(
        self,
        chat_id: str,
        url: str,
        caption: Optional[str],
        *,
        fallback_filename: str,
        detect_image_extension: bool,
        label: str,
    ) -> SendResult:
        """Download a remote asset and deliver it as a native Discord attachment."""
        channel = self._client.get_channel(int(chat_id))
        if not channel:
            channel = await self._client.fetch_channel(int(chat_id))
        if not channel:
            return SendResult(success=False, error=f"Channel {chat_id} not found")

        file = await self._download_url_as_file(
            url,
            fallback_filename=fallback_filename,
            detect_image_extension=detect_image_extension,
            label=label,
        )
        if self._is_forum_parent(channel):
            return await self._forum_post_file(
                channel,
                content=(caption or "").strip(),
                file=file,
            )
        msg = await channel.send(
            content=caption if caption else None,
            file=file,
        )
        return SendResult(success=True, message_id=str(msg.id))

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an image natively as a Discord file attachment."""
        if not self._client:
            return SendResult(success=False, error="Not connected")

        if not is_safe_url(image_url):
            logger.warning("[%s] Blocked unsafe image URL during Discord send_image", self.name)
            return await super().send_image(chat_id, image_url, caption, reply_to, metadata=metadata)

        try:
            # Discord renders attachments inline, unlike plain URLs.
            return await self._send_remote_media(
                chat_id,
                image_url,
                caption,
                fallback_filename="image.png",
                detect_image_extension=True,
                label="image",
            )
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[%s] Failed to send image attachment, falling back to URL: %s",
                self.name,
                e,
                exc_info=True,
            )
            return await super().send_image(chat_id, image_url, caption, reply_to)

    async def send_animation(
        self,
        chat_id: str,
        animation_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an animated GIF natively as a Discord file attachment."""
        if not self._client:
            return SendResult(success=False, error="Not connected")

        if not is_safe_url(animation_url):
            logger.warning("[%s] Blocked unsafe animation URL during Discord send_animation", self.name)
            return await super().send_animation(chat_id, animation_url, caption, reply_to, metadata=metadata)

        try:
            # Discord renders .gif attachments as auto-playing animations inline.
            return await self._send_remote_media(
                chat_id,
                animation_url,
                caption,
                fallback_filename="animation.gif",
                detect_image_extension=False,
                label="animation",
            )
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[%s] Failed to send animation attachment, falling back to URL: %s",
                self.name,
                e,
                exc_info=True,
            )
            return await super().send_animation(chat_id, animation_url, caption, reply_to, metadata=metadata)

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a local video file natively as a Discord attachment."""
        try:
            return await self._send_file_attachment(chat_id, video_path, caption)
        except FileNotFoundError:
            return SendResult(success=False, error=f"Video file not found: {video_path}")
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to send local video, falling back to base adapter: %s", self.name, e, exc_info=True)
            return await super().send_video(chat_id, video_path, caption, reply_to, metadata=metadata)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send an arbitrary file natively as a Discord attachment."""
        try:
            return await self._send_file_attachment(chat_id, file_path, caption, file_name=file_name)
        except FileNotFoundError:
            return SendResult(success=False, error=f"File not found: {file_path}")
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to send document, falling back to base adapter: %s", self.name, e, exc_info=True)
            return await super().send_document(chat_id, file_path, caption, file_name, reply_to, metadata=metadata)

    async def send_typing(self, chat_id: str, metadata=None) -> None:
        """Start a persistent typing indicator for a channel.

        Discord's TYPING_START gateway event is unreliable in DMs for bots.
        Instead, start a background loop that hits the typing endpoint every
        12 seconds (typing indicator lasts ~10s).  The loop is cancelled when
        stop_typing() is called (after the response is sent).

        Rate-limit handling: if a 429 is encountered, the loop logs a
        warning, sleeps for the ``retry_after`` duration (or a sensible
        default), and continues — it does NOT die on a single rate-limit
        hit.  Only CancelledError (from stop_typing) stops the loop.
        """
        if not self._client:
            return
        # Don't start a duplicate loop
        if chat_id in self._typing_tasks:
            return

        async def _typing_loop() -> None:
            """Re-assert the typing indicator until the response is sent.

            Discord's TYPING_START indicator expires after about ten seconds,
            so the loop posts the endpoint every twelve seconds.  A 429 is
            handled by sleeping for the reported retry-after and continuing;
            any other failure stops the loop, since a permanently failing
            endpoint would otherwise spin forever.

            The task self-removes from :attr:`_typing_tasks` in the ``finally``
            clause so a channel can never accumulate two loops.

            Returns:
                None.
            """
            try:
                while True:
                    try:
                        route = discord.http.Route(
                            "POST",
                            "/channels/{channel_id}/typing",
                            channel_id=chat_id,
                        )
                        await self._client.http.request(route)
                    except asyncio.CancelledError:
                        return
                    except Exception as e:
                        # Don't die on 429 — backoff and continue
                        if not self._is_discord_rate_limit(e):
                            logger.debug(
                                "Discord typing indicator failed for %s: %s",
                                chat_id,
                                e,
                            )
                            return
                        retry_after = self._extract_discord_retry_after(e)
                        if retry_after is None:
                            retry_after = 1.0
                        logger.warning(
                            "Typing indicator rate-limited for %s; retrying in %.1fs",
                            chat_id,
                            retry_after,
                        )
                        await asyncio.sleep(retry_after)
                        continue
                    await asyncio.sleep(12)
            except asyncio.CancelledError:
                pass
            finally:
                self._typing_tasks.pop(chat_id, None)

        typing_task = self._spawn_task(_typing_loop(), name=f"discord-typing-{chat_id}")
        if typing_task is not None:
            self._typing_tasks[chat_id] = typing_task

    async def stop_typing(self, chat_id: str) -> None:
        """Stop the persistent typing indicator for a channel."""
        task = self._typing_tasks.pop(chat_id, None)
        if task:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Get information about a Discord channel."""
        if not self._client:
            return {"name": "Unknown", "type": "dm"}

        try:
            channel = self._client.get_channel(int(chat_id))
            if not channel:
                channel = await self._client.fetch_channel(int(chat_id))

            if not channel:
                return {"name": str(chat_id), "type": "dm"}

            obfuscated = _is_obfuscated_channel(channel)
            # Determine channel type
            if isinstance(channel, discord.DMChannel):
                chat_type = "dm"
                name = None if obfuscated else (channel.recipient.name if channel.recipient else str(chat_id))
            elif isinstance(channel, discord.Thread):
                chat_type = "thread"
                name = None if obfuscated else channel.name
            elif isinstance(channel, discord.TextChannel):
                chat_type = "channel"
                guild = channel.guild
                name = None if obfuscated else (f"{guild.name} / #{channel.name}" if guild else f"#{channel.name}")
            else:
                chat_type = "channel"
                name = None if obfuscated else getattr(channel, "name", str(chat_id))
            if obfuscated:
                # Obfuscated channels carry placeholder names and servers; only
                # stable ids are safe to surface to the UI.
                name = str(chat_id)

            guild = getattr(channel, "guild", None)
            info: Dict[str, Any] = {
                "name": name,
                "type": chat_type,
                "guild_id": str(guild.id) if guild else None,
                "guild_name": None if obfuscated or not guild else guild.name,
            }
            if obfuscated:
                info["obfuscated"] = True
            return info
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error("[%s] Failed to get chat info for %s: %s", self.name, chat_id, e, exc_info=True)
            return {"name": str(chat_id), "type": "dm", "error": str(e)}

    def format_message(self, content: str) -> str:
        """Format message for Discord.

        Converts GFM markdown tables to bullet-list groups since Discord
        does not render pipe tables natively.
        """
        if not content:
            return content
        return convert_table_to_bullets(content)
