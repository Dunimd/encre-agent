# `harness/encre/pluginapi/orchestration.py`

**Purpose** — Orchestration, sub-agent and delegation SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 188 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 161 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [orchestration.py](../../../harness/encre/pluginapi/orchestration.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `AdaptiveThinking` | `encre.utils.types` |
| `AgentEvent` | `encre.utils.types` |
| `AgentRole` | `encre.team` |
| `Artifact` | `encre.utils.types` |
| `AssistantBoundary` | `encre.utils.types` |
| `AudioResult` | `encre.utils.types` |
| `BackendError` | `encre.utils.types` |
| `BackendEvent` | `encre.utils.types` |
| `BackendFinish` | `encre.utils.types` |
| `BackendMultimodalResult` | `encre.utils.types` |
| `BackendText` | `encre.utils.types` |
| `BackendThinking` | `encre.utils.types` |
| `BackendToolCall` | `encre.utils.types` |
| `BackendToolCallDelta` | `encre.utils.types` |
| `BatchListResponse` | `encre.utils.types` |
| `BatchObject` | `encre.utils.types` |
| `BatchRequest` | `encre.utils.types` |
| `BranchEvent` | `encre.utils.types` |
| `BranchMetaData` | `encre.utils.types` |
| `BranchRolledBack` | `encre.utils.types` |
| `BranchSwitched` | `encre.utils.types` |
| `BranchUpdated` | `encre.utils.types` |
| `CacheContext` | `encre.sub_agent.cache` |
| `CompactFailed` | `encre.utils.types` |
| `CompactNotification` | `encre.utils.types` |
| `CompactStarting` | `encre.utils.types` |
| `ContentBlock` | `encre.utils.types` |
| `DagExecutionResult` | `encre.dag.executor` |
| `DagExecutor` | `encre.dag.executor` |
| `DelegationEngine` | `encre.delegation` |
| `DelegationHandle` | `encre.contracts.delegation` |
| `DelegationKind` | `encre.contracts.delegation` |
| `DelegationRequest` | `encre.contracts.delegation` |
| `DelegationResult` | `encre.contracts.delegation` |
| `DelegationStatus` | `encre.contracts.delegation` |
| `DisabledThinking` | `encre.utils.types` |
| `EditProposal` | `encre.utils.types` |
| `EmbeddingResponse` | `encre.utils.types` |
| `EmbeddingResult` | `encre.utils.types` |
| `EnabledThinking` | `encre.utils.types` |
| `EncreNotebookSession` | `encre.notebook.session` |
| `EncreTaskPlanner` | `encre.dag.planner` |
| `EngineInstallProgress` | `encre.utils.types` |
| `EngineInstallRequest` | `encre.utils.types` |
| `ExecutionConflict` | `encre.dag.executor` |
| `ExecutionStatus` | `encre.dag.executor` |
| `FileContent` | `encre.utils.types` |
| `FileListResponse` | `encre.utils.types` |
| `FileObject` | `encre.utils.types` |
| `FineTuneEvent` | `encre.utils.types` |
| `FineTuneHyperparameters` | `encre.utils.types` |
| `FineTuneJob` | `encre.utils.types` |
| `FineTuneJobList` | `encre.utils.types` |
| `Finish` | `encre.utils.types` |
| `FinishReason` | `encre.utils.types` |
| `GoalModeChanged` | `encre.utils.types` |
| `ImageContent` | `encre.utils.types` |
| `ImageGenerationResponse` | `encre.utils.types` |
| `ImageResult` | `encre.utils.types` |
| `LostExecutionOwnership` | `encre.dag.executor` |
| `ModelSwitch` | `encre.utils.types` |
| `ModerationCategory` | `encre.utils.types` |
| `ModerationResponse` | `encre.utils.types` |
| `ModerationResult` | `encre.utils.types` |
| `NodeResult` | `encre.dag.executor` |
| `NodeRunner` | `encre.dag.executor` |
| `PIPE` | `encre.notebook.session` |
| `PermissionAllow` | `encre.utils.types` |
| `PermissionAsk` | `encre.utils.types` |
| `PermissionBehavior` | `encre.utils.types` |
| `PermissionDecision` | `encre.utils.types` |
| `PermissionDeny` | `encre.utils.types` |
| `PermissionMode` | `encre.utils.types` |
| `PermissionRequest` | `encre.utils.types` |
| `PlanUpdate` | `encre.utils.types` |
| `PolicyDecision` | `encre.utils.types` |
| `PromptLoader` | `encre.prompts.loader` |
| `ProviderFileContent` | `encre.utils.types` |
| `QuestionRequest` | `encre.utils.types` |
| `ROLE_ARCHITECT` | `encre.team` |
| `ROLE_CODER` | `encre.team` |
| `ROLE_DEBUGGER` | `encre.team` |
| `ROLE_GENERAL` | `encre.team` |
| `ROLE_RESEARCHER` | `encre.team` |
| `ROLE_REVIEWER` | `encre.team` |
| `ROLE_TESTER` | `encre.team` |
| `RealtimeSession` | `encre.utils.types` |
| `RealtimeSessionConfig` | `encre.utils.types` |
| `Reference` | `encre.utils.types` |
| `ResponseObject` | `encre.utils.types` |
| `RetryObservation` | `encre.utils.types` |
| `ReviewData` | `encre.utils.types` |
| `RoleRegistry` | `encre.team` |
| `SkipNodeError` | `encre.dag.executor` |
| `SystemMessage` | `encre.utils.types` |
| `TaskNode` | `encre.dag.model` |
| `TaskTree` | `encre.dag.model` |
| `TextContent` | `encre.utils.types` |
| `TextDelta` | `encre.utils.types` |
| `ThinkingConfig` | `encre.utils.types` |
| `ThinkingDelta` | `encre.utils.types` |
| `ToolCallDelta` | `encre.utils.types` |
| `ToolCallEnd` | `encre.utils.types` |
| `ToolCallStart` | `encre.utils.types` |
| `ToolProgress` | `encre.utils.types` |
| `ToolResult` | `encre.utils.types` |
| `ToolResultContent` | `encre.utils.types` |
| `ToolUseContent` | `encre.utils.types` |
| `WorkflowCompletedEvent` | `encre.utils.types` |
| `WorkflowStartedEvent` | `encre.utils.types` |
| `WorkflowTaskEvent` | `encre.utils.types` |
| `WorktreeIsolation` | `encre.sub_agent.worktree` |
| `copy_file` | `encre.sub_agent.worktree` |
| `copy_tree` | `encre.sub_agent.worktree` |
| `create_artifact` | `encre.utils.types` |
| `create_assistant_boundary` | `encre.utils.types` |
| `create_backend_error` | `encre.utils.types` |
| `create_backend_finish` | `encre.utils.types` |
| `create_backend_text` | `encre.utils.types` |
| `create_backend_thinking` | `encre.utils.types` |
| `create_backend_tool_call` | `encre.utils.types` |
| `create_backend_tool_call_delta` | `encre.utils.types` |
| `create_edit_proposal` | `encre.utils.types` |
| `create_finish` | `encre.utils.types` |
| `create_goal_mode_changed` | `encre.utils.types` |
| `create_permission_request` | `encre.utils.types` |
| `create_popen` | `encre.notebook.session` |
| `create_question_request` | `encre.utils.types` |
| `create_retry_notice` | `encre.utils.types` |
| `create_review_data` | `encre.utils.types` |
| `create_sub_agent_task_divider` | `encre.utils.types` |
| `create_subprocess_run` | `encre.sub_agent.worktree` |
| `create_system_message` | `encre.utils.types` |
| `create_text_delta` | `encre.utils.types` |
| `create_thinking_delta` | `encre.utils.types` |
| `create_tool_call_delta` | `encre.utils.types` |
| `create_tool_call_end` | `encre.utils.types` |
| `create_tool_call_start` | `encre.utils.types` |
| `create_tool_progress` | `encre.utils.types` |
| `create_tool_result` | `encre.utils.types` |
| `decode_bytes` | `encre.notebook.session` |
| `delegate` | `encre.delegation` |
| `get_execution_kernel` | `encre.dag.executor` |
| `get_logger` | `encre.logging_config` |
| `get_parent_cache_context` | `encre.tools.runtime` |
| `get_sub_agent_depth` | `encre.tools.runtime` |
| `list_sub_agents` | `encre.tools.runtime` |
| `is_team_leader` | `encre.tools.runtime` |
| `run_team_task` | `encre.team` |
| `makedirs` | `encre.sub_agent.worktree` |
| `remove_dir` | `encre.sub_agent.worktree` |
| `remove_tree` | `encre.sub_agent.worktree` |
| `spawn_background_sub_agent` | `encre.tools.runtime` |
| `submit_delegation` | `encre.tools.runtime` |
| `temp_dir` | `encre.sub_agent.worktree` |

