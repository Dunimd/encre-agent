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

__doc__ = """The single recovery engine for the agent platform.

Owns every recovery decision in one place:

* ``decide_model`` -- what the loop does when a model call fails
  (reactive compact, model fallback, network/server retry, release).
* ``decide_post_stream`` -- what the loop does after a stream finishes
  (slot escalation, max-tokens recovery, empty / truncated retry).
* ``decide_tool`` -- whether a failed tool call is retried or returned to
  the model as a terminal error.

All three share one :class:`RetryBudget`, one classification taxonomy
(:class:`encre.errors.ErrorCode`) and one :class:`RecoveryDecision`
vocabulary, so a single turn can never stack independent retry counters.
"""

import asyncio
import hashlib
import json
import random
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar

from encre.errors import (
    ErrorCategory,
    ErrorCode,
    classify_error_code,
    get_error_metadata,
    is_auth,
    is_context_overflow,
    is_network,
    is_rate_limit,
    is_server,
)
from encre.logging_config import get_logger
from encre.recovery.loop import MAX_OUTPUT_TOKENS_RECOVERY_LIMIT

logger = get_logger(__name__)

# --- Recovery limits (shared by model rounds and tool calls) ---

EMPTY_RESPONSE_RETRY_LIMIT = 2
TRUNCATED_TOOL_CALL_RETRY_LIMIT = 2
UNKNOWN_ERROR_RETRY_LIMIT = 1
NETWORK_RETRY_LIMIT = 2
SERVER_RETRY_LIMIT = 2
MAX_TOTAL_RECOVERIES_PER_TURN = 6


class RecoveryAction(str, Enum):
    """Unified decision returned by :class:`RecoveryEngine`.

    Model-round actions (consumed by the model phase): ``CONTINUE``,
    ``FALLBACK_CONTINUE``, ``COMPACT_CONTINUE``, ``CONSUMED``, ``RELEASE``,
    ``RETRY``.  Tool-call actions (consumed by :class:`RetryableExecutor`):
    ``RETRY``, ``RETRY_WITH_BACKOFF`` and ``SKIP``.  ``SKIP`` is a terminal
    failure, not a successful or degraded tool result.
    """

    CONTINUE = "continue"
    FALLBACK_CONTINUE = "fallback_continue"
    COMPACT_CONTINUE = "compact_continue"
    CONSUMED = "consumed"
    RELEASE = "release"
    RETRY = "retry"
    RETRY_WITH_BACKOFF = "retry_with_backoff"
    SKIP = "skip"


@dataclass
class RecoveryDecision:
    """Result of a recovery decision, shared by every layer.

    Attributes:
        action: What the caller should do next.
        detail: Human-readable reason (also used as the post-stream tag).
        delay: Seconds to wait before retrying.
        message: Error text to surface (terminal actions).
        error_code: Stable taxonomy code for the client.
        error_category: High-level category for the client.
    """

    action: RecoveryAction
    detail: str = ""
    delay: float = 0.0
    message: str = ""
    error_code: str = "unknown"
    error_category: str = "unknown"


class PostStreamAction(str, Enum):
    """What to do after the model finishes streaming."""

    CONTINUE = "continue"  # retry the model call
    FALL_THROUGH = "fall_through"  # proceed with normal turn processing
    STOP = "stop"  # end the session gracefully


@dataclass
class PostStreamDecision:
    """Result of post-stream recovery classification."""

    action: PostStreamAction
    message: str = ""
    detail: str = ""


@dataclass
class RecoveryState:
    """Tracks recovery state for a single tool execution within a turn."""

    tool_name: str
    tool_args: dict[str, Any]
    attempts: int = 0
    max_retries: int = 3
    last_error: str = ""
    last_category: ErrorCode = ErrorCode.UNKNOWN
    recovery_history: list[RecoveryDecision] = field(default_factory=list)
    succeeded: bool = False
    final_result: str = ""
    raw_result: Any = None


class RecoveryConfig:
    """Global recovery behavior configuration."""

    MAX_RETRIES = 3
    BASE_BACKOFF_SECONDS = 1.0
    MAX_BACKOFF_SECONDS = 60.0
    BACKOFF_MULTIPLIER = 2.0


def compute_backoff(attempt: int, base: float = 1.0, max_wait: float = 60.0) -> float:
    """Exponential backoff with jitter."""
    wait = min(base * (2**attempt), max_wait)
    # Add jitter: +/- 25%
    jitter = wait * 0.25 * (random.random() * 2 - 1)
    return max(0.0, wait + jitter)


#: Retry-family recovery actions -- every one of them consumes budget before
#: it is granted.
_RETRY_FAMILY_ACTIONS = frozenset(
    {
        RecoveryAction.RETRY,
        RecoveryAction.RETRY_WITH_BACKOFF,
    }
)

#: Error codes whose failure is deterministic-safe to retry under an
#: idempotency guard: the failure happened strictly *before* the tool could
#: apply any effect.  Everything else (timeouts, model errors, sandbox
#: failures, unknown) leaves the previous attempt's outcome uncertain.
_IDEM_SAFE_CODES = frozenset(
    {
        ErrorCode.INVALID_REQUEST,
        ErrorCode.TOOL_INPUT_INVALID,
        ErrorCode.TOOL_NOT_FOUND,
        ErrorCode.AUTH_PERMISSION,
        ErrorCode.TOOL_PERMISSION_DENIED,
        ErrorCode.AUTH_INVALID_KEY,
        ErrorCode.AUTH_EXPIRED,
        ErrorCode.AUTH_QUOTA_EXCEEDED,
    }
)

