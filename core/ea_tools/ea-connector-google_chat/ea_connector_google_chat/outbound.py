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

"""Outbound text messaging, editing, typing lifecycle, and retry mixin."""

import asyncio
import random
import uuid
from typing import Any, Callable, Dict, List, Optional

from googleapiclient.errors import HttpError

from encre.pluginapi.gateway import MessageEvent, ProcessingOutcome, SendResult

from .common import (
    _MAX_TEXT_LENGTH,
    _RATE_LIMIT_WARN_THRESHOLD,
    _RETRY_BASE_DELAY,
    _RETRY_JITTER,
    _RETRY_MAX_ATTEMPTS,
    _RETRY_MAX_DELAY,
    _TYPING_CONSUMED_SENTINEL,
    _is_retryable_error,
    _redact_sensitive,
    chunk_text as _chunk_text,
    format_message as _format_message,
    logger,
)


class _GoogleChatOutboundMixin:
    """Text send/edit/delete, typing-card lifecycle, and metadata lookup."""

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send a text message, patching a tracked typing card in place.

        Content longer than MAX_MESSAGE_LENGTH is split: the first chunk
        patches the typing card (when present), later chunks become new
        messages.
        """
        thread_id = self._resolve_thread_id(reply_to, metadata, chat_id=chat_id)
        # Convert standard Markdown to Chat's dialect before chunking so the
        # size limit applies to the rendered form.
        chunks = self._chunk_text(self.format_message(content))
        if not chunks:
            return SendResult(success=False, error="empty message")

        last_result: Optional[SendResult] = None
        typing_msg_name = self._typing_messages.pop(chat_id, None)
        if typing_msg_name == _TYPING_CONSUMED_SENTINEL:
            typing_msg_name = None
        patched_typing = False

        for idx, chunk in enumerate(chunks):
            body: Dict[str, Any] = {"text": chunk}
            # Only new-message creates need a thread; a patch inherits it.
            if thread_id and (idx > 0 or not typing_msg_name):
                body["thread"] = {"name": thread_id}
            try:
                if idx == 0 and typing_msg_name:
                    result = await self._patch_message(typing_msg_name, body)
                    patched_typing = True
                else:
                    result = await self._create_message(chat_id, body)
                last_result = result
            except HttpError as exc:
                status = getattr(getattr(exc, "resp", None), "status", None)
                if status == 403:
                    self._set_fatal_error(
                        code="chat_forbidden",
                        message="Bot lacks access (removed from space or perms revoked)",
                        retryable=False,
                    )
                    return SendResult(success=False, error=str(exc))
                if status == 404:
                    # The typing card was deleted out from under us, or the
                    # space is gone. For a first-chunk patch failure, create
                    # a fresh message instead.
                    if idx == 0 and typing_msg_name:
                        logger.info("Typing card disappeared; creating new message")
                        typing_msg_name = None
                        if thread_id:
                            body["thread"] = {"name": thread_id}
                        result = await self._create_message(chat_id, body)
                        last_result = result
                        continue
                    logger.info("send target 404; skipping")
                    return SendResult(success=False, error="target not found")
                if status == 429:
                    self._rate_limit_hits[chat_id] = self._rate_limit_hits.get(chat_id, 0) + 1
                    if self._rate_limit_hits[chat_id] >= _RATE_LIMIT_WARN_THRESHOLD:
                        logger.warning(
                            "Rate limit hit %d times on chat; throttling",
                            self._rate_limit_hits[chat_id],
                        )
                raise
        if last_result is None:
            return SendResult(success=False, error="empty message")
        if patched_typing:
            self._typing_messages[chat_id] = _TYPING_CONSUMED_SENTINEL
        return last_result

    async def edit_message(
        self,
        chat_id: str,
        message_id: str,
        content: str,
        *,
        finalize: bool = False,
    ) -> SendResult:
        """Edit a previously sent message via ``messages.patch``.

        ``finalize`` is accepted for signature parity and ignored: Google
        Chat's patch API has no streaming lifecycle state.
        """
        if not message_id:
            return SendResult(success=False, error="missing message_id")
        rendered = self.format_message(content)
        # Google Chat rejects messages over 4096 characters with a 400.
        # Returning ``success=False`` lets the stream consumer fall back to
        # ``send()``, which splits the full answer into chunks instead of
        # silently truncating it.
        if len(rendered) > _MAX_TEXT_LENGTH:
            return SendResult(success=False, error="content exceeds Chat message length limit")
        try:
            return await self._patch_message(message_id, {"text": rendered})
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 429:
                self._rate_limit_hits[chat_id] = self._rate_limit_hits.get(chat_id, 0) + 1
            return SendResult(success=False, error=_redact_sensitive(str(exc)))
        except Exception as exc:
            logger.debug("edit_message failed", exc_info=True)
            return SendResult(success=False, error=_redact_sensitive(str(exc)))

    async def delete_message(self, chat_id: str, message_id: str) -> bool:
        """Delete a message -- used sparingly (deletion creates a tombstone)."""
        if not message_id:
            return False

        def _do_delete() -> None:
            (self._chat_api.spaces().messages().delete(name=message_id).execute(http=self._new_authed_http()))

        try:
            await asyncio.to_thread(_do_delete)
            return True
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in {403, 404}:
                return False
            logger.debug(
                "delete_message failed: %s",
                _redact_sensitive(str(exc)),
            )
            return False
        except Exception:
            logger.debug("delete_message failed", exc_info=True)
            return False

    async def _patch_message(self, message_name: str, body: Dict[str, Any]) -> SendResult:
        """Update a message's text (and optionally cards) in place."""
        update_mask_fields = []
        if "text" in body:
            update_mask_fields.append("text")
        if "cardsV2" in body:
            update_mask_fields.append("cardsV2")
        update_mask = ",".join(update_mask_fields) or "text"

        # A patch body cannot carry thread -- the thread is immutable.
        patch_body = {
            k: v
            for k, v in body.items()
            if k
            not in {
                "thread",
            }
        }

        def _do_patch() -> Dict[str, Any]:
            return (
                self._chat_api.spaces()
                .messages()
                .patch(name=message_name, updateMask=update_mask, body=patch_body)
                .execute(http=self._new_authed_http())
            )

        resp = await self._call_with_retry(_do_patch, op_name="messages.patch")
        return SendResult(success=True, message_id=resp.get("name", message_name))

    def _chunk_text(self, text: str) -> List[str]:
        """Split *text* into Chat-size-safe pieces without breaking paragraphs."""
        return _chunk_text(text)

    @staticmethod
    def format_message(content: str) -> str:
        """Convert standard Markdown to Google Chat's formatting dialect."""
        return _format_message(content)

    def _resolve_thread_id(
        self,
        reply_to: Optional[str],
        metadata: Optional[Dict[str, Any]],
        chat_id: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve the Google Chat thread resource name a reply should go under."""
        if metadata:
            for key in ("thread_id", "thread_name", "thread_ts"):
                value = metadata.get(key)
                if value:
                    return str(value)
        if reply_to and "/threads/" in reply_to and "/messages/" not in reply_to:
            return reply_to
        if chat_id:
            cached = self._last_inbound_thread.get(chat_id)
            if cached:
                return cached
        return None

    async def _call_with_retry(
        self,
        sync_fn: Callable[[], Any],
        *,
        op_name: str = "chat-api-call",
    ) -> Any:
        """Run ``sync_fn`` in a worker thread with bounded retry and jittered backoff."""
        delay = _RETRY_BASE_DELAY
        last_exc: Optional[BaseException] = None
        for attempt in range(1, _RETRY_MAX_ATTEMPTS + 1):
            try:
                return await asyncio.to_thread(sync_fn)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_exc = exc
                retryable = _is_retryable_error(exc)
                if not retryable or attempt >= _RETRY_MAX_ATTEMPTS:
                    raise
                jitter = delay * _RETRY_JITTER * random.random()
                wait = min(delay + jitter, _RETRY_MAX_DELAY + _RETRY_JITTER)
                logger.warning(
                    "%s attempt %d/%d failed (%s); retrying in %.2fs",
                    op_name,
                    attempt,
                    _RETRY_MAX_ATTEMPTS,
                    _redact_sensitive(str(exc)),
                    wait,
                )
                try:
                    await asyncio.sleep(wait)
                except asyncio.CancelledError:
                    raise
                delay = min(delay * 2, _RETRY_MAX_DELAY)
        # Defensive -- the loop above always either returns or re-raises.
        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"{op_name}: retry loop exited without result")

    async def _create_message(self, chat_id: str, body: Dict[str, Any]) -> SendResult:
        """Create a message via ``POST spaces/{space}/messages``.

        Whenever ``body`` carries a ``thread.name`` we must also pass
        ``messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD``;
        otherwise Google Chat silently ignores ``thread.name`` and starts a
        new thread anyway.
        """
        kwargs: Dict[str, Any] = {
            "parent": chat_id,
            "body": body,
            # requestId makes a retried create idempotent: a duplicate call
            # with the same ID returns the already-created message instead of
            # posting twice.
            "requestId": uuid.uuid4().hex,
        }
        thread_meta = body.get("thread") or {}
        if thread_meta.get("name"):
            kwargs["messageReplyOption"] = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"

        def _do_create() -> Dict[str, Any]:
            return self._chat_api.spaces().messages().create(**kwargs).execute(http=self._new_authed_http())

        resp = await self._call_with_retry(_do_create, op_name="messages.create")
        resp_thread = (resp.get("thread") or {}).get("name") or ""
        if chat_id and resp_thread:
            try:
                self._thread_count_store.incr(chat_id, resp_thread)
            except Exception:
                logger.debug(
                    "outbound thread-count incr failed",
                    exc_info=True,
                )
        return SendResult(success=True, message_id=resp.get("name"))

    async def send_typing(self, chat_id: str, metadata: Any = None) -> None:
        """Post a visible "Encre is thinking" marker message.

        ``send()`` patches this marker in place with the real response so no
        deletion tombstone appears; ``on_processing_complete`` rewrites it if
        the turn ends without a reply. The create runs in a background task
        tracked by the base adapter so caller cancellation cannot orphan the
        API call.
        """
        if chat_id in self._typing_messages:
            return
        if chat_id in self._typing_card_inflight:
            try:
                await asyncio.wait_for(
                    self._typing_card_inflight[chat_id].wait(),
                    timeout=5.0,
                )
            except (asyncio.TimeoutError, KeyError):
                pass
            return

        thread_id = self._resolve_thread_id(
            reply_to=None,
            metadata=metadata,
            chat_id=chat_id,
        )
        body: Dict[str, Any] = {"text": getattr(self.config, "typing_status_text", None) or "Encre is thinking…"}
        if thread_id:
            body["thread"] = {"name": thread_id}

        completed = asyncio.Event()
        self._typing_card_inflight[chat_id] = completed

        async def _create_and_record() -> None:
            try:
                result = await self._create_message(chat_id, body)
                if result.success and result.message_id:
                    if chat_id not in self._typing_messages:
                        self._typing_messages[chat_id] = result.message_id
                    else:
                        self._orphan_typing_messages.setdefault(chat_id, []).append(result.message_id)
            except Exception:
                logger.debug(
                    "send_typing background create failed",
                    exc_info=True,
                )
            finally:
                self._typing_card_inflight.pop(chat_id, None)
                completed.set()

        task = self._spawn_task(_create_and_record(), name=f"google-chat-typing-{chat_id}")
        if task is None:
            completed.set()
            self._typing_card_inflight.pop(chat_id, None)
            return
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            raise

    async def stop_typing(self, chat_id: str) -> None:
        """Stop the typing indicator -- deliberately a no-op for a live card.

        Deleting the marker would leave a tombstone and strand ``send()``;
        cards stranded by error paths are reaped by
        ``on_processing_complete``.
        """
        current = self._typing_messages.get(chat_id)
        if not current:
            return
        if current == _TYPING_CONSUMED_SENTINEL:
            self._typing_messages.pop(chat_id, None)
            return
        return

    async def on_processing_complete(self, event: MessageEvent, outcome: ProcessingOutcome) -> None:
        """Reap the typing card(s) once the message-handling cycle finishes."""
        if event.source is None:
            return
        chat_id = event.source.chat_id
        try:
            current = self._typing_messages.pop(chat_id, None)
            if current and current != _TYPING_CONSUMED_SENTINEL:
                label = "(interrupted)" if outcome == ProcessingOutcome.CANCELLED else "(no reply)"
                try:
                    await self._patch_message(current, {"text": label})
                except Exception:
                    logger.debug(
                        "on_processing_complete patch fallback failed",
                        exc_info=True,
                    )
            orphans = self._orphan_typing_messages.pop(chat_id, [])
            for orphan_id in orphans:
                try:
                    await self._patch_message(orphan_id, {"text": "(no reply)"})
                except Exception:
                    logger.debug(
                        "orphan typing-card patch failed: %s",
                        orphan_id,
                        exc_info=True,
                    )
        except Exception:
            logger.debug("cleanup in on_processing_complete failed", exc_info=True)

    async def _consume_typing_card_with_text(self, chat_id: str, text: str) -> Optional[SendResult]:
        """Patch the tracked typing card with *text*, avoiding a tombstone.

        Returns ``None`` when there is no real typing card to patch. On a
        transient failure the slot is restored so a later cleanup can still
        retire the card.
        """
        current = self._typing_messages.get(chat_id)
        if not current or current == _TYPING_CONSUMED_SENTINEL:
            return None
        self._typing_messages.pop(chat_id, None)
        try:
            result = await self._patch_message(current, {"text": self.format_message(text)})
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 404:
                return None
            self._typing_messages[chat_id] = current
            raise
        except Exception:
            self._typing_messages[chat_id] = current
            raise
        self._typing_messages[chat_id] = _TYPING_CONSUMED_SENTINEL
        return result

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Look up a space's display name and conversation type."""
        try:
            info = await asyncio.to_thread(lambda: self._chat_api.spaces().get(name=chat_id).execute(http=self._new_authed_http()))
        except HttpError as exc:
            logger.debug("get_chat_info failed: %s", _redact_sensitive(str(exc)))
            return {"name": chat_id, "type": "group", "chat_id": chat_id}
        space_type = (info.get("spaceType") or info.get("type") or "").upper()
        display = info.get("displayName") or chat_id
        return {
            "name": display,
            "type": "dm" if space_type in {"DIRECT_MESSAGE", "DM"} else "group",
            "chat_id": chat_id,
        }
