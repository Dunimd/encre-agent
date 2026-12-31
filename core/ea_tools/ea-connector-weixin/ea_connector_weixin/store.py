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

"""Account, context-token, typing-ticket and sync-cursor persistence."""




import time


from pathlib import Path

from typing import Any, Dict, Optional, Tuple


from encre.pluginapi.fs import makedirs


from encre.pluginapi.system import read_json as _read_secure_json

from encre.pluginapi.system import get_logger
from .common import (
    atomic_json_write,
    _safe_id,
)

logger = get_logger(__name__)


class ContextTokenStore:
    """Disk-backed ``context_token`` cache keyed by account plus peer.

    iLink requires every outbound message to echo the latest
    ``context_token`` observed for that peer. Tokens arrive with inbound
    messages and are single-use in the sense that a stale one triggers a
    session-expired error on send. Caching them per peer lets
    `WeixinAdapter.send` reply to a peer long after the original
    message was received, including from cron-initiated pushes with no
    preceding inbound traffic.

    Invariants:
        Every entry in the in-memory cache belongs to exactly one account
        prefix, so `_persist` can safely rewrite one account's file
        without disturbing another account's tokens.

    Lifecycle: construct -> `restore` on connect -> `set` on
    every inbound message -> `get` on every send. ``set`` writes
    through to disk on each call; there is no background flush.

    Attributes:
        _root: Account credential directory, created by `_account_dir`.
        _cache: ``"<account>:<user>" -> token`` mapping held in memory.
    """

    def __init__(self, encre_home: str):
        """Initialize the store against the account credential directory.

        No tokens are loaded here. Call `restore` explicitly so the
        caller controls when disk I/O happens, which matters because
        `WeixinAdapter.connect` wants the load to occur after the
        sessions are ready.

        Args:
            encre_home: Root data directory from
                `encre.config.get_data_dir`.
        """
        self._root = _account_dir(encre_home)
        self._cache: Dict[str, str] = {}

    def _path(self, account_id: str) -> Path:
        """Return the context-token file for one account.

        Kept separate from `_account_file` so token state and credential
        state can be rotated independently.

        Args:
            account_id: iLink bot id scoping the file.

        Returns:
            The JSON token cache path.
        """
        return self._root / f"{account_id}.context-tokens.json"

    def _key(self, account_id: str, user_id: str) -> str:
        """Compose the composite cache key.

        Args:
            account_id: iLink bot id.
            user_id: Peer id the token applies to.

        Returns:
            The namespaced cache key.
        """
        return f"{account_id}:{user_id}"

    def restore(self, account_id: str) -> None:
        """Reload a persisted token cache after a restart.

        Corrupt files log and continue rather than raise, since a lost token
        only costs one degraded send, while a startup exception would prevent
        the whole platform from coming up. Entries with empty or non-string
        values are skipped so a partially written file self-heals.

        Args:
            account_id: iLink bot id whose tokens are restored.
        """
        path = self._path(account_id)
        if not path.exists():
            return
        try:
            data = _read_secure_json(path)
        except Exception as exc:
            logger.warning("weixin: failed to restore context tokens for %s: %s", _safe_id(account_id), exc)
            return
        restored = 0
        for user_id, token in data.items():
            if isinstance(token, str) and token:
                self._cache[self._key(account_id, user_id)] = token
                restored += 1
        if restored:
            logger.info("weixin: restored %d context token(s) for %s", restored, _safe_id(account_id))

    def get(self, account_id: str, user_id: str) -> Optional[str]:
        """Fetch the cached token for one peer.

        Args:
            account_id: iLink bot id.
            user_id: Peer id to look up.

        Returns:
            The stored token, or ``None`` when the peer was never seen or the
            entry was evicted after a session-expired error.
        """
        return self._cache.get(self._key(account_id, user_id))

    def set(self, account_id: str, user_id: str, token: str) -> None:
        """Record a fresh token and write it through to disk immediately.

        Write-through is intentional: a token is only useful on the next send,
        which may happen after a crash or restart, so buffering it in memory
        would defeat the purpose of the cache.

        Args:
            account_id: iLink bot id.
            user_id: Peer the token was received from.
            token: The fresh ``context_token`` value.
        """
        self._cache[self._key(account_id, user_id)] = token
        self._persist(account_id)

    def _persist(self, account_id: str) -> None:
        """Rewrite one account's token file, keyed by peer id only.

        Only entries with this account's prefix are emitted, so accounts can
        share one process without cross-contaminating each other's files.
        Persistence failure is logged and ignored: the in-memory cache still
        serves the current process, so the write is best-effort durability.

        Args:
            account_id: iLink bot id whose slice is persisted.
        """
        prefix = f"{account_id}:"
        payload = {key[len(prefix) :]: value for key, value in self._cache.items() if key.startswith(prefix)}
        try:
            atomic_json_write(self._path(account_id), payload)
        except Exception as exc:
            logger.warning("weixin: failed to persist context tokens for %s: %s", _safe_id(account_id), exc)


