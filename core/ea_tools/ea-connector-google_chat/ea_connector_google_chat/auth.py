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

"""Google authentication helpers and service-account / user-OAuth mixin."""

import asyncio
import json
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

import google.auth as google_auth
import httplib2
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token, service_account
from google_auth_httplib2 import AuthorizedHttp

from encre.pluginapi.fs import read_text

from .common import _CHAT_SCOPES, _resolve_env_setting, logger

_GOOGLE_ID_TOKEN_CERTS_TTL_SECONDS = 300
_google_id_token_request: Any = None
_google_id_token_request_lock = threading.Lock()


class _CachedGoogleAuthRequest:
    """TTL-memoizing wrapper around a google-auth ``Request`` callable.

    ``google.oauth2.id_token.verify_oauth2_token`` performs a JWKS fetch for
    the audience's OIDC cert bundle on every verification, which made an
    HTTP-callback deployment pay one outbound TLS round-trip per inbound
    event. This wrapper caches any GET response for ``ttl_seconds``, keyed by
    ``(METHOD, url)``; non-GET calls are forwarded untouched because only
    reads are cacheable on that endpoint. Every cache access is guarded by
    ``self._lock`` since Pub/Sub callbacks arrive on several worker threads.
    """

    def __init__(self, request: Any, ttl_seconds: int = _GOOGLE_ID_TOKEN_CERTS_TTL_SECONDS) -> None:
        self._request = request
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._cache: Dict[Tuple[str, str], Tuple[float, Any]] = {}

    def __call__(self, url: str, method: str = "GET", **kwargs: Any) -> Any:
        """Serve a cached GET response or perform the request and memoize it."""
        cache_key = (method.upper(), url)
        if cache_key[0] != "GET":
            return self._request(url=url, method=method, **kwargs)

        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached and cached[0] > now:
                return cached[1]

        response = self._request(url=url, method=method, **kwargs)
        if getattr(response, "status", None) == 200:
            with self._lock:
                self._cache[cache_key] = (now + self._ttl_seconds, response)
        return response


def _get_google_id_token_request() -> Any:
    """Return the process-wide cached google-auth ``Request`` wrapper."""
    global _google_id_token_request
    with _google_id_token_request_lock:
        if _google_id_token_request is None:
            _google_id_token_request = _CachedGoogleAuthRequest(google_requests.Request())
        return _google_id_token_request


def _verify_google_id_token(token: str, audience: str) -> Dict[str, Any]:
    """Verify an inbound Google ID token and return its decoded claims.

    Raises:
        ValueError: Propagated by google-auth on an expired, malformed, or
            wrong-audience token; the caller turns it into a rejection code.
    """
    return id_token.verify_oauth2_token(
        token,
        _get_google_id_token_request(),
        audience,
    )


def load_service_account_credentials(sa_value: str) -> Any:
    """Build Chat-scoped Service Account credentials from a path or inline JSON."""
    if sa_value.lstrip().startswith("{"):
        try:
            info = json.loads(sa_value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Inline SA JSON is not valid JSON: {exc}") from exc
        return service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)
    if not os.path.exists(sa_value):
        raise FileNotFoundError("Service Account JSON file not found at configured path.")
    try:
        info = json.loads(read_text(sa_value))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Service Account JSON file is not valid JSON: {exc}") from exc
    return service_account.Credentials.from_service_account_info(info, scopes=_CHAT_SCOPES)


def load_adc_credentials() -> Any:
    """Load Chat-scoped Application Default Credentials."""
    try:
        credentials, _project = google_auth.default(scopes=_CHAT_SCOPES)
    except Exception as exc:
        raise ValueError(
            "No Service Account credentials configured and Application "
            "Default Credentials are unavailable. Set "
            "GOOGLE_CHAT_SERVICE_ACCOUNT_JSON or run "
            "``gcloud auth application-default login``. "
            f"ADC error: {exc}"
        ) from exc
    logger.info("No SA JSON configured; using Application Default Credentials")
    return credentials


