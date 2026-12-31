# `harness/encre/loop/phases/model.py`

**Purpose** — Model phase: prepare the backend request and stream one model slot.

`_discard_failed_attempt` clears the turn's streaming buffers and also calls `_reset_streaming_tool_state(cancel=True)`, invalidating background streaming pre-execution tasks/results from the failed attempt before a retry or model fallback.

| Field | Value |
|---|---|
| Package | `encre.loop.phases` |
| Size | 377 lines |
| Tag | LOOP PHASE |
| `__all__` | — |
| Source | [model.py](../../../../harness/encre/loop/phases/model.py) |

## Image hydration

After `expand_tool_images` / `relocate_tool_images`, the phase calls
`encre.backends.multimodal.hydrate_image_paths` on `backend_messages`:
`file://` references written by session persistence are expanded back into
`data:` URLs (cached by path + mtime + size) and the internal `_path` key is
stripped before the request leaves the process.

## Model pool cycling

`RecoveryAction.FALLBACK_CONTINUE` enters the pool loop: the failed member is
recorded in `_fallback_tried`, a rate-limited one also lands in
`_pool_cooldowns` (`model_pool_cooldown_ms`, `-1` = unlimited), and
`config.resolve_model_candidates` supplies the next member. Both containers are
keyed by `encre.config.model_pool_key` (provider-qualified), so the same
`model_id` served by two providers cycles as two independent members. When no
candidate is left the cycle waits `model_pool_recycle_wait_ms` (`-1` = 5000 ms),
clears both, and restarts with the just-failed member still excluded. A switch
rebuilds the backend from the candidate's own `api_key` / `base_url` / `headers`,
points `active_model_index` at the qualified match, and calls
`apply_active_model()`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PhaseModelMixin` | class | `class PhaseModelMixin` | Backend request preparation and streaming for one turn. | PUBLIC |
| `ModelPhase` | class | `class ModelPhase` | Turn-scoped phase: backend request preparation and model streaming. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_THINK_OPEN` | `re.compile('<(think\|thought\|thinking\|reasoning\|analysis)>\|\\[internal\\]')` |
| `_THINK_CLOSE` | `re.compile('</(think\|thought\|thinking\|reasoning\|analysis)>\|\\[/internal\\]')` |

## Classes

### `PhaseModelMixin`

Visibility: **PUBLIC** · Backend request preparation and streaming for one turn.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_record_thinking_block` | `def _record_thinking_block(t: TurnContext, text: str) -> None` | Append thinking text to the open thinking block. | INTERNAL |
| `_discard_failed_attempt` | `def _discard_failed_attempt(t: TurnContext) -> None` | Drop the streaming state left behind by a failed backend attempt. | INTERNAL |
| `_inject_plugin_context_messages` | `async def _inject_plugin_context_messages(t: TurnContext) -> None` | Merge plugin context-provider messages into ``t.backend_messages``. | INTERNAL |
| `_resolve_capability_model_info` | `def _resolve_capability_model_info() -> ModelInfo \| None` | 解析当前 backend 对应的 :class:`ModelInfo`。 | INTERNAL |
| `_model_profile` | `def _model_profile() -> ModelProfile` | 当前模型的 :class:`ModelProfile`（带缓存，模型切换时自动失效）。 | INTERNAL |
| `_try_tier_escalation` | `def _try_tier_escalation(reason: str) -> bool` | 卡死的弱模型兜底: 把会话升级到用户池里的更高档模型继续跑。 | INTERNAL |
| `_publish_capability_degraded` | `def _publish_capability_degraded(plan: Any) -> None` | 把降级决策发布到全局事件主干, 供审计/排障。 | INTERNAL |

### `ModelPhase` (LoopPhase)

Visibility: **PUBLIC** · Turn-scoped phase: backend request preparation and model streaming.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `run` | `async def run(ctx: PhaseContext) -> PhaseResult` |  | PUBLIC |

## Split modules

Implementation methods/helpers live in [model_phase.md](model_phase.md) and are composed into the class above (re-exported where noted).
