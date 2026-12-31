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

__doc__ = """SSH target resolution, host-key verification and connection primitives.

Separated from :mod:`encre.capabilities.ssh` so connection setup and the
public exec/SFTP operations each live in a focused module; ``ssh`` re-exports
these names to keep its historical module surface.
"""


import asyncio
import os
import stat as stat_mod
from pathlib import Path
from typing import Any

from encre.capabilities import ssh_config as _ssh_config
from encre.capabilities.fs import open_append
from encre.capabilities.ssh_error import SSHError
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "_as_int",
    "_close_conn",
    "_connect",
    "_known_host_id",
    "_known_host_keys",
    "_make_ssh_client",
    "_public_key_tokens",
    "_resolve_target",
    "_run",
    "_settings",
    "ssh_host_profiles",
    "ssh_settings",
]


def _settings() -> dict[str, Any]:
    from encre import config_store

    try:
        raw = config_store.load_config()
    except Exception:
        raw = {}
    return raw if isinstance(raw, dict) else {}


def _as_int(value: Any, default: int, *, minimum: int = 1, maximum: int = 86400) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def ssh_settings() -> dict[str, Any]:
    """Return the effective, non-secret SSH defaults from the config store."""
    from encre import config_store

    raw = _settings()
    defaults = config_store.SSH_SETTING_DEFAULTS
    policy = str(raw.get("ssh_host_key_policy", defaults["ssh_host_key_policy"]) or "").strip().lower()
    if policy not in ("strict", "accept-new", "off"):
        policy = defaults["ssh_host_key_policy"]
    hosts = raw.get("ssh_hosts")
    return {
        "default_user": (str(raw.get("ssh_default_user", defaults["ssh_default_user"]) or "").strip() or defaults["ssh_default_user"]),
        "default_port": _as_int(
            raw.get("ssh_default_port", defaults["ssh_default_port"]),
            defaults["ssh_default_port"],
            maximum=65535,
        ),
        "connect_timeout": _as_int(
            raw.get("ssh_connect_timeout", defaults["ssh_connect_timeout"]),
            defaults["ssh_connect_timeout"],
        ),
        "command_timeout": _as_int(
            raw.get("ssh_command_timeout", defaults["ssh_command_timeout"]),
            defaults["ssh_command_timeout"],
        ),
        "transfer_timeout": _as_int(
            raw.get("ssh_transfer_timeout", defaults["ssh_transfer_timeout"]),
            defaults["ssh_transfer_timeout"],
        ),
        "host_key_policy": policy,
        "known_hosts_path": str(raw.get("ssh_known_hosts_path", defaults["ssh_known_hosts_path"]) or "").strip(),
        "default_key_path": str(raw.get("ssh_default_key_path", defaults["ssh_default_key_path"]) or "").strip(),
        "hosts": hosts if isinstance(hosts, dict) else dict(defaults["ssh_hosts"]),
    }


def ssh_host_profiles() -> dict[str, dict[str, Any]]:
    """Return saved host aliases without credential fields."""
    profiles: dict[str, dict[str, Any]] = {}
    for alias, entry in ssh_settings()["hosts"].items():
        if not isinstance(entry, dict):
            continue
        profiles[str(alias)] = {k: v for k, v in entry.items() if k in ("host", "port", "user", "key_file", "known_hosts_path")}
    return profiles


