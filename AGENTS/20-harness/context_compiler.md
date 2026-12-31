# `harness/encre/context_compiler.py`

**Purpose** — Context compiler: the single authority for model-context assembly.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 940 lines |
| Tag | — |
| `__all__` | — |
| Source | [context_compiler.py](../../harness/encre/context_compiler.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ContextSection` | class | `class ContextSection` | Model-context sections ordered by compile priority (high -> low). | PUBLIC |
| `allocate_budget` | function | `def allocate_budget(total_budget: int, sections: Iterable[ContextSection]) -> dict[ContextSection, int]` | Allocate ``total_budget`` across ``sections`` by fixed ratios. | PUBLIC |
| `truncate_to_budget` | function | `def truncate_to_budget(text: str, budget: int) -> tuple[str, int]` | Truncate ``text`` to ``budget`` tokens, keeping head and tail. | PUBLIC |
| `ContextTrust` | enum | `class ContextTrust(str, Enum)` | Trust label for compiled blocks (system/user/tool/retrieved/untrusted); `is_system` marks blocks baked into the frozen system prompt, `is_untrusted` marks data-not-instructions content. | PUBLIC |
| `ContextProvenance` | class | `@dataclass class ContextProvenance` | Origin/lifecycle metadata for one block (source, trust, scope, provenance, timestamp, freshness, retention, section). | PUBLIC |
| `RetrievedFragment` | class | `@dataclass class RetrievedFragment` | One retrieved past-session fragment handed to the context compiler (doc_id, score, snippet, source, timestamp, freshness, retention). | PUBLIC |
| `ContextInputs` | class | `@dataclass class ContextInputs` | Candidate content and budget facts for one :func:`compile_context` call, including optional `block_provenance` and active `compaction_boundary`. | PUBLIC |
| `CompiledContext` | class | `@dataclass class CompiledContext` | Result of one :func:`compile_context` call, including `block_provenance`, `compaction_boundary`, `budget`, `token_estimate`, `snapshot_hash`, `system_blocks()` and `context_blocks()`. | PUBLIC |
| `ContextSnapshot` | class | `@dataclass class ContextSnapshot` | Persistable compiler snapshot v2 (`block_hashes`, `snapshot_hash`, `token_estimate`, `budget`, `compaction_boundary`, `block_provenance`, `to_dict`/`from_dict`). | PUBLIC |
| `ContextCompiler` | class | `class ContextCompiler` | Stateful entry point for the context pipeline; owns `snapshot()`, `restore()`, `snapshot_hash`. | PUBLIC |
| `compile_context` | function | `def compile_context(inputs: ContextInputs, previous_hashes: dict[str, str] \| None=None) -> CompiledContext` | Compile candidate content into a budgeted, priority-ordered context. | PUBLIC |
| `tool_segment` | function | `def tool_segment(name: str) -> str` | Classify one tool wire-name into its usage segment. | PUBLIC |
| `compute_context_usage` | function | `def compute_context_usage(system_prompt: str, messages: list[dict[str, Any]] \| None, tools: list[dict[str, Any]] \| None, model: str='', context_window: int=0, skills_text: str='') -> dict[str, Any]` | Compute the per-category token composition of one model request; the `role="system"` message inside `messages` is excluded from `messages_tokens` so the system prompt is counted once. | PUBLIC |
| `adjust_context_usage_for_messages` | function | `def adjust_context_usage_for_messages(usage: dict[str, Any] \| None, messages: list[dict[str, Any]] \| None, model: str='') -> dict[str, Any] \| None` | Refresh the ``messages`` segment of a cached usage breakdown (non-system messages only). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_HEAD_KEEP_RATIO`, `_join_head_marker_tail`, `_render_identity`, `_render_fragments`, `_content_text`, `_message_tokens`, `_keep_newest_messages`, `_default_provenance`, `_MCP_TOOL_PREFIX`, `_PLUGIN_TOOL_PREFIX`, `_SUBAGENT_TOOL_NAMES`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_TOTAL_BUDGET_TOKENS` | `100000` |
| `MIN_COMPILE_BUDGET_TOKENS` | `1024` |
| `STEERING_INJECTION_BUDGET_TOKENS` | `2048` |
| `STEERING_MESSAGE_MIN_BUDGET_TOKENS` | `64` |
| `TRUNCATION_MARKER` | `'...[truncated {n} tokens]...'` |
| `_HEAD_KEEP_RATIO` | `0.65` |
| `_MCP_TOOL_PREFIX` | `'mcp__'` |
| `_PLUGIN_TOOL_PREFIX` | `'plugin__'` |
| `_SUBAGENT_TOOL_NAMES` | `frozenset({'agent'})` |

## Classes

### `ContextSection` (IntEnum)

Visibility: **PUBLIC** · Model-context sections ordered by compile priority (high -> low).

### `ContextInputs`

Visibility: **PUBLIC** · Candidate content and budget facts for one :func:`compile_context` call.

| Field | Type | Default |
|---|---|---|
| `soul_files` | `dict[str, str]` | `field(default_factory=dict)` |
| `safety_rules` | `str` | `''` |
| `steering_messages` | `list[str]` | `field(default_factory=list)` |
| `session_messages` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tool_results` | `list[str]` | `field(default_factory=list)` |
| `retrieved_fragments` | `list[RetrievedFragment]` | `field(default_factory=list)` |
| `retrieved_blocks` | `list[tuple[str, str]]` | `field(default_factory=list)` |
| `background_blocks` | `list[tuple[str, str]]` | `field(default_factory=list)` |
| `context_window` | `int` | `0` |
| `used_tokens` | `int` | `0` |
| `model` | `str` | `''` |
| `compaction_boundary` | `dict[str, Any]` | `field(default_factory=dict)` |

### `CompiledContext`

Visibility: **PUBLIC** · Result of one :func:`compile_context` call.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `''` |
| `messages` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `block_provenance` | `dict[str, ContextProvenance]` | `field(default_factory=dict)` |
| `compaction_boundary` | `dict[str, Any]` | `field(default_factory=dict)` |
| `budget` | `int` | `0` |
| `token_estimate` | `int` | `0` |
| `snapshot_hash` | `str` | `''` |
| `sections_tokens` | `dict[ContextSection, int]` | `field(default_factory=dict)` |
| `truncated_tokens` | `dict[ContextSection, int]` | `field(default_factory=dict)` |
| `blocks` | `list[tuple[str, str]]` | `field(default_factory=list)` |
| `block_hashes` | `dict[str, str]` | `field(default_factory=dict)` |
| `changed_blocks` | `list[tuple[str, str]]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `total_tokens` | `@property def total_tokens() -> int` | Sum of all per-section token counts. | PUBLIC |
| `system_blocks` | `def system_blocks() -> list[tuple[str, str]]` | Blocks safe to bake into the frozen system prompt (`ContextTrust.SYSTEM` only). | PUBLIC |
| `context_blocks` | `def context_blocks() -> list[tuple[str, str]]` | Blocks injected as synthetic context messages (user data, session frames, retrieval, tool output). | PUBLIC |

### `ContextCompiler`

Visibility: **PUBLIC** · Stateful entry point for the context pipeline. Owns the cross-turn block snapshot so change detection lives here instead of a separate renderer.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `builder` | attribute | Producer that supplies candidate blocks (`ContextBuilder`). | PUBLIC |
| `snapshot_hash` | `@property def snapshot_hash() -> str` | Digest of the most recently compiled snapshot. | PUBLIC |
| `reset` | `def reset() -> None` | Forget the previous snapshot so the next compile re-emits all blocks. | PUBLIC |
| `snapshot` | `def snapshot() -> ContextSnapshot` | Capture the full v2 snapshot (block hashes, budget, token estimate, provenance, compaction boundary) for persistence/recovery. | PUBLIC |
| `restore` | `def restore(snapshot: ContextSnapshot \| dict[str, Any]) -> None` | Restore a snapshot; recompiling identical inputs emits no changed blocks. | PUBLIC |
| `compile` | `def compile(inputs: ContextInputs) -> CompiledContext` | Compile ``inputs`` and merge this result into the snapshot. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `allocate_budget` | `def allocate_budget(total_budget: int, sections: Iterable[ContextSection]) -> dict[ContextSection, int]` | Allocate ``total_budget`` across ``sections`` by fixed ratios. | PUBLIC |
| `truncate_to_budget` | `def truncate_to_budget(text: str, budget: int) -> tuple[str, int]` | Truncate ``text`` to ``budget`` tokens, keeping head and tail. | PUBLIC |
| `compile_context` | `def compile_context(inputs: ContextInputs, previous_hashes: dict[str, str] \| None=None) -> CompiledContext` | Compile candidate content into a budgeted, priority-ordered context with deterministic block hashes, provenance and `snapshot_hash`. | PUBLIC |
| `tool_segment` | `def tool_segment(name: str) -> str` | Classify one tool wire-name into its usage segment. | PUBLIC |
| `compute_context_usage` | `def compute_context_usage(system_prompt: str, messages: list[dict[str, Any]] \| None, tools: list[dict[str, Any]] \| None, model: str='', context_window: int=0, skills_text: str='') -> dict[str, Any]` | Compute the per-category token composition of one model request (system message excluded from `messages_tokens`). | PUBLIC |
| `adjust_context_usage_for_messages` | `def adjust_context_usage_for_messages(usage: dict[str, Any] \| None, messages: list[dict[str, Any]] \| None, model: str='') -> dict[str, Any] \| None` | Refresh the ``messages`` segment of a cached usage breakdown (non-system messages only). | PUBLIC |
