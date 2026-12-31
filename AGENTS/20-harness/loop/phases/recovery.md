# `harness/encre/loop/phases/recovery.py`

**Purpose** — Recovery phase: post-stream decisions, text-only finish gates, turn tail.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 1014 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [recovery.py](../../../../harness/encre/loop/phases/recovery.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseRecoveryMixin` | class | `class PhaseRecoveryMixin(PhaseGoalCheckMixin)` | Post-stream recovery and turn finalisation; delegates the standing-goal gate to `PhaseGoalCheckMixin`. | PUBLIC |
| `PostStreamPhase` | class | `class PostStreamPhase` | Turn-scoped phase: post-stream recovery + assistant materialisation. | PUBLIC |

## Internal-only symbols

None — the drive fingerprints moved to `encre.loop.stability`
(`drive_signature` / `normalize_drive_signature`), the single owner shared
with the standing-goal gate.

## Classes

### `PhaseRecoveryMixin`

Visibility: **PUBLIC** · Post-stream recovery and turn finalisation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_materialize_assistant` | `def _materialize_assistant(t: TurnContext) -> None` | Append the current model call's output as one assistant message. | INTERNAL |
| `_phase_post_stream` | `async def _phase_post_stream(t: TurnContext) -> AsyncGenerator` | Handle the post-stream orchestrator decision and text-only exits. | INTERNAL |

Round-driving injections (token-budget auto-continue, Plan-Do-Review step
advance) are delivered as synthetic **user** turns, never mid-conversation
`system` messages: the Anthropic/Google adapters and the OpenAI Responses
protocol hoist every `system` entry into the top-level system prompt, so a
system nudge never reaches the model as a new turn and the next call merely
regenerates its own previous reply. Retry nudges (slot escalation, max-tokens,
empty/truncated/stub/deliberation retries) re-run the *same* turn, so they
keep the `system` carrier.

### `PostStreamPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: post-stream recovery + assistant materialisation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Notes

- `PostStreamPhase` no longer emits `session_end` or kills persistent terminal sessions inside the text-only branch (previously fired before stub/deliberation/auto-continue gates); the runner's teardown owns both once per run.
- A `STOP` post-stream decision handles empty-response and truncated-tool-call exhaustion explicitly: empty stops with a clear assistant notice, while a truncated tool call is cleared/tombstoned and never executed or materialised after retries/budget are exhausted.
