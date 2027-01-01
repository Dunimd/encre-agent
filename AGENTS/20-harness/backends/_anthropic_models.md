# `harness/encre/backends/_anthropic_models.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 627 lines |
| Tag | — |
| `__all__` | — |
| Source | [_anthropic_models.py](../../../harness/encre/backends/_anthropic_models.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_AnthropicModelsMixin`

## Classes

### `_AnthropicModelsMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_fetch_model_entries` | `async def _fetch_model_entries() -> list[dict[str, Any]]` | Fetch and cache raw /models entries; shared by `list_models` and `probe_context_window`. | INTERNAL |
| `list_models` | `async def list_models() -> list[str]` | Fetch available models from Anthropic's models endpoint. | PUBLIC |
| `probe_context_window` | `async def probe_context_window() -> int` | Read the model's context window from Anthropic's Models API (`max_input_tokens` and aliases), falling back to `context_window_size()`. | PUBLIC |
| `_project_messages` | `@staticmethod def _project_messages(messages: list[dict[str, Any]], *, native_scope: str='', omit_thinking: bool=False) -> list[dict[str, Any]]` | Project the harness's OpenAI-format history into Anthropic blocks; replays a scoped signed `compaction` block as the leading assistant message and optionally omits kept thinking blocks when the prefix fingerprint changed. | INTERNAL |
| `_normalize_media_blocks` | `def _normalize_media_blocks(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Convert harness media blocks into native Anthropic blocks. | INTERNAL |
| `_apply_prompt_caching` | `@staticmethod def _apply_prompt_caching(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Inject ``cache_control`` breakpoints for Anthropic prompt caching. | INTERNAL |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None)` | Upload a file to Anthropic via the ``/v1/files`` endpoint. | PUBLIC |
| `list_files` | `async def list_files(purpose: str \| None=None, limit: int=100, after: str \| None=None, order: str='desc', extra_params: dict[str, Any] \| None=None)` | List files via the Anthropic ``/v1/files`` endpoint. | PUBLIC |
| `retrieve_file` | `async def retrieve_file(file_id: str)` | Fetch metadata for a single uploaded file. | PUBLIC |
| `download_file` | `async def download_file(file_id: str)` | Download the raw content of an Anthropic file. | PUBLIC |
| `create_batch` | `async def create_batch(requests, _endpoint: str='/v1/messages', _completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None)` | Create an Anthropic Messages Batch. | PUBLIC |
| `list_batches` | `async def list_batches(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None)` | List recent Anthropic Messages Batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str)` | Cancel an in-flight Anthropic Messages Batch. | PUBLIC |

## Extended platform API

- Files API uses stable `/v1/files` pagination (`page` / `next_page`), RFC3339 timestamp parsing
  via `parse_anthropic_timestamp`, and omits OpenAI-only `purpose` on upload/list.
- `delete_file(file_id)` calls `DELETE /files/{id}`.
- `retrieve_batch(batch_id)` calls `GET /messages/batches/{id}`; batch timestamps also use
  `parse_anthropic_timestamp`.
