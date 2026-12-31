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

"""Connection lifecycle, Pub/Sub supervisor, and loop-bridge mixin."""

import asyncio
import json
import os
import random
import time
from pathlib import Path as _Path
from typing import Any, List, Optional, Tuple

from google.api_core import exceptions as gax_exceptions
from google.cloud import pubsub_v1
from googleapiclient.discovery import build as build_service
from googleapiclient.errors import HttpError

from encre.pluginapi.system import get_data_dir, read_json, write_json

from .common import (
    _SUBSCRIPTION_PATH_RE,
    _redact_sensitive,
    resolve_transport_settings,
    logger,
)


class _GoogleChatConnectionMixin:
    """Config validation, connect/disconnect, Pub/Sub supervisor, and bot identity."""

    # Backoff bounds for the Pub/Sub supervisor reconnect loop.
    _MAX_RECONNECT_ATTEMPTS = 10
    _RECONNECT_BASE_DELAY = 2.0
    _RECONNECT_MAX_DELAY = 120.0
    # A stream that stayed alive this long is considered healthy, so the
    # next failure restarts the backoff counter from attempt 1.
    _RECONNECT_STABLE_SECONDS = 60.0

    def _validate_config(self) -> Tuple[str, Optional[str]]:
        """Validate the config and return ``(project_id, subscription_path)``.

        Exactly one inbound transport must be configured. A Pub/Sub
        subscription yields ``(project, projects/.../subscriptions/...)``; an
        HTTP callback URL yields ``(project, None)`` and Pub/Sub is unused.
        """
        project_id, subscription, http_events_url = resolve_transport_settings(self.config.extra)

        if subscription:
            match = _SUBSCRIPTION_PATH_RE.match(subscription)
            if not match:
                raise ValueError("GOOGLE_CHAT_SUBSCRIPTION_NAME must match 'projects/<project>/subscriptions/<sub>'.")
            subscription_project = match.group("project")
            if project_id and subscription_project != project_id:
                raise ValueError(
                    "project_id in GOOGLE_CHAT_PROJECT_ID does not match the project embedded in GOOGLE_CHAT_SUBSCRIPTION_NAME."
                )
            return project_id or subscription_project, subscription

        if http_events_url:
            return project_id, None

        if not project_id:
            raise ValueError("GOOGLE_CHAT_PROJECT_ID is not set.")
        raise ValueError("GOOGLE_CHAT_SUBSCRIPTION_NAME is not set. Set GOOGLE_CHAT_HTTP_EVENTS_URL for HTTP callback mode.")

    # ------------------------------------------------------------------
    # Loop bridge helpers (thread -> asyncio loop)
    # ------------------------------------------------------------------
    @staticmethod
    def _log_background_failure(future: Any) -> None:
        """Done-callback that surfaces a background inbound task's exception."""
        try:
            future.result()
        except Exception:
            logger.exception("Background inbound processing failed")

    @staticmethod
    def _loop_accepts_callbacks(loop: Optional[asyncio.AbstractEventLoop]) -> bool:
        """Whether *loop* can still accept callbacks scheduled from another thread."""
        return loop is not None and not bool(getattr(loop, "is_closed", lambda: False)())

    def _submit_on_loop(self, coro: Any) -> bool:
        """Schedule a coroutine on the adapter loop from a Pub/Sub callback thread.

        Returns ``True`` when the coroutine was scheduled. On a closed or
        unavailable loop the coroutine is closed and ``False`` is returned
        so the caller can nack the Pub/Sub message instead of silently
        dropping it.
        """
        loop = self._loop
        if not self._loop_accepts_callbacks(loop):
            logger.warning("Loop not accepting callbacks; nacking event")
            coro.close()
            return False
        try:
            future = asyncio.run_coroutine_threadsafe(coro, loop)
        except RuntimeError:
            logger.warning("Loop closed between check and submit; nacking event")
            coro.close()
            return False
        future.add_done_callback(self._log_background_failure)
        return True

    # ------------------------------------------------------------------
    # Bot identity resolution
    # ------------------------------------------------------------------
    def _bot_id_cache_path(self) -> _Path:
        """Return the path where the resolved bot ``users/{id}`` is cached."""
        override = os.getenv("ENCRE_HOME")
        if override:
            return _Path(override) / "gateway" / "connectors" / "google_chat" / "google_chat_bot_id.json"
        try:
            return get_data_dir("gateway", "connectors", "google_chat", ensure=False) / "google_chat_bot_id.json"
        except Exception:
            return _Path.home() / ".dunimd" / "encre" / "gateway" / "connectors" / "google_chat" / "google_chat_bot_id.json"

    def _load_cached_bot_id(self) -> Optional[str]:
        """Read the persisted bot ``users/{id}`` resource name, or ``None``."""
        path = self._bot_id_cache_path()
        if not path.exists():
            return None
        try:
            data = read_json(path, default=None)
            if not isinstance(data, dict):
                return None
            return data.get("bot_user_id") or None
        except (OSError, json.JSONDecodeError):
            return None

    def _save_cached_bot_id(self, bot_user_id: str) -> None:
        """Persist a freshly resolved bot ``users/{id}`` for the next restart."""
        try:
            write_json(self._bot_id_cache_path(), {"bot_user_id": bot_user_id})
        except OSError:
            logger.debug("Could not persist bot_user_id cache", exc_info=True)

    async def _resolve_bot_user_id(self) -> Optional[str]:
        """Resolve ``users/{id}`` via Chat API ``members.list`` on a known space."""
        candidate_spaces: List[str] = []
        if self.config.home_channel and self.config.home_channel.chat_id:
            candidate_spaces.append(self.config.home_channel.chat_id)
        # Optional comma-separated list of extra spaces to probe.
        extra_spaces = os.getenv("GOOGLE_CHAT_BOOTSTRAP_SPACES", "").strip()
        if extra_spaces:
            candidate_spaces.extend(s.strip() for s in extra_spaces.split(",") if s.strip())
        for space in candidate_spaces:
            page_token: Optional[str] = None
            while True:
                try:
                    members = await asyncio.to_thread(
                        lambda s=space, t=page_token: self._chat_api.spaces()
                        .members()
                        .list(parent=s, pageSize=1000, pageToken=t)
                        .execute(http=self._new_authed_http())
                    )
                except HttpError as exc:
                    logger.debug(
                        "members.list failed on %s: %s",
                        space,
                        _redact_sensitive(str(exc)),
                    )
                    break
                for member in members.get("memberships", []):
                    if member.get("member", {}).get("type") == "BOT":
                        name = member.get("member", {}).get("name")
                        if name:
                            return name
                page_token = members.get("nextPageToken") or None
                if not page_token:
                    break
        return None

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------
    async def _close_subscriber(self) -> None:
        """Close and clear the Pub/Sub subscriber client if present."""
        subscriber = self._subscriber
        self._subscriber = None
        if subscriber is not None:
            try:
                await asyncio.to_thread(subscriber.close)
            except Exception:
                logger.debug("subscriber.close failed", exc_info=True)

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Validate config, authenticate, start Pub/Sub pull, resolve bot id."""
        # Tear down any previous supervisor/stream cleanly before reconnecting
        # on the same adapter instance.
        self._shutting_down = True
        old_future = self._streaming_pull_future
        self._streaming_pull_future = None
        if old_future is not None:
            try:
                old_future.cancel()
            except Exception:
                pass
        if self._supervisor_task is not None and not self._supervisor_task.done():
            self._supervisor_task.cancel()
            try:
                await self._supervisor_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        self._supervisor_task = None
        await self._close_subscriber()
        self._shutting_down = False

        self._loop = asyncio.get_running_loop()
        try:
            project_id, subscription_path = self._validate_config()
            credentials = self._load_sa_credentials()
        except (ValueError, FileNotFoundError) as exc:
            msg = _redact_sensitive(str(exc))
            logger.error("Config validation failed: %s", msg)
            self._set_fatal_error(code="config_invalid", message=msg, retryable=False)
            return False

        self._project_id = project_id
        self._subscription_path = subscription_path
        self._credentials = credentials

        # Build the Chat REST client. The discovery client is synchronous, so
        # every later call is wrapped in asyncio.to_thread.
        try:
            self._chat_api = await asyncio.to_thread(
                lambda: build_service(
                    "chat",
                    "v1",
                    credentials=credentials,
                    cache_discovery=False,
                )
            )
        except Exception as exc:
            msg = _redact_sensitive(str(exc))
            logger.error("Failed to build Chat API client: %s", msg)
            self._set_fatal_error(code="chat_api_init", message=msg, retryable=False)
            return False

        # Attempt to load the single-user OAuth credentials at startup.
        # Failure here is NON-fatal: text messaging continues to work; only
        # attachments degrade to a setup-instructions text notice.
        try:
            from .oauth import (
                build_user_chat_service as _build_user_chat,
                list_authorized_emails as _list_emails,
                load_user_credentials as _load_user_creds,
            )

            user_creds = await asyncio.to_thread(_load_user_creds)
            if user_creds is not None:
                self._user_credentials = user_creds
                self._user_chat_api = await asyncio.to_thread(lambda: _build_user_chat(user_creds))
                logger.info("Legacy user OAuth loaded; fallback attachment delivery enabled")
            authorized = await asyncio.to_thread(_list_emails)
            if authorized:
                logger.info(
                    "%d per-user OAuth tokens on disk: %s",
                    len(authorized),
                    ", ".join(authorized),
                )
            elif user_creds is None:
                logger.info(
                    "No user OAuth tokens configured; file "
                    "attachments will degrade to text-only fallback. "
                    "Each user runs /setup-files once in their own DM "
                    "to enable native attachments."
                )
        except Exception as exc:
            logger.warning(
                "User OAuth load failed (attachments will degrade to text-only fallback): %s",
                _redact_sensitive(str(exc)),
            )
            self._user_credentials = None
            self._user_chat_api = None

        # Load the persistent thread-count store so the side-thread
        # heuristic in _build_message_event still works after a restart.
        try:
            await asyncio.to_thread(self._thread_count_store.load)
        except Exception:
            logger.warning(
                "thread-count store load failed (treating all threads as fresh)",
                exc_info=True,
            )

        if subscription_path is not None:
            # Confirm the subscription exists and that the SA can read it.
            self._subscriber = pubsub_v1.SubscriberClient(credentials=credentials)
            try:
                await asyncio.to_thread(lambda: self._subscriber.get_subscription(request={"subscription": subscription_path}))
            except gax_exceptions.NotFound:
                await self._close_subscriber()
                self._set_fatal_error(
                    code="subscription_not_found",
                    message="Pub/Sub subscription not found at configured path",
                    retryable=False,
                )
                return False
            except gax_exceptions.PermissionDenied:
                await self._close_subscriber()
                self._set_fatal_error(
                    code="subscription_permission",
                    message=("Service Account lacks roles/pubsub.subscriber on the subscription"),
                    retryable=False,
                )
                return False
            except Exception as exc:
                await self._close_subscriber()
                msg = _redact_sensitive(str(exc))
                logger.error("subscription.get failed: %s", msg)
                self._set_fatal_error(code="subscription_check", message=msg, retryable=True)
                return False

        # Resolve bot user_id eagerly: check the on-disk cache first, then
        # fall back to a members.list scan.
        self._bot_user_id = self._load_cached_bot_id()
        if not self._bot_user_id:
            self._bot_user_id = await self._resolve_bot_user_id()
            if self._bot_user_id:
                self._save_cached_bot_id(self._bot_user_id)
            else:
                logger.info("bot_user_id not yet resolved; will resolve on first addedToSpace or member lookup")

        if subscription_path is not None:
            # Run the Pub/Sub pull under a supervisor task that applies
            # exponential backoff + jitter on transient errors and gives up
            # after _MAX_RECONNECT_ATTEMPTS retries.
            self._supervisor_task = self._spawn_task(self._run_supervisor(), name="google-chat-pubsub-supervisor")
            inbound = "pubsub"
        else:
            self._supervisor_task = None
            inbound = "http"

        self._mark_connected()
        logger.info(
            "Connected; project=%s, inbound=%s, subscription=%s, bot_user_id=%s, flow_control(msgs=%s, bytes=%s)",
            project_id or "<unset>",
            inbound,
            "<redacted>" if subscription_path else "<none>",
            self._bot_user_id or "<unresolved>",
            self._max_messages,
            self._max_bytes,
        )
        return True

    async def disconnect(self) -> None:
        """Tear down cleanly: stop accepting events, drain in-flight work, close clients."""
        self._shutting_down = True
        future = self._streaming_pull_future
        self._streaming_pull_future = None
        if future is not None:
            try:
                future.cancel()
            except Exception:
                logger.debug("streaming pull future cancel failed", exc_info=True)
            try:
                await asyncio.to_thread(future.result, 10.0)
            except Exception:
                pass
        await self._cancel_background_tasks()
        self._supervisor_task = None
        await self._close_subscriber()
        self._loop = None
        self._mark_disconnected()
        logger.info("Disconnected")

    # ------------------------------------------------------------------
    # Pub/Sub supervisor (reconnect loop)
    # ------------------------------------------------------------------
    async def _run_supervisor(self) -> None:
        """Keep the streaming pull alive, reconnecting with exponential backoff."""
        attempt = 0
        while not self._shutting_down:
            flow = pubsub_v1.types.FlowControl(
                max_messages=self._max_messages,
                max_bytes=self._max_bytes,
            )
            future = None
            started_at = time.monotonic()
            try:
                future = self._subscriber.subscribe(
                    self._subscription_path,
                    callback=self._on_pubsub_message,
                    flow_control=flow,
                )
                self._streaming_pull_future = future
                if attempt > 0:
                    logger.info("Pub/Sub stream reconnected after %d failed attempts", attempt)
                started_at = time.monotonic()
                # Awaits without blocking a worker thread; resolves when the
                # stream dies or future.cancel() is called.
                await asyncio.wrap_future(future)
                if self._shutting_down:
                    return
                raise RuntimeError("Pub/Sub stream ended unexpectedly")
            except asyncio.CancelledError:
                if future is not None:
                    future.cancel()
                return
            except gax_exceptions.Unauthenticated:
                self._set_fatal_error(
                    code="pubsub_auth",
                    message="Pub/Sub authentication failed (SA key invalid/revoked)",
                    retryable=False,
                )
                return
            except gax_exceptions.PermissionDenied:
                self._set_fatal_error(
                    code="pubsub_permission",
                    message="SA lacks pubsub.subscriber on the subscription",
                    retryable=False,
                )
                return
            except Exception as exc:
                if self._shutting_down:
                    return
                if future is not None:
                    try:
                        future.cancel()
                    except Exception:
                        pass
                self._streaming_pull_future = None
                if time.monotonic() - started_at >= self._RECONNECT_STABLE_SECONDS:
                    attempt = 0
                attempt += 1
                msg = _redact_sensitive(str(exc))
                logger.warning(
                    "Pub/Sub stream died (attempt %d/%d): %s",
                    attempt,
                    self._MAX_RECONNECT_ATTEMPTS,
                    msg,
                )
                if attempt >= self._MAX_RECONNECT_ATTEMPTS:
                    self._set_fatal_error(
                        code="pubsub_reconnect_exhausted",
                        message=f"Pub/Sub reconnect failed {attempt} times; giving up",
                        retryable=False,
                    )
                    return
                delay = min(
                    self._RECONNECT_MAX_DELAY,
                    self._RECONNECT_BASE_DELAY * (2 ** (attempt - 1)),
                )
                # Full jitter: pick uniformly in [0, delay].
                sleep_for = random.uniform(0, delay)
                try:
                    await asyncio.sleep(sleep_for)
                except asyncio.CancelledError:
                    return
