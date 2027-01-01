# `core/encre_agent/protocol/handlers/automation.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 839 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [automation.py](../../../../core/encre_agent/protocol/handlers/automation.py) |

## Session binding

Every handler touches the resident session through `self._touch_active_session()` (never `_get_or_create_session()`): automation CRUD and history are read-only control paths and must not create a hidden persisted session after a deletion cleared `_current_session_id`.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AutomationHandlers` | class | `class AutomationHandlers` | Scheduled-job CRUD, execution-history serialisation and broadcast mixin. | PUBLIC |

## Classes

### `AutomationHandlers`

Visibility: **PUBLIC** · Scheduled-job CRUD, execution-history serialisation and broadcast mixin.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_is_firmiana_job` | `def _is_firmiana_job(job: Any) -> bool` | True when `job.metadata.origin == "firmiana"`; such jobs are owned by the Firmiana surface and excluded from generic automation listings/history/broadcasts. | INTERNAL |
| `_build_automation_jobs` | `def _build_automation_jobs() -> list[dict[str, Any]]` | Serialise every non-Firmiana scheduled job definition into a response payload. | INTERNAL |
| `_build_automation_agent_config` | `def _build_automation_agent_config(mc: ModelConfig, workspace: str='', permission_mode: str='') -> dict[str, Any]` | Snapshot one :class:`encre.config.ModelConfig` into a job agent config. | INTERNAL |
| `_resolve_automation_model` | `def _resolve_automation_model(model_index: int, workspace: str='', permission_mode: str='') -> tuple[int, dict[str, Any] \| None]` | Resolve a requested model index to an *enabled* model, defensively. | INTERNAL |
| `create_automation_job` | `def create_automation_job(*, name: str, prompt: str, cron: str='', fire_at: float \| None=None, tag: str='', model_index: int=-1, workspace: str='', permission_mode: str='', push_gateways: list[str] \| None=None, metadata: dict[str, Any] \| None=None) -> str` | Single job-creation path shared by the client handler and Firmiana's task bridge. | PUBLIC |
| `_build_automation_history` | `def _build_automation_history() -> list[dict[str, Any]]` | Serialise the global execution history for the UI, excluding Firmiana-origin jobs (messages loaded through the shared `HandlerBase._load_sub_agent_transcript` reader). | INTERNAL |
| `broadcast_automation_update` | `def broadcast_automation_update(job: Any=None) -> None` | Push the refreshed history (and a finished result) to every client. | PUBLIC |
| `broadcast_automation_progress` | `async def broadcast_automation_progress(job: Any=None, event_type: str='', event_data: dict[str, Any] \| None=None) -> None` | Relay one live streaming event from a running automation job. | PUBLIC |
| `_h_automation_list_jobs` | `async def _h_automation_list_jobs(ws: Any, msg: ClientAutomationListJobs) -> None` | Reply with the current job definitions. | INTERNAL |
| `_h_automation_create_job` | `async def _h_automation_create_job(ws: Any, msg: ClientAutomationCreateJob) -> None` | Schedule a new automation job. | INTERNAL |
| `_h_automation_cancel_job` | `async def _h_automation_cancel_job(ws: Any, msg: ClientAutomationCancelJob) -> None` | Cancel a job so it no longer fires on its schedule. | INTERNAL |
| `_h_automation_toggle_job` | `async def _h_automation_toggle_job(ws: Any, msg: ClientAutomationToggleJob) -> None` | Enable or disable a job without deleting it. | INTERNAL |
| `_h_automation_update_job` | `async def _h_automation_update_job(ws: Any, msg: ClientAutomationUpdateJob) -> None` | Rewrite an existing job definition. | INTERNAL |
| `_h_automation_delete_job` | `async def _h_automation_delete_job(ws: Any, msg: ClientAutomationDeleteJob) -> None` | Delete a job definition while retaining its execution history. | INTERNAL |
| `_h_automation_delete_execution` | `async def _h_automation_delete_execution(ws: Any, msg: ClientAutomationDeleteExecution) -> None` | Remove one past execution, including its stored sub-agent transcript. | INTERNAL |
| `_h_automation_rename_execution` | `async def _h_automation_rename_execution(ws: Any, msg: ClientAutomationRenameExecution) -> None` | Rename a past execution entry in the history view. | INTERNAL |
| `_h_automation_get_history` | `async def _h_automation_get_history(ws: Any, msg: ClientAutomationGetHistory) -> None` | Reply with the newest-first execution history timeline. | INTERNAL |
