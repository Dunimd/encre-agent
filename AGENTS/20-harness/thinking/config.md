# `harness/encre/thinking/config.py`

**Purpose** — Thinking configuration resolution. Explicit configuration wins; without one,
thinking is disabled because the base owns no model or vendor table and performs no
name-based inference.

| Field | Value |
|---|---|
| Package | `harness.encre.thinking` |
| Size | 81 lines |
| Tag | — |
| `__all__` | — |
| Source | [config.py](../../../harness/encre/thinking/config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `resolve_thinking_config` | function | `def resolve_thinking_config(config: ThinkingConfig \| None, model: str='', backend_type: str='') -> ThinkingConfig` | Return the explicit config, otherwise `DisabledThinking`. | PUBLIC |
| `get_thinking_budget_tokens` | function | `def get_thinking_budget_tokens(config: ThinkingConfig) -> int` | Return the reasoning token budget for *config*. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_thinking_config` | `def resolve_thinking_config(config: ThinkingConfig \| None, model: str='', backend_type: str='') -> ThinkingConfig` | Return the explicit config, otherwise `DisabledThinking`. | PUBLIC |
| `get_thinking_budget_tokens` | `def get_thinking_budget_tokens(config: ThinkingConfig) -> int` | Return the reasoning token budget for *config*. | PUBLIC |