class _GoogleChatAuthMixin:
    """Credential loading and per-user OAuth client acquisition."""

    _LEGACY_USER_IDENTITY = "__legacy__"

    def _load_sa_credentials(self) -> Any:
        """Load Service Account credentials from config/env, then ADC.

        Priority:
          1. Explicit ``extra['service_account_json']`` or
             ``GOOGLE_CHAT_SERVICE_ACCOUNT_JSON`` (path or inline JSON)
          2. ``GOOGLE_APPLICATION_CREDENTIALS`` env var (path)
          3. Application Default Credentials via ``google.auth.default()``
             -- works on Cloud Run / GCE / GKE with a workload identity
             attached, or locally via ``gcloud auth application-default
             login``.
        """
        sa_path = _resolve_env_setting(self.config.extra, "service_account_json", "GOOGLE_CHAT_SERVICE_ACCOUNT_JSON")
        if not sa_path:
            sa_path = str(os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "") or "").strip()
        if sa_path:
            return load_service_account_credentials(sa_path)
        return load_adc_credentials()

    def _new_authed_http(self) -> Any:
        """Return a fresh ``AuthorizedHttp`` instance.

        The googleapiclient discovery client is not thread-safe: httplib2
        shares SSL state between calls, so passing the client's own ``http``
        into concurrent ``execute()`` calls corrupts the connection layer.
        Supplying a brand-new ``http=`` per call avoids those record-layer
        failures when calls run inside ``asyncio.to_thread`` workers.
        """
        return AuthorizedHttp(self._credentials, http=httplib2.Http(timeout=30))

    async def _load_per_user_chat_api(self, email: str) -> Optional[Any]:
        """Return a user-authenticated Chat client for *email*, building and caching one on a miss."""
        from .oauth import (
            build_user_chat_service as _build,
            load_user_credentials as _load,
            refresh_or_none as _refresh,
        )

        cached_api = self._user_chat_api_by_email.get(email)
        cached_creds = self._user_creds_by_email.get(email)
        if cached_api is not None and cached_creds is not None:
            try:
                refreshed = await asyncio.to_thread(_refresh, cached_creds, email)
            except Exception:
                logger.debug(
                    "cached per-user refresh raised",
                    exc_info=True,
                )
                refreshed = None
            if refreshed is None:
                self._user_chat_api_by_email.pop(email, None)
                self._user_creds_by_email.pop(email, None)
                return None
            self._user_creds_by_email[email] = refreshed
            return cached_api

        try:
            creds = await asyncio.to_thread(_load, email)
            if creds is None:
                return None
            api = await asyncio.to_thread(lambda: _build(creds))
        except Exception:
            logger.debug(
                "per-user creds load/build failed for %s",
                email,
                exc_info=True,
            )
            return None

        self._user_creds_by_email[email] = creds
        self._user_chat_api_by_email[email] = api
        return api

    async def _acquire_user_chat_api(self, sender_email: Optional[str]) -> Tuple[Optional[Any], Optional[str]]:
        """Pick the user-authenticated Chat client for an outbound attachment.

        Lookup order:

          1. The per-user token of ``sender_email`` -- the asker's own
             identity.
          2. The single-user fallback (``self._user_chat_api``) for installs
             that authorized before per-user tokens existed.
          3. Nothing at all -- the caller then posts the setup-instructions
             text notice instead.
        """
        if sender_email:
            api = await self._load_per_user_chat_api(sender_email)
            if api is not None:
                return api, sender_email

        if self._user_chat_api is not None:
            try:
                from .oauth import refresh_or_none as _refresh

                refreshed = await asyncio.to_thread(
                    _refresh,
                    self._user_credentials,
                    None,
                )
            except Exception:
                logger.debug(
                    "legacy creds refresh raised",
                    exc_info=True,
                )
                refreshed = None
            if refreshed is None:
                logger.warning("legacy user-OAuth refresh returned None; evicting fallback creds")
                self._user_credentials = None
                self._user_chat_api = None
                return None, None
            self._user_credentials = refreshed
            return self._user_chat_api, self._LEGACY_USER_IDENTITY

        return None, None

    def _invalidate_user_creds(self, identity: Optional[str]) -> None:
        """Discard the credentials for *identity* after an authentication failure."""
        if not identity:
            return
        if identity == self._LEGACY_USER_IDENTITY:
            self._user_credentials = None
            self._user_chat_api = None
            return
        self._user_creds_by_email.pop(identity, None)
        self._user_chat_api_by_email.pop(identity, None)
