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

__doc__ = """Zero-trust DM pairing: a user mints a code, another redeems it.

Pairing lets an already-authorized operator onboard a new human without editing
an allowlist by hand.  The operator mints a short-lived code; the new user DMs
the bot ``/pair <code>`` and is bound as an authorized ``(platform, user_id)``
pair.

Flow::

    Operator: /pair            ->  PairingStore.create_code()  ->  "ABC123"
    New user:  /pair ABC123     ->  PairingStore.redeem(...)    ->  "Paired!"

:class:`PairingStore` feeds the pairing layer of
:class:`encre_agent.gateway.authz.AuthorizationChecker` and is consulted on every
inbound message, so :meth:`PairingStore.is_paired` must stay a lock-protected
dict lookup.

State persists in ``<data_dir>/gateway_pairing.json`` as two maps: pending
codes and redeemed user bindings.  The file is written through
:mod:`encre.secure_io`, so it rests under the same encryption as every other
Encre data file.  Every mutation persists immediately, which is why
:meth:`PairingStore.close` is a no-op and why a crash loses at most the last
unflushed mutation.
"""

import secrets
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from encre_agent.paths import get_data_dir
from encre_agent.secure_io import read_json, write_json
from encre.logging_config import get_logger

logger = get_logger("encre_agent.gateway.pairing")

# Lifetime of a minted pairing code, in seconds (default 10-minute window).
PAIRING_CODE_TTL = 600.0
# Number of characters in a human-friendly pairing code (short for typing).
PAIRING_CODE_LEN = 6
# Code alphabet with no look-alike glyphs (no 0/O, 1/I/L).  A redeemer types
# the code into chat by hand, so an ambiguous letter costs redemptions.
_PAIRING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass
class PairingCode:
    """A minted but not-yet-redeemed pairing code.

    Attributes:
        code: The secret string the redeemer types.  Stored exactly as minted;
            lookups normalize with ``strip().upper()`` so case never matters.
        created_at: Unix timestamp of mint, for debug output and expiry display.
        expires_at: Unix timestamp after which redemption is refused.
        redeemed: Whether a user has already consumed this code.  Codes are
            single-use; the flag keeps the entry inspectable after use instead
            of deleting it immediately.
    """

    code: str
    created_at: float
    expires_at: float
    redeemed: bool = False


@dataclass
class PairedUser:
    """An authorized user binding produced by redeeming a pairing code.

    Attributes:
        platform: Platform id this binding applies to.  Pairing is
            platform-scoped, so redeeming on telegram does not authorize the
            same human on discord.
        user_id: Platform user id, in the form the adapter reports in
            :attr:`encre_agent.gateway.session.SessionSource.user_id`.
        paired_at: Unix timestamp of the successful redemption.
    """

    platform: str
    user_id: str
    paired_at: float


def _binding_key(platform: str, user_id: str) -> str:
    """Build the composite dict key for a ``(platform, user_id)`` binding.

    The separator is ``:``.  A platform user id containing a colon could in
    principle collide with another ``(platform, user_id)`` pair, but platform
    ids are lowercase alphabetic so the prefix stays unambiguous in practice.
    Keep the separator stable: persisted files already store keys in this form.
    """
    return f"{platform}:{user_id}"


