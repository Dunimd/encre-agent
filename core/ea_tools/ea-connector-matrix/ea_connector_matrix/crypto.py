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
Matrix end-to-end encryption helpers: E2EE mode, key verification and state store.

"""

import os
from pathlib import Path
from typing import Any, Dict, Optional


from mautrix.api import Method, Path as MxPath
from mautrix.crypto import OlmMachine
from mautrix.crypto.store.asyncpg import PgCryptoStore
from mautrix.types import TrustState
from mautrix.util.async_db import Database

from encre.pluginapi.fs import (
    makedirs,
    remove,
    write_exclusive,
)

from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import _CRYPTO_DB_PATH, _E2EE_INSTALL_HINT, _STORE_DIR


def _normalize_e2ee_mode(value: Any) -> str:
    """Normalise a raw E2EE setting to one of off/optional/required.

    Args:
        value: Raw setting from config or environment, in any casing.

    Returns:
        ``"required"``, ``"optional"``, or ``"off"``; anything unrecognised
        (including empty input) normalises to ``"off"``.
    """

    raw = str(value or "").strip().lower()

    if raw in ("required", "require", "true", "1", "yes", "on"):
        return "required"

    if raw in ("optional", "prefer", "preferred"):
        return "optional"

    return "off"


def _resolve_e2ee_mode(extra: Optional[Dict[str, Any]] = None) -> str:
    """Resolve the E2EE mode.

    ``extra["e2ee_mode"]`` or ``MATRIX_E2EE_MODE`` is passed through
    :func:`_normalize_e2ee_mode`; when neither is set the mode is ``"off"``.

    Args:
        extra: Platform configuration mapping, or ``None``.

    Returns:
        One of ``"off"``, ``"optional"``, ``"required"``.
    """

    extra = extra or {}
    explicit = extra.get("e2ee_mode") or os.getenv("MATRIX_E2EE_MODE", "")
    return _normalize_e2ee_mode(explicit) if explicit else "off"


def _write_matrix_recovery_key_output_file(recovery_key: str) -> Optional[Path]:
    """Write a generated recovery key to an operator-chosen file.

    The target comes from ``MATRIX_RECOVERY_KEY_OUTPUT_FILE``. The file is
    created exclusively with mode 0600 and is never overwritten, so a repeated
    bootstrap cannot clobber an operator's stored key.

    Args:
        recovery_key: Key material to persist; never logged.

    Returns:
        The written path, or ``None`` when the target is not configured.

    Raises:
        FileExistsError: When the target file already exists.
    """

    output_file = os.getenv("MATRIX_RECOVERY_KEY_OUTPUT_FILE", "").strip()

    if not output_file:
        return None

    path = Path(output_file).expanduser()

    makedirs(path.parent)

    write_exclusive(path, recovery_key + "\n", mode=0o600)

    return path


def _get_matrix_recovery_key_output_target() -> tuple[Optional[Path], str]:
    """Return a usable recovery-key output path, or a reason it is unusable.

    Pre-validates ``MATRIX_RECOVERY_KEY_OUTPUT_FILE`` without writing anything.

    Returns:
        ``(path, "")`` when the target can be created, otherwise
        ``(None, reason)`` where reason is ``"not_configured"``,
        ``"exists"``, or ``"unusable: <error>"``.
    """

    output_file = os.getenv("MATRIX_RECOVERY_KEY_OUTPUT_FILE", "").strip()

    if not output_file:
        return None, "not_configured"

    path = Path(output_file).expanduser()

    if path.exists():
        return None, "exists"

    try:
        makedirs(path.parent)

    except Exception as exc:
        return None, f"unusable: {exc}"

    return path, ""


def _handle_generated_matrix_recovery_key(mxid: str, recovery_key: str) -> None:
    """Persist or report a freshly generated recovery key without logging it.

    The key is written only to the configured one-shot output file; it is never
    emitted through the logger. Failures degrade to operator guidance messages.

    Args:
        mxid: Matrix user id whose cross-signing keys were bootstrapped.
        recovery_key: Generated key material; never logged.
    """

    try:
        output_path = _write_matrix_recovery_key_output_file(recovery_key)

    except FileExistsError:
        logger.warning(
            "Matrix: bootstrapped cross-signing for %s. Recovery key output file "
            "already exists; refusing to overwrite. Store the generated key "
            "securely and set MATRIX_RECOVERY_KEY for future restarts.",
            mxid,
        )

        return

    except Exception as exc:
        logger.warning(
            "Matrix: bootstrapped cross-signing for %s, but failed to write "
            "MATRIX_RECOVERY_KEY_OUTPUT_FILE: %s. Store the generated key "
            "securely and set MATRIX_RECOVERY_KEY for future restarts.",
            mxid,
            exc,
        )

        return

    if output_path:
        logger.warning(
            "Matrix: bootstrapped cross-signing for %s. A new recovery key was "
            "written to %s with mode 0600. Move it to your secret store and set "
            "MATRIX_RECOVERY_KEY for future restarts.",
            mxid,
            output_path,
        )

    else:
        logger.warning(
            "Matrix: bootstrapped cross-signing for %s. A new recovery key was "
            "generated but will not be logged. Set MATRIX_RECOVERY_KEY_OUTPUT_FILE "
            "to write it once with mode 0600, or configure MATRIX_RECOVERY_KEY "
            "from your Matrix client before future restarts.",
            mxid,
        )


class _CryptoStateStore:
    """Adapter satisfying the mautrix crypto StateStore interface.

    ``OlmMachine`` requires a StateStore exposing ``is_encrypted``,
    ``get_encryption_info``, and ``find_shared_rooms``. The basic
    ``MemoryStateStore`` from ``mautrix.client`` does not implement those, so
    this wrapper provides them by consulting the client's room state instead.
    """

    def __init__(self, client_state_store: Any, joined_rooms: set):
        """Wrap the SDK's memory state store with the methods OlmMachine expects.

        Args:
            client_state_store: The underlying ``mautrix`` state store. Only
                consulted for ``get_encryption_info`` when that method exists;
                otherwise every method degrades to a safe default.
            joined_rooms: Snapshot of the room ids the bot has joined. Held by
                reference so ``find_shared_rooms`` stays current as sync adds
                rooms during a live connection.
        """

        self._ss = client_state_store

        self._joined_rooms = joined_rooms

    async def is_encrypted(self, room_id: str) -> bool:
        """Report whether a room is an E2EE room.

        Delegates to :meth:`get_encryption_info` and treats a ``None`` result as
        "not encrypted", which is the value OlmMachine uses to decide whether to
        encrypt an outgoing event. Rooms with no encryption info are therefore
        treated as plaintext, matching Matrix behaviour for unencrypted rooms.

        Args:
            room_id: Room to check.

        Returns:
            ``True`` when encryption state exists for the room, ``False`` otherwise.
        """

        return (await self.get_encryption_info(room_id)) is not None

    async def get_encryption_info(self, room_id: str):
        """Fetch encryption state for a room, tolerating a store without it.

        Not every ``mautrix`` build exposes ``get_encryption_info`` on its state
        store. When it is absent this returns ``None`` rather than raising, so the
        adapter degrades to non-E2EE operation instead of crashing during crypto
        initialisation.

        Args:
            room_id: Room to look up.

        Returns:
            The store's encryption info, or ``None`` when unavailable.
        """

        if hasattr(self._ss, "get_encryption_info"):
            return await self._ss.get_encryption_info(room_id)

        return None

    async def find_shared_rooms(self, user_id: str) -> list:
        """Return every room the bot has joined, regardless of *user_id*.

        OlmMachine calls this to discover which rooms need group sessions for a

        counterparty. A full scan is O(n) per user and narrowing it would only
        reduce key distribution, so the whole join set is returned.

        Args:
            user_id: Counterparty the SDK asked about; intentionally unused.

        Returns:
            A copy of the joined room ids as a list.
        """

        # All joined rooms are returned: exact per-user filtering is unnecessary
        # for a single-account bot and would only withhold keys.

        return list(self._joined_rooms)


class _MatrixCryptoMixin:
    """E2EE device verification, key upload repair and cross-signing setup."""

    async def _close_crypto_db(self) -> None:
        """Stop and clear the SQLite database backing the crypto store."""

        crypto_db = getattr(self, "_crypto_db", None)

        if crypto_db is None:
            return

        self._crypto_db = None

        try:
            await crypto_db.stop()

        except Exception as exc:
            logger.debug("Matrix: could not close crypto DB: %s", exc)

    @staticmethod
    def _extract_server_ed25519(device_keys_obj: Any) -> Optional[str]:
        """Extract the ed25519 identity key from a DeviceKeys record.

        Args:
            device_keys_obj: Server-side device keys record exposing a ``keys``
                mapping of key id to key value.

        Returns:
            The value stored under an ``ed25519:`` key id, or ``None`` when the
            record carries no such key.
        """

        for kid, kval in (getattr(device_keys_obj, "keys", {}) or {}).items():
            if str(kid).startswith("ed25519:"):
                return str(kval)

        return None

    async def _reverify_keys_after_upload(self, client: Any, local_ed25519: str) -> bool:
        """Re-query the server after share_keys() and compare our ed25519 key.

        Device identity keys are immutable, so a mismatch means this
        installation is bound to a different device identity on the homeserver
        and can never verify.

        Args:
            client: Connected mautrix client.
            local_ed25519: This installation's local identity key.

        Returns:
            True when the server copy matches, or when there is no device id to
            check against, False on a mismatch or a failed query.
        """

        if not client.device_id or self._device_id_unverified:
            logger.warning("Matrix: skipping post-upload key verification —device_id not yet established")

            return True

        try:
            resp = await client.query_keys({client.mxid: [client.device_id]})

            dk = getattr(resp, "device_keys", {}) or {}

            ud = dk.get(str(client.mxid)) or {}

            dev = ud.get(str(client.device_id))

            if dev:
                server_ed = self._extract_server_ed25519(dev)

                if server_ed != local_ed25519:
                    logger.error(
                        "Matrix: device %s has immutable identity keys that "
                        "don't match this installation. Generate a new access "
                        "token with a fresh device.",
                        client.device_id,
                    )

                    return False

        except Exception as exc:
            logger.error("Matrix: post-upload key verification failed: %s", exc, exc_info=True)

            return False

        return True

    async def _verify_device_keys_on_server(self, client: Any, olm: Any) -> bool:
        """Verify our device keys are on the homeserver after loading crypto state.

        Handles three situations: keys missing from the server (re-upload them),
        keys that differ while the account is marked as shared (stale local
        crypto state, refuse E2EE and point the operator at the store file), and
        keys that differ while unshared (delete the stale server device, then
        re-upload).

        Args:
            client: Connected mautrix client.
            olm: Loaded OlmMachine.

        Returns:
            True when the server keys are valid or were re-uploaded successfully,
            False when verification fails and E2EE should be refused.
        """

        if not client.device_id or self._device_id_unverified:
            logger.warning("Matrix: skipping device key verification —device_id not yet established")

            return True

        try:
            resp = await client.query_keys({client.mxid: [client.device_id]})

        except Exception as exc:
            logger.error(
                "Matrix: cannot verify device keys on server: %s —refusing E2EE",
                exc,
                exc_info=True,
            )

            return False

        device_keys_map = getattr(resp, "device_keys", {}) or {}

        our_user_devices = device_keys_map.get(str(client.mxid)) or {}

        our_keys = our_user_devices.get(str(client.device_id))

        local_ed25519 = olm.account.identity_keys.get("ed25519")

        if not our_keys:
            logger.warning("Matrix: device keys missing from server —re-uploading")

            olm.account.shared = False

            try:
                await olm.share_keys()

            except Exception as exc:
                logger.error("Matrix: failed to re-upload device keys: %s", exc, exc_info=True)

                return False

            return await self._reverify_keys_after_upload(client, local_ed25519)

        server_ed25519 = self._extract_server_ed25519(our_keys)

        if server_ed25519 != local_ed25519:
            if olm.account.shared:
                logger.error(
                    "Matrix: server has different identity keys for device %s —local crypto state is stale. Delete %s and restart.",
                    client.device_id,
                    _CRYPTO_DB_PATH,
                )

                return False

            logger.warning(
                "Matrix: server has stale keys for device %s —attempting re-upload",
                client.device_id,
            )

            try:
                await client.api.request(
                    Method.DELETE,
                    MxPath.v3.devices[client.device_id],
                )

                logger.info("Matrix: deleted stale device %s from server", client.device_id)

            except Exception:
                pass

            try:
                await olm.share_keys()

            except Exception as exc:
                logger.error(
                    "Matrix: cannot upload device keys for %s: %s. Try generating a new access token to get a fresh device.",
                    client.device_id,
                    exc,
                    exc_info=True,
                )

                return False

            return await self._reverify_keys_after_upload(client, local_ed25519)

        return True

    async def _setup_e2ee(self, client: Any, api: Any) -> bool:
        """Create the OlmMachine, verify device keys and load cross-signing."""

        # Bring up E2EE when configured; failures degrade by E2EE mode.

        if self._encryption:
            makedirs(_STORE_DIR)

            if self._encryption:
                try:
                    # Drop the pickle-format crypto store, which the SQLite store
                    # supersedes, so no two stores can disagree about the keys.

                    legacy_pickle = _STORE_DIR / "crypto_store.pickle"

                    if legacy_pickle.exists():
                        logger.info("Matrix: removing legacy crypto_store.pickle (migrated to SQLite)")

                        remove(legacy_pickle)

                    crypto_db = Database.create(
                        f"sqlite:///{_CRYPTO_DB_PATH}",
                        upgrade_table=PgCryptoStore.upgrade_table,
                    )

                    await crypto_db.start()

                    self._crypto_db = crypto_db

                    _acct_id = self._user_id or "encre"

                    _pickle_key = f"{_acct_id}:{self._device_id or 'default'}"

                    crypto_store = PgCryptoStore(
                        account_id=_acct_id,
                        pickle_key=_pickle_key,
                        db=crypto_db,
                    )

                    await crypto_store.open()

                    if client.device_id:
                        await crypto_store.put_device_id(client.device_id)

                    crypto_state = _CryptoStateStore(client.state_store, self._joined_rooms)

                    olm = OlmMachine(client, crypto_store, crypto_state)

                    olm.share_keys_min_trust = TrustState.UNVERIFIED

                    olm.send_keys_min_trust = TrustState.UNVERIFIED

                    await olm.load()

                    if not await self._verify_device_keys_on_server(client, olm):
                        await self._close_crypto_db()

                        await api.session.close()

                        return False

                    try:
                        await olm.share_keys()

                    except Exception as exc:
                        exc_str = str(exc)

                        if "already exists" in exc_str:
                            logger.error(
                                "Matrix: device %s has stale one-time keys on the "
                                "server signed with a previous identity key. "
                                "Delete the device from the homeserver and restart, "
                                "or generate a new access token to get a fresh device ID.",
                                client.device_id,
                            )

                            await self._close_crypto_db()

                            await api.session.close()

                            return False

                        logger.warning("Matrix: share_keys() warning during startup: %s", exc)

                    recovery_key = os.getenv("MATRIX_RECOVERY_KEY", "").strip()

                    if recovery_key:
                        try:
                            await olm.verify_with_recovery_key(recovery_key)

                            logger.info("Matrix: cross-signing verified via recovery key")

                        except Exception as exc:
                            logger.warning("Matrix: recovery key verification failed: %s", exc)

                    else:
                        try:
                            own_xsign = await olm.get_own_cross_signing_public_keys()

                        except Exception as exc:
                            own_xsign = None

                            logger.warning("Matrix: cross-signing key lookup failed: %s", exc)

                        if own_xsign is None:
                            _, output_error = _get_matrix_recovery_key_output_target()

                            if output_error == "not_configured":
                                logger.warning(
                                    "Matrix: cross-signing keys are missing, but "
                                    "automatic bootstrap is skipped because "
                                    "MATRIX_RECOVERY_KEY_OUTPUT_FILE is not configured. "
                                    "Configure MATRIX_RECOVERY_KEY from your Matrix client "
                                    "or set MATRIX_RECOVERY_KEY_OUTPUT_FILE to write a new "
                                    "recovery key once with mode 0600."
                                )

                            elif output_error == "exists":
                                logger.warning(
                                    "Matrix: cross-signing keys are missing, but "
                                    "automatic bootstrap is skipped because "
                                    "MATRIX_RECOVERY_KEY_OUTPUT_FILE already exists and "
                                    "will not be overwritten."
                                )

                            elif output_error:
                                logger.warning(
                                    "Matrix: cross-signing keys are missing, but "
                                    "automatic bootstrap is skipped because "
                                    "MATRIX_RECOVERY_KEY_OUTPUT_FILE is not usable: %s",
                                    output_error,
                                )

                            else:
                                try:
                                    new_recovery_key = await olm.generate_recovery_key()

                                    _handle_generated_matrix_recovery_key(
                                        str(client.mxid),
                                        new_recovery_key,
                                    )

                                except Exception as exc:
                                    logger.warning(
                                        "Matrix: cross-signing bootstrap failed "
                                        "(non-fatal —Element will show 'not verified by its owner'): %s",
                                        exc,
                                    )

                    client.crypto = olm

                    logger.info(
                        "Matrix: E2EE enabled (store: %s%s)",
                        str(_CRYPTO_DB_PATH),
                        f", device_id={client.device_id}" if client.device_id else "",
                    )

                except Exception as exc:
                    await self._close_crypto_db()

                    if self._e2ee_mode == "optional":
                        logger.warning(
                            "Matrix: failed to create optional E2EE client; continuing without encrypted-room support: %s. %s",
                            exc,
                            _E2EE_INSTALL_HINT,
                        )

                        self._encryption = False

                    else:
                        logger.error(
                            "Matrix: failed to create E2EE client: %s. %s",
                            exc,
                            _E2EE_INSTALL_HINT,
                        )

                        await api.session.close()

                        return False

        return True
