#!/usr/bin/env python3

# Copyright (c) 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

from __future__ import annotations

__doc__ = """Session replay player.

Reads a session's encrypted telemetry JSONL log, decrypts each line, and
exposes a cursor-based interface for scrubbing through the recorded event
stream (``step_forward`` / ``step_backward`` / ``jump_to_turn``).  Used by
the observability layer to reconstruct what an agent did during a past
session -- for debugging, audit, and cost/token review.

The JSONL is written by :class:`encre.telemetry.EncreTelemetry`: one event
per line, each line encrypted via ``encre.crypto.encrypt`` (with a plaintext
fallback when encryption fails).  Events are timestamped; the player sorts
by timestamp on load so out-of-order writes (e.g. from concurrent tool
prefetch) still produce a linear timeline.

The second half of this module (:func:`replay_session`) rebuilds a session's
*state* summary from the append-only state ledger
(:class:`encre.events.EventSourcedBus`) -- the same stream the loop state
machine, ``StateManager``, checkpoints and rollback write to -- rather than
from a second private state file.
"""


import argparse
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger

logger = get_logger("encre.replay")


@dataclass
class ReplayEvent:
    """A single decrypted telemetry event for replay."""

    index: int
    event_type: str
    data: dict[str, Any]
    timestamp: float = 0.0
    turn_number: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "event_type": self.event_type,
            "data": self.data,
            "timestamp": self.timestamp,
            "turn_number": self.turn_number,
        }


class ReplayPlayer:
    """Cursor-based player over a session's encrypted telemetry log."""

    def __init__(self, session_id: str, telemetry_dir: str | None = None) -> None:
        self.session_id = session_id
        self._telemetry_dir = telemetry_dir or self._default_telemetry_dir()
        self.events: list[ReplayEvent] = []
        self._cursor = -1
        self._load()

    @staticmethod
    def _default_telemetry_dir() -> str:
        # Telemetry belongs with the rest of the session data; the host store
        # maps the logical ``telemetry`` namespace to its concrete location.
        return "telemetry"

    def _jsonl_path(self) -> str:
        from encre.storage.keys import storage_key

        base = Path(self._telemetry_dir)
        if base.is_absolute():
            return str(base / f"{self.session_id}.jsonl")
        return storage_key(self._telemetry_dir, f"{self.session_id}.jsonl")

    def _load(self) -> None:
        path = self._jsonl_path()
        from encre.storage.io import read_jsonl_lines

        lines = read_jsonl_lines(path)
        if not lines:
            logger.warning("No telemetry log found at %s", path)
            return
        events = []
        for idx, line in enumerate(lines):
            if not line.strip():
                continue
            data = self._parse_line(line)
            if data is not None:
                events.append(self._build_event(idx, data))
        # Stable sort by timestamp preserves write order for equal timestamps.
        events.sort(key=lambda e: (e.timestamp, e.index))
        self.events = events
        self._cursor = -1

    @staticmethod
    def _parse_line(line: str) -> dict[str, Any] | None:
        try:
            return json.loads(line)
        except Exception:
            return None

    @staticmethod
    def _build_event(index: int, data: dict[str, Any]) -> ReplayEvent:
        evt_type = str(data.get("type") or data.get("event") or "unknown")
        ts = float(data.get("timestamp") or data.get("ts") or 0.0)
        turn = int(data.get("turn") or data.get("turn_number") or 0)
        # tool_call / retry events aren't turn-scoped in the log; leave 0.
        if evt_type != "turn":
            turn = 0
        return ReplayEvent(
            index=index, event_type=evt_type, data=data, timestamp=ts, turn_number=turn
        )

    # -------------------------------------------------------------------------
    # navigation
    # -------------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self.events)

    @property
    def cursor(self) -> int:
        return self._cursor

    def current(self) -> ReplayEvent | None:
        if 0 <= self._cursor < len(self.events):
            return self.events[self._cursor]
        return None

    def step_forward(self) -> ReplayEvent | None:
        if self._cursor + 1 >= len(self.events):
            # Already at or past the last event: clamp to last, signal end.
            if self.events:
                self._cursor = len(self.events) - 1
            return None
        self._cursor += 1
        return self.events[self._cursor]

    def step_backward(self) -> ReplayEvent | None:
        if self._cursor <= 0:
            return None
        self._cursor -= 1
        return self.events[self._cursor]

    def jump_to_index(self, index: int) -> ReplayEvent | None:
        if not self.events or index < 0 or index >= len(self.events):
            return None
        self._cursor = index
        return self.events[self._cursor]

    def jump_to_turn(self, turn_number: int) -> ReplayEvent | None:
        if turn_number <= 0:
            self._cursor = -1
            return None
        for ev in self.events:
            if ev.event_type == "turn" and ev.turn_number == turn_number:
                self._cursor = ev.index if 0 <= ev.index < len(self.events) else self.events.index(ev)
                return self.events[self._cursor]
        return None

    def reset(self) -> None:
        self._cursor = -1

    # -------------------------------------------------------------------------
    # views
    # -------------------------------------------------------------------------

    def event_stream(self) -> list[ReplayEvent]:
        return list(self.events)

    def turn_boundaries(self) -> list[int]:
        """Return the event indexes where a new turn begins."""
        boundaries = []
        for i, ev in enumerate(self.events):
            if ev.event_type == "turn":
                boundaries.append(i)
        return boundaries

    def summary(self) -> dict[str, Any]:
        turn_events = [ev for ev in self.events if ev.event_type == "turn"]
        return {
            "session_id": self.session_id,
            "total_events": len(self.events),
            "turns": len(turn_events),
            "first_timestamp": self.events[0].timestamp if self.events else None,
            "last_timestamp": self.events[-1].timestamp if self.events else None,
        }


