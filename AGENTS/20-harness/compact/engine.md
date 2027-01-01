# `harness/encre/compact/engine.py`

**Purpose** — Model-driven context compaction -- Claude Code style. The generated summary is hard-capped by `compact_summary_token_budget(window)` (≈6% of the active window, ceiling 8K tokens); oversized model output is trimmed head+tail and the compacted view falls back to summary-only when messages would still exceed ~40% of the window.

| Field | Value |
|---|---|
| Package | `harness.encre.compact` |
| Size | 964 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../harness/encre/compact/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `compact_trigger_tokens` | function | `def compact_trigger_tokens(context_window: int, max_output_tokens: int=32768) -> int` | Return the single authoritative compaction trigger, in tokens. | PUBLIC |
| `is_over_compact_threshold` | function | `def is_over_compact_threshold(messages: list[dict[str, Any]], context_window: int, max_output_tokens: int=32768, extra_tokens: int=0) -> bool` | Return True when the request size exceeds the compaction trigger. | PUBLIC |
| `CompactEngine` | class | `class CompactEngine` | Model-driven context compaction engine. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `AUTOCOMPACT_BUFFER_TOKENS` | `13000` |
| `MICROCOMPACT_TRIGGER_RATIO` | `0.55` |
| `MICROCOMPACT_CACHE_TTL_MINUTES` | `30` |
| `MICROCOMPACT_KEEP_RECENT_TURNS` | `5` |
| `COMPACT_MAX_OUTPUT_TOKENS` | `16384` |
| `COMPACT_INPUT_SAFETY_TOKENS` | `4000` |
| `MAX_CONSECUTIVE_COMPACT_FAILURES` | `3` |
| `_PRE_COMPACT_CACHE_MAX_SESSIONS` | `8` |
| `_INEFFECTIVE_COMPACT_MIN_SAVE` | `0.1` |
| `_COMPACT_FAILURE_COOLDOWN_SECONDS` | `60.0` |
| `_RECOMPACT_GROWTH_TOKENS` | `2000` |
| `_RECOMPACT_GROWTH_RATIO` | `0.05` |
| `PRECOMPUTE_TRIGGER_RATIO` | `0.85` |
| `_PRECOMPUTED_SUMMARY_TTL_SECONDS` | `900.0` |
| `_PRECOMPUTED_CACHE_MAX_SESSIONS` | `8` |
| `CLEARABLE_TOOLS` | `frozenset({'web_search', 'web_fetch', 'pdf', 'image', 'spreadsheet', 'document', 'media'})` |
| `SUMMARIZABLE_TOOLS` | `frozenset({'bash', 'grep', 'glob', 'file_read', 'file_write', 'file_edit', 'git', 'lsp', 'notebook', 'database', 'docker…` |
| `PROTECTED_TOOLS` | `frozenset({'apply_patch'})` |

## Classes

### `CompactEngine`

