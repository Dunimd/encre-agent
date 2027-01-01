# `harness/encre/backends/_base_services.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 287 lines |
| Tag | — |
| `__all__` | — |
| Source | [_base_services.py](../../../harness/encre/backends/_base_services.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_BaseServicesMixin`

## Classes

### `_BaseServicesMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `download_file` | `async def download_file(_file_id: str) -> ProviderFileContent` | Download the raw content of an uploaded file. | PUBLIC |
| `create_batch` | `async def create_batch(_requests: list[BatchRequest], _endpoint: str='/v1/chat/completions', _completion_window: str='24h', _metadata: dict[str, Any] \| None=None, _extra_params: dict[str, Any] \| None=None) -> BatchObject` | Create a batch of API requests for asynchronous processing. | PUBLIC |
| `retrieve_batch` | `async def retrieve_batch(_batch_id: str) -> BatchObject` | Fetch the current state of a batch. | PUBLIC |
| `list_batches` | `async def list_batches(_limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> BatchListResponse` | List the most recent batches. | PUBLIC |
| `cancel_batch` | `async def cancel_batch(_batch_id: str) -> BatchObject` | Cancel an in-flight batch. | PUBLIC |
| `create_fine_tuning_job` | `async def create_fine_tuning_job(_training_file: str, _model: str, _hyperparameters: FineTuneHyperparameters \| None=None, _validation_file: str \| None=None, _suffix: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> FineTuneJob` | Create a supervised fine-tuning job. | PUBLIC |
| `retrieve_fine_tuning_job` | `async def retrieve_fine_tuning_job(_job_id: str) -> FineTuneJob` | Fetch a fine-tuning job by id. | PUBLIC |
| `list_fine_tuning_jobs` | `async def list_fine_tuning_jobs(_limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> FineTuneJobList` | List the most recent fine-tuning jobs. | PUBLIC |
| `list_fine_tuning_events` | `async def list_fine_tuning_events(_job_id: str, _limit: int=20, _after: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> list[FineTuneEvent]` | List the event log of a fine-tuning job. | PUBLIC |
| `cancel_fine_tuning_job` | `async def cancel_fine_tuning_job(_job_id: str) -> FineTuneJob` | Cancel an in-flight fine-tuning job. | PUBLIC |
| `create_realtime_session` | `async def create_realtime_session(_config: RealtimeSessionConfig \| None=None, _extra_params: dict[str, Any] \| None=None) -> RealtimeSession` | Open a Realtime (WebSocket) session with the provider. | PUBLIC |
| `close_realtime_session` | `async def close_realtime_session(_session: RealtimeSession) -> None` | Close a previously-opened Realtime session. | PUBLIC |
| `create_response` | `async def create_response(_input: str \| list[dict[str, Any]], _model: str \| None=None, _instructions: str \| None=None, _tools: list[dict[str, Any]] \| None=None, _tool_choice: str='auto', _temperature: float=0.0, _max_output_tokens: int \| None=None, _stream: bool=False, _background: bool=False, _previous_response_id: str \| None=None, _extra_params: dict[str, Any] \| None=None) -> ResponseObject` | Call the OpenAI Responses API (unified chat + tools endpoint). | PUBLIC |
| `retrieve_response` | `async def retrieve_response(_response_id: str) -> ResponseObject` | Fetch a previously-created response by id. | PUBLIC |
| `delete_response` | `async def delete_response(_response_id: str) -> bool` | Delete a previously-created response by id. | PUBLIC |