# ---------------------------------------------------------------------------
# Session state-ledger replay (the same EventSourcedBus ledger the loop,
# StateManager, checkpoints and rollback write to; distinct from the encrypted
# telemetry log played back by ``ReplayPlayer`` above)
# ---------------------------------------------------------------------------

#: Event kinds that carry a runtime state transition.
_STATE_EVENT_TYPES = frozenset({"state", "state_recovered"})


@dataclass
class ReplayResult:
    """Reconstructed session view over one state ledger."""

    session_id: str
    final_state: str = "idle"
    state_timeline: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results_index: dict[str, Any] = field(default_factory=dict)
    messages_summary: list[dict[str, Any]] = field(default_factory=list)
    permission_decisions: list[dict[str, Any]] = field(default_factory=list)
    undo_events: list[dict[str, Any]] = field(default_factory=list)
    rollbacks: list[dict[str, Any]] = field(default_factory=list)
    ended: dict[str, Any] | None = None
    integrity: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "final_state": self.final_state,
            "state_timeline": self.state_timeline,
            "tool_calls": self.tool_calls,
            "tool_results_index": self.tool_results_index,
            "messages_summary": self.messages_summary,
            "permission_decisions": self.permission_decisions,
            "undo_events": self.undo_events,
            "rollbacks": self.rollbacks,
            "ended": self.ended,
            "integrity": self.integrity,
        }


def _ledger_path(session_id: str) -> str:
    """Resolve the session's state ledger logical key.

    This is the same key :meth:`encre.loop.wiring._LoopWiringMixin.
    _event_ledger_path` resolves for the loop's ``EventSourcedBus``.
    """
    from encre.storage.keys import storage_key

    return storage_key("telemetry", "events", f"{session_id or 'global'}.jsonl")


