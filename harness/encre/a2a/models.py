#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Core A2A (Agent-to-Agent) wire models.

Standard-library dataclasses with ``to_dict()`` / ``from_dict()`` helpers for
the A2A JSON-RPC wire shapes (compatible with the A2A 0.2 / 0.3 / 1.0 JSON
conventions: ``kind`` discriminators, camelCase identifiers, ``TextPart``
with ``kind="text"``).  Importing this module pulls in zero third-party
packages and never touches the agent loop.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

A2A_PROTOCOL_VERSION = "0.3.0"

#: Task lifecycle states that terminate ``send_and_wait`` polling.
TERMINAL_STATES = frozenset(
    {"completed", "failed", "canceled", "rejected", "auth-required"}
)
#: Non-terminal states from which polling continues.
NON_TERMINAL_STATES = frozenset({"submitted", "working", "input-required"})


def new_id() -> str:
    """Return a fresh hex identifier."""
    return uuid.uuid4().hex


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def extract_text(parts: Any) -> str:
    """Concatenate text from a list of Part objects or Part dicts."""
    chunks: list[str] = []
    if isinstance(parts, list):
        for part in parts:
            if isinstance(part, TextPart):
                chunks.append(part.text)
            elif isinstance(part, dict) and part.get("kind", "text") == "text":
                value = part.get("text")
                if value is not None:
                    chunks.append(str(value))
    return "".join(chunks)


@dataclass
class TextPart:
    """A plain-text A2A Part (``{"kind": "text", "text": ...}``)."""

    text: str
    kind: str = "text"
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind or "text", "text": self.text}
        if self.metadata is not None:
            out["metadata"] = self.metadata
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TextPart:
        return cls(
            text=str(data.get("text", "")),
            kind=str(data.get("kind", "text") or "text"),
            metadata=data.get("metadata"),
        )


def part_from_dict(data: dict[str, Any]) -> TextPart | dict[str, Any]:
    """Coerce a wire Part dict to :class:`TextPart` (text) or keep rich dicts."""
    if not isinstance(data, dict):
        return TextPart(text=str(data))
    if data.get("kind", "text") == "text":
        return TextPart.from_dict(data)
    return dict(data)


def part_to_dict(part: Any) -> dict[str, Any]:
    """Serialise a Part object or dict."""
    if isinstance(part, TextPart):
        return part.to_dict()
    if isinstance(part, dict):
        out = dict(part)
        out.setdefault("kind", "text")
        return out
    return TextPart(text=str(part)).to_dict()


@dataclass
class Message:
    """A2A ``Message`` object (``role`` in ``user`` / ``agent``)."""

    role: str = "agent"
    parts: list[Any] = field(default_factory=list)
    messageId: str = field(default_factory=new_id)
    contextId: str | None = None
    taskId: str | None = None
    metadata: dict[str, Any] | None = None
    kind: str = "message"

    def __post_init__(self) -> None:
        coerced: list[Any] = []
        for part in self.parts:
            if isinstance(part, str):
                coerced.append(TextPart(text=part))
            elif isinstance(part, dict):
                coerced.append(part_from_dict(part))
            else:
                coerced.append(part)
        self.parts = coerced

    @property
    def text(self) -> str:
        return extract_text(self.parts)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "kind": self.kind or "message",
            "role": self.role,
            "messageId": self.messageId or new_id(),
            "parts": [part_to_dict(p) for p in self.parts],
        }
        if self.contextId is not None:
            out["contextId"] = self.contextId
        if self.taskId is not None:
            out["taskId"] = self.taskId
        if self.metadata is not None:
            out["metadata"] = self.metadata
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        return cls(
            role=str(data.get("role", "agent")),
            parts=list(data.get("parts") or []),
            messageId=str(data.get("messageId") or new_id()),
            contextId=data.get("contextId"),
            taskId=data.get("taskId"),
            metadata=data.get("metadata"),
            kind=str(data.get("kind", "message") or "message"),
        )


@dataclass
class TaskStatus:
    """A2A ``TaskStatus`` (``state`` plus optional agent ``message``)."""

    state: str = "submitted"
    message: Message | dict[str, Any] | None = None
    timestamp: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.message, dict):
            self.message = Message.from_dict(self.message)
        if self.timestamp is None:
            self.timestamp = utc_now_iso()

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "state": self.state,
            "timestamp": self.timestamp or utc_now_iso(),
        }
        if self.message is not None:
            msg = self.message
            out["message"] = msg.to_dict() if isinstance(msg, Message) else dict(msg)
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskStatus:
        return cls(
            state=str(data.get("state", "unknown")),
            message=data.get("message"),
            timestamp=data.get("timestamp"),
        )


