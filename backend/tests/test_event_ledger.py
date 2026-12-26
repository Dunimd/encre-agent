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

"""Tests for the append-only event ledger (:mod:`encre.events.ledger`).

Exercises the public surface of :class:`EventSourcedBus` and
:class:`LedgerEvent`: monotonic sequencing and unique ids, encrypted persistence
plus replay, replay idempotency, observer failure isolation, the
phase-hook-compatible ``emit`` contract, read-model projection, serialisation
fallback, and the closed-bus behaviour.
"""

import asyncio
from pathlib import Path

from encre.events.ledger import EventSourcedBus, LedgerEvent
from encre_agent.secure_io import read_jsonl


def _publish(
    bus: EventSourcedBus,
    kind: str,
    session_id: str = "sess-1",
    payload: dict | None = None,
    refs: list[str] | None = None,
) -> LedgerEvent:
    """Publish ``kind`` to ``bus`` and return the accepted :class:`LedgerEvent`.

    Falls back to ``{"seed": kind}`` when no explicit payload is supplied and
    asserts that the bus accepted the event rather than rejecting it.

    Args:
        bus: The event bus to publish to.
        kind: The event kind string.
        session_id: The session id attached to the event.
        payload: Optional payload; defaults to a seed dict keyed by kind.
        refs: Optional reference ids attached to the event.

    Returns:
        LedgerEvent: The accepted event.

    Raises:
        AssertionError: If the bus rejects the publish.
    """
    event = bus.publish(
        kind,
        session_id=session_id,
        payload=payload if payload is not None else {"seed": kind},
        refs=refs,
    )
    assert event is not None
    return event


class TestSequencingAndIdentity:
    """Sequence numbers climb monotonically and event ids stay unique."""

    def test_seq_increments_from_one(self):
        """Publishes receive seq values 1, 2, 3 in the order they were sent.

        Raises:
            AssertionError: If sequence numbers are not monotonic from one or the
            event shape is wrong.
        """
        bus = EventSourcedBus("no-persist")  # in-memory bus with no ledger file
        e1 = _publish(bus, "turn_started")
        e2 = _publish(bus, "state_changed")
        e3 = _publish(bus, "phase:pre_model_request", session_id="")
        assert [e1.seq, e2.seq, e3.seq] == [1, 2, 3]
        assert isinstance(e1, LedgerEvent)
        assert e1.kind == "turn_started"
        assert e3.session_id == ""

    def test_event_ids_are_unique(self):
        """Twenty distinct events yield twenty distinct non-empty ids.

        Raises:
            AssertionError: If event ids are duplicated or empty.
        """
        bus = EventSourcedBus("no-persist")
        ids = {_publish(bus, f"kind-{i}").event_id for i in range(20)}
        assert len(ids) == 20
        assert all(ids)