def _resolve_target(host: str, opts: dict[str, Any]) -> dict[str, Any]:
    settings = ssh_settings()
    alias = str(host or "").strip()
    if not alias:
        raise SSHError("'host' is required.")
    merged: dict[str, Any] = {}
    local = _ssh_config._resolve_local_alias(alias)
    if local:
        merged.update(local)
    profile = settings["hosts"].get(alias)
    if isinstance(profile, dict):
        merged.update(profile)
    for key in ("host", "user", "port", "key_file", "password", "known_hosts_path"):
        value = opts.get(key)
        if value is None or value == "":
            continue
        if key == "port":
            try:
                port_override = int(value)
            except (TypeError, ValueError):
                continue
            if port_override <= 0:
                continue
            merged[key] = port_override
            continue
        if isinstance(value, str) and not value.strip():
            continue
        merged[key] = value
    target_host = str(merged.get("host") or alias).strip()
    user = str(merged.get("user") or settings["default_user"]).strip()
    port = _as_int(merged.get("port") or settings["default_port"], settings["default_port"], maximum=65535)
    key_file = str(merged.get("key_file") or settings["default_key_path"]).strip()
    password = str(merged.get("password") or "")
    known_hosts = str(merged.get("known_hosts_path") or settings["known_hosts_path"]).strip()
    if not known_hosts:
        known_hosts = str(Path.home() / ".ssh" / "known_hosts")
    return {
        "host": target_host,
        "alias": alias,
        "user": user,
        "port": port,
        "key_file": _ssh_config.expand_ssh_path(key_file) if key_file else "",
        "password": password,
        "known_hosts_path": _ssh_config.expand_ssh_path(known_hosts),
        "host_key_policy": settings["host_key_policy"],
        "connect_timeout": settings["connect_timeout"],
        "command_timeout": settings["command_timeout"],
        "transfer_timeout": settings["transfer_timeout"],
    }


def _known_host_id(host: str, port: int) -> str:
    return host if port == 22 else f"[{host}]:{port}"


def _public_key_tokens(key: Any) -> tuple[str, str]:
    try:
        exported = key.export_public_key()
    except Exception as exc:
        raise SSHError(f"Invalid SSH host key: {exc}") from exc
    if isinstance(exported, bytes):
        exported = exported.decode("ascii", errors="replace")
    parts = str(exported).strip().split()
    if len(parts) < 2:
        raise SSHError("SSH host key could not be encoded.")
    return parts[0], parts[1]


def _known_host_keys(path: str, host: str, port: int) -> tuple[list[str], list[str]]:
    target = Path(path)
    if not target.exists():
        return [], []
    from asyncssh.known_hosts import match_known_hosts

    try:
        matched = match_known_hosts(str(target), host, host, port)
    except Exception as exc:
        raise SSHError(f"Could not read known_hosts at {target}: {exc}") from exc
    known_keys = list(matched[0]) if matched else []
    revoked_keys = list(matched[2]) if len(matched) > 2 else []
    known: list[str] = []
    revoked: list[str] = []
    for entry in known_keys:
        alg, b64 = _public_key_tokens(entry)
        known.append(f"{alg} {b64}")
    for entry in revoked_keys:
        alg, b64 = _public_key_tokens(entry)
        revoked.append(f"{alg} {b64}")
    return known, revoked


def _make_ssh_client(target: dict[str, Any]) -> Any:
    import asyncssh

    class _EncreSSHClient(asyncssh.SSHClient):
        def __init__(self) -> None:
            super().__init__()
            self.error = ""
            self.pending_pin = ""
            self._verified = False
            self._accepted_key = ""

        def validate_host_public_key(self, host: str, addr: str, port: int, key: Any) -> bool:
            policy = target["host_key_policy"]
            if policy == "off":
                self._verified = True
                return True
            host_id = _known_host_id(target["host"], target["port"])
            try:
                alg, b64 = _public_key_tokens(key)
            except SSHError as exc:
                self.error = str(exc)
                return False
            presented = f"{alg} {b64}"
            if self._verified:
                if presented == self._accepted_key:
                    return True
                self.error = f"Host key verification failed for {host_id}: server presented a different key."
                return False
            try:
                known, revoked = _known_host_keys(
                    target["known_hosts_path"], target["host"], target["port"]
                )
            except SSHError as exc:
                self.error = str(exc)
                return False
            if presented in revoked:
                self.error = (
                    f"Host key verification failed for {host_id}: key is revoked in "
                    f"{target['known_hosts_path']}."
                )
                return False
            if known:
                if presented in known:
                    self._verified = True
                    self._accepted_key = presented
                    return True
                self.error = f"Host key verification failed for {host_id}: key does not match known_hosts."
                return False
            if revoked:
                self.error = (
                    f"Host key verification failed for {host_id}: key is revoked in "
                    f"{target['known_hosts_path']}."
                )
                return False
            if policy == "strict":
                self.error = (
                    f"Host key verification failed for {host_id}: host is not in "
                    f"{target['known_hosts_path']}."
                )
                return False
            # accept-new: allow the handshake to continue; the pin is written only
            # after asyncssh proves key possession and authentication succeeds.
            self._verified = True
            self._accepted_key = presented
            self.pending_pin = f"{host_id} {alg} {b64}\n"
            return True

    return _EncreSSHClient()


