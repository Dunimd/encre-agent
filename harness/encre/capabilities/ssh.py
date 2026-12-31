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

__doc__ = """Native async SSH/SFTP service backed by :mod:`asyncssh`.

This is the canonical SSH implementation for Encre Agent.  Tool plugins (such
as ``ea-tool-ssh``) call it through :mod:`encre.pluginapi.ssh`; keeping the
transport in the harness means plugins never import a raw socket/SSH library
and every SSH entry point honours the same persisted settings from
:mod:`encre.config_store`.
"""


import asyncio
import os
import stat as stat_mod
from pathlib import Path
from typing import Any, Awaitable, Callable

from encre.logging_config import get_logger

logger = get_logger(__name__)

from encre.capabilities.fs import open_append  # noqa: F401 (re-exported; tests use module attribute)
from encre.capabilities import ssh_config as _ssh_config
from encre.capabilities.ssh_config import (
    ssh_config_hosts,
)
from encre.capabilities.ssh_fs import _local_tree_bytes
from encre.capabilities.ssh_error import SSHError
from encre.capabilities.ssh_scan import ssh_scan
from encre.capabilities.ssh_session import (
    _as_int,
    _close_conn,
    _connect,
    _known_host_id,  # noqa: F401 (re-exported; tests use module attribute)
    _known_host_keys,  # noqa: F401 (re-exported; tests use module attribute)
    _make_ssh_client,  # noqa: F401 (re-exported; tests use module attribute)
    _public_key_tokens,  # noqa: F401 (re-exported; tests use module attribute)
    _resolve_target,
    _run,
    _settings,  # noqa: F401 (re-exported; tests use module attribute)
    ssh_host_profiles,
    ssh_settings,
)

__all__ = [
    "SSHError",
    "ssh_config_hosts",
    "ssh_download",
    "ssh_exec",
    "ssh_host_profiles",
    "ssh_ls",
    "ssh_mkdir",
    "ssh_ping",
    "ssh_remove",
    "ssh_rename",
    "ssh_scan",
    "ssh_script",
    "ssh_settings",
    "ssh_stat",
    "ssh_upload",
]


