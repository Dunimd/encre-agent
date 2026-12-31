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

__doc__ = """Kernel ports: the only seam the turn engine may depend on.

The loop is the kernel of the harness.  Historically it imported concrete
subsystems directly (``encre.agent`` for registries, ``encre.improve`` for
feedback, ``encre.memdir`` for memory, ``encre.device`` for context), which
made the kernel impossible to embed, test in isolation, or reason about.

A *port* is a structural contract (``typing.Protocol``) owned by the kernel.
Adapters live in the feature packages and are injected at wiring time.  The
rule is one-directional: **features import ports, the kernel imports only
ports and contracts**.  No adapter import may appear under ``encre.loop``.

These protocols are intentionally narrow.  They describe the minimum a
collaborator must do to be usable by the kernel; richer capability interfaces
remain on the concrete classes.  ``runtime_checkable`` allows adapters to be
validated at wiring time without nominal inheritance.
"""


import builtins
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from encre.contracts.decisions import PolicyDecision
from encre.contracts.delegation import (
    DelegationHandle,
    DelegationRequest,
    DelegationResult,
    DelegationStatus,
)
from encre.contracts.events import EventEnvelope
from encre.contracts.evolution import EvolutionReport, EvolutionSignal, SleepBudget
from encre.contracts.storage import StoreEntry

if TYPE_CHECKING:
    from encre.memdir.layers import MemoryEntry, MemorySearchHit

__all__ = [
    "DelegationPort",
    "EventPort",
    "EvolutionPort",
    "EvolutionStrategy",
    "MemoryPort",
    "ModelPort",
    "PolicyPort",
    "StorePort",
    "ToolPort",
]


@runtime_checkable
class ModelPort(Protocol):
    """Canonical model gateway contract (mirrors ``ModelGateway``).

    The loop drives model calls through ``ModelPort`` (``stream`` / ``complete``)
    so budget accounting, capability plan and model-call recording stay on the
    gateway seam rather than ad-hoc ``backend.chat`` calls inside phases.
    """

    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
        output_schema: dict[str, Any] | type | None = None,
    ) -> AsyncIterator[Any]:
        """Yield canonical backend events (deltas, tool calls, usage, finish)."""
        ...

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int | None = None,
        system: str | None = None,
        output_schema: dict[str, Any] | type | None = None,
    ) -> str:
        """Collect the assistant text of one non-streaming call."""
        ...


@runtime_checkable
class ToolPort(Protocol):
    """A tool catalogue plus the per-tool execution contract.

    Tools themselves own execution (:meth:`execute`); this port only
    resolves them by name.  Retry, idempotency and permission gating happen
    in the loop's execute phase, never inside the tool.
    """

    def list_tools(self) -> dict[str, Any]:
        """Return every registered tool keyed by name."""
        ...

    def get(self, name: str) -> Any | None:
        """Return one tool by name, or ``None`` when absent."""
        ...


@runtime_checkable
class DelegationPort(Protocol):
    """The single delegation engine: spawn, wait, cancel, report.

    ``AGENT`` requests run an isolated child loop through the in-process
    runner; ``EXTERNAL_CLI`` requests run an external agent CLI.  Callers
    never spawn either mechanism directly -- they submit a request here.
    """

    async def delegate(self, request: DelegationRequest) -> DelegationResult:
        """Run ``request`` to completion and return its normalised result."""
        ...

    def spawn(self, request: DelegationRequest) -> DelegationHandle:
        """Start ``request`` in the background and return its handle."""
        ...

    async def wait(self, handle: DelegationHandle) -> DelegationResult:
        """Await ``handle`` and return its normalised result."""
        ...

    def cancel(self, handle: DelegationHandle) -> None:
        """Request cancellation of ``handle`` (idempotent)."""
        ...

    def status(self, handle: DelegationHandle) -> DelegationStatus:
        """Return the current lifecycle state of ``handle``."""
        ...

    def active(self) -> list[DelegationHandle]:
        """Return every handle that has not reached a terminal state."""
        ...


@runtime_checkable
class MemoryPort(Protocol):
    """Recall and persistence of the layered memory graph (``MemoryLayerStore``)."""

    def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        min_score: float = 0.0,
        types: Any = None,
        exclude_session: str = "",
        include_archived: bool = False,
    ) -> list[MemorySearchHit]:
        """Return the most relevant memory entries for ``query``."""
        ...

    def store(self, entry: MemoryEntry) -> MemoryEntry:
        """Persist one memory entry and return the stored node."""
        ...


