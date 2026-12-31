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

__doc__ = """Cross-session telemetry replay into the strategy optimizer.

The optimizer starts every process cold: its per-tool success rates and
latency averages are rebuilt from zero on each launch, even though the
persisted telemetry JSONL already contains every tool outcome this machine
has recorded.  This module is the read side of that signal bus -- it warms
the optimizer from history so the very first suggest_strategy call reflects
cross-session evidence instead of re-learning it.

No second copy of the data is kept: replay feeds the in-memory optimizer
only.  Bounds keep startup fast; every failure degrades to skipping.
"""


import json
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger

logger = get_logger("encre.evolution")

__all__ = ["replay_telemetry_into"]

DEFAULT_MAX_SESSIONS = 5
DEFAULT_MAX_EVENTS = 2000


def replay_telemetry_into(
    optimizer: Any,
    *,
    max_sessions: int = DEFAULT_MAX_SESSIONS,
    max_events: int = DEFAULT_MAX_EVENTS,
    telemetry_dir: str | Path | None = None,
) -> dict[str, int]:
    """Replay persisted tool-call telemetry into *optimizer*.

    Args:
        optimizer: The strategy optimizer to warm.
        max_sessions: How many of the newest session JSONL files to read.
        max_events: Hard cap on replayed tool-call records.
        telemetry_dir: Override for the telemetry store prefix (tests).

    Returns:
        ``{"sessions": files_read, "events_replayed": records_fed}``.
    """
    from encre.kernel.services import get_store
    from encre.storage.keys import storage_key

    store = get_store()
    prefix = (
        str(telemetry_dir).replace("\\", "/").strip("/")
        if telemetry_dir is not None
        else storage_key("telemetry")
    )
    stats = {"sessions": 0, "events_replayed": 0}
    try:
        files = sorted(
            (
                entry
                for entry in store.list(prefix)
                if not entry.is_dir and entry.name.endswith(".jsonl")
            ),
            key=lambda entry: entry.mtime,
            reverse=True,
        )[: max(0, max_sessions)]
    except OSError:
        logger.debug("telemetry replay: cannot list %s", prefix, exc_info=True)
        return stats
    for entry in files:
        try:
            from encre.storage.io import read_jsonl_lines

            lines = read_jsonl_lines(entry.key)
        except Exception:
            logger.debug("telemetry replay: unreadable %s", entry.key, exc_info=True)
            continue
        stats["sessions"] += 1
        for line in lines:
            if stats["events_replayed"] >= max_events:
                return stats
            data = _decode(line)
            if data is None or data.get("event") != "tool_call":
                continue
            name = str(data.get("tool_name") or "").strip()
            if not name:
                continue
            try:
                optimizer.record_outcome(
                    tool_name=name,
                    params={},
                    success=bool(data.get("success", True)),
                    latency_ms=float(data.get("latency_ms", 0.0) or 0.0),
                )
            except Exception:
                logger.debug("telemetry replay: record failed", exc_info=True)
                continue
            stats["events_replayed"] += 1
    return stats


def _decode(line: str) -> dict[str, Any] | None:
    """Decode one JSONL line returned by the store (already decrypted)."""
    raw = line.strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None
    return None
