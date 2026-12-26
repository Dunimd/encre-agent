#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A2A (Agent-to-Agent) interoperability adapter for Encre.

Lazily loaded: ``import encre`` and the core agent loop never import this
package.  Use ``import encre.a2a`` or::

    from encre.a2a.server import create_agent_card, create_a2a_app
    from encre.a2a.client import A2AClient
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "A2A_PROTOCOL_VERSION",
    "TERMINAL_STATES",
    "NON_TERMINAL_STATES",
    "AgentCapabilities",
    "AgentCard",
    "AgentSkill",
    "A2AArtifact",
    "Message",
    "Task",
    "TaskStatus",
    "TextPart",
    "create_agent_card",
    "create_a2a_app",
    "A2AClient",
    "A2AError",
    "A2ARPCError",
]

_LAZY_ATTRS: dict[str, tuple[str, str]] = {
    "A2A_PROTOCOL_VERSION": ("encre.a2a.models", "A2A_PROTOCOL_VERSION"),
    "TERMINAL_STATES": ("encre.a2a.models", "TERMINAL_STATES"),
    "NON_TERMINAL_STATES": ("encre.a2a.models", "NON_TERMINAL_STATES"),
    "AgentCapabilities": ("encre.a2a.models", "AgentCapabilities"),
    "AgentSkill": ("encre.a2a.models", "AgentSkill"),
    "A2AArtifact": ("encre.a2a.models", "A2AArtifact"),
    "Message": ("encre.a2a.models", "Message"),
    "Task": ("encre.a2a.models", "Task"),
    "TaskStatus": ("encre.a2a.models", "TaskStatus"),
    "TextPart": ("encre.a2a.models", "TextPart"),
    "AgentCard": ("encre.a2a.card", "AgentCard"),
    "create_agent_card": ("encre.a2a.card", "create_agent_card"),
    "create_a2a_app": ("encre.a2a.server", "create_a2a_app"),
    "A2AClient": ("encre.a2a.client", "A2AClient"),
    "A2AError": ("encre.a2a.client", "A2AError"),
    "A2ARPCError": ("encre.a2a.client", "A2ARPCError"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY_ATTRS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    module = importlib.import_module(target[0])
    value = getattr(module, target[1])
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
