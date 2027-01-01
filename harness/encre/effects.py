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

__doc__ = """Effect intent, observation and reconciliation contracts.

An effect intent is written before a capability with external side effects is
allowed to run.  The intent is journaled through :class:`IdempotencyLedger`
(the single durable append-only journal) so a crash between "started" and
"observed" leaves an ``unknown`` record instead of a silently duplicated
effect.  :class:`EffectReconciler` turns every such ``unknown`` record into an
explicit :class:`EffectObservation`: a registered verifier may claim the
actual outcome, otherwise the record remains ``unknown`` and is surfaced for
external verification -- it is never optimistically treated as succeeded or
failed.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from encre.logging_config import get_logger
from encre.recovery.engine import IdempotencyLedger, IdempotencyRecord
from encre.recovery.engine import compute_args_hash as _compute_args_hash

logger = get_logger(__name__)

__all__ = [
    "EffectIntent",
    "EffectObservation",
    "EffectReconciler",
    "EffectStatus",
    "ReconciliationOutcome",
    "sweep_crash_residue",
]


class EffectStatus(str, Enum):  # noqa: UP042
    """Lifecycle state of a side-effecting capability call."""

    INTENDED = "intended"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"
    RECONCILED = "reconciled"


@dataclass
class EffectIntent:
    """Declared intent for one side-effecting capability execution.

    The ``intent_id`` is the idempotency key (or a content-addressed fallback)
    and identifies the durable journal record.  ``args_hash`` is stored instead
    of raw arguments so the intent carries no secrets or payloads.
    """

    capability_id: str
    side_effect: str = "write"
    idempotency: str = "keyed"
    intent_id: str = ""
    args_hash: str = ""
    turn_key: str = ""
    created_at: float = field(default_factory=time.time)

    @classmethod
    def create(
        cls,
        capability_id: str,
        args: dict[str, Any],
        *,
        side_effect: str = "write",
        idempotency: str = "keyed",
        intent_id: str = "",
        turn_key: str = "",
    ) -> EffectIntent:
        """Build a deterministic intent for ``capability_id`` and ``args``."""
        args_hash = _compute_args_hash(args or {})
        return cls(
            capability_id=capability_id,
            side_effect=side_effect,
            idempotency=idempotency,
            intent_id=intent_id or f"{capability_id}|{args_hash}",
            args_hash=args_hash,
            turn_key=turn_key,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native representation."""
        return {
            "capability_id": self.capability_id,
            "side_effect": self.side_effect,
            "idempotency": self.idempotency,
            "intent_id": self.intent_id,
            "args_hash": self.args_hash,
            "turn_key": self.turn_key,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EffectIntent:
        """Rebuild an intent from :meth:`to_dict` output."""
        return cls(
            capability_id=str(data.get("capability_id", "")),
            side_effect=str(data.get("side_effect", "write")),
            idempotency=str(data.get("idempotency", "keyed")),
            intent_id=str(data.get("intent_id", "")),
            args_hash=str(data.get("args_hash", "")),
            turn_key=str(data.get("turn_key", "")),
            created_at=float(data.get("created_at", 0.0) or 0.0),
        )


@dataclass
class EffectObservation:
    """Observed outcome for an :class:`EffectIntent`."""

    intent_id: str
    status: EffectStatus = EffectStatus.UNKNOWN
    result_summary: str = ""
    error_code: str = ""
    verified: bool = False
    observed_at: float = field(default_factory=time.time)

    @property
    def resolved(self) -> bool:
        """True when the observation has a terminal, verified outcome."""
        return self.status in (EffectStatus.SUCCEEDED, EffectStatus.FAILED, EffectStatus.RECONCILED)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native representation."""
        return {
            "intent_id": self.intent_id,
            "status": self.status.value,
            "result_summary": self.result_summary,
            "error_code": self.error_code,
            "verified": self.verified,
            "observed_at": self.observed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EffectObservation:
        """Rebuild an observation from :meth:`to_dict` output."""
        try:
            status = EffectStatus(str(data.get("status", "unknown")))
        except ValueError:
            status = EffectStatus.UNKNOWN
        return cls(
            intent_id=str(data.get("intent_id", "")),
            status=status,
            result_summary=str(data.get("result_summary", "")),
            error_code=str(data.get("error_code", "")),
            verified=bool(data.get("verified", False)),
            observed_at=float(data.get("observed_at", 0.0) or 0.0),
        )


@dataclass
class ReconciliationOutcome:
    """Reconciler result for one journal key."""

    key: str
    intent: EffectIntent
    observation: EffectObservation
    resolved: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native representation."""
        return {
            "key": self.key,
            "intent": self.intent.to_dict(),
            "observation": self.observation.to_dict(),
            "resolved": self.resolved,
            "detail": self.detail,
        }


Verifier = Callable[[IdempotencyRecord], Any]


class EffectReconciler:
    """Resolve ``unknown`` effect records against a capability verifier.

    The verifier is the only authority allowed to say what actually happened
    to an in-flight effect.  It may return an :class:`EffectObservation`, an
    :class:`EffectStatus`, a ``(status, summary)`` tuple, or a bool.  Anything
    unparseable or raising leaves the effect explicitly ``unknown`` -- never
    guessed.
    """

    def __init__(
        self,
        ledger: IdempotencyLedger,
        verifier: Verifier | None = None,
    ) -> None:
        self.ledger = ledger
        self.verifier = verifier

    @staticmethod
    def _intent_from_record(record: IdempotencyRecord) -> EffectIntent:
        return EffectIntent(
            capability_id=record.capability_id or record.tool_name,
            side_effect=record.side_effect or "write",
            idempotency=record.idempotency or "keyed",
            intent_id=record.key,
            args_hash=record.args_hash,
            turn_key=record.turn_key,
            created_at=record.ts,
        )

    @staticmethod
    def _normalize(key: str, raw: Any) -> EffectObservation:
        if isinstance(raw, EffectObservation):
            raw.intent_id = raw.intent_id or key
            return raw
        if isinstance(raw, EffectStatus):
            return EffectObservation(intent_id=key, status=raw, verified=True)
        if isinstance(raw, bool):
            return EffectObservation(
                intent_id=key,
                status=EffectStatus.SUCCEEDED if raw else EffectStatus.UNKNOWN,
                verified=True,
            )
        if isinstance(raw, tuple) and len(raw) >= 1:
            status = raw[0]
            summary = str(raw[1]) if len(raw) > 1 else ""
            if isinstance(status, str):
                with_status = _coerce_status(status)
                return EffectObservation(
                    intent_id=key,
                    status=with_status,
                    result_summary=summary,
                    verified=with_status is not EffectStatus.UNKNOWN,
                )
            if isinstance(status, EffectStatus):
                return EffectObservation(
                    intent_id=key,
                    status=status,
                    result_summary=summary,
                    verified=status is not EffectStatus.UNKNOWN,
                )
        if isinstance(raw, str):
            status = _coerce_status(raw)
            return EffectObservation(
                intent_id=key,
                status=status,
                result_summary=raw if status is EffectStatus.UNKNOWN else "",
                verified=status is not EffectStatus.UNKNOWN,
            )
        return EffectObservation(intent_id=key, status=EffectStatus.UNKNOWN)

    def reconcile_record(self, record: IdempotencyRecord) -> ReconciliationOutcome:
        """Reconcile one journal record and update the ledger when resolved."""
        intent = self._intent_from_record(record)
        if record.status == "succeeded":
            observation = EffectObservation(
                intent_id=record.key,
                status=EffectStatus.SUCCEEDED,
                result_summary=record.result_summary,
                verified=True,
            )
            return ReconciliationOutcome(record.key, intent, observation, resolved=True)
        if record.status == "failed":
            observation = EffectObservation(
                intent_id=record.key,
                status=EffectStatus.FAILED,
                result_summary=record.result_summary,
                verified=True,
            )
            return ReconciliationOutcome(record.key, intent, observation, resolved=True)

        observation = EffectObservation(intent_id=record.key, status=EffectStatus.UNKNOWN)
        detail = "no verifier registered; external verification required"
        if self.verifier is not None:
            try:
                raw = self.verifier(record)
                observation = self._normalize(record.key, raw)
                detail = "reconciled by verifier" if observation.resolved else "verifier could not resolve effect"
            except Exception as exc:
                detail = f"verifier failed: {type(exc).__name__}"
                observation = EffectObservation(intent_id=record.key, status=EffectStatus.UNKNOWN)

        if observation.status is EffectStatus.SUCCEEDED:
            self.ledger.mark_result(
                record.key,
                "succeeded",
                observation.result_summary,
                record.turn_key,
            )
            observation.status = EffectStatus.RECONCILED
            return ReconciliationOutcome(
                record.key, intent, observation, resolved=True, detail=detail
            )
        if observation.status is EffectStatus.FAILED:
            self.ledger.mark_result(
                record.key,
                "failed",
                observation.result_summary or observation.error_code,
                record.turn_key,
            )
            observation.status = EffectStatus.RECONCILED
            return ReconciliationOutcome(
                record.key, intent, observation, resolved=True, detail=detail
            )
        return ReconciliationOutcome(
            record.key, intent, observation, resolved=False, detail=detail
        )

    def reconcile_all(self) -> list[ReconciliationOutcome]:
        """Reconcile every ``unknown`` record in the ledger."""
        return [self.reconcile_record(record) for record in self.ledger.unknown_records()]

    def reconcile_key(self, key: str) -> ReconciliationOutcome | None:
        """Reconcile one journal key, returning ``None`` when absent."""
        record = self.ledger.lookup(key)
        if record is None:
            return None
        return self.reconcile_record(record)


def _coerce_status(raw: str) -> EffectStatus:
    normalized = raw.strip().lower()
    if normalized in {"succeeded", "success", "ok", "applied", "reconciled"}:
        return EffectStatus.SUCCEEDED
    if normalized in {"failed", "failure", "error", "not_applied"}:
        return EffectStatus.FAILED
    return EffectStatus.UNKNOWN

def sweep_crash_residue(session_dir: Any = None) -> list[dict[str, Any]]:
    """Sweep crash-residue effect records after a restart.

    Scans every session's append-only idempotency journal under the data root
    (or one explicit session directory) and returns the latest ``unknown``
    records.  A marker file ``effects_sweep.json`` records what still requires
    external verification; records are never optimistically marked succeeded.
    """
    from encre.kernel.services import get_store
    from encre.storage.io import read_jsonl, write_json
    from encre.storage.keys import storage_key
    from encre.storage.session_store import iter_session_store_roots

    try:
        store = get_store()
        if session_dir is not None:
            keys = [str(session_dir)]
        else:
            keys = [
                entry.key
                for root in iter_session_store_roots()
                for entry in store.list(root)
                if entry.is_dir
            ]
    except Exception:
        return []

    swept_at = time.time()
    pending: list[dict[str, Any]] = []
    for key in keys:
        journal = storage_key(key, "idempotency.jsonl")
        if not store.exists(journal):
            continue
        latest: dict[str, dict[str, Any]] = {}
        try:
            for record in read_jsonl(journal):
                if not isinstance(record, dict):
                    continue
                record_key = str(record.get("key", ""))
                if record_key:
                    latest[record_key] = record
        except Exception:
            continue
        unknown = [
            {
                "key": item_key,
                "session_dir": key,
                "tool_name": str(record.get("tool_name", "")),
                "capability_id": str(record.get("capability_id", "")),
                "side_effect": str(record.get("side_effect", "")),
                "turn_key": str(record.get("turn_key", "")),
                "status": "unknown",
                "requires_external_verification": True,
                "swept_at": swept_at,
            }
            for item_key, record in latest.items()
            if record.get("status") == "unknown"
        ]
        if unknown:
            try:
                write_json(
                    storage_key(key, "effects_sweep.json"),
                    {"swept_at": swept_at, "unknown": unknown},
                )
            except Exception as exc:
                logger.warning("Failed to write effects sweep marker under {}: {}", key, exc)
            pending.extend(unknown)
    return pending
