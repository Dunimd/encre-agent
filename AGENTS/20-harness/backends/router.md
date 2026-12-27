# `harness/encre/backends/router.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 381 lines |
| Tag | — |
| `__all__` | — |
| Source | [router.py](../../../harness/encre/backends/router.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TaskCategory` | class | `class TaskCategory` | Categories for routing tasks to appropriate models. | PUBLIC |
| `Route` | class | `class Route` |  | PUBLIC |
| `CostTracker` | class | `class CostTracker` | Tracks token usage and cost across all routed backends. | PUBLIC |
| `RouterBackend` | class | `class RouterBackend` | Routes requests to different backends based on task type. | PUBLIC |

## Classes

### `TaskCategory`

Visibility: **PUBLIC** · Categories for routing tasks to appropriate models.

### `Route`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `category` | `str` | `` |
| `backend` | `BaseBackend` | `` |
| `priority` | `int` | `0` |
| `min_confidence` | `float` | `0.3` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `matches` | `def matches(prompt: str) -> float` | Return match confidence 0.0-1.0 for this route. | PUBLIC |

### `CostTracker`

Visibility: **PUBLIC** · Tracks token usage and cost across all routed backends.

| Field | Type | Default |
|---|---|---|
| `total_input_tokens` | `int` | `0` |
| `total_output_tokens` | `int` | `0` |
| `total_cost_usd` | `float` | `0.0` |
| `cache_hit_tokens` | `int` | `0` |
| `cache_savings_usd` | `float` | `0.0` |
| `cost_by_model` | `dict[str, float]` | `field(default_factory=dict)` |
| `requests_by_model` | `dict[str, int]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `record` | `def record(model: str, input_tokens: int, output_tokens: int, cost_usd: float, cache_hit: int=0, cache_savings: float=0.0) -> None` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |

### `RouterBackend` (BaseBackend)

Visibility: **PUBLIC** · Routes requests to different backends based on task type.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(routes: dict[str, BaseBackend], default: BaseBackend, track_costs: bool=True, auth_manager: AuthManager \| None=None, connection_monitor: ConnectionHealthMonitor \| None=None, **kwargs: Any) -> None` |  | PUBLIC |
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` |  | PUBLIC |
| `_select_backend` | `def _select_backend(prompt: str) -> tuple[BaseBackend, str]` |  | INTERNAL |
| `_ranked_candidates` | `def _ranked_candidates(prompt: str) -> list[tuple[BaseBackend, str]]` | Return all matching routes sorted by confidence descending. | INTERNAL |
| `_record_usage` | `def _record_usage(backend: BaseBackend, finish: BackendFinish) -> None` | Record token usage and cost from a BackendFinish event. | INTERNAL |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` |  | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` |  | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` |  | PUBLIC |
| `supports_prompt_caching` | `def supports_prompt_caching() -> bool` |  | PUBLIC |
| `count_tokens` | `def count_tokens(text: str) -> int` |  | PUBLIC |
| `last_route` | `@property def last_route() -> str` |  | PUBLIC |
| `cost_tracker` | `@property def cost_tracker() -> CostTracker \| None` |  | PUBLIC |
| `route_stats` | `@property def route_stats() -> dict[str, int]` | Return accumulated route usage counts across all requests. | PUBLIC |
| `get_health` | `def get_health() -> dict[str, Any]` | Return connection health for all routes. | PUBLIC |
| `aclose` | `async def aclose() -> None` |  | PUBLIC |