#: High-level buckets derived from the taxonomy; drives the tool decision tree.
_BUCKET_TRANSIENT = "transient"
_BUCKET_MODEL = "model"
_BUCKET_INPUT = "input"
_BUCKET_DENIED = "denied"
_BUCKET_NOT_FOUND = "not_found"
_BUCKET_TOOL = "tool"
_BUCKET_UNKNOWN = "unknown"


def _error_bucket(code: ErrorCode) -> str:
    """Map an ``ErrorCode`` onto a tool-recovery decision bucket."""
    if is_rate_limit(code) or is_network(code) or is_server(code):
        return _BUCKET_TRANSIENT
    if get_error_metadata(code).category == ErrorCategory.MODEL:
        return _BUCKET_MODEL
    if code in (ErrorCode.INVALID_REQUEST, ErrorCode.TOOL_INPUT_INVALID):
        return _BUCKET_INPUT
    if is_auth(code):
        return _BUCKET_DENIED
    if code == ErrorCode.TOOL_NOT_FOUND:
        return _BUCKET_NOT_FOUND
    if code in (ErrorCode.TOOL_EXECUTION, ErrorCode.TOOL_SANDBOX):
        return _BUCKET_TOOL
    return _BUCKET_UNKNOWN


def compute_args_hash(args: dict[str, Any]) -> str:
    """Stable short hash of a tool-args dict (content-addressed, order-free).

    Args are never stored verbatim -- only this digest is persisted, so the
    ledger carries no payloads and no secrets.
    """
    try:
        payload = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError, RecursionError):
        payload = repr(args)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class IdempotencyJournalError(RuntimeError):
    """Raised when the idempotency journal cannot be read or durably appended.

    Fail-closed by design: guarded side effects must never run when their
    intent cannot be journaled first.
    """


def make_idem_key(
    tool_name: str,
    args: dict[str, Any],
    *,
    call_id: str = "",
    session_id: str = "",
) -> str:
    """Build an idempotency key scoped by call identity and argument digest.

    With ``call_id`` the key is ``"<session>|<tool>|<call_id>|<args_hash>"``:
    retries of the *same* tool call share a key and deduplicate, whereas two
    distinct tool calls with identical arguments never suppress each other
    (even across a crash-recovery boundary).
    """
    args_hash = compute_args_hash(args)
    if call_id:
        return f"{session_id}|{tool_name}|{call_id}|{args_hash}"
    return f"{session_id}|{tool_name}|{args_hash}" if session_id else f"{tool_name}|{args_hash}"


def is_error_result(result: Any) -> bool:
    """Whether a tool's return value represents a deterministic failure.

    Recognises structured error payloads (``is_error`` flag / exception
    instances) and the canonical ``"Error: ..."`` tool error prefix.  Plain
    text that merely starts with the word ``"Error"`` (e.g. a file containing
    ``"Error handling best practices..."``) is a successful result.
    """
    if isinstance(result, BaseException):
        return True
    if isinstance(result, dict):
        return bool(result.get("is_error"))
    if hasattr(result, "is_error") and not isinstance(result, str):
        return bool(getattr(result, "is_error"))
    if isinstance(result, str):
        return result == "Error" or result.startswith("Error:")
    return False


@dataclass
class IdempotencyRecord:
    """One journal entry for a guarded tool call.

    ``key`` binds session/tool/call-id/args-hash (see :func:`make_idem_key`) so
    it is stable across restarts for the same tool call, yet distinct for two
    different calls with identical arguments.  ``turn_key`` is audit metadata.
    """

    key: str
    turn_key: str
    tool_name: str
    args_hash: str
    status: str = "unknown"  # "unknown" | "succeeded" | "failed"
    result_summary: str = ""
    result_payload: str = ""
    ts: float = field(default_factory=time.time)
    capability_id: str = ""
    side_effect: str = ""
    idempotency: str = ""
    call_id: str = ""