class TypingTicketCache:
    """Short-lived typing ticket cache populated from ``getconfig``.

    iLink gates the ``sendtyping`` endpoint behind a per-peer ticket minted by
    ``ilink/bot/getconfig``. Fetching it per call would add a round trip to
    every typing signal, so tickets are cached with a TTL close to the server's
    own expiry.

    Invariant:
        Entries are evicted lazily on `get`, so the cache never returns a
        ticket the server would reject as expired.

    Attributes:
        _ttl_seconds: Entry lifetime; defaults to the server-side window.
        _cache: ``user_id -> (ticket, created_monotonic)`` mapping.
    """

    def __init__(self, ttl_seconds: float = 600.0):
        """Create an empty typing ticket cache.

        Args:
            ttl_seconds: Lifetime of a cached ticket. Defaults to the
                server-side window iLink advertises for typing tickets.
        """
        self._ttl_seconds = ttl_seconds
        self._cache: Dict[str, Tuple[str, float]] = {}

    def get(self, user_id: str) -> Optional[str]:
        """Return a still-valid ticket for a peer.

        Expired entries are removed on read rather than by a background timer,
        keeping the cache allocation-free while idle.

        Args:
            user_id: Peer the ticket was issued for.

        Returns:
            The ticket, or ``None`` when absent or expired.
        """
        entry = self._cache.get(user_id)
        if not entry:
            return None
        if time.time() - entry[1] >= self._ttl_seconds:
            self._cache.pop(user_id, None)
            return None
        return entry[0]

    def set(self, user_id: str, ticket: str) -> None:
        """Cache a freshly minted ticket.

        Args:
            user_id: Peer the ticket applies to.
            ticket: Ticket value returned by ``getconfig``.
        """
        self._cache[user_id] = (ticket, time.time())


def _account_dir(encre_home: str) -> Path:
    """Return the per-user Weixin credential directory, creating it as needed.

    Centralising directory creation here means every persistence helper in this
    module agrees on one location and no caller can write credentials to an
    adjacent path by accident.

    Args:
        encre_home: Root data directory, typically from `encre.config.get_data_dir`.

    Returns:
        The ``gateway/connectors/weixin/accounts`` directory path.
    """
    path = Path(encre_home) / "gateway" / "connectors" / "weixin" / "accounts"
    makedirs(path)
    return path


def _account_file(encre_home: str, account_id: str) -> Path:
    """Return the credential file path for one account.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id that scopes the credential file.

    Returns:
        The JSON credential path for that account.
    """
    return _account_dir(encre_home) / f"{account_id}.json"


def save_weixin_account(
    encre_home: str,
    *,
    account_id: str,
    token: str,
    base_url: str,
    user_id: str = "",
) -> None:
    """Persist account credentials for reuse across restarts.

    Called by `qr_login` and `WeixinAdapter.__init__` so a QR
    scan survives process restarts without rescan. The payload is written
    through `atomic_json_write` and then best-effort restricted to the
    owner; ``chmod`` is wrapped because Windows does not support POSIX modes
    and the adapter must still work there.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id used as the file name.
        token: Bearer token minted at QR confirmation.
        base_url: iLink host the account was issued against.
        user_id: The human WeChat id behind the bot, when reported.
    """
    payload = {
        "token": token,
        "base_url": base_url,
        "user_id": user_id,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    path = _account_file(encre_home, account_id)
    atomic_json_write(path, payload)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def load_weixin_account(encre_home: str, account_id: str) -> Optional[Dict[str, Any]]:
    """Load persisted account credentials, or ``None`` when unavailable.

    Failures are swallowed deliberately: a missing or corrupted credential file
    should degrade to "not logged in" and let the operator run
    `qr_login`, rather than raise during gateway startup and take every
    other platform down with it.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id to look up.

    Returns:
        The credential mapping, or ``None`` when absent or unreadable.
    """
    path = _account_file(encre_home, account_id)
    if not path.exists():
        return None
    try:
        return _read_secure_json(path)
    except Exception:
        return None


def _sync_buf_path(encre_home: str, account_id: str) -> Path:
    """Return the long-poll cursor file for one account.

    The cursor is persisted so a restart does not re-deliver the whole history
    since the last successful poll.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id scoping the cursor.

    Returns:
        The cursor JSON path.
    """
    return _account_dir(encre_home) / f"{account_id}.sync.json"


def _load_sync_buf(encre_home: str, account_id: str) -> str:
    """Load the persisted long-poll cursor, defaulting to empty.

    An empty cursor makes the server return current messages rather than the
    entire backlog, which is the desired behaviour on a fresh install.
    Corrupt files degrade to empty instead of raising.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id.

    Returns:
        The cursor string, or ``""`` when unavailable.
    """
    path = _sync_buf_path(encre_home, account_id)
    if not path.exists():
        return ""
    try:
        return (_read_secure_json(path, default={}) or {}).get("get_updates_buf", "")
    except Exception:
        return ""


def _save_sync_buf(encre_home: str, account_id: str, sync_buf: str) -> None:
    """Persist the long-poll cursor after each successful poll.

    Written through immediately because the cursor is the only thing preventing
    redelivery of an entire history on the next start.

    Args:
        encre_home: Root data directory.
        account_id: iLink bot id.
        sync_buf: Fresh cursor from the last successful response.
    """
    path = _sync_buf_path(encre_home, account_id)
    atomic_json_write(path, {"get_updates_buf": sync_buf})
