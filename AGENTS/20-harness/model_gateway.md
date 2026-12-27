# `harness/encre/model_gateway.py`

**Purpose** — Model Gateway V1: the single model-call surface for the harness.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | Model-call gateway over any `BaseBackend` / `ModelPort` |
| `__all__` | MODEL_EVENT_KINDS, ModelBudget, ModelBudgetExceeded, ModelCallError, ModelCapabilities, ModelErrorObservation, ModelGateway, ModelRecord, ModelRecorder, event_kind, fingerprint_payload, fingerprint_request, negotiate_capabilities |
| Source | [model_gateway.py](../../harness/encre/model_gateway.py) |

## Responsibilities

1. **Capability negotiation** — `negotiate_capabilities()` layers the adaptive
   `CapabilityPlan` (tools / vision / caching / streaming) with model-era axes:
   structured output, parallel tool calls, reasoning / thinking, audio, context
   window and max output tokens.
2. **Unified stream events** — `ModelGateway.stream()` re-emits the canonical
   `BackendEvent` union (text, reasoning, tool-call deltas, complete tool calls,
   finish / usage, error) unchanged; provider wire differences stay below this
   layer. `MODEL_EVENT_KINDS` / `event_kind()` expose stable names for observers.
3. **Unified errors** — `ModelErrorObservation` wraps the canonical
   `encre.errors` taxonomy with retryable / retry-after metadata;
   `ModelCallError` carries that classification as an exception.
4. **Unified budget** — `ModelBudget` accounts requests, tokens, cache-read
   tokens, optional USD cost and latency; `ModelBudgetExceeded` carries
   `error_code = ErrorCode.MODEL_BUDGET_EXCEEDED` and is raised before a call
   already at a hard limit.