Visibility: **PUBLIC** · Model-driven context compaction engine.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Initialise the compaction engine. | PUBLIC |
| `sanitize` | `def sanitize(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Fix broken tool_call groups left by context trimming. | PUBLIC |
| `should_compact` | `def should_compact(messages: list[dict[str, Any]], context_window: int, max_output_tokens: int=32768, *, min_turns: int=0, extra_tokens: int=0) -> bool` | Return True if the token count exceeds the compact threshold. | PUBLIC |
| `note_compacted_tokens` | `def note_compacted_tokens(tokens: int) -> None` | Record the message-segment size of the view a compaction installed (drives the re-compaction guard). | PUBLIC |
| `should_skip_recompaction` | `def should_skip_recompaction(messages: list[dict[str, Any]], *, growth_tokens: int=_RECOMPACT_GROWTH_TOKENS, growth_ratio: float=_RECOMPACT_GROWTH_RATIO) -> bool` | Return True when the context has not grown past the last installed view, so compacting again would only re-summarise the same irreducible content. | PUBLIC |
| `should_microcompact` | `def should_microcompact(messages: list[dict[str, Any]], context_window: int) -> bool` | Return True if microcompact could free meaningful space. | PUBLIC |
| `should_precompute` | `def should_precompute(messages: list[dict[str, Any]], context_window: int, max_output_tokens: int=32768, *, extra_tokens: int=0) -> bool` | Return True when the context sits in the precompute band below the compaction trigger. | PUBLIC |
| `_build_compact_request` | `def _build_compact_request(messages: list[dict[str, Any]], backend: Any, system_prompt: str='') -> tuple[list[dict[str, Any]], int, int]` | Build the exact summarisation request shared by `compact` and `precompute_summary`. | INTERNAL |
| `_compact_fingerprint` | `@staticmethod def _compact_fingerprint(compact_msgs: list[dict[str, Any]]) -> str` | Hash the compact request so a cached summary can be validated. | INTERNAL |
| `precompute_summary` | `async def precompute_summary(messages: list[dict[str, Any]], backend: Any, *, system_prompt: str='', enable_caching: bool=False, session_id: str='') -> bool` | Generate a summary ahead of the compaction trigger (best-effort); returns False immediately for native-compaction backends because summaries are not cached for them. | PUBLIC |
| `_take_precomputed_summary` | `def _take_precomputed_summary(session_id: str, fingerprint: str) -> str \| None` | Return the cached summary only if it still matches *fingerprint*. | INTERNAL |
| `reset_precomputed` | `def reset_precomputed(session_id: str \| None=None) -> None` | Drop cached summaries for one session, or all of them. | PUBLIC |
| `microcompact` | `async def microcompact(messages: list[dict[str, Any]], _context_window: int, keep_recent_turns: int=MICROCOMPACT_KEEP_RECENT_TURNS, protected_texts: list[str] \| None=None) -> list[dict[str, Any]]` | Clear old tool results to free cache-able space. | PUBLIC |
| `compact` | `async def compact(messages: list[dict[str, Any]], backend: Any, turn_count: int=0, system_prompt: str='', workspace_context: str='', session_id: str='', *, enable_caching: bool=False, force: bool=False, tools: list[dict[str, Any]] \| None=None) -> list[dict[str, Any]] \| None` | Run provider-native compaction when supported (falling back to model-driven summarisation); `tools` mirrors the active model request prefix. | PUBLIC |
| `_try_native_compaction` | `async def _try_native_compaction(messages: list[dict[str, Any]], backend: Any, *, window: int, summary_budget: int, workspace_context: str, tools: list[dict[str, Any]] \| None, turn_count: int) -> list[dict[str, Any]] \| None` | Run `backend.native_compact` on the older window, build the checkpoint view (system + native checkpoint + tail) and reject non-shrinking results. | INTERNAL |
| `_record_compaction_result` | `def _record_compaction_result(before_tokens: int, after_tokens: int, window: int) -> None` | Update ineffective-compaction tracking for one installed view. | INTERNAL |
| `get_archive` | `def get_archive(session_id: str) -> list[dict[str, Any]] \| None` | Retrieve pre-compact messages for *session_id* from the archive cache. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `compact_trigger_tokens` | `def compact_trigger_tokens(context_window: int, max_output_tokens: int=32768) -> int` | Return the single authoritative compaction trigger, in tokens. | PUBLIC |
| `is_over_compact_threshold` | `def is_over_compact_threshold(messages: list[dict[str, Any]], context_window: int, max_output_tokens: int=32768, extra_tokens: int=0) -> bool` | Return True when the request size exceeds the compaction trigger. | PUBLIC |

## Native-first compaction

`CompactEngine.compact` tries `_try_native_compaction` before the local
request builder. For backends that support native compaction it sends the
older window (at least one non-system message, with kept tail turns excluded)
to `backend.native_compact(..., tools=tools)` and builds the compacted view as
system messages + a single native checkpoint message (opaque record replayed
only within the issuing scope; readable summary or truthful note otherwise +
optional workspace context) + retained tail. Native results are only installed
when the resulting view is actually smaller; failure or non-shrinking results
fall back to the canonical local summary path. Both paths share
`_record_compaction_result` for ineffective-compaction tracking; summary
precompute is skipped for native-compaction backends. `_generate_summary`
itself never calls `native_compact`.
