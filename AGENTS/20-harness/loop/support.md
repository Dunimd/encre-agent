# `harness/encre/loop/support.py`

**Purpose** — Runtime-support mixin for the agent loop.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 1161 lines |
| Tag | — |
| `__all__` | — |
| Source | [support.py](../../../harness/encre/loop/support.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LoopSupportMixin` | class | `class LoopSupportMixin` | Cross-phase runtime-support helpers. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_retry_event_to_notice`

## Classes

### `LoopSupportMixin`

Visibility: **PUBLIC** · Cross-phase runtime-support helpers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_emit_event` | `def _emit_event(kind: str, payload: dict[str, Any] \| None=None, *, refs: list[str] \| None=None) -> None` | Publish one observation event on the unified stream. | INTERNAL |
| `_emit_tool_call` | `def _emit_tool_call(tool_name: str, latency_ms: float, success: bool=True, tokens_used: int=0, error_message: str='') -> None` | Emit one tool invocation observation. | INTERNAL |
| `_emit_permission_decision` | `def _emit_permission_decision(tool_name: str, effect: str, source: str, matched_rule: str='') -> None` | Emit one permission decision observation. | INTERNAL |
| `_emit_context_breakdown` | `def _emit_context_breakdown(sections: dict[str, int]) -> None` | Emit the compiled-context section breakdown. | INTERNAL |
| `_emit_context_usage` | `def _emit_context_usage(usage: dict[str, Any]) -> None` | Emit the per-request context composition. | INTERNAL |
| `_emit_turn_metrics` | `def _emit_turn_metrics(turn_number: int, event_count: int, latency_ms: float, compact_triggered: bool=False, token_usage: dict[str, int] \| None=None, model: str='', channel: str='') -> None` | Emit one finished turn's measurements. | INTERNAL |
| `_emit_retry` | `def _emit_retry(notice: RetryObservation) -> None` | Publish one canonical ``retry`` observation payload on the backbone. | INTERNAL |
| `_announce_retry` | `def _announce_retry(*, scope: str='request', attempt: int=1, max_attempts: int=0, delay_ms: int=0, message: str='', status_code: int=0, error_class: str='') -> RetryObservation` | Build, emit once, and return a retry observation for direct yields. | INTERNAL |
| `_cache_fresh` | `def _cache_fresh(built_at: float, ttl: float=_PROMPT_CACHE_TTL_SECONDS) -> bool` | Return ``True`` if a cached item built at ``built_at`` is still valid. | INTERNAL |
| `_resolve_slot_budget` | `def _resolve_slot_budget() -> int` | Resolve the per-turn output slot budget. | INTERNAL |
| `_set_task_stage` | `def _set_task_stage(stage: str, reason: str='') -> None` | Update the working-set task stage and its reason string. | INTERNAL |
| `_update_user_requirements` | `def _update_user_requirements(messages: list[dict[str, Any]]) -> None` | Persist the user's core requirements after a compaction. | INTERNAL |
| `_infer_task_stage` | `def _infer_task_stage(prompt: str, prepared: list[dict[str, Any]] \| None=None) -> str` | Infer the current task stage from the prompt and prepared tools. | INTERNAL |
| `_summarize_args` | `def _summarize_args(args: dict[str, Any]) -> str` | Produce a short human-readable summary of a tool's arguments. | INTERNAL |
| `_refresh_working_set` | `def _refresh_working_set(prompt: str, prepared: list[dict[str, Any]] \| None=None) -> None` | Refresh the working-set view from the latest prompt and tools. | INTERNAL |
| `_build_working_set_prompt` | `def _build_working_set_prompt() -> str` | Render the working-set section of the system prompt. | INTERNAL |
| `_maybe_record_turn_summary` | `def _maybe_record_turn_summary(prompt: str, prepared: list[dict[str, Any]], tool_outcomes: list[dict[str, Any]]) -> None` | Record a per-turn summary into the working set when appropriate. | INTERNAL |
| `_build_turn_summary_prompt` | `def _build_turn_summary_prompt() -> str` | Render the accumulated turn summaries as a prompt fragment. | INTERNAL |
| `_build_stage_prompt` | `def _build_stage_prompt() -> str` | Render the current task-stage prompt fragment. | INTERNAL |
| `_should_delegate_sub_agent` | `def _should_delegate_sub_agent(prompt: str, prepared: list[dict[str, Any]]) -> tuple[bool, str, str]` | Decide whether to delegate the current task to a sub-agent. | INTERNAL |
| `_maybe_run_advisor_sub_agent` | `async def _maybe_run_advisor_sub_agent(prompt: str, prepared: list[dict[str, Any]]) -> str` | Run an advisor sub-agent and return its condensed guidance. | INTERNAL |
| `_build_stuck_recovery_prompt` | `def _build_stuck_recovery_prompt() -> str` | Build an instruction prompt injected when the loop is stuck. | INTERNAL |
| `_record_stuck_event` | `def _record_stuck_event(signature: tuple[str, ...]) -> None` | Record a repeated tool-call signature as a stuck event. | INTERNAL |
| `aclose` | `async def aclose() -> None` | Release backend resources (httpx clients, model memory, etc.). | PUBLIC |
| `cancel` | `def cancel() -> None` | Signal the agent loop to stop at the next checkpoint. | PUBLIC |
| `_cancelled` | `def _cancelled() -> bool` |  | INTERNAL |
| `_clear_pending_stream` | `def _clear_pending_stream() -> None` | Forget the streamed tail once this turn's assistant output is committed. | INTERNAL |
| `_finalize_cancelled_turn` | `def _finalize_cancelled_turn() -> int` | Defense layer: close any half-finished tool_use in session state. | INTERNAL |
| `_cancel_pending_review` | `def _cancel_pending_review() -> dict[str, Any] \| None` | Mark the unresolved review record ``cancelled``; return its dict. | INTERNAL |
| `_chat_with_retry_notices` | `async def _chat_with_retry_notices(gen: AsyncGenerator[BackendEvent], timeout: float=120.0) -> AsyncGenerator[Any]` | Drive ``gen`` with the ambient retry-notice sink installed; each converted notice is emitted once via ``_emit_retry`` before yielding.  The sink/budget tokens are reset in ``finally`` with a cross-context ``ValueError`` guard so a cancelled generator closed from another asyncio Context cannot mask the cancellation. | INTERNAL |
| `_chat_with_timeout` | `async def _chat_with_timeout(gen: AsyncGenerator[BackendEvent], timeout: float=120.0, notices: asyncio.Queue[Any] \| None=None) -> AsyncGenerator[Any]` | Iterate ``gen`` with a per-iteration timeout so a hanging API call | INTERNAL |
| `_activate_skills` | `async def _activate_skills(prompt: str) -> tuple[str, str]` | Activate relevant skills for the prompt via the skill manager. | INTERNAL |
| `_collect_tool_skill` | `async def _collect_tool_skill(tool_name: str) -> None` | Collect a tool-referenced skill for ``tool_name`` in the background. | INTERNAL |
| `_collect_doc_skills` | `async def _collect_doc_skills(args: dict) -> None` | Collect documentation skills described by ``args``. | INTERNAL |
| `_render_active_tool_skills` | `def _render_active_tool_skills() -> str` | Render the active tool-skill block for inclusion in the prompt. | INTERNAL |
| `_render_active_doc_skills` | `def _render_active_doc_skills() -> str` | Render the active documentation-skill block for the prompt. | INTERNAL |
| `_render_tool_skill_index` | `def _render_tool_skill_index(tool_names: Iterable[str]) -> str` | Render the compact index of usage guides for the turn's active tools. | INTERNAL |
| `_cache_activated_skill` | `def _cache_activated_skill(skill_name: str, body: str) -> str` | Cache a skill activated through the ``skill`` tool. | INTERNAL |
| `_pre_execute_in_background` | `async def _pre_execute_in_background(client_id: str, tool_name: str, args_raw: str \| dict[str, Any]) -> None` | Pre-execute a tool in background during streaming tool execution through the Capability Gateway (`CapabilityDescriptor` + `CapabilityGateway.execute`, permission-engine allow decision). | INTERNAL |

## Cancellation while waiting on the backend

`_chat_with_timeout` also watches `self._cancel_event`; when `cancel()` fires mid-stream the wait returns immediately so the model phase can persist the partial output and emit a `cancelled` Finish. The cancel waiter task is always cleaned up in `finally`.