5. **Replayable recording** — `ModelRecorder` stores bounded `ModelRecord`
   entries with request fingerprint and response digest (no raw prompts),
   optionally forwarding to a sink callback.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MODEL_EVENT_KINDS` | constant | `dict[str, str]` | Backend event class name -> canonical kind. | PUBLIC |
| `ModelBudget` | class | `class ModelBudget` | Request/token/cost/latency budget. | PUBLIC |
| `ModelBudgetExceeded` | class | `class ModelBudgetExceeded(Exception)` | Raised when a budget limit is reached. | PUBLIC |
| `ModelCallError` | class | `class ModelCallError(Exception)` | Exception carrying `ModelErrorObservation`. | PUBLIC |
| `ModelCapabilities` | class | `@dataclass(frozen=True) class ModelCapabilities` | Negotiated capability matrix. | PUBLIC |
| `ModelErrorObservation` | class | `@dataclass(frozen=True) class ModelErrorObservation` | Canonical model error classification. | PUBLIC |
| `ModelGateway` | class | `class ModelGateway` | Single model-call gateway over one backend. | PUBLIC |
| `ModelRecord` | class | `@dataclass class ModelRecord` | One replayable call digest. | PUBLIC |
| `ModelRecorder` | class | `class ModelRecorder` | Bounded digest recorder + sink. | PUBLIC |
| `event_kind` | function | `def event_kind(event: Any) -> str` | Canonical kind of a backend event. | PUBLIC |
| `fingerprint_payload` | function | `def fingerprint_payload(payload: Any) -> str` | Stable SHA-256 digest for JSON-like data. | PUBLIC |
| `fingerprint_request` | function | `def fingerprint_request(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None, params: dict[str, Any]) -> str` | Content-addressed request fingerprint. | PUBLIC |
| `negotiate_capabilities` | function | `def negotiate_capabilities(model_info: Any=None, *, backend: Any=None, config: Any=None, plan: CapabilityPlan \| None=None) -> ModelCapabilities` | Negotiate capabilities; never raises. | PUBLIC |
| `create_model_port` | function | `def create_model_port(backend: Any, **kwargs: Any) -> Any` | Create a ``ModelPort`` over ``backend`` without exposing the concrete class. | PUBLIC |

## Classes

### `ModelGateway`

`__init__(backend, *, model_info=None, config=None, budget=None, recorder=None, model_name="")`.

| Member | Signature | Purpose |
|---|---|---|
| `plan` | `def plan() -> CapabilityPlan` | Current adaptive degradation plan. |
| `capabilities` | `def capabilities(plan: CapabilityPlan \| None=None) -> ModelCapabilities` | Negotiated capability matrix. |
| `observe_error` | `def observe_error(exc: BaseException, *, status_code: int \| None=None, finish_reason: str \| None=None) -> ModelErrorObservation` | Classify an exception via the gateway taxonomy. |
| `stream` | `async def stream(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None, output_schema: dict \| type \| None=None) -> AsyncIterator[BackendEvent]` | Budget-checked, recorded canonical event stream. |
| `complete` | `async def complete(messages: list[dict[str, Any]], *, max_tokens: int \| None=None, system: str \| None=None, output_schema: dict \| type \| None=None) -> str` | Collect assistant text for a non-streaming call. |

### `ModelBudget`

Fields: `max_requests`, `max_input_tokens`, `max_output_tokens`,
`max_total_tokens`, `max_cost_usd`, `max_latency_seconds` (all optional),
pricing `input_cost_per_1m` / `output_cost_per_1m`, and counters `requests`,
`input_tokens`, `output_tokens`, `total_tokens`, `cache_read_tokens`,
`cost_usd`, `latency_seconds`.

Members: `check()`, `begin_request()`, `record_usage(usage, *, latency_seconds=0.0)`,
`snapshot()`.

### `ModelRecorder`

Members: `record(record)`, `entries`, `last`, `reset()`. Constructed with
`max_entries=200` and optional `sink: Callable[[dict], None]`.

### `ModelCapabilities`

Fields: `tool_calling`, `structured_output`, `parallel_tool_calls`,
`prompt_cache`, `reasoning`, `vision`, `audio`, `streaming`, `context_window`,
`max_output_tokens`, `reasons`; member `to_dict()`.

## Integration

- `loop/phases/model_phase.py` — main turn stream (`ModelGateway.stream`,
  `observe_error`) and fallback plugin `llm_call` (`ModelGateway.complete`).
- `safety/autosafety.py` — isolated and contextual auto-approval classifiers
  (`ModelGateway.stream`).
- `loop/stability.py` — deliberation adjudicator (`ModelGateway.complete`).
- `loop/phases/end_of_turn.py` — significance memory verifier scorer.
- `compact/_compaction.py` — compaction summary request (`ModelGateway.stream`).
- `swarm/planner.py`, `agent.py` (deep learner), `goal.py` (evaluator),
  `memdir/arbitration.py` (model second-look), and
  `improve/evolution/plan_do_review.py` (decomposition) all call
  `ModelGateway.complete`.
- Provider transport wrappers (`backends/router.py`, `failover.py`,
  `provider_profile.py`, `provider_ollama.py`) and low-level connectivity
  probes (`backends/multimodal.py`) stay below the gateway because they
  implement or probe `BaseBackend.chat()` itself.

## `ModelErrorObservation` members

| Member | Signature | Purpose |
|---|---|---|
| `from_exception` | `@classmethod def from_exception(cls, exc: BaseException, *, status_code: int \| None=None, finish_reason: str \| None=None) -> ModelErrorObservation` | Classify *exc* through the single platform taxonomy. |
| `from_backend_error` | `@classmethod def from_backend_error(cls, event: BackendError) -> ModelErrorObservation` | Classify a ``BackendError`` stream frame without re-parsing text. |
| `error_code` | `@property def error_code() -> ErrorCode` | Return the taxonomy enum member for :attr:`code`. |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise to the canonical ``AgentError`` JSON shape. |

## `ModelCapabilities` members

| Member | Signature | Purpose |
|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the capability matrix for events and telemetry. |

## `ModelBudget` members

| Member | Signature | Purpose |
|---|---|---|
| `check` | `def check() -> None` | Raise :class:`ModelBudgetExceeded` when any limit is already hit. |

## `ModelBudget` members

| Member | Signature | Purpose |
|---|---|---|
| `begin_request` | `def begin_request() -> None` | Check limits, then count one request attempt. |

## `ModelBudget` members

| Member | Signature | Purpose |
|---|---|---|
| `record_usage` | `def record_usage(usage: dict[str, Any] \| None, *, latency_seconds: float=0.0) -> None` | Accumulate normalised usage, optional cost and latency. |

## `ModelBudget` members

| Member | Signature | Purpose |
|---|---|---|
| `snapshot` | `def snapshot() -> dict[str, Any]` | Return a JSON-serialisable snapshot for telemetry/UI. |

## `ModelRecord` members

| Member | Signature | Purpose |
|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the record for JSONL persistence. |

## `ModelRecorder` members

| Member | Signature | Purpose |
|---|---|---|
| `record` | `def record(record: ModelRecord) -> ModelRecord` | Append *record*, trim the window and notify the sink. |

## `ModelRecorder` members

| Member | Signature | Purpose |
|---|---|---|
| `reset` | `def reset() -> None` | Clear the retained records. |
