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

__doc__ = """MCP bearer / OAuth2 client_credentials token management.

Secrets are read exclusively from environment variables and never logged.
HTTP form POSTs are delegated to the transport's httpx client via an injected
``post_form`` callable so this module never imports httpx directly (arch seam).
"""


import asyncio
import json
import os
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any
from encre.logging_config import get_logger

logger = get_logger("encre.tools.mcp.auth")

# Refresh OAuth2 tokens 30 seconds before their nominal expiry.
EXPIRY_SKEW_SECONDS = 30.0

PostFormCallable = Callable[[str, dict[str, Any]], Awaitable[Any]]
CheckPolicyCallable = Callable[[str], None]


def default_bearer_env(server_name: str | None) -> str:
    """Default bearer token env var name: ``MCP_<SERVER>_TOKEN``."""
    clean = re.sub(r"[^A-Za-z0-9]", "_", (server_name or "").upper()).strip("_")
    return f"MCP_{clean}_TOKEN" if clean else "MCP_TOKEN"


def normalize_auth(auth: Any, server_name: str | None = None) -> dict[str, Any] | None:
    """Normalize ``auth`` config (dict, ``"bearer"``, or bearer token env name)."""
    if auth is None:
        return None
    if isinstance(auth, str):
        text = auth.strip()
        if not text:
            return None
        low = text.lower()
        if low in ("bearer", "token"):
            return {"type": "bearer", "token_env": default_bearer_env(server_name)}
        if low in ("oauth2", "client_credentials", "oauth2_client_credentials"):
            return {"type": "oauth2", "grant_type": "client_credentials"}
        return {"type": "bearer", "token_env": text}
    if not isinstance(auth, dict):
        return None
    cfg = dict(auth)
    kind = str(cfg.get("type") or cfg.get("kind") or "").lower()
    grant = str(cfg.get("grant_type") or "").lower()
    if (
        kind in ("oauth2", "client_credentials", "oauth2_client_credentials")
        or grant == "client_credentials"
        or (not kind and cfg.get("token_url"))
    ):
        cfg["type"] = "oauth2"
    else:
        cfg["type"] = "bearer"
        if not cfg.get("token_env"):
            cfg["token_env"] = default_bearer_env(server_name)
    return cfg


class MCPAuthTokenProvider:
    """Provides bearer tokens from env or OAuth2 ``client_credentials`` with cache."""

    def __init__(self, auth: Any = None, server_name: str | None = None) -> None:
        self.server_name = server_name
        self.auth = normalize_auth(auth, server_name)
        self.access_token: str | None = None
        self.expires_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return self.auth is not None

    def set_auth(self, auth: Any) -> None:
        self.auth = normalize_auth(auth, self.server_name)
        self.invalidate()

    def invalidate(self) -> None:
        self.access_token = None
        self.expires_at = 0.0

    async def get_token(
        self,
        post_form: PostFormCallable,
        check_policy: CheckPolicyCallable,
        *,
        force_refresh: bool = False,
    ) -> str | None:
        """Return a valid bearer token (or ``None`` when auth is not configured)."""
        cfg = self.auth
        if not cfg:
            return None
        if cfg.get("type") == "bearer":
            env_name = str(cfg.get("token_env") or default_bearer_env(self.server_name))
            token = os.environ.get(env_name)
            if not token:
                from encre.tools._mcp_transport import MCPTransportError
                raise MCPTransportError(f"Bearer token environment variable {env_name} is not set")
            return token

        async with self._lock:
            if not force_refresh and self._cached_valid():
                return self.access_token
            return await self._fetch_oauth2_token(cfg, post_form, check_policy)

    def _cached_valid(self) -> bool:
        return bool(self.access_token and time.time() < self.expires_at - EXPIRY_SKEW_SECONDS)

    async def _fetch_oauth2_token(
        self,
        cfg: dict[str, Any],
        post_form: PostFormCallable,
        check_policy: CheckPolicyCallable,
    ) -> str:
        from encre.tools._mcp_transport import MCPTransportError

        token_url = str(cfg.get("token_url") or "")
        if not token_url:
            raise MCPTransportError("OAuth2 client_credentials auth requires token_url")
        secret_env = str(cfg.get("client_secret_env") or "")
        client_id = str(cfg.get("client_id") or "")
        if cfg.get("client_id_env"):
            client_id = os.environ.get(str(cfg["client_id_env"])) or client_id
        client_secret = os.environ.get(secret_env) if secret_env else None
        if not client_id:
            raise MCPTransportError("OAuth2 auth requires client_id or client_id_env")
        if not client_secret:
            raise MCPTransportError(
                f"OAuth2 client_secret environment variable {secret_env or 'client_secret_env'} is not set"
            )

        form: dict[str, Any] = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        scope = cfg.get("scope")
        if scope:
            form["scope"] = " ".join(str(s) for s in scope) if isinstance(scope, (list, tuple)) else str(scope)

        check_policy(token_url)
        try:
            resp = await post_form(token_url, form)
        except MCPTransportError:
            raise
        except Exception as exc:
            raise MCPTransportError(f"OAuth2 token request error: {type(exc).__name__}") from exc

        status = int(getattr(resp, "status_code", 200) or 200)
        if not 200 <= status < 300:
            raise MCPTransportError(f"OAuth2 token endpoint returned HTTP {status}")
        try:
            content = getattr(resp, "content", b"") or b""
            payload = json.loads(content) if content else resp.json()
        except Exception as exc:
            raise MCPTransportError("OAuth2 token endpoint returned invalid JSON") from exc

        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not token:
            raise MCPTransportError("OAuth2 token response missing access_token")
        expires_in = float(payload.get("expires_in", 3600) or 3600)
        self.access_token = str(token)
        self.expires_at = time.time() + expires_in
        logger.debug("OAuth2 token acquired for %s (expires_in=%s)", token_url, expires_in)
        return self.access_token
