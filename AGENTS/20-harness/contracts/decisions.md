# `harness/encre/contracts/decisions.py`

**Purpose** — Canonical policy decision contract.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 252 lines |
| Tag | — |
| `__all__` | DecisionKind, PermissionAllow, PermissionAsk, PermissionDecision, PermissionDeny, PolicyDecision |
| Source | [decisions.py](../../../harness/encre/contracts/decisions.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DecisionKind` | class | `class DecisionKind` | The three exhaustive policy outcomes. | EXPOSED |
| `PolicyDecision` | class | `class PolicyDecision` | One auditable policy answer. | EXPOSED |
| `PermissionAllow` | class | `class PermissionAllow` | Decision: permit the tool call to run. | PUBLIC |
| `PermissionDeny` | class | `class PermissionDeny` | Decision: reject the tool call. | PUBLIC |
| `PermissionAsk` | class | `class PermissionAsk` | Decision: ask the user before running, bound to a rule id. | PUBLIC |

## Classes

### `DecisionKind` (str, Enum)

Visibility: **EXPOSED** · The three exhaustive policy outcomes.

### `PolicyDecision`

Visibility: **EXPOSED** · One auditable policy answer.

| Field | Type | Default |
|---|---|---|
| `decision` | `DecisionKind` | `` |
| `reason` | `str` | `` |
| `policy_id` | `str` | `''` |
| `risk` | `float` | `0.0` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `ts` | `float` | `field(default_factory=time.time)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `is_allowed` | `@property def is_allowed() -> bool` | True only for an explicit ``ALLOW`` (``ASK`` is not allowed yet). | PUBLIC |
| `needs_confirmation` | `@property def needs_confirmation() -> bool` | True when the caller must obtain human confirmation. | PUBLIC |
| `allow` | `@classmethod def allow(reason: str, **kwargs: Any) -> PolicyDecision` | Build an ``ALLOW`` decision. | PUBLIC |
| `ask` | `@classmethod def ask(reason: str, **kwargs: Any) -> PolicyDecision` | Build an ``ASK`` decision. | PUBLIC |
| `deny` | `@classmethod def deny(reason: str, **kwargs: Any) -> PolicyDecision` | Build a ``DENY`` decision. | PUBLIC |
| `fail_closed` | `@classmethod def fail_closed(reason: str, **kwargs: Any) -> PolicyDecision` | Build a ``DENY`` decision for an internal error (fail closed). | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-native dict representation. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> PolicyDecision` | Build a decision from :meth:`to_dict` output; unknown values deny. | PUBLIC |
| `behavior` | `@property def behavior() -> str` | Compatibility string outcome; always equals ``decision.value``. | PUBLIC |
