# `harness/encre/prompts/classifier.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 774 lines |
| Tag | — |
| `__all__` | — |
| Source | [classifier.py](../../../harness/encre/prompts/classifier.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `classify_intents` | function | `def classify_intents(query: str) -> list[str]` | Classify a user query into domain intents for prompt assembly. | PUBLIC |
| `classify_register` | function | `def classify_register(query: str, *, workspace_root: str='') -> str` | Resolve the response register for one turn: ``chat`` / ``answer`` / ``work``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_hit`, `_count_hits`, `_looks_social`, `_is_conversational`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_hit` | `def _hit(text: str, markers: list[str]) -> bool` | Return True when any marker occurs in *text*. | INTERNAL |
| `_count_hits` | `def _count_hits(text: str, markers: list[str]) -> int` | Return how many markers occur in *text*. | INTERNAL |
| `_looks_social` | `def _looks_social(text: str) -> bool` | True for greetings, acknowledgements and affect-led conversation. | INTERNAL |
| `_is_conversational` | `def _is_conversational(query: str) -> bool` | Heuristic: greetings and small talk carry no domain request. | INTERNAL |
| `classify_intents` | `def classify_intents(query: str) -> list[str]` | Classify a user query into domain intents for prompt assembly. | PUBLIC |
| `classify_register` | `def classify_register(query: str, *, workspace_root: str='') -> str` | Resolve the response register for one turn: ``chat`` / ``answer`` / ``work``. | PUBLIC |
