# `harness/encre/loop/phases/model_phase.py`

**Purpose** — Backend request preparation and streaming for one turn.

| Field | Value |
|---|---|
| Package | `harness.encre.loop.phases` |
| Size | 1440 lines |
| `__all__` | — |
| Source | [model_phase.py](../../../../harness/encre/loop/phases/model_phase.py) |

## Exposed / public API

Model requests now cross `encre.model_gateway.ModelGateway`: `_phase_model`
resolves `ModelInfo`, computes `CapabilityPlan`, then calls
`gateway.stream(...)`; failures are observed through `gateway.observe_error`
and `BackendError` frames raise `ModelCallError`. The plugin `llm_call`
gateway uses `ModelGateway.complete(...)`.

Split out of `model.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `ModelTurnMixin` | class | `class ModelTurnMixin` | One turn's model request and streamed response. |
| `_emit_prompt_cache_report` | method | `def _emit_prompt_cache_report(self, usage: dict[str, Any], estimated_tokens: int=0) -> PromptCacheReported \| None` | Build the prompt-cache report, publish it on the event stream and return it so the finish phase yields it to transport. |
| `_make_llm_gateway` | function | `def _make_llm_gateway(loop: Any) -> Any` | Build the plugin ``llm_call`` gateway bound to a loop's live backend. |
| `_append_to_system_prompt` | function | `def _append_to_system_prompt(messages: list[dict[str, Any]], suffix: str) -> None` | 把 ``suffix`` 追加到消息列表首条 system 消息的末尾。 |
| `_THINK_OPEN` | constant | — | Module constant. |
| `_THINK_CLOSE` | constant | — | Module constant. |