class TestPersistenceAndReplay:
    """Encrypted on-disk persistence round-trips and replay is idempotent."""

    def test_replay_round_trip_after_fresh_bus(self, tmp_path: Path):
        """A new bus over the same ledger file reads the flushed events back.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If a fresh bus does not replay the flushed events.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("persist", ledger_path=path)
        e1 = _publish(bus, "turn_started", session_id="session-A")
        e2 = _publish(bus, "phase:pre_model_request", session_id="session-A")
        e3 = _publish(bus, "state_changed", session_id="session-B")
        bus.flush()

        # A brand-new bus over the same ledger must read the records back from
        # disk (through decryption), proving this is not an in-memory illusion.
        fresh = EventSourcedBus("persist", ledger_path=path)
        replayed = fresh.replay("session-A")
        assert [ev.seq for ev in replayed] == [1, 2]
        assert [ev.kind for ev in replayed] == ["turn_started", "phase:pre_model_request"]
        assert replayed[0].event_id == e1.event_id
        assert replayed[1].event_id == e2.event_id
        assert replayed[1].payload == {"seed": "phase:pre_model_request"}
        assert fresh.replay("session-B")[0].event_id == e3.event_id

    def test_ledger_is_encrypted_at_rest(self, tmp_path: Path):
        """Neither the kind nor the payload plaintext appears in the raw file.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If the raw ledger contains plaintext event data.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("persist", ledger_path=path)
        _publish(bus, "secret_kind", session_id="s", payload={"token": "plaintext-marker"})
        bus.flush()
        raw = path.read_text(encoding="utf-8")
        assert "secret_kind" not in raw
        assert "plaintext-marker" not in raw

    def test_replay_is_idempotent(self, tmp_path: Path):
        """Repeated replays return the same events without publishing anything.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If replays differ or a replay publishes new events.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("persist", ledger_path=path)
        for i in range(5):
            _publish(bus, f"kind-{i}", session_id="s")
        bus.flush()

        fresh = EventSourcedBus("persist", ledger_path=path)
        first = fresh.replay("s")
        second = fresh.replay("s")
        assert first == second
        assert [ev.seq for ev in first] == [1, 2, 3, 4, 5]
        # Replay must never publish a new event or touch in-memory state.
        assert fresh.count == 0

    def test_flush_batch_buffers_until_flush(self, tmp_path: Path):
        """Batched events stay in memory until flush() writes them to disk.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If batched events hit disk before flush or the batch
            is not written on flush.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("batch", ledger_path=path, flush_batch=100)
        _publish(bus, "a", session_id="s")
        _publish(bus, "b", session_id="s")
        assert read_jsonl(path) == []  # still buffered
        bus.flush()
        assert [rec["kind"] for rec in read_jsonl(path)] == ["a", "b"]
        fresh = EventSourcedBus("batch", ledger_path=path)
        assert [ev.kind for ev in fresh.replay("s")] == ["a", "b"]

    async def test_aflush_writes_without_blocking(self, tmp_path: Path):
        """The async flush writes the buffered event without blocking.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If aflush does not write the buffered event.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("aflush", ledger_path=path, flush_batch=100)
        _publish(bus, "a", session_id="s")
        await bus.aflush()
        assert [rec["kind"] for rec in read_jsonl(path)] == ["a"]

    def test_persist_false_never_writes(self, tmp_path: Path):
        """persist=False keeps the bus fully in memory; no file is created.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If a non-persisting bus writes a file.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("nopersist", ledger_path=path, persist=False)
        _publish(bus, "a", session_id="s")
        bus.flush()
        assert not path.exists()
        assert EventSourcedBus("x", ledger_path=path).replay("s") == []

    def test_no_ledger_path_is_pure_memory(self):
        """A bus with no ledger path is ephemeral: flush is a no-op, replay empty.

        Raises:
            AssertionError: If an ephemeral bus replays or persists events.
        """
        bus = EventSourcedBus("mem")
        _publish(bus, "turn_started", session_id="s")
        bus.flush()  # no-op
        assert bus.replay("s") == []


class TestObserverIsolation:
    """A raising observer never blocks other observers or the publisher."""

    def test_sync_observer_raise_is_isolated(self):
        """A throwing sync observer does not stop the next observer from running.

        Raises:
            AssertionError: If a raising observer blocks the collector or the publish.
        """
        bus = EventSourcedBus("iso")
        seen: list[str] = []

        def boom(_event: LedgerEvent) -> None:
            """Observer that always raises to simulate a failing subscriber."""
            raise RuntimeError("observer exploded")

        def collector(event: LedgerEvent) -> None:
            """Observer that records the kinds it successfully receives."""
            seen.append(event.kind)

        bus.subscribe("target", boom)
        bus.subscribe("target", collector)
        event = _publish(bus, "target", session_id="s")  # must not raise
        assert seen == ["target"]
        assert event is not None

    def test_wildcard_subscriber_receives_everything(self):
        """A '*' subscription is delivered every published event.

        Raises:
            AssertionError: If the wildcard subscriber misses an event.
        """
        bus = EventSourcedBus("iso")
        kinds: list[str] = []
        bus.subscribe("*", lambda ev: kinds.append(ev.kind))
        _publish(bus, "a")
        _publish(bus, "b")
        assert kinds == ["a", "b"]

    async def test_async_observer_raise_is_isolated(self):
        """A raising async observer does not prevent later async observers.

        Raises:
            AssertionError: If a raising async observer blocks the collector.
        """
        bus = EventSourcedBus("iso")
        received: list[int] = []

        async def boom(_event: LedgerEvent) -> None:
            """Async observer that always raises to simulate a failing subscriber."""
            raise RuntimeError("async boom")

        async def collector(event: LedgerEvent) -> None:
            """Async observer that records the seq numbers it receives."""
            received.append(event.seq)

        bus.subscribe("target", boom)
        bus.subscribe("target", collector)
        _publish(bus, "target", session_id="s")  # must not raise
        await asyncio.sleep(0)  # let the scheduled tasks run
        assert received == [1]


