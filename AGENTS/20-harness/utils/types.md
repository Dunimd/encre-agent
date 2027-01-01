# `harness/encre/utils/types.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 1301 lines |
| Tag | — |
| `__all__` | — |
| Source | [types.py](../../../harness/encre/utils/types.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `TextDelta` | class | `class TextDelta` | A chunk of streamed assistant text output. | PUBLIC |
| `ThinkingDelta` | class | `class ThinkingDelta` | A chunk of streamed model reasoning / "thinking" text. | PUBLIC |
| `ToolCallStart` | class | `class ToolCallStart` | Marks the beginning of a tool invocation (name + unique id). | PUBLIC |
| `ToolCallDelta` | class | `class ToolCallDelta` | One key/value fragment of a tool call's streaming arguments. | PUBLIC |
| `ToolCallEnd` | class | `class ToolCallEnd` | Marks the end of a streamed tool call identified by *id*. | PUBLIC |
| `ToolProgress` | class | `class ToolProgress` | Progress/status update for a long-running tool (or sub-agent). | PUBLIC |
| `ToolResult` | class | `class ToolResult` | Final result of a tool call, with an error flag and sub-agent context. | PUBLIC |
| `PermissionRequest` | class | `class PermissionRequest` | Asks the frontend/user whether a tool may run and why. | PUBLIC |
| `EngineInstallRequest` | class | `class EngineInstallRequest` | Sent to frontend when a tool needs a missing engine / driver | PUBLIC |
| `EngineInstallProgress` | class | `class EngineInstallProgress` | Progress update for an in-flight engine install / connect. | PUBLIC |
| `QuestionRequest` | class | `class QuestionRequest` | Sent to frontend when the model asks the user questions. | PUBLIC |
| `Finish` | class | `class Finish` |  | PUBLIC |
| `Artifact` | class | `class Artifact` | A structured artifact produced by the agent (attached file/resource). | PUBLIC |
| `Reference` | class | `class Reference` | A reference (link/citation) surfaced by the agent. | PUBLIC |
| `PlanUpdate` | class | `class PlanUpdate` | Incremental update to the agent's plan/outline items. | PUBLIC |
| `GoalModeChanged` | class | `class GoalModeChanged` | Emitted when the agent enters or exits goal mode. | PUBLIC |
| `ReviewData` | class | `class ReviewData` | A spec document submitted for user review. | PUBLIC |
| `CompactStarting` | class | `class CompactStarting` | Signals that a context compaction is about to begin. | PUBLIC |
| `CompactFailed` | class | `class CompactFailed` | Signals that a compaction did NOT produce a compacted result. | PUBLIC |
| `CompactNotification` | class | `class CompactNotification` | Reports the before/after message and token counts of a compaction. | PUBLIC |
| `SystemMessage` | class | `class SystemMessage` | A system-level notification to be rendered in the conversation. | PUBLIC |
| `ModelSwitch` | class | `class ModelSwitch` | The active model changed mid-session. | PUBLIC |
| `EditProposal` | class | `class EditProposal` | A pending file edit the agent proposes but has not yet applied. | PUBLIC |
| `create_edit_proposal` | function | `def create_edit_proposal(tool_call_id: str, file_path: str, diff_text: str, original: str, proposed: str, added: int, removed: int, summary: str='') -> EditProposal` |  | PUBLIC |
| `AssistantBoundary` | class | `class AssistantBoundary` | Marker event separating two assistant turns (no payload). | PUBLIC |
| `WorkflowStartedEvent` | class | `class WorkflowStartedEvent` | Emitted when a multi-task workflow begins executing. | PUBLIC |
| `WorkflowTaskEvent` | class | `class WorkflowTaskEvent` | Per-task status change inside a running workflow. | PUBLIC |
| `WorkflowCompletedEvent` | class | `class WorkflowCompletedEvent` | Summary emitted when a workflow finishes (success + counts + duration). | PUBLIC |
| `TextContent` | class | `class TextContent` | A plain text content block for multimodal messages. | PUBLIC |
| `ImageContent` | class | `class ImageContent` | An inline image (base64 data or remote URL) content block. | PUBLIC |
| `FileContent` | class | `class FileContent` | An inline file (base64) content block. | PUBLIC |
| `ToolUseContent` | class | `class ToolUseContent` | A tool invocation request carried inside a content block. | PUBLIC |
| `ToolResultContent` | class | `class ToolResultContent` | The result of a tool use, embedded as a content block. | PUBLIC |
| `BackendText` | class | `class BackendText` | Normalised text chunk emitted by a backend adapter. | PUBLIC |
| `BackendThinking` | class | `class BackendThinking` | Normalised reasoning chunk emitted by a backend adapter. | PUBLIC |
| `BackendToolCall` | class | `class BackendToolCall` | Normalised tool call (full arguments) from a backend adapter. | PUBLIC |
| `BackendToolCallDelta` | class | `class BackendToolCallDelta` | Normalised streaming fragment of a backend tool call. | PUBLIC |
| `BackendFinish` | class | `class BackendFinish` | Normalised finish event from a backend adapter. | PUBLIC |
| `BackendError` | class | `class BackendError` | Normalised, code-classified error event from a backend adapter. | PUBLIC |
| `PermissionAllow` | class | `class PermissionAllow` | Decision: permit the tool call to run. | PUBLIC |
| `PermissionDeny` | class | `class PermissionDeny` | Decision: reject the tool call. | PUBLIC |
| `PermissionAsk` | class | `class PermissionAsk` | Decision: ask the user before running, bound to a rule id. | PUBLIC |
| `AdaptiveThinking` | class | `class AdaptiveThinking` | Budgeted "thinking" that scales with the model's token budget. | PUBLIC |
| `EnabledThinking` | class | `class EnabledThinking` | Fixed-budget thinking mode. | PUBLIC |
| `DisabledThinking` | class | `class DisabledThinking` | Thinking turned off entirely. | PUBLIC |
| `create_text_delta` | function | `def create_text_delta(text: str) -> TextDelta` |  | PUBLIC |
| `create_thinking_delta` | function | `def create_thinking_delta(text: str) -> ThinkingDelta` |  | PUBLIC |
| `create_tool_call_start` | function | `def create_tool_call_start(name: str, id: str) -> ToolCallStart` |  | PUBLIC |
| `create_tool_call_delta` | function | `def create_tool_call_delta(id: str, key: str, value: str) -> ToolCallDelta` |  | PUBLIC |
| `create_tool_call_end` | function | `def create_tool_call_end(id: str) -> ToolCallEnd` |  | PUBLIC |
| `create_tool_progress` | function | `def create_tool_progress(id: str, tool_name: str, status: str, sub_agent_messages: list[dict[str, Any]] \| None=None, content: str \| None=None) -> ToolProgress` |  | PUBLIC |
| `create_sub_agent_task_divider` | function | `def create_sub_agent_task_divider(index: int, name: str, status: str='running') -> dict[str, Any]` | Build a ``task_divider`` message for a parallel sub-agent transcript. | PUBLIC |
| `create_tool_result` | function | `def create_tool_result(id: str, content: str, is_error: bool=False, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> ToolResult` |  | PUBLIC |
| `create_permission_request` | function | `def create_permission_request(tool_name: str, reason: str, *, escalation: bool=False, justification: str='') -> PermissionRequest` |  | PUBLIC |
| `create_question_request` | function | `def create_question_request(tool_call_id: str, questions: list[dict[str, Any]]) -> QuestionRequest` |  | PUBLIC |
| `create_finish` | function | `def create_finish(reason: FinishReason, usage: dict[str, Any] \| None=None, error: str \| None=None, error_code: str='', error_category: str='', compacted: bool=False, context_usage: dict[str, Any] \| None=None, structured_output: Any=None) -> Finish` |  | PUBLIC |
| `create_system_message` | function | `def create_system_message(content: str, kind: str='info') -> SystemMessage` |  | PUBLIC |
| `create_backend_text` | function | `def create_backend_text(text: str) -> BackendText` |  | PUBLIC |
| `create_backend_thinking` | function | `def create_backend_thinking(text: str, signature_delta: str \| None=None) -> BackendThinking` |  | PUBLIC |
| `create_backend_tool_call` | function | `def create_backend_tool_call(id: str, name: str, arguments: str) -> BackendToolCall` |  | PUBLIC |
| `create_backend_tool_call_delta` | function | `def create_backend_tool_call_delta(index: int, key: str, value: str) -> BackendToolCallDelta` |  | PUBLIC |
| `create_backend_finish` | function | `def create_backend_finish(reason: str, usage: dict[str, Any] \| None=None) -> BackendFinish` |  | PUBLIC |
| `create_backend_error` | function | `def create_backend_error(error: str, code: str='unknown', category: str='unknown', retryable: bool=False, retry_after: float \| None=None, details: dict[str, Any] \| None=None) -> BackendError` |  | PUBLIC |
| `create_retry_notice` | function | `def create_retry_notice(scope: str='request', attempt: int=1, max_attempts: int=0, delay_ms: int=0, message: str='', status_code: int=0, error_class: str='') -> RetryObservation` |  | PUBLIC |
| `create_artifact` | function | `def create_artifact(artifact: dict[str, Any]) -> Artifact` |  | PUBLIC |
| `create_assistant_boundary` | function | `def create_assistant_boundary() -> AssistantBoundary` |  | PUBLIC |
| `create_goal_mode_changed` | function | `def create_goal_mode_changed(active: bool, reason: str='') -> GoalModeChanged` |  | PUBLIC |
| `create_review_data` | function | `def create_review_data(review_id: str, content: str, file_path: str, dir_path: str='', mode: str='goal', status: str='review', files: list \| None=None, feedback: str='', call_id: str='') -> ReviewData` |  | PUBLIC |
| `BranchMetaData` | class | `class BranchMetaData` | Static metadata describing a single conversation branch. | PUBLIC |
| `BranchUpdated` | class | `class BranchUpdated` | Emitted when the branch tree changes (a branch is created, deleted, | PUBLIC |
| `BranchSwitched` | class | `class BranchSwitched` | Emitted when the user switches to a different branch. | PUBLIC |
| `BranchRolledBack` | class | `class BranchRolledBack` | Emitted when a branch is rolled back (messages are removed). | PUBLIC |
| `ImageResult` | class | `class ImageResult` | A single generated or edited image. | PUBLIC |
| `ImageGenerationResponse` | class | `class ImageGenerationResponse` | Response wrapper for image generation / edit calls. | PUBLIC |
| `AudioResult` | class | `class AudioResult` | A single generated speech or transcribed text. | PUBLIC |
| `EmbeddingResult` | class | `class EmbeddingResult` | A single embedding vector plus its provenance. | PUBLIC |
| `EmbeddingResponse` | class | `class EmbeddingResponse` | Embedding response wrapper matching the OpenAI embeddings API. | PUBLIC |
| `ModerationCategory` | class | `class ModerationCategory` | A single moderation category score. | PUBLIC |
| `ModerationResult` | class | `class ModerationResult` | Moderation classification result for a single input. | PUBLIC |
| `ModerationResponse` | class | `class ModerationResponse` | Moderation response wrapper matching the OpenAI moderations API. | PUBLIC |
| `FileObject` | class | `class FileObject` | Metadata for a provider-managed file (uploaded / staged). | PUBLIC |
| `FileListResponse` | class | `class FileListResponse` | Listing response for provider file APIs. | PUBLIC |
| `ProviderFileContent` | class | `class ProviderFileContent` | Raw content of a downloaded provider file. | PUBLIC |
| `BatchRequest` | class | `class BatchRequest` | Descriptor for a single request inside a provider batch. | PUBLIC |
| `BatchObject` | class | `class BatchObject` | Provider batch job metadata. | PUBLIC |
| `BatchListResponse` | class | `class BatchListResponse` | Listing response for provider batch APIs. | PUBLIC |
| `FineTuneHyperparameters` | class | `class FineTuneHyperparameters` | Hyperparameters for a fine-tuning job. | PUBLIC |
| `FineTuneJob` | class | `class FineTuneJob` | Provider fine-tuning job metadata. | PUBLIC |
| `FineTuneEvent` | class | `class FineTuneEvent` | Single event from a fine-tuning job's event log. | PUBLIC |
| `FineTuneJobList` | class | `class FineTuneJobList` | Listing response for provider fine-tuning APIs. | PUBLIC |
| `RealtimeSessionConfig` | class | `class RealtimeSessionConfig` | Configuration for an OpenAI Realtime WebSocket session. | PUBLIC |
| `RealtimeSession` | class | `class RealtimeSession` | Handle to an active Realtime session. | PUBLIC |
| `ResponseObject` | class | `class ResponseObject` | OpenAI Responses API response object. | PUBLIC |

## Classes

### `TextDelta`

Visibility: **PUBLIC** · A chunk of streamed assistant text output.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `` |

### `ThinkingDelta`

Visibility: **PUBLIC** · A chunk of streamed model reasoning / "thinking" text.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `` |

### `ToolCallStart`

Visibility: **PUBLIC** · Marks the beginning of a tool invocation (name + unique id).

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `id` | `str` | `` |

### `ToolCallDelta`

Visibility: **PUBLIC** · One key/value fragment of a tool call's streaming arguments.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `key` | `str` | `` |
| `value` | `str` | `` |

### `ToolCallEnd`

Visibility: **PUBLIC** · Marks the end of a streamed tool call identified by *id*.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |

### `ToolProgress`

Visibility: **PUBLIC** · Progress/status update for a long-running tool (or sub-agent).

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `tool_name` | `str` | `` |
| `status` | `str` | `` |
| `sub_agent_messages` | `list[dict[str, Any]] \| None` | `None` |
| `content` | `str \| None` | `None` |

### `ToolResult`

Visibility: **PUBLIC** · Final result of a tool call, with an error flag and sub-agent context.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `content` | `str` | `` |
| `is_error` | `bool` | `` |
| `error_code` | `str` | `''` |
| `error_category` | `str` | `''` |
| `sub_agent_messages` | `list[dict[str, Any]] \| None` | `None` |
| `sub_agent_session_id` | `str \| None` | `None` |

### `PermissionRequest`

Visibility: **PUBLIC** · Asks the frontend/user whether a tool may run and why.

| Field | Type | Default |
|---|---|---|
| `tool_name` | `str` | `` |
| `reason` | `str` | `` |
| `escalation` | `bool` | `False` |
| `justification` | `str` | `''` |

### `EngineInstallRequest`

Visibility: **PUBLIC** · Sent to frontend when a tool needs a missing engine / driver

| Field | Type | Default |
|---|---|---|
| `request_id` | `str` | `` |
| `engine` | `str` | `` |
| `title` | `str` | `` |
| `body` | `str` | `` |
| `hint` | `str` | `''` |
| `options` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `title_code` | `str` | `''` |
| `title_args` | `dict[str, str]` | `field(default_factory=dict)` |
| `body_code` | `str` | `''` |
| `body_args` | `dict[str, str]` | `field(default_factory=dict)` |
| `hint_code` | `str` | `''` |
| `hint_args` | `dict[str, str]` | `field(default_factory=dict)` |

### `EngineInstallProgress`

Visibility: **PUBLIC** · Progress update for an in-flight engine install / connect.

| Field | Type | Default |
|---|---|---|
| `request_id` | `str` | `` |
| `pct` | `float` | `` |
| `message` | `str` | `` |
| `sub_message` | `str` | `''` |
| `indeterminate` | `bool` | `False` |
| `status` | `str` | `'running'` |
| `message_code` | `str` | `''` |
| `message_args` | `dict[str, str]` | `field(default_factory=dict)` |
| `sub_message_code` | `str` | `''` |
| `sub_message_args` | `dict[str, str]` | `field(default_factory=dict)` |

### `QuestionRequest`

Visibility: **PUBLIC** · Sent to frontend when the model asks the user questions.

| Field | Type | Default |
|---|---|---|
| `tool_call_id` | `str` | `` |
| `questions` | `list[dict[str, Any]]` | `` |

### `Finish`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `reason` | `FinishReason` | `` |
| `usage` | `dict[str, Any] \| None` | `None` |
| `error` | `str \| None` | `None` |
| `error_code` | `str` | `''` |
| `error_category` | `str` | `''` |
| `compacted` | `bool` | `False` |
| `context_usage` | `dict[str, Any] \| None` | `None` |

### `Artifact`

Visibility: **PUBLIC** · A structured artifact produced by the agent (attached file/resource).

| Field | Type | Default |
|---|---|---|
| `artifact` | `dict[str, Any]` | `` |

### `Reference`

Visibility: **PUBLIC** · A reference (link/citation) surfaced by the agent.

| Field | Type | Default |
|---|---|---|
| `reference` | `dict[str, Any]` | `` |

### `PlanUpdate`

Visibility: **PUBLIC** · Incremental update to the agent's plan/outline items.

| Field | Type | Default |
|---|---|---|
| `plan_items` | `list[dict[str, Any]]` | `` |

### `GoalModeChanged`

Visibility: **PUBLIC** · Emitted when the agent enters or exits goal mode.

| Field | Type | Default |
|---|---|---|
| `active` | `bool` | `` |
| `reason` | `str` | `''` |

### `ReviewData`

Visibility: **PUBLIC** · A spec document submitted for user review.

| Field | Type | Default |
|---|---|---|
| `review_id` | `str` | `` |
| `content` | `str` | `` |
| `file_path` | `str` | `` |
| `dir_path` | `str` | `` |
| `mode` | `str` | `` |
| `status` | `str` | `` |
| `files` | `list` | `field(default_factory=list)` |
| `feedback` | `str` | `''` |
| `call_id` | `str` | `''` |

### `CompactStarting`

Visibility: **PUBLIC** · Signals that a context compaction is about to begin.

| Field | Type | Default |
|---|---|---|
| `notice_id` | `str` | `''` |
| `anchor_id` | `str` | `''` |
| `anchor_message_id` | `str` | `''` |
| `anchor_segment_index` | `int` | `-1` |

### `CompactFailed`

Visibility: **PUBLIC** · Signals that a compaction did NOT produce a compacted result.

| Field | Type | Default |
|---|---|---|
| `reason` | `str` | `''` |
| `notice_id` | `str` | `''` |

### `CompactNotification`

Visibility: **PUBLIC** · Reports the before/after message and token counts of a compaction.

| Field | Type | Default |
|---|---|---|
| `old_count` | `int` | `` |
| `new_count` | `int` | `` |
| `old_tokens` | `int` | `` |
| `new_tokens` | `int` | `` |
| `notice_id` | `str` | `''` |
| `anchor_id` | `str` | `''` |
| `anchor_message_id` | `str` | `''` |
| `anchor_segment_index` | `int` | `-1` |

### `SystemMessage`

Visibility: **PUBLIC** · A system-level notification to be rendered in the conversation.

| Field | Type | Default |
|---|---|---|
| `content` | `str` | `` |
| `kind` | `str` | `'info'` |

### `ModelSwitch`

Visibility: **PUBLIC** · The active model changed mid-session.

Internal loop event for refreshing the context gauge and model selector; it is not persisted or rendered as a transcript notice.

| Field | Type | Default |
|---|---|---|
| `from_model` | `str` | `''` |
| `to_model` | `str` | `''` |
| `reason` | `str` | `''` |
| `source` | `str` | `'manual'` |

### `EditProposal`

Visibility: **PUBLIC** · A pending file edit the agent proposes but has not yet applied.

| Field | Type | Default |
|---|---|---|
| `tool_call_id` | `str` | `` |
| `file_path` | `str` | `` |
| `diff_text` | `str` | `` |
| `original` | `str` | `` |
| `proposed` | `str` | `` |
| `added` | `int` | `` |
| `removed` | `int` | `` |
| `summary` | `str` | `''` |

### `AssistantBoundary`

Visibility: **PUBLIC** · Marker event separating two assistant turns (no payload).

### `WorkflowStartedEvent`

Visibility: **PUBLIC** · Emitted when a multi-task workflow begins executing.

| Field | Type | Default |
|---|---|---|
| `workflow_id` | `str` | `` |
| `goal` | `str` | `` |
| `total_tasks` | `int` | `` |
| `task_ids` | `list[str]` | `field(default_factory=list)` |

### `WorkflowTaskEvent`

Visibility: **PUBLIC** · Per-task status change inside a running workflow.

| Field | Type | Default |
|---|---|---|
| `workflow_id` | `str` | `` |
| `task_id` | `str` | `` |
| `task_name` | `str` | `` |
| `status` | `str` | `` |

### `WorkflowCompletedEvent`

Visibility: **PUBLIC** · Summary emitted when a workflow finishes (success + counts + duration).

| Field | Type | Default |
|---|---|---|
| `workflow_id` | `str` | `` |
| `goal` | `str` | `` |
| `success` | `bool` | `` |
| `completed_count` | `int` | `0` |
| `failed_count` | `int` | `0` |
| `skipped_count` | `int` | `0` |
| `total_duration` | `float` | `0.0` |

### `TextContent`

Visibility: **PUBLIC** · A plain text content block for multimodal messages.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'text'` |
| `text` | `str` | `''` |

### `ImageContent`

Visibility: **PUBLIC** · An inline image (base64 data or remote URL) content block.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'image'` |
| `data` | `str` | `''` |
| `mime_type` | `str` | `'image/png'` |
| `source_url` | `str` | `''` |

### `FileContent`

Visibility: **PUBLIC** · An inline file (base64) content block.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'file'` |
| `data` | `str` | `''` |
| `filename` | `str` | `''` |
| `mime_type` | `str` | `'application/octet-stream'` |

### `ToolUseContent`

Visibility: **PUBLIC** · A tool invocation request carried inside a content block.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'tool_use'` |
| `id` | `str` | `''` |
| `name` | `str` | `''` |
| `input` | `dict[str, Any] \| None` | `None` |

### `ToolResultContent`

Visibility: **PUBLIC** · The result of a tool use, embedded as a content block.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'tool_result'` |
| `tool_use_id` | `str` | `''` |
| `content` | `str` | `''` |
| `is_error` | `bool` | `False` |

### `BackendText`

Visibility: **PUBLIC** · Normalised text chunk emitted by a backend adapter.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `` |

### `BackendThinking`

Visibility: **PUBLIC** · Normalised reasoning chunk emitted by a backend adapter.

| Field | Type | Default |
|---|---|---|
| `text` | `str` | `` |
| `signature_delta` | `str \| None` | `None` |

### `BackendToolCall`

Visibility: **PUBLIC** · Normalised tool call (full arguments) from a backend adapter.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `name` | `str` | `` |
| `arguments` | `str` | `` |

### `BackendToolCallDelta`

Visibility: **PUBLIC** · Normalised streaming fragment of a backend tool call.

| Field | Type | Default |
|---|---|---|
| `index` | `int` | `` |
| `key` | `str` | `` |
| `value` | `str` | `` |

### `BackendFinish`

Visibility: **PUBLIC** · Normalised finish event from a backend adapter.

| Field | Type | Default |
|---|---|---|
| `reason` | `str` | `` |
| `usage` | `dict[str, Any] \| None` | `None` |

### `BackendError`

Visibility: **PUBLIC** · Normalised, code-classified error event from a backend adapter.

| Field | Type | Default |
|---|---|---|
| `error` | `str` | `` |
| `code` | `str` | `'unknown'` |
| `category` | `str` | `'unknown'` |
| `retryable` | `bool` | `False` |
| `retry_after` | `float \| None` | `None` |
| `details` | `dict[str, Any] \| None` | `None` |

### `PermissionAllow`

Visibility: **PUBLIC** · Decision: permit the tool call to run.

| Field | Type | Default |
|---|---|---|
| `behavior` | `PermissionBehavior` | `'allow'` |
| `reason` | `str` | `''` |

### `PermissionDeny`

Visibility: **PUBLIC** · Decision: reject the tool call.

| Field | Type | Default |
|---|---|---|
| `behavior` | `PermissionBehavior` | `'deny'` |
| `reason` | `str` | `''` |

### `PermissionAsk`

Visibility: **PUBLIC** · Decision: ask the user before running, bound to a rule id.

| Field | Type | Default |
|---|---|---|
| `behavior` | `PermissionBehavior` | `'ask'` |
| `reason` | `str` | `''` |
| `rule` | `str` | `''` |

### `AdaptiveThinking`

Visibility: **PUBLIC** · Budgeted "thinking" that scales with the model's token budget.

| Field | Type | Default |
|---|---|---|
| `enabled` | `bool` | `True` |
| `min_tokens` | `int` | `1024` |
| `max_tokens` | `int` | `8192` |
| `budget_ratio` | `float` | `0.5` |
| `level` | `str` | `''` |

### `EnabledThinking`

Visibility: **PUBLIC** · Fixed-budget thinking mode.

| Field | Type | Default |
|---|---|---|
| `enabled` | `bool` | `True` |
| `budget_tokens` | `int` | `4096` |
| `level` | `str` | `''` |
| `selectable` | `bool` | `True` |

### `DisabledThinking`

Visibility: **PUBLIC** · Thinking turned off entirely.

| Field | Type | Default |
|---|---|---|
| `enabled` | `bool` | `False` |
| `level` | `str` | `''` |

### `BranchMetaData`

Visibility: **PUBLIC** · Static metadata describing a single conversation branch.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `parent_branch_id` | `str \| None` | `None` |
| `fork_point_message_id` | `str \| None` | `None` |
| `created_at` | `float` | `0.0` |
| `messages_count` | `int` | `0` |
| `tokens` | `dict[str, int]` | `field(default_factory=lambda: {'input': 0, 'output': 0, 'total': 0})` |

### `BranchUpdated`

Visibility: **PUBLIC** · Emitted when the branch tree changes (a branch is created, deleted,

| Field | Type | Default |
|---|---|---|
| `active_branch_id` | `str` | `` |
| `branches` | `list[dict[str, Any]]` | `` |
| `messages` | `list[dict[str, Any]]` | `` |

### `BranchSwitched`

Visibility: **PUBLIC** · Emitted when the user switches to a different branch.

| Field | Type | Default |
|---|---|---|
| `branch_id` | `str` | `` |
| `messages` | `list[dict[str, Any]]` | `` |
| `branches` | `list[dict[str, Any]]` | `` |
| `tokens` | `dict[str, int] \| None` | `None` |

### `BranchRolledBack`

Visibility: **PUBLIC** · Emitted when a branch is rolled back (messages are removed).

| Field | Type | Default |
|---|---|---|
| `branch_id` | `str` | `` |
| `removed_message_ids` | `list[str]` | `` |

### `ImageResult`

Visibility: **PUBLIC** · A single generated or edited image.

| Field | Type | Default |
|---|---|---|
| `url` | `str` | `''` |
| `b64_json` | `str` | `''` |
| `revised_prompt` | `str` | `''` |
| `mime_type` | `str` | `'image/png'` |
| `width` | `int \| None` | `None` |
| `height` | `int \| None` | `None` |
| `model` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `ImageGenerationResponse`

Visibility: **PUBLIC** · Response wrapper for image generation / edit calls.

| Field | Type | Default |
|---|---|---|
| `created` | `int` | `0` |
| `data` | `list[ImageResult]` | `field(default_factory=list)` |
| `provider` | `str` | `''` |
| `model` | `str` | `''` |

### `AudioResult`

Visibility: **PUBLIC** · A single generated speech or transcribed text.

| Field | Type | Default |
|---|---|---|
| `audio_b64` | `str` | `''` |
| `audio_format` | `str` | `'mp3'` |
| `text` | `str` | `''` |
| `language` | `str` | `''` |
| `segments` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `duration` | `float \| None` | `None` |
| `model` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `EmbeddingResult`

Visibility: **PUBLIC** · A single embedding vector plus its provenance.

| Field | Type | Default |
|---|---|---|
| `index` | `int` | `0` |
| `embedding` | `list[float]` | `field(default_factory=list)` |
| `object` | `str` | `'embedding'` |
| `model` | `str` | `''` |

### `EmbeddingResponse`

Visibility: **PUBLIC** · Embedding response wrapper matching the OpenAI embeddings API.

| Field | Type | Default |
|---|---|---|
| `object` | `str` | `'list'` |
| `data` | `list[EmbeddingResult]` | `field(default_factory=list)` |
| `model` | `str` | `''` |
| `usage` | `dict[str, Any]` | `field(default_factory=dict)` |
| `provider` | `str` | `''` |

### `ModerationCategory`

Visibility: **PUBLIC** · A single moderation category score.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `''` |
| `score` | `float` | `0.0` |
| `flagged` | `bool` | `False` |

### `ModerationResult`

Visibility: **PUBLIC** · Moderation classification result for a single input.

| Field | Type | Default |
|---|---|---|
| `flagged` | `bool` | `False` |
| `categories` | `list[ModerationCategory]` | `field(default_factory=list)` |
| `category_scores` | `dict[str, float]` | `field(default_factory=dict)` |
| `input_text` | `str` | `''` |

### `ModerationResponse`

Visibility: **PUBLIC** · Moderation response wrapper matching the OpenAI moderations API.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `model` | `str` | `''` |
| `results` | `list[ModerationResult]` | `field(default_factory=list)` |
| `provider` | `str` | `''` |

### `FileObject`

Visibility: **PUBLIC** · Metadata for a provider-managed file (uploaded / staged).

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `object` | `str` | `'file'` |
| `bytes` | `int` | `0` |
| `created_at` | `int` | `0` |
| `filename` | `str` | `''` |
| `purpose` | `str` | `''` |
| `status` | `str` | `''` |
| `mime_type` | `str` | `''` |
| `provider` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `FileListResponse`

Visibility: **PUBLIC** · Listing response for provider file APIs.

| Field | Type | Default |
|---|---|---|
| `object` | `str` | `'list'` |
| `data` | `list[FileObject]` | `field(default_factory=list)` |
| `has_more` | `bool` | `False` |

### `ProviderFileContent`

Visibility: **PUBLIC** · Raw content of a downloaded provider file.

| Field | Type | Default |
|---|---|---|
| `file_id` | `str` | `''` |
| `filename` | `str` | `''` |
| `content_b64` | `str` | `''` |
| `mime_type` | `str` | `''` |
| `provider` | `str` | `''` |

### `BatchRequest`

Visibility: **PUBLIC** · Descriptor for a single request inside a provider batch.

| Field | Type | Default |
|---|---|---|
| `custom_id` | `str` | `''` |
| `method` | `str` | `'POST'` |
| `url` | `str` | `''` |
| `body` | `dict[str, Any]` | `field(default_factory=dict)` |

### `BatchObject`

Visibility: **PUBLIC** · Provider batch job metadata.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `object` | `str` | `'batch'` |
| `status` | `str` | `''` |
| `endpoint` | `str` | `''` |
| `input_file_id` | `str` | `''` |
| `completion_window` | `str` | `''` |
| `created_at` | `int` | `0` |
| `expires_at` | `int` | `0` |
| `completed_at` | `int \| None` | `None` |
| `failed_at` | `int \| None` | `None` |
| `request_counts` | `dict[str, int]` | `field(default_factory=dict)` |
| `output_file_id` | `str` | `''` |
| `error_file_id` | `str` | `''` |
| `provider` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `BatchListResponse`

Visibility: **PUBLIC** · Listing response for provider batch APIs.

| Field | Type | Default |
|---|---|---|
| `object` | `str` | `'list'` |
| `data` | `list[BatchObject]` | `field(default_factory=list)` |
| `has_more` | `bool` | `False` |

### `FineTuneHyperparameters`

Visibility: **PUBLIC** · Hyperparameters for a fine-tuning job.

| Field | Type | Default |
|---|---|---|
| `n_epochs` | `int \| str \| None` | `'auto'` |
| `batch_size` | `int \| str \| None` | `'auto'` |
| `learning_rate_multiplier` | `float \| str \| None` | `'auto'` |

### `FineTuneJob`

Visibility: **PUBLIC** · Provider fine-tuning job metadata.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `object` | `str` | `'fine_tuning.job'` |
| `model` | `str` | `''` |
| `created_at` | `int` | `0` |
| `finished_at` | `int \| None` | `None` |
| `fine_tuned_model` | `str` | `''` |
| `status` | `str` | `''` |
| `training_file` | `str` | `''` |
| `validation_file` | `str` | `''` |
| `hyperparameters` | `dict[str, Any]` | `field(default_factory=dict)` |
| `trained_tokens` | `int \| None` | `None` |
| `error` | `dict[str, Any]` | `field(default_factory=dict)` |
| `provider` | `str` | `''` |

### `FineTuneEvent`

Visibility: **PUBLIC** · Single event from a fine-tuning job's event log.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `created_at` | `int` | `0` |
| `level` | `str` | `'info'` |
| `message` | `str` | `''` |
| `data` | `dict[str, Any]` | `field(default_factory=dict)` |

### `FineTuneJobList`

Visibility: **PUBLIC** · Listing response for provider fine-tuning APIs.

| Field | Type | Default |
|---|---|---|
| `object` | `str` | `'list'` |
| `data` | `list[FineTuneJob]` | `field(default_factory=list)` |
| `has_more` | `bool` | `False` |

### `RealtimeSessionConfig`

Visibility: **PUBLIC** · Configuration for an OpenAI Realtime WebSocket session.

| Field | Type | Default |
|---|---|---|
| `model` | `str` | `''` |
| `voice` | `str` | `'alloy'` |
| `modalities` | `list[str]` | `field(default_factory=lambda: ['text', 'audio'])` |
| `instructions` | `str` | `''` |
| `input_audio_format` | `str` | `'pcm16'` |
| `output_audio_format` | `str` | `'pcm16'` |
| `temperature` | `float` | `0.8` |
| `max_response_output_tokens` | `int \| str` | `'inf'` |
| `turn_detection` | `dict[str, Any] \| None` | `None` |
| `tools` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tool_choice` | `str` | `'auto'` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

### `RealtimeSession`

Visibility: **PUBLIC** · Handle to an active Realtime session.

| Field | Type | Default |
|---|---|---|
| `session_id` | `str` | `''` |
| `model` | `str` | `''` |
| `expires_at` | `int` | `0` |
| `transport` | `Any` | `None` |
| `provider` | `str` | `''` |

### `ResponseObject`

Visibility: **PUBLIC** · OpenAI Responses API response object.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `''` |
| `object` | `str` | `'response'` |
| `created_at` | `int` | `0` |
| `status` | `str` | `''` |
| `output` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `output_text` | `str` | `''` |
| `usage` | `dict[str, Any]` | `field(default_factory=dict)` |
| `model` | `str` | `''` |
| `error` | `dict[str, Any] \| None` | `None` |
| `provider` | `str` | `''` |
| `raw` | `dict[str, Any]` | `field(default_factory=dict)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `create_edit_proposal` | `def create_edit_proposal(tool_call_id: str, file_path: str, diff_text: str, original: str, proposed: str, added: int, removed: int, summary: str='') -> EditProposal` |  | PUBLIC |
| `create_text_delta` | `def create_text_delta(text: str) -> TextDelta` |  | PUBLIC |
| `create_thinking_delta` | `def create_thinking_delta(text: str) -> ThinkingDelta` |  | PUBLIC |
| `create_tool_call_start` | `def create_tool_call_start(name: str, id: str) -> ToolCallStart` |  | PUBLIC |
| `create_tool_call_delta` | `def create_tool_call_delta(id: str, key: str, value: str) -> ToolCallDelta` |  | PUBLIC |
| `create_tool_call_end` | `def create_tool_call_end(id: str) -> ToolCallEnd` |  | PUBLIC |
| `create_tool_progress` | `def create_tool_progress(id: str, tool_name: str, status: str, sub_agent_messages: list[dict[str, Any]] \| None=None, content: str \| None=None) -> ToolProgress` |  | PUBLIC |
| `create_sub_agent_task_divider` | `def create_sub_agent_task_divider(index: int, name: str, status: str='running') -> dict[str, Any]` | Build a ``task_divider`` message for a parallel sub-agent transcript. | PUBLIC |
| `create_tool_result` | `def create_tool_result(id: str, content: str, is_error: bool=False, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> ToolResult` |  | PUBLIC |
| `create_permission_request` | `def create_permission_request(tool_name: str, reason: str, *, escalation: bool=False, justification: str='') -> PermissionRequest` |  | PUBLIC |
| `create_question_request` | `def create_question_request(tool_call_id: str, questions: list[dict[str, Any]]) -> QuestionRequest` |  | PUBLIC |
| `create_finish` | `def create_finish(reason: FinishReason, usage: dict[str, Any] \| None=None, error: str \| None=None, error_code: str='', error_category: str='', compacted: bool=False, context_usage: dict[str, Any] \| None=None, structured_output: Any=None) -> Finish` |  | PUBLIC |
| `create_system_message` | `def create_system_message(content: str, kind: str='info') -> SystemMessage` |  | PUBLIC |
| `create_backend_text` | `def create_backend_text(text: str) -> BackendText` |  | PUBLIC |
| `create_backend_thinking` | `def create_backend_thinking(text: str, signature_delta: str \| None=None) -> BackendThinking` |  | PUBLIC |
| `create_backend_tool_call` | `def create_backend_tool_call(id: str, name: str, arguments: str) -> BackendToolCall` |  | PUBLIC |
| `create_backend_tool_call_delta` | `def create_backend_tool_call_delta(index: int, key: str, value: str) -> BackendToolCallDelta` |  | PUBLIC |
| `create_backend_finish` | `def create_backend_finish(reason: str, usage: dict[str, Any] \| None=None) -> BackendFinish` |  | PUBLIC |
| `create_backend_error` | `def create_backend_error(error: str, code: str='unknown', category: str='unknown', retryable: bool=False, retry_after: float \| None=None, details: dict[str, Any] \| None=None) -> BackendError` |  | PUBLIC |
| `create_retry_notice` | `def create_retry_notice(scope: str='request', attempt: int=1, max_attempts: int=0, delay_ms: int=0, message: str='', status_code: int=0, error_class: str='') -> RetryObservation` |  | PUBLIC |
| `create_artifact` | `def create_artifact(artifact: dict[str, Any]) -> Artifact` |  | PUBLIC |
| `create_assistant_boundary` | `def create_assistant_boundary() -> AssistantBoundary` |  | PUBLIC |
| `create_goal_mode_changed` | `def create_goal_mode_changed(active: bool, reason: str='') -> GoalModeChanged` |  | PUBLIC |
| `create_review_data` | `def create_review_data(review_id: str, content: str, file_path: str, dir_path: str='', mode: str='goal', status: str='review', files: list \| None=None, feedback: str='', call_id: str='') -> ReviewData` |  | PUBLIC |

## Core hardening (2026-12-27)

- `KIND_RETRY` and `RetryObservation` now live canonically in this module (with `to_payload()`), removing the `utils -> events` top-level import; `encre.events.retry` re-exports them. `AgentEvent` references the same class. This breaks the `utils <-> events` cycle without duplicating a second record type.

## Extended backend result types

Added dataclasses used by video, rerank, and decision backends/tools:

- `VideoResult`, `VideoGenerationResponse`
- `RerankResult`, `RerankResponse`
- `DecisionAnswer`, `DecisionResponse`

All six are included in the `BackendMultimodalResult` union.
