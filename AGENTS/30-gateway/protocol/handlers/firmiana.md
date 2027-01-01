# `core/encre_agent/protocol/handlers/firmiana.py`

**Purpose** — Firmiana product-layer handlers: personal-agent status snapshot,
goals, scheduled tasks, profile (style/proactivity), capability authorization,
plus evolution hooks (veto, wake). Personal state lives in the product layer and
is returned even when the shared evolution engine is stopped; evolution requests
stay thin shells over `get_shared_evolution_engine` and answer with an `error`
field instead of bootstrapping it. Tool availability is not negotiated here:
Firmiana uses exactly the tools the plugin system exposes, under authority grants
and the same permission verdicts as any turn.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Tag | PROTOCOL HANDLER |
| Source | [firmiana.py](../../../../core/encre_agent/protocol/handlers/firmiana.py) |

## Module constants

| Name | Value |
|---|---|

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `FirmianaHandlers` | class | `class FirmianaHandlers` | Firmiana card handlers (mixed into `EncreWSHandler`). | PUBLIC |
| `_firmiana_engine` | function | `def _firmiana_engine() -> Any` | The shared engine singleton, or `None` when none is running (never bootstraps one). | INTERNAL |
| `_personal_snapshot` | function | `def _personal_snapshot() -> dict[str, Any]` | Product-layer personal-agent snapshot: profile, goals, goal summary, scheduled tasks, task summary, watches/watch_updates (from `watch.briefing_snapshot`), briefing and recent activity; included in `firmiana_status` even when the evolution engine is stopped. | INTERNAL |

## Classes

### `FirmianaHandlers`

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_firmiana_status` | `async def _h_firmiana_status(ws: Any, _msg: ClientFirmianaStatus) -> None` | Snapshot: personal-agent profile, goals, tasks, briefing and activity, authorization package, plus (when running) engine liveness, governor heartbeat, queued duties and pending arbitration tasks. | INTERNAL |
| `_h_firmiana_veto` | `async def _h_firmiana_veto(ws: Any, msg: ClientFirmianaVeto) -> None` | Apply the user's veto (`task_id` preferred / `entry_id` direct) via `submit_veto`; answers `firmiana_veto` with the outcome. Requires the `evolution` grant and audits `veto_denied` when refused. | INTERNAL |
| `_h_firmiana_authorize` | `async def _h_firmiana_authorize(ws: Any, msg: ClientFirmianaAuthorize) -> None` | Grant or revoke one Firmiana capability scope through the persisted authority ledger. | INTERNAL |
| `_h_firmiana_wake` | `async def _h_firmiana_wake(ws: Any, msg: ClientFirmianaWake) -> None` | Wake Firmiana: ask the governor to queue one model-driven memory review (requires the `memory` grant; refused wakes are audited; accepted requests are recorded as `memory_requested` activity). | INTERNAL |
| `_h_firmiana_profile` | `async def _h_firmiana_profile(ws: Any, msg: ClientFirmianaProfile) -> None` | Update the user-owned behavior profile (style/proactivity) via `FirmianaProfileStore` (store records the single `profile_updated` activity row); handler audits the change. Display name is fixed as Firmiana and rejected if supplied. | INTERNAL |
| `_h_firmiana_goal` | `async def _h_firmiana_goal(ws: Any, msg: ClientFirmianaGoal) -> None` | Create/update/progress/complete/pause/resume/drop/list long-running goals via `FirmianaGoalStore`; answers `firmiana_goal` with the goal, full list and summary. | INTERNAL |
| `_h_firmiana_task` | `async def _h_firmiana_task(ws: Any, msg: ClientFirmianaTask) -> None` | List or pause/resume/cancel Firmiana-origin scheduled tasks through the wired automation task controller; answers `firmiana_task` with the updated tasks and summary. | INTERNAL |
| `_h_firmiana_watch` | `async def _h_firmiana_watch(ws: Any, msg: ClientFirmianaWatch) -> None` | Manage Firmiana's content subscriptions from the desktop panel: dispatches `op=templates/add/remove/list/check/updates` through `watch.dispatch_watch_op` without a `browser` grant check (the user UI is the principal), audits successful `add`/`remove`/`check` as `watch_ui`, and answers `firmiana_watch` with the result plus refreshed `watchers`/`updates` from `briefing_snapshot`; failures reply with `ok=false` and `error`. | INTERNAL |
| `_h_message_feedback` | `async def _h_message_feedback(ws: Any, msg: ClientMessageFeedback) -> None` | Record one thumbs-up/down rating: durable feedback ledger, answer-lesson update, Firmiana-judged arbitration task, immediate background drain; recorded feedback also lands in the activity trail. | INTERNAL |
