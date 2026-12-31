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

"""SPEC I.2: SubscriptionRegistry closure, per-bus isolation and source audit gates."""


import ast
from pathlib import Path

import pytest

ENCRE_DIR = Path(__file__).resolve().parents[1] / "encre"


def _make_bus():
    from encre.events.ledger import EventSourcedBus

    return EventSourcedBus()


def test_unregister_removes_exact_dispatch_closure() -> None:
    from encre.triggers import Subscription, TriggerSource
    from encre.triggers.registry import SubscriptionRegistry

    bus = _make_bus()
    reg = SubscriptionRegistry()
    seen: list = []
    sub = Subscription(
        owner="test.unit",
        source=TriggerSource.EVENT,
        kinds=("alpha", "beta"),
        name="u1",
    )
    reg.register(sub, lambda e: seen.append(e), bus=bus)

    bus.publish("alpha", payload={"n": 1})
    assert len(seen) == 1

    assert reg.unregister(sub) is True
    assert reg.unregister(sub) is False

    bus.publish("alpha", payload={"n": 2})
    bus.publish("beta", payload={"n": 3})
    assert len(seen) == 1, "ghost handler fired after unregister (closure mismatch bug)"


def test_per_bus_binding_never_cross_wires_to_other_loops() -> None:
    from encre.triggers import Subscription, TriggerSource
    from encre.triggers.registry import SubscriptionRegistry

    bus_a, bus_b = _make_bus(), _make_bus()
    reg = SubscriptionRegistry()
    reg.attach_bus(bus_a)
    reg.attach_bus(bus_b)

    seen_a: list = []
    reg.register(
        Subscription(owner="loopA", source=TriggerSource.EVENT, kinds=("tick",), name="a"),
        lambda e: seen_a.append(e),
        bus=bus_a,  # explicitly bound to bus_a
    )
    # Now attaching another bus must NOT replay loopA's bus-bound sub onto it.
    bus_c = _make_bus()
    reg.attach_bus(bus_c)
    bus_c.publish("tick", payload={})
    bus_b.publish("tick", payload={})
    assert seen_a == [], "bus-bound subscription leaked onto another bus"

    bus_a.publish("tick", payload={})
    assert len(seen_a) == 1


@pytest.mark.asyncio
async def test_two_event_streams_isolated_and_close_stops_ghost_delivery() -> None:
    from encre.events.stream import EventStream

    bus_a, bus_b = _make_bus(), _make_bus()
    s_a = EventStream("same-name", bus=bus_a)
    s_b = EventStream("same-name", bus=bus_b)  # same name -> must NOT dedup-collide

    sub_a = s_a.subscribe()
    sub_b = s_b.subscribe()
    try:
        bus_b.publish("custom", payload={"event": {"who": "B"}})
        assert sub_b._queue.qsize() == 1, "stream B did not receive bus B event"
        assert sub_a._queue.qsize() == 0, f"stream A leaked event from bus B: {sub_a._queue.qsize()}"

        # Close s_b: subsequent bus_b events must not reach closed stream subscribers.
        await s_b.close()
        bus_b.publish("custom", payload={"event": {"who": "B-after-close"}})
        assert sub_a._queue.qsize() == 0

        # Stream A on bus_a must still be healthy.
        bus_a.publish("custom", payload={"event": {"who": "A"}})
        assert sub_a._queue.qsize() == 1
    finally:
        await s_a.close()


def test_judge_instances_isolated_and_detachable() -> None:
    from encre.memdir.judgment import SignificanceJudge

    bus_a, bus_b = _make_bus(), _make_bus()
    j1, j2 = SignificanceJudge(), SignificanceJudge()
    n1, n2 = f"experience_judge:{id(j1):x}", f"experience_judge:{id(j2):x}"
    j1.attach(bus_a)
    j2.attach(bus_b)

    from encre.triggers import get_shared_registry

    reg = get_shared_registry()
    judge_names = {r["name"] for r in reg.describe() if r["owner"] == "memdir.judgment"}
    assert n1 in judge_names and n2 in judge_names, f"two judge instances collided: {judge_names}"

    j1.detach()
    j2.detach()
    after_names = {r["name"] for r in reg.describe() if r["owner"] == "memdir.judgment"}
    assert n1 not in after_names and n2 not in after_names, f"judges leaked after detach: {after_names}"


