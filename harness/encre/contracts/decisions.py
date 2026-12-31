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

__doc__ = """Canonical policy decision contract -- the single permission decision model.

The harness has several safety layers (``safety``, ``autosafety``,
``safety_policy``, plugin guards, SSRF checks).  Every layer answers with a
:class:`PolicyDecision` (concretely one of :class:`PermissionAllow`,
:class:`PermissionAsk`, or :class:`PermissionDeny`, which all subclass
``PolicyDecision``).

There is deliberately **one** model and **one** outcome enum:

* ``DecisionKind.ALLOW.value == "allow"`` <-> ``decision.behavior == "allow"``
* ``DecisionKind.ASK.value == "ask"``     <-> ``decision.behavior == "ask"``
* ``DecisionKind.DENY.value == "deny"``   <-> ``decision.behavior == "deny"``

``PermissionDecision`` is an alias of ``PolicyDecision`` (kept for importers).
Anything that is not an explicit ``ALLOW`` must never be treated as allowed:
unknown or malformed decisions deserialize to ``DENY`` (fail closed).
"""


import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

__all__ = [
    "DecisionKind",
    "PermissionAllow",
    "PermissionAsk",
    "PermissionDecision",
    "PermissionDeny",
    "PolicyDecision",
]


class DecisionKind(str, Enum):  # noqa: UP042
    """The three exhaustive policy outcomes (values equal ``behavior`` strings)."""

    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass
class PolicyDecision:
    """One auditable policy answer.

    Args:
        decision: The outcome (``DecisionKind`` or its string value).
        reason: Human-readable justification (never empty).
        policy_id: Stable id of the rule/provider that decided.
        risk: Optional risk score in ``[0, 1]`` used for ranking/escalation.
        metadata: JSON-native supporting evidence (matched pattern, path, ...).
        ts: Decision timestamp.
        rule: Optional matched permission rule (e.g. ``Bash(npm test:*)``).
    """

    decision: DecisionKind
    reason: str
    policy_id: str = ""
    risk: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    rule: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.decision, str):
            self.decision = DecisionKind(self.decision)
        if not str(self.reason).strip():
            raise ValueError("PolicyDecision.reason must be non-empty")
        if not 0.0 <= float(self.risk) <= 1.0:
            raise ValueError("PolicyDecision.risk must be within [0, 1]")

    @property
    def behavior(self) -> str:
        """Compatibility string outcome; always equals ``decision.value``."""
        return self.decision.value

    @property
    def is_allowed(self) -> bool:
        """True only for an explicit ``ALLOW`` (``ASK`` is not allowed yet)."""
        return self.decision is DecisionKind.ALLOW

    @property
    def needs_confirmation(self) -> bool:
        """True when the caller must obtain human confirmation."""
        return self.decision is DecisionKind.ASK

    @classmethod
    def allow(cls, reason: str, **kwargs: Any) -> PolicyDecision:
        """Build an ``ALLOW`` decision (:class:`PermissionAllow`)."""
        return PermissionAllow(reason=reason, **kwargs)

    @classmethod
    def ask(cls, reason: str, **kwargs: Any) -> PolicyDecision:
        """Build an ``ASK`` decision (:class:`PermissionAsk`)."""
        return PermissionAsk(reason=reason, **kwargs)

    @classmethod
    def deny(cls, reason: str, **kwargs: Any) -> PolicyDecision:
        """Build a ``DENY`` decision (:class:`PermissionDeny`)."""
        return PermissionDeny(reason=reason, **kwargs)

    @classmethod
    def fail_closed(cls, reason: str, **kwargs: Any) -> PolicyDecision:
        """Build a ``DENY`` decision for an internal error (fail closed)."""
        return PermissionDeny(
            reason=reason or "policy evaluation failed",
            policy_id=kwargs.pop("policy_id", "") or "policy.fail_closed",
            **kwargs,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native dict representation."""
        return {
            "decision": self.decision.value,
            "behavior": self.behavior,
            "reason": self.reason,
            "policy_id": self.policy_id,
            "risk": float(self.risk),
            "metadata": self.metadata,
            "ts": self.ts,
            "rule": self.rule,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PolicyDecision:
        """Build a decision from :meth:`to_dict` output; unknown values deny."""
        raw_kind = data.get("decision", data.get("behavior", "deny"))
        try:
            kind = DecisionKind(str(raw_kind))
        except ValueError:
            kind = DecisionKind.DENY
        common: dict[str, Any] = {
            "policy_id": str(data.get("policy_id", "")),
            "risk": float(data.get("risk", 0.0) or 0.0),
            "metadata": dict(data.get("metadata") or {}),
            "ts": float(data.get("ts", 0.0) or 0.0),
            "rule": str(data.get("rule", "") or ""),
        }
        reason = str(data.get("reason") or "unrecognised decision")
        if kind is DecisionKind.ALLOW:
            return PermissionAllow(reason=reason, **common)
        if kind is DecisionKind.ASK:
            return PermissionAsk(reason=reason, **common)
        return PermissionDeny(reason=reason, **common)


class PermissionAllow(PolicyDecision):
    """Decision: permit the tool call to run."""

    def __init__(
        self,
        reason: str = "",
        *,
        rule: str = "",
        policy_id: str = "",
        risk: float = 0.0,
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
        behavior: str | None = None,
    ) -> None:
        if behavior is not None and behavior != "allow":
            raise ValueError("PermissionAllow.behavior must be 'allow'")
        super().__init__(
            decision=DecisionKind.ALLOW,
            reason=reason or "allowed by permission policy",
            policy_id=policy_id,
            risk=risk,
            metadata=dict(metadata or {}),
            ts=time.time() if ts is None else ts,
            rule=rule,
        )


class PermissionDeny(PolicyDecision):
    """Decision: reject the tool call."""

    def __init__(
        self,
        reason: str = "",
        *,
        rule: str = "",
        policy_id: str = "",
        risk: float = 0.0,
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
        behavior: str | None = None,
    ) -> None:
        if behavior is not None and behavior != "deny":
            raise ValueError("PermissionDeny.behavior must be 'deny'")
        super().__init__(
            decision=DecisionKind.DENY,
            reason=reason or "denied by permission policy",
            policy_id=policy_id,
            risk=risk,
            metadata=dict(metadata or {}),
            ts=time.time() if ts is None else ts,
            rule=rule,
        )


class PermissionAsk(PolicyDecision):
    """Decision: ask the user before running, bound to a rule id."""

    def __init__(
        self,
        reason: str = "",
        *,
        rule: str = "",
        policy_id: str = "",
        risk: float = 0.0,
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
        behavior: str | None = None,
    ) -> None:
        if behavior is not None and behavior != "ask":
            raise ValueError("PermissionAsk.behavior must be 'ask'")
        super().__init__(
            decision=DecisionKind.ASK,
            reason=reason or "confirmation required",
            policy_id=policy_id,
            risk=risk,
            metadata=dict(metadata or {}),
            ts=time.time() if ts is None else ts,
            rule=rule,
        )


#: Single decision model alias (historical name preserved for importers).
PermissionDecision = PolicyDecision
