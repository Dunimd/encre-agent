# `harness/encre/backends/_bedrock_part2.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 416 lines |
| Tag | — |
| `__all__` | — |
| Source | [_bedrock_part2.py](../../../harness/encre/backends/_bedrock_part2.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_BedrockBackend_Part2`

## Classes

### `_BedrockBackend_Part2`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `chat` | `async def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None) -> AsyncGenerator[BackendEvent]` | Send a chat completion request and stream back events; Converse usage (including `cacheReadInputTokens` / `cacheWriteInputTokens`) is normalized through `normalize_usage` on both stream and non-stream paths. | PUBLIC |
| `_to_stability_aspect` | `@staticmethod def _to_stability_aspect(width: int, height: int) -> str` | Map a pixel size to the closest Stability aspect ratio token. | INTERNAL |
| `create_embeddings` | `async def create_embeddings(input: str \| list[str], model: str \| None=None, _encoding_format: str='float', dimensions: int \| None=None, _user: str \| None=None, extra_params: dict[str, Any] \| None=None)` | Generate embeddings via a caller-supplied Bedrock embedding model. | PUBLIC |
