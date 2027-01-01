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

__doc__ = """Terminal output decoding, truncation and JSON envelope helpers."""


from typing import Any

from encre.pluginapi.encoding import decode_bytes
from encre.pluginapi.system import mask_secrets
from encre.pluginapi.tools import dumps

__all__ = ["_decode", "_envelope", "_trunc"]


_BINARY_PROBE = 1024
_BINARY_THRESHOLD = 0.30


def _decode(value: Any) -> tuple[str, dict]:
    if value is None:
        return "", {"encoding": "utf-8", "binary": False, "output_bytes": 0}
    raw = value.encode("utf-8", errors="replace") if isinstance(value, str) else bytes(value)
    n = len(raw)
    if n == 0:
        return "", {"encoding": "utf-8", "binary": False, "output_bytes": 0}
    sample = raw[:_BINARY_PROBE]
    non_print = sum(1 for b in sample if b < 0x09 or (0x0E <= b <= 0x1F) or b == 0x7F)
    text = mask_secrets(decode_bytes(raw))
    return text, {"encoding": "utf-8", "binary": (non_print / max(1, len(sample))) > _BINARY_THRESHOLD, "output_bytes": n}


def _trunc(text: str, limit: int) -> tuple[str, bool, int]:
    if limit <= 0 or len(text) <= limit:
        return text, False, 0
    return text[:limit] + f"\n...(truncated, {len(text) - limit} chars omitted)", True, len(text) - limit


def _envelope(
    cmd: str,
    stdout: str,
    stderr: str,
    exit_code: int,
    cwd: str | None,
    elapsed_ms: int,
    sm: dict,
    em: dict,
    max_chars: int,
    interrupted: bool = False,
    timed_out: bool = False,
    isolation: str | None = None,
    enforcement: str | None = None,
) -> str:
    sc, st, ss = _trunc(stdout, max_chars)
    ec, et, es = _trunc(stderr, max_chars)
    cmd = mask_secrets(cmd)
    ok = exit_code == 0 and not timed_out
    if interrupted:
        summary = "command interrupted by user stop"
    elif timed_out:
        summary = f"command timed out after {elapsed_ms} ms and its shell was terminated"
    else:
        summary = "command succeeded" if ok else f"command exited with code {exit_code}"
    if st or et:
        summary += f" (output truncated: {ss + es} chars omitted)"
    if sm.get("binary") or em.get("binary"):
        summary += " [binary detected]"
    payload = {
        "success": ok,
        "exit_code": exit_code,
        "command": cmd,
        "cwd": cwd or "",
        "elapsed_ms": elapsed_ms,
        "stdout": sc,
        "stderr": ec,
        "stdout_truncated": st,
        "stderr_truncated": et,
        "stdout_bytes": sm.get("output_bytes", 0),
        "stderr_bytes": em.get("output_bytes", 0),
        "stdout_binary": sm.get("binary", False),
        "stderr_binary": em.get("binary", False),
        "interrupted": interrupted,
        "timed_out": timed_out,
        "summary": summary,
    }
    if isolation is not None:
        # Truthful isolation reporting: "none" means no OS confinement was
        # available on this execution path.
        payload["isolation"] = isolation
        if enforcement is None:
            enforcement = "full" if isolation not in ("", "none") else "partial"
    if enforcement is not None:
        payload["enforcement"] = enforcement
    return dumps(payload)
