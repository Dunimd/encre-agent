# `harness/encre/loop/phases/goal_check.py`

**Purpose** — Standing-goal progression gate for goal/spec modes (single owner of the drive check).

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 209 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [goal_check.py](../../../../harness/encre/loop/phases/goal_check.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseGoalCheckMixin` | class | `class PhaseGoalCheckMixin` | Standing goal gate shared by the recovery phase. | PUBLIC |

## Classes

### `PhaseGoalCheckMixin`

Visibility: **PUBLIC** · Applies the mode manager's standing goal to a clean text-only finish. Extracted from the post-stream recovery phase so goal progression has a single home: `ModeManager` owns the mode/standing goal and this mixin applies its checklist.

The nudge is injected as a synthetic **user** message, never a mid-conversation `system` one: the Anthropic and Google adapters hoist every `system` entry into the top-level system prompt, so a system nudge never reaches the model as a new turn and the model merely regenerates its own "done" reply (the repeated-content spin). Auto-drive uses a user turn for the same reason.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_phase_goal_check` | `async def _phase_goal_check(t: TurnContext, pm: Any, emit: Callable[[Any], None]) -> tuple[Any, bool]` | Apply the standing goal to a clean text-only finish. | INTERNAL |

## Outcomes

- **Complete**: checklist finished → reset the drive fingerprints, finish through `pm.complete_goal_mode()` (shared goal/spec completion: closes the objective, pauses the drive, keeps the mode), emit `stop`, raise `TurnExit`.
- **Push**: items remain, the push budget allows another round and the round made progress → inject the next-item nudge as a synthetic user turn (`t.do_continue = True`), return `(goal, True)`.
- **Stalled**: items remain and the round repeated the previous round's **action** fingerprint — the same tool call (`drive_signature` / `normalize_drive_signature`, from `encre.loop.stability`) — with no checklist progress → pause the drive with `pm.set_run_state(True)` and emit a `goal_incomplete` blocked finish, raise `TurnExit`. Repeated prose alone is not fused: it is bounded by the push budget, because restating a finished answer once is normal. Without this fuse an unlimited turn cap spun forever on a model that believed it was already done.
- **Empty checklist**: nothing to gate on → return `(goal, False)` and let the normal turn tail run (`PhaseRecoveryMixin` uses the returned goal to suppress Plan-Do-Review push).