async def _close_conn(conn: Any) -> None:
    if conn is None:
        return
    try:
        conn.close()
    except Exception as exc:  # pragma: no cover - best-effort transport cleanup
        logger.debug("close failed: %s", exc)
    try:
        await asyncio.wait_for(conn.wait_closed(), timeout=5)
    except Exception as exc:  # pragma: no cover - best-effort transport cleanup
        logger.debug("wait_closed failed: %s", exc)


async def _connect(target: dict[str, Any]) -> Any:
    import asyncssh

    kwargs: dict[str, Any] = {
        "host": target["host"],
        "port": target["port"],
        "username": target["user"],
        # An empty matcher keeps asyncssh's trusted set non-None so our
        # client's validate_host_public_key callback runs during the handshake
        # (asyncssh skips it entirely when known_hosts is None).
        "known_hosts": lambda host, addr, port: ([], [], []),
        "connect_timeout": target["connect_timeout"],
        "login_timeout": target["connect_timeout"],
        "keepalive_interval": 30,
        "keepalive_count_max": 3,
    }
    if target["password"]:
        kwargs["password"] = target["password"]
    if target["key_file"]:
        key_path = Path(target["key_file"])
        if not key_path.is_file():
            raise SSHError(f"SSH key file not found: {target['key_file']}")
        if os.name != "nt":
            try:
                mode = stat_mod.S_IMODE(key_path.stat().st_mode)
            except OSError as exc:
                raise SSHError(f"Could not inspect SSH key file {target['key_file']}: {exc}") from exc
            if mode & 0o077:
                raise SSHError(
                    f"SSH key file permissions are too open: {target['key_file']} (use chmod 600)."
                )
        kwargs["client_keys"] = [str(key_path)]
    client = _make_ssh_client(target)
    kwargs["client_factory"] = lambda: client
    connect_timeout = _as_int(target["connect_timeout"], 15, maximum=3600)
    overall_timeout = connect_timeout * 2 + 5
    try:
        conn = await asyncio.wait_for(asyncssh.connect(**kwargs), timeout=overall_timeout)
    except TimeoutError as exc:
        raise SSHError(f"SSH connection timed out after {overall_timeout}s") from exc
    except Exception as exc:
        if client.error:
            raise SSHError(client.error) from exc
        raise SSHError(str(exc) or exc.__class__.__name__) from exc
    if client.pending_pin:
        path = Path(target["known_hosts_path"])
        try:
            with open_append(path, encoding="utf-8", roots=(str(path.parent),)) as handle:
                handle.write(client.pending_pin)
        except OSError as exc:
            await _close_conn(conn)
            raise SSHError(f"Could not update known_hosts at {path}: {exc}") from exc
    return conn


async def _run(conn: Any, command: str, timeout: int, *, input_data: str | None = None) -> dict[str, Any]:
    try:
        result = await asyncio.wait_for(
            conn.run(command, input=input_data, check=False),
            timeout=timeout,
        )
    except TimeoutError as exc:
        raise SSHError(f"Remote command timed out after {timeout}s") from exc
    except Exception as exc:
        raise SSHError(str(exc) or exc.__class__.__name__) from exc
    stdout = result.stdout if isinstance(result.stdout, str) else (result.stdout or b"").decode("utf-8", errors="replace")
    stderr = result.stderr if isinstance(result.stderr, str) else (result.stderr or b"").decode("utf-8", errors="replace")
    return {
        "exit_code": int(result.exit_status or 0),
        "stdout": str(stdout),
        "stderr": str(stderr),
    }