class IdempotencyLedger:
    """Append-only idempotency journal for guarded tool calls.

    Records live in ``<session_dir>/idempotency.jsonl`` (one JSON object per
    line, newest last) plus a bounded in-memory index of the newest
    :data:`MAX_ENTRIES` keys.  The file is never rewritten: a crash between
    ``mark_started`` and ``mark_result`` leaves an ``unknown`` record on disk,
    which is exactly the signal the executor needs to refuse a blind re-run.
    Args values are never persisted -- only :func:`compute_args_hash` digests
    and a truncated result summary.
    """

    MAX_ENTRIES = 512
    _SUMMARY_LIMIT = 500

    def __init__(self, session_key: str) -> None:
        from encre.kernel.services import get_store

        prefix = session_key.rstrip("/\\")
        self._key = f"{prefix}/idempotency.jsonl"
        self._store = get_store()
        self._index: dict[str, IdempotencyRecord] = {}
        self._order: deque[str] = deque()
        self._lock = threading.Lock()
        self._load()

    @property
    def key(self) -> str:
        """Store key of this journal."""
        return self._key

    def _load(self) -> None:
        """Rebuild the in-memory index from the journal (newest wins).

        Fail-closed: an unreadable journal or a corrupt non-empty record raises
        :class:`IdempotencyJournalError` instead of silently dropping guard
        state and risking double side effects after a crash.
        """
        try:
            raw_lines = self._store.read_lines(self._key)
        except Exception as exc:
            raise IdempotencyJournalError(
                f"IdempotencyLedger read failed: {self._key}: {exc}"
            ) from exc
        for raw in raw_lines:
            if not raw or not raw.strip():
                continue
            try:
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("journal line is not an object")
                key = str(data.get("key", ""))
                if not key:
                    raise ValueError("journal record missing key")
            except (UnicodeDecodeError, ValueError, TypeError) as exc:
                raise IdempotencyJournalError(
                    f"IdempotencyLedger corrupt journal record in {self._key}: {exc}"
                ) from exc
            if key not in self._index:
                self._order.append(key)
            self._index[key] = IdempotencyRecord(
                key=key,
                turn_key=str(data.get("turn_key", "")),
                tool_name=str(data.get("tool_name", "")),
                args_hash=str(data.get("args_hash", "")),
                status=str(data.get("status", "unknown")),
                result_summary=str(data.get("result_summary", ""))[: self._SUMMARY_LIMIT],
                result_payload=str(data.get("result_payload", "") or ""),
                ts=float(data.get("ts", 0.0)),
                capability_id=str(data.get("capability_id", "")),
                side_effect=str(data.get("side_effect", "")),
                idempotency=str(data.get("idempotency", "")),
                call_id=str(data.get("call_id", "")),
            )
        self._evict_locked()

    def _evict_locked(self) -> None:
        """Bound the in-memory index (caller holds ``_lock``)."""
        while len(self._order) > self.MAX_ENTRIES:
            oldest = self._order.popleft()
            self._index.pop(oldest, None)

    def _append_locked(self, record: IdempotencyRecord) -> None:
        """Append one record durably (caller holds ``_lock``); raise on failure."""
        payload = json.dumps(
            {
                "key": record.key,
                "turn_key": record.turn_key,
                "tool_name": record.tool_name,
                "args_hash": record.args_hash,
                "status": record.status,
                "result_summary": record.result_summary[: self._SUMMARY_LIMIT],
                "result_payload": record.result_payload,
                "ts": record.ts,
                "capability_id": record.capability_id,
                "side_effect": record.side_effect,
                "idempotency": record.idempotency,
                "call_id": record.call_id,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        try:
            self._store.append(self._key, payload)
        except Exception as exc:
            raise IdempotencyJournalError(
                f"IdempotencyLedger append failed key={record.key}: {exc}"
            ) from exc

    def lookup(self, key: str) -> IdempotencyRecord | None:
        """Return the latest record for ``key``, or ``None``."""
        with self._lock:
            return self._index.get(key)

    def records(self) -> list[IdempotencyRecord]:
        """Return a snapshot of all indexed records (oldest to newest)."""
        with self._lock:
            return [self._index[k] for k in self._order if k in self._index]

    def unknown_records(self) -> list[IdempotencyRecord]:
        """Return records left in the in-flight ``unknown`` state."""
        with self._lock:
            return [
                self._index[k]
                for k in self._order
                if k in self._index and self._index[k].status == "unknown"
            ]

    def by_call(self, call_id: str, args_hash: str = "") -> list[IdempotencyRecord]:
        """Return records matching ``call_id`` (and optionally ``args_hash``)."""
        with self._lock:
            return [
                self._index[k]
                for k in self._order
                if k in self._index
                and self._index[k].call_id == call_id
                and (not args_hash or self._index[k].args_hash == args_hash)
            ]

    def mark_started(
        self,
        key: str,
        tool_name: str,
        args: dict[str, Any],
        turn_key: str = "",
        *,
        capability_id: str = "",
        side_effect: str = "",
        idempotency: str = "",
        call_id: str = "",
    ) -> None:
        """Durably journal an in-flight attempt (status ``unknown``) first.

        The in-memory index is updated *only after* the append succeeds so a
        failed append never leaves an unpersisted phantom state in memory.
        """
        record = IdempotencyRecord(
            key=key,
            turn_key=turn_key,
            tool_name=tool_name,
            args_hash=compute_args_hash(args),
            capability_id=capability_id,
            side_effect=side_effect,
            idempotency=idempotency,
            call_id=call_id,
        )
        with self._lock:
            self._append_locked(record)
            self._index[key] = record
            if key not in self._order:
                self._order.append(key)
            self._evict_locked()

    _MAX_RESULT_PAYLOAD = 131072

    def mark_result(
        self,
        key: str,
        status: str,
        result_summary: str = "",
        turn_key: str = "",
        *,
        raw_result: Any = None,
        has_raw: bool = False,
    ) -> None:
        """Durably journal a terminal status for ``key`` (append-only)."""
        payload_json = ""
        if has_raw:
            try:
                encoded = json.dumps(raw_result, ensure_ascii=False)
            except (TypeError, ValueError, RecursionError):
                encoded = ""
            if len(encoded) <= self._MAX_RESULT_PAYLOAD:
                payload_json = encoded
        with self._lock:
            existing = self._index.get(key)
            record = IdempotencyRecord(
                key=key,
                turn_key=turn_key or (existing.turn_key if existing else ""),
                tool_name=existing.tool_name if existing else "",
                args_hash=existing.args_hash if existing else "",
                status=status,
                result_summary=result_summary[: self._SUMMARY_LIMIT],
                result_payload=payload_json,
                capability_id=existing.capability_id if existing else "",
                side_effect=existing.side_effect if existing else "",
                idempotency=existing.idempotency if existing else "",
                call_id=existing.call_id if existing else "",
            )
            self._append_locked(record)
            self._index[key] = record
            if key not in self._order:
                self._order.append(key)
            self._evict_locked()


class RetryBudget:
    """Purely numeric retry budget: per-scope turn limits + a session cap.

    No vocabulary, no heuristics -- every granted retry (model round, tool
    retry, reactive compaction) spends a counted unit.  When a scope's turn
    limit or the session total is exhausted, ``try_spend`` returns ``False``
    and the caller must degrade (skip / release) instead of looping.
    """

    #: Per-turn caps by scope.
    TURN_SCOPE_LIMITS: ClassVar[dict[str, int]] = {
        "model": 6,
        "tool": 8,
        "compact": 3,
    }
    #: Total units any single session may spend across all scopes.
    SESSION_TOTAL_LIMIT: ClassVar[int] = 40

    def __init__(self) -> None:
        self._turn_spent: dict[str, int] = {}
        self._session_spent = 0

    def reset_turn(self) -> None:
        """Clear per-turn counters (session counters are never reset)."""
        self._turn_spent.clear()

    def try_spend(self, scope: str, amount: int = 1) -> bool:
        """Spend ``amount`` units of ``scope``; ``False`` means denied.

        A denial changes no counters, so callers can retry the same spend
        after a reset without drift.
        """
        amount = max(1, int(amount))
        turn_limit = self.TURN_SCOPE_LIMITS.get(scope)
        if turn_limit is None:
            return False
        turn_used = self._turn_spent.get(scope, 0)
        if turn_used + amount > turn_limit:
            return False
        if self._session_spent + amount > self.SESSION_TOTAL_LIMIT:
            return False
        self._turn_spent[scope] = turn_used + amount
        self._session_spent += amount
        return True

    def exhausted(self, scope: str) -> bool:
        """Whether ``scope`` has no turn budget left."""
        limit = self.TURN_SCOPE_LIMITS.get(scope)
        if limit is None:
            return True
        return self._turn_spent.get(scope, 0) >= limit

    @property
    def turn_spent(self) -> dict[str, int]:
        """Snapshot of per-turn spend by scope (for audit views)."""
        return dict(self._turn_spent)

    @property
    def session_spent(self) -> int:
        """Total units spent this session."""
        return self._session_spent


class RecoveryEngine:
    """Single owner of every recovery decision and counter for one agent loop.

    Three entry points, one budget, one taxonomy:

    * :meth:`decide_model` -- a model call raised.
    * :meth:`decide_post_stream` -- a stream finished (empty / truncated /
      max-tokens).
    * :meth:`decide_tool` -- a tool call raised.

    Model-round priority (first match wins): reactive compact, model
    fallback, network retry, server retry, server fallback, auth, unknown,
    terminal.
    """

    def __init__(self, budget: RetryBudget | None = None) -> None:
        # Numeric retry budget shared by every layer of the turn.
        self.budget = budget if budget is not None else RetryBudget()

        # --- Model-round state -------------------------------------------
        self._reactive_compacted = False
        self._slot_escalated = False
        self._max_output_tokens_recovery_count = 0
        self._empty_response_retry_count = 0
        self._truncated_tool_call_retry_count = 0
        self._unknown_error_retry_count = 0
        self._network_retry_count = 0
        self._server_retry_count = 0
        self._recoveries_this_turn = 0
        self._attempt_fallback = False
        self._pool_fallbacks_this_turn = 0

        # --- Tool-call state ---------------------------------------------
        self._session_errors: int = 0
        self._max_session_errors: int = 10
        self._last_errors: list[str] = []
        self._tier_probe: Callable[[], bool] | None = None

    # --- Tier probe -----------------------------------------------------

    def set_tier_probe(self, probe: Callable[[], bool] | None) -> None:
        """Attach a callable reporting whether the active model is light-tier."""
        self._tier_probe = probe

    def _light_tier(self) -> bool:
        if self._tier_probe is None:
            return False
        try:
            return bool(self._tier_probe())
        except Exception:
            return False

    # --- Turn lifecycle -------------------------------------------------

    def reset_for_new_turn(self) -> None:
        """Reset the per-model-call recovery counters.

        The numeric :class:`RetryBudget` is deliberately NOT reset here: it is
        turn-scoped and only ``retry_engine.budget.reset_turn()`` at the turn
        boundary clears it.  Resetting counters before every backend call is
        what lets one turn re-enter the ladder while the budget still caps the
        total number of retries.
        """
        self._reactive_compacted = False
        self._slot_escalated = False
        self._max_output_tokens_recovery_count = 0
        self._empty_response_retry_count = 0
        self._truncated_tool_call_retry_count = 0
        self._unknown_error_retry_count = 0
        self._network_retry_count = 0
        self._server_retry_count = 0
        self._recoveries_this_turn = 0
        self._attempt_fallback = False
        self._pool_fallbacks_this_turn = 0

    def reset_session(self) -> None:
        """Reset tool-level session failure counters."""
        self._session_errors = 0
        self._last_errors.clear()

    def _grant_model_retry(self) -> bool:
        """Spend one ``model`` budget unit for a retry-family decision.

        Draws from the same turn ``RetryBudget`` that transport-level retries
        spend from (installed via ``RETRY_BUDGET_SINK``), and honours the shared
        ``RequestAttemptBudget`` deadline when one is active so transport and
        recovery never multiply retries or overrun a common deadline.
        """
        from encre.backends.retry import CURRENT_ATTEMPT_BUDGET

        cab = CURRENT_ATTEMPT_BUDGET.get()
        if cab is not None and cab.deadline_expired:
            return False
        return self.budget.try_spend("model")

    def can_attempt_recovery(self) -> bool:
        return self._recoveries_this_turn < MAX_TOTAL_RECOVERIES_PER_TURN

    # --- Model-round decisions -----------------------------------------

    def decide_model(
        self,
        exc: BaseException,
        *,
        error_code: ErrorCode | None = None,
        config: Any = None,
        compact_engine: Any = None,
        session: Any = None,  # noqa: ARG002 -- reserved for session-scoped recovery
        backend: Any = None,
        system_prompt: str = "",  # noqa: ARG002 -- reserved for recovery messages
        tool_call_buffers: dict | None = None,  # noqa: ARG002 -- reserved
        turn_count: int = 0,  # noqa: ARG002 -- reserved for audit
    ) -> RecoveryDecision:
        """Classify *exc* and decide what the loop should take as its next step.

        Priority order:
          1. Context overflow   -> compact and retry
          2. Rate limit         -> fallback model if available
          3. Network error      -> retry with backoff
          4. Server error       -> retry, then fallback
          5. Auth error         -> surface immediately
          6. Unknown error      -> one silent retry
          7. Otherwise          -> release to the user
        """
        code = error_code if isinstance(error_code, ErrorCode) else classify_error_code(str(exc))
        category = get_error_metadata(code).category.value

        def _decision(
            action: RecoveryAction,
            detail: str = "",
            delay: float = 0.0,
        ) -> RecoveryDecision:
            return RecoveryDecision(
                action=action,
                detail=detail,
                delay=delay,
                error_code=code.value,
                error_category=category,
            )

        if not self.can_attempt_recovery():
            # The per-turn recovery budget is spent: withhold the error
            # instead of surfacing it, so the tail of a turn that already
            # burned every recovery does not end in an error banner.
            return _decision(RecoveryAction.CONSUMED, "recovery budget exhausted")

        # 1. Reactive compact
        if is_context_overflow(code) and compact_engine is not None and backend is not None:
            if not self._grant_model_retry():
                return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
            self._recoveries_this_turn += 1
            return _decision(RecoveryAction.COMPACT_CONTINUE, "context overflow")

        # 2. Model fallback
        if (
            is_rate_limit(code)
            or get_error_metadata(code).category == ErrorCategory.MODEL
        ) and config is not None:
            from encre.recovery.loop import can_fallback

            _pool_on = getattr(config, "model_pool_enabled", True)
            _fallback_on = getattr(config, "model_pool_fallback_enabled", True)
            if _pool_on and _fallback_on and can_fallback(config):
                _max_fb = int(getattr(config, "model_pool_max_fallbacks", 0) or 0)
                if _max_fb > 0 and self._pool_fallbacks_this_turn >= _max_fb:
                    return _decision(RecoveryAction.RELEASE, "pool fallback limit reached")
                if not self._grant_model_retry():
                    return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
                self._recoveries_this_turn += 1
                self._pool_fallbacks_this_turn += 1
                self._attempt_fallback = True
                return _decision(RecoveryAction.FALLBACK_CONTINUE, "model fallback")

        # 3. Network retry
        if is_network(code) and self._network_retry_count < NETWORK_RETRY_LIMIT:
            if not self._grant_model_retry():
                return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
            self._network_retry_count += 1
            self._recoveries_this_turn += 1
            delay = min(
                0.5 * (2 ** (self._network_retry_count - 1)),
                10.0,
            ) + random.uniform(0, 0.25)
            return _decision(
                RecoveryAction.RETRY,
                f"network retry {self._network_retry_count}/{NETWORK_RETRY_LIMIT}",
                delay,
            )

        # 3.5. Server error retry
        if is_server(code) and self._server_retry_count < SERVER_RETRY_LIMIT:
            if not self._grant_model_retry():
                return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
            self._server_retry_count += 1
            self._recoveries_this_turn += 1
            delay = min(0.5 * (2 ** (self._server_retry_count - 1)), 10.0) + random.uniform(0, 0.25)
            return _decision(
                RecoveryAction.RETRY,
                f"server retry {self._server_retry_count}/{SERVER_RETRY_LIMIT}",
                delay,
            )

        # 3.6. Transient retries exhausted -> switch model
        # A model that keeps failing with 5xx/overload or with network
        # errors after its retry budget is a dead pool member: cycling to the
        # next model is exactly what the pool is for. Without the network
        # codes here those failures fell through to "release" and the pool
        # never advanced.
        if (is_server(code) or is_network(code)) and config is not None:
            from encre.recovery.loop import can_fallback

            _pool_on = getattr(config, "model_pool_enabled", True)
            _fallback_on = getattr(config, "model_pool_fallback_enabled", True)
            if _pool_on and _fallback_on and can_fallback(config):
                _max_fb = int(getattr(config, "model_pool_max_fallbacks", 0) or 0)
                if _max_fb > 0 and self._pool_fallbacks_this_turn >= _max_fb:
                    return _decision(RecoveryAction.RELEASE, "pool fallback limit reached")
                if not self._grant_model_retry():
                    return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
                self._recoveries_this_turn += 1
                self._pool_fallbacks_this_turn += 1
                self._attempt_fallback = True
                return _decision(RecoveryAction.FALLBACK_CONTINUE, "transient fallback")

        # 4. Auth -> surface
        if is_auth(code):
            return _decision(RecoveryAction.RELEASE, "auth error")

        # 5. Unknown -> one silent retry
        if (
            code == ErrorCode.UNKNOWN
            and self._unknown_error_retry_count < UNKNOWN_ERROR_RETRY_LIMIT
        ):
            if not self._grant_model_retry():
                return _decision(RecoveryAction.RELEASE, "model retry budget exhausted")
            self._unknown_error_retry_count += 1
            self._recoveries_this_turn += 1
            return _decision(
                RecoveryAction.CONTINUE,
                f"unknown retry {self._unknown_error_retry_count}/{UNKNOWN_ERROR_RETRY_LIMIT}",
            )

        # 6. Terminal
        return _decision(RecoveryAction.RELEASE)

    # --- Post-stream decisions -----------------------------------------

    def decide_post_stream(
        self,
        *,
        finish_reason: str | None = None,
        is_empty: bool = False,
        is_truncated: bool = False,
        tool_call_buffers: dict | None = None,  # noqa: ARG002 -- reserved
        text_parts: list[str] | None = None,  # noqa: ARG002 -- reserved
        thinking_parts: list[str] | None = None,  # noqa: ARG002 -- reserved
        config: Any = None,  # noqa: ARG002 -- reserved for slot escalation
        session: Any = None,  # noqa: ARG002 -- reserved
        turn_count: int = 0,  # noqa: ARG002 -- reserved for audit
    ) -> PostStreamDecision:
        """Classify post-stream conditions and decide the next action.

        Every granted retry spends one unit of the shared ``model`` retry
        budget before it is issued.  The post-stream counters reset before
        each model call (so a new round can still recover), while the turn
        budget is cumulative -- without charging it here a model that keeps
        returning empty or truncated output would retry forever.
        """
        # 1. Max output tokens
        if finish_reason in ("max_tokens", "length"):
            if not self._slot_escalated:
                if not self._grant_model_retry():
                    return PostStreamDecision(
                        PostStreamAction.STOP if is_empty else PostStreamAction.FALL_THROUGH,
                        detail="model retry budget exhausted",
                    )
                self._slot_escalated = True
                self._recoveries_this_turn += 1
                return PostStreamDecision(PostStreamAction.CONTINUE, detail="slot escalation")
            if self._max_output_tokens_recovery_count < MAX_OUTPUT_TOKENS_RECOVERY_LIMIT:
                if not self._grant_model_retry():
                    return PostStreamDecision(
                        PostStreamAction.STOP if is_empty else PostStreamAction.FALL_THROUGH,
                        detail="model retry budget exhausted",
                    )
                self._max_output_tokens_recovery_count += 1
                self._recoveries_this_turn += 1
                return PostStreamDecision(
                    PostStreamAction.CONTINUE,
                    detail=(
                        "max_tokens recovery "
                        f"{self._max_output_tokens_recovery_count}/{MAX_OUTPUT_TOKENS_RECOVERY_LIMIT}"
                    ),
                )
            if is_empty:
                return PostStreamDecision(
                    PostStreamAction.STOP,
                    detail="max_tokens recovery exhausted",
                )

        # 2. Empty response
        if is_empty:
            if self._empty_response_retry_count < EMPTY_RESPONSE_RETRY_LIMIT:
                if not self._grant_model_retry():
                    return PostStreamDecision(
                        PostStreamAction.STOP,
                        detail="model retry budget exhausted",
                    )
                self._empty_response_retry_count += 1
                self._recoveries_this_turn += 1
                return PostStreamDecision(
                    PostStreamAction.CONTINUE,
                    detail=(
                        f"empty retry {self._empty_response_retry_count}/"
                        f"{EMPTY_RESPONSE_RETRY_LIMIT}"
                    ),
                )
            return PostStreamDecision(
                PostStreamAction.STOP,
                detail="empty response retries exhausted",
            )

        # 3. Truncated tool call
        if is_truncated:
            if self._truncated_tool_call_retry_count < TRUNCATED_TOOL_CALL_RETRY_LIMIT:
                if not self._grant_model_retry():
                    return PostStreamDecision(
                        PostStreamAction.STOP,
                        detail="model retry budget exhausted",
                    )
                self._truncated_tool_call_retry_count += 1
                self._recoveries_this_turn += 1
                return PostStreamDecision(
                    PostStreamAction.CONTINUE,
                    detail=(
                        "truncated retry "
                        f"{self._truncated_tool_call_retry_count}/{TRUNCATED_TOOL_CALL_RETRY_LIMIT}"
                    ),
                )
            return PostStreamDecision(
                PostStreamAction.STOP,
                detail="truncated tool call retries exhausted",
            )

        # 4. Fall through (normal processing)
        return PostStreamDecision(PostStreamAction.FALL_THROUGH)

    # --- Tool-call decisions -------------------------------------------

    def decide_tool(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        error_message: str,
        attempt: int,
    ) -> RecoveryDecision:
        """Determine whether a failed tool call may be retried.

        Retry-family actions are granted only while the numeric retry budget
        has room.  Every other outcome is ``SKIP``: terminal failure with the
        original error intact, never a fabricated success.
        """
        logger.debug(
            "tool failure tool=%s attempt=%s error=%s",
            tool_name,
            attempt,
            error_message[:200],
        )
        decision = self._decide_tool_uncapped(tool_args, error_message, attempt)
        if decision.action in _RETRY_FAMILY_ACTIONS and not self.budget.try_spend("tool"):
            return RecoveryDecision(
                action=RecoveryAction.SKIP,
                detail="tool retry budget exhausted",
            )
        return decision

    def _decide_tool_uncapped(
        self,
        _tool_args: dict[str, Any],
        error_message: str,
        attempt: int,
    ) -> RecoveryDecision:
        """Taxonomy-driven tool decision tree (no budget accounting)."""
        code = classify_error_code(error_message)
        bucket = _error_bucket(code)

        # Only count non-transient errors -- transient errors (timeouts,
        # rate limits) are self-resolving and should not kill the session.
        if bucket not in (_BUCKET_TRANSIENT, _BUCKET_MODEL):
            self._session_errors += 1
        self._last_errors.append(error_message[:200])
        if len(self._last_errors) > 10:
            self._last_errors.pop(0)

        # Stop retrying after a sustained failure streak.  The error is still
        # returned to the model; this only prevents an unattended retry loop.
        if self._session_errors >= self._max_session_errors:
            return RecoveryDecision(
                action=RecoveryAction.SKIP,
                detail=f"Max session errors ({self._max_session_errors}) reached",
            )

        # Termination: stuck loop (same error 3+ times; light-tier models
        # repeat failing calls verbatim, so 2 in a row is enough)
        if self._is_stuck(error_message):
            return RecoveryDecision(
                action=RecoveryAction.SKIP,
                detail="Same error repeated -- retry loop refused",
            )

        # Termination: max retries per tool
        if attempt >= RecoveryConfig.MAX_RETRIES:
            return RecoveryDecision(
                action=RecoveryAction.SKIP,
                detail=f"Max retries ({attempt}) reached",
            )

        # Route by bucket
        if bucket == _BUCKET_TRANSIENT:
            delay = compute_backoff(attempt, RecoveryConfig.BASE_BACKOFF_SECONDS)
            return RecoveryDecision(
                action=RecoveryAction.RETRY_WITH_BACKOFF,
                detail=f"Transient error -- retry {attempt + 1}/{RecoveryConfig.MAX_RETRIES}",
                delay=delay,
            )

        if bucket == _BUCKET_MODEL:
            delay = compute_backoff(attempt, 2.0, 120.0)
            return RecoveryDecision(
                action=RecoveryAction.RETRY_WITH_BACKOFF,
                detail="Model/API error -- retry with longer backoff",
                delay=delay,
            )

        if bucket in (_BUCKET_INPUT, _BUCKET_DENIED, _BUCKET_NOT_FOUND, _BUCKET_TOOL):
            return RecoveryDecision(
                action=RecoveryAction.SKIP,
                detail="Deterministic tool failure -- asking the model to replan",
            )

        # UNKNOWN: the outcome may be uncertain, so the idempotency guard is
        # the sole authority on whether a retry is safe.
        if attempt == 0 and not self._light_tier():
            delay = compute_backoff(0, 1.0)
            return RecoveryDecision(
                action=RecoveryAction.RETRY_WITH_BACKOFF,
                detail="Unknown error -- retry once with backoff",
                delay=delay,
            )
        return RecoveryDecision(
            action=RecoveryAction.SKIP,
            detail="Unknown error persists -- asking model to replan",
        )

    def _is_stuck(self, _error: str) -> bool:
        window = 2 if self._light_tier() else 3
        if len(self._last_errors) < window:
            return False
        recent = self._last_errors[-window:]
        normalized = [e[:100].lower().strip() for e in recent]
        return len(set(normalized)) == 1

    @staticmethod
    def infer_correction(state: RecoveryState) -> str:
        """Derive a human-readable correction from recovery history."""
        if not state.recovery_history:
            return ""
        return RecoveryEngine._infer_from_decisions(state.recovery_history, state.tool_name)

    @staticmethod
    def infer_correction_from_history(
        recovery_history: list[RecoveryDecision],
        tool_name: str = "",
    ) -> str:
        """Derive a human-readable correction from a list of recovery decisions."""
        if not recovery_history:
            return ""
        return RecoveryEngine._infer_from_decisions(recovery_history, tool_name)

    @staticmethod
    def _infer_from_decisions(decisions: list[RecoveryDecision], _tool_name: str) -> str:
        for decision in reversed(decisions):
            if decision.action == RecoveryAction.RETRY_WITH_BACKOFF:
                return f"retry with backoff ({decision.delay:.0f}s delay)"
        last = decisions[-1]
        return f"{last.action.name}: {last.detail}" if last.detail else last.action.name

    # --- Diagnostic -----------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        return {
            "reactive_compacted": self._reactive_compacted,
            "slot_escalated": self._slot_escalated,
            "max_output_tokens_count": self._max_output_tokens_recovery_count,
            "empty_response_count": self._empty_response_retry_count,
            "truncated_tool_call_count": self._truncated_tool_call_retry_count,
            "unknown_error_count": self._unknown_error_retry_count,
            "network_retry_count": self._network_retry_count,
            "server_retry_count": self._server_retry_count,
            "recoveries_this_turn": self._recoveries_this_turn,
            "attempt_fallback": self._attempt_fallback,
            "session_errors": self._session_errors,
            "turn_spent": self.budget.turn_spent,
        }


class RetryableExecutor:
    """Wraps a tool execution function with automatic retry and recovery.

    Usage:
        executor = RetryableExecutor(recovery_engine)
        result = await executor.execute(
            tool_name="file_read",
            tool_args={"path": "/tmp/data.json"},
            execute_fn=lambda args: tool.execute(**args),
        )
    """

    def __init__(self, recovery: RecoveryEngine | None = None) -> None:
        self.recovery = recovery or RecoveryEngine()

    async def execute(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        execute_fn: Callable[[dict[str, Any]], Any],
        on_retry: Callable[[RecoveryDecision, int], None] | None = None,
        *,
        idempotency: IdempotencyLedger | None = None,
        idem_key: str = "",
        turn_key: str = "",
        capability_id: str = "",
        side_effect: str = "",
        idempotency_mode: str = "",
        call_id: str = "",
    ) -> RecoveryState:
        """Execute a tool with automatic retry/recovery.

        When ``idempotency`` is given, the call runs under a fail-closed guard:

        * ``idem_key`` is scoped by ``call_id`` (via :func:`make_idem_key`) so
          retries of the same call deduplicate while distinct calls never
          suppress each other;
        * a ``succeeded`` record for the same key replays the recorded result
          (including ``raw_result``); an ``unknown`` record for the same
          ``(call_id, content_hash)`` refuses blind re-run;
        * journal read/write failures raise :class:`IdempotencyJournalError`
          before any un-journaled side effect can run.
        """
        state = RecoveryState(tool_name=tool_name, tool_args=dict(tool_args))
        current_args = dict(tool_args)
        # Explicit idem_key="" means an unguarded (read-only / idempotent)
        # call that must not touch the journal at all.  When a caller supplies
        # a non-empty idem_key, bind call_id into its scope so identical args
        # from a different call_id never collide.
        if idempotency is not None and idem_key and call_id:
            key_parts = idem_key.split("|")
            if call_id not in key_parts:
                session_scope = key_parts[0] if len(key_parts) >= 3 else ""
                idem_key = make_idem_key(
                    tool_name,
                    current_args,
                    call_id=call_id,
                    session_id=session_scope,
                )
        guarded = idempotency is not None and bool(idem_key)
        from encre.execution.kernel import InjectedFault, fault_point

        while state.attempts < RecoveryConfig.MAX_RETRIES + 1:
            if guarded and idempotency is not None:
                if state.attempts == 0:
                    prior = idempotency.lookup(idem_key)
                    if prior is not None and prior.status == "succeeded":
                        state.succeeded = True
                        state.final_result = prior.result_summary
                        if prior.result_payload:
                            try:
                                state.raw_result = json.loads(prior.result_payload)
                            except ValueError:
                                state.raw_result = prior.result_summary
                        else:
                            state.raw_result = prior.result_summary
                        return state
                    elif prior is not None and prior.status == "unknown":
                        # Same (call_id, content_hash) never reached a terminal
                        # state: refuse blind re-run instead of guessing.
                        state.succeeded = False
                        state.final_result = (
                            "[idempotency-guard] previous attempt never reached "
                            "a terminal state (crash residue); verify the effect "
                            "externally before re-running"
                        )
                        state.raw_result = state.final_result
                        return state
                    idempotency.mark_started(
                        idem_key,
                        tool_name,
                        current_args,
                        turn_key,
                        capability_id=capability_id or tool_name,
                        side_effect=side_effect,
                        idempotency=idempotency_mode,
                        call_id=call_id,
                    )
                    fault_point("effect_intent_persisted", tool_name)
                elif state.last_category not in _IDEM_SAFE_CODES:
                    state.succeeded = False
                    state.final_result = (
                        f"{state.last_error}\n"
                        "[idempotency-guard] automatic retry refused: previous attempt "
                        f"outcome uncertain ({state.last_category.value}); refusing to "
                        "apply side effect twice"
                    )
                    state.raw_result = state.final_result
                    idempotency.mark_result(idem_key, "failed", state.final_result, turn_key)
                    return state
            try:
                fault_point("before_tool_execute", tool_name)
                result = await execute_fn(current_args)
                fault_point("after_tool_execute", tool_name)
            except InjectedFault:
                raise
            except Exception as e:
                from encre.execution.kernel import LostExecutionOwnership

                if isinstance(e, LostExecutionOwnership):
                    # Lease/fence loss is a fatal ownership failure, never a
                    # retryable tool error: abort immediately without running
                    # another side-effect attempt.
                    state.succeeded = False
                    state.final_result = str(e) or "execution ownership lost"
                    raise
                error_msg = str(e)
                state.last_error = error_msg
                state.last_category = classify_error_code(error_msg)

                decision = self.recovery.decide_tool(
                    tool_name,
                    current_args,
                    error_msg,
                    state.attempts,
                )
                state.recovery_history.append(decision)

                # A decision that stops retrying is terminal for this call:
                # journal the failure so the ledger never stays "unknown"
                # behind a completed turn.
                if (
                    guarded
                    and idempotency is not None
                    and decision.action not in _RETRY_FAMILY_ACTIONS
                ):
                    idempotency.mark_result(idem_key, "failed", error_msg, turn_key)

                if on_retry:
                    on_retry(decision, state.attempts)

                if decision.action == RecoveryAction.RETRY:
                    state.attempts += 1
                    continue

                elif decision.action == RecoveryAction.RETRY_WITH_BACKOFF:
                    await asyncio.sleep(decision.delay)
                    state.attempts += 1
                    continue

                else:
                    # Terminal failure.  Preserve the original diagnostic so
                    # the model can replan; "skip" must never look successful.
                    state.succeeded = False
                    state.final_result = error_msg
                    return state

            else:
                # ``"Error: ..."`` strings or ``is_error=True`` payloads are
                # deterministic business failures -- never retried, and never
                # confused with plain text starting with the word "Error".
                if is_error_result(result):
                    if isinstance(result, str):
                        err_text = result
                    elif isinstance(result, dict):
                        err_text = str(
                            result.get("content")
                            or result.get("error")
                            or result.get("message")
                            or result
                        )
                    else:
                        err_text = str(getattr(result, "content", None) or result)
                    state.succeeded = False
                    state.final_result = err_text
                    state.raw_result = result
                    if guarded and idempotency is not None:
                        idempotency.mark_result(
                            idem_key,
                            "failed",
                            err_text,
                            turn_key,
                            raw_result=result,
                            has_raw=True,
                        )
                    return state
                state.succeeded = True
                state.raw_result = result
                state.final_result = result if isinstance(result, str) else (str(result) if result is not None else "")
                if guarded and idempotency is not None:
                    idempotency.mark_result(
                        idem_key,
                        "succeeded",
                        state.final_result,
                        turn_key,
                        raw_result=result,
                        has_raw=True,
                    )
                return state

        state.succeeded = False
        state.final_result = f"[Exhausted] Max retries exceeded: {state.last_error}"
        if guarded and idempotency is not None:
            idempotency.mark_result(idem_key, "failed", state.final_result, turn_key)
        return state
