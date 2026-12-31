#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """One durable ownership kernel for every Encre execution.

The kernel stores a small execution record through :class:`StorePort` and
mutates it only with atomic compare-and-swap. A claim carries an owner id,
run id, monotonic fencing token and lease deadline. State or effect writers
must present the same fence; an expired or superseded claim can never commit.

This module deliberately owns no model, tool, plugin or UI behavior. It is
the common substrate those layers use to answer one question: *who currently
owns this execution?*
"""

import hashlib
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from encre.kernel.services import get_store
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "ExecutionClaim",
    "ExecutionConflict",
    "ExecutionKernel",
    "ExecutionOwnershipError",
    "ExecutionRecord",
    "ExecutionStatus",
    "LostExecutionOwnership",
    "StaleFenceError",
    "get_execution_kernel",
    "make_owner_id",
    "reset_execution_kernel",
    "session_execution_id",
]

_SCHEMA_VERSION = 1


class ExecutionStatus(str, Enum):
    """Durable lifecycle state of one logical execution."""

    QUEUED = "queued"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    QUARANTINED = "quarantined"

    @property
    def active(self) -> bool:
        return self in {
            ExecutionStatus.QUEUED,
            ExecutionStatus.RUNNING,
            ExecutionStatus.WAITING,
        }


class ExecutionConflict(RuntimeError):
    """Another live owner already holds the execution lease."""


class LostExecutionOwnership(RuntimeError):
    """A writer presented a stale fence or an expired claim."""


#: Public aliases for side-effect fence failures (all catchable as one type).
StaleFenceError = LostExecutionOwnership
ExecutionOwnershipError = LostExecutionOwnership


@dataclass(frozen=True)
class ExecutionClaim:
    """Proof that one owner may mutate an execution."""

    execution_id: str
    owner_id: str
    run_id: str
    token: str
    fence: int
    lease_until: float

    def valid(self, now: float | None = None) -> bool:
        return self.lease_until > (time.time() if now is None else now)


@dataclass
class ExecutionRecord:
    """Durable metadata for one execution."""

    execution_id: str
    kind: str = "task"
    status: ExecutionStatus = ExecutionStatus.QUEUED
    payload: dict[str, Any] = field(default_factory=dict)
    owner_id: str = ""
    run_id: str = ""
    claim_token: str = ""
    fence: int = 0
    attempt: int = 0
    recovery_count: int = 0
    lease_until: float = 0.0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    schema_version: int = _SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "execution_id": self.execution_id,
            "kind": self.kind,
            "status": self.status.value,
            "payload": self.payload,
            "owner_id": self.owner_id,
            "run_id": self.run_id,
            "claim_token": self.claim_token,
            "fence": self.fence,
            "attempt": self.attempt,
            "recovery_count": self.recovery_count,
            "lease_until": self.lease_until,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "result": self.result,
            "error": self.error,
        }

    def to_bytes(self) -> bytes:
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes) -> ExecutionRecord:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("execution record must be a JSON object")
        try:
            status = ExecutionStatus(str(data.get("status", "")))
        except ValueError:
            status = ExecutionStatus.FAILED
        payload = data.get("payload")
        result = data.get("result")
        return cls(
            execution_id=str(data["execution_id"]),
            kind=str(data.get("kind", "task")),
            status=status,
            payload=dict(payload) if isinstance(payload, dict) else {},
            owner_id=str(data.get("owner_id", "")),
            run_id=str(data.get("run_id", "")),
            claim_token=str(data.get("claim_token", "")),
            fence=int(data.get("fence", 0) or 0),
            attempt=int(data.get("attempt", 0) or 0),
            recovery_count=int(data.get("recovery_count", 0) or 0),
            lease_until=float(data.get("lease_until", 0.0) or 0.0),
            created_at=float(data.get("created_at", time.time()) or time.time()),
            updated_at=float(data.get("updated_at", time.time()) or time.time()),
            result=dict(result) if isinstance(result, dict) else {},
            error=str(data.get("error", "")),
            schema_version=int(data.get("schema_version", _SCHEMA_VERSION) or _SCHEMA_VERSION),
        )

    def claim(self) -> ExecutionClaim:
        return ExecutionClaim(
            execution_id=self.execution_id,
            owner_id=self.owner_id,
            run_id=self.run_id,
            token=self.claim_token,
            fence=self.fence,
            lease_until=self.lease_until,
        )


def make_owner_id() -> str:
    """Return a stable-for-process owner identity with crash-detection data."""

    from encre.capabilities.host import hostname

    return f"{hostname()}:{os.getpid()}:{uuid.uuid4().hex[:12]}"


def session_execution_id(session_id: str) -> str:
    """Return the canonical execution id guarding one conversation session."""

    return f"session:{session_id or 'unknown'}"


class ExecutionKernel:
    """Atomic durable lease and fencing implementation over ``StorePort``."""

    def __init__(
        self,
        *,
        store: Any = None,
        root: str | Path | None = None,
        owner_id: str | None = None,
        lease_seconds: float = 45.0,
        max_attempts: int = 20,
    ) -> None:
        if root is None:
            from encre.storage.keys import storage_key

            root = storage_key("execution")
        self.store = store or get_store()
        self.root = str(root)
        self.owner_id = owner_id or make_owner_id()
        self.lease_seconds = max(1.0, float(lease_seconds))
        self.max_attempts = max(1, int(max_attempts))
        self._thread_lock = threading.RLock()

    # ------------------------------------------------------------------
    # Keys and encoding
    # ------------------------------------------------------------------

    def _key(self, execution_id: str) -> str:
        from encre.storage.keys import join_storage_path

        digest = hashlib.sha256(execution_id.encode("utf-8")).hexdigest()
        return join_storage_path(self.root, f"{digest}.json")

    def _read_raw(self, execution_id: str) -> bytes | None:
        return self.store.read(self._key(execution_id))

    def _decode(self, raw: bytes | None) -> ExecutionRecord | None:
        if raw is None:
            return None
        try:
            return ExecutionRecord.from_bytes(raw)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            logger.warning("invalid execution record ignored", exc_info=True)
            return None

    def _mutate(self, execution_id: str, mutator: Any) -> ExecutionRecord:
        """Apply ``mutator`` with compare-and-swap retries.

        The mutator may raise :class:`ExecutionConflict` or
        :class:`LostExecutionOwnership`; those are semantic outcomes and are
        never retried.
        """
        for _ in range(32):
            raw = self._read_raw(execution_id)
            current = self._decode(raw)
            updated = mutator(current)
            encoded = updated.to_bytes()
            method = getattr(self.store, "compare_and_swap", None)
            if method is None:
                raise RuntimeError(
                    "the active StorePort does not implement atomic compare_and_swap"
                )
            if method(self._key(execution_id), raw, encoded):
                return updated
        raise ExecutionConflict(f"execution record kept changing: {execution_id}")

    # ------------------------------------------------------------------
    # Public lease API
    # ------------------------------------------------------------------

    def enqueue(
        self,
        execution_id: str,
        *,
        kind: str,
        payload: dict[str, Any] | None = None,
    ) -> ExecutionRecord:
        """Ensure a queued execution record exists; idempotent."""

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            if current is not None:
                if payload and not current.payload:
                    current.payload = dict(payload)
                return current
            now = time.time()
            return ExecutionRecord(
                execution_id=execution_id,
                kind=kind,
                status=ExecutionStatus.QUEUED,
                payload=dict(payload or {}),
                created_at=now,
                updated_at=now,
            )

        return self._mutate(execution_id, mutate)

    def claim(
        self,
        execution_id: str,
        *,
        kind: str = "task",
        payload: dict[str, Any] | None = None,
        owner_id: str | None = None,
    ) -> ExecutionClaim:
        """Acquire the execution lease or raise :class:`ExecutionConflict`."""

        owner = owner_id or self.owner_id

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            now = time.time()
            record = current or ExecutionRecord(
                execution_id=execution_id,
                kind=kind,
                payload=dict(payload or {}),
                created_at=now,
            )
            if record.status is ExecutionStatus.QUARANTINED:
                raise ExecutionConflict(
                    record.error or f"execution {execution_id!r} is quarantined"
                )
            if current is not None and not record.status.active:
                # A new execution generation starts after every settled run.
                # Recovery attempts are counted only while one logical
                # execution remains unresolved across crashes.
                record.attempt = 0
                record.recovery_count = 0
            if record.status.active and record.owner_id:
                lease_live = record.lease_until > now
                owner_live = self._owner_is_alive(record.owner_id)
                if lease_live and owner_live:
                    raise ExecutionConflict(
                        f"execution {execution_id!r} is owned by {record.owner_id!r}"
                    )
            if record.attempt >= self.max_attempts:
                # Return the quarantined record so compare-and-swap commits the
                # terminal state; the outer call raises after the durable write.
                record.status = ExecutionStatus.QUARANTINED
                record.owner_id = ""
                record.run_id = ""
                record.claim_token = ""
                record.lease_until = 0.0
                record.updated_at = now
                record.error = "execution attempt budget exhausted"
                return record
            token = uuid.uuid4().hex
            record.kind = kind
            if payload:
                record.payload = dict(payload)
            record.status = ExecutionStatus.RUNNING
            record.owner_id = owner
            record.run_id = uuid.uuid4().hex
            record.claim_token = token
            record.fence += 1
            record.attempt += 1
            record.lease_until = now + self.lease_seconds
            record.updated_at = now
            record.error = ""
            record.result = {}
            return record

        updated = self._mutate(execution_id, mutate)
        if updated.status is ExecutionStatus.QUARANTINED:
            raise ExecutionConflict(updated.error or "execution attempt budget exhausted")
        return updated.claim()

    def heartbeat(self, claim: ExecutionClaim) -> ExecutionClaim:
        """Renew a live lease; stale or superseded claims are rejected."""

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            now = time.time()
            if current is None:
                raise LostExecutionOwnership("execution record disappeared")
            if (
                current.claim_token != claim.token
                or current.fence != claim.fence
                or current.owner_id != claim.owner_id
            ):
                raise LostExecutionOwnership("execution fence is no longer current")
            if current.status is not ExecutionStatus.RUNNING:
                raise LostExecutionOwnership(
                    f"execution is {current.status.value}, not running"
                )
            current.lease_until = now + self.lease_seconds
            current.updated_at = now
            return current

        return self._mutate(claim.execution_id, mutate).claim()

    def verify(self, claim: ExecutionClaim, *, now: float | None = None) -> None:
        """Assert that ``claim`` is the live owner right now (fail-closed).

        Unlike :meth:`heartbeat` this never extends the lease: it only reads
        the durable record and checks token, fence, owner, status and lease
        deadline.  Raises :class:`LostExecutionOwnership` on any mismatch.
        """
        now_ts = time.time() if now is None else now
        if claim.lease_until <= now_ts:
            raise LostExecutionOwnership("execution lease expired")
        current = self.get(claim.execution_id)
        if current is None:
            raise LostExecutionOwnership("execution record disappeared")
        if (
            current.claim_token != claim.token
            or current.fence != claim.fence
            or current.owner_id != claim.owner_id
        ):
            raise LostExecutionOwnership("execution fence is no longer current")
        if current.status is not ExecutionStatus.RUNNING:
            raise LostExecutionOwnership(
                f"execution is {current.status.value}, not running"
            )
        if current.lease_until <= now_ts:
            raise LostExecutionOwnership("execution lease expired")

    def settle(
        self,
        claim: ExecutionClaim,
        status: ExecutionStatus,
        *,
        result: dict[str, Any] | None = None,
        error: str = "",
    ) -> ExecutionRecord:
        """Commit a terminal or waiting state under the current fence."""
        if status is ExecutionStatus.QUEUED:
            raise ValueError("settle() cannot transition an execution back to queued")

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            if current is None:
                raise LostExecutionOwnership("execution record disappeared")
            if (
                current.claim_token != claim.token
                or current.fence != claim.fence
                or current.owner_id != claim.owner_id
            ):
                raise LostExecutionOwnership("execution fence is no longer current")
            now = time.time()
            current.status = status
            current.updated_at = now
            current.lease_until = 0.0
            current.result = dict(result or {})
            current.error = error
            if status.active:
                current.lease_until = now + self.lease_seconds
            else:
                current.owner_id = ""
                current.claim_token = ""
            return current

        return self._mutate(claim.execution_id, mutate)

    def cancel(self, execution_id: str, *, reason: str = "cancelled") -> ExecutionRecord | None:
        """Cancel a queued/running execution without requiring its fence."""

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            if current is None:
                raise ExecutionConflict(f"unknown execution: {execution_id}")
            current.status = ExecutionStatus.CANCELLED
            current.owner_id = ""
            current.claim_token = ""
            current.lease_until = 0.0
            current.updated_at = time.time()
            current.error = reason
            return current

        raw = self._read_raw(execution_id)
        if raw is None:
            return None
        return self._mutate(execution_id, mutate)

    def update_payload(self, execution_id: str, values: dict[str, Any]) -> ExecutionRecord:
        """Merge non-ownership metadata through compare-and-swap.

        This is for display metadata such as a user-defined history name. It
        never changes the status, owner, fence, claim token or result, so it
        cannot be used as a second execution-control path.
        """

        def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
            if current is None:
                raise ExecutionConflict(f"unknown execution: {execution_id}")
            current.payload.update(values)
            current.updated_at = time.time()
            return current

        return self._mutate(execution_id, mutate)

    def get(self, execution_id: str) -> ExecutionRecord | None:
        """Return the current durable record."""

        return self._decode(self._read_raw(execution_id))

    def is_record_live(self, record: ExecutionRecord | None) -> bool:
        """Return whether an active record has a live lease or owner process."""
        if record is None or not record.status.active:
            return False
        if record.lease_until > time.time():
            return True
        return bool(record.owner_id) and self._owner_is_alive(record.owner_id)

    def list_records(self) -> list[ExecutionRecord]:
        """Return every readable execution record under the root."""
        records: list[ExecutionRecord] = []
        for entry in self.store.list(self.root):
            if entry.is_dir or entry.name.endswith(".lock"):
                continue
            raw = self.store.read(entry.key)
            record = self._decode(raw)
            if record is not None:
                records.append(record)
        return sorted(records, key=lambda item: item.updated_at)

    def recover_orphaned(self) -> list[ExecutionRecord]:
        """Requeue active executions whose local owner process is gone.

        A remote owner is never presumed dead based on local pid lookup. Its
        lease remains authoritative until it expires.
        """
        recovered: list[ExecutionRecord] = []
        now = time.time()
        for visible in self.list_records():
            if not visible.status.active:
                continue
            # An unclaimed QUEUED record is waiting for a future owner, not
            # orphaned. Treating it as dead on every recovery sweep bumped its
            # recovery_count (eventually quarantining it) and rewrote the
            # record on every call. Only records that actually held (or tried
            # to hold) ownership can become orphaned.
            owns_claim = bool(
                visible.owner_id or visible.claim_token or visible.run_id
                or visible.lease_until > 0
            )
            if not owns_claim:
                continue
            lease_dead = visible.lease_until <= now
            owner_dead = bool(visible.owner_id) and not self._owner_is_alive(visible.owner_id)
            if not lease_dead and not owner_dead:
                continue

            def mutate(current: ExecutionRecord | None) -> ExecutionRecord:
                if current is None:
                    raise ExecutionConflict("execution disappeared during recovery")
                # The snapshot was taken before this CAS loop.  If any field
                # changed meanwhile (a fresh claim, heartbeat, or another
                # recovery), never overwrite newer ownership from stale state.
                if current.to_bytes() != visible.to_bytes():
                    raise ExecutionConflict(
                        "execution changed during recovery"
                    )
                if not current.status.active:
                    raise ExecutionConflict("execution is no longer active")
                current.recovery_count += 1
                current.owner_id = ""
                current.run_id = ""
                current.claim_token = ""
                current.lease_until = 0.0
                current.updated_at = time.time()
                current.error = "orphaned execution recovered"
                if current.attempt >= self.max_attempts:
                    current.status = ExecutionStatus.QUARANTINED
                else:
                    current.status = ExecutionStatus.QUEUED
                return current

            try:
                recovered.append(self._mutate(visible.execution_id, mutate))
            except (ExecutionConflict, LostExecutionOwnership):
                continue
        return recovered

    def delete(self, execution_id: str) -> None:
        """Delete one record; tests and explicit maintenance only."""
        self.store.delete(self._key(execution_id))

    # ------------------------------------------------------------------
    # Owner liveness
    # ------------------------------------------------------------------

    @staticmethod
    def _owner_is_alive(owner_id: str) -> bool:
        """Best-effort liveness check that never overclaims remote death."""
        parts = owner_id.split(":", 2)
        if len(parts) != 3:
            return True
        host, pid_text, _nonce = parts
        from encre.capabilities.host import hostname

        if host != hostname():
            return True
        try:
            pid = int(pid_text)
        except ValueError:
            return True
        if pid == os.getpid():
            return True
        from encre.capabilities.process import pid_exists

        return pid_exists(pid)


_KERNEL: ExecutionKernel | None = None
_KERNEL_STORE: Any = None
_KERNEL_LOCK = threading.Lock()


def get_execution_kernel() -> ExecutionKernel:
    """Return the process-wide kernel bound to the active store."""
    global _KERNEL, _KERNEL_STORE
    store = get_store()
    with _KERNEL_LOCK:
        if _KERNEL is None or _KERNEL_STORE is not store:
            _KERNEL = ExecutionKernel(store=store)
            _KERNEL_STORE = store
        return _KERNEL


def reset_execution_kernel() -> None:
    """Drop the cached kernel after a host changes its StorePort."""
    global _KERNEL, _KERNEL_STORE
    with _KERNEL_LOCK:
        _KERNEL = None
        _KERNEL_STORE = None


class InjectedFault(RuntimeError):
    """Raised at a configured kill point to simulate process termination."""

    def __init__(self, point: str, capability: str = "") -> None:
        self.point = point
        self.capability = capability
        detail = f"{point}:{capability}" if capability else point
        super().__init__(f"injected fault at kill point {detail}")


def fault_injection_active() -> bool:
    """Return True when any kill point is configured."""
    return bool(os.environ.get("ENCRE_FAULT_INJECT", "").strip())


def _selected(points: set[str], point: str, capability: str) -> bool:
    if point in points or "*" in points:
        return True
    if capability and f"{point}:{capability}" in points:
        return True
    return False


def fault_point(point: str, capability: str = "") -> None:
    """Raise :class:`InjectedFault` when ``point`` is selected for the call."""
    raw = os.environ.get("ENCRE_FAULT_INJECT", "")
    if not raw.strip():
        return
    points = {item.strip() for item in raw.split(",") if item.strip()}
    if _selected(points, point, capability):
        raise InjectedFault(point, capability)
