# `harness/encre/improve/autonomy/bus.py`

**Purpose** — The Firmiana trigger bus: turn real agent milestones into restrained reports, and hold Firmiana's persisted capability-grant ledger.

| Field | Value |
|---|---|
| Package | `encre.improve.autonomy` |
| `__all__` | FIRMIANA_SCOPES, FIRMIANA_SESSION_ID, FirmianaAuthority, ProactiveReportBus, build_memory_followup_report, build_uncertainty_check_report, emit_firmiana_report, get_firmiana_authority, get_shared_proactive_report_bus |
| Source | [bus.py](../../../../harness/encre/improve/autonomy/bus.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `FIRMIANA_SESSION_ID` | constant | `"firmiana-main"` | The surface session Firmiana speaks on (must match app.py's `FIRMIANA_SESSION_ID`). | EXPOSED |
| `FIRMIANA_SCOPES` | constant | `('memory', 'evolution', 'proactive', 'files', 'browser', 'computer', 'system')` | The complete ordered list of Firmiana capability scopes. | EXPOSED |
| `emit_firmiana_report` | function | `def emit_firmiana_report(payload: dict[str, Any]) -> bool` | Push one fully-formed Firmiana payload onto the `firmiana-main` surface. | EXPOSED |
| `build_uncertainty_check_report` | function | `def build_uncertainty_check_report(event: Any) -> dict[str, Any] \| None` | Build an uncertainty report from a low-confidence destructive `arbitration_verdict` (asks the user to confirm). | EXPOSED |
| `build_memory_followup_report` | function | `def build_memory_followup_report(entry: Any, stage: int) -> dict[str, Any] \| None` | Build a B-class due-commitment reminder. | EXPOSED |
| `ProactiveReportBus` | class | `class ProactiveReportBus` | Listens for agent milestones and speaks them on `firmiana-main`, gated. | EXPOSED |
| `get_shared_proactive_report_bus` | function | `def get_shared_proactive_report_bus(engine: Any=None) -> ProactiveReportBus` | Return the process-wide `ProactiveReportBus`, registering it once. | EXPOSED |
| `FirmianaAuthority` | class | `class FirmianaAuthority` | Persisted deny-by-default grant ledger and audit trail for Firmiana capability scopes. | EXPOSED |
| `get_firmiana_authority` | function | `def get_firmiana_authority() -> FirmianaAuthority` | Return the process-wide Firmiana authority singleton. | EXPOSED |

## Module constants

| Name | Value |
|---|---|
| `FIRMIANA_SESSION_ID` | `'firmiana-main'` |
| `FIRMIANA_SCOPES` | `('memory', 'evolution', 'proactive', 'files', 'browser', 'computer', 'system')` |
| `_DEFAULT_GRANTS` | `memory/evolution/proactive: True`; `files/browser/computer/system: False` |
| `_SCOPE_DESCRIPTIONS` | UI-facing description per scope; `proactive` = "Talk to the user proactively, start conversations and create tasks for them"; `system` = "Full tool surface for autonomous runs (all tools, including writes)" |
| `_REPORT_SURFACE_KIND` | `'firmiana_message'` |
| `_MEMORY_FOLLOWUP_KIND` | `'memory_followup'` |
| `_UNCERTAINTY_CHECK_KIND` | `'uncertainty_check'` |
| `_COMMITMENT_DUE_KIND` | `'commitment_due'` |
| `_ARBITRATION_VERDICT_KIND` | `'arbitration_verdict'` |
| `_DESTRUCTIVE_ARBITRATION_ACTIONS` | `frozenset({'discard', 'replace'})` |
| `_UNCERTAINTY_CONFIDENCE_FLOOR` | `0.5` |
| `_shared_proactive_report_bus` | process-level singleton (`ProactiveReportBus \| None`) |

## Trigger kinds

| Kind | Source | Idle gate? | Builder |
|---|---|---|---|
| `uncertainty_check` | `arbitration_verdict` event (destructive + confidence < 0.5) | required | `build_uncertainty_check_report` |
| `memory_followup` | `commitment_due` surface event (the governor's single scan) | required | `build_memory_followup_report` |

A completed autonomy self-run is never voiced: `_on_event` ignores `autonomy_run` (the former `task_progress` report, its `_TASK_PROGRESS_KIND` / `_SOURCE_KIND` constants and `build_task_progress_report` builder were deleted). Firmiana's own proactive conversations are not routed through this bus either: they are initiated explicitly through `AutonomyGovernor.firmiana_speak` / `firmiana_create_task` under the `proactive` scope.

## Firmiana authority

`FirmianaAuthority` persists one boolean per scope under `<data>/firmiana/grants.json` and appends every grant/revoke (plus governor audit events) to `<data>/firmiana/audit.jsonl`. Defaults: `memory`, `evolution` and `proactive` granted; `files`, `browser`, `computer`, `system` revoked. `scopes()` returns the ordered UI descriptors `{scope, granted, description}` consumed by the settings panel and `firmiana_status`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `grants` | `def grants() -> dict[str, bool]` | Snapshot of every scope's grant state. | PUBLIC |
| `scopes` | `def scopes() -> list[dict[str, Any]]` | UI-facing scope descriptors with grant state. | PUBLIC |
| `is_granted` | `def is_granted(scope: str) -> bool` | Whether *scope* is currently granted. | PUBLIC |
| `set_grant` | `def set_grant(scope: str, granted: bool, *, reason: str='', actor: str='user') -> dict[str, Any]` | Persist one grant/revoke decision and audit it (raises `ValueError` on an unknown scope). | PUBLIC |
| `audit` | `def audit(event: str, **payload: Any) -> None` | Append one audit record (best-effort). | PUBLIC |
| `recent_audit` | `def recent_audit(limit: int=12) -> list[dict[str, Any]]` | Tail of the audit trail for the product card. | PUBLIC |

## Arrival path (mirrors the evolution mirror, no new IPC)

```
arbitration audit
  -> event_bus.publish("arbitration_verdict", ...)   # destructive low-confidence call
  -> SelfEvolutionEngine._dispatch_listeners(event)  # bus-kind mirror
  -> ProactiveReportBus._on_event("arbitration_verdict", event)  # this bus
  -> gate.allow("uncertainty_check") -> emit_firmiana_report(payload)
  -> SelfEvolutionEngine.notify_surface("firmiana_message", "firmiana-main", payload)
  -> app.py's Firmiana surface listener -> broadcast_event("firmiana_message", ...)
```

`arbitration_verdict` rides the mirrored-listener path (it is already in the
engine's `_MIRRORED_KINDS`). `memory_followup` has no upstream bus event — the
governor's single commitment scan (write-before-announce) announces each stage
transition as a `commitment_due` surface event; this bus only voices it through
the gate.

The bus listens on the shared `SelfEvolutionEngine` surface mirror
(`arbitration_verdict` is a mirrored bus kind), so it needs no direct reference to any
loop or the gateway: it rides the exact same in-process listener path the evolution
timeline already uses. Registering it once per process (via `get_shared_proactive_report_bus`) is
enough; `add_event_listener` de-dupes by callback identity. The bus owns no thread —
all timing (commitment scan, dream window, autonomy duty) belongs to the Firmiana governor.

## Functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `emit_firmiana_report` | `def emit_firmiana_report(payload: dict[str, Any]) -> bool` | Rides `SelfEvolutionEngine.notify_surface`, the same in-process door the dream's timer thread uses — thread-safe by construction. Returns True when dispatched to surface listeners (client delivery is the gateway's concern, fire-and-forget). | EXPOSED |
| `build_uncertainty_check_report` | `def build_uncertainty_check_report(event: Any) -> dict[str, Any] \| None` | Build an uncertainty report when a destructive arbitration call is low-confidence; quotes the payload's truncated `excerpt` so the user sees which memory is at stake. `None` otherwise. | EXPOSED |
| `build_memory_followup_report` | `def build_memory_followup_report(entry: Any, stage: int) -> dict[str, Any] \| None` | Build a B-class reminder from a due commitment; `None` when the entry has no usable content. | EXPOSED |
| `get_shared_proactive_report_bus` | `def get_shared_proactive_report_bus(engine: Any=None) -> ProactiveReportBus` | Only supported construction path, mirroring `get_shared_evolution_engine`. First caller's `engine` gets the bus registered as a surface listener; later calls are no-ops. | EXPOSED |

## Class `ProactiveReportBus`

Visibility: **EXPOSED** · One instance per process. Its `_on_event` is registered as a
surface listener on the shared evolution engine, so it observes every mirrored bus event
and routes by kind (`arbitration_verdict` → uncertainty_check, `commitment_due` →
memory_followup; everything else, including `autonomy_run`, ignored). A
re-entrant call is impossible: the surface emit re-enters the listener list with kind
`firmiana_message`, which this bus ignores.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(gate: ProactiveReportGate \| None=None) -> None` | Own an `ProactiveReportGate` (default-constructed). | PUBLIC |

## Report shapes (external-research value ladder, layers 4–5)

Each builder produces a *specific* claim plus structured `evidence`, never an
empty-recall ping:

- **uncertainty_check** — asks the user to confirm a low-confidence destructive memory call; `text` quotes the memory `excerpt` (falls back to the arbitration kind when absent); `evidence` `{source, task_id, arbitration_kind, action, confidence, reason, excerpt}`.
- **memory_followup** — `text` `"提醒你一件之前答应的事：<content>（截止 <ts>）。需要我现在跟进，还是先放着？"`; `evidence` `{source: due_commitment, id, deadline_ts, notify_stage}`.

Both carry `session_id: firmiana-main`, `kind`, and a UTC `ts`.

[End of file.]
