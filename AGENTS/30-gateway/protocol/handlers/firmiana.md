# `core/encre_agent/protocol/handlers/firmiana.py`

**Purpose** — Firmiana domain handlers: status snapshot, decision veto, capability
authorization and wake. A thin
shell over the shared self-evolution engine (`get_shared_evolution_engine`):
the engine owns the state, the handler validates input and frames the answer.
A veto is executed through the engine's real graph paths (drop / undo /
restore / archive) — the handler never touches the graph itself, and a
missing engine answers with an `error` field instead of being implicitly
created. Tool availability is not negotiated here: Firmiana uses exactly the tools
the plugin system exposes, under the same permission verdicts as any turn.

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

## Classes

### `FirmianaHandlers`

Visibility: **PUBLIC**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_firmiana_status` | `async def _h_firmiana_status(ws: Any, _msg: ClientFirmianaStatus) -> None` | Snapshot: engine liveness, governor heartbeat, authorization package, queued duties, pending arbitration tasks (each with `task_id`). | INTERNAL |
| `_h_firmiana_veto` | `async def _h_firmiana_veto(ws: Any, msg: ClientFirmianaVeto) -> None` | Apply the user's veto (`task_id` preferred / `entry_id` direct) via `submit_veto`; answers `firmiana_veto` with the outcome. | INTERNAL |
| `_h_firmiana_authorize` | `async def _h_firmiana_authorize(ws: Any, msg: ClientFirmianaAuthorize) -> None` | Grant or revoke one Firmiana capability scope through the persisted authority ledger. | INTERNAL |
| `_h_firmiana_wake` | `async def _h_firmiana_wake(ws: Any, msg: ClientFirmianaWake) -> None` | Wake Firmiana: ask the governor to queue one model-driven memory review (requires the `memory` grant; refused wakes are audited). | INTERNAL |
| `_h_message_feedback` | `async def _h_message_feedback(ws: Any, msg: ClientMessageFeedback) -> None` | Record one thumbs-up/down rating: durable feedback ledger, answer-lesson update, Firmiana-judged arbitration task, immediate background drain. | INTERNAL |
