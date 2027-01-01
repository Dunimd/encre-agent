# `harness/encre/tools/base.py`

**Purpose** — Tool definitions for encre.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 461 lines |
| Tag | — |
| `__all__` | — |
| Source | [base.py](../../../harness/encre/tools/base.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EncreTool` | class | `class EncreTool` | Base class for tool definitions. | PUBLIC |
| `dumps` | function | `def dumps(payload: Any, *, indent: int \| None=None) -> str` | Serialize a tool-reply payload to JSON. | PUBLIC |
| `get_progress_emitter` | function | `def get_progress_emitter() -> Callable[[str], None] \| None` | Return the active tool-progress emitter for this turn. | PUBLIC |
| `strip_schema_text` | function | `def strip_schema_text(schema: Any) -> Any` | Recursively drop schema text keys (`description`, `title`, `examples`) so only the bare argument structure remains (used by the default tool payload). | PUBLIC |
| `build_tool` | function | `def build_tool(*, name: str, description: str, input_schema: dict[str, Any], execute: Callable[..., Any], intents: list[str] \| None=None, category: str \| None=None, triggers: list[str] \| None=None, always_available: bool \| None=None, max_result_size_chars: int \| None=None, semantic_type: str \| None=None, cost_level: str \| None=None, retryability: str \| None=None, safe_fallback: str \| None=None, source: str \| None=None, ui: dict[str, Any] \| None=None, is_concurrency_safe: Callable[[dict[str, Any]], bool] \| None=None, is_readonly: bool \| Callable[[dict[str, Any]], bool] \| None=None, is_destructive: bool \| Callable[[dict[str, Any]], bool] \| None=None, to_openai_format: Callable[..., dict[str, Any]] \| None=None, to_anthropic_format: Callable[..., dict[str, Any]] \| None=None, validate_input: Callable[[dict[str, Any]], str \| None] \| None=None, backfill_observable_input: Callable[[dict[str, Any]], dict[str, Any]] \| None=None, should_defer: Callable[[dict[str, Any]], bool] \| None=None, get_effective_path: Callable[[dict[str, Any]], str \| None] \| None=None) -> EncreTool` | Create a tool object without subclassing ``EncreTool``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_TOOL_DEFAULTS`, `_BARE_SCHEMA_TEXT_KEYS`, `_minify_schema`

## Module constants

| Name | Value |
|---|---|
| `_TOOL_DEFAULTS` | `{'intents': ['general'], 'category': 'general', 'triggers': [], 'always_available': False, 'max_result_size_chars': 1000…` |
| `_BARE_SCHEMA_TEXT_KEYS` | `frozenset({'description', 'title', 'examples'})` |

## Classes

### `EncreTool` (ABC)

Visibility: **PUBLIC** · Base class for tool definitions.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `description` | `str` | `''` |
| `input_schema` | `ClassVar[dict[str, Any]]` | `{}` |
| `intents` | `ClassVar[list[str]]` | `['general']` |
| `category` | `str` | `'general'` |
| `triggers` | `ClassVar[list[str]]` | `[]` |
| `always_available` | `bool` | `False` |
| `max_result_size_chars` | `int` | `100000` |
| `semantic_type` | `str` | `'general'` |
| `cost_level` | `str` | `'medium'` |
| `retryability` | `str` | `'auto'` |
| `safe_fallback` | `str` | `''` |
| `source` | `str` | `'user'` |
| `ui` | `dict[str, Any] \| None` | `None` |
| `_minified_schema` | `ClassVar[dict[str, Any]]` | `{}` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init_subclass__` | `def __init_subclass__(**kwargs: Any) -> None` |  | PUBLIC |
| `execute` | `@abstractmethod async def execute(**kwargs: Any) -> str` |  | PUBLIC |
| `is_concurrency_safe` | `def is_concurrency_safe(_input_data: dict[str, Any]) -> bool` | Whether this tool may run in parallel with other concurrency-safe tools. | PUBLIC |
| `is_readonly` | `def is_readonly(_input_data: dict[str, Any]) -> bool` | Whether this tool performs only read operations. | PUBLIC |
| `is_destructive` | `def is_destructive(_input_data: dict[str, Any]) -> bool` | Whether this tool performs destructive operations. | PUBLIC |
| `validate_input` | `def validate_input(_args: dict[str, Any]) -> str \| None` | Validate tool arguments before execution. | PUBLIC |
| `backfill_observable_input` | `def backfill_observable_input(args: dict[str, Any]) -> dict[str, Any]` | Mutate *args* in place to fill in observable context before | PUBLIC |
| `should_defer` | `def should_defer(_context: dict[str, Any]) -> bool` | Return True if the tool should be deferred (e.g. high resource | PUBLIC |
| `get_effective_path` | `def get_effective_path(args: dict[str, Any]) -> str \| None` | Return the filesystem path this tool operates on, if any. | PUBLIC |
| `to_openai_format` | `def to_openai_format() -> dict[str, Any]` | Convert this tool definition to the OpenAI tool format. | PUBLIC |
| `to_anthropic_format` | `def to_anthropic_format() -> dict[str, Any]` | Convert this tool definition to the Anthropic tool format. | PUBLIC |
| `discovery_card` | `def discovery_card() -> dict[str, Any]` | Return a discovery card for this tool, used by the discovery system. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `dumps` | `def dumps(payload: Any, *, indent: int \| None=None) -> str` | Serialize a tool-reply payload to JSON. | PUBLIC |
| `get_progress_emitter` | `def get_progress_emitter() -> Callable[[str], None] \| None` | Return the active tool-progress emitter for this turn. | PUBLIC |
| `build_tool` | `def build_tool(*, name: str, description: str, input_schema: dict[str, Any], execute: Callable[..., Any], intents: list[str] \| None=None, category: str \| None=None, triggers: list[str] \| None=None, always_available: bool \| None=None, max_result_size_chars: int \| None=None, semantic_type: str \| None=None, cost_level: str \| None=None, retryability: str \| None=None, safe_fallback: str \| None=None, source: str \| None=None, ui: dict[str, Any] \| None=None, is_concurrency_safe: Callable[[dict[str, Any]], bool] \| None=None, is_readonly: bool \| Callable[[dict[str, Any]], bool] \| None=None, is_destructive: bool \| Callable[[dict[str, Any]], bool] \| None=None, to_openai_format: Callable[..., dict[str, Any]] \| None=None, to_anthropic_format: Callable[..., dict[str, Any]] \| None=None, validate_input: Callable[[dict[str, Any]], str \| None] \| None=None, backfill_observable_input: Callable[[dict[str, Any]], dict[str, Any]] \| None=None, should_defer: Callable[[dict[str, Any]], bool] \| None=None, get_effective_path: Callable[[dict[str, Any]], str \| None] \| None=None) -> EncreTool` | Create a tool object without subclassing ``EncreTool``. | PUBLIC |
| `tool` | `def tool(name: str \| None = None, description: str \| None = None, input_schema: dict[str, Any] \| None = None, **options: Any) -> Callable[[Callable[..., Any]], EncreTool]` | Decorator that turns an async function into an ``EncreTool``. | EXPOSED |