class PairingStore:
    """Persisted pairing state: pending codes plus authorized user bindings.

    This store is the source of truth for which users paired themselves via a
    code.  It is one of five inputs to
    :class:`encre_agent.gateway.authz.AuthorizationChecker` (the pairing layer);
    allow-all / allowlist / global flags are evaluated separately.

    Lifecycle: constructed (loads state) -> :meth:`create_code` /
    :meth:`redeem` / :meth:`unpair` mutate and persist ->
    :meth:`is_paired` is polled on every inbound message ->
    :meth:`close` at shutdown (no-op).

    Concurrency: one :class:`threading.Lock` guards all state.  A ``Lock``
    rather than an ``asyncio.Lock`` is deliberate -- the inbound path calling
    :meth:`is_paired` is synchronous platform callback code that may run on any
    worker thread, and adapters may share this store.

    Invariant: :meth:`_save` must only be called while ``self._lock`` is held,
    so a persisted snapshot never mixes state from two interleaved mutations.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        """Open the store at ``path`` and load any persisted state into memory.

        The path is resolved once and stored as a :class:`pathlib.Path`, so the
        lock, both tables, and the snapshot writer share a single location
        without re-parsing a string on every :meth:`_save`.  State is loaded in
        the constructor rather than lazily on first read, because
        :meth:`is_paired` sits on the synchronous inbound message path and must
        never trigger disk IO mid-request.

        Invariant: after construction the in-memory :attr:`_codes` and
        :attr:`_paired` tables are the only authoritative view of pairing
        state, and every later mutation pairs with a :meth:`_save` call under
        :attr:`_lock`.  A missing or unreadable file yields an empty store
        rather than raising, so a broken pairing snapshot never blocks gateway
        startup.

        Args:
            path: File to persist state under.  Defaults to
                ``<data_dir>/gateway_pairing.json``.
        """
        if path is None:
            path = Path(get_data_dir("gateway")) / "gateway_pairing.json"
        self._path = Path(path)
        self._lock = threading.Lock()
        self._codes: dict[str, PairingCode] = {}
        self._paired: dict[str, PairedUser] = {}
        self._load()

    def _load(self) -> None:
        """Load codes and bindings from disk into memory.

        A missing file means a first run and is not an error.  A file that
        exists but fails to decode (corrupt, wrong schema, or a key renamed in
        a different Encre version) degrades to an empty store rather than
        raising, because refusing to start the gateway over pairing state is
        the worse failure.  Callers get no signal either way, so nothing can
        distinguish a cold start from a corrupted one.

        Args: none.
        """
        with self._lock:
            if not self._path.exists():
                return
            try:
                data = read_json(self._path, default={})
                self._codes = {str(k): PairingCode(**v) for k, v in (data.get("codes") or {}).items()}
                self._paired = {str(k): PairedUser(**v) for k, v in (data.get("paired") or {}).items()}
            except Exception as e:
                logger.warning("failed to load %s: %s", self._path, e)
                self._codes = {}
                self._paired = {}

    def _save(self) -> None:
        """Persist both maps to disk.

        Caller holds self._lock.

        Failures are logged and swallowed.  Persistence is best-effort
        durability: the in-memory maps remain authoritative for this process,
        so a transient write failure costs at most the unflushed mutations
        rather than refusing the operation that triggered them.

        Args: none.
        """
        try:
            data = {
                "codes": {k: asdict(v) for k, v in self._codes.items()},
                "paired": {k: asdict(v) for k, v in self._paired.items()},
            }
            write_json(self._path, data)
        except Exception as e:
            logger.warning("failed to save %s: %s", self._path, e)

    def create_code(self, ttl: float = PAIRING_CODE_TTL) -> str:
        """Mint a fresh pairing code valid for ``ttl`` seconds.

        Returns the human-friendly code string.  Existing pending codes are
        left in place (an operator may mint several for different users).

        Args:
            ttl: Lifetime in seconds.  Defaults to :data:`PAIRING_CODE_TTL`.

        Returns:
            The code string, exactly as stored.

        Note:
            Randomness is drawn outside the lock, keeping the critical section
            to one dict insert plus one file write.  With a 32-char alphabet and
            a 6-char code a collision is rare; if one does occur the new code
            overwrites the older pending code, because it is the index being
            stored.
        """
        code = "".join(secrets.choice(_PAIRING_ALPHABET) for _ in range(PAIRING_CODE_LEN))
        now = time.time()
        with self._lock:
            self._codes[code] = PairingCode(code, now, now + ttl)
            self._save()
        logger.info("minted code (ttl=%.0fs)", ttl)
        return code

    def redeem(self, code: str, platform: str, user_id: str) -> bool:
        """Redeem a pending code, binding ``(platform, user_id)``.

        Returns True on success, False if the code is unknown, expired, or
        already redeemed.  Redeeming is idempotent for the binding: re-redeeming
        an already-paired user's code succeeds only while the code is pending.

        Args:
            code: The code as typed by the redeemer.  Whitespace is stripped and
                the string uppercased, matching the minted form.
            platform: Platform id of the redeemer's chat.
            user_id: Platform user id of the redeemer.

        Returns:
            Whether the redemption bound the user.

        Note:
            The expiry check deletes the code entry before returning, so an
            expired code cannot be redeemed by a later clock read.  Redeeming
            again for an already-bound user overwrites
            :attr:`PairedUser.paired_at` rather than rejecting, which keeps
            re-pairing a device painless.
        """
        if not code or not platform or not user_id:
            return False
        code = code.strip().upper()
        with self._lock:
            entry = self._codes.get(code)
            if entry is None:
                return False
            if entry.redeemed:
                return False
            if time.time() > entry.expires_at:
                self._codes.pop(code, None)
                self._save()
                return False
            entry.redeemed = True
            key = _binding_key(platform, user_id)
            self._paired[key] = PairedUser(platform, user_id, time.time())
            self._save()
            logger.info("redeemed code for %s", key)
            return True

    def is_paired(self, platform: str, user_id: str) -> bool:
        """True if ``(platform, user_id)`` was bound by a prior redeem.

        This is the hot path: :class:`encre_agent.gateway.authz.AuthorizationChecker`
        calls it for every inbound platform message, on every platform.  It is
        one lock acquisition plus a dict membership test and allocates nothing,
        which is why the store keeps bindings in a ``dict`` instead of a list.

        Args:
            platform: Platform id.
            user_id: Platform user id.

        Returns:
            Whether the pair is authorized through pairing.  Empty inputs are
            always unauthorized, so a malformed message cannot match an empty
            binding.
        """
        if not platform or not user_id:
            return False
        with self._lock:
            return _binding_key(platform, user_id) in self._paired

    def unpair(self, platform: str, user_id: str) -> bool:
        """Remove a user binding.

        Args:
            platform: Platform id.
            user_id: Platform user id.

        Returns:
            ``True`` if a binding existed and was removed; ``False`` if there
            was nothing to remove (nothing is persisted in that case).
        """
        if not platform or not user_id:
            return False
        with self._lock:
            existed = self._paired.pop(_binding_key(platform, user_id), None) is not None
            if existed:
                self._save()
            return existed

    def list_paired(self) -> list[PairedUser]:
        """Return all authorized user bindings (for status/debug).

        Returns:
            A copy of the binding values, so the caller can iterate or
            serialize without holding the lock.
        """
        with self._lock:
            return list(self._paired.values())

    def list_pending_codes(self) -> list[PairingCode]:
        """Return all pending (un-redeemed, un-expired) codes.

        Filtering happens here rather than in the caller so every view of the
        store agrees on what "pending" means.  Expired and redeemed entries are
        kept in the in-memory dict on purpose -- they stay inspectable for an
        operator reviewing why a code failed -- so this method is the only place
        the liveness predicate is applied.

        Returns:
            Live codes, in insertion order.
        """
        now = time.time()
        with self._lock:
            return [c for c in self._codes.values() if not c.redeemed and c.expires_at > now]

    def close(self) -> None:
        """No-op: state is persisted on every mutation.

        Present so the gateway's adapter/runner shutdown sequence can call
        ``close()`` uniformly on every resource without special-casing the
        store.  There is no open handle to release.
        """
