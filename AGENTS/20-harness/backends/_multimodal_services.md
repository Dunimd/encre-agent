# `harness/encre/backends/_multimodal_services.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 798 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_services.py](../../../harness/encre/backends/_multimodal_services.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MultimodalServicesMixin`

## Module constants

| Name | Value |
|---|---|
| `validate_chat` | `_validate_chat` |

## Classes

### `_MultimodalServicesMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_embeddings` | `async def create_embeddings(input: str \| list[str], model: str \| None=None, encoding_format: str='float', dimensions: int \| None=None, user: str \| None=None, extra_params: dict[str, Any] \| None=None) -> EmbeddingResponse` | Generate embedding vectors using the OpenAI embeddings endpoint. | PUBLIC |
| `create_moderation` | `async def create_moderation(input: str \| list[str], model: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ModerationResponse` | Classify input text via the OpenAI moderation endpoint. | PUBLIC |
| `upload_file` | `async def upload_file(filename: str, content_b64: str, purpose: str='assistants', mime_type: str='application/octet-stream', extra_params: dict[str, Any] \| None=None) -> FileObject` | Upload a file via the OpenAI Files multipart endpoint. | PUBLIC |
| `list_files` | `async def list_files(purpose: str \| None=None, limit: int=100, after: str \| None=None, order: str='desc', extra_params: dict[str, Any] \| None=None) -> FileListResponse` | List files via the OpenAI Files endpoint. | PUBLIC |
| `delete_file` | `async def delete_file(file_id: str) -> bool` | Delete an uploaded file.  Returns ``True`` on success. | PUBLIC |
| `download_file` | `async def download_file(file_id: str) -> ProviderFileContent` | Download the raw content of a file. | PUBLIC |
| `_stage_batch_requests` | `async def _stage_batch_requests(requests: list[BatchRequest]) -> str` | Serialise a list of batch requests to a JSONL blob and upload it. | INTERNAL |
| `create_batch` | `async def create_batch(requests: list[BatchRequest], endpoint: str='/v1/chat/completions', completion_window: str='24h', metadata: dict[str, Any] \| None=None, extra_params: dict[str, Any] \| None=None) -> BatchObject` | Create an OpenAI batch. | PUBLIC |
| `retrieve_batch` | `async def retrieve_batch(batch_id: str) -> BatchObject` | Fetch a batch by id. | PUBLIC |
| `list_batches` | `async def list_batches(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> BatchListResponse` | List recent batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(batch_id: str) -> BatchObject` | Cancel an in-flight batch. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(training_file: str, model: str, hyperparameters: FineTuneHyperparameters \| None=None, validation_file: str \| None=None, suffix: str \| None=None, extra_params: dict[str, Any] \| None=None) -> FineTuneJob` | Create a fine-tuning job. | PUBLIC |
| `retrieve_fine_tuning_job` | `async def retrieve_fine_tuning_job(job_id: str) -> FineTuneJob` | Fetch a fine-tuning job by id. | PUBLIC |
| `list_fine_tuning_jobs` | `async def list_fine_tuning_jobs(limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> FineTuneJobList` | List recent fine-tuning jobs. | PUBLIC |
| `list_fine_tuning_events` | `async def list_fine_tuning_events(job_id: str, limit: int=20, after: str \| None=None, extra_params: dict[str, Any] \| None=None) -> list[FineTuneEvent]` | List the event log of a fine-tuning job. | PUBLIC |
| `cancel_fine_tuning_job` | `async def cancel_fine_tuning_job(job_id: str) -> FineTuneJob` | Cancel an in-flight fine-tuning job. | PUBLIC |
| `create_response` | `async def create_response(input: str \| list[dict[str, Any]], model: str \| None=None, instructions: str \| None=None, tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_output_tokens: int \| None=None, stream: bool=False, background: bool=False, previous_response_id: str \| None=None, extra_params: dict[str, Any] \| None=None) -> ResponseObject` | Call the OpenAI Responses API. | PUBLIC |
| `retrieve_response` | `async def retrieve_response(response_id: str) -> ResponseObject` | Fetch a previously-created response by id. | PUBLIC |
| `delete_response` | `async def delete_response(response_id: str) -> bool` | Delete a previously-created response by id. | PUBLIC |
| `create_realtime_session` | `async def create_realtime_session(config: RealtimeSessionConfig \| None=None, extra_params: dict[str, Any] \| None=None) -> RealtimeSession` | Open a Realtime WebSocket session. | PUBLIC |
| `_open_realtime_transport` | `async def _open_realtime_transport(_session_id: str, cfg: RealtimeSessionConfig) -> Any` | Best-effort open of a WebSocket transport for Realtime. | INTERNAL |

## Extended video / rerank / decisions surface

- `decision_dialect` defaults to `"openai"` (`/decisions`); System One providers set
  `"systemone"` (`/systemone`).
- `generate_video(prompt, model=None, image=None, size=None, seconds=None, extra_params=None)`
  posts to `/videos` and returns `VideoGenerationResponse`.
- `retrieve_video(video_id, model=None, download=True)` polls `/videos/{id}` and downloads
  `/videos/{id}/content` when complete.
- `rerank(query, documents, model=None, top_n=None)` posts to `/rerank` and returns
  `RerankResponse`.
- `create_decision(state, questions, model=None, images=None, keep_alive=None)` dispatches by
  dialect and returns `DecisionResponse`; the video-status, decision-answer, and OpenAI /
  System One payload helpers live in `_multimodal_parsers.py` and are re-exported for these methods. OpenAI dialect sends `input` plus `input_text` /
  `input_image` content blocks for images; System One answers include `noul` predicate
  probabilities.
- OpenAI operation defaults: embeddings `text-embedding-3-small`, moderation
  `omni-moderation-latest`, videos `sora-2`, decisions `gpt-6-luna` (used only when no
  operation-specific model is configured). Non-OpenAI profiles keep their configured model.