async def ssh_exec(
    host: str,
    command: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Run a command on a remote host and return its exit status and output."""
    if not str(command or "").strip():
        raise SSHError("'command' is required for exec action.")
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    timeout = _as_int(timeout or target["command_timeout"], target["command_timeout"])
    conn = await _connect(target)
    try:
        return await _run(conn, str(command), timeout)
    finally:
        await _close_conn(conn)


async def ssh_script(
    host: str,
    content: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Execute a multi-line bash script remotely via ``bash -s``."""
    if not str(content or "").strip():
        raise SSHError("'content' is required for script action.")
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    timeout = _as_int(timeout or target["command_timeout"], target["command_timeout"])
    conn = await _connect(target)
    try:
        result = await _run(conn, "bash -s", timeout, input_data=f"set -e\n{content}\n")
        return {
            "exit_code": result["exit_code"],
            "output": result["stdout"] + (f"\n[stderr]\n{result['stderr']}" if result["stderr"] else ""),
        }
    finally:
        await _close_conn(conn)


async def ssh_ping(
    host: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Verify connectivity, authentication and remote command execution."""
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    timeout = _as_int(timeout or target["connect_timeout"] + 5, target["connect_timeout"] + 5)
    conn = await _connect(target)
    try:
        result = await _run(conn, "echo pong", timeout)
        if result["exit_code"] != 0 or "pong" not in result["stdout"]:
            raise SSHError(f"SSH connection to {host} failed: {result['stderr'][:300]}")
        return {
            "ok": True,
            "host": target["host"],
            "user": target["user"],
            "port": target["port"],
        }
    finally:
        await _close_conn(conn)


async def _run_sftp(
    target: dict[str, Any],
    timeout: int,
    label: str,
    operation: Callable[[Any], Awaitable[Any]],
) -> Any:
    conn = await _connect(target)
    try:

        async def _wrapped() -> Any:
            async with conn.start_sftp_client() as sftp:
                return await operation(sftp)

        try:
            return await asyncio.wait_for(_wrapped(), timeout=timeout)
        except TimeoutError as exc:
            raise SSHError(f"SSH {label} timed out after {timeout}s") from exc
        except SSHError:
            raise
        except Exception as exc:
            raise SSHError(f"SSH {label} failed: {exc}") from exc
    finally:
        await _close_conn(conn)


async def ssh_upload(
    host: str,
    local_path: str,
    remote_path: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Upload a local file or directory tree to the remote host over SFTP."""
    if not str(local_path or "") or not str(remote_path or ""):
        raise SSHError("'local_path' and 'remote_path' are required for upload.")
    source = Path(_ssh_config.expand_ssh_path(str(local_path)))
    if not source.exists():
        raise SSHError(f"Local path not found: {local_path}")
    is_dir = source.is_dir()
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    timeout = _as_int(timeout or target["transfer_timeout"], target["transfer_timeout"])

    async def _put(sftp: Any) -> None:
        await sftp.put(str(source), str(remote_path), recurse=is_dir)

    await _run_sftp(target, timeout, "upload", _put)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "local_path": str(source.resolve()),
        "remote_path": str(remote_path),
        "bytes": _local_tree_bytes(source),
        "is_dir": is_dir,
    }


async def ssh_download(
    host: str,
    remote_path: str,
    local_path: str = "",
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Download a remote file or directory tree to the local filesystem over SFTP."""
    if not str(remote_path or ""):
        raise SSHError("'remote_path' is required for download.")
    destination = Path(
        _ssh_config.expand_ssh_path(str(local_path) if str(local_path or "").strip() else os.path.basename(str(remote_path).rstrip("/")))
    )
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    timeout = _as_int(timeout or target["transfer_timeout"], target["transfer_timeout"])
    is_dir = False

    async def _get(sftp: Any) -> None:
        nonlocal is_dir
        try:
            attrs = await sftp.stat(str(remote_path))
            is_dir = stat_mod.S_ISDIR(int(getattr(attrs, "permissions", 0) or 0))
        except Exception:
            is_dir = False
        if str(destination.parent):
            destination.parent.mkdir(parents=True, exist_ok=True)
        await sftp.get(str(remote_path), str(destination), recurse=is_dir)

    await _run_sftp(target, timeout, "download", _get)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "local_path": str(destination.resolve()),
        "remote_path": str(remote_path),
        "bytes": _local_tree_bytes(destination),
        "is_dir": is_dir,
    }


def _target_for_sftp(
    host: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
) -> tuple[dict[str, Any], int]:
    target = _resolve_target(
        host,
        {
            "user": user,
            "port": port,
            "key_file": key_file,
            "password": password,
            "known_hosts_path": known_hosts_path,
        },
    )
    return target, target["transfer_timeout"]


async def ssh_ls(
    host: str,
    remote_path: str = ".",
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """List a remote directory over SFTP."""
    target, default_timeout = _target_for_sftp(
        host,
        user=user,
        port=port,
        key_file=key_file,
        password=password,
        known_hosts_path=known_hosts_path,
    )
    effective_timeout = _as_int(timeout or default_timeout, default_timeout)
    path = str(remote_path or ".")

    def _entry(item: Any) -> dict[str, Any]:
        attrs = getattr(item, "attrs", None)
        mode = int(getattr(attrs, "permissions", 0) or 0)
        return {
            "name": str(getattr(item, "filename", "")),
            "long_name": str(getattr(item, "longname", "") or ""),
            "size": int(getattr(attrs, "size", 0) or 0),
            "mtime": int(getattr(attrs, "mtime", 0) or 0),
            "permissions": stat_mod.filemode(mode),
            "is_dir": stat_mod.S_ISDIR(mode),
            "is_file": stat_mod.S_ISREG(mode),
            "is_symlink": stat_mod.S_ISLNK(mode),
        }

    async def _list(sftp: Any) -> list[dict[str, Any]]:
        entries = await sftp.readdir(path)
        return [_entry(item) for item in entries]

    entries = await _run_sftp(target, effective_timeout, "ls", _list)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "remote_path": path,
        "entries": entries,
    }


async def ssh_stat(
    host: str,
    remote_path: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Stat a remote path over SFTP; returns ``exists=False`` when missing."""
    if not str(remote_path or ""):
        raise SSHError("'remote_path' is required for stat action.")
    target, default_timeout = _target_for_sftp(
        host,
        user=user,
        port=port,
        key_file=key_file,
        password=password,
        known_hosts_path=known_hosts_path,
    )
    effective_timeout = _as_int(timeout or default_timeout, default_timeout)
    path = str(remote_path)

    async def _stat(sftp: Any) -> dict[str, Any] | None:
        if not await sftp.exists(path):
            return None
        attrs = await sftp.stat(path)
        mode = int(getattr(attrs, "permissions", 0) or 0)
        return {
            "size": int(getattr(attrs, "size", 0) or 0),
            "mtime": int(getattr(attrs, "mtime", 0) or 0),
            "atime": int(getattr(attrs, "atime", 0) or 0),
            "uid": int(getattr(attrs, "uid", 0) or 0),
            "gid": int(getattr(attrs, "gid", 0) or 0),
            "permissions": stat_mod.filemode(mode),
            "is_dir": stat_mod.S_ISDIR(mode),
            "is_file": stat_mod.S_ISREG(mode),
            "is_symlink": stat_mod.S_ISLNK(mode),
        }

    info = await _run_sftp(target, effective_timeout, "stat", _stat)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "remote_path": path,
        "exists": info is not None,
        "info": info,
    }


async def ssh_mkdir(
    host: str,
    remote_path: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Create a remote directory and missing parents over SFTP."""
    if not str(remote_path or ""):
        raise SSHError("'remote_path' is required for mkdir action.")
    target, default_timeout = _target_for_sftp(
        host,
        user=user,
        port=port,
        key_file=key_file,
        password=password,
        known_hosts_path=known_hosts_path,
    )
    effective_timeout = _as_int(timeout or default_timeout, default_timeout)
    path = str(remote_path)

    async def _mkdir(sftp: Any) -> None:
        await sftp.makedirs(path, exist_ok=True)

    await _run_sftp(target, effective_timeout, "mkdir", _mkdir)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "remote_path": path,
    }


async def ssh_remove(
    host: str,
    remote_path: str,
    *,
    recursive: bool = False,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Remove a remote file, or a directory tree when ``recursive=True``."""
    if not str(remote_path or ""):
        raise SSHError("'remote_path' is required for remove action.")
    target, default_timeout = _target_for_sftp(
        host,
        user=user,
        port=port,
        key_file=key_file,
        password=password,
        known_hosts_path=known_hosts_path,
    )
    effective_timeout = _as_int(timeout or default_timeout, default_timeout)
    path = str(remote_path)

    async def _remove(sftp: Any) -> None:
        if not await sftp.exists(path):
            raise SSHError(f"Remote path not found: {path}")
        attrs = await sftp.stat(path)
        is_dir = stat_mod.S_ISDIR(int(getattr(attrs, "permissions", 0) or 0))
        if is_dir:
            if not recursive:
                raise SSHError(f"Remote path is a directory: {path}; pass recursive=true to remove it.")
            await sftp.rmtree(path)
        else:
            await sftp.remove(path)

    await _run_sftp(target, effective_timeout, "remove", _remove)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "remote_path": path,
        "recursive": bool(recursive),
    }


async def ssh_rename(
    host: str,
    remote_path: str,
    new_path: str,
    *,
    user: str = "",
    port: int = 0,
    key_file: str = "",
    password: str = "",
    known_hosts_path: str = "",
    timeout: int = 0,
    **_unused: Any,
) -> dict[str, Any]:
    """Rename or move a remote path over SFTP."""
    if not str(remote_path or "") or not str(new_path or ""):
        raise SSHError("'remote_path' and 'new_path' are required for rename action.")
    target, default_timeout = _target_for_sftp(
        host,
        user=user,
        port=port,
        key_file=key_file,
        password=password,
        known_hosts_path=known_hosts_path,
    )
    effective_timeout = _as_int(timeout or default_timeout, default_timeout)
    source = str(remote_path)
    destination = str(new_path)

    async def _rename(sftp: Any) -> None:
        await sftp.rename(source, destination)

    await _run_sftp(target, effective_timeout, "rename", _rename)
    return {
        "ok": True,
        "host": target["host"],
        "user": target["user"],
        "remote_path": source,
        "new_path": destination,
    }
