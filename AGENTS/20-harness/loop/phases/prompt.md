# `harness/encre/loop/phases/prompt.py`

**Purpose** — Prompt phase: build (and cache) the per-run system prompt.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 356 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [prompt.py](../../../../harness/encre/loop/phases/prompt.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhasePromptMixin` | class | `class PhasePromptMixin` | System-prompt construction for one ``run()`` invocation. | PUBLIC |
| `SystemPromptPhase` | class | `class SystemPromptPhase` | Run-scoped phase: classify intent and build the system prompt. | PUBLIC |
| `SessionStartPhase` | class | `class SessionStartPhase` | Run-scoped phase: session-start lifecycle and context sanitisation. | PUBLIC |

## Classes

### `PhasePromptMixin`

Visibility: **PUBLIC** · System-prompt construction for one ``run()`` invocation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `clear_transient_state` | `def clear_transient_state() -> None` | Reset in-memory loop state after a history rewrite. | PUBLIC |
| `_collect_session_recall_fragments` | `async def _collect_session_recall_fragments(query: str) -> list[RetrievedFragment]` | Complementary recall: plugin stores MERGED with the memory graph's session episodes. | INTERNAL |

### `SystemPromptPhase` (LoopPhase)

Visibility: **PUBLIC** · Run-scoped phase: classify intent and build the system prompt.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

### `SessionStartPhase` (LoopPhase)

Visibility: **PUBLIC** · Run-scoped phase: session-start lifecycle and context sanitisation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Split modules

Implementation methods/helpers live in [prompt_build.md](prompt_build.md) and are composed into the class above (re-exported where noted).
