# `harness/encre/improve/autonomy/gate.py`

**Purpose** — The Firmiana restraint gate: "may this proactive message go out *now*?"

| Field | Value |
|---|---|
| Package | `encre.improve.autonomy` |
| `__all__` | ProactiveReportGate |
| Source | [gate.py](../../../../harness/encre/improve/autonomy/gate.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProactiveReportGate` | class | `class ProactiveReportGate` | Decides whether one Firmiana message may be spoken now; never speaks itself. | EXPOSED |

## Module constants

| Name | Value |
|---|---|
| `_REPORT_ENABLED_KEY` | `'autonomy_enabled'` |
| `_REPORT_ENABLED_DEFAULT` | `True` |
| `_REPORT_QUIET_START_KEY` | `'autonomy_quiet_start'` |
| `_REPORT_QUIET_START_DEFAULT` | `0` |
| `_REPORT_QUIET_END_KEY` | `'autonomy_quiet_end'` |
| `_REPORT_QUIET_END_DEFAULT` | `7` |
| `_REPORT_DAILY_BUDGET_KEY` | `'autonomy_daily_budget'` |
| `_REPORT_DAILY_BUDGET_DEFAULT` | `6` |
| `_REPORT_MIN_GAP_DEFAULT` | `900.0` |

Reuses the internal `_hot_config` helper from `proactive.py` instead of keeping a
second copy of the hot-read logic.

## Class `ProactiveReportGate`

Visibility: **EXPOSED** · Decides whether one Firmiana message may be spoken now; never
speaks itself. Pure restraint math — no I/O, no asyncio, no model call. One instance
per process (owned by the Firmiana trigger bus), so the daily budget and the min-gap clock
are process-wide and two sessions can never double-speak.

It is deliberately **separate** from `ProactiveGovernor`: the governor answers "should
the agent *self-run* now, and on what duty?", this gate answers "may one
already-produced *report* be spoken?". They never share mutable planning state. Firmiana
reuses the governor's **primitives** (`RollingBudget`, `_in_quiet_hours`) and the same
shared evolution config, so the restraint math stays one vocabulary.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Build the daily-cap budget and zero the min-gap clock. | PUBLIC |
| `allow` | `def allow(kind: str, *, now: float \| None=None) -> bool` | True when one `kind` message may be spoken at `now`. | PUBLIC |
| `record` | `def record(*, now: float \| None=None) -> None` | Charge one emitted message against the budget and min-gap clock. | PUBLIC |

### Restraint order (`allow`)

Cheap-first, every step best-effort (an unreadable config degrades to the conservative
default, never to "always on"):

1. shared master switch (`autonomy_enabled`)
2. shared quiet hours (`_in_quiet_hours`, `autonomy_quiet_start/end`)
3. shared daily budget (`RollingBudget`, `autonomy_daily_budget`)
4. internal min-gap floor (900s)
5. idle gate — `user_idle()` (the governor's shared idle clock) for **every** kind

### One idle gate for every kind

The former `task_progress` exemption (`_IDLE_EXEMPT_KINDS`) is gone with that retired report kind: no message is exempt from the idle gate, so an unrequested Firmiana voice never interrupts an active user turn. `kind` is kept in the `allow` signature for callers and audit, but every report kind is restrained identically.

Firmiana's quiet window (22–8) is deliberately **offset** from the dream's 0–7 window so a
late-night consolidation and an Firmiana report never compete for attention in the same hour.

`allow` is a pure predicate; the caller charges the gate with `record` only after a
message was actually emitted, so a gate that says "yes" but whose emission fails does
not consume budget.

[End of file.]
