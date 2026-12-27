# `harness/encre/improve/autonomy/__init__.py`

**Purpose** — Firmiana's process-level pieces: the user's built-in 24/7 personal agent's authority ledger, restraint gate, governor heartbeat and report bus.

| Field | Value |
|---|---|
| Package | `encre.improve.autonomy` |
| `__all__` | FIRMIANA_SCOPES, FIRMIANA_SESSION_ID, AutonomyGovernor, FirmianaAuthority, ProactiveReportBus, ProactiveReportGate, build_memory_followup_report, build_uncertainty_check_report, emit_firmiana_report, get_firmiana_authority, get_shared_autonomy_governor, get_shared_proactive_report_bus, persona_brief, self_run_brief, steward_brief |
| Source | [__init__.py](../../../../harness/encre/improve/autonomy/__init__.py) |

## Exposed / public API

Re-exported from [bus.py](bus.py.md), [gate.py](gate.py.md), [governor.py](governor.py.md) and [persona.py](persona.py.md):

| Symbol | Purpose |
|---|---|
| `FIRMIANA_SCOPES` | The ordered capability scopes (`memory`, `evolution`, `proactive`, `files`, `browser`, `computer`, `system`). |
| `FIRMIANA_SESSION_ID` | The surface session Firmiana speaks on (`"firmiana-main"`). |
| `AutonomyGovernor` | The single scheduler of every idle-time evolution duty. |
| `FirmianaAuthority` | Persisted deny-by-default grant ledger and audit trail. |
| `ProactiveReportBus` | Turns real agent milestones into restrained reports. |
| `ProactiveReportGate` | The restraint gate: "may this proactive message go out *now*?". |
| `build_memory_followup_report` | Build a B-class due-commitment reminder. |
| `build_uncertainty_check_report` | Build an uncertainty check from a low-confidence destructive arbitration verdict. |
| `emit_firmiana_report` | Push one fully-formed Firmiana payload onto the `firmiana-main` surface. |
| `get_firmiana_authority` | Process-wide `FirmianaAuthority` singleton. |
| `get_shared_autonomy_governor` | Process-wide governor bound to the shared evolution engine. |
| `get_shared_proactive_report_bus` | Process-wide `ProactiveReportBus`, registered once on the shared engine. |
| `persona_brief` / `self_run_brief` / `steward_brief` | Prompt blocks for Firmiana's user-facing persona, unattended self-runs and test-run steward view. |

## Overview

Firmiana is the user's built-in personal agent: it chats and acts for the user, initiates conversations within the `proactive` grant, works on its own initiative in unattended windows, and keeps memory and its own evolution in order as duties inside that role — not as its whole identity.

Proactive messages on `firmiana-main` are self-initiated, evidence-typed reports, each gated by `ProactiveReportGate` (quiet hours, a daily budget, a minimum gap, and an idle gate). Two kinds exist: `uncertainty_check` (a low-confidence destructive arbitration verdict worth confirming) and `memory_followup` (a due commitment). A finished autonomy self-run is deliberately silent; Firmiana's own conversation starters and scheduled tasks go through `AutonomyGovernor.firmiana_speak` / `firmiana_create_task` under the `proactive` scope.

The flagship facade is `ProactiveReportBus`: it listens on the shared evolution engine's surface mirror, builds an evidence report, gates it, and emits it onto `firmiana-main` (surfaced by `core/encre_agent/server/app.py`'s Firmiana listener as an `firmiana_message` broadcast).

[End of file.]