class TestEmitPhaseSemantics:
    """emit merges handler mappings; failures stay isolated."""

    async def test_emit_merges_handler_mappings(self):
        """emit merges every mapping handler returns, ignoring Nones.

        Raises:
            AssertionError: If emit does not aggregate the handler mappings.
        """
        bus = EventSourcedBus("phases")

        async def none_handler(**kw):
            """Handler that contributes nothing by returning None."""
            return None

        async def first(**kw):
            """First real handler, contributing one merged key."""
            return {"a": 1}

        async def second(**kw):
            """Second handler, contributing the other merged key."""
            return {"b": 2}

        bus.on("pre_model_request", none_handler)
        bus.on("pre_model_request", first)
        bus.on("pre_model_request", second)
        result = await bus.emit("pre_model_request", messages=[], tools=[])
        assert result == {"a": 1, "b": 2}

    async def test_emit_isolates_raising_handler(self):
        """A raising handler is swallowed so later handlers still run.

        Raises:
            AssertionError: If a raising handler blocks later handlers.
        """
        bus = EventSourcedBus("phases")
        calls: list[str] = []

        async def boom(**kw):
            """Handler that raises after recording that it was called."""
            calls.append("boom")
            raise ValueError("bad handler")

        async def after(**kw):
            """Handler that runs after boom and supplies the final result."""
            calls.append("after")
            return "ok"

        bus.on("pre_model_request", boom)
        bus.on("pre_model_request", after)
        result = await bus.emit("pre_model_request", messages=[])
        assert result == "ok"
        assert calls == ["boom", "after"]

    async def test_emit_records_phase_on_ledger(self, tmp_path: Path):
        """emit() appends a phase:<name> event that replay can read back.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If the phase event is not recorded on the ledger.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("phases", ledger_path=path)

        async def handler(**kw):
            """Phase handler; only its registration is required for the event."""
            return None

        bus.on("pre_model_request", handler)
        await bus.emit("pre_model_request", messages=["m"])
        bus.flush()
        fresh = EventSourcedBus("phases", ledger_path=path)
        assert [ev.kind for ev in fresh.replay("")] == ["phase:pre_model_request"]

    async def test_has_listeners(self):
        """has_listeners reflects on/off registration state.

        Raises:
            AssertionError: If has_listeners does not track registration state.
        """
        bus = EventSourcedBus("phases")

        async def h(**kw):
            """Minimal phase handler used only to test listener bookkeeping."""
            return None

        assert bus.has_listeners("tool_call") is False
        bus.on("tool_call", h)
        assert bus.has_listeners("tool_call") is True
        bus.off("tool_call", h)
        assert bus.has_listeners("tool_call") is False


class TestProjection:
    """project folds replayed events into the documented read-model shape."""

    def test_project_counts(self, tmp_path: Path):
        """The projection counts events, kinds, turns, and tool calls per session.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If the projection does not count the session's events.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("proj", ledger_path=path)
        _publish(bus, "turn_started", session_id="sess-A")
        _publish(bus, "turn_started", session_id="sess-A")
        _publish(bus, "state_changed", session_id="sess-A")
        _publish(bus, "tool_call", session_id="sess-A", refs=["call_1"])
        _publish(bus, "tool_call", session_id="sess-A", refs=["call_2"])
        # A different session must be excluded from the projection.
        _publish(bus, "turn_started", session_id="sess-B")
        bus.flush()

        proj = EventSourcedBus("proj", ledger_path=path).project("sess-A")
        assert proj["session_id"] == "sess-A"
        assert proj["events"] == 5
        assert proj["last_seq"] == 5
        assert proj["kinds"] == {
            "turn_started": 2,
            "state_changed": 1,
            "tool_call": 2,
        }
        assert proj["turns"] == 2
        assert sorted(proj["tool_calls"]) == ["call_1", "call_2"]

    def test_project_empty_session(self, tmp_path: Path):
        """Projecting an unknown session yields the empty read-model shape.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If the empty projection is not the documented shape.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        EventSourcedBus("proj", ledger_path=path).flush()
        proj = EventSourcedBus("proj", ledger_path=path).project("ghost")
        assert proj == {
            "session_id": "ghost",
            "events": 0,
            "last_seq": 0,
            "kinds": {},
            "turns": 0,
            "tool_calls": [],
        }


class TestSerialisationFallback:
    """Non-JSON payload values degrade safely without raising."""

    def test_unsafe_payload_degrades_without_raising(self, tmp_path: Path):
        """A non-serialisable payload value becomes its repr string on replay.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If the payload does not degrade to a repr string.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("fallback", ledger_path=path)
        bus.publish("opaque", session_id="s", payload={"marker": object(), "ok": 1})
        bus.flush()

        events = EventSourcedBus("fallback", ledger_path=path).replay("s")
        assert len(events) == 1
        payload = events[0].payload
        assert payload["ok"] == 1
        # The non-serialisable value became a repr string.
        assert isinstance(payload["marker"], str)
        assert "object at 0x" in payload["marker"]

    def test_nested_unsafe_value_degrades(self, tmp_path: Path):
        """Serialisation fallback works for values nested inside lists.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If a nested non-serialisable value does not degrade.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("fallback", ledger_path=path)
        bus.publish("nested", session_id="s", payload={"l": [{1, 2, 3}, "x"]})
        bus.flush()
        events = EventSourcedBus("fallback", ledger_path=path).replay("s")
        assert isinstance(events[0].payload["l"][0], str)
        assert events[0].payload["l"][1] == "x"


class TestClosedBus:
    """close() refuses new events; replay/projection keep working."""

    def test_close_then_publish_returns_none(self, tmp_path: Path):
        """A closed bus rejects new publishes while preserving existing records.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If a closed bus accepts a publish or drops records.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("close", ledger_path=path)
        _publish(bus, "turn_started", session_id="s")
        bus.close()
        assert bus.closed is True
        assert bus.publish("turn_started", session_id="s") is None
        assert bus.count == 1
        assert len(read_jsonl(path)) == 1

    async def test_close_blocks_emit(self):
        """emit() on a closed bus returns None without invoking any handler.

        Raises:
            AssertionError: If emit invokes a handler or returns a non-None value.
        """
        bus = EventSourcedBus("close")

        async def h(**kw):
            """Handler that must never run; asserting here would fail the test."""
            raise AssertionError("handler must not run on a closed bus")

        bus.on("p", h)
        bus.close()
        result = await bus.emit("p")
        assert result is None
        assert bus.count == 0

    def test_close_forces_flush(self, tmp_path: Path):
        """close() drains the batch buffer so no event is lost.

        Args:
            tmp_path: Pytest temporary directory for the ledger file.

        Raises:
            AssertionError: If close does not drain the batch buffer.
        """
        path = tmp_path / "ledger" / "events.jsonl"
        bus = EventSourcedBus("close", ledger_path=path, flush_batch=100)
        _publish(bus, "turn_started", session_id="s")
        assert read_jsonl(path) == []
        bus.close()
        assert len(read_jsonl(path)) == 1
