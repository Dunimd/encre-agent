# `harness/encre/backends/_bedrock_transport.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 550 lines |
| Tag | — |
| `__all__` | — |
| Source | [_bedrock_transport.py](../../../harness/encre/backends/_bedrock_transport.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_BedrockTransportMixin`

## Classes

### `_BedrockTransportMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(model: str='', aws_access_key_id: str='', aws_secret_access_key: str='', region_name: str='us-east-1', thinking_mode: str='disabled', thinking_budget_tokens: int=16000, thinking_effort: str='', **_kwargs: Any) -> None` | Store the credential and extended-thinking configuration. | INTERNAL |
| `_ensure_client` | `async def _ensure_client() -> None` | Create the Bedrock Runtime client once, off the event loop. | INTERNAL |
| `_convert_messages` | `def _convert_messages(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any] \| None]` | Convert OpenAI-format messages to Bedrock Converse API format. | INTERNAL |
| `_convert_media_block` | `def _convert_media_block(item: dict[str, Any]) -> dict[str, Any]` | Convert a ``media`` part to a Bedrock document block. | INTERNAL |
| `_convert_image_block` | `@staticmethod def _convert_image_block(item: dict[str, Any]) -> dict[str, Any] \| None` | Convert an OpenAI-format image block to Bedrock image format. | INTERNAL |
| `_convert_tools` | `def _convert_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]` | Convert OpenAI-format tools to Bedrock Converse tool format. | INTERNAL |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | Return whether the Converse API supports tool calling for this model. | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the context window from the user's model registry. | PUBLIC |
| `aclose` | `async def aclose() -> None` | Close the Bedrock client if it was initialised. | PUBLIC |
| `supports_thinking` | `def supports_thinking() -> bool` | Return whether the backend supports extended thinking. | PUBLIC |
| `supports_image_generation` | `def supports_image_generation() -> bool` |  | PUBLIC |
| `supports_image_edit` | `def supports_image_edit() -> bool` |  | PUBLIC |
| `supports_embeddings` | `def supports_embeddings() -> bool` |  | PUBLIC |
| `supports_vision_input` | `def supports_vision_input() -> bool` |  | PUBLIC |
| `_invoke_model` | `async def _invoke_model(model_id: str, body: dict[str, Any], content_type: str='application/json')` | Invoke a Bedrock model synchronously (in an executor). | INTERNAL |
| `generate_image` | `async def generate_image(prompt: str, model: str \| None=None, n: int=1, size: str='1024x1024', quality: str='standard', _response_format: str='b64_json', _style: str \| None=None, _user: str \| None=None, extra_params: dict[str, Any] \| None=None)` | Generate an image via Bedrock. | PUBLIC |
| `_parse_size` | `@staticmethod def _parse_size(size: str) -> tuple[int, int]` | Parse ``"WxH"`` into integer (width, height) dimensions. | INTERNAL |