@runtime_checkable
class EventPort(Protocol):
    """The append-only event sink."""

    def publish(self, envelope: EventEnvelope) -> None:
        """Append ``envelope`` to the backbone."""
        ...


@runtime_checkable
class PolicyPort(Protocol):
    """The single policy decision point (mirrors ``EncreSafetyEngine``)."""

    async def check_tool_permission(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
    ) -> PolicyDecision:
        """Decide whether one tool call may proceed.

        Returns the canonical :class:`~encre.contracts.decisions.PolicyDecision`
        (in practice a ``PermissionAllow`` / ``PermissionDeny`` / ``PermissionAsk``
        subclass; ``PermissionDecision`` is an alias of ``PolicyDecision``).
        """
        ...


@runtime_checkable
class StorePort(Protocol):
    """The only persistence seam the kernel and its features may use.

    The base harness ships an in-memory implementation and writes nothing to
    disk by default (see ``AGENTS/70-conventions/ownership.md``).  A host
    injects a durable implementation through
    :func:`encre.kernel.services.set_store`; the ``FileStore`` in the product
    layer encrypts every write with AES-256-GCM.

    Keys are relative logical strings (see :func:`encre.storage.keys.storage_key`).
    The host store decides where a key lives: the product's durable implementation
    maps keys under its own data root and encrypts every write, the in-memory
    default keeps them in process memory, and a third-party store may map them
    to rows or object names.  The harness never resolves a filesystem data root
    by itself.  Calls are synchronous because session persistence is synchronous
    end to end; an async host store must wrap its own event loop internally.

    The contract covers four groups:

    * **Key/value** -- :meth:`read` / :meth:`write` / :meth:`delete` /
      :meth:`exists` / :meth:`is_dir` / :meth:`list` / :meth:`rename` /
      :meth:`delete_tree` for documents, session turns, metadata and JSON blobs.
    * **Append log** -- :meth:`append` / :meth:`read_lines` for journals whose
      records are independent lines (JSONL-style).
    * **Binary object** -- :meth:`put_object` / :meth:`get_object` /
      :meth:`object_info` for attachments and snapshots that have no text
      representation.
    * **Host-local bridge** -- :meth:`local_path` / :meth:`prepare_dir` let a
      local file store expose a physical path for features that hand a
      directory to an external process (workspace tools, plugin imports,
      sandbox paths).  Non-local stores return ``None``.
    """

    # ---- key/value -----------------------------------------------------
    def read(self, key: str) -> bytes | None:
        """Return the stored document for ``key``, or ``None`` when absent."""
        ...

    def write(self, key: str, data: bytes) -> None:
        """Store ``data`` under ``key`` (UTF-8 document payload)."""
        ...

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        """Atomically replace ``key`` when its current value equals ``expected``.

        ``expected=None`` means the key must not exist. The comparison and
        replacement happen under one store-level critical section. Returns
        ``True`` when the value was replaced, ``False`` when the current value
        differs. Stores backed by a shared database or object service must use
        the service's native atomic primitive; a read followed by a separate
        write is not a valid implementation.
        """
        ...

    def delete(self, key: str) -> None:
        """Remove ``key``; missing keys are ignored."""
        ...

    def exists(self, key: str) -> bool:
        """Return whether ``key`` names a stored document or directory."""
        ...

    def is_dir(self, key: str) -> bool:
        """Return whether ``key`` is a directory (a prefix holding keys)."""
        ...

    def list(self, key: str) -> list[StoreEntry]:
        """Return the immediate children of directory ``key`` (``[]`` if absent)."""
        ...

    def rename(self, key: str, new_key: str) -> None:
        """Move the entry at ``key`` to ``new_key``, replacing an existing target."""
        ...

    def delete_tree(self, key: str) -> None:
        """Remove ``key`` and every key nested below it; missing keys are ignored."""
        ...

    # ---- append log ----------------------------------------------------
    def append(self, key: str, record: bytes) -> None:
        """Append ``record`` as one line of the log stored at ``key``."""
        ...

    def read_lines(self, key: str) -> builtins.list[bytes]:
        """Return every log line stored at ``key`` (``[]`` when absent)."""
        ...

    # ---- binary object -------------------------------------------------
    def put_object(self, key: str, data: bytes, *, content_type: str = "") -> None:
        """Store opaque binary ``data`` under ``key``."""
        ...

    def get_object(self, key: str) -> bytes | None:
        """Return the binary object stored at ``key``, or ``None``."""
        ...

    def object_info(self, key: str) -> StoreEntry | None:
        """Return metadata for the object at ``key``, or ``None``."""
        ...

    # ---- host-local bridge ---------------------------------------------
    def local_path(self, key: str) -> str | None:
        """Return the filesystem path backing ``key`` for a local file store.

        The path is returned even when the entry does not exist yet so callers
        can inspect or hand it to an external process.  The memory store (and
        remote stores) return ``None``.
        """
        ...

    def prepare_dir(self, key: str) -> str | None:
        """Create the directory backing ``key`` and return its path.

        Returns ``None`` for non-local stores; callers degrade honestly
        instead of inventing a fallback directory.
        """
        ...


