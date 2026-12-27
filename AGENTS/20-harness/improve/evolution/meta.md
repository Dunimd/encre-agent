# `harness/encre/improve/evolution/meta.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 221 lines |
| Tag | — |
| `__all__` | — |
| Source | [meta.py](../../../../harness/encre/improve/evolution/meta.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CapabilityProfile` | class | `class CapabilityProfile` | Rolling performance profile for a single skill domain. | PUBLIC |
| `EncreMetaCognition` | class | `class EncreMetaCognition` | Tracks per-domain capability and surfaces self-awareness context. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_classify_domains`, `_estimate_difficulty`

## Classes

### `CapabilityProfile`

Visibility: **PUBLIC** · Rolling performance profile for a single skill domain.

| Field | Type | Default |
|---|---|---|
| `domain` | `str` | `` |
| `score` | `float` | `0.5` |
| `confidence` | `float` | `0.0` |
| `sample_count` | `int` | `0` |
| `success_count` | `int` | `0` |
| `last_assessed` | `float` | `0.0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `update` | `def update(success: bool, difficulty: float=0.5) -> None` | Blend a new outcome into the running score and confidence. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the profile to a plain dictionary. | PUBLIC |

### `EncreMetaCognition`

Visibility: **PUBLIC** · Tracks per-domain capability and surfaces self-awareness context.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `assess_turn` | `def assess_turn(prompt: str, tool_results: list[dict[str, Any]]) -> None` | Update capability profiles for the domains touched this turn. | PUBLIC |
| `get_profile` | `def get_profile(domain: str \| None=None) -> dict[str, Any] \| CapabilityProfile` | Return one domain's profile (dict) or all profiles keyed by domain. | PUBLIC |
| `get_weakness_report` | `def get_weakness_report() -> list[dict[str, Any]]` | Return low-scoring, sufficiently-confident domains. | PUBLIC |
| `should_delegate` | `def should_delegate(task_description: str) -> tuple[bool, str]` | Decide whether a task should be delegated (avg capability too low). | PUBLIC |
| `get_self_awareness_context` | `def get_self_awareness_context() -> str` | Return a prompt snippet listing known weaknesses, or empty string. | PUBLIC |
| `record_delegation` | `def record_delegation(task: str, delegate: str, success: bool) -> None` | Record an outsourcing event (bounded to the last 100). | PUBLIC |
| `reset` | `def reset() -> None` | Clear all profiles and delegation history. | PUBLIC |

