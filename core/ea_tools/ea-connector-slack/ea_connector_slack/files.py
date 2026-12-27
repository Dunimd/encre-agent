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

"""Attachment upload, download and media mixin for ``SlackAdapter``."""

import asyncio
import logging
import os
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

import httpx

from encre.pluginapi.gateway import (
    SendResult,
    cache_audio_from_bytes,
    cache_image_from_bytes,
    safe_url_for_log,
)
from encre.pluginapi.web import is_safe_url, redirect_target_from_response

from .common import is_retryable_slack_error, slack_retry_delay

logger = logging.getLogger(__name__)


class _SlackFilesMixin:
    """File, image, audio, video and document helpers for ``SlackAdapter``."""

    def _describe_slack_api_error(self, response: Any, *, file_obj: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """Turn Slack API auth/permission failures into user-facing text that says what to fix.

        Args:
            response: The Slack API response object exposing ``get``.
            file_obj: Optional file metadata used to name the failing
                attachment.

        Returns:
            A user-facing message, or ``None`` when the error is not
            recognised or the response is missing.
        """
        if response is None or not hasattr(response, "get"):
            return None

        error = str(response.get("error", "") or "").strip()
        if not error:
            return None

        file_label = str((file_obj or {}).get("name") or (file_obj or {}).get("id") or "this attachment")
        needed = str(response.get("needed", "") or "").strip()
        provided = str(response.get("provided", "") or "").strip()
        reinstall_hint = " Update the Slack app scopes/settings and reinstall the app to the workspace."
        provided_hint = f" Current bot scopes: {provided}." if provided else ""

        if error == "missing_scope":
            needed_hint = f"Missing scope: {needed}." if needed else "Missing required Slack scope."
            return f"Slack attachment access failed for {file_label}. {needed_hint}{provided_hint}{reinstall_hint}"
        if error in {"not_authed", "invalid_auth", "account_inactive", "token_revoked"}:
            return f"Slack attachment access failed for {file_label} because the bot token is not authorized ({error}). Refresh the token/reinstall the app."
        if error in {"file_not_found", "file_deleted"}:
            return f"Slack attachment {file_label} is no longer available ({error})."
        if error in {
            "access_denied",
            "file_access_denied",
            "no_permission",
            "not_allowed_token_type",
            "restricted_action",
        }:
            return f"Slack attachment access failed for {file_label} because the bot does not have permission ({error}). Check workspace permissions/scopes and reinstall if needed."
        return None

    def _describe_slack_download_failure(self, exc: Exception, *, file_obj: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """Turn Slack download exceptions into user-facing attachment diagnostics.

        Args:
            exc: The exception raised while downloading the attachment.
            file_obj: Optional file metadata used to name the failing
                attachment.

        Returns:
            A user-facing message, or ``None`` when the cause is not recognised.
        """
        file_label = str((file_obj or {}).get("name") or (file_obj or {}).get("id") or "this attachment")

        response = getattr(exc, "response", None)
        api_detail = self._describe_slack_api_error(response, file_obj=file_obj)
        if api_detail:
            return api_detail

        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            if status == 401:
                return f"Slack attachment access failed for {file_label} with HTTP 401. The bot token is not authorized for this file."
            if status == 403:
                return f"Slack attachment access failed for {file_label} with HTTP 403. The bot likely lacks permission or scope to read this file."
            if status == 404:
                return f"Slack attachment {file_label} returned HTTP 404 and is no longer reachable."

        message = str(exc)
        if "Slack returned HTML instead of media" in message or "non-image data" in message:
            return (
                f"Slack attachment access failed for {file_label}: Slack returned an HTML/login or non-media response. "
                "This usually means a scope, auth, or file-permission problem."
            )
        return None

    async def _upload_slack_file_with_retry(
        self,
        chat_id: str,
        *,
        file_path: Optional[str] = None,
        content: Optional[bytes] = None,
        filename: Optional[str] = None,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload one file through ``files_upload_v2`` with bounded retries.

        Accepts either a local ``file_path`` or in-memory ``content`` bytes.
        Transient failures (429/5xx/timeouts) are retried up to three times,
        honoring Slack's ``Retry-After`` header.
        """
        if not self._app:
            return SendResult(success=False, error="Not connected")

        display_name = filename or (os.path.basename(file_path) if file_path else "file")
        thread_ts = self._resolve_thread_ts(reply_to, metadata)
        upload_kwargs: Dict[str, Any] = {
            "channel": chat_id,
            "filename": display_name,
            "initial_comment": caption or "",
        }
        if file_path is not None:
            upload_kwargs["file"] = file_path
        else:
            upload_kwargs["content"] = content or b""
        if thread_ts:
            upload_kwargs["thread_ts"] = thread_ts

        for attempt in range(3):
            try:
                result = await self._get_client(
                    chat_id,
                    team_id=self._metadata_team_id(metadata),
                ).files_upload_v2(**upload_kwargs)
                self._record_uploaded_file_thread(chat_id, thread_ts)
                return SendResult(success=True, raw=result)
            except Exception as exc:
                if attempt >= 2 or not self._is_retryable_upload_error(exc):
                    raise
                delay = slack_retry_delay(exc, attempt)
                logger.debug(
                    "[Slack] Upload retry %d/2 for %s: %s",
                    attempt + 1,
                    display_name,
                    exc,
                )
                await asyncio.sleep(delay)
        return SendResult(success=False, error="Slack upload failed")

    async def _upload_file(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local file into Slack."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        return await self._upload_slack_file_with_retry(
            chat_id,
            file_path=file_path,
            filename=os.path.basename(file_path),
            caption=caption,
            reply_to=reply_to,
            metadata=metadata,
        )

    async def send_multiple_images(
        self,
        chat_id: str,
        images: List[Tuple[str, str]],
        metadata: Optional[Dict[str, Any]] = None,
        human_delay: float = 0.0,
    ) -> None:
        """Send a batch of images as one Slack message carrying several file uploads.

        Uses ``files_upload_v2`` with its ``file_uploads`` parameter so all the
        images attach to a single ``initial_comment`` message instead of becoming
        N separate messages. Any failure falls back to a per-image loop.

        The batch limit is 10 file uploads per call (Slack's server-side cap).
        """
        if not self._app:
            return
        if not images:
            return

        thread_ts = self._resolve_thread_ts(None, metadata)

        CHUNK = 10
        chunks = [images[i : i + CHUNK] for i in range(0, len(images), CHUNK)]

        for chunk_idx, chunk in enumerate(chunks):
            if human_delay > 0 and chunk_idx > 0:
                await asyncio.sleep(human_delay)

            file_uploads: List[Dict[str, Any]] = []
            initial_comment_parts: List[str] = []
            try:
                async with httpx.AsyncClient(
                    timeout=30.0,
                    follow_redirects=True,
                    event_hooks={"response": [self._slack_ssrf_redirect_guard]},
                ) as http_client:
                    for image_url, alt_text in chunk:
                        if alt_text:
                            initial_comment_parts.append(alt_text)

                        if image_url.startswith("file://"):
                            local_path = unquote(image_url[7:])
                            if not os.path.exists(local_path):
                                logger.warning("[Slack] Skipping missing image: %s", local_path)
                                continue
                            file_uploads.append(
                                {
                                    "file": local_path,
                                    "filename": os.path.basename(local_path),
                                }
                            )
                        else:
                            if not is_safe_url(image_url):
                                logger.warning("[Slack] Blocked unsafe image URL in batch")
                                continue
                            try:
                                response = await http_client.get(image_url)
                                response.raise_for_status()
                                ext = "png"
                                ct = response.headers.get("content-type", "")
                                if "jpeg" in ct or "jpg" in ct:
                                    ext = "jpg"
                                elif "gif" in ct:
                                    ext = "gif"
                                elif "webp" in ct:
                                    ext = "webp"
                                file_uploads.append(
                                    {
                                        "content": response.content,
                                        "filename": f"image_{len(file_uploads)}.{ext}",
                                    }
                                )
                            except Exception as dl_err:
                                logger.warning(
                                    "[Slack] Download failed for %s: %s",
                                    safe_url_for_log(image_url),
                                    dl_err,
                                )
                                continue

                if not file_uploads:
                    continue

                initial_comment = "\n".join(initial_comment_parts) if initial_comment_parts else ""
                logger.info(
                    "[Slack] Sending %d image(s) in single files_upload_v2 (chunk %d/%d)",
                    len(file_uploads),
                    chunk_idx + 1,
                    len(chunks),
                )
                upload_kwargs: Dict[str, Any] = {
                    "channel": chat_id,
                    "file_uploads": file_uploads,
                    "initial_comment": initial_comment,
                }
                if thread_ts:
                    upload_kwargs["thread_ts"] = thread_ts
                await self._get_client(chat_id, team_id=self._metadata_team_id(metadata)).files_upload_v2(**upload_kwargs)
                self._record_uploaded_file_thread(chat_id, thread_ts)
            except Exception as e:
                logger.warning(
                    "[Slack] Multi-image files_upload_v2 failed (chunk %d/%d), falling back to per-image: %s",
                    chunk_idx + 1,
                    len(chunks),
                    e,
                    exc_info=True,
                )
                for fallback_index, (image_url, alt_text) in enumerate(chunk):
                    if human_delay > 0 and fallback_index > 0:
                        await asyncio.sleep(human_delay)
                    await self.send_image(
                        chat_id,
                        image_url,
                        caption=alt_text or None,
                        metadata=metadata,
                    )

    def _record_uploaded_file_thread(self, chat_id: str, thread_ts: Optional[str]) -> None:
        """Count a successful file upload as bot participation in that thread."""
        if not thread_ts:
            return
        self._bot_message_ts.add(thread_ts)
        if len(self._bot_message_ts) > self._BOT_TS_MAX:
            excess = len(self._bot_message_ts) - self._BOT_TS_MAX // 2
            for old_ts in list(self._bot_message_ts)[:excess]:
                self._bot_message_ts.discard(old_ts)

    def _is_retryable_upload_error(self, exc: Exception) -> bool:
        """Best-effort detection of a transient Slack upload failure."""
        return is_retryable_slack_error(exc)

    @staticmethod
    async def _slack_ssrf_redirect_guard(response: Any) -> None:
        """Re-validate redirect targets so a public URL cannot bounce into a private IP."""
        redirect_url = redirect_target_from_response(response)
        if redirect_url and not is_safe_url(redirect_url):
            raise ValueError("Blocked redirect to private/internal address")

    async def send_image_file(
        self,
        chat_id: str,
        image_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a local image file and send it to Slack."""
        try:
            return await self._upload_file(chat_id, image_path, caption, reply_to, metadata)
        except FileNotFoundError:
            return SendResult(success=False, error=f"Image file not found: {image_path}")
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[%s] Failed to send local Slack image %s: %s",
                self.name,
                image_path,
                e,
                exc_info=True,
            )
            # image_path is a host-local path; never echo it into the chat.
            text = "⚠️ Couldn't deliver the image attachment."
            if caption:
                text = f"{caption}\n{text}"
            return await self.send(chat_id, text, reply_to=reply_to, metadata=metadata)

    async def send_image(
        self,
        chat_id: str,
        image_url: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload an image URL to Slack as a file."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        if not is_safe_url(image_url):
            logger.warning("[Slack] Blocked unsafe image URL (SSRF protection)")
            text = f"{caption}\n{image_url}" if caption else image_url
            return await self.send(chat_id, text, reply_to=reply_to, metadata=metadata)

        try:
            # Fetch the image bytes first
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                event_hooks={"response": [self._slack_ssrf_redirect_guard]},
            ) as client:
                response = await client.get(image_url)
                response.raise_for_status()

            return await self._upload_slack_file_with_retry(
                chat_id,
                content=response.content,
                filename="image.png",
                caption=caption,
                reply_to=reply_to,
                metadata=metadata,
            )

        except Exception as e:  # pragma: no cover - defensive logging
            logger.warning(
                "[Slack] Failed to upload image from URL %s, falling back to text: %s",
                safe_url_for_log(image_url),
                e,
                exc_info=True,
            )
            # Fall back to sending the URL itself as text
            text = f"{caption}\n{image_url}" if caption else image_url
            return await self.send(
                chat_id=chat_id,
                content=text,
                reply_to=reply_to,
                metadata=metadata,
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
        """Upload an audio file to Slack."""
        try:
            return await self._upload_file(chat_id, audio_path, caption, reply_to, metadata)
        except FileNotFoundError:
            return SendResult(success=False, error=f"Audio file not found: {audio_path}")
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[Slack] Failed to send audio file %s: %s",
                audio_path,
                e,
                exc_info=True,
            )
            return SendResult(success=False, error=str(e))

    async def send_video(
        self,
        chat_id: str,
        video_path: str,
        caption: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a video file to Slack."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        if not os.path.exists(video_path):
            return SendResult(success=False, error=f"Video file not found: {video_path}")

        try:
            return await self._upload_slack_file_with_retry(
                chat_id,
                file_path=video_path,
                filename=os.path.basename(video_path),
                caption=caption,
                reply_to=reply_to,
                metadata=metadata,
            )
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[%s] Failed to send video %s: %s",
                self.name,
                video_path,
                e,
                exc_info=True,
            )
            # video_path is a host-local path; never echo it into the chat.
            text = "⚠️ Couldn't deliver the video attachment."
            if caption:
                text = f"{caption}\n{text}"
            return await self.send(chat_id, text, reply_to=reply_to, metadata=metadata)

    async def send_document(
        self,
        chat_id: str,
        file_path: str,
        caption: Optional[str] = None,
        file_name: Optional[str] = None,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Upload a document/file attachment to Slack."""
        if not self._app:
            return SendResult(success=False, error="Not connected")

        if not os.path.exists(file_path):
            return SendResult(success=False, error=f"File not found: {file_path}")

        display_name = file_name or os.path.basename(file_path)

        try:
            return await self._upload_slack_file_with_retry(
                chat_id,
                file_path=file_path,
                filename=display_name,
                caption=caption,
                reply_to=reply_to,
                metadata=metadata,
            )
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[%s] Failed to send document %s: %s",
                self.name,
                file_path,
                e,
                exc_info=True,
            )
            # file_path is a host-local path; never echo it into the chat.
            # display_name comes from the caller-supplied file_name (or the
            # basename of the host path) and is just the user-facing filename --
            # safe to surface so the user knows which file failed.
            text = f"⚠️ Couldn't deliver the file attachment ({display_name})."
            if caption:
                text = f"{caption}\n{text}"
            return await self.send(chat_id, text, reply_to=reply_to, metadata=metadata)

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Look up basic information about a Slack channel."""
        if not self._app:
            return {"name": chat_id, "type": "unknown"}

        try:
            result = await self._get_client(chat_id).conversations_info(channel=chat_id)
            channel = result.get("channel", {})
            is_dm = channel.get("is_im", False)
            return {
                "name": channel.get("name", chat_id),
                "type": "dm" if is_dm else "group",
            }
        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(
                "[Slack] Failed to fetch chat info for %s: %s",
                chat_id,
                e,
                exc_info=True,
            )
            return {"name": chat_id, "type": "unknown"}

    # ----- Adapter-internal handlers -----

    async def _download_slack_file(self, url: str, ext: str, audio: bool = False, team_id: str = "") -> str:
        """Download a Slack file authenticated with the bot token and cache it."""
        data = await self._download_slack_file_bytes(url, team_id)
        if audio:
            return cache_audio_from_bytes(data, ext)
        return cache_image_from_bytes(data, ext)

    async def _download_slack_file_bytes(self, url: str, team_id: str = "") -> bytes:
        """Download a Slack file and return its raw bytes, retrying transient failures."""
        bot_token = self._team_clients[team_id].token if team_id and team_id in self._team_clients else self.config.token

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            for attempt in range(3):
                try:
                    response = await client.get(
                        url,
                        headers={"Authorization": f"Bearer {bot_token}"},
                    )
                    response.raise_for_status()

                    # Slack can answer with an HTML sign-in or redirect page instead of the
                    # media bytes (for example an expired token or restricted
                    # file access). Detect that here so garbage is never cached
                    # and handed to downstream tools.
                    ct = response.headers.get("content-type", "")
                    if "text/html" in ct:
                        raise ValueError(
                            f"Slack returned HTML instead of media (content-type: {ct}); check bot token scopes and file permissions"
                        )
                    return response.content
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    if status < 429 or attempt >= 2:
                        raise
                    delay = slack_retry_delay(exc, attempt)
                    logger.debug(
                        "Slack file download retry %d/2 for %s: %s",
                        attempt + 1,
                        url[:80],
                        exc,
                    )
                    await asyncio.sleep(delay)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt >= 2:
                        raise
                    delay = slack_retry_delay(exc, attempt)
                    logger.debug(
                        "Slack file download retry %d/2 for %s: %s",
                        attempt + 1,
                        url[:80],
                        exc,
                    )
                    await asyncio.sleep(delay)
        return b""

    # --- Channel mention gating -------------------------------------------------
