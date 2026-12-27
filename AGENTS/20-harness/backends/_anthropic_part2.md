# `harness/encre/backends/_anthropic_part2.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 577 lines |
| Tag | — |
| `__all__` | — |
| Source | [_anthropic_part2.py](../../../harness/encre/backends/_anthropic_part2.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_AnthropicBackend_Part2`

## Classes

### `_AnthropicBackend_Part2`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Anthropic's models endpoint. | PUBLIC |
| `_project_messages` | `@staticmethod def _project_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Project the harness's OpenAI-format history into Anthropic blocks. | INTERNAL |
| `_normalize_media_blocks` | `def _normalize_media_blocks(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Convert harness media blocks into native Anthropic blocks. | INTERNAL |
| `_apply_prompt_caching` | `@staticmethod def _apply_prompt_caching(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Inject ``cache_control`` breakpoints for Anthropic prompt caching. | INTERNAL |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None)` | Upload a file to Anthropic via the ``/v1/files`` endpoint. | PUBLIC |
| `list_files` | `async def list_files(_purpose: str \| None=None, limit: int=100, after: str \| None=None, order: str='desc', extra_params: dict[str, Any] \| None=None)` | List files via the Anthropic ``/v1/files`` endpoint. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str)` | Fetch metadata for a single uploaded file. | PUBLIC |
| `download_file` | `async def download_file(file_id: str)` | Download the raw content of an Anthropic file. | PUBLIC |
| `create_batch` | `async def create_batch(requests, _endpoint: str='/v1/messages', _completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None)` | Create an Anthropic Messages Batch. | PUBLIC |
| `list_batches` | `async def list_batches(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None)` | List recent Anthropic Messages Batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str)` | Cancel an in-flight Anthropic Messages Batch. | PUBLIC |
