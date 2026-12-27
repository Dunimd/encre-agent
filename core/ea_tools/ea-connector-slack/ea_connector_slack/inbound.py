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

"""Inbound Slack event routing mixin for ``SlackAdapter``."""

import asyncio
import logging
import os
import re
from typing import Any, List, Optional

from encre.pluginapi.gateway import (
    MessageEvent,
    MessageType,
    SUPPORTED_DOCUMENT_TYPES,
    SUPPORTED_VIDEO_TYPES,
    TEXT_INJECT_EXTENSIONS,
    cache_document_from_bytes,
    cache_video_from_bytes,
)

from .common import (
    _SLACK_EXT_TO_AUDIO_MIME,
    _extract_text_from_slack_blocks,
    _is_slack_voice_clip,
    _resolve_slack_audio_ext,
    _serialize_slack_blocks_for_agent,
)

logger = logging.getLogger(__name__)


class _SlackInboundMixin:
    """Socket Mode inbound event handlers for ``SlackAdapter``."""

    async def _handle_slack_file_shared(self, event: dict, body: Optional[dict] = None) -> None:
        """Fallback for Slack file shares that never arrive as message.files.

        Slack documents ``file_shared`` as a file-ID-only event, so the caller
        must fetch ``files.info`` to obtain the file object. Deliberately keep
        this path narrow: ordinary image, audio and document uploads already
        arrive on the message event, but some video shares have only ever been
        observed through this lifecycle event.
        """
        channel_id = event.get("channel_id") or event.get("channel") or ""
        file_id = event.get("file_id") or (event.get("file") or {}).get("id") or ""
        if not channel_id or not file_id:
            return

        team_id = self._event_team_id(event, body)
        try:
            client = self._team_clients.get(team_id) if team_id else None
            info_resp = await (client or self._get_client(channel_id)).files_info(file=file_id)
        except Exception as exc:
            response = getattr(exc, "response", None)
            detail = self._describe_slack_api_error(response, file_obj={"id": file_id})
            logger.warning("[Slack] files.info error for file_shared %s: %s", file_id, detail or exc)
            return

        if not info_resp.get("ok"):
            detail = self._describe_slack_api_error(info_resp, file_obj={"id": file_id})
            logger.warning(
                "[Slack] files.info failed for file_shared %s: %s",
                file_id,
                detail or info_resp.get("error"),
            )
            return

        file_obj = info_resp.get("file") or {}
        if not str(file_obj.get("mimetype", "")).startswith("video/"):
            return

        share = None
        for bucket in (file_obj.get("shares") or {}).values():
            if not isinstance(bucket, dict):
                continue
            channel_shares = bucket.get(channel_id)
            if channel_shares:
                share = channel_shares[0]
                break
            if share is None:
                for shares in bucket.values():
                    if shares:
                        share = shares[0]
                        break
        share = share or {}
        ts = share.get("ts") or event.get("event_ts") or ""
        thread_ts = share.get("thread_ts") or ""

        # Give Slack's normal message.file_share event a chance to arrive first.
        # When it does, _handle_slack_message records the same share ts and
        # this fallback bails out instead of duplicating the user turn.
        await asyncio.sleep(0.75)
        if ts and self._dedup.is_duplicate(channel_id, ts):
            return

        fallback_event = {
            "type": "message",
            "subtype": "file_share",
            "text": "",
            "user": event.get("user_id") or file_obj.get("user", ""),
            "channel": channel_id,
            "channel_type": "im" if channel_id.startswith("D") else "channel",
            "team": team_id,
            "ts": "",  # already recorded above; avoid tripping our own dedup guard
            "files": [file_obj],
        }
        if thread_ts and thread_ts != ts:
            fallback_event["thread_ts"] = thread_ts
        await self._handle_slack_message(fallback_event)

    async def _handle_slack_message(self, event: dict, payload: Optional[dict] = None) -> None:
        """Handle an incoming Slack message event."""
        # Dedup: Slack Socket Mode can redeliver events after reconnects (#4777).
        # Key by channel + ts so identical timestamps in different channels do
        # not suppress each other.
        event_ts = event.get("ts", "")
        event_channel = event.get("channel") or event.get("channel_id") or ""
        if event_ts and self._dedup.is_duplicate(str(event_channel), event_ts):
            return

        # Bot message filtering (SLACK_ALLOW_BOTS / config allow_bots):
        #   "none"     -- ignore every bot message (the default)
        #   "mentions" -- accept bot messages only when they @mention us
        #   "all"      -- accept all bot messages (except our own)
        if event.get("bot_id") or event.get("subtype") == "bot_message":
            allow_bots_raw = self.config.extra.get("allow_bots", "")
            if allow_bots_raw is None or allow_bots_raw == "":
                allow_bots_raw = os.getenv("SLACK_ALLOW_BOTS", "none")
            if isinstance(allow_bots_raw, bool):
                allow_bots = "all" if allow_bots_raw else "none"
            else:
                allow_bots = str(allow_bots_raw).lower().strip()
                if allow_bots in {"false", "0", "no", "off"}:
                    allow_bots = "none"
                elif allow_bots in {"true", "1", "yes", "on"}:
                    allow_bots = "all"
            if allow_bots == "none":
                return
            elif allow_bots == "mentions":
                text_check = event.get("text", "")
                if self._bot_user_id and f"<@{self._bot_user_id}>" not in text_check:
                    return
            # "all" simply continues on to process the message
            # Skip our own messages so the bot cannot echo itself in a loop
            msg_user = event.get("user", "")
            if msg_user and self._bot_user_id and msg_user == self._bot_user_id:
                return

        # Skip edit/delete notifications; only new messages are routed on
        subtype = event.get("subtype")
        if subtype in {"message_changed", "message_deleted"}:
            return

        original_text = event.get("text", "")

        # Slack rejects native slash commands inside threads ("X is not supported
        # in threads. Sorry!"), so a leading ``!`` is accepted as an
        # alternate command prefix and rewritten to ``/``; the rest of the
        # pipeline (MessageType.COMMAND tagging, gateway dispatcher) then
        # treats it as an ordinary slash command.  The rewrite only happens
        # when the first token resolves to a known gateway command, so
        # casual messages such as "!nice work" pass through untouched.
        if original_text.startswith("!"):
            try:
                from encre.pluginapi.system import is_gateway_known_command

                first_token = original_text[1:].split(maxsplit=1)[0]
                # Drop the "@suffix" the same way get_command() does, so a form
                # like ``!stop@encre`` still resolves to its command.
                cmd_name = first_token.split("@", 1)[0].lower()
                if cmd_name and "/" not in cmd_name and is_gateway_known_command(cmd_name):
                    original_text = "/" + original_text[1:]
            except Exception:  # pragma: no cover - defensive
                pass

        text = original_text

        # Fold quoted/forwarded content out of the ``blocks`` array into ``text``.
        # The modern composer stores forwarded messages as
        # ``rich_text_quote`` elements inside ``blocks``, and those never
        # appear in the plain ``text`` field, so without this merge the
        # agent would see an incomplete message.
        blocks = event.get("blocks")
        if blocks:
            blocks_text = _extract_text_from_slack_blocks(blocks)
            if blocks_text:
                # Append only when the blocks carry text absent from the plain
                # text field, so nothing is duplicated.
                stripped_blocks = blocks_text.strip()
                if stripped_blocks and stripped_blocks not in text.strip():
                    logger.debug(
                        "Slack: extracted additional text from blocks (likely quoted/forwarded content): %s",
                        stripped_blocks[:300],
                    )
                    text = (text.strip() + "\n" + stripped_blocks).strip()

            blocks_payload = _serialize_slack_blocks_for_agent(blocks)
            if blocks_payload:
                text = (text.strip() + "\n\n" + blocks_payload).strip()

        # Fold link unfurls and rich attachments (e.g. Notion previews) into
        # ``text``.  Unfurled link previews sit in the ``attachments`` array
        # as title / title_link or from_url / text / footer / fallback
        # fields, none of which reach the agent through ``text`` alone.
        slack_attachments = event.get("attachments") or []
        if slack_attachments:
            att_parts: list[str] = []
            for att in slack_attachments:
                att_title = att.get("title", "")
                att_url = att.get("title_link", "") or att.get("from_url", "")
                att_text = att.get("text", "")
                att_footer = att.get("footer", "")
                att_fallback = att.get("fallback", "")

                # Skip is_msg_unfurl attachments: they mirror bot messages and
                # would echo our own output back to the agent.
                if att.get("is_msg_unfurl"):
                    continue

                # Build the readable markdown line for this attachment.
                if att_title and att_url:
                    header = f"📎 [{att_title}]({att_url})"
                elif att_title:
                    header = f"📎 {att_title}"
                elif att_url:
                    header = f"📎 {att_url}"
                else:
                    header = None

                # Prefer the preview text, else the fallback description.
                body = att_text or att_fallback or ""
                if body:
                    body = body.strip()
                    if len(body) > 500:
                        body = body[:497] + "..."

                if header and body:
                    section = f"{header}\n   {body}"
                elif header:
                    section = header
                elif body:
                    section = f"📎 {body}"
                else:
                    continue

                # Skip only when the fully rendered section already appears in
                # ``text``.  The shared URL usually is already in the user's
                # message, so deduplicating on URL or title alone would drop
                # the preview body the agent actually needs.
                if section in text:
                    continue

                if att_footer:
                    section = f"{section}\n   _{att_footer}_"

                att_parts.append(section)

            if att_parts:
                attachment_text = "\n\n".join(att_parts)
                text = (text.strip() + "\n\n" + attachment_text).strip()
                logger.debug(
                    "Slack: appended %d link unfurl(s) to message text",
                    len(att_parts),
                )

        channel_id = event.get("channel", "")
        ts = event.get("ts", "")
        outer_team_id = self._event_team_id(event, payload)
        assistant_meta = self._lookup_assistant_thread_metadata(
            event,
            channel_id=channel_id,
            thread_ts=event.get("thread_ts", ""),
            team_id=outer_team_id,
            body=payload,
        )
        user_id = event.get("user") or assistant_meta.get("user_id", "")
        if not channel_id:
            channel_id = assistant_meta.get("channel_id", "")
        team_id = outer_team_id or assistant_meta.get("team_id", "")
        agent_context = self._agent_view_context_for_event(event, str(team_id or ""), str(user_id or ""))

        # Remember which workspace owns this channel
        if team_id and channel_id:
            self._channel_team[channel_id] = team_id

        # Classify the message as a DM (im = 1:1, mpim = group) or a channel post
        channel_type = event.get("channel_type", "")
        if not channel_type and channel_id.startswith("D"):
            channel_type = "im"
        is_dm = channel_type in {"im", "mpim"}
        # Only a 1:1 IM is treated as a private conversation with a single
        # human: exempt from @mentions and safe to react to like any DM.
        # An MPIM (group DM) is a shared surface where several humans can
        # see and trigger the bot, so it obeys the same operator controls as
        # a channel (allowed_channels / require_mention / strict_mention /
        # free_response_channels) and must not collect reaction noise on
        # messages that never address the bot.  Session and thread scoping
        # below still treat both as DM-style persistent conversations.
        is_one_to_one_dm = channel_type == "im"

        # Resolve thread_ts, which also drives the session key.
        # DMs: when dm_top_level_threads_as_sessions is on (the default) a
        # top-level DM message takes its own ts as the thread key so every
        # such reply thread gets a separate session, matching channel
        # behaviour; set the flag to false to share one session per channel.
        # Channels: three cases apply.
        #   (a) a genuine thread reply  -> scope the session to that thread
        #   (b) top-level with reply_in_thread=true (the default) -> treat the
        #       message ts as a synthetic thread root so the reply still lands
        #       in a thread and the session is keyed per thread root
        #   (c) top-level with reply_in_thread=false -> leave thread_ts None so
        #       the whole channel shares one session and context accumulates
        #       across messages (#15421 bug 1)
        if is_dm:
            thread_ts = event.get("thread_ts") or assistant_meta.get("thread_ts")
            if not thread_ts and self._dm_top_level_threads_as_sessions():
                thread_ts = ts
        else:
            event_thread_ts_raw = event.get("thread_ts")
            # Mirror ``is_thread_reply`` below: a payload where thread_ts
            # equals ts (some thread-root shapes) is not a genuine reply, so it
            # must not block the shared-session path.  Deriving both from the
            # same invariant keeps the branches in sync if Slack ships a new
            # payload variant (Copilot on #15464).
            if event_thread_ts_raw and event_thread_ts_raw != ts:
                thread_ts = event_thread_ts_raw
            elif self.config.extra.get("reply_in_thread", True):
                # Default: reuse ts as a synthetic thread root so this
                # top-level message gets its own session.
                thread_ts = ts
            else:
                # No thread key, so the session manager groups by
                # (platform, channel_id, None) and the channel shares one
                # conversation.  Outbound reply_to_message_id is already gated
                # on ``thread_ts != ts``, so None yields a non-threaded reply
                # with no further change.
                thread_ts = None

        # In channels, a message is processed when any of these hold:
        #   0. The channel is listed in free_response_channels, or require_mention
        #      is disabled -- process regardless of mention.
        #   1. The bot is @mentioned in the message, or
        #   2. The message replies in a thread the bot started or joined, or
        #   3. The thread already contains a bot @mention, or
        #   4. A session for this thread already exists (survives restarts).
        bot_uid = self._team_bot_user_ids.get(team_id, self._bot_user_id)
        routing_text = original_text or ""
        is_mentioned = bool((bot_uid and f"<@{bot_uid}>" in routing_text) or self._slack_message_matches_mention_patterns(routing_text))
        event_thread_ts = event.get("thread_ts")
        is_thread_reply = bool(event_thread_ts and event_thread_ts != ts)

        if not is_one_to_one_dm and bot_uid:
            # Channel allow-list: when configured, only these channels are served
            allowed_channels = self._slack_allowed_channels()
            if allowed_channels and channel_id not in allowed_channels:
                logger.debug("[Slack] Ignoring message in non-allowed channel: %s", channel_id)
                return

            if channel_id in self._slack_free_response_channels():
                pass  # Free-response channel -- always process
            elif not self._slack_require_mention():
                pass  # @mention requirement disabled for Slack
            elif self._slack_strict_mention() and not is_mentioned:
                return  # Strict mode: wait until the bot is @mentioned again
            elif not is_mentioned:
                reply_to_bot_thread = is_thread_reply and event_thread_ts in self._bot_message_ts
                in_mentioned_thread = event_thread_ts is not None and event_thread_ts in self._mentioned_threads
                has_session = is_thread_reply and self._has_active_session_for_thread(
                    channel_id=channel_id,
                    thread_ts=event_thread_ts,
                    user_id=user_id,
                    team_id=team_id,
                )
                if not reply_to_bot_thread and not in_mentioned_thread and not has_session:
                    return

        if is_mentioned:
            # Remove the bot mention from the text before routing
            text = text.replace(f"<@{bot_uid}>", "").strip()
            # Remember this thread so later messages in it trigger the bot
            # without a fresh mention.  Skipped under strict_mention, where
            # every turn needs its own mention -- remembering the thread
            # would defeat that setting and re-open agent-to-agent ack loops.
            if event_thread_ts and not self._slack_strict_mention():
                self._mentioned_threads.add(event_thread_ts)
                if len(self._mentioned_threads) > self._MENTIONED_THREADS_MAX:
                    to_remove = list(self._mentioned_threads)[: self._MENTIONED_THREADS_MAX // 2]
                    for t in to_remove:
                        self._mentioned_threads.discard(t)

        # Pull in the thread history on first entry to a thread (no session yet),
        # so the agent can follow the conversation that led to this reply.
        if is_thread_reply and not self._has_active_session_for_thread(
            channel_id=channel_id,
            thread_ts=event_thread_ts,
            user_id=user_id,
            team_id=team_id,
        ):
            thread_context = await self._fetch_thread_context(
                channel_id=channel_id,
                thread_ts=event_thread_ts,
                current_ts=ts,
                team_id=team_id,
            )
            if thread_context:
                text = thread_context + text

        # Classify the incoming message as plain text or a slash command
        msg_type = MessageType.TEXT
        if (original_text or "").startswith("/"):
            msg_type = MessageType.COMMAND

        # Cache file attachments into the media lists
        media_urls = []
        media_types = []
        attachment_notices: List[str] = []
        files = event.get("files", [])
        for f in files:
            # Files posted in Slack Connect channels arrive as stubs with
            # file_access="check_file_info" and no URL fields, so a
            # files.info call is required to obtain url_private_download
            # before anything can be downloaded.
            # https://docs.slack.dev/reference/objects/file-object/#slack_connect_files
            if f.get("file_access") == "check_file_info":
                file_id = f.get("id")
                if not file_id:
                    continue
                try:
                    info_resp = await self._get_client(channel_id, team_id=team_id).files_info(file=file_id)
                    if info_resp.get("ok"):
                        f = info_resp["file"]
                    else:
                        detail = self._describe_slack_api_error(info_resp, file_obj=f)
                        if detail:
                            attachment_notices.append(detail)
                            logger.warning("[Slack] %s", detail)
                        else:
                            logger.warning(
                                "[Slack] files.info failed for %s: %s",
                                file_id,
                                info_resp.get("error"),
                            )
                        continue
                except Exception as e:
                    response = getattr(e, "response", None)
                    detail = self._describe_slack_api_error(response, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] files.info error for %s: %s",
                            file_id,
                            e,
                            exc_info=True,
                        )
                    continue

            mimetype = f.get("mimetype", "unknown")
            url = f.get("url_private_download") or f.get("url_private", "")
            if mimetype.startswith("image/") and url:
                try:
                    ext = "." + mimetype.split("/")[-1].split(";")[0]
                    if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
                        ext = ".jpg"
                    # Private Slack URLs only accept the bot token as an auth header
                    cached = await self._download_slack_file(url, ext, team_id=team_id)
                    media_urls.append(cached)
                    media_types.append(mimetype)
                except Exception as e:  # pragma: no cover - defensive logging
                    detail = self._describe_slack_download_failure(e, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] Failed to cache image from %s: %s",
                            url,
                            e,
                            exc_info=True,
                        )
            elif mimetype.startswith("audio/") and url:
                try:
                    ext = _resolve_slack_audio_ext(f, mimetype)
                    cached = await self._download_slack_file(url, ext, audio=True, team_id=team_id)
                    media_urls.append(cached)
                    media_types.append(mimetype)
                except Exception as e:  # pragma: no cover - defensive logging
                    detail = self._describe_slack_download_failure(e, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] Failed to cache audio from %s: %s",
                            url,
                            e,
                            exc_info=True,
                        )
            elif mimetype.startswith("video/") and url and _is_slack_voice_clip(f):
                # Voice clips recorded in the Slack app are audio-only MP4 containers
                # that Slack sometimes labels with a ``video/mp4`` mimetype.
                # Cache them as audio and report an ``audio/*`` type so the
                # gateway sends them to speech-to-text rather than video
                # understanding; without this, in-app voice messages are
                # never transcribed.
                try:
                    ext = _resolve_slack_audio_ext(f, mimetype)
                    cached = await self._download_slack_file(url, ext, audio=True, team_id=team_id)
                    media_urls.append(cached)
                    # Report an audio mimetype consistent with the cached extension
                    # so downstream speech-to-text routing accepts it.
                    media_types.append(_SLACK_EXT_TO_AUDIO_MIME.get(ext, "audio/mp4"))
                    logger.debug(
                        "[Slack] Cached voice clip (mislabeled %s) as audio: %s",
                        mimetype,
                        cached,
                    )
                except Exception as e:  # pragma: no cover - defensive logging
                    detail = self._describe_slack_download_failure(e, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] Failed to cache voice clip from %s: %s",
                            url,
                            e,
                            exc_info=True,
                        )
            elif mimetype.startswith("video/") and url:
                try:
                    original_filename = f.get("name", "")
                    _, ext = os.path.splitext(original_filename)
                    ext = ext.lower()
                    if ext not in SUPPORTED_VIDEO_TYPES:
                        mime_to_ext = {v: k for k, v in SUPPORTED_VIDEO_TYPES.items()}
                        ext = mime_to_ext.get(mimetype.split(";", 1)[0].lower(), ".mp4")

                    raw_bytes = await self._download_slack_file_bytes(url, team_id=team_id)
                    cached_path = cache_video_from_bytes(raw_bytes, ext=ext)
                    media_urls.append(cached_path)
                    media_types.append(SUPPORTED_VIDEO_TYPES.get(ext, mimetype))
                    logger.debug("[Slack] Cached user video: %s", cached_path)
                except Exception as e:  # pragma: no cover - defensive logging
                    detail = self._describe_slack_download_failure(e, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] Failed to cache video from %s: %s",
                            url,
                            e,
                            exc_info=True,
                        )
            elif url:
                # Otherwise treat the file as a document attachment
                try:
                    original_filename = f.get("name", "")
                    ext = ""
                    if original_filename:
                        _, ext = os.path.splitext(original_filename)
                        ext = ext.lower()

                    # No extension in the filename: reverse-lookup one from the MIME type
                    if not ext and mimetype:
                        mime_to_ext = {v: k for k, v in SUPPORTED_DOCUMENT_TYPES.items()}
                        ext = mime_to_ext.get(mimetype, "")

                    # Any file type is accepted -- authorization to message the
                    # agent is the gate, not the file extension. Known types keep
                    # their precise MIME; unknown types fall back to the source
                    # mimetype or octet-stream so the agent reaches for terminal
                    # tools.
                    in_allowlist = ext in SUPPORTED_DOCUMENT_TYPES

                    # Check file size (Slack's bot upload limit is 20 MB)
                    file_size = f.get("size", 0)
                    MAX_DOC_BYTES = 20 * 1024 * 1024
                    if not file_size or file_size > MAX_DOC_BYTES:
                        logger.warning("[Slack] Document too large or unknown size: %s", file_size)
                        continue

                    # Download the document and cache it locally
                    raw_bytes = await self._download_slack_file_bytes(url, team_id=team_id)
                    cached_path = cache_document_from_bytes(raw_bytes, original_filename or f"document{ext or '.bin'}")
                    if in_allowlist:
                        doc_mime = SUPPORTED_DOCUMENT_TYPES[ext]
                    else:
                        doc_mime = mimetype or "application/octet-stream"
                    media_urls.append(cached_path)
                    media_types.append(doc_mime)
                    logger.debug("[Slack] Cached user document: %s (%s)", cached_path, doc_mime)

                    # Inline small text-ish files into the prompt so snippets such as
                    # JSON/YAML/configs are actually visible to the agent.
                    # Gate on a text-like extension or MIME -- never on a blind
                    # UTF-8 decode, since binary formats (PDF/zip/docx) can
                    # carry decodable ASCII headers. Binary files are surfaced
                    # as a cached path only (run.py emits a path-pointing note).
                    MAX_TEXT_INJECT_BYTES = 100 * 1024
                    _is_text = ext in TEXT_INJECT_EXTENSIONS or (mimetype or "").startswith("text/")
                    if _is_text and len(raw_bytes) <= MAX_TEXT_INJECT_BYTES:
                        try:
                            text_content = raw_bytes.decode("utf-8")
                            display_name = original_filename or f"document{ext or '.txt'}"
                            display_name = re.sub(r"[^\w.\- ]", "_", display_name)
                            injection = f"[Content of {display_name}]:\n{text_content}"
                            if text:
                                text = f"{injection}\n\n{text}"
                            else:
                                text = injection
                        except UnicodeDecodeError:
                            pass  # Undecodable as UTF-8: binary content, so leave it out

                except Exception as e:  # pragma: no cover - defensive logging
                    detail = self._describe_slack_download_failure(e, file_obj=f)
                    if detail:
                        attachment_notices.append(detail)
                        logger.warning("[Slack] %s", detail)
                    else:
                        logger.warning(
                            "[Slack] Failed to cache document from %s: %s",
                            url,
                            e,
                            exc_info=True,
                        )

        if attachment_notices:
            notice_block = "[Slack attachment notice]\n" + "\n".join(f"- {n}" for n in attachment_notices)
            text = f"{notice_block}\n\n{text}" if text else notice_block

        if msg_type != MessageType.COMMAND and media_types:
            if any(m.startswith("image/") for m in media_types):
                msg_type = MessageType.PHOTO
            elif any(m.startswith("video/") for m in media_types):
                msg_type = MessageType.VIDEO
            elif any(m.startswith("audio/") for m in media_types):
                msg_type = MessageType.VOICE
            else:
                msg_type = MessageType.DOCUMENT

        # Resolve the user's display name (cached after the first lookup)
        user_name = await self._resolve_user_name(user_id, chat_id=channel_id, team_id=team_id)

        # Slack lists app threads in its AI Agent Messages tab, so give the
        # first turn of a DM thread a title taken from the user's prompt.
        # Best-effort and switchable in config.yaml.
        if is_dm and thread_ts and msg_type != MessageType.COMMAND:
            await self._set_assistant_thread_title(
                channel_id,
                thread_ts,
                original_text or text,
                team_id=team_id,
            )

        # Assemble the source descriptor for the inbound message
        source = self.build_source(
            chat_id=channel_id,
            chat_name=channel_id,  # Will be resolved later if needed
            chat_type="dm" if is_dm else "group",
            user_id=user_id,
            user_name=user_name,
            thread_id=thread_ts,
            scope_id=str(team_id) if team_id else None,
            # Postings from Slack Workflow Builder or another app arrive as
            # subtype=bot_message with user=None.  Flag them so the gateway's
            # SLACK_ALLOW_BOTS bypass can authorize them; they carry no
            # user_id to match against the allow-list.
            is_bot=bool(event.get("bot_id")) or event.get("subtype") == "bot_message",
        )

        # Load the per-channel ephemeral prompt and auto-skill overrides
        from encre.pluginapi.gateway import (
            resolve_channel_prompt,
            resolve_channel_skills,
        )

        _channel_prompt = resolve_channel_prompt(
            self.config.extra,
            channel_id,
            None,
        )
        _auto_skill = resolve_channel_skills(
            self.config.extra,
            channel_id,
            None,
        )

        # Capture the parent message of a thread reply.
        # The shape matches the Telegram and Discord adapters so
        # encre.gateway.run can prefix the turn with `[Replying to: "..."]`
        # when the parent is not already in the session history.  The
        # thread-context cache is consulted first to avoid redundant
        # conversations.replies calls.
        reply_to_text = None
        if thread_ts and thread_ts != ts:
            try:
                reply_to_text = (
                    await self._fetch_thread_parent_text(
                        channel_id=channel_id,
                        thread_ts=thread_ts,
                        team_id=team_id,
                    )
                    or None
                )
            except Exception:  # pragma: no cover - defensive
                reply_to_text = None

        msg_event = MessageEvent(
            text=text,
            message_type=msg_type,
            source=source,
            raw_message=event,
            message_id=ts,
            media_urls=media_urls,
            media_types=media_types,
            reply_to_message_id=thread_ts if thread_ts != ts else None,
            channel_prompt=_channel_prompt,
            reply_to_text=reply_to_text,
            auto_skill=_auto_skill,
            metadata={
                "slack_team_id": team_id,
                "slack_channel_id": channel_id,
                "slack_thread_ts": thread_ts,
            },
        )

        # React only when the bot was addressed directly (a 1:1 DM or an
        # @mention).  Group DMs are shared surfaces, so reacting to every
        # message in one is visible noise for the whole group -- @mentioning
        # is required to earn a reaction there, exactly as in channels.
        _should_react = (is_one_to_one_dm or is_mentioned) and self._reactions_enabled()
        if _should_react:
            self._reacting_message_ids.add(ts)
            if len(self._reacting_message_ids) > self._REACTING_MESSAGE_IDS_MAX:
                excess = len(self._reacting_message_ids) - self._REACTING_MESSAGE_IDS_MAX // 2
                for old_ts in list(self._reacting_message_ids)[:excess]:
                    self._reacting_message_ids.discard(old_ts)

        # App context is per-turn, user-driven Slack UI state.  Attach it to the
        # inbound user message instead of SessionSource: folding it into the
        # cached system prompt would rebuild the agent every time the user
        # switches views and would let stale context bleed into later turns.
        # The agent only ever sees an inert label, never a fetched channel body.
        context_channel_id = agent_context.get("context_channel_id", "")
        if context_channel_id and context_channel_id != channel_id:
            msg_event.text = f"[Slack app context: user is viewing channel {context_channel_id}]\n\n{msg_event.text}"

        await self.handle_message(msg_event)

    # ----- Approval button support (Block Kit) -----

    def _register_event_handlers(self, app: Any) -> None:
        """Register every Slack Events API listener on ``app``.

        slack-bolt auto-acknowledges event listeners before invoking them; the
        listeners therefore hand the actual work to :meth:`_spawn_task` so
        in-flight handling is cancelled on disconnect and exceptions are logged.
        """

        # Register the message event handler
        @app.event("message")
        async def handle_message_event(event, say, body):
            """Route a Slack ``message`` event into the adapter's message pipeline.

            Declared as a closure so ``self`` is bound without slack-bolt
            ever having to know about the adapter instance.

            Args:
                event: The Slack event payload (``text``, ``user``,
                    ``channel``, ``ts``, ``thread_ts``, ``files``).
                say: slack-bolt's responder; unused -- replies always go
                    through :meth:`SlackAdapter.send`.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(self._handle_slack_message(event, body), name="slack-message")

        # Handle app_mention explicitly: in some Slack app configurations
        # channel mentions arrive only as app_mention events rather than as
        # the generic message event. Forwarding them into the normal
        # message pipeline keeps @mentions reliable.
        # NOTE: when Slack fires BOTH message and app_mention for one
        # @mention, the two share the same event ts -- the dedup guard in
        # _handle_slack_message (MessageDeduplicator) suppresses the second.
        @app.event("app_mention")
        async def handle_app_mention(event, say, body):
            """Route an ``app_mention`` event into the same message pipeline.

            Registered alongside ``handle_message_event`` because some Slack
            app configurations deliver channel @-mentions only as
            ``app_mention``. Both events can fire for one mention and share
            the same ``ts``, so the dedup guard in
            :meth:`_handle_slack_message` drops the duplicate.

            Args:
                event: The ``app_mention`` payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(self._handle_slack_message(event, body), name="slack-message")

        @app.event("app_home_opened")
        async def handle_app_home_opened(event, say, body):
            """Route an ``app_home_opened`` lifecycle event into the adapter.

            Slack fires this when a user opens the agent DM surface. It is
            a pure lifecycle signal: session priming and suggested prompts
            only, never an agent turn and never a welcome reply.

            Args:
                event: The ``app_home_opened`` payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(self._handle_app_home_opened(event, body), name="slack-app-home")

        @app.event("app_context_changed")
        async def handle_app_context_changed(event, say, body):
            """Route an ``app_context_changed`` event into the adapter.

            Refreshes the per-workspace/per-user Agent-view context cache so
            a later DM can report which channel the user is looking at. It
            never enters the agent loop and never writes to
            ``_channel_team``.

            Args:
                event: The ``app_context_changed`` payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(self._handle_app_context_changed(event, body), name="slack-app-context")

        # File lifecycle events fire around snippet uploads even though the
        # event we care about is the actual user message. Ack them so Slack
        # does not log noisy 404 "unhandled request" warnings.
        @app.event("file_shared")
        async def handle_file_shared(event, say, body):
            """Route a ``file_shared`` event into the file-share fallback path.

            ``file_shared`` carries only a file ID, so the handler fetches
            ``files.info`` itself and then synthesises a ``file_share``
            message event. The 0.75 s sleep inside that fallback gives the
            normal message event a chance to arrive first.

            Args:
                event: The ``file_shared`` payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(self._handle_slack_file_shared(event, body), name="slack-file-shared")

        @app.event("file_created")
        async def handle_file_created(event, say):
            """Ack a ``file_created`` event without processing it.

            File creation is already visible through the message event, so
            this listener exists only to keep slack-bolt from logging an
            unhandled-request warning in high-traffic channels.

            Args:
                event: The ``file_created`` payload; unused.
                say: slack-bolt's responder; unused.
            """
            pass

        @app.event("file_change")
        async def handle_file_change(event, say):
            """Ack a ``file_change`` event without processing it.

            Metadata edits to an already-delivered file carry no new user
            input, so the listener is a deliberate no-op that still acks,
            in order to suppress slack-bolt's unhandled-request warning.

            Args:
                event: The ``file_change`` payload; unused.
                say: slack-bolt's responder; unused.
            """
            pass

        # Reactions make nice lightweight acknowledgements in Slack, but
        # Encre does not route them into the agent loop. The events are
        # acked explicitly so busy channels do not fill
        # encre.gateway.error.log with Slack Bolt "Unhandled request" warnings.
        @app.event("reaction_added")
        async def handle_reaction_added(event, say):
            """Ack a ``reaction_added`` event without routing it.

            Reactions are cosmetic from the agent's point of view, so the
            listener exists only to keep slack-bolt from logging
            unhandled-request warnings in busy channels.

            Args:
                event: The ``reaction_added`` payload; unused.
                say: slack-bolt's responder; unused.
            """
            pass

        @app.event("reaction_removed")
        async def handle_reaction_removed(event, say):
            """Ack a ``reaction_removed`` event without routing it.

            Mirror of :func:`handle_reaction_added`; removals are equally
            irrelevant to the agent loop, and an explicit handler keeps the
            unhandled-request noise out of ``encre.gateway.error.log``.

            Args:
                event: The ``reaction_removed`` payload; unused.
                say: slack-bolt's responder; unused.
            """
            pass

        @app.event("assistant_thread_started")
        async def handle_assistant_thread_started(event, say, body):
            """Route an ``assistant_thread_started`` lifecycle event.

            Slack fires this when the agent starts a visible assistant DM
            thread. It carries the workspace-local user and thread identity
            that later message events may omit, so the handler caches that
            metadata and primes the session store without entering the loop.

            Args:
                event: The lifecycle payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(
                self._handle_assistant_thread_lifecycle_event(event, body),
                name="slack-assistant-lifecycle",
            )

        @app.event("assistant_thread_context_changed")
        async def handle_assistant_thread_context_changed(event, say, body):
            """Route an ``assistant_thread_context_changed`` lifecycle event.

            Shares :func:`_handle_assistant_thread_lifecycle_event` with
            :func:`handle_assistant_thread_started`, because both events
            refresh the same cached identity; the cache merge is idempotent,
            so seeing the signal more than once is safe.

            Args:
                event: The lifecycle payload.
                say: slack-bolt's responder; unused.
                body: The Events API envelope carrying ``team_id``.
            """
            self._spawn_task(
                self._handle_assistant_thread_lifecycle_event(event, body),
                name="slack-assistant-lifecycle",
            )
