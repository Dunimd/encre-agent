# `core/encre_agent/profile/inferrer.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.profile` |
| Size | 219 lines |
| Tag | — |
| `__all__` | — |
| Source | [inferrer.py](../../../core/encre_agent/profile/inferrer.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProfileInferrer` | class | `class ProfileInferrer` | Extracts user traits from conversation history using an LLM. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_INFERENCE_PROMPT` | `'Analyze the conversation above and extract user traits. Return ONLY valid JSON with this exact structure: # noqa: E501\…` |

## Classes

### `ProfileInferrer`

Visibility: **PUBLIC** · Extracts user traits from conversation history using an LLM.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `infer` | `async def infer(messages: list[dict[str, Any]], backend: Any) -> tuple[dict[str, Any], dict[str, float]] \| None` | Sample messages, ask the backend, and parse the JSON trait blob. | PUBLIC |
| `_sample_messages` | `def _sample_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Build a token-bounded, role-aware sample of recent messages. | INTERNAL |
| `_parse_response` | `def _parse_response(text: str) -> tuple[dict[str, Any], dict[str, float], list[str], list[str], list[str]] \| None` | Extract the JSON object from the model's free-text response. | INTERNAL |
