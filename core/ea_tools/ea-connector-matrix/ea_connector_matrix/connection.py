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
Matrix homeserver connection lifecycle and /sync loop.

"""

import asyncio
import inspect
import os
import time
from pathlib import Path
from typing import Any, Dict

from mautrix.api import HTTPAPI, Method, Path as MxPath
from mautrix.client import Client, InternalEventType as IntEvt
from mautrix.client.dispatcher import MembershipEventDispatcher
from mautrix.client.state_store import MemoryStateStore, MemorySyncStore
from mautrix.errors import MForbidden, MatrixInvalidToken
from mautrix.types import (
    EventType,
    SyncToken,
    UserID,
)

from encre.pluginapi.fs import (
    makedirs,
    read_text,
    remove,
    write_text,
)

from encre_agent.gateway.platforms.connector_common import exponential_backoff

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import (
    _CRYPTO_DB_PATH,
    _STORE_DIR,
    _create_matrix_session,
    _redact_matrix_value,
)

_SYNC_TOKEN_PATH = _STORE_DIR / "sync_token.txt"


class _MatrixSyncStore(MemorySyncStore):
    """Memory sync store that mirrors the ``next_batch`` token to disk."""

    def __init__(self, path: Path) -> None:
        super().__init__()

        self._path = path

    async def get_next_batch(self) -> SyncToken | None:
        token = await super().get_next_batch()

        if token:
            return token

        try:
            stored = read_text(self._path).strip()

        except OSError:
            return None

        if stored:
            self._next_batch = stored

            return stored

        return None

    async def put_next_batch(self, next_batch: SyncToken | None) -> None:
        await super().put_next_batch(next_batch)

        if not next_batch:
            try:
                remove(self._path)

            except OSError:
                pass

            return

        try:
            write_text(self._path, str(next_batch))

        except OSError as exc:
            logger.debug("Matrix: could not persist sync token: %s", exc)


class _MatrixConnectionMixin:
    """Homeserver connect/disconnect, sync loop, reconnect and diagnostics."""

    async def _login_with_password(self, client: Any) -> None:
        """Authenticate with ``m.login.password`` and capture refresh metadata.

        The login request opts into refresh tokens (``refreshToken: true``) as
        defined by the Matrix Client-Server API so rotating short-lived access
        tokens can happen without storing the password-derived session again.
        """

        body: Dict[str, Any] = {
            "type": "m.login.password",
            "identifier": {"type": "m.id.user", "user": self._user_id},
            "password": self._password,
            "initial_device_display_name": "Encre Agent",
            "refreshToken": True,
        }

        device_id = self._device_id or client.device_id

        if device_id:
            body["device_id"] = device_id

        previous_token = client.api.token

        client.api.token = ""

        try:
            resp = await client.api.request(Method.POST, MxPath.v3.login, body, sensitive=True)

        finally:
            client.api.token = previous_token

        token = str((resp or {}).get("access_token") or "")

        if not token:
            raise ValueError("Matrix login response did not include an access_token")

        client.api.token = token

        self._access_token = token

        resolved_user = str((resp or {}).get("user_id") or self._user_id)

        if resolved_user:
            self._user_id = resolved_user

            client.mxid = UserID(resolved_user)

        resolved_device = str((resp or {}).get("device_id") or "")

        if resolved_device:
            client.device_id = resolved_device

            if not self._device_id:
                self._device_id = resolved_device

        elif self._device_id:
            client.device_id = self._device_id

        refresh_token = (resp or {}).get("refresh_token")

        if refresh_token:
            self._refresh_token = str(refresh_token)

        expires_in_ms = (resp or {}).get("expires_in_ms")

        if isinstance(expires_in_ms, (int, float)) and expires_in_ms > 0:
            self._access_token_expires_at = time.monotonic() + float(expires_in_ms) / 1000.0

        else:
            self._access_token_expires_at = 0.0

    async def _refresh_access_token(self, client: Any) -> bool:
        """Exchange the stored refresh token for a fresh access token.

        Implements ``POST /_matrix/client/v3/refresh``. A new refresh token is
        persisted in memory when the server rotates it; a rejected refresh token
        is dropped so it is not retried forever.
        """

        if not self._refresh_token:
            return False

        previous_token = client.api.token

        client.api.token = ""

        try:
            resp = await client.api.request(
                Method.POST,
                MxPath.v3.refresh,
                {"refresh_token": self._refresh_token},
                sensitive=True,
            )

        except Exception as exc:
            errcode = getattr(exc, "errcode", "") or ""

            if errcode in {"M_UNKNOWN_TOKEN", "M_MISSING_TOKEN", "invalid_grant"} or "invalid_grant" in str(exc):
                self._refresh_token = ""

            client.api.token = previous_token

            logger.warning("Matrix: access token refresh failed: %s", exc)

            return False

        token = str((resp or {}).get("access_token") or "")

        if not token:
            client.api.token = previous_token

            logger.warning("Matrix: refresh response did not include an access_token")

            return False

        self._access_token = token

        client.api.token = token

        new_refresh = (resp or {}).get("refresh_token")

        if new_refresh:
            self._refresh_token = str(new_refresh)

        expires_in_ms = (resp or {}).get("expires_in_ms")

        if isinstance(expires_in_ms, (int, float)) and expires_in_ms > 0:
            self._access_token_expires_at = time.monotonic() + float(expires_in_ms) / 1000.0

        else:
            self._access_token_expires_at = 0.0

        logger.info("Matrix: refreshed access token")

        return True

    async def _ensure_fresh_token(self, client: Any) -> None:
        """Refresh shortly before the known access-token expiry time."""

        if not self._refresh_token or not self._access_token_expires_at:
            return

        if time.monotonic() >= self._access_token_expires_at - 30.0:
            await self._refresh_access_token(client)

    @staticmethod
    def _is_auth_error(exc: Exception) -> bool:
        """Return True for error responses that mean the access token was rejected."""

        if isinstance(exc, (MatrixInvalidToken, MForbidden)):
            return True

        errcode = getattr(exc, "errcode", "") or ""

        if errcode in {"M_UNKNOWN_TOKEN", "M_MISSING_TOKEN", "M_FORBIDDEN", "M_UNAUTHORIZED"}:
            return True

        return getattr(exc, "http_status", 0) in {401, 403}

    async def _recover_auth(self, client: Any, exc: Exception) -> bool:
        """Try refresh-token or password re-login after an auth failure.

        Returns:
            True when a new access token was installed and sync may continue.
        """

        logger.warning("Matrix: access token rejected: %s", exc)

        if await self._refresh_access_token(client):
            return True

        if self._password and self._user_id:
            try:
                await self._login_with_password(client)

            except Exception as login_exc:
                logger.error("Matrix: re-login after M_UNKNOWN_TOKEN failed: %s", login_exc)

            else:
                logger.info("Matrix: re-login after M_UNKNOWN_TOKEN succeeded for %s", self._user_id)

                return True

        self._set_fatal_error(
            "M_UNKNOWN_TOKEN",
            "Matrix access token is invalid or was revoked. "
            "Update MATRIX_ACCESS_TOKEN, MATRIX_REFRESH_TOKEN, or MATRIX_USER_ID + MATRIX_PASSWORD.",
            retryable=bool(self._refresh_token or (self._password and self._user_id)),
        )

        return False

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Authenticate, set up E2EE when configured, and start the sync loop."""

        self._device_id_unverified = False

        if self._client is not None:
            try:
                await self.disconnect()

            except Exception as exc:
                logger.warning("Matrix: error disconnecting before reconnect: %s", exc)

        if not self._homeserver:
            logger.error("Matrix: homeserver URL not configured")

            return False

        # Create the store directory so E2EE keys have somewhere to persist.

        makedirs(_STORE_DIR)

        # Start a fresh connection with no stale room membership from the
        # previous session; the initial sync or room query repopulates it.

        self._joined_rooms.clear()

        # Build the HTTP API layer on a session that carries the proxy for all requests.

        client_session = _create_matrix_session(self._proxy_url)

        api = HTTPAPI(
            base_url=self._homeserver,
            token=self._access_token or "",
            client_session=client_session,
        )

        # Build the client on in-memory state plus a file-backed sync store so a
        # restart resumes from the persisted next_batch token; authentication
        # happens a few lines below.

        state_store = MemoryStateStore()

        sync_store = _MatrixSyncStore(_SYNC_TOKEN_PATH)

        client = Client(
            mxid=UserID(self._user_id) if self._user_id else UserID(""),
            device_id=self._device_id or None,
            api=api,
            state_store=state_store,
            sync_store=sync_store,
        )

        self._client = client

        # When only a refresh token is configured, exchange it for an access
        # token before identity resolution.

        if not self._access_token and self._refresh_token:
            await self._refresh_access_token(client)

        # Authenticate with an access token, falling back to password login.

        if self._access_token:
            api.token = self._access_token

            # Resolve the account and device identity from the token.

            try:
                resp = await client.whoami()

            except Exception as exc:
                logger.warning("Matrix: whoami failed for access token: %s", exc)

                resp = None

                if self._refresh_token and await self._refresh_access_token(client):
                    try:
                        resp = await client.whoami()

                    except Exception as retry_exc:
                        logger.warning("Matrix: whoami failed after token refresh: %s", retry_exc)

                if resp is None:
                    if self._password and self._user_id:
                        try:
                            await self._login_with_password(client)

                            logger.info("Matrix: password login fallback succeeded for %s", self._user_id)

                        except Exception as login_exc:
                            logger.error(
                                "Matrix: whoami failed —check MATRIX_ACCESS_TOKEN and MATRIX_HOMESERVER: %s; "
                                "password login fallback failed: %s",
                                exc,
                                login_exc,
                            )

                            await api.session.close()

                            self._client = None

                            return False

                    else:
                        logger.error(
                            "Matrix: whoami failed —check MATRIX_ACCESS_TOKEN and MATRIX_HOMESERVER: %s",
                            exc,
                            exc_info=True,
                        )

                        await api.session.close()

                        self._client = None

                        return False

            if resp is not None:
                resolved_user_id = getattr(resp, "user_id", "") or self._user_id

                resolved_device_id = getattr(resp, "device_id", "")

                if resolved_user_id:
                    self._user_id = str(resolved_user_id)

                    client.mxid = UserID(self._user_id)

                # A user-configured device id wins so the E2EE identity stays stable.

                effective_device_id = self._device_id or resolved_device_id

                if effective_device_id:
                    client.device_id = effective_device_id

                if not client.device_id:
                    try:
                        dev_resp = await client.query_keys({client.mxid: []})

                        all_devices = (getattr(dev_resp, "device_keys", {}) or {}).get(str(client.mxid)) or {}

                        if len(all_devices) == 1:
                            client.device_id = next(iter(all_devices))

                        elif len(all_devices) == 0:
                            logger.warning(
                                "Matrix: no devices found for %s —key verification will be skipped",
                                client.mxid,
                            )

                    except Exception as query_exc:
                        logger.warning("Matrix: device list query failed: %s", query_exc)

                if not client.device_id:
                    logger.warning(
                        "Matrix: device_id could not be resolved for %s. "
                        "Set MATRIX_DEVICE_ID for full key verification. "
                        "E2EE will proceed without server-side device "
                        "key confirmation.",
                        client.mxid,
                    )

                    self._device_id_unverified = True

                logger.info(
                    "Matrix: using access token for %s%s",
                    self._user_id or "(unknown user)",
                    f" (device {effective_device_id})" if effective_device_id else "",
                )

            else:
                logger.info("Matrix: using password login for %s", self._user_id or "(unknown user)")

        elif self._password and self._user_id:
            try:
                await self._login_with_password(client)

                logger.info("Matrix: logged in as %s", self._user_id)

            except Exception as exc:
                logger.error("Matrix: login failed —%s", exc)

                await api.session.close()

                self._client = None

                return False

        else:
            logger.error("Matrix: need MATRIX_ACCESS_TOKEN or MATRIX_USER_ID + MATRIX_PASSWORD")

            await api.session.close()

            self._client = None

            return False

        # Bring up E2EE when configured; failures degrade by E2EE mode.

        if not await self._setup_e2ee(client, api):
            self._client = None

            return False

        # Register event handlers.

        # This dispatcher is what turns membership changes into the
        # InternalEventType.INVITE events the handler below listens for.

        client.add_dispatcher(MembershipEventDispatcher)

        client.add_event_handler(
            EventType.ROOM_MESSAGE,
            self._on_room_message,
            wait_sync=True,
        )

        client.add_event_handler(
            EventType.REACTION,
            self._on_reaction,
            wait_sync=True,
        )

        client.add_event_handler(
            IntEvt.INVITE,
            self._on_invite,
            wait_sync=True,
        )

        # Initial sync to catch up, then start background sync.

        self._startup_ts = time.time()

        # Reset clock-skew detector for each connect cycle so a reconnect

        # after the user fixes NTP doesn't inherit stale counters.

        self._late_grace_drops = 0

        self._late_grace_skew = 0.0

        self._clock_skew_warned = False

        self._closing = False

        stored_token = await sync_store.get_next_batch()

        resumed = bool(stored_token)

        try:
            if resumed:
                try:
                    sync_data = await client.sync(since=stored_token, timeout=10000, full_state=True)

                except Exception as resume_exc:
                    logger.warning(
                        "Matrix: resuming from persisted sync token failed (%s) —falling back to a full initial sync",
                        resume_exc,
                    )

                    await sync_store.put_next_batch(None)

                    resumed = False

                    sync_data = await client.sync(timeout=10000, full_state=True)

            else:
                sync_data = await client.sync(timeout=10000, full_state=True)

            if isinstance(sync_data, dict):
                self._last_sync_ts = time.time()

                rooms_join = sync_data.get("rooms", {}).get("join", {})

                # A resumed sync only lists rooms that changed since the stored
                # token, so fetch the complete joined-room list instead of
                # replacing the set with that partial view.

                if resumed:
                    try:
                        joined = await client.get_joined_rooms()

                        self._joined_rooms.clear()

                        self._joined_rooms.update(joined or [])

                    except Exception as exc:
                        logger.debug("Matrix: joined room query failed: %s", exc)

                        self._joined_rooms.update(rooms_join.keys())

                else:
                    self._joined_rooms.clear()

                    self._joined_rooms.update(rooms_join.keys())

                    self._joined_rooms.difference_update(sync_data.get("rooms", {}).get("leave", {}).keys())

                self._room_identities.clear()

                self._room_identity_cached_at.clear()

                # Refresh the next_batch token so incremental syncs continue

                # from where the initial sync left off.

                nb = sync_data.get("next_batch")

                if nb:
                    await client.sync_store.put_next_batch(nb)

                logger.info(
                    "Matrix: initial sync complete (%s), joined %d rooms",
                    "resumed" if resumed else "full",
                    len(self._joined_rooms),
                )

                # Build the DM room cache from m.direct account data.

                await self._refresh_dm_cache()

                # Dispatch events from the initial sync so the OlmMachine

                # receives to-device key shares queued while we were offline.

                try:
                    await self._dispatch_sync(sync_data)

                except Exception as exc:
                    logger.warning("Matrix: initial sync event dispatch error: %s", exc)

                self._schedule_pending_invite_joins(sync_data)

            else:
                logger.warning(
                    "Matrix: initial sync returned unexpected type %s",
                    type(sync_data).__name__,
                )

        except Exception as exc:
            logger.warning("Matrix: initial sync error: %s", exc)

        # Share keys after initial sync if E2EE is enabled.

        if self._encryption and getattr(client, "crypto", None):
            try:
                await client.crypto.share_keys()

            except Exception as exc:
                logger.warning("Matrix: initial key share failed: %s", exc)

        # Start the sync loop.

        self._sync_task = self._spawn_task(self._sync_loop(), name="matrix-sync")

        self._mark_connected()

        return True

    async def disconnect(self) -> None:
        """Stop syncing, cancel background work, and tear down the client.

        Every background task created by the adapter is tracked through
        :meth:`_spawn_task` and cancelled here in one place, together with the
        text-batch flush tasks owned by ``BasePlatformConnector``. The SQLite
        crypto store and HTTP session are closed afterwards, then the adapter is
        marked disconnected. Each step tolerates its own failures so a partial
        failure cannot leave resources open.
        """

        self._closing = True

        await self._cancel_background_tasks()

        self._sync_task = None

        self._invite_join_tasks.clear()

        pending_batches = list(self._pending_text_batch_tasks.values())

        for task in pending_batches:
            if not task.done():
                task.cancel()

        if pending_batches:
            await asyncio.gather(*pending_batches, return_exceptions=True)

        self._pending_text_batch_tasks.clear()

        self._pending_text_batches.clear()

        # Close the database that backs the E2EE crypto store.

        await self._close_crypto_db()

        if self._client:
            try:
                await self._client.api.session.close()

            except Exception:
                pass

            self._client = None

        self._mark_disconnected()

        logger.info("Matrix: disconnected")

    async def _sync_loop(self) -> None:
        """Continuously poll the homeserver and dispatch each sync response.

        Resumes from the persisted ``next_batch`` token. A hard 45-second
        timeout wraps the 30-second long poll so a hung TCP connection cannot
        stall the loop. Authentication failures (``M_UNKNOWN_TOKEN`` and HTTP
        401/403) attempt a refresh-token or password re-login once, then record a
        fatal error instead of retrying forever. Transient failures back off
        exponentially and reset after a successful sync.
        """

        client = self._client

        if client is None:
            return

        # Resume from the token persisted by the initial sync.

        next_batch = await client.sync_store.get_next_batch()

        attempt = 0

        while not self._closing:
            try:
                await self._ensure_fresh_token(client)

                # asyncio.wait_for guards against TCP-level hangs that the
                # Matrix long-poll timeout cannot catch. The long poll is 30s,
                # so 45s leaves 15s of slack for the network to drain.

                sync_data = await asyncio.wait_for(
                    client.sync(
                        since=next_batch,
                        timeout=30000,
                    ),
                    timeout=45.0,
                )

                if isinstance(sync_data, dict):
                    attempt = 0

                    self._last_sync_ts = time.time()

                    # Record which rooms the bot is in, and drop the room
                    # identity cache since membership changed.

                    rooms = sync_data.get("rooms", {}) or {}

                    rooms_join = rooms.get("join", {}) or {}

                    rooms_leave = rooms.get("leave", {}) or {}

                    if rooms_join or rooms_leave:
                        self._joined_rooms.update(rooms_join.keys())

                        self._joined_rooms.difference_update(rooms_leave.keys())

                        self._room_identities.clear()

                        self._room_identity_cached_at.clear()

                    # Advance the sync token so the next request is incremental
                    # rather than another full initial sync.

                    nb = sync_data.get("next_batch")

                    if nb:
                        next_batch = nb

                        await client.sync_store.put_next_batch(nb)

                    # Dispatch this response to the registered handlers so
                    # _on_room_message / _on_reaction / _on_invite fire.

                    try:
                        await self._dispatch_sync(sync_data)

                    except Exception as exc:
                        logger.warning("Matrix: sync event dispatch error: %s", exc)

                    self._schedule_pending_invite_joins(sync_data)

                    # Yield once so the invite joins scheduled above can start
                    # before the next poll, without waiting on a slow join.

                    await asyncio.sleep(0)

            except asyncio.CancelledError:
                return

            except Exception as exc:
                if self._closing:
                    return

                # mautrix raises MUnknowntoken / MForbidden instead of returning
                # error text, so classify the exception type and errcode.

                if self._is_auth_error(exc):
                    if await self._recover_auth(client, exc):
                        attempt = 0

                        await asyncio.sleep(0)

                        continue

                    return

                delay = min(float(exponential_backoff(attempt, base=5, cap=300)), 300.0)

                attempt += 1

                logger.warning("Matrix: sync error: %s —retrying in %.0fs", exc, delay)

                await asyncio.sleep(delay)

    async def _dispatch_sync(self, sync_data: Dict[str, Any]) -> None:
        """Feed a sync response through the mautrix event machinery.

        ``client.handle_sync`` returns either a list of awaitables or an
        awaitable that yields one; each is awaited so the registered handlers
        actually run.

        Args:
            sync_data: Raw sync response from the homeserver.
        """

        client = self._client

        if not client or not hasattr(client, "handle_sync"):
            return

        tasks = client.handle_sync(sync_data)

        if inspect.isawaitable(tasks):
            tasks = await tasks

        if tasks:
            # return_exceptions=True keeps one failing handler from aborting the
            # whole gather and silently dropping the sibling events in the same
            # response; a bare gather re-raises the first exception and leaves the
            # rest of the batch unprocessed. Each failure is logged instead of
            # swallowed.

            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, Exception):
                    logger.warning(
                        "Matrix: event handler failed during sync dispatch: %s",
                        result,
                    )

    def _is_duplicate_event(self, event_id) -> bool:
        """Return True when this event id was already handled; track it otherwise.

        A bounded deque keeps memory flat while the set gives O(1) membership
        tests; when the deque is full the oldest id is evicted from both.

        Args:
            event_id: Event id to test and record.

        Returns:
            True when it was seen before, False the first time it is recorded.
        """

        if not event_id:
            return False

        if event_id in self._processed_events_set:
            return True

        if len(self._processed_events) == self._processed_events.maxlen:
            evicted = self._processed_events[0]

            self._processed_events_set.discard(evicted)

        self._processed_events.append(event_id)

        self._processed_events_set.add(event_id)

        return False

    def get_diagnostics(self) -> Dict[str, Any]:
        """Return a redacted readiness and status report for the Matrix adapter.

        Credentials appear only as presence flags and ``"***"`` previews, so the
        result is safe to display in the desktop UI or ship to diagnostics.

        Returns:
            A nested dict covering authentication, sync, E2EE, access policy, and
            media settings.
        """

        now = time.time()

        token_present = bool(self._access_token)

        user_id = self._user_id or getattr(self._client, "mxid", "") or ""

        device_id = self._device_id or getattr(self._client, "device_id", "") or ""

        return {
            "platform": "matrix",
            "homeserver": self._homeserver,
            "auth": {
                "access_token_present": token_present,
                "password_present": bool(self._password),
                "token_preview": "***" if token_present else "",
                "user_id": user_id,
                "device_id_present": bool(device_id),
                "device_id_preview": _redact_matrix_value(device_id),
            },
            "sync": {
                "connected": self._client is not None,
                "joined_room_count": len(self._joined_rooms),
                "last_sync_age_seconds": (max(0.0, now - self._last_sync_ts) if self._last_sync_ts else None),
            },
            "e2ee": {
                "mode": self._e2ee_mode,
                "enabled": bool(self._encryption),
                "deps_available": True,
                "crypto_store_path": str(_CRYPTO_DB_PATH),
                "recovery_key_configured": bool(os.getenv("MATRIX_RECOVERY_KEY", "").strip()),
            },
            "policy": {
                "allowed_user_count": len(self._allowed_user_ids),
                "allowed_room_count": len(self._allowed_room_ids),
                "ignored_user_pattern_count": len(self._ignored_user_patterns),
                "require_mention": self._require_mention,
                "free_response_room_count": len(self._free_rooms),
                "allow_room_mentions": self._allow_room_mentions,
                "process_notices": self._process_notices,
                "allow_public_rooms": os.getenv("MATRIX_ALLOW_PUBLIC_ROOMS", "").lower() in ("true", "1", "yes"),
            },
            "media": {
                "max_media_bytes": self._max_media_bytes,
            },
        }
