#!/usr/bin/env python3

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

__doc__ = """Delegation contracts: the data the kernel hands to the delegation engine.

A delegation is one unit of work given to another agent.  Three kinds exist:

* ``AGENT`` -- an in-process child ``EncreLoop`` built by
  :class:`~encre.loop.sub_agent.SubAgentRunner` (isolation, streaming,
  transcript persistence).
* ``EXTERNAL_CLI`` -- an external agent CLI executed through
  :class:`~encre.delegation.bundle.SubAgentBundle` (argv-only spawn, minimal
  environment, process-tree kill).
* ``PROVIDER`` -- a named :class:`SubagentProvider` registered on the engine
  (for example the built-in ``"a2a"`` or ``"acp"`` remote-agent providers).

The *engine* (``encre.delegation.engine.DelegationEngine``) owns handles,
status, cancellation and result normalisation.  Every kind is a mechanism it
drives; no kind may be spawned by callers directly.
"""


import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable

__all__ = [
    "DelegationHandle",
    "DelegationKind",
    "DelegationRequest",
    "DelegationResult",
    "DelegationStatus",
    "SubagentProvider",
]


class DelegationKind(str, Enum):  # noqa: UP042
    """What kind of executor a delegation is routed to."""

    AGENT = "agent"
    EXTERNAL_CLI = "external_cli"
    PROVIDER = "provider"


class DelegationStatus(str, Enum):  # noqa: UP042
    """Lifecycle state of one delegation handle."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DelegationRequest:
    """Everything the delegation engine needs to run one unit of work.

    The ``AGENT`` fields mirror the historical sub-agent keyword
    arguments so call sites migrate without semantic change.  The
    ``EXTERNAL_CLI`` fields are only read when ``kind`` is
    :attr:`DelegationKind.EXTERNAL_CLI`.  ``PROVIDER`` requests route to the
    named :class:`SubagentProvider` registered on the engine, with provider
    specific settings carried in ``provider_options``.
    """

    prompt: str = ""
    system_prompt: str = ""
    max_turns: int = 0
    max_tokens: int = 0
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    tool_policy: str = "all"
    session_id: str | None = None
    #: Continue a persisted, parent-owned sub-agent session instead of
    #: creating a fresh one.  When set, ``session_id`` is ignored.
    resume_session_id: str | None = None
    cache_context: Any = None
    permission_mode: str = ""
    model_index: int | None = None
    origin_metadata: dict[str, Any] | None = None
    progress_callback: Any = None
    event_callback: Any = None
    kind: DelegationKind = DelegationKind.AGENT
    #: Per-request agent mode override (``None`` inherits the parent loop).
    #: Used by the diurnal autonomy path to run a child under ``IDLE``.
    mode: Any = None
    #: Run the child in a temporary worktree so writes cannot touch the parent.
    isolated: bool = False
    # -- EXTERNAL_CLI only -------------------------------------------------
    name: str = ""
    command: list[str] = field(default_factory=list)
    timeout_s: float = 0.0
    env_allowlist: list[str] = field(default_factory=list)
    cwd: str = ""
    max_output_chars: int = 0
    # -- PROVIDER only -----------------------------------------------------
    provider: str = ""
    provider_options: dict[str, Any] = field(default_factory=dict)

    def agent_kwargs(self) -> dict[str, Any]:
        """Keyword arguments for :meth:`SubAgentRunner.run`."""
        return {
            "prompt": self.prompt,
            "system_prompt": self.system_prompt,
            "max_turns": self.max_turns,
            "max_tokens": self.max_tokens,
            "model": self.model,
            "api_key": self.api_key,
            "base_url": self.base_url,
            "tool_policy": self.tool_policy,
            "progress_callback": self.progress_callback,
            "event_callback": self.event_callback,
            "session_id": self.session_id,
            "resume_session_id": self.resume_session_id,
            "cache_context": self.cache_context,
            "permission_mode": self.permission_mode,
            "model_index": self.model_index,
            "origin_metadata": self.origin_metadata,
            "mode": self.mode,
            "isolated": self.isolated,
        }


@runtime_checkable
class SubagentProvider(Protocol):
    """Async executor for ``DelegationKind.PROVIDER`` requests.

    A provider owns one transport (for example a remote A2A endpoint or an ACP
    client) and returns the same :class:`DelegationResult` contract as the
    built-in agent and external-CLI mechanisms so handle lifecycle, durable
    claims, cancellation and result normalisation stay in the engine.
    """

    async def run(self, request: DelegationRequest) -> DelegationResult:
        """Execute *request* and return a normalised delegation result."""
        ...


@dataclass
class DelegationResult:
    """Normalised outcome of one delegation, whatever mechanism ran it."""

    content: str = ""
    messages: list[dict[str, Any]] = field(default_factory=list)
    session_id: str | None = None
    references: list[Any] = field(default_factory=list)
    handoff: dict[str, Any] | None = None
    status: DelegationStatus = DelegationStatus.COMPLETED
    error: str = ""
    cancelled: bool = False
    exit_code: int | None = None
    duration_s: float = 0.0

    def as_mapping(self) -> dict[str, Any]:
        """Return the historical sub-agent result dict shape.

        Existing call sites read ``content`` / ``messages`` / ``session_id``
        / ``references`` / ``handoff`` and, on failure, an ``error`` flag.
        Keeping that shape here means consumers migrate without touching
        their result handling.
        """
        out: dict[str, Any] = {
            "content": self.content,
            "messages": self.messages,
            "session_id": self.session_id,
            "references": self.references,
            "handoff": self.handoff,
        }
        if self.status == DelegationStatus.FAILED:
            out["error"] = True
            if self.error:
                out["error_message"] = self.error
            if not str(self.content or "").strip() and self.error:
                out["content"] = f"Error: {self.error}"
        if self.cancelled:
            out["cancelled"] = True
        return out


@dataclass
class DelegationHandle:
    """Identity and state of one in-flight (or finished) delegation."""

    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    kind: DelegationKind = DelegationKind.AGENT
    status: DelegationStatus = DelegationStatus.PENDING
    session_id: str | None = None
    created_at: float = field(default_factory=time.time)
    #: The ``asyncio.Task`` backing the run; private to the engine.
    task: Any = None
    #: Failure detail when the run could not even be claimed/started.
    error: str = ""
    #: The originating request, retained for status/result reconstruction.
    request: DelegationRequest | None = None