@dataclass
class A2AArtifact:
    """A2A ``Artifact`` produced by a completed (or streaming) task."""

    artifactId: str = field(default_factory=new_id)
    parts: list[Any] = field(default_factory=list)
    name: str | None = None
    description: str | None = None
    metadata: dict[str, Any] | None = None
    kind: str = "artifact"

    def __post_init__(self) -> None:
        self.parts = [
            part_from_dict(p) if isinstance(p, dict) else TextPart(p) if isinstance(p, str) else p
            for p in self.parts
        ]

    @property
    def text(self) -> str:
        return extract_text(self.parts)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "artifactId": self.artifactId or new_id(),
            "parts": [part_to_dict(p) for p in self.parts],
        }
        if self.name is not None:
            out["name"] = self.name
        if self.description is not None:
            out["description"] = self.description
        if self.metadata is not None:
            out["metadata"] = self.metadata
        out["kind"] = self.kind or "artifact"
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> A2AArtifact:
        return cls(
            artifactId=str(data.get("artifactId") or new_id()),
            parts=list(data.get("parts") or []),
            name=data.get("name"),
            description=data.get("description"),
            metadata=data.get("metadata"),
            kind=str(data.get("kind", "artifact") or "artifact"),
        )


@dataclass
class Task:
    """A2A ``Task`` resource tracked by the in-memory task store."""

    id: str = field(default_factory=new_id)
    contextId: str = field(default_factory=new_id)
    status: TaskStatus | dict[str, Any] | str = field(
        default_factory=lambda: TaskStatus(state="submitted")
    )
    artifacts: list[A2AArtifact | dict[str, Any]] = field(default_factory=list)
    history: list[Message | dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] | None = None
    kind: str = "task"

    def __post_init__(self) -> None:
        if isinstance(self.status, str):
            self.status = TaskStatus(state=self.status)
        elif isinstance(self.status, dict):
            self.status = TaskStatus.from_dict(self.status)
        self.artifacts = [
            A2AArtifact.from_dict(a) if isinstance(a, dict) else a for a in self.artifacts
        ]
        self.history = [
            Message.from_dict(m) if isinstance(m, dict) else m for m in self.history
        ]

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "kind": self.kind or "task",
            "id": self.id,
            "contextId": self.contextId,
            "status": self.status.to_dict(),
            "artifacts": [
                a.to_dict() if isinstance(a, A2AArtifact) else dict(a) for a in self.artifacts
            ],
        }
        if self.history:
            out["history"] = [
                m.to_dict() if isinstance(m, Message) else dict(m) for m in self.history
            ]
        if self.metadata is not None:
            out["metadata"] = self.metadata
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            id=str(data.get("id") or new_id()),
            contextId=str(data.get("contextId") or new_id()),
            status=data.get("status") or "submitted",
            artifacts=list(data.get("artifacts") or []),
            history=list(data.get("history") or []),
            metadata=data.get("metadata"),
            kind=str(data.get("kind", "task") or "task"),
        )


@dataclass
class AgentSkill:
    """A single capability advertised on an :class:`~encre.a2a.card.AgentCard`."""

    id: str
    name: str
    description: str = ""
    tags: list[str] = field(default_factory=list)
    examples: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "tags": list(self.tags),
        }
        if self.examples is not None:
            out["examples"] = list(self.examples)
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentSkill:
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            description=str(data.get("description", "") or ""),
            tags=[str(t) for t in (data.get("tags") or [])],
            examples=(
                [str(e) for e in data["examples"]]
                if data.get("examples") is not None
                else None
            ),
        )


@dataclass
class AgentCapabilities:
    """A2A ``AgentCapabilities`` advertisement."""

    streaming: bool = True
    pushNotifications: bool = False
    stateTransitionHistory: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "streaming": bool(self.streaming),
            "pushNotifications": bool(self.pushNotifications),
            "stateTransitionHistory": bool(self.stateTransitionHistory),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentCapabilities:
        return cls(
            streaming=bool(data.get("streaming", True)),
            pushNotifications=bool(data.get("pushNotifications", False)),
            stateTransitionHistory=bool(data.get("stateTransitionHistory", False)),
        )


__all__ = [
    "A2A_PROTOCOL_VERSION",
    "TERMINAL_STATES",
    "NON_TERMINAL_STATES",
    "TextPart",
    "Message",
    "TaskStatus",
    "A2AArtifact",
    "Task",
    "AgentSkill",
    "AgentCapabilities",
    "extract_text",
    "new_id",
    "part_from_dict",
    "part_to_dict",
    "utc_now_iso",
]