def _iso(ts: Any) -> str:
    """Convert a ledger's float timestamp to an ISO8601 UTC string."""
    try:
        return datetime.fromtimestamp(float(ts), UTC).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def replay_session(
    session_id: str,
    *,
    target_seq: int | None = None,
) -> ReplayResult:
    """Rebuild a session summary from its append-only state ledger.

    Reads the session's :class:`~encre.events.EventSourcedBus` ledger -- the
    same stream the loop state machine, StateManager, checkpoints and rollback
    write to -- and derives a structured replay view.

    Args:
        session_id: The session id whose ledger is under ``<data_dir>/events``.
        target_seq: When given, only events with ``seq <= target_seq`` are
            replayed (inclusive truncation); ``None`` replays everything.

    Returns:
        A :class:`ReplayResult` with the final state, state timeline,
        tool-call index, message (steering inbox) summary, permission
        decisions, undo/rollback events, terminal attribution and integrity
        stats.
    """
    from encre.events import EventSourcedBus

    bus = EventSourcedBus("replay", ledger_path=_ledger_path(session_id))
    events = bus.replay(session_id)
    if target_seq is not None:
        events = [event for event in events if event.seq <= target_seq]
    result = ReplayResult(session_id=session_id)
    result.integrity = {
        "total_lines": len(events),
        "corrupted_lines": 0,
        "last_seq": events[-1].seq if events else 0,
    }
    by_tool_seqs: dict[str, list[int]] = {}
    for event in events:
        etype = event.kind
        seq = event.seq
        ts = _iso(event.ts)
        payload = event.payload if isinstance(event.payload, dict) else {}
        if etype in _STATE_EVENT_TYPES:
            result.state_timeline.append({
                "seq": seq,
                "ts": ts,
                "from": str(payload.get("from", "")),
                "to": str(payload.get("to", "")),
            })
            result.final_state = str(payload.get("to") or payload.get("from") or "") \
                or result.final_state
        elif etype in ("tool_executed", "tool_call"):
            # The kernel emits ``tool_call`` (tool_name/latency/tokens);
            # rollback writes ``tool_executed``. Both are one logical call.
            entry = {
                "seq": seq,
                "ts": ts,
                "tool": str(payload.get("tool") or payload.get("tool_name") or ""),
                "path": str(payload.get("path", "")),
                "action": str(payload.get("action", "")),
                "undo_seq": payload.get("undo_seq"),
                "success": bool(payload.get("success", True)),
            }
            result.tool_calls.append(entry)
            # Result-reference index: prefer an explicit call id when the
            # payload carries one, otherwise list tool-call sequences
            # grouped by tool name.
            call_id = payload.get("tool_call_id") or payload.get("id")
            if call_id:
                result.tool_results_index[str(call_id)] = {
                    "seq": seq,
                    "ts": ts,
                    "tool": entry["tool"],
                }
            elif entry["tool"]:
                by_tool_seqs.setdefault(entry["tool"], []).append(seq)
        elif etype in ("inbox_enqueue", "inbox_drain"):
            result.messages_summary.append({
                "seq": seq,
                "ts": ts,
                "event": etype,
                "count": payload.get("count", 1),
                "source": str(payload.get("source", "")),
            })
        elif etype == "permission_decision":
            result.permission_decisions.append({
                "seq": seq,
                "ts": ts,
                "tool": str(payload.get("tool", "")),
                "effect": str(payload.get("effect", "")),
                "source": str(payload.get("source", "")),
            })
        elif etype in ("undo_executed", "undo_empty"):
            entry = {"seq": seq, "ts": ts, "event": etype}
            if etype == "undo_executed":
                entry.update({
                    "tool": str(payload.get("tool", "")),
                    "path": str(payload.get("path", "")),
                    "action": str(payload.get("action", "")),
                    "undone": bool(payload.get("undone", False)),
                })
            result.undo_events.append(entry)
        elif etype in (
            "rollback_to",
            "checkpoint_rolled_back",
            "rollback_commit",
            "rollback_checkout",
        ):
            result.rollbacks.append({"seq": seq, "ts": ts, "event": etype, **payload})
        elif etype == "session_ended":
            result.ended = {"seq": seq, "ts": ts, **payload}
    if by_tool_seqs:
        result.tool_results_index["by_tool"] = by_tool_seqs
    if not result.final_state:
        result.final_state = "idle"
    return result


def _print_human(result: ReplayResult) -> None:
    """Print a human-readable replay summary."""
    integrity = result.integrity
    print(f"Session   : {result.session_id}")
    print(f"Events    : integrity={integrity}")
    print(f"Final state: {result.final_state}")
    if result.ended:
        print(f"Ended     : {result.ended.get('reason', '')} -- "
              f"{result.ended.get('detail', '')}")
    print(f"State transitions ({len(result.state_timeline)}):")
    for entry in result.state_timeline:
        print(f"  #{entry['seq']} {entry['ts']} {entry['from']} -> {entry['to']}")
    print(f"Tool executions ({len(result.tool_calls)}):")
    for entry in result.tool_calls:
        print(f"  #{entry['seq']} {entry['ts']} {entry['tool']} "
              f"undo_seq={entry['undo_seq']} success={entry['success']}")
    if result.tool_results_index:
        print(f"Tool results index: {result.tool_results_index}")
    print(f"Messages (steering inbox) ({len(result.messages_summary)}):")
    for entry in result.messages_summary:
        print(f"  #{entry['seq']} {entry['ts']} {entry['event']} "
              f"count={entry['count']} source={entry['source']}")
    print(f"Permission decisions ({len(result.permission_decisions)}):")
    for entry in result.permission_decisions:
        print(f"  #{entry['seq']} {entry['ts']} {entry['tool']} "
              f"effect={entry['effect']} source={entry['source']}")
    print(f"Undo events ({len(result.undo_events)}):")
    for entry in result.undo_events:
        print(f"  #{entry['seq']} {entry['ts']} {entry['event']} "
              f"{entry.get('tool', '')} {entry.get('path', '')}")
    print(f"Rollback events ({len(result.rollbacks)}):")
    for entry in result.rollbacks:
        print(f"  #{entry['seq']} {entry['ts']} {entry['event']} "
              f"{entry.get('commit', '')} {entry.get('checkpoint_id', '')}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: ``python -m encre.replay <session_id> [--seq N]``."""
    parser = argparse.ArgumentParser(
        prog="python -m encre.replay",
        description="Replay a session's append-only state ledger.",
    )
    parser.add_argument("session_id", help="Session id (ledger under <data_dir>/events/)")
    parser.add_argument(
        "--seq", type=int, default=None,
        help="Truncate replay to events with seq <= N (default: all)",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)
    result = replay_session(args.session_id, target_seq=args.seq)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        _print_human(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
