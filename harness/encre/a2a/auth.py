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

__doc__ = """Authentication helpers for A2A clients and servers.

Client bearer/OAuth2 ``client_credentials`` token acquisition is delegated to the
shared :mod:`encre.tools.mcp_auth` implementation so MCP and A2A follow one
credential lifecycle (env-only secrets, cached tokens, refresh-on-401).  Server
verification supports static bearer tokens from environment variables or a
callable verifier.
"""


import hmac
import inspect
import os
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from encre.capabilities import net as _net
from encre.logging_config import get_logger
from encre.tools.mcp_auth import MCPAuthTokenProvider, normalize_auth

logger = get_logger(__name__)

DEFAULT_A2A_CLIENT_TOKEN_ENV = "A2A_TOKEN"
DEFAULT_A2A_SERVER_TOKEN_ENV = "A2A_SERVER_TOKEN"


class A2ABearerAuth:
    """Server-side bearer-token verifier."""

    def __init__(
        self,
        *,
        token: str | None = None,
        token_env: str = DEFAULT_A2A_SERVER_TOKEN_ENV,
        verifier: Callable[[str], Any] | None = None,
        realm: str = "a2a",
    ) -> None:
        self.token = token
        self.token_env = token_env
        self.verifier = verifier
        self.realm = realm

    @property
    def www_authenticate(self) -> str:
        return f'Bearer realm="{self.realm}"'

    async def verify(self, raw_header: str | None) -> bool:
        if not raw_header:
            return False
        scheme, _, value = raw_header.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            return False
        token = value.strip()
        if self.verifier is not None:
            result = self.verifier(token)
            if inspect.isawaitable(result):
                result = await result
            if isinstance(result, dict):
                return bool(result.get("valid", result.get("sub")))
            return bool(result)
        expected = self.token if self.token is not None else os.environ.get(self.token_env)
        if not expected:
            # Configured auth with an unset secret fails closed.
            return False
        return hmac.compare_digest(token, str(expected))


def build_server_auth(auth: Any) -> A2ABearerAuth | None:
    """Normalize ``create_a2a_app(auth=...)`` input to a verifier or ``None``."""
    if auth is None:
        return None
    if isinstance(auth, A2ABearerAuth):
        return auth
    if isinstance(auth, str):
        return A2ABearerAuth(token_env=auth)
    if callable(auth):
        return A2ABearerAuth(verifier=auth)
    if isinstance(auth, dict):
        kind = str(auth.get("type") or auth.get("kind") or "bearer").lower()
        if kind not in ("bearer", "token", "static"):
            raise ValueError(f"Unsupported A2A server auth type: {kind}")
        verifier = auth.get("verifier")
        return A2ABearerAuth(
            token=auth.get("token"),
            token_env=str(auth.get("token_env") or DEFAULT_A2A_SERVER_TOKEN_ENV),
            verifier=verifier if callable(verifier) else None,
            realm=str(auth.get("realm") or "a2a"),
        )
    raise TypeError("auth must be None, str, dict, callable, or A2ABearerAuth")


class A2AClientAuth:
    """Encre client auth facade backed by the shared MCP token provider."""

    def __init__(self, auth: Any = None, *, http_client: Any = None, timeout: float = 10.0) -> None:
        self.auth_enabled = auth is not None
        self._http_client = http_client
        self._timeout = timeout
        cfg: Any = auth
        if isinstance(auth, str) and auth.strip().lower() in ("bearer", "token"):
            cfg = {"type": "bearer", "token_env": DEFAULT_A2A_CLIENT_TOKEN_ENV}
        elif isinstance(auth, dict) and not str(auth.get("type") or auth.get("kind") or ""):
            cfg = dict(auth)
            if cfg.get("token_url"):
                cfg["type"] = "oauth2"
            else:
                cfg.setdefault("type", "bearer")
                cfg.setdefault("token_env", DEFAULT_A2A_CLIENT_TOKEN_ENV)
        elif isinstance(auth, str):
            cfg = {"type": "bearer", "token_env": auth.strip()}
        normalized = normalize_auth(cfg, "a2a") if cfg is not None else None
        if isinstance(normalized, dict) and normalized.get("type") == "bearer":
            if normalized.get("token_env") == "MCP_A2A_TOKEN":
                normalized["token_env"] = DEFAULT_A2A_CLIENT_TOKEN_ENV
        self._provider = MCPAuthTokenProvider(normalized, "a2a")

    def invalidate(self) -> None:
        self._provider.invalidate()

    async def _post_form(self, token_url: str, form: dict[str, Any]) -> Any:
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        if self._http_client is not None:
            response = await self._http_client.post(token_url, data=form, headers=headers)
            return response
        from urllib.parse import urlencode

        response = await _net.request(
            "POST",
            token_url,
            content=urlencode(form),
            headers=headers,
            timeout=self._timeout,
        )
        return SimpleNamespace(
            status_code=response.status,
            content=response.body,
            headers=response.headers,
        )

    @staticmethod
    def _check_policy(url: str) -> None:
        from encre.sandbox.guard import is_active

        if is_active():
            _net.check_url(url)

    async def headers(
        self,
        extra: dict[str, str] | None = None,
        *,
        force_refresh: bool = False,
    ) -> dict[str, str]:
        merged = dict(extra or {})
        if not self.auth_enabled:
            return merged
        token = await self._provider.get_token(
            self._post_form,
            self._check_policy,
            force_refresh=force_refresh,
        )
        if token:
            merged["Authorization"] = f"Bearer {token}"
        return merged


__all__ = [
    "A2ABearerAuth",
    "A2AClientAuth",
    "DEFAULT_A2A_CLIENT_TOKEN_ENV",
    "DEFAULT_A2A_SERVER_TOKEN_ENV",
    "build_server_auth",
]