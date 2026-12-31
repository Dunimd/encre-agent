# `harness/encre/utils/tokens.py`

**Purpose** — Shared token estimation using native Rust tokenizer, tiktoken, or fallback.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 473 lines |
| Tag | — |
| `__all__` | — |
| Source | [tokens.py](../../../harness/encre/utils/tokens.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `estimate_tokens` | function | `def estimate_tokens(text: str, model: str='') -> int` | Estimate the number of tokens in *text* for the given *model*. | PUBLIC |
| `count_message_tokens` | function | `def count_message_tokens(messages: list[dict[str, Any]] \| None, model: str='') -> int` | Estimate the total token count for a list of chat messages, memoising per-message counts in an LRU keyed by a content fingerprint. | PUBLIC |
| `count_conversation_tokens` | function | `def count_conversation_tokens(messages: list[dict[str, Any]] \| None, model: str='') -> int` | Count the conversation tokens of a context list, excluding the `role="system"` entry (the frozen system prompt is accounted for separately as `system_prompt_tokens`). | PUBLIC |
| `estimate_message_tokens` | function | `def estimate_message_tokens(msg: dict[str, Any]) -> int` | Estimate the token count of a single chat message. | PUBLIC |
| `estimate_tokens_simple` | function | `def estimate_tokens_simple(text: str) -> int` | Estimate tokens with the naive char/4 heuristic (same as old behavior). | PUBLIC |
| `estimate_request_overhead` | function | `def estimate_request_overhead(system_prompt: str \| None=None, tools: list[dict[str, Any]] \| None=None, model: str='') -> int` | Estimate tokens consumed by the fixed parts of an API request. | PUBLIC |
| `is_tiktoken_available` | function | `def is_tiktoken_available() -> bool` | Return True if tiktoken is installed and usable. | PUBLIC |
| `warmup` | function | `def warmup() -> bool` | Explicitly pre-load and cache the tiktoken encoding (non-hot-path API). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_native_count_tokens`, `_TIKTOKEN_INIT_LOCK`, `_TIKTOKEN_BROKEN`, `_TIKTOKEN_AVAILABLE`, `_DEFAULT_ENCODING`, `_local_bpe_cache_path`, `_local_bpe_cached`, `_get_encoding`, `_sample_hash`, `_message_token_key`, `_MESSAGE_TOKEN_CACHE_MAX`, `_fallback_message_tokens`

## Module constants

| Name | Value |
|---|---|
| `_TIKTOKEN_AVAILABLE` | `importlib.util.find_spec('tiktoken') is not None` |
| `_DEFAULT_ENCODING` | `'o200k_base'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_get_encoding` | `def _get_encoding(model: str='') -> Any` | Return the cached default tiktoken encoding (no model table). | INTERNAL |
| `estimate_tokens` | `def estimate_tokens(text: str, model: str='') -> int` | Estimate the number of tokens in *text* for the given *model*. | PUBLIC |
| `count_message_tokens` | `def count_message_tokens(messages: list[dict[str, Any]] \| None, model: str='') -> int` | Estimate the total token count for a list of chat messages. | PUBLIC |
| `count_conversation_tokens` | `def count_conversation_tokens(messages: list[dict[str, Any]] \| None, model: str='') -> int` | Count the conversation tokens of a context list, excluding the `role="system"` message. | PUBLIC |
| `_fallback_message_tokens` | `def _fallback_message_tokens(msg: dict[str, Any], model: str) -> int` | Walk one message with the estimator chain (native -> tiktoken -> chars). | INTERNAL |
| `estimate_message_tokens` | `def estimate_message_tokens(msg: dict[str, Any]) -> int` | Estimate the token count of a single chat message. | PUBLIC |
| `estimate_tokens_simple` | `def estimate_tokens_simple(text: str) -> int` | Estimate tokens with the naive char/4 heuristic (same as old behavior). | PUBLIC |
| `estimate_request_overhead` | `def estimate_request_overhead(system_prompt: str \| None=None, tools: list[dict[str, Any]] \| None=None, model: str='') -> int` | Estimate tokens consumed by the fixed parts of an API request. | PUBLIC |
| `is_tiktoken_available` | `def is_tiktoken_available() -> bool` | Return True if tiktoken is installed and usable. | PUBLIC |
