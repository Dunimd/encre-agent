# `harness/encre/improve/learning/engine.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.learning` |
| Size | 291 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../../harness/encre/improve/learning/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LearningEngine` | class | `class LearningEngine` | Spawns skill-crystallisation tasks from frequent tool use. | PUBLIC |

## Classes

### `LearningEngine`

Visibility: **PUBLIC** · Spawns skill-crystallisation tasks from frequent tool use.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent: EncreAgent, *, verifier: SkillVerifier \| None=None) -> None` | Initialise the engine with its owning agent and verification gate. | PUBLIC |
| `_get_verifier` | `def _get_verifier() -> SkillVerifier` | Return the verification gate, creating one for the agent if needed. | INTERNAL |
| `_bind_procedural_memory` | `def _bind_procedural_memory(verifier: SkillVerifier) -> None` | Bind ``verifier`` to the agent loop's procedural-memory bridge. | INTERNAL |
| `start` | `async def start() -> None` | Mark the engine as running and migrate any legacy auto-generated skills. | PUBLIC |
| `stop` | `async def stop() -> None` | Shut the engine down, cancelling all in-flight crystallisation. | PUBLIC |
| `analyze_run` | `async def analyze_run(tool_names: list[str], prompt: str, *, run_id: str='') -> None` | Consider a finished run and perhaps queue a crystallisation task. | PUBLIC |
| `_crystallize` | `async def _crystallize(tool_names: list[str], prompt: str, run_id: str='') -> None` | Generate, propose and verify a skill from the observed tool pattern. | INTERNAL |
