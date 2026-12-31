# `harness/encre/triggers/model.py`

**Purpose** — Declarative model for triggers and subscriptions.

| Field | Value |
|---|---|
| Package | `harness.encre.triggers` |
| Size | 153 lines |
| Tag | — |
| `__all__` | — |
| Source | [model.py](../../../harness/encre/triggers/model.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `NotifyPolicy` | class | `class NotifyPolicy` | When a finished or changed thing may reach the user. | PUBLIC |
| `TriggerSource` | class | `class TriggerSource` | Where a subscription's events come from. | PUBLIC |
| `Action` | class | `class Action` | What a subscription does when its event fires. | PUBLIC |
| `Subscription` | class | `class Subscription` | One logical trigger subscription. | PUBLIC |
| `should_notify` | function | `def should_notify(policy: NotifyPolicy \| str, *, changed: bool, failed: bool) -> bool` | Decide whether an occurrence may be voiced, per :class:`NotifyPolicy`. | PUBLIC |

## Classes

### `NotifyPolicy` (enum.Enum)

Visibility: **PUBLIC** · When a finished or changed thing may reach the user.

### `TriggerSource` (enum.Enum)

Visibility: **PUBLIC** · Where a subscription's events come from.

### `Action` (enum.Enum)

Visibility: **PUBLIC** · What a subscription does when its event fires.

### `Subscription`

Visibility: **PUBLIC** · One logical trigger subscription.

| Field | Type | Default |
|---|---|---|
| `owner` | `str` | ```` |
| `source` | `TriggerSource` | ```` |
| `kinds` | `tuple[str, ...]` | ```` |
| `action` | `Action` | `Action.WAKE_AGENT` |
| `name` | `str` | `''` |
| `notify_policy` | `NotifyPolicy` | `NotifyPolicy.ON_CHANGE` |
| `filter` | `Callable[[Any], bool] \| None` | `None` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `key` | `def key() -> tuple[str, str, str, str, str]` | Stable identity used by the registry to deduplicate. | PUBLIC |
| `matches` | `def matches(kind: str, payload: Any=None) -> bool` | Whether ``kind`` (and optionally the payload) passes this sub. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `should_notify` | `def should_notify(policy: NotifyPolicy \| str, *, changed: bool, failed: bool) -> bool` | Decide whether an occurrence may be voiced, per :class:`NotifyPolicy`. | PUBLIC |
