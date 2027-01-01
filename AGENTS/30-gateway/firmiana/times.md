# `core/encre_agent/firmiana/times.py`

**Purpose** — Shared product-layer timestamp parser: accepts a Unix timestamp (number or numeric string) or an ISO 8601 datetime (naive = host local time, `Z`/offset aware kept) so model-facing surfaces (`firmiana_task.fire_at`, `firmiana_goal.due_at`) do not fail when a model passes a readable date. Empty values return `None`; invalid or non-positive values raise `ValueError`.

| Symbol | Kind | Signature | Visibility |
|---|---|---|---|
| `parse_timestamp` | function | `def parse_timestamp(value: Any, *, field: str) -> float \| None` | PUBLIC |
