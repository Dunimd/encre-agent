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

"""Core contract tests for ``contracts.ports`` (SPEC B.1).

Every retained port must be signature-aligned with its production binding
(``inspect.signature`` parameter names, kinds and defaults -- never satisfied
by ``runtime_checkable`` ``isinstance`` alone), and consumed by the main chain.
Decorative unconsumed ports must not exist.
"""


import inspect

from encre.config import EncreConfig
from encre.contracts import ports as ports_mod
from encre.contracts.decisions import PolicyDecision
from encre.contracts.ports import (
    DelegationPort,
    EventPort,
    EvolutionPort,
    MemoryPort,
    ModelPort,
    PolicyPort,
    StorePort,
    ToolPort,
)
from encre.delegation.engine import DelegationEngine
from encre.events.port import BusEventPort
from encre.improve.evolution.port import DefaultEvolutionPort
from encre.memdir.layers import MemoryLayerStore
from encre.model_gateway import ModelGateway
from encre.safety.engine import EncreSafetyEngine
from encre.storage.memory import MemoryStore
from encre.tools.registry import ToolRegistry


def _params(obj) -> dict[str, inspect.Parameter]:
    return dict(inspect.signature(obj).parameters)


def _assert_params_match(port_method, impl_method, *, skip_self: bool = False) -> None:
    p = _params(port_method)
    i = _params(impl_method)
    if skip_self:
        p.pop("self", None)
        i.pop("self", None)
    # Every port parameter must exist on the implementation with matching kind
    # and default; implementation may additionally accept **kwargs only if port
    # also declares compatible keys.
    for name, pp in p.items():
        assert name in i, f"impl missing parameter {name!r} from port signature"
        ip = i[name]
        assert pp.kind == ip.kind, (
            f"param {name!r} kind mismatch: port={pp.kind} impl={ip.kind}"
        )
        assert pp.default == ip.default, (
            f"param {name!r} default mismatch: port={pp.default!r} impl={ip.default!r}"
        )
    # And implementation must not require extra required params absent from port.
    for name, ip in i.items():
        if name in p:
            continue
        assert (
            ip.default is not inspect.Parameter.empty
            or ip.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        ), f"impl requires parameter {name!r} absent from port"


def test_decorative_ports_removed() -> None:
    assert "ContextPort" not in ports_mod.__all__
    assert "ClockPort" not in ports_mod.__all__
    assert not hasattr(ports_mod, "ContextPort")
    assert not hasattr(ports_mod, "ClockPort")
    import encre.contracts as contracts_pkg

    assert not hasattr(contracts_pkg, "ContextPort")
    assert not hasattr(contracts_pkg, "ClockPort")


def test_model_port_matches_model_gateway() -> None:
    _assert_params_match(ModelPort.stream, ModelGateway.stream)
    _assert_params_match(ModelPort.complete, ModelGateway.complete)
    assert not hasattr(ModelPort, "chat")


def test_tool_port_matches_tool_registry() -> None:
    _assert_params_match(ToolPort.list_tools, ToolRegistry.list_tools)
    _assert_params_match(ToolPort.get, ToolRegistry.get)


def test_memory_port_matches_memory_layer_store() -> None:
    _assert_params_match(MemoryPort.search, MemoryLayerStore.search)
    _assert_params_match(MemoryPort.store, MemoryLayerStore.store)
    ann_p = inspect.signature(MemoryPort.store).return_annotation
    ann_i = inspect.signature(MemoryLayerStore.store).return_annotation
    assert str(ann_p) == str(ann_i)


def test_policy_port_exact_policy_decision_return() -> None:
    _assert_params_match(
        PolicyPort.check_tool_permission, EncreSafetyEngine.check_tool_permission
    )
    ret_p = inspect.signature(PolicyPort.check_tool_permission).return_annotation
    ret_i = inspect.signature(EncreSafetyEngine.check_tool_permission).return_annotation
    assert ret_p is PolicyDecision or ret_p == "PolicyDecision"
    assert ret_i is PolicyDecision or ret_i == "PolicyDecision"


def test_event_port_matches_bus_event_port() -> None:
    _assert_params_match(EventPort.publish, BusEventPort.publish)


def test_store_delegation_evolution_ports_match_implementations() -> None:
    for name, member in vars(StorePort).items():
        if name.startswith("_") or not callable(member):
            continue
        assert hasattr(MemoryStore, name), f"MemoryStore missing StorePort.{name}"
    _assert_params_match(StorePort.read, MemoryStore.read)
    _assert_params_match(StorePort.compare_and_swap, MemoryStore.compare_and_swap)
    _assert_params_match(StorePort.list, MemoryStore.list)

    for name in (
        "delegate",
        "spawn",
        "wait",
        "cancel",
        "status",
        "active",
    ):
        assert hasattr(DelegationEngine, name), f"DelegationEngine missing {name}"
    _assert_params_match(DelegationPort.delegate, DelegationEngine.delegate)

    for name in ("register", "strategies", "observe", "recall", "reflect"):
        assert hasattr(DefaultEvolutionPort, name), f"DefaultEvolutionPort missing {name}"
    _assert_params_match(EvolutionPort.observe, DefaultEvolutionPort.observe)


def test_ports_runtime_isinstance_and_loop_wiring() -> None:
    gw = ModelGateway(_DummyBackend())
    assert isinstance(gw, ModelPort)

    from encre.loop import EncreLoop
    from encre.session import EncreSession

    cfg = EncreConfig(backend_type="openai", model="mock", api_key="test")
    loop = EncreLoop(cfg, EncreSession(cfg))
    assert isinstance(loop.tool_registry, ToolPort)
    assert isinstance(loop.events, EventPort)
    assert isinstance(loop.safety, PolicyPort)
    port = loop._get_model_port()
    assert isinstance(port, ModelPort)
    # Concrete ModelGateway is no longer imported inside model_phase.
    import encre.loop.phases.model_phase as mp

    assert not hasattr(mp, "ModelGateway")


class _DummyBackend:
    model = "mock"

    async def chat(self, **kwargs):
        return
        yield  # pragma: no cover
