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

__doc__ = """Capability Gateway V1: one admission and execution surface for tools.

Every executable capability -- builtin tools, plugin tools, MCP tools, skill
scripts and sub-agent entry points -- is described by a
:class:`CapabilityDescriptor` and admitted through :class:`CapabilityGateway`
before it runs.  The gateway owns three invariants from the core plan:

* no capability execution without a :class:`~encre.contracts.decisions.PolicyDecision`;
* schema validation and the per-call timeout happen at the same boundary;
* every write / external / irreversible effect journals an
  :class:`~encre.effects.EffectIntent` and terminal
  :class:`~encre.effects.EffectObservation` through the canonical
  :class:`~encre.recovery.IdempotencyLedger` before and after execution.

Retry policy stays in :class:`~encre.recovery.RecoveryEngine` and the retry
loop stays in :class:`~encre.recovery.RetryableExecutor`; the gateway wires
them together rather than duplicating either.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from encre.contracts.decisions import DecisionKind, PolicyDecision
from encre.effects import EffectIntent, EffectObservation, EffectStatus
from encre.errors import ErrorCode
from encre.recovery.engine import (
    IdempotencyLedger,
    RecoveryEngine,
    RecoveryState,
    RetryableExecutor,
    compute_args_hash,
)
from encre.tools.validation import validate_tool_args

from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "CapabilityAdmission",
    "CapabilityDescriptor",
    "CapabilityExecution",
    "CapabilityGateway",
    "CapabilityKind",
    "IdempotencyMode",
    "SideEffect",
]

_WRITE_TOOL_NAMES = frozenset(
    {
        "file_write",
        "file_edit",
        "write_file",
        "writeFile",
        "apply_patch",
        "bash",
        "terminal",
        "powershell",
    }
)
_IRREVERSIBLE_HINTS = ("delete", "remove", "drop", "truncate", "format", "destroy", "purge")
_EXTERNAL_HINTS = ("web_", "http", "browser", "mail", "email", "message", "rest_client", "mcp__")


class CapabilityKind(str, Enum):  # noqa: UP042
    """Execution family of a capability."""

    BUILTIN = "builtin"
    PLUGIN = "plugin"
    MCP = "mcp"
    SKILL = "skill"
    SUBAGENT = "subagent"
    EXTERNAL = "external"
    UNKNOWN = "unknown"


class SideEffect(str, Enum):  # noqa: UP042
    """Side-effect class of a capability."""

    PURE = "pure"
    READ = "read"
    WRITE = "write"
    IRREVERSIBLE = "irreversible"
    EXTERNAL = "external"


class IdempotencyMode(str, Enum):  # noqa: UP042
    """How safely a capability can be called more than once."""

    NONE = "none"
    KEYED = "keyed"
    QUERYABLE = "queryable"
    COMPENSATABLE = "compensatable"


@dataclass
class CapabilityDescriptor:
    """Static declaration of one executable capability."""

    id: str
    version: str = "1"
    kind: CapabilityKind = CapabilityKind.UNKNOWN
    side_effect: SideEffect = SideEffect.READ
    idempotency: IdempotencyMode = IdempotencyMode.NONE
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    permissions: list[str] = field(default_factory=list)
    timeout_seconds: float = 0.0
    max_output_chars: int = 0
    cost_level: str = "medium"
    retryable: bool = True
    cancellable: bool = True
    error_codes: list[str] = field(default_factory=list)
    source: str = ""

    @property
    def requires_effect_intent(self) -> bool:
        """True for any capability that may mutate state outside the process."""
        return self.side_effect in (
            SideEffect.WRITE,
            SideEffect.IRREVERSIBLE,
            SideEffect.EXTERNAL,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native representation."""
        return {
            "id": self.id,
            "version": self.version,
            "kind": self.kind.value,
            "side_effect": self.side_effect.value,
            "idempotency": self.idempotency.value,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "permissions": list(self.permissions),
            "timeout_seconds": self.timeout_seconds,
            "max_output_chars": self.max_output_chars,
            "cost_level": self.cost_level,
            "retryable": self.retryable,
            "cancellable": self.cancellable,
            "error_codes": list(self.error_codes),
            "source": self.source,
        }

    @classmethod
    def from_tool(
        cls,
        tool: Any,
        *,
        name: str = "",
        args: dict[str, Any] | None = None,
        timeout_seconds: float = 0.0,
    ) -> CapabilityDescriptor:
        """Derive a descriptor from an :class:`~encre.tools.base.EncreTool`."""
        tool_name = name or str(getattr(tool, "name", "") or "")
        lowered = tool_name.lower()
        call_args = args or {}

        raw_kind = str(getattr(tool, "source", "") or "").lower()
        if lowered.startswith("mcp__"):
            kind = CapabilityKind.MCP
        elif lowered.startswith("plugin__") or raw_kind == "plugin":
            kind = CapabilityKind.PLUGIN
        elif lowered in {"agent", "delegate", "subagent"}:
            kind = CapabilityKind.SUBAGENT
        elif lowered in {"skill", "skill_run"}:
            kind = CapabilityKind.SKILL
        elif raw_kind in {"mcp"}:
            kind = CapabilityKind.MCP
        elif raw_kind in {"builtin", "user", "system"}:
            kind = CapabilityKind.BUILTIN
        else:
            kind = CapabilityKind.UNKNOWN

        readonly = _safe_tool_predicate(tool, "is_readonly", call_args)
        destructive = _safe_tool_predicate(tool, "is_destructive", call_args)
        semantic = str(getattr(tool, "semantic_type", "") or "").lower()
        is_write = (
            lowered in _WRITE_TOOL_NAMES
            or semantic in {"write", "exec"}
            or any(hint in lowered for hint in _IRREVERSIBLE_HINTS)
        )
        is_external = (
            kind in (CapabilityKind.MCP, CapabilityKind.PLUGIN, CapabilityKind.EXTERNAL)
            or semantic == "network"
            or any(hint in lowered for hint in _EXTERNAL_HINTS)
        )
        if destructive:
            side_effect = SideEffect.IRREVERSIBLE
        elif is_external and not readonly:
            side_effect = SideEffect.EXTERNAL
        elif is_write and not readonly:
            side_effect = SideEffect.WRITE
        elif readonly or semantic in {"read", "search", "general"}:
            side_effect = SideEffect.READ
        else:
            side_effect = SideEffect.PURE

        retryability = str(getattr(tool, "retryability", "") or "").lower()
        if side_effect in (SideEffect.READ, SideEffect.PURE):
            idempotency = IdempotencyMode.KEYED
        elif retryability == "queryable":
            idempotency = IdempotencyMode.QUERYABLE
        elif retryability == "compensatable":
            idempotency = IdempotencyMode.COMPENSATABLE
        elif side_effect is SideEffect.WRITE:
            idempotency = IdempotencyMode.KEYED
        else:
            idempotency = IdempotencyMode.NONE

        permissions: list[str] = []
        if side_effect in (SideEffect.WRITE, SideEffect.IRREVERSIBLE):
            permissions.append("filesystem:write")
        if lowered in {"bash", "terminal", "powershell"}:
            permissions.append("process:execute")
        if is_external:
            permissions.append("network:external")
        if side_effect is SideEffect.IRREVERSIBLE:
            permissions.append("destructive")

        schema = getattr(tool, "input_schema", None)
        return cls(
            id=tool_name,
            kind=kind,
            side_effect=side_effect,
            idempotency=idempotency,
            input_schema=dict(schema) if isinstance(schema, dict) else {},
            permissions=permissions,
            timeout_seconds=float(timeout_seconds or 0.0),
            max_output_chars=int(getattr(tool, "max_result_size_chars", 0) or 0),
            cost_level=str(getattr(tool, "cost_level", "medium") or "medium"),
            retryable=retryability != "manual",
            source=str(getattr(tool, "source", "") or ""),
        )


