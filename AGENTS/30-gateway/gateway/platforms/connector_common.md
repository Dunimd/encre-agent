# `core/encre_agent/gateway/platforms/connector_common.py`

**Purpose** — Shared connector primitives for ``ea-connector-*`` platform adapters.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway.platforms` |
| Size | 433 lines |
| Tag | — |
| `__all__` | — |
| Source | [connector_common.py](../../../../core/encre_agent/gateway/platforms/connector_common.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BasePlatformConnector` | class | `class BasePlatformConnector` | Mixin providing shared behavior for ``BasePlatformAdapter`` subclasses. | PUBLIC |
| `approval_choices` | function | `def approval_choices(allow_permanent: bool=True, smart_denied: bool=False) -> list[str]` | Return the ordered approval choices offered for a command prompt. | PUBLIC |
| `truncate_text_preview` | function | `def truncate_text_preview(text: str, limit: int, suffix: str='...', *, threshold: int \| None=None) -> str` | Truncate *text* to ``limit`` characters with ``suffix`` when over cutoff. | PUBLIC |
| `fit_text_budget` | function | `def fit_text_budget(text: str, budget: int, suffix: str='...', *, reserve: int \| None=None) -> str` | Fit *text* within ``budget`` reserving space for ``suffix`` on overflow. | PUBLIC |
| `markdown_code_block` | function | `def markdown_code_block(text: str, lang: str='') -> str` | Wrap *text* in a fenced markdown code block with an optional language. | PUBLIC |
| `pack_markdown_blocks` | function | `def pack_markdown_blocks(blocks: Iterable[str], max_length: int, *, joiner: str='\n\n', split_oversized: Callable[[str], Iterable[str]] \| None=None) -> list[str]` | Greedily pack markdown blocks into chunks no larger than ``max_length``. | PUBLIC |
| `map_approval_action` | function | `def map_approval_action(token: str, default: str \| None=None) -> str \| None` | Normalize platform button/action identifiers to approval choice names. | PUBLIC |
| `map_slash_confirm_action` | function | `def map_slash_confirm_action(token: str, default: str='cancel') -> str` | Normalize slash-confirm action identifiers to ``once``/``always``/``cancel``. | PUBLIC |
| `is_csv_entry_allowed` | function | `def is_csv_entry_allowed(allowed_csv: str, principal: str) -> bool` | Return whether ``principal`` passes a comma-separated allowlist. | PUBLIC |
| `build_section_context_blocks` | function | `def build_section_context_blocks(message: Mapping[str, Any] \| None, decision_text: str, fallback_text: str) -> list[dict[str, Any]]` | Build Slack ``section`` + ``context`` blocks for a resolved prompt. | PUBLIC |
| `resolve_exec_approval_choice` | function | `def resolve_exec_approval_choice(session_key: str, choice: str) -> Any` | Resolve a pending exec approval through the host approval service. | PUBLIC |
| `has_pending_exec_approval` | function | `def has_pending_exec_approval(session_key: str \| None=None) -> bool` | Return whether a blocking exec approval is pending for ``session_key``. | PUBLIC |
| `resolve_slash_confirm_choice` | function | `async def resolve_slash_confirm_choice(session_key: str, confirm_id: str, choice: Any) -> str \| None` | Resolve a slash-command confirmation through the host service. | PUBLIC |
| `set_env_value_if_absent` | function | `def set_env_value_if_absent(env_key: str, value: Any, *, lower: bool=False, environ: MutableMapping[str, str] \| None=None, getenv: Callable[[str], Any] \| None=None) -> None` | Seed ``environ[env_key] = str(value)`` when value is non-None and env unset. | PUBLIC |
| `apply_yaml_env_fields` | function | `def apply_yaml_env_fields(cfg: Mapping[str, Any], specs: Iterable[tuple[str, str, str]], *, environ: MutableMapping[str, str] \| None=None, getenv: Callable[[str], Any] \| None=None) -> None` | Seed env vars from a YAML config mapping using declarative specs. | PUBLIC |
| `table_backoff` | function | `def table_backoff(schedule: Sequence[float], index: int) -> float` | Look up a reconnect delay from a backoff schedule, clamping ``index``. | PUBLIC |
| `exponential_backoff` | function | `def exponential_backoff(attempt: int, *, base: int \| float=1, cap: int \| float \| None=None) -> int \| float` | Compute ``base * 2**attempt`` optionally capped at ``cap``. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger(__name__)` |
| `SMART_DENY_NOTICE` | `'Smart DENY: owner override applies to this one operation only.'` |
| `EXEC_APPROVAL_CHOICES` | `('once', 'session', 'always', 'deny')` |
| `_APPROVAL_ACTION_ALIASES` | `{'approve_once': 'once', 'encre_approve_once': 'once', 'once': 'once', 'approve…` |
| `_SLASH_CONFIRM_ACTION_ALIASES` | `{'encre_confirm_once': 'once', 'confirm_once': 'once', 'once': 'once', 'encre_c…` |

## Classes

### `BasePlatformConnector`

Visibility: **PUBLIC** · Mixin providing shared behavior for ``BasePlatformAdapter`` subclasses.

| Field | Type | Default |
|---|---|---|
| `text_batch_drop_after_disconnect` | `bool` | `False` |
| `text_batch_track_chunk_len` | `bool` | `True` |
| `text_batch_session_key` | `bool` | `True` |
| `text_batch_key_profile` | `bool` | `True` |
| `text_batch_recover_topic` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_text_batch_key` | `def _text_batch_key(event: Any) -> str` | Build the session-scoped key used for text message batching. | INTERNAL |
| `_enqueue_text_event` | `def _enqueue_text_event(event: Any) -> None` | Buffer a text event, merge follow-ups and reset the flush timer. | INTERNAL |
| `_coerce_float_extra` | `def _coerce_float_extra(key: str, default: float) -> float` | Read a non-negative finite float from ``config.extra`` safely. | INTERNAL |
| `enforces_own_access_policy` | `@property def enforces_own_access_policy() -> bool` | Return True for connectors enforcing their own DM/group allowlists. | PUBLIC |
| `_match_allow_entry` | `def _match_allow_entry(entries: Any, principal: str) -> bool` | Match one principal against an allowlist collection. | INTERNAL |
| `_dm_policy_allows` | `def _dm_policy_allows(sender_id: str, *, for_intake: bool, strip_principal: bool=True) -> bool` | Evaluate ``_dm_policy`` (disabled/allowlist/pairing/open) for a sender. | INTERNAL |
| `approval_choices` | `def approval_choices(allow_permanent: bool=True, smart_denied: bool=False) -> list[str]` | Return the ordered approval choices offered by this connector. | PUBLIC |
| `resolve_exec_approval` | `def resolve_exec_approval(session_key: str, choice: str) -> Any` | Resolve a pending exec approval for ``session_key``. | PUBLIC |
| `has_pending_exec_approval` | `def has_pending_exec_approval(session_key: str \| None=None) -> bool` | Return whether a blocking approval is pending for ``session_key``. | PUBLIC |
| `resolve_slash_confirm` | `async def resolve_slash_confirm(session_key: str, confirm_id: str, choice: Any) -> str \| None` | Resolve a slash-confirm prompt for ``session_key``. | PUBLIC |
| `wait_for_reconnection` | `async def wait_for_reconnection(timeout: float, poll_interval: float, *, on_reconnected: Callable[[float], None] \| None=None) -> bool` | Poll ``self.is_connected`` until reconnected or ``timeout`` elapses. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `approval_choices` | `def approval_choices(allow_permanent: bool=True, smart_denied: bool=False) -> list[str]` | Return the ordered approval choices offered for a command prompt. | PUBLIC |
| `truncate_text_preview` | `def truncate_text_preview(text: str, limit: int, suffix: str='...', *, threshold: int \| None=None) -> str` | Truncate *text* to ``limit`` characters with ``suffix`` when over cutoff. | PUBLIC |
| `fit_text_budget` | `def fit_text_budget(text: str, budget: int, suffix: str='...', *, reserve: int \| None=None) -> str` | Fit *text* within ``budget`` reserving space for ``suffix`` on overflow. | PUBLIC |
| `markdown_code_block` | `def markdown_code_block(text: str, lang: str='') -> str` | Wrap *text* in a fenced markdown code block with an optional language. | PUBLIC |
| `pack_markdown_blocks` | `def pack_markdown_blocks(blocks: Iterable[str], max_length: int, *, joiner: str='\n\n', split_oversized: Callable[[str], Iterable[str]] \| None=None) -> list[str]` | Greedily pack markdown blocks into chunks no larger than ``max_length``. | PUBLIC |
| `map_approval_action` | `def map_approval_action(token: str, default: str \| None=None) -> str \| None` | Normalize platform button/action identifiers to approval choice names. | PUBLIC |
| `map_slash_confirm_action` | `def map_slash_confirm_action(token: str, default: str='cancel') -> str` | Normalize slash-confirm action identifiers to ``once``/``always``/``cancel``. | PUBLIC |
| `is_csv_entry_allowed` | `def is_csv_entry_allowed(allowed_csv: str, principal: str) -> bool` | Return whether ``principal`` passes a comma-separated allowlist. | PUBLIC |
| `build_section_context_blocks` | `def build_section_context_blocks(message: Mapping[str, Any] \| None, decision_text: str, fallback_text: str) -> list[dict[str, Any]]` | Build Slack ``section`` + ``context`` blocks for a resolved prompt. | PUBLIC |
| `resolve_exec_approval_choice` | `def resolve_exec_approval_choice(session_key: str, choice: str) -> Any` | Resolve a pending exec approval through the host approval service. | PUBLIC |
| `has_pending_exec_approval` | `def has_pending_exec_approval(session_key: str \| None=None) -> bool` | Return whether a blocking exec approval is pending for ``session_key``. | PUBLIC |
| `resolve_slash_confirm_choice` | `async def resolve_slash_confirm_choice(session_key: str, confirm_id: str, choice: Any) -> str \| None` | Resolve a slash-command confirmation through the host service. | PUBLIC |
| `set_env_value_if_absent` | `def set_env_value_if_absent(env_key: str, value: Any, *, lower: bool=False, environ: MutableMapping[str, str] \| None=None, getenv: Callable[[str], Any] \| None=None) -> None` | Seed ``environ[env_key] = str(value)`` when value is non-None and env unset. | PUBLIC |
| `apply_yaml_env_fields` | `def apply_yaml_env_fields(cfg: Mapping[str, Any], specs: Iterable[tuple[str, str, str]], *, environ: MutableMapping[str, str] \| None=None, getenv: Callable[[str], Any] \| None=None) -> None` | Seed env vars from a YAML config mapping using declarative specs. | PUBLIC |
| `table_backoff` | `def table_backoff(schedule: Sequence[float], index: int) -> float` | Look up a reconnect delay from a backoff schedule, clamping ``index``. | PUBLIC |
| `exponential_backoff` | `def exponential_backoff(attempt: int, *, base: int \| float=1, cap: int \| float \| None=None) -> int \| float` | Compute ``base * 2**attempt`` optionally capped at ``cap``. | PUBLIC |
| `strip_stream_cursor` | `def strip_stream_cursor(content: str) -> str` | Remove the gateway's trailing streaming cursor from preview content before sending native stream frames. | PUBLIC |

## 2026-12-27 single approval entrypoint

`BasePlatformConnector.send_exec_approval(...)` is now the only cross-connector approval entrypoint (previously six copied methods in telegram/teams/slack/qqbot/matrix/discord adapters). It resolves the shared connection guard and `approval_choices(allow_permanent, smart_denied)` once, wraps transport exceptions through `_exec_approval_failure`, and delegates platform rendering/wire sending to the adapter hook `_send_exec_approval_prompt(...)`. Adapters may override `_exec_approval_connection_error()` and `_exec_approval_failure(exc)` for platform-specific not-connected text/logging/retryable flags; platform payloads (Telegram inline keyboard, Teams adaptive card, Slack Block Kit, QQ `ApprovalRequest`, Matrix reactions, Discord embeds/components) stay in each adapter. Regression: `test_single_exec_approval_entrypoint_across_connectors` and `backend/tests/test_skill_connector_dedup_flagship.py`.
