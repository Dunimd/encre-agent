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

__doc__ = """TCP endpoint and SSH banner scanning for the SSH capability."""


import asyncio
import contextlib
import ipaddress
from typing import Any

from encre.capabilities.ssh_error import SSHError


def _expand_scan_targets(raw: str, max_hosts: int) -> list[str]:
    parts = [p.strip() for p in str(raw or "").split(",") if p.strip()]
    if not parts:
        raise SSHError("'host' is required for scan action.")
    hosts: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        if value not in seen:
            seen.add(value)
            hosts.append(value)
            if len(hosts) > max_hosts:
                raise SSHError(f"Scan target expands to more than {max_hosts} hosts; narrow the range.")

    for token in parts:
        if "/" in token:
            try:
                network = ipaddress.ip_network(token, strict=False)
            except ValueError as exc:
                raise SSHError(f"Invalid CIDR target: {token}") from exc
            if network.num_addresses == 1:
                add(str(network.network_address))
            else:
                for address in network.hosts():
                    add(str(address))
            continue
        if "-" in token and token.count(".") == 6:
            start_text, end_text = token.split("-", 1)
            try:
                start = ipaddress.ip_address(start_text)
                end = ipaddress.ip_address(end_text)
            except ValueError as exc:
                raise SSHError(f"Invalid IP range target: {token}") from exc
            if start.version != end.version or int(end) < int(start):
                raise SSHError(f"Invalid IP range target: {token}")
            for number in range(int(start), int(end) + 1):
                add(str(ipaddress.ip_address(number)))
            continue
        add(token)
    return hosts


def _parse_scan_ports(port: int, ports: str) -> list[int]:
    values: list[int] = []
    raw = str(ports or "").strip()
    if raw:
        for chunk in raw.split(","):
            piece = chunk.strip()
            if not piece:
                continue
            try:
                if "-" in piece:
                    start_text, end_text = piece.split("-", 1)
                    start = int(start_text)
                    end = int(end_text)
                    if start > end:
                        raise ValueError
                    values.extend(range(start, end + 1))
                else:
                    values.append(int(piece))
            except ValueError as exc:
                raise SSHError(f"Invalid port specification: {piece}") from exc
    else:
        values.append(int(port or 22))
    cleaned: list[int] = []
    for value in values:
        if value < 1 or value > 65535:
            raise SSHError(f"Port out of range: {value}")
        if value not in cleaned:
            cleaned.append(value)
    if len(cleaned) > 64:
        raise SSHError("Scan supports at most 64 ports per call.")
    return cleaned


async def ssh_scan(
    host: str,
    *,
    port: int = 22,
    ports: str = "",
    timeout: int = 0,
    concurrency: int = 64,
    max_hosts: int = 1024,
    **_unused: Any,
) -> dict[str, Any]:
    """Probe hosts/ports for open TCP endpoints and SSH banners."""
    max_hosts = max(1, min(4096, int(max_hosts or 1024)))
    targets = _expand_scan_targets(host, max_hosts)
    port_list = _parse_scan_ports(port, ports)
    probe_timeout = max(0.2, min(10.0, float(timeout or 2)))
    workers = max(1, min(256, int(concurrency or 64)))
    found: list[dict[str, Any]] = []
    endpoints = ((item, p) for item in targets for p in port_list)

    async def probe(target_host: str, target_port: int) -> None:
        writer = None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(target_host, target_port),
                timeout=probe_timeout,
            )
            banner = ""
            try:
                raw_line = await asyncio.wait_for(reader.readline(), timeout=probe_timeout)
                banner = raw_line[:512].decode("utf-8", errors="replace").strip()
            except Exception:
                banner = ""
            found.append(
                {
                    "host": target_host,
                    "port": target_port,
                    "banner": banner,
                    "ssh": banner.startswith("SSH-"),
                }
            )
        except Exception:
            return
        finally:
            if writer is not None:
                with contextlib.suppress(Exception):
                    writer.close()
                    await writer.wait_closed()

    async def worker() -> None:
        for target_host, target_port in endpoints:
            await probe(target_host, target_port)

    worker_count = min(workers, len(targets) * len(port_list))
    await asyncio.gather(*(worker() for _ in range(max(1, worker_count))))
    found.sort(key=lambda entry: (entry["host"], entry["port"]))
    return {
        "ok": True,
        "target": str(host),
        "scanned_hosts": len(targets),
        "scanned_endpoints": len(targets) * len(port_list),
        "ports": port_list,
        "found": found,
    }
