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

"""Native async SSH/SFTP service backed by :mod:`asyncssh`.

This is the canonical SSH implementation for Encre Agent.  Tool plugins (such
as ``ea-tool-ssh``) call it through :mod:`encre.pluginapi.ssh`; keeping the
transport in the harness means plugins never import a raw socket/SSH library
and every SSH entry point honours the same persisted settings from
:mod:`encre.config_store`.
"""

from __future__ import annotations

import asyncio
import os
import stat as stat_mod
from pathlib import Path
from typing import Any, Awaitable, Callable

from encre.capabilities.fs import open_append
from encre.capabilities import ssh_config as _ssh_config
from encre.capabilities.ssh_fs import _local_tree_bytes
from encre.capabilities.ssh_error import SSHError
from encre.capabilities.ssh_scan import ssh_scan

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


def _local_ssh_config_path() -> Path:
    return Path.home() / ".ssh" / "config"


def _local_ssh_config_blocks() -> list[dict[str, Any]]:
    return _ssh_config._local_ssh_config_blocks(_local_ssh_config_path())


def _resolve_local_alias(alias: str, blocks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return _ssh_config._resolve_local_alias(alias, blocks, path=_local_ssh_config_path())


def ssh_config_hosts() -> dict[str, dict[str, Any]]:
    """Return literal Host aliases from the local OpenSSH ``~/.ssh/config``."""
    return _ssh_config.ssh_config_hosts(_local_ssh_config_path())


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
    local = _resolve_local_alias(alias)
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
        "key_file": os.path.expanduser(key_file) if key_file else "",
        "password": password,
        "known_hosts_path": os.path.expanduser(known_hosts),
        "host_key_policy": settings["host_key_policy"],
        "connect_timeout": settings["connect_timeout"],
        "command_timeout": settings["command_timeout"],
        "transfer_timeout": settings["transfer_timeout"],
    }


def _known_host_id(host: str, port: int) -> str:
    return host if port == 22 else f"[{host}]:{port}"


def _read_known_key(path: str, host_id: str) -> tuple[str, str] | None:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                parts = line.strip().split()
                if len(parts) < 3 or parts[0].startswith("#"):
                    continue
                if parts[0] == host_id:
                    return parts[1], parts[2]
    except OSError:
        return None
    return None


def _verify_host_key(conn: Any, target: dict[str, Any]) -> None:
    policy = target["host_key_policy"]
    if policy == "off":
        return
    key = conn.get_server_host_key()
    if key is None:
        raise SSHError("SSH server did not present a host key.")
    key_type = key.get_algorithm()
    exported = key.export_public_key()
    if isinstance(exported, bytes):
        exported = exported.decode("ascii", errors="replace")
    b64 = exported.strip().split()[-1]
    host_id = _known_host_id(target["host"], target["port"])
    known = _read_known_key(target["known_hosts_path"], host_id)
    if known is not None:
        if known != (key_type, b64):
            raise SSHError(f"Host key verification failed for {host_id}: key does not match known_hosts.")
        return
    if policy == "strict":
        raise SSHError(f"Host key verification failed for {host_id}: host is not in {target['known_hosts_path']}.")
    # accept-new: trust on first use and persist the pin through the fs seam
    # (hardlink refusal + device checks + confined to the known_hosts parent).
    path = Path(target["known_hosts_path"])
    try:
        with open_append(path, encoding="utf-8", roots=(str(path.parent),)) as handle:
            handle.write(f"{host_id} {key_type} {b64}\n")
    except OSError as exc:
        raise SSHError(f"Could not update known_hosts at {path}: {exc}") from exc


async def _connect(target: dict[str, Any]) -> Any:
    try:
        import asyncssh
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise SSHError("asyncssh is not installed; install encre-harness SSH dependencies.") from exc
    kwargs: dict[str, Any] = {
        "host": target["host"],
        "port": target["port"],
        "username": target["user"],
        "known_hosts": None,
        "connect_timeout": target["connect_timeout"],
        "login_timeout": target["connect_timeout"],
    }
    if target["password"]:
        kwargs["password"] = target["password"]
    if target["key_file"]:
        key_path = Path(target["key_file"])
        if not key_path.is_file():
            raise SSHError(f"SSH key file not found: {target['key_file']}")
        kwargs["client_keys"] = [str(key_path)]
    try:
        conn = await asyncssh.connect(**kwargs)
    except Exception as exc:
        raise SSHError(str(exc) or exc.__class__.__name__) from exc
    try:
        _verify_host_key(conn, target)
    except Exception:
        conn.close()
        await conn.wait_closed()
        raise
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
        conn.close()
        await conn.wait_closed()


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
        conn.close()
        await conn.wait_closed()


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
        conn.close()
        await conn.wait_closed()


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
        conn.close()
        await conn.wait_closed()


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
    source = Path(os.path.expanduser(str(local_path)))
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
        os.path.expanduser(str(local_path) if str(local_path or "").strip() else os.path.basename(str(remote_path).rstrip("/")))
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
