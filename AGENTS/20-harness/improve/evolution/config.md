# `harness/encre/improve/evolution/config.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 97 lines |
| Tag | — |
| `__all__` | EvolutionConfig |
| Source | [config.py](../../../../harness/encre/improve/evolution/config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EvolutionConfig` | class | `class EvolutionConfig` | Aggregate configuration for the evolution subsystem. | EXPOSED |

## Classes

### `EvolutionConfig`

Visibility: **EXPOSED** · Aggregate configuration for the evolution subsystem.

| Field | Type | Default |
|---|---|---|
| `learner` | `Any` | `None` |
| `optimizer` | `Any` | `None` |
| `reflex` | `Any` | `None` |
| `meta` | `Any` | `None` |
| `reviewer` | `Any` | `None` |
| `learner_enabled` | `bool` | `True` |
| `optimizer_enabled` | `bool` | `True` |
| `reflex_enabled` | `bool` | `True` |
| `meta_enabled` | `bool` | `True` |
| `reviewer_enabled` | `bool` | `True` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_default` | `@classmethod def create_default() -> EvolutionConfig` | Build a fully-enabled config with components wired to disk storage. | PUBLIC |
| `create_disabled` | `@classmethod def create_disabled() -> EvolutionConfig` | Build a config where every evolution component is disabled. | PUBLIC |
