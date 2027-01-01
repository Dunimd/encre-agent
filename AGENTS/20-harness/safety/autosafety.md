# `harness/encre/safety/autosafety.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 659 lines |
| Tag | — |
| `__all__` | — |
| Source | [autosafety.py](../../../harness/encre/safety/autosafety.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AutoDecision` | class | `class AutoDecision` | The five-tier verdict emitted by the classifier. | PUBLIC |
| `ClassificationResult` | class | `class ClassificationResult` | Outcome of one classification pass. | PUBLIC |
| `UserDecisionRecord` | class | `class UserDecisionRecord` | Records user permission decisions for learning. | PUBLIC |
| `EncreAutoSafetyClassifier` | class | `class EncreAutoSafetyClassifier` | Lightweight ML-based safety classifier for auto permission mode. | PUBLIC |

## Classes

### `AutoDecision` (Enum)

Visibility: **PUBLIC** · The five-tier verdict emitted by the classifier.

### `ClassificationResult`

Visibility: **PUBLIC** · Outcome of one classification pass.

| Field | Type | Default |
|---|---|---|
| `decision` | `AutoDecision` | `` |
| `confidence` | `float` | `` |
| `reasoning` | `str` | `''` |
| `tool_name` | `str` | `''` |
| `tool_args` | `dict[str, Any]` | `field(default_factory=dict)` |
| `latency_ms` | `float` | `0.0` |

### `UserDecisionRecord`

Visibility: **PUBLIC** · Records user permission decisions for learning.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `tool_args_summary` | `str` | `` |
| `user_approved` | `bool` | `` |
| `timestamp` | `float` | `field(default_factory=time.time)` |

### `EncreAutoSafetyClassifier`

Visibility: **PUBLIC** · Lightweight ML-based safety classifier for auto permission mode.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(backend_type: str='openai', api_key: str='', base_url: str='', model: str='', cache_size: int=1000, confidence_threshold: float=0.7) -> None` |  | PUBLIC |
| `_get_backend` | `def _get_backend() -> BaseBackend` | Return the lazily-constructed classification backend. | INTERNAL |
| `_make_cache_key` | `def _make_cache_key(tool_name: str, tool_args: dict[str, Any]) -> str` | Create a stable cache key from the tool name plus full argument fingerprints: `path`/`file_path` contribute a SHA-256 of the normalized path (no extension-only bucketing), `command` is whitespace-collapsed, other args are serialized JSON. | INTERNAL |
| `learn_from_user` | `def learn_from_user(tool_name: str, tool_args: dict[str, Any], approved: bool) -> None` | Record a user permission decision for future learning. | PUBLIC |
| `get_user_pattern` | `def get_user_pattern(tool_name: str) -> dict[str, Any] \| None` | Get user's historical approval pattern for a tool. | PUBLIC |
| `classify` | `async def classify(tool_name: str, tool_args: dict[str, Any], tool: Any=None) -> ClassificationResult` | Classify a tool action's safety level; shared `_preclassify` tiers + `_classify_via_llm` model call. | PUBLIC |
| `classify_with_context` | `async def classify_with_context(tool_name: str, tool_args: dict[str, Any], conversation_context: str, tool: Any=None) -> ClassificationResult` | Classify a tool action against the user's intent; reuses the same `_preclassify` tiers + `_classify_via_llm` fail-closed call. | PUBLIC |
| `_is_provably_safe_tool` | `def _is_provably_safe_tool(tool_name: str, tool_args: dict[str, Any], tool: Any) -> bool` | Read-only tool shortcut predicate shared by both classifiers. | INTERNAL |
| `_preclassify` | `def _preclassify(tool_name: str, tool_args: dict[str, Any], tool: Any) -> tuple[ClassificationResult \| None, str]` | Shared static-pattern / cache / read-only / BLOCK pre-classification tiers. | INTERNAL |
| `_classify_via_llm` | `def _classify_via_llm(tool_name: str, tool_args: dict[str, Any], cache_key: str, *, system_prompt: str, user_prompt: str, unavailable_reason: str) -> ClassificationResult` | Shared classifier-model invocation, caching and fail-closed static fallback. | INTERNAL |
| `_pattern_classify` | `def _pattern_classify(tool_name: str, tool_args: dict[str, Any]) -> ClassificationResult` | Model-free pre-classification; lazily loads `dangerous_commands.txt` into the Rust engine via `_ensure_danger_table()`, then delegates to `_native.permission_static_verdict` and only maps the tier. | INTERNAL |
| `_build_eval_prompt` | `def _build_eval_prompt(tool_name: str, tool_args: dict[str, Any], user_pattern: dict[str, Any] \| None) -> str` | Render the eval prompt for the isolated (no-context) classifier. | INTERNAL |
| `_parse_response` | `def _parse_response(response: str) -> ClassificationResult` | Parse the model's JSON verdict into a :class:`ClassificationResult`. | INTERNAL |
| `_cache_result` | `def _cache_result(key: str, result: ClassificationResult) -> None` | Insert *result* under *key*, evicting the oldest entry when full. | INTERNAL |
| `stats` | `@property def stats() -> dict[str, Any]` | Return the classifier's runtime statistics. | PUBLIC |
