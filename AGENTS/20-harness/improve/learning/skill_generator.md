# `harness/encre/improve/learning/skill_generator.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.improve.learning` |
| Size | 325 lines |
| Tag | — |
| `__all__` | — |
| Source | [skill_generator.py](../../../../harness/encre/improve/learning/skill_generator.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillGenerator` | class | `class SkillGenerator` | Builds and registers skills from a detected tool pattern. | PUBLIC |

## Classes

### `SkillGenerator`

Visibility: **PUBLIC** · Builds and registers skills from a detected tool pattern.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent: EncreAgent, *, enrich_fn: Callable[[list[str], str], dict[str, Any]] \| None=None, verifier: SkillVerifier \| None=None) -> None` | Initialise the generator with its agent, enricher and verifier. | PUBLIC |
| `generate` | `def generate(tool_names: list[str], prompt: str) -> dict[str, Any] \| None` | Produce a skill-definition dict from a tool-frequency pattern. | PUBLIC |
| `_build_description` | `def _build_description(prompt: str, top_tools: list[tuple[str, int]]) -> str` | Construct a human-readable skill description from the prompt. | INTERNAL |
| `_build_when_to_use` | `def _build_when_to_use(top_tools: list[tuple[str, int]]) -> str` | Construct a 'when to use' hint from the top tools. | INTERNAL |
| `_build_steps` | `def _build_steps(top_tools: list[tuple[str, int]]) -> list[str]` | Construct the ordered step list for the skill body. | INTERNAL |
| `register` | `async def register(skill_def: dict[str, Any], *, run_id: str='', trigger: str='') -> SkillArtifact \| None` | Record the skill as a **proposed** artifact awaiting verification. | PUBLIC |
