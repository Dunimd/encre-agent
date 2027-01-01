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

# ---------------------------------------------------------------------------
# Module-level telemetry: per-session and cross-session instrumentation.
#
# ``EncreTelemetry`` records tool calls, permission decisions, turn
# metrics, backend retries, and context-usage breakdowns for a single
# agent session.  Every record is encrypted and persisted as one JSON
# line in ``<data_dir>/telemetry/<session_id>.jsonl``.  A companion
# cumulative-counter file (``telemetry/cumulative.json``) survives
# individual session deletion so cross-session totals (tokens, cost,
# tool-call breakdown) are always available.
#
# Secrets are stripped from every persisted text payload via a two-tier
# redactor: structured credential regexes run unconditionally, while a
# context-gated Shannon-entropy pass catches high-entropy quoted strings
# only on lines that already carry a secret-keyed keyword.
# ---------------------------------------------------------------------------
import contextlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from encre.events.retry import RetryObservation
from encre.kernel.services import get_store
from encre.logging_config import get_logger
from encre.policy_version import policy_versions_stamped
from encre.safety import redact_text
from encre.storage.io import read_jsonl_lines

logger = get_logger("encre.telemetry")


# Cost tracking has no built-in price table: pricing is user-supplied model
# metadata (``ModelInfo.pricing_input_per_1m`` / ``pricing_output_per_1m``).
# Models without a registered price record cost 0.0 instead of being matched
# by name.


