#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""SSH / remote command and file-management tool.

This module exposes the single ``ssh`` Encre Agent tool.  The transport lives
in the harness (:mod:`encre.capabilities.ssh`, backed by ``asyncssh``); this
plugin only validates the tool call, forwards it through the sandbox-aware
:mod:`encre.pluginapi.ssh` facade, and formats the result.  Every call honours
the user's SSH settings (defaults, saved host profiles, host-key policy,
timeouts) from the canonical config store, and host aliases also fall back to
the local OpenSSH ``~/.ssh/config`` when not overridden by Encre profiles.
"""

import json
from typing import Any

from encre.pluginapi.ssh import (
    SSHError,
    ssh_config_hosts,
    ssh_download,
    ssh_exec,
    ssh_host_profiles,
    ssh_ls,
    ssh_mkdir,
    ssh_ping,
    ssh_remove,
    ssh_rename,
    ssh_scan,
    ssh_script,
    ssh_stat,
    ssh_upload,
)
from encre.pluginapi.tools import build_tool


def _connection_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {
        "user": str(kwargs.get("user") or ""),
        "port": kwargs.get("port") or 0,
        "key_file": str(kwargs.get("key_file") or ""),
        "password": str(kwargs.get("password") or ""),
        "known_hosts_path": str(kwargs.get("known_hosts_path") or ""),
    }


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


async def _ssh_execute(**kwargs: Any) -> str:
    """Dispatch one SSH tool action and return a JSON or text result."""
    action = str(kwargs.get("action") or "exec")
    host = str(kwargs.get("host") or "").strip()
    if action != "hosts" and not host:
        return "Error: 'host' is required."

    conn = _connection_kwargs(kwargs)
    timeout = int(kwargs.get("timeout") or 0)
    try:
        if action == "hosts":
            return _dump({
                "saved": ssh_host_profiles(),
                "local_config": ssh_config_hosts(),
            })

        if action == "exec":
            command = kwargs.get("command", "")
            if not command:
                return "Error: 'command' is required for exec action."
            result = await ssh_exec(host, str(command), timeout=timeout, **conn)
            return _dump({
                "exit_code": result["exit_code"],
                "stdout": result["stdout"].strip()
                + (f"\n[stderr]\n{result['stderr']}" if result.get("stderr") else ""),
            })

        if action == "upload":
            local_path = str(kwargs.get("local_path") or "")
            remote_path = str(kwargs.get("remote_path") or "")
            if not local_path or not remote_path:
                return "Error: 'local_path' and 'remote_path' are required for upload."
            result = await ssh_upload(host, local_path, remote_path, timeout=timeout, **conn)
            kind = "Directory" if result.get("is_dir") else "File"
            return (
                f"{kind} uploaded: {result['local_path']} -> "
                f"{result['user']}@{result['host']}:{result['remote_path']} "
                f"({result['bytes']} bytes)"
            )

        if action == "download":
            remote_path = str(kwargs.get("remote_path") or "")
            if not remote_path:
                return "Error: 'remote_path' is required for download."
            result = await ssh_download(
                host,
                remote_path,
                str(kwargs.get("local_path") or ""),
                timeout=timeout,
                **conn,
            )
            kind = "Directory" if result.get("is_dir") else "File"
            return (
                f"{kind} downloaded: {result['user']}@{result['host']}:{result['remote_path']} -> "
                f"{result['local_path']} ({result['bytes']} bytes)"
            )

        if action == "ping":
            result = await ssh_ping(host, timeout=timeout, **conn)
            return f"SSH connection to {result['user']}@{result['host']}:{result['port']} OK"

        if action == "script":
            content = kwargs.get("content", "")
            if not content:
                return "Error: 'content' is required for script action."
            result = await ssh_script(host, str(content), timeout=timeout, **conn)
            return _dump({"exit_code": result["exit_code"], "output": result["output"].strip()})

        if action == "ls":
            result = await ssh_ls(
                host,
                str(kwargs.get("remote_path") or "."),
                timeout=timeout,
                **conn,
            )
            return _dump(result)

        if action == "stat":
            remote_path = str(kwargs.get("remote_path") or "")
            if not remote_path:
                return "Error: 'remote_path' is required for stat action."
            result = await ssh_stat(host, remote_path, timeout=timeout, **conn)
            return _dump(result)

        if action == "mkdir":
            remote_path = str(kwargs.get("remote_path") or "")
            if not remote_path:
                return "Error: 'remote_path' is required for mkdir action."
            result = await ssh_mkdir(host, remote_path, timeout=timeout, **conn)
            return _dump(result)

        if action == "remove":
            remote_path = str(kwargs.get("remote_path") or "")
            if not remote_path:
                return "Error: 'remote_path' is required for remove action."
            result = await ssh_remove(
                host,
                remote_path,
                recursive=bool(kwargs.get("recursive")),
                timeout=timeout,
                **conn,
            )
            return _dump(result)

        if action == "rename":
            remote_path = str(kwargs.get("remote_path") or "")
            new_path = str(kwargs.get("new_path") or "")
            if not remote_path or not new_path:
                return "Error: 'remote_path' and 'new_path' are required for rename action."
            result = await ssh_rename(host, remote_path, new_path, timeout=timeout, **conn)
            return _dump(result)

        if action == "scan":
            result = await ssh_scan(
                host,
                port=int(kwargs.get("port") or 22),
                ports=str(kwargs.get("ports") or ""),
                timeout=timeout,
                concurrency=int(kwargs.get("concurrency") or 64),
                max_hosts=int(kwargs.get("max_hosts") or 1024),
            )
            return _dump(result)

        return (
            f"Error: Unknown action '{action}'. Available actions: exec, script, ping, "
            "upload, download, ls, stat, mkdir, remove, rename, scan, hosts."
        )
    except SSHError as exc:
        return f"Error: {exc}"
    except Exception as exc:
        return f"Error during SSH {action}: {exc}"


ssh_tool = build_tool(
    name="ssh",
    description=(
        "Run commands, execute scripts, transfer files/directories, manage remote paths "
        "over SFTP, and discover SSH hosts using Encre Agent's built-in asyncssh transport. "
        "Actions: `exec` run one command; `script` run a multi-line bash script; `ping` "
        "verify connectivity/auth; `upload`/`download` transfer files or recursive "
        "directories; `ls`/`stat`/`mkdir`/`remove`/`rename` manage remote paths; `scan` "
        "probe a host, CIDR, IP range or comma-separated targets for SSH banners; `hosts` "
        "list saved Encre profiles and local ~/.ssh/config aliases. "
        "Host defaults, saved host profiles, timeouts and host-key verification come "
        "from Settings -> SSH; `host` may be a hostname, IP, saved Encre profile alias, "
        "or a local ~/.ssh/config Host alias (precedence: per-call > Encre profile > "
        "~/.ssh/config > global defaults). "
        "Do NOT use this for interactive shells, port forwarding, or long-running daemons. "
        "Tips: prefer key-based auth via `key_file` over `password`; per-call arguments "
        "override saved defaults and profiles."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "exec",
                    "script",
                    "ping",
                    "upload",
                    "download",
                    "ls",
                    "stat",
                    "mkdir",
                    "remove",
                    "rename",
                    "scan",
                    "hosts",
                ],
                "description": "SSH operation: exec, script, ping, upload, download, ls, stat, mkdir, remove, rename, scan, or hosts.",
            },
            "host": {
                "type": "string",
                "description": "Remote host as hostname, FQDN, IP address, a saved Encre profile alias, or a local ~/.ssh/config Host alias. For scan, accepts a host, CIDR, IP range, or comma-separated targets. Not needed for hosts.",
            },
            "port": {
                "type": "integer",
                "description": "TCP port for SSH; overrides profile/config/settings default (22). For scan, default probe port when ports is absent.",
            },
            "ports": {
                "type": "string",
                "description": "Scan-only port list/ranges, e.g. '22' or '22,2222,8000-8010'.",
            },
            "user": {
                "type": "string",
                "description": "SSH login username; overrides profile, ~/.ssh/config, and settings default.",
            },
            "key_file": {
                "type": "string",
                "description": "Path to a private key file; overrides profile/config/default key.",
            },
            "password": {
                "type": "string",
                "description": "SSH password; prefer key-based authentication when possible.",
            },
            "known_hosts_path": {
                "type": "string",
                "description": "Per-call known_hosts file path; overrides profile and settings.",
            },
            "command": {
                "type": "string",
                "description": "Shell command string to execute remotely (exec).",
            },
            "local_path": {
                "type": "string",
                "description": "Local file/directory to upload, or download destination.",
            },
            "remote_path": {
                "type": "string",
                "description": "Remote destination (upload, mkdir, rename source), source (download/stat), or path to remove/list.",
            },
            "new_path": {
                "type": "string",
                "description": "New remote path for rename.",
            },
            "content": {
                "type": "string",
                "description": "Bash script body for script action.",
            },
            "recursive": {
                "type": "boolean",
                "description": "Allow recursive directory removal for remove; upload/download already recurse directories.",
            },
            "concurrency": {
                "type": "integer",
                "description": "Scan parallel probe limit (1-256, default 64).",
            },
            "max_hosts": {
                "type": "integer",
                "description": "Scan safety cap on expanded hosts (1-4096, default 1024).",
            },
            "timeout": {
                "type": "integer",
                "description": "Maximum runtime or probe timeout in seconds.",
            },
        },
        "required": ["action"],
    },
    execute=_ssh_execute,
    intents=["coding", "system", "general"],
    is_concurrency_safe=lambda data: data.get("action") in ("ping", "hosts", "scan", "ls", "stat"),
    is_destructive=True,
    category="infra",
    semantic_type="exec",
)
