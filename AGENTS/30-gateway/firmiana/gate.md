# `core/encre_agent/firmiana/gate.py`

**Purpose** — The Firmiana restraint gate: answers "may this already-produced proactive message go out now?" without speaking itself. Single restraint point for every proactive Firmiana message; separate from `ProactiveGovernor` (which decides background work).

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProactiveReportGate` | class | `class ProactiveReportGate` | Process-wide restraint math over timestamps and shared evolution config (hot-read): `autonomy_enabled`, `proactive` authority grant, quiet hours (`autonomy_quiet_start/end`), daily budget (`autonomy_daily_budget`) and min-gap (profile `proactivity`: quiet 3600s / balanced 900s / active 300s). No idle gate: continuous user activity never silences the 24/7 agent. | EXPOSED |
| `allow` | method | `def allow(kind: str, *, now: float \| None = None) -> bool` | True when one message may be spoken now; every report kind uses the same checks. | PUBLIC |
| `record` | method | `def record(*, now: float \| None = None) -> None` | Charge one actually-emitted message against the budget and min-gap clock. | PUBLIC |

`_user_idle` was removed: user activity is not a silence precondition. Background work is governed by the always-on proactive governor; speech is restrained by quiet hours, budget, min-gap and explicit proactive grant.