def _safe_tool_predicate(tool: Any, method_name: str, args: dict[str, Any]) -> bool:
    """Call an optional tool predicate without letting it break descriptor creation."""
    method = getattr(tool, method_name, None)
    if not callable(method):
        return False
    try:
        return bool(method(args))
    except Exception:
        return False


@dataclass
class CapabilityAdmission:
    """Result of schema + policy admission for one call."""

    allowed: bool
    reason: str
    descriptor: CapabilityDescriptor
    decision: PolicyDecision
    args_hash: str = ""

    @property
    def denied(self) -> bool:
        """Inverse of :attr:`allowed`."""
        return not self.allowed


@dataclass
class CapabilityExecution:
    """Outcome of one gateway execution, carrying recovery + effect records."""

    state: RecoveryState
    descriptor: CapabilityDescriptor
    admission: CapabilityAdmission
    intent: EffectIntent | None = None
    observation: EffectObservation | None = None
    started_at: float = field(default_factory=time.time)
    latency_ms: float = 0.0

    @property
    def succeeded(self) -> bool:
        """Whether the underlying tool execution succeeded."""
        return self.state.succeeded

    @property
    def final_result(self) -> str:
        """Normalized tool result text."""
        return self.state.final_result

    @property
    def recovery_history(self) -> list[Any]:
        """Recovery decisions recorded by the executor."""
        return self.state.recovery_history

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native representation (no raw arguments)."""
        return {
            "descriptor": self.descriptor.to_dict(),
            "admission": {
                "allowed": self.admission.allowed,
                "reason": self.admission.reason,
                "decision": self.admission.decision.to_dict(),
                "args_hash": self.admission.args_hash,
            },
            "succeeded": self.succeeded,
            "attempts": self.state.attempts,
            "intent": self.intent.to_dict() if self.intent else None,
            "observation": self.observation.to_dict() if self.observation else None,
            "latency_ms": self.latency_ms,
        }


class CapabilityGateway:
    """Admission, execution and effect journaling for capabilities."""

    def __init__(
        self,
        recovery: RecoveryEngine | None = None,
        idempotency: IdempotencyLedger | None = None,
    ) -> None:
        self.recovery = recovery or RecoveryEngine()
        self.idempotency = idempotency

    def admit(
        self,
        descriptor: CapabilityDescriptor,
        tool_args: dict[str, Any],
        decision: PolicyDecision | None,
    ) -> CapabilityAdmission:
        """Validate arguments and apply the policy decision (fail closed)."""
        args_hash = compute_args_hash(tool_args or {})
        if not isinstance(decision, PolicyDecision):
            decision = PolicyDecision.fail_closed(
                "no policy decision supplied",
                policy_id="capability_gateway.admission",
            )
        if decision.decision is not DecisionKind.ALLOW:
            return CapabilityAdmission(
                allowed=False,
                reason=decision.reason or f"policy {decision.decision.value}",
                descriptor=descriptor,
                decision=decision,
                args_hash=args_hash,
            )
        if descriptor.kind is CapabilityKind.UNKNOWN and not descriptor.id:
            return CapabilityAdmission(
                allowed=False,
                reason="capability descriptor is missing id",
                descriptor=descriptor,
                decision=PolicyDecision.fail_closed(
                    "capability descriptor is missing id",
                    policy_id="capability_gateway.descriptor",
                ),
                args_hash=args_hash,
            )
        schema_error = validate_tool_args(descriptor.input_schema, tool_args)
        if schema_error:
            deny = PolicyDecision.fail_closed(
                f"invalid arguments: {schema_error}",
                policy_id="capability_gateway.schema",
            )
            return CapabilityAdmission(
                allowed=False,
                reason=deny.reason,
                descriptor=descriptor,
                decision=deny,
                args_hash=args_hash,
            )
        return CapabilityAdmission(
            allowed=True,
            reason=decision.reason,
            descriptor=descriptor,
            decision=decision,
            args_hash=args_hash,
        )

    def _effect_intent(
        self,
        descriptor: CapabilityDescriptor,
        tool_args: dict[str, Any],
        idem_key: str,
        turn_key: str,
    ) -> EffectIntent | None:
        if not descriptor.requires_effect_intent:
            return None
        return EffectIntent.create(
            descriptor.id,
            tool_args,
            side_effect=descriptor.side_effect.value,
            idempotency=descriptor.idempotency.value,
            intent_id=idem_key,
            turn_key=turn_key,
        )

    @staticmethod
    def _observation_for(
        intent: EffectIntent,
        state: RecoveryState,
    ) -> EffectObservation:
        if state.succeeded:
            return EffectObservation(
                intent_id=intent.intent_id,
                status=EffectStatus.SUCCEEDED,
                result_summary=state.final_result[:500],
                verified=True,
            )
        result = str(state.final_result or "")
        uncertain = result.startswith(("[idempotency-guard]", "[Exhausted]")) or (
            state.last_category
            not in (
                ErrorCode.INVALID_REQUEST,
                ErrorCode.TOOL_INPUT_INVALID,
                ErrorCode.TOOL_NOT_FOUND,
                ErrorCode.AUTH_PERMISSION,
                ErrorCode.TOOL_PERMISSION_DENIED,
                ErrorCode.AUTH_INVALID_KEY,
                ErrorCode.AUTH_EXPIRED,
                ErrorCode.AUTH_QUOTA_EXCEEDED,
            )
        )
        return EffectObservation(
            intent_id=intent.intent_id,
            status=EffectStatus.UNKNOWN if uncertain else EffectStatus.FAILED,
            result_summary=result[:500],
            error_code=state.last_category.value,
            verified=not uncertain,
        )

    async def execute(
        self,
        descriptor: CapabilityDescriptor,
        tool_args: dict[str, Any],
        execute_fn: Callable[[dict[str, Any]], Awaitable[Any]],
        *,
        decision: PolicyDecision | None,
        idempotency: IdempotencyLedger | None = None,
        idem_key: str = "",
        turn_key: str = "",
        timeout_seconds: float = 0.0,
        on_retry: Callable[[Any, int], None] | None = None,
        on_intent: Callable[[EffectIntent], None] | None = None,
        on_effect: Callable[[EffectIntent, EffectObservation], None] | None = None,
        call_id: str = "",
    ) -> CapabilityExecution:
        """Admit and execute one capability through the canonical retry guard."""
        started = time.time()
        admission = self.admit(descriptor, tool_args, decision)
        state = RecoveryState(tool_name=descriptor.id, tool_args=dict(tool_args))
        if admission.denied:
            state.succeeded = False
            state.final_result = f"Error: capability denied: {admission.reason}"
            return CapabilityExecution(
                state=state,
                descriptor=descriptor,
                admission=admission,
                started_at=started,
                latency_ms=(time.time() - started) * 1000,
            )

        ledger = idempotency if idempotency is not None else self.idempotency
        from encre.recovery import make_idem_key

        # Only side-effecting capabilities touch the idempotency journal.
        # Read-only / pure capabilities keep idem_key="" and pass ledger=None
        # to the retry executor so their retries are never blocked by a write
        # ledger entry (and never perform journal I/O).
        if descriptor.requires_effect_intent:
            if call_id and (not idem_key or call_id not in idem_key.split("|")):
                idem_key = make_idem_key(descriptor.id, tool_args, call_id=call_id)
        else:
            ledger = None
            idem_key = ""
        intent = self._effect_intent(descriptor, tool_args, idem_key, turn_key)
        if intent is not None:
            if ledger is None:
                state.succeeded = False
                state.final_result = (
                    "Error: capability requires an effect journal, but no idempotency "
                    "ledger is bound for this session"
                )
                state.raw_result = state.final_result
                return CapabilityExecution(
                    state=state,
                    descriptor=descriptor,
                    admission=admission,
                    intent=intent,
                    observation=EffectObservation(
                        intent_id=intent.intent_id,
                        status=EffectStatus.FAILED,
                        result_summary=state.final_result,
                        error_code=ErrorCode.INVALID_REQUEST.value,
                        verified=True,
                    ),
                    started_at=started,
                    latency_ms=(time.time() - started) * 1000,
                )
            if not intent.intent_id:
                intent.intent_id = make_idem_key(descriptor.id, tool_args, call_id=call_id)
            idem_key = intent.intent_id

        timeout = float(timeout_seconds or descriptor.timeout_seconds or 0.0)

        from encre.execution.scope import assert_side_effect_fence

        # ExecutionKernel lease fence: non-readonly side effects may only run
        # while this process still holds the live execution lease (never a
        # stale / superseded / expired fence).  Raises LostExecutionOwnership.
        if descriptor.requires_effect_intent:
            await assert_side_effect_fence()

        async def _run(args: dict[str, Any]) -> Any:
            if descriptor.requires_effect_intent:
                await assert_side_effect_fence()
            call = execute_fn(args)
            if timeout > 0:
                return await asyncio.wait_for(call, timeout=timeout)
            return await call

        if intent is not None and on_intent is not None:
            try:
                on_intent(intent)
            except Exception as exc:
                logger.debug("effect intent observer callback failed: %s", exc)
        executor = RetryableExecutor(self.recovery)
        state = await executor.execute(
            tool_name=descriptor.id,
            tool_args=tool_args,
            execute_fn=_run,
            on_retry=on_retry,
            idempotency=ledger,
            idem_key=idem_key,
            turn_key=turn_key,
            capability_id=descriptor.id,
            side_effect=descriptor.side_effect.value,
            idempotency_mode=descriptor.idempotency.value,
            call_id=call_id,
        )
        observation: EffectObservation | None = None
        if intent is not None:
            observation = self._observation_for(intent, state)
            if on_effect is not None:
                try:
                    on_effect(intent, observation)
                except Exception as exc:
                    logger.debug("effect observer callback failed: %s", exc)
            from encre.execution.kernel import fault_point

            fault_point("after_effect_observation", descriptor.id)
        return CapabilityExecution(
            state=state,
            descriptor=descriptor,
            admission=admission,
            intent=intent,
            observation=observation,
            started_at=started,
            latency_ms=(time.time() - started) * 1000,
        )