def test_no_wildcard_direct_subscribe_or_self_resubscribe_hacks() -> None:
    wildcard_direct: list[str] = []
    self_resub: list[str] = []
    migrated_targets = [
        ENCRE_DIR / "events" / "stream.py",
        ENCRE_DIR / "memdir" / "judgment.py",
        ENCRE_DIR / "telemetry" / "subscriber.py",
        ENCRE_DIR / "telemetry" / "spans.py",
        ENCRE_DIR / "triggers" / "registry.py",
    ]
    for py in ENCRE_DIR.rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        is_reg = py.as_posix().endswith("triggers/registry.py")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "subscribe" and node.args:
                    arg0 = node.args[0]
                    if (
                        isinstance(arg0, ast.Constant)
                        and arg0.value == "*"
                        and not is_reg
                    ):
                        wildcard_direct.append(f"{py.relative_to(ENCRE_DIR)}:{node.lineno}")

        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                has_sub = has_unsub = False
                for call in ast.walk(fn):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                        if call.func.attr == "subscribe" and _is_bus_expr(call.func.value):
                            has_sub = True
                        if call.func.attr == "unsubscribe" and _is_bus_expr(call.func.value):
                            has_unsub = True
                if has_sub and has_unsub:
                    self_resub.append(f"{py.relative_to(ENCRE_DIR)}:{fn.lineno}:{fn.name}")

    assert wildcard_direct == [], f"direct bus.subscribe('*') outside registry: {wildcard_direct}"
    assert self_resub == [], f"self-unsubscribe/resubscribe hack functions: {self_resub}"

    for py in migrated_targets:
        if py.name == "registry.py":
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "subscribe":
                pytest.fail(f"{py.name} still calls .subscribe(...) directly at line {node.lineno}")

    # Production-wide: no direct bus.subscribe(...) outside SubscriptionRegistry.
    direct_bus_calls: list[str] = []
    for py in ENCRE_DIR.rglob("*.py"):
        if py.as_posix().endswith("triggers/registry.py"):
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "subscribe" and _is_bus_expr(node.func.value):
                    direct_bus_calls.append(f"{py.relative_to(ENCRE_DIR)}:{node.lineno}")
    assert direct_bus_calls == [], f"production direct bus.subscribe calls: {direct_bus_calls}"


def test_memory_store_and_evolution_mirror_registry_lifecycle() -> None:
    from encre.memdir.layers import MemoryLayerStore
    from encre.triggers import get_shared_registry

    bus = _make_bus()
    reg = get_shared_registry()

    def layer_names() -> set[str]:
        return {r["name"] for r in reg.describe() if r["owner"] == "memdir.layers"}

    before_layers = layer_names()
    store = MemoryLayerStore()
    store.attach(bus)
    store.attach(bus)  # idempotent
    added_layers = layer_names() - before_layers
    assert len(added_layers) == 1, f"store attach not idempotent: {added_layers}"

    store.detach(bus)
    assert layer_names() == before_layers, "store detach leaked or removed foreign registrations"

    from encre.improve.evolution.engine import SelfEvolutionEngine

    def mirror_names() -> set[str]:
        return {
            r["name"]
            for r in reg.describe()
            if r["owner"] == "improve.evolution.mirror" and r["name"].startswith("evolution_mirror:")
        }

    eng = SelfEvolutionEngine()
    eng_prefix = f"evolution_mirror:{id(eng):x}:"
    before_mirrors = mirror_names()
    seen: list[str] = []
    eng.add_event_listener(lambda kind, ev: seen.append(f"a:{kind}"))
    eng.add_event_listener(lambda kind, ev: seen.append(f"b:{kind}"))
    eng.attach(bus)
    eng.attach(bus)
    mirrors = {n for n in mirror_names() - before_mirrors if n.startswith(eng_prefix)} | {
        n for n in mirror_names() if n.startswith(eng_prefix)
    }
    assert len(mirrors) == len(eng._MIRRORED_KINDS), f"mirror wired more than once: {mirrors}"

    bus.publish("memory_candidate", payload={})
    # Each event delivered exactly once per listener (2 listeners -> 2 callbacks).
    assert len(seen) == 2, f"duplicate mirror delivery detected: {seen}"

    eng.detach_bus(bus)
    assert not {n for n in mirror_names() if n.startswith(eng_prefix)}, "detach_bus left mirror registrations"
    bus.publish("memory_candidate", payload={})
    assert len(seen) == 2, "ghost delivery after detach_bus"


def _is_bus_expr(expr: ast.AST) -> bool:
    if isinstance(expr, ast.Name):
        return expr.id in ("bus", "_bus", "_attached_bus")
    if isinstance(expr, ast.Attribute):
        return expr.attr in ("_bus", "_attached_bus", "event_bus")
    return False