def _compute_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Return the USD cost for *model*'s token usage, 0.0 if unpriced.

    The base ships no price table: pricing comes from the model metadata
    registered by the user.  Unknown models cost 0.0 -- no name matching is
    performed.
    """
    if not model:
        return 0.0
    try:
        from encre.backends.registry import resolve_model_info

        info = resolve_model_info(model)
    except Exception:
        logger.debug("pricing lookup failed", exc_info=True)
        return 0.0
    return (input_tokens / 1_000_000.0) * float(info.pricing_input_per_1m) + (
        output_tokens / 1_000_000.0
    ) * float(info.pricing_output_per_1m)


def _usage_cache_stats(token_usage: dict[str, Any] | None) -> dict[str, Any]:
    """Derive canonical token and prompt-cache figures for one turn.

    ``input_tokens_total`` (written by :func:`encre.backends.base.normalize_usage`)
    is the full prompt token count, so ``cache_hit_tokens / input_tokens``
    can never exceed 100%.  Legacy turn records written before that field
    existed need two repairs:

    * Anthropic-style payloads kept uncached-only ``input_tokens`` next to
      the separate cache figures; when a cache-creation count is present or
      cache reads exceed ``input_tokens`` the prompt total is reconstructed
      as ``input + cache_read + cache_creation``.
    * DeepSeek-style payloads report ``total_tokens = input + output`` with
      ``input_tokens`` already being the full prompt, and old normalization
      summed alias fields for the same cache count (``prompt_cache_hit_tokens``
      + ``prompt_tokens_details.cached_tokens``).  Those records show a cache
      read above ``input_tokens`` while still obeying the OpenAI total-token
      identity; the true hit count is half of the recorded value.

    The rate is always clamped to ``[0, 1]`` so no historical record can
    report an impossible hit rate.

    Args:
        token_usage: A turn's ``token_usage`` mapping (raw or normalized).

    Returns:
        A dict with ``input_tokens`` (canonical prompt total),
        ``output_tokens``, ``total_tokens``, ``cache_hit_tokens`` and
        ``cache_hit_rate`` (0..1).
    """
    if not isinstance(token_usage, dict):
        token_usage = {}
    inp = int(token_usage.get("input_tokens", token_usage.get("prompt_tokens", 0)) or 0)
    out = int(token_usage.get("output_tokens", token_usage.get("completion_tokens", 0)) or 0)
    cache_read = max(0, int(token_usage.get("cache_read_input_tokens", 0) or 0))
    cache_creation = max(0, int(token_usage.get("cache_creation_input_tokens", 0) or 0))
    raw_total = token_usage.get("input_tokens_total")
    reported_total = token_usage.get("total_tokens")
    if isinstance(raw_total, (int, float)) and raw_total > 0:
        total_input = int(raw_total)
    else:
        openai_total_identity = (
            cache_creation == 0
            and cache_read > inp
            and cache_read <= inp * 2 + 64
            and isinstance(reported_total, (int, float))
            and reported_total > 0
            and abs(reported_total - (inp + out)) <= max(2, inp * 0.01)
        )
        if openai_total_identity:
            cache_read = min(inp, cache_read // 2)
            total_input = inp
        elif cache_creation > 0 or cache_read > inp:
            total_input = inp + cache_read + cache_creation
        else:
            total_input = inp
    total_input = max(total_input, cache_read)
    hit = min(cache_read, total_input)
    rate = round(hit / total_input, 4) if total_input > 0 else 0.0
    if not isinstance(reported_total, (int, float)) or reported_total <= 0:
        total_tokens = total_input + out
    else:
        total_tokens = reported_total
    return {
        "input_tokens": total_input,
        "output_tokens": out,
        "total_tokens": int(total_tokens),
        "cache_hit_tokens": hit,
        "cache_hit_rate": max(0.0, min(1.0, rate)),
    }


@dataclass
class ToolCallRecord:
    """Snapshot of a single tool invocation's timing and outcome.

    Appended to ``EncreTelemetry.tool_calls`` on every tool dispatch and
    later rolled up into the session summary (count, latency averages,
    success rate).
    """
    tool_name: str
    latency_ms: float
    success: bool
    timestamp: float = field(default_factory=time.time)
    tokens_used: int = 0
    error_message: str = ""


@dataclass
class PermissionDecisionRecord:
    """One permission decision for a tool call.

    ``effect`` is the final outcome (``allow`` / ``ask`` / ``deny``) and
    ``source`` records which layer decided it: ``rule_exact`` /
    ``rule_wildcard`` (structured permission rules), ``default_effect``
    (the configured default effect), ``classifier``
    (autosafety risk classifier / mode-aware engine flow) or
    ``fallback_ask`` (permission check unavailable, degraded to ask).
    """

    tool_name: str
    effect: str
    source: str
    matched_rule: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class TurnRecord:
    """Summary of one agent turn (a single LLM request/response cycle).

    Captures the turn ordinal, event count, wall-clock latency, whether
    context compaction was triggered, token usage, model, and channel so
    that turn-level analytics can be computed without re-scanning the raw
    event log.
    """
    turn_number: int
    event_count: int
    latency_ms: float
    compact_triggered: bool = False
    token_usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    channel: str = ""
    timestamp: float = field(default_factory=time.time)


def _redact_strings(node: Any) -> int:
    """Redact every string payload in *node* in place; return the count."""
    total = 0
    if isinstance(node, dict):
        for key, value in list(node.items()):
            if isinstance(value, str):
                node[key], n = redact_text(value)
                total += n
            else:
                total += _redact_strings(value)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            if isinstance(value, str):
                node[i], n = redact_text(value)
                total += n
            else:
                total += _redact_strings(value)
    return total


class EncreTelemetry:
    """Per-session telemetry collector with encrypted JSONL persistence.

    Each ``EncreTelemetry`` instance represents one agent session and
    accumulates structured records (tool calls, permission decisions,
    turns, retries, context breakdowns) in memory.  On each write the
    record is stamped with the policy-version registry, secret-redacted,
    optionally buffered for OTLP export, encrypted, and appended to the
    session's JSONL file.

    Cumulative counters are persisted to a shared file that survives
    session deletion, enabling cross-session usage reporting without
    re-scanning every JSONL file.  The optional OTLP exporter (see
    :mod:`encre.telemetry.otlp`) can push records to an external collector
    via HTTP when configured.

    All write paths are wrapped in exception guards: telemetry failures
    never propagate to the caller, so a broken log directory or
    misconfigured collector cannot crash the agent loop.
    """

    def __init__(
        self,
        enabled: bool = True,
        session_id: str = "",
        parent_session_id: str = "",
        otlp_config: Any = None,
    ) -> None:
        self.enabled = enabled
        self.session_id = session_id or str(int(time.time() * 1000))
        self.parent_session_id = parent_session_id
        self.tool_calls: list[ToolCallRecord] = []
        self.permission_decisions: list[PermissionDecisionRecord] = []
        self.turns: list[TurnRecord] = []
        self.retries: list[RetryObservation] = []
        self.prompt_cache_reports: list[dict[str, Any]] = []
        self.total_redactions: int = 0  # secret redaction replacements
        self._session_started_at: float = time.time()
        self._output_dir: str = ""
        self._session_cost_usd: float = 0.0  # restored from JSONL on resume
        self._current_channel: str = ""
        self._current_model: str = ""  # set on each turn; inherited by tool calls
        # Policy version stamp (Task 8.1): the registry is computed once per
        # process at module import; this per-instance copy keeps the in-place
        # secret redactor from ever mutating shared state.
        self._policy_versions: dict[str, str] = policy_versions_stamped()
        # Optional OTLP/HTTP logs exporter (config-driven).  ``None`` unless
        # explicitly enabled -- zero overhead (no thread, no buffering).
        self._otlp: Any = None
        if enabled and otlp_config is not None:
            try:
                from encre.telemetry.otlp import build_otlp_exporter
                self._otlp = build_otlp_exporter(
                    otlp_config, session_id=self.session_id,
                )
            except Exception:
                self._otlp = None

    def _ensure_output(self) -> None:
        """Resolve the telemetry logical namespace (the store owns its location)."""
        if self._output_dir:
            return
        self._output_dir = "telemetry"

    def _write_jsonl(self, record: dict[str, Any]) -> None:
        """Serialize, redact, encrypt, and append one telemetry record.

        The record is stamped with the current policy-version registry,
        passed through the secret-redaction pipeline, optionally buffered
        for OTLP export, encrypted, and appended to the session JSONL
        file.  Any I/O or encryption failure is silently swallowed so
        telemetry write errors never crash the agent loop.
        """
        if not self._output_dir:
            self._ensure_output()
        try:
            from encre.storage.keys import storage_key

            _path = storage_key(self._output_dir, f"{self.session_id}.jsonl")
            # Stamp every persisted record with the policy version registry
            # (Task 8.1) -- the common write path covers all record kinds.
            record.setdefault("policy_versions", self._policy_versions)
            # Secret redaction: strip credential-looking material from every
            # text payload before it reaches the log file, and accumulate
            # the replacement count on the record and the session total.
            redactions = _redact_strings(record)
            if redactions:
                record["redactions"] = redactions
                self.total_redactions += redactions
            # Opt-in OTLP export: the (already redacted) record is buffered
            # for the background logs exporter; failures degrade silently.
            if self._otlp is not None:
                self._otlp.append(record)
            line = json.dumps(record, ensure_ascii=False)
            try:
                # The store encrypts each appended line; a failure is dropped
                # rather than persisted as plaintext or crashing the loop.
                get_store().append(str(_path), line.encode("utf-8"))
            except Exception:
                logger.error("telemetry: failed to persist record", exc_info=True)
                return
        except Exception as exc:
            logger.debug("telemetry record write failed (non-fatal): %s", exc)

    def add_redaction_count(self, n: int) -> None:
        """Accumulate *n* out-of-band secret-redaction replacements.

        Redactions applied outside ``_write_jsonl`` (e.g. session-history
        redaction in ``EncreSession.add_tool_result``) funnel their
        replacement counts here so they land in the same
        ``total_redactions`` channel reported by ``get_summary``.  A
        non-positive count is a no-op, and a disabled telemetry instance
        records nothing (matching ``record_tool_call`` semantics).
        """
        if self.enabled and n > 0:
            self.total_redactions += n

    def record_tool_call(
        self,
        tool_name: str,
        latency_ms: float,
        success: bool = True,
        tokens_used: int = 0,
        error_message: str = "",
    ) -> None:
        """Record a single tool invocation with its latency and outcome.

        Creates a :class:`ToolCallRecord`, appends it to the in-memory
        list, writes the event to the JSONL log, and updates the
        persistent cumulative counter.  No-ops when telemetry is
        disabled.
        """
        if not self.enabled:
            return
        record = ToolCallRecord(
            tool_name=tool_name,
            latency_ms=latency_ms,
            success=success,
            tokens_used=tokens_used,
            error_message=error_message,
        )
        self.tool_calls.append(record)
        entry = {
            "event": "tool_call",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": record.timestamp,
            "tool_name": record.tool_name,
            "latency_ms": record.latency_ms,
            "success": record.success,
            "tokens_used": record.tokens_used,
            "error": record.error_message or None,
            "model": self._current_model or None,
            "channel": self._current_channel or None,
        }
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)
        self._update_cumulative_from_tool_call(tool_name)

    def record_permission_decision(
        self,
        tool_name: str,
        effect: str,
        source: str,
        matched_rule: str = "",
    ) -> None:
        """Record one permission decision for a tool call.

        Args:
            tool_name: Name of the tool the decision was made for.
            effect: Final outcome: ``allow`` / ``ask`` / ``deny``.
            source: Decision layer: ``rule_exact`` / ``rule_wildcard`` /
                ``default_effect`` / ``classifier`` / ``fallback_ask``.
            matched_rule: Human-readable description of the winning
                permission rule (empty when no rule matched).
        """
        if not self.enabled:
            return
        record = PermissionDecisionRecord(
            tool_name=tool_name,
            effect=effect,
            source=source,
            matched_rule=matched_rule,
        )
        self.permission_decisions.append(record)
        entry = {
            "event": "permission_decision",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": record.timestamp,
            "tool_name": record.tool_name,
            "effect": record.effect,
            "source": record.source,
            "matched_rule": record.matched_rule or None,
            "model": self._current_model or None,
            "channel": self._current_channel or None,
        }
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)

    def record_context_breakdown(self, sections: dict[str, int]) -> None:
        """Record the per-section token breakdown of a compiled context.

        Emitted by the prompt phase after :func:`encre.context_compiler.
        compile_context` so the compiled context's composition (identity /
        safety rules / steering / history / retrieved memory / tool
        results / background) is traceable per turn.

        Args:
            sections: Mapping of section name -> actual token count.
        """
        if not self.enabled or not sections:
            return
        entry = {
            "event": "context_breakdown",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": time.time(),
            "sections": {str(k): int(v) for k, v in sections.items()},
            "total_tokens": sum(int(v) for v in sections.values()),
            "model": self._current_model or None,
        }
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)

    def record_context_usage(self, usage: dict[str, Any]) -> None:
        """Record the per-request context-usage composition.

        Emitted by the prompt phase after every
        :func:`encre.context_compiler.compute_context_usage` call so the
        request's category composition (system prompt / messages / tools
        split by connector kind / skills / free space) is traceable per
        turn and shippable to the frontend context-usage display.

        Args:
            usage: The breakdown dict produced by
                :func:`encre.context_compiler.compute_context_usage`.
        """
        if not self.enabled or not usage:
            return
        entry = {
            "event": "context_usage",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": time.time(),
            "context_window": int(usage.get("context_window") or 0),
            "system_prompt_tokens": int(usage.get("system_prompt_tokens") or 0),
            "messages_tokens": int(usage.get("messages_tokens") or 0),
            "tools_tokens": dict(usage.get("tools_tokens") or {}),
            "skills_tokens": int(usage.get("skills_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
            "free_tokens": usage.get("free_tokens"),
            "model": self._current_model or None,
        }
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)

    def record_turn(
        self,
        turn_number: int,
        event_count: int,
        latency_ms: float,
        compact_triggered: bool = False,
        token_usage: dict[str, int] | None = None,
        model: str = "",
        channel: str = "",
    ) -> None:
        """Record one completed agent turn with latency, tokens, and cost.

        Stores a :class:`TurnRecord` for in-memory aggregation, remembers
        the active model and channel so subsequent tool calls inherit
        them, computes the per-turn USD cost, updates the persistent
        cumulative counter, and writes the event to the JSONL log.
        """
        if not self.enabled:
            return
        token_usage = token_usage or {}
        # Inherit the last known model when a turn carries no model id (e.g.
        # a follow-up backend call or internal turn): it is still usage of the
        # model that is actually running, never a separate "unknown" bucket.
        effective_model = model or self._current_model
        record = TurnRecord(
            turn_number=turn_number,
            event_count=event_count,
            latency_ms=latency_ms,
            compact_triggered=compact_triggered,
            token_usage=token_usage,
            model=effective_model,
            channel=channel,
        )
        self.turns.append(record)
        # Remember the active model/channel so tool calls that follow this
        # turn (and any tool-only sessions launched from here) inherit them.
        if effective_model:
            self._current_model = effective_model
        if channel:
            self._current_channel = channel
        # Cost tracking: price this turn's tokens against the model.
        inp = token_usage.get("input_tokens", token_usage.get("prompt_tokens", 0)) or 0
        out = token_usage.get("output_tokens", token_usage.get("completion_tokens", 0)) or 0
        cost = _compute_cost_usd(effective_model, inp, out)
        self._session_cost_usd += cost
        entry = {
            "event": "turn",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": record.timestamp,
            "turn_number": record.turn_number,
            "event_count": record.event_count,
            "latency_ms": record.latency_ms,
            "compact_triggered": record.compact_triggered,
            "token_usage": record.token_usage,
            "model": record.model,
            "channel": record.channel,
            "cost_usd": round(cost, 6),
        }
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)
        self._update_cumulative_from_turn(token_usage, model, cost)

    def record_retry(
        self,
        attempt: int,
        error_type: str,
        error_detail: str,
        delay_s: float,
    ) -> None:
        """Record a backend retry event."""
        if not self.enabled:
            return
        record = RetryObservation(
            attempt=attempt,
            error_type=error_type,
            error_detail=error_detail,
            delay_s=delay_s,
        )
        self.retries.append(record)
        entry = {
            "event": "retry",
            "timestamp": record.timestamp,
            "attempt": record.attempt,
            "error_type": record.error_type,
            "error_detail": record.error_detail,
            "delay_s": record.delay_s,
        }
        logger.warning(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)

    def record_prompt_cache(self, report: dict[str, Any]) -> None:
        """Record one per-request prompt-cache diagnostic report."""
        if not self.enabled or not isinstance(report, dict):
            return
        entry: dict[str, Any] = {
            "event": "prompt_cache",
            "session_id": self.session_id,
            "parent_session_id": self.parent_session_id or None,
            "timestamp": time.time(),
        }
        for key, value in report.items():
            if key not in ("event", "session_id", "timestamp"):
                entry[key] = value
        self.prompt_cache_reports.append(entry)
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)

    def get_summary(self) -> dict[str, Any]:
        """Aggregate all in-memory records into a session summary dict.

        Computes averages (latency), distributions (tool usage by name,
        retry counts by error detail), totals (tokens, events,
        compactions), and the session-wide cache-hit rate.  The result
        is also written as a ``session_summary`` event by :meth:`flush`.
        """
        total_tool_calls = len(self.tool_calls)
        successful_tool_calls = sum(1 for t in self.tool_calls if t.success)
        failed_tool_calls = total_tool_calls - successful_tool_calls
        tool_latencies = [t.latency_ms for t in self.tool_calls]
        avg_tool_latency = sum(tool_latencies) / len(tool_latencies) if tool_latencies else 0.0

        total_turns = len(self.turns)
        turn_latencies = [t.latency_ms for t in self.turns]
        avg_turn_latency = sum(turn_latencies) / len(turn_latencies) if turn_latencies else 0.0
        total_events = sum(t.event_count for t in self.turns)
        compactions = sum(1 for t in self.turns if t.compact_triggered)
        session_duration_s = time.time() - self._session_started_at

        tool_usage: dict[str, int] = {}
        for t in self.tool_calls:
            tool_usage[t.tool_name] = tool_usage.get(t.tool_name, 0) + 1

        total_retries = len(self.retries)
        retry_by_type: dict[str, int] = {}
        for r in self.retries:
            retry_by_type[r.error_detail] = retry_by_type.get(r.error_detail, 0) + 1

        session_input_tokens = 0
        session_cache_hit_tokens = 0
        for t in self.turns:
            stats = _usage_cache_stats(t.token_usage)
            session_input_tokens += stats["input_tokens"]
            session_cache_hit_tokens += stats["cache_hit_tokens"]

        return {
            "session_duration_s": session_duration_s,
            "total_turns": total_turns,
            "total_tool_calls": total_tool_calls,
            "successful_tool_calls": successful_tool_calls,
            "failed_tool_calls": failed_tool_calls,
            "avg_tool_latency_ms": round(avg_tool_latency, 2),
            "avg_turn_latency_ms": round(avg_turn_latency, 2),
            "total_events": total_events,
            "compactions": compactions,
            "tool_usage": tool_usage,
            "total_retries": total_retries,
            "retry_by_error": retry_by_type,
            "session_cost_usd": round(self._session_cost_usd, 6),
            "session_input_tokens": session_input_tokens,
            "session_cache_hit_tokens": session_cache_hit_tokens,
            "session_cache_hit_rate": round(
                session_cache_hit_tokens / session_input_tokens, 4
            ) if session_input_tokens else 0.0,
            "prompt_cache_requests": len(self.prompt_cache_reports),
            "prompt_cache": (
                dict(self.prompt_cache_reports[-1])
                if self.prompt_cache_reports
                else None
            ),
            "total_redactions": self.total_redactions,
        }

    def flush(self) -> dict[str, Any]:
        """Write a final ``session_summary`` event and return the summary.

        Calls :meth:`get_summary`, persists it to the JSONL log, triggers
        a best-effort OTLP final flush, and dispatches a fire-and-forget
        OTLP session-summary export (when configured).  Safe to call
        multiple times; each call appends a new summary record.
        """
        summary = self.get_summary()
        entry = {"event": "session_summary", "session_id": self.session_id, "parent_session_id": self.parent_session_id or None, **summary}
        logger.debug(json.dumps(entry, ensure_ascii=False))
        self._write_jsonl(entry)
        # Best-effort final push of the buffered OTLP log records plus the
        # session-summary metrics payload through the same config-driven
        # exporter.  When no exporter is configured, fall back to the
        # env-only path (ENCRE_OTEL_ENDPOINT); both are fire-and-forget.
        if self._otlp is not None:
            with contextlib.suppress(Exception):
                self._otlp.flush()
            with contextlib.suppress(Exception):
                self._otlp.export_summary(summary, self.session_id)
        else:
            try:
                from encre.telemetry.otlp import export_session_summary

                export_session_summary(summary, self.session_id)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        return summary

    def reset(self) -> None:
        """Clear all in-memory records and reset session-start time.

        Called when a session is resumed so that post-resume activity is
        tracked from a clean slate while the cumulative counter still
        preserves historical totals.
        """
        self.tool_calls.clear()
        self.turns.clear()
        self.retries.clear()
        self.prompt_cache_reports.clear()
        self.total_redactions = 0
        self._session_started_at = time.time()
        self._session_cost_usd = 0.0

    def restore_session_cost_from_jsonl(self) -> float:
        """Recompute this session's cumulative cost from its JSONL log.

        Called when a session is resumed so ``get_summary()`` reflects the
        full session cost rather than only post-resume activity.  Reads
        each ``turn`` event's ``cost_usd`` field (falling back to recomputing
        it from the model + token_usage for older entries that predate the
        cost field) and stores the sum in ``self._session_cost_usd``.
        Returns the restored total.
        """
        if not self._output_dir:
            self._ensure_output()
        if not self._output_dir:
            self._session_cost_usd = 0.0
            return 0.0
        from encre.storage.keys import storage_key

        path = storage_key(self._output_dir, f"{self.session_id}.jsonl")
        lines = read_jsonl_lines(path)
        if not lines:
            self._session_cost_usd = 0.0
            return 0.0
        total = 0.0
        for line in lines:
            if not line.strip():
                continue
            try:
                data = json.loads(line.strip())
            except Exception:
                continue
            if not isinstance(data, dict) or data.get("event") != "turn":
                continue
            cost = data.get("cost_usd")
            if cost is None:
                tu = data.get("token_usage", {}) or {}
                inp = tu.get("input_tokens", tu.get("prompt_tokens", 0)) or 0
                out = tu.get("output_tokens", tu.get("completion_tokens", 0)) or 0
                cost = _compute_cost_usd(data.get("model", ""), inp, out)
            total += float(cost or 0)
        self._session_cost_usd = total
        return total

    # ── Persistent cumulative counters (survive session deletion) ─────

    @staticmethod
    def _cumulative_path() -> str:
        """Return the logical key of the cumulative counter JSON document."""
        from encre.storage.keys import storage_key

        return storage_key("telemetry", "cumulative.json")

    @staticmethod
    def _load_cumulative() -> dict[str, Any]:
        """Load the persistent cumulative counter file, applying defaults.

        Reads ``telemetry/cumulative.json`` and fills in any missing
        keys with zero-valued defaults.  Returns a fresh dict when the
        file does not exist or cannot be parsed.
        """
        path = EncreTelemetry._cumulative_path()
        try:
            from encre.storage.io import read_json

            data = read_json(path, default=None) or {}
            defaults = {
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_cache_hit_tokens": 0,
                "total_cache_input_tokens": 0,
                "total_tool_calls": 0,
                "tool_call_breakdown": {},
                "total_cost_usd": 0.0,
                "model_cost_breakdown": {},
            }
            legacy = "total_cache_input_tokens" not in data
            for k, v in defaults.items():
                data.setdefault(k, v)
            if legacy:
                # Files written before the canonical prompt total existed:
                # seed the cache denominator so it can never be smaller than
                # the recorded hits (keeps the rate within [0, 1]).
                data["total_cache_input_tokens"] = max(
                    int(data.get("total_input_tokens", 0) or 0),
                    int(data.get("total_cache_hit_tokens", 0) or 0),
                )
            return data
        except (FileNotFoundError, json.JSONDecodeError):
            return {
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_cache_hit_tokens": 0,
                "total_cache_input_tokens": 0,
                "total_tool_calls": 0,
                "tool_call_breakdown": {},
                "total_cost_usd": 0.0,
                "model_cost_breakdown": {},
            }

    @staticmethod
    def _save_cumulative(data: dict[str, Any]) -> None:
        """Persist the cumulative counter dict to disk.

        Writes to ``telemetry/cumulative.json`` via the storage seam
        ``write_json``.  Failures are silently swallowed so telemetry I/O
        errors never crash the agent loop.
        """
        try:
            from encre.storage.io import write_json

            write_json(EncreTelemetry._cumulative_path(), data)
        except Exception as exc:
            logger.debug("telemetry cumulative write failed (non-fatal): %s", exc)

    def _update_cumulative_from_turn(
        self,
        token_usage: dict[str, int] | None,
        model: str = "",
        cost_usd: float = 0.0,
    ) -> None:
        """Accumulate token and cost counters for one turn in the persistent store.

        Loads the cumulative counter file, adds the turn's input/output/
        cache-hit tokens and cost, updates the per-model breakdown, and
        saves the file.  Fails silently on I/O errors.
        """
        if not token_usage:
            return
        stats = _usage_cache_stats(token_usage)
        inp = stats["input_tokens"]
        out = stats["output_tokens"]
        cache_hit = stats["cache_hit_tokens"]
        cu = self._load_cumulative()
        cu["total_input_tokens"] += inp
        cu["total_output_tokens"] += out
        cu["total_cache_hit_tokens"] = cu.get("total_cache_hit_tokens", 0) + cache_hit
        cu["total_cache_input_tokens"] = cu.get("total_cache_input_tokens", 0) + inp
        cu["total_cost_usd"] = round(cu.get("total_cost_usd", 0.0) + cost_usd, 6)
        if model:
            mb = cu.setdefault("model_cost_breakdown", {})
            entry = mb.setdefault(model, {
                "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
                "cache_hit_tokens": 0,
            })
            entry.setdefault("cache_hit_tokens", 0)
            entry["input_tokens"] += inp
            entry["output_tokens"] += out
            entry["cost_usd"] = round(entry.get("cost_usd", 0.0) + cost_usd, 6)
            entry["cache_hit_tokens"] += cache_hit
        self._save_cumulative(cu)

    def _update_cumulative_from_tool_call(self, tool_name: str) -> None:
        """Increment the total tool-call counter and per-tool breakdown.

        Loads the cumulative counter file, bumps ``total_tool_calls`` and
        the per-tool-name count, and saves the file.  Fails silently on
        I/O errors.
        """
        cu = self._load_cumulative()
        cu["total_tool_calls"] += 1
        cu["tool_call_breakdown"][tool_name] = cu["tool_call_breakdown"].get(tool_name, 0) + 1
        self._save_cumulative(cu)

    @staticmethod
    def get_all_sessions_usage() -> dict[str, Any]:
        """Aggregate telemetry data across all sessions.

        Core totals (tokens, tool calls) come from persistent cumulative
        counters that survive session deletion. Model breakdown and
        per-session detail come from scanning JSONL files.
        """
        # Load persistent cumulative counters
        cumulative = EncreTelemetry._load_cumulative()

        total_input = cumulative["total_input_tokens"]
        total_output = cumulative["total_output_tokens"]
        total_cache_hit = cumulative.get("total_cache_hit_tokens", 0)
        total_tokens = total_input + total_output
        total_tool_calls = cumulative["total_tool_calls"]
        tool_call_breakdown = dict(cumulative["tool_call_breakdown"])

        # Scan JSONL files for model breakdown and session list
        telemetry_dir = "telemetry"
        model_breakdown: dict[str, dict[str, int]] = {}
        daily_usage: dict[tuple[str, str, str], dict[str, int]] = {}
        session_summaries: dict[str, dict[str, Any]] = {}
        scanned_cache_input = 0
        scanned_cache_hits = 0

        if get_store().is_dir(str(telemetry_dir)):
            for entry in sorted(
                (
                    item
                    for item in get_store().list(str(telemetry_dir))
                    if not item.is_dir and item.name.endswith(".jsonl")
                ),
                key=lambda item: item.name,
            ):
                session_id = entry.name[: -len(".jsonl")]
                lines = read_jsonl_lines(entry.key)

                session_input = 0
                session_output = 0
                session_tokens = 0
                session_cache_hit = 0
                session_tool_calls = 0
                session_tool_breakdown: dict[str, int] = {}
                session_model = ""
                session_model_tokens: dict[str, int] = {}
                session_channel = ""
                turn_count = 0
                session_first_active = 0.0
                session_last_active = 0.0
                session_cost = 0.0

                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line.strip())
                    except Exception:
                        continue

                    evt = data.get("event", "")
                    ts = data.get("timestamp", 0) or 0

                    # Track the first and last event timestamps
                    if ts:
                        if session_first_active == 0:
                            session_first_active = ts
                        if ts > session_last_active:
                            session_last_active = ts

                    if evt == "turn":
                        tu = data.get("token_usage", {}) or {}
                        stats = _usage_cache_stats(tu)
                        inp = stats["input_tokens"]
                        out = stats["output_tokens"]
                        total = stats["total_tokens"]
                        hit = stats["cache_hit_tokens"]
                        session_input += inp
                        session_output += out
                        session_tokens += total
                        session_cache_hit += hit
                        turn_count += 1
                        model = data.get("model", "") or ""
                        if model:
                            session_model = model
                            if total > 0:
                                session_model_tokens[model] = session_model_tokens.get(model, 0) + total
                        channel = data.get("channel", "") or ""
                        if channel:
                            session_channel = channel
                        # Cost: prefer the persisted cost_usd, else recompute
                        # for older entries that predate the cost field.
                        cost = data.get("cost_usd")
                        if cost is None:
                            cost = _compute_cost_usd(model, inp, out)
                        session_cost += float(cost or 0)
                        if model:
                            md = model_breakdown.setdefault(model, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0})
                            md["input_tokens"] += inp
                            md["output_tokens"] += out
                            md["total_tokens"] += total
                            md["turns"] += 1
                        # Real per-turn daily buckets keep the chart and heatmap
                        # aligned with what actually ran on each calendar day,
                        # including models removed from the config later.
                        if ts and total > 0:
                            day_key = time.strftime("%Y-%m-%d", time.localtime(float(ts)))
                            bucket_key = (day_key, model, channel or "normal")
                            bucket = daily_usage.get(bucket_key)
                            if bucket is None:
                                bucket = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0}
                                daily_usage[bucket_key] = bucket
                            bucket["input_tokens"] += inp
                            bucket["output_tokens"] += out
                            bucket["total_tokens"] += total
                            bucket["turns"] += 1

                    elif evt == "tool_call":
                        tn = data.get("tool_name", "unknown")
                        session_tool_calls += 1
                        session_tool_breakdown[tn] = session_tool_breakdown.get(tn, 0) + 1
                        # Inherit model from the tool_call payload if the
                        # session has no turn events (tool-only automation).
                        if not session_model:
                            m = data.get("model", "") or ""
                            if m:
                                session_model = m
                        if not session_channel:
                            ch = data.get("channel", "") or ""
                            if ch:
                                session_channel = ch

                    elif evt == "session_summary":
                        pass

                if session_model_tokens:
                    session_model = max(session_model_tokens.items(), key=lambda kv: kv[1])[0]
                if session_tokens > 0 or session_tool_calls > 0:
                    scanned_cache_input += session_input
                    scanned_cache_hits += session_cache_hit
                    # Fallback: use file mtime if no event timestamp found
                    if session_first_active == 0:
                        session_first_active = entry.mtime
                    if session_last_active == 0:
                        session_last_active = session_first_active
                    session_summaries[session_id] = {
                        "session_id": session_id,
                        "model": session_model,
                        "channel": session_channel or "normal",
                        "input_tokens": session_input,
                        "output_tokens": session_output,
                        "total_tokens": session_tokens,
                        "turns": turn_count,
                        "tool_calls": session_tool_calls,
                        "tool_call_breakdown": session_tool_breakdown,
                        "first_active": session_first_active,
                        "last_active": session_last_active,
                        "cost_usd": round(session_cost, 6),
                    }

        # Build sorted session list (by first_active timestamp ascending) for time-series charts
        sorted_sessions = sorted(
            session_summaries.values(),
            key=lambda s: s.get("first_active", 0) or 0,
        )

        # Prefer the scanned per-turn records (they reconcile legacy
        # Anthropic-style rows) so the headline rate stays clamped to
        # [0, 1]; fall back to cumulative counters when every session file
        # is gone.
        if scanned_cache_input > 0:
            cache_input_total = scanned_cache_input
            cache_hit_total = scanned_cache_hits
        else:
            cache_input_total = int(cumulative.get("total_cache_input_tokens", 0) or 0)
            if cache_input_total <= 0:
                cache_input_total = max(int(total_input or 0), int(total_cache_hit or 0))
            cache_hit_total = int(total_cache_hit or 0)
        cache_hit_rate = (
            round(min(cache_hit_total, cache_input_total) / cache_input_total, 4)
            if cache_input_total > 0
            else 0.0
        )

        return {
            "total_sessions": len(session_summaries),
            "total_tokens": total_tokens,
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_cache_hit_tokens": cache_hit_total,
            "cache_hit_rate": cache_hit_rate,
            "total_tool_calls": total_tool_calls,
            "tool_call_breakdown": tool_call_breakdown,
            "total_cost_usd": round(cumulative.get("total_cost_usd", 0.0), 6),
            "model_cost_breakdown": cumulative.get("model_cost_breakdown", {}),
            "model_breakdown": {
                m: v for m, v in sorted(
                    model_breakdown.items(),
                    key=lambda x: -x[1]["total_tokens"],
                )
            },
            "daily_usage": [
                {
                    "date": day_key,
                    "model": model,
                    "channel": channel,
                    "input_tokens": bucket["input_tokens"],
                    "output_tokens": bucket["output_tokens"],
                    "total_tokens": bucket["total_tokens"],
                    "turns": bucket["turns"],
                }
                for (day_key, model, channel), bucket in sorted(daily_usage.items())
            ],
            "sessions": sorted_sessions,
        }