@runtime_checkable
class EvolutionStrategy(Protocol):
    """One owner of a slice of the self-evolution loop.

    A strategy translates raw evidence into durable claims and supplies the
    recall text those claims produce.  ``reflect`` is the offline half: it
    runs while no user turn is active, using the same agent and the same
    tools -- it is consolidation, not a second agent.
    """

    name: str

    def observe(self, signal: EvolutionSignal) -> None:
        """Apply one working-turn signal to this strategy's own substrate."""
        ...

    def recall(self, query: str, *, limit: int = 5) -> list[str]:
        """Return query-relevant guidance lines owned by this strategy."""
        ...

    def reflect(self, budget: SleepBudget) -> EvolutionReport:
        """Consolidate this strategy's claims under ``budget``."""
        ...


@runtime_checkable
class EvolutionPort(Protocol):
    """The single seam between the turn engine and self-evolution.

    Producers (tool phases, the turn tail) emit :class:`EvolutionSignal`
    values here instead of calling a concrete learner; the port fans the
    signal out to every registered strategy.  ``reflect`` is the idle-time
    consolidation pass; ``snapshot_state`` / ``restore_state`` are the
    safety mechanism that makes a bad pass reversible.
    """

    def register(self, strategy: EvolutionStrategy) -> None:
        """Add ``strategy`` (idempotent by ``strategy.name``)."""
        ...

    def strategies(self) -> list[EvolutionStrategy]:
        """Return every registered strategy."""
        ...

    def observe(self, signal: EvolutionSignal) -> None:
        """Fan one working-turn signal out to every strategy."""
        ...

    def recall(self, query: str, *, limit: int = 5, profile: bool = False) -> list[str]:
        """Merge query-relevant guidance from every strategy.

        ``profile=True`` also prepends the user-profile summary, so a caller
        that wants "what do we know about this user" does not have to reach
        into the memory subsystem separately.  Optional on purpose: an
        implementation without a memory store degrades to plain recall.
        """
        ...

    def digest_session(self, session_id: str, *, depth: str = "shallow") -> dict[str, Any]:
        """Re-read a session transcript into memory and report what changed.

        This is the passive half of learning the user: ``depth="deep"`` also
        re-derives style and preference signals, which is what keeps the model
        of the user improving across sessions instead of resetting.
        """
        ...

    def groom(self, *, manual: bool = False) -> dict[str, int]:
        """Run an active memory-grooming pass (deduplicate, merge, re-score).

        ``manual=True`` marks a user-initiated pass so the proactive governor
        does not throttle it.
        """
        ...

    def reflect(self, budget: SleepBudget | None = None) -> EvolutionReport:
        """Run one idle-time consolidation pass (snapshot -> review)."""
        ...

    def settle(self, task_class: str, outcome: str) -> None:
        """Settle probationary claims for ``task_class`` after a window."""
        ...

    def snapshot_state(self, label: str = "") -> str:
        """Capture the evolution substrate and return the snapshot id."""
        ...

    def restore_state(self, snapshot_id: str) -> bool:
        """Restore a previously captured snapshot."""
        ...

    def status(self) -> dict[str, Any]:
        """Return a small liveness record for diagnostics."""
        ...
