# `harness/encre/loop/phases/compact.py`

**Purpose** — Compaction phase: pre-API compression and post-tool compression.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 915 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [compact.py](../../../../harness/encre/loop/phases/compact.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PreModelCompactPhase` | class | `class PreModelCompactPhase` | Turn-scoped phase: pre-API-call compaction (Claude Code style). | PUBLIC |
| `PostToolCompactPhase` | class | `class PostToolCompactPhase` | Turn-scoped phase: post-tool compression check. | PUBLIC |
| `PhaseCompactMixin` | class | `class PhaseCompactMixin` | Context compaction for one ``run()`` invocation. | PUBLIC |

## Classes

### `PreModelCompactPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: pre-API-call compaction (Claude Code style).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

### `PostToolCompactPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: post-tool compression check.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

### `PhaseCompactMixin`

Visibility: **PUBLIC** · Context compaction for one ``run()`` invocation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_refresh_context_usage` | `def _refresh_context_usage(t: TurnContext \| None, messages: list[dict[str, Any]]) -> None` | Refresh the cached context-usage breakdown after a context change. | INTERNAL |
| `_request_overhead` | `def _request_overhead(t: TurnContext \| None, messages: list[dict[str, Any]]) -> int` | Fixed per-request tokens outside the message list: tool schemas, plus the system prompt only when the list has no `system` entry (avoids counting the frozen system message twice in compaction triggers). | INTERNAL |
| `_apply_compaction_result` | `def _apply_compaction_result(t: TurnContext \| None, source: list[dict[str, Any]], compacted: list[dict[str, Any]], *, upto: int, notice_id: str, anchor_id: str, old_tokens: int, rebuild_live: bool=False, reason: str='unknown') -> None` | Install a compaction result exactly once, for every caller with a structured boundary reason (`manual`/`pre_model`/`post_tool`/`pipeline`); also reports the installed view size to `CompactEngine.note_compacted_tokens`. | INTERNAL |
| `_rebuild_live_messages` | `def _rebuild_live_messages(t: TurnContext) -> None` | Rebuild ``t.backend_messages`` after the context view changed. | INTERNAL |
| `_cancel_summary_precompute` | `def _cancel_summary_precompute() -> None` | Cancel an in-flight background summary precompute. | INTERNAL |
| `_schedule_summary_precompute` | `def _schedule_summary_precompute(t: TurnContext, context_msgs: list[dict[str, Any]], overhead: int) -> None` | Pre-generate the summary while the context is below the trigger. | INTERNAL |
| `_run_in_turn_compaction` | `async def _run_in_turn_compaction(t, messages, *, reason, old_tokens, preserve_points=None, rebuild_live=False)` | Single canonical in-turn model-compaction lifecycle shared by pre-model and post-tool threshold passes: bumps epoch, cancels precompute, emits `CompactStarting` -> `CompactNotification`/`CompactFailed`, owns `COMPACTING`->`RUNNING` transitions, and delegates execution to `_compact_and_apply_context`. | PUBLIC |
| `_compact_and_apply_context` | `async def _compact_and_apply_context(messages, *, turn_ctx=None, system_prompt="", enable_caching=True, session_id="", upto=-1, notice_id="", anchor_id="", old_tokens=0, reason="manual", rebuild_live=False, force=False, preserve_points=None) -> list[dict] \| None` | Single canonical model-driven compaction executor shared by manual `/compact`, pre-model threshold and post-tool threshold paths: deep-copies context, appends preserve directives, calls `CompactEngine.compact` and applies via `_apply_compaction_result`. Deterministic T-minus reduction stays in `CompactionPipeline` below threshold. | PUBLIC |
| `force_compact` | `async def force_compact(*, force: bool=False, on_start: Callable[[str, str], Awaitable[None]] \| None=None) -> dict[str, int] \| None` | Compact the session context outside of a turn (gateway `/compact`). Transitions into the real `COMPACTING` loop state first, then awaits `on_start(notice_id, anchor_id)` so transports notify the frontend only after backend state changed; restores the previous loop state in `finally`. `force=True` bypasses anti-thrash guards for user-triggered compaction. | PUBLIC |
| `_phase_pre_model_compact` | `async def _phase_pre_model_compact(t: TurnContext) -> AsyncGenerator` | Pre-API-call compaction (Claude Code style). Preventive pipeline cleanups are applied silently with no UI notice and no `CompactNotification`; only threshold-triggered model compaction (and manual `/compact`) is surfaced as a compact notice. | INTERNAL |
| `_phase_post_tool_compact` | `async def _phase_post_tool_compact(t: TurnContext) -> AsyncGenerator` | Post-tool compression check; skipped when `CompactEngine.should_skip_recompaction` reports no growth since the last compaction. | INTERNAL |
