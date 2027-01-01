# `core/encre_agent/server/protocol.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 4725 lines |
| Tag | WIRE CONTRACT |
| `__all__` | — |
| Source | [protocol.py](../../../core/encre_agent/server/protocol.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `serialize_server_message` | function | `def serialize_server_message(msg_type: str, **kwargs: Any) -> str` | Serialise one server frame to plaintext JSON. | PUBLIC |
| `encode_server_encrypted` | function | `def encode_server_encrypted(msg_type: str, **kwargs: Any) -> str` | Serialise and AES-256-GCM-encrypt one server frame. | PUBLIC |
| `ClientSteer` | class | `class ClientSteer` | Inject an instruction into a turn that is already running. | PUBLIC |
| `ClientSlashCommand` | class | `@dataclass class ClientSlashCommand` | Execute one canonical slash command against the active session (dataclass so `from_dict` construction succeeds). | PUBLIC |
| `ClientSpecApprove` | class | `class ClientSpecApprove` | Approve the spec currently on the table. | PUBLIC |
| `ClientSpecReject` | class | `class ClientSpecReject` | Reject the spec on the table and send it back for revision. | PUBLIC |
| `ClientRun` | class | `class ClientRun` | Submit a prompt to the agent; the primary user action. | PUBLIC |
| `ClientQueueList` | class | `class ClientQueueList` | Request one conversation's queued prompts (queue panel refresh). | PUBLIC |
| `ClientQueuePop` | class | `class ClientQueuePop` | Pop the head of one conversation's queue and run it immediately. | PUBLIC |
| `ClientQueueRemove` | class | `class ClientQueueRemove` | Delete one queued prompt by index. | PUBLIC |
| `ClientQueueMove` | class | `class ClientQueueMove` | Reorder one queued prompt (drag-and-drop support). | PUBLIC |
| `ClientQueueSteer` | class | `class ClientQueueSteer` | Turn a queued prompt into a mid-run steer instruction. | PUBLIC |
| `ClientRespondPermission` | class | `class ClientRespondPermission` | Answer a permission request the agent raised while running a tool. | PUBLIC |
| `ClientPluginConfirm` | class | `class ClientPluginConfirm` | User decision on a pending third-party plugin (dynamic authorisation). | PUBLIC |
| `ClientPluginAuthSave` | class | `class ClientPluginAuthSave` | Save credential fields for a plugin, optionally scoped to `method_id`. | PUBLIC |
| `ClientPluginAuthLoginStart` | class | `class ClientPluginAuthLoginStart` | Start an interactive plugin login method (`name`, `method_id`, `options`). | PUBLIC |
| `ClientPluginAuthLoginPoll` | class | `class ClientPluginAuthLoginPoll` | Poll an interactive plugin login session (`name`, `session_id`). | PUBLIC |
| `ClientPluginAuthLoginCancel` | class | `class ClientPluginAuthLoginCancel` | Cancel an interactive plugin login session (`name`, `session_id`). | PUBLIC |
| `ClientPluginSystemGetSettings` | class | `class ClientPluginSystemGetSettings` | Request the global plugin-system settings (auto-activation switch). | PUBLIC |
| `ClientPluginSystemSetAutoActivate` | class | `class ClientPluginSystemSetAutoActivate` | Set the global plugin-system auto-activation switch for all plugins. | PUBLIC |
| `ClientSetMode` | class | `class ClientSetMode` | Set or clear the persistent slash-command mode (goal/spec). | PUBLIC |
| `ClientSetModeRunState` | class | `class ClientSetModeRunState` | Pause or resume the goal/spec mode's drive state machine. | PUBLIC |
| `ClientExportData` | class | `class ClientExportData` | Request a full plaintext zip of the entire data directory. | PUBLIC |
| `ClientImportData` | class | `class ClientImportData` | Import a plaintext backup zip into this machine's data directory. | PUBLIC |
| `ClientDataCenterSurvey` | class | `class ClientDataCenterSurvey` | Request the data-center survey (per-category / per-module statistics). | PUBLIC |
| `ClientDataCenterModule` | class | `class ClientDataCenterModule` | Request one data-center module's records for its inspection table. | PUBLIC |
| `ClientDataCenterSession` | class | `class ClientDataCenterSession` | Request one session's read-only conversation trace. | PUBLIC |
| `ClientSetCdpUrl` | class | `class ClientSetCdpUrl` | Point the session's browser tools at a running DevTools instance. | PUBLIC |
| `ClientSetCommand` | class | `class ClientSetCommand` | Set or clear the persistent slash *command* (a sticky prompt injection). | PUBLIC |
| `ClientRespondQuestion` | class | `class ClientRespondQuestion` | Answer a question an interactive tool asked on its behalf. | PUBLIC |
| `ClientEngineInstallResponse` | class | `class ClientEngineInstallResponse` | User decision for a pending runtime-engine install prompt. | PUBLIC |
| `ClientCancel` | class | `class ClientCancel` | Cancel the turn currently running in a session. | PUBLIC |
| `ClientToolStop` | class | `class ClientToolStop` | Stop a single running tool without cancelling the whole turn. | PUBLIC |
| `ClientResume` | class | `class ClientResume` | Resume a session that was suspended waiting for user input. | PUBLIC |
| `ClientConfigure` | class | `class ClientConfigure` | Push a settings update to the running server. | PUBLIC |
| `ClientWechatScan` | class | `class ClientWechatScan` | Request the QR-code login flow for a scan-login platform adapter. | PUBLIC |
| `ClientPing` | class | `class ClientPing` | Application-level keepalive probe. | PUBLIC |
| `ClientListModels` | class | `class ClientListModels` | Request the configured model list. | PUBLIC |
| `ClientListSessions` | class | `class ClientListSessions` | Request the session list for the current channel view. | PUBLIC |
| `ClientListAllSessions` | class | `class ClientListAllSessions` | List sessions across ALL channels (normal + workspace), unfiltered. | PUBLIC |
| `ClientNewSession` | class | `class ClientNewSession` | Create an empty session without running anything in it. | PUBLIC |
| `ClientGetConfig` | class | `class ClientGetConfig` | Request the effective runtime configuration. | PUBLIC |
| `ClientDeleteSshHost` | class | `class ClientDeleteSshHost` | Remove a literal local `~/.ssh/config` Host alias. | PUBLIC |
| `ClientGetGatewayStatus` | class | `class ClientGetGatewayStatus` | Ask for the current connector/gateway status snapshot. | PUBLIC |
| `ClientGetSessionFilesDir` | class | `class ClientGetSessionFilesDir` | Ask for ONE session's files directory, nothing else. | PUBLIC |
| `ClientGetTeam` | class | `class ClientGetTeam` | Ask for one session's persistent Team record. | PUBLIC |
| `ClientGetAgentTasks` | class | `class ClientGetAgentTasks` | Ask for the cross-session agent task-center snapshot. | PUBLIC |
| `ClientUpdateProviders` | class | `class ClientUpdateProviders` | Replace the model provider list wholesale. | PUBLIC |
| `ClientSetActiveModel` | class | `class ClientSetActiveModel` | Switch which model the next run uses, by flattened index. | PUBLIC |
| `ClientDeleteModel` | class | `class ClientDeleteModel` | Remove a model from the flattened provider table by index. | PUBLIC |
| `ClientFetchModels` | class | `class ClientFetchModels` | Probe a model backend for its advertised model list. | PUBLIC |
| `ClientUninstallSkill` | class | `class ClientUninstallSkill` | Remove a user-installed skill by name. | PUBLIC |
| `ClientUpdateSkill` | class | `class ClientUpdateSkill` | Replace the contents of an installed skill by name. | PUBLIC |
| `ClientGetSkillDetail` | class | `class ClientGetSkillDetail` | Read one skill's own description and ``SKILL.md`` body by name. | PUBLIC |
| `ClientGetSkillFile` | class | `class ClientGetSkillFile` | Read one file that lives inside a skill's own directory. | PUBLIC |
| `ClientGetPluginReadme` | class | `class ClientGetPluginReadme` | Read an installed plugin package's own README (its "About" sheet). | PUBLIC |
| `ClientUpdateSkills` | class | `class ClientUpdateSkills` | Enable or disable skills for the agent. | PUBLIC |
| `ClientInstallSkill` | class | `class ClientInstallSkill` | Install a skill from inline content or from a file path. | PUBLIC |
| `ClientPluginInstall` | class | `class ClientPluginInstall` | Install a plugin package (base64 zip) into the user plugins directory. | PUBLIC |
| `ClientPluginUninstall` | class | `class ClientPluginUninstall` | Uninstall an installed plugin by name (removes its directory). | PUBLIC |
| `ClientPluginEnable` | class | `class ClientPluginEnable` | Enable a disabled installed plugin (re-activates it live). | PUBLIC |
| `ClientPluginDisable` | class | `class ClientPluginDisable` | Disable an installed plugin (persisted in installed.json). | PUBLIC |
| `ClientMarketInstall` | class | `class ClientMarketInstall` | Install a discovered plugin by name through the market. | PUBLIC |
| `ClientPluginInstallConnector` | class | `class ClientPluginInstallConnector` | Install an IM or MCP connector *as a plugin* (unified plugin pipeline). | PUBLIC |
| `ClientPluginInstallAgent` | class | `class ClientPluginInstallAgent` | Install a sub-agent *as a plugin* (unified plugin pipeline). | PUBLIC |
| `ClientPluginConfigGet` | class | `class ClientPluginConfigGet` | Read one plugin-config value (``plugin_config/<plugin>/<key>``). | PUBLIC |
| `ClientPluginConfigSet` | class | `class ClientPluginConfigSet` | Write one plugin-config value (``plugin_config/<plugin>/<key>``). | PUBLIC |
| `ClientUpdateAgent` | class | `class ClientUpdateAgent` | Update the base agent configuration. | PUBLIC |
| `ClientSearch` | class | `class ClientSearch` | Search conversation history across sessions. | PUBLIC |
| `ClientRollbackLog` | class | `class ClientRollbackLog` | Request the list of rollback checkpoints available in a session. | PUBLIC |
| `ClientRollbackCheckout` | class | `class ClientRollbackCheckout` | Move a session back to a recorded checkpoint. | PUBLIC |
| `ClientValidateModel` | class | `class ClientValidateModel` | Probe whether a candidate model configuration is usable. | PUBLIC |
| `ClientEditMessage` | class | `class ClientEditMessage` | Replace the content of an earlier message in a session. | PUBLIC |
| `ClientDeleteMessage` | class | `class ClientDeleteMessage` | Remove one message from a session by index. | PUBLIC |
| `ClientDeleteSession` | class | `class ClientDeleteSession` | Delete a session and its on-disk state. | PUBLIC |
| `ClientClearAllSessions` | class | `class ClientClearAllSessions` | Delete every session in every store (settings → storage danger zone). | PUBLIC |
| `ClientExportSession` | class | `class ClientExportSession` | Render one session to markdown for sharing or archiving. | PUBLIC |
| `ClientExportSessionsBatch` | class | `class ClientExportSessionsBatch` | Render several sessions to a single archive in one round trip. | PUBLIC |
| `ClientRenameSession` | class | `class ClientRenameSession` | Rename a session; the new title is stored in the session metadata. | PUBLIC |
| `ClientArchiveSession` | class | `class ClientArchiveSession` | Archive a session: hide it from the normal sidebar (data untouched). | PUBLIC |
| `ClientUnarchiveSession` | class | `class ClientUnarchiveSession` | Restore an archived session back into the normal session lists. | PUBLIC |
| `ClientListArchivedSessions` | class | `class ClientListArchivedSessions` | Request the list of archived sessions for the archive manager view. | PUBLIC |
| `ClientAgentCreate` | class | `class ClientAgentCreate` | Register a new named agent (persona) in the agent table. | PUBLIC |
| `ClientAgentCreate` | class | `class ClientAgentCreate` | Register a new named agent (persona) in the agent table. | PUBLIC |
| `ClientAgentDelete` | class | `class ClientAgentDelete` | Delete a named agent by its position in the agent table. | PUBLIC |
| `ClientAgentUpdate` | class | `class ClientAgentUpdate` | Replace the definition of a named agent at ``index``. | PUBLIC |
| `ClientAgentList` | class | `class ClientAgentList` | Request the current agent table. | PUBLIC |
| `ClientAgentSetActive` | class | `class ClientAgentSetActive` | Select which agent the next run uses. | PUBLIC |
| `ClientOpenWorkspace` | class | `class ClientOpenWorkspace` | Register a directory as the active workspace for this connection. | PUBLIC |
| `ClientListWorkspaces` | class | `class ClientListWorkspaces` | Request the list of known workspaces. | PUBLIC |
| `ClientRemoveWorkspace` | class | `class ClientRemoveWorkspace` | Forget a workspace from the registry. | PUBLIC |
| `ClientCloseWorkspace` | class | `class ClientCloseWorkspace` | Leave the active workspace without removing it from the registry. | PUBLIC |
| `ClientUploadWorkspaceIcon` | class | `class ClientUploadWorkspaceIcon` | Attach an icon to a workspace entry. | PUBLIC |
| `ClientRenameWorkspace` | class | `class ClientRenameWorkspace` | Set a display name for a registered workspace. | PUBLIC |
| `ClientGetWorkspaceConfig` | class | `class ClientGetWorkspaceConfig` | Request a workspace's configuration overlay. | PUBLIC |
| `ClientSaveWorkspaceConfig` | class | `class ClientSaveWorkspaceConfig` | Replace a workspace's configuration overlay. | PUBLIC |
| `ClientGetGitignore` | class | `class ClientGetGitignore` | Request ``.encre/.gitignore`` for the active workspace. | PUBLIC |
| `ClientSetGitignore` | class | `class ClientSetGitignore` | Replace the content of the workspace's ``.encre/.gitignore``. | PUBLIC |
| `ClientLibraryList` | class | `class ClientLibraryList` | Request the full knowledge-library tree. | PUBLIC |
| `ClientLibraryCreateNode` | class | `class ClientLibraryCreateNode` | Create a node in the knowledge-library tree. | PUBLIC |
| `ClientLibraryAddFile` | class | `class ClientLibraryAddFile` | Import a local file into the library as a markdown/attachment leaf. | PUBLIC |
| `ClientLibraryAddClip` | class | `class ClientLibraryAddClip` | Add a web clip (URL) to the library; the body is crawled async. | PUBLIC |
| `ClientLibraryMoveNode` | class | `class ClientLibraryMoveNode` | Move a library tree node (with its subtree) under a new parent. | PUBLIC |
| `ClientLibraryRenameNode` | class | `class ClientLibraryRenameNode` | Rename a library tree node. | PUBLIC |
| `ClientLibraryDeleteNode` | class | `class ClientLibraryDeleteNode` | Move a library tree node and its subtree into the recycle bin. | PUBLIC |
| `ClientLibraryRestoreNode` | class | `class ClientLibraryRestoreNode` | Restore a recycled library node and its subtree. | PUBLIC |
| `ClientLibraryPurgeNode` | class | `class ClientLibraryPurgeNode` | Permanently delete one recycled library node and its subtree. | PUBLIC |
| `ClientLibraryEmptyTrash` | class | `class ClientLibraryEmptyTrash` | Permanently delete every recycled library node. | PUBLIC |
| `ClientLibrarySetFavorite` | class | `class ClientLibrarySetFavorite` | Mark or unmark a library node as a favorite. | PUBLIC |
| `ClientLibraryGetContent` | class | `class ClientLibraryGetContent` | Request the stored content of a library leaf node. | PUBLIC |
| `ClientLibrarySaveContent` | class | `class ClientLibrarySaveContent` | Persist edited content back to a library leaf node. | PUBLIC |
| `ClientDocumentEdit` | class | `class ClientDocumentEdit` | Ask the server to run one Office plugin tool (document / spreadsheet / presentation) against a file on disk. | PUBLIC |
| `ClientGetMemoryList` | class | `class ClientGetMemoryList` | Request the memory tree for the session. | PUBLIC |
| `ClientGetProfile` | class | `class ClientGetProfile` | Request the identity/profile document that describes the user to the agent. | PUBLIC |
| `ClientGetMemoryDetail` | class | `class ClientGetMemoryDetail` | Read one memory entry by its path in the memory tree. | PUBLIC |
| `ClientGetMemoryGraph` | class | `class ClientGetMemoryGraph` | Request the whole memory graph (nodes + typed edges) for the | PUBLIC |
| `ClientListGlobalRules` | class | `class ClientListGlobalRules` | Request the global rules that apply to every workspace. | PUBLIC |
| `ClientListModeHooks` | class | `class ClientListModeHooks` | Request every mode-scoped hook entry (general / automation). | PUBLIC |
| `ClientSaveModeHook` | class | `class ClientSaveModeHook` | Create or update one mode-scoped hook entry. | PUBLIC |
| `ClientDeleteModeHook` | class | `class ClientDeleteModeHook` | Delete one mode-scoped hook entry by id. | PUBLIC |
| `ClientSaveWorkspaceHook` | class | `class ClientSaveWorkspaceHook` | Create or update one hook inside a single workspace's bucket. | PUBLIC |
| `ClientDeleteWorkspaceHook` | class | `class ClientDeleteWorkspaceHook` | Delete one hook from a single workspace's bucket by id. | PUBLIC |
| `ClientUpdateWorkspaceHooks` | class | `class ClientUpdateWorkspaceHooks` | Add, enable/disable or remove a whole workspace hook bucket. | PUBLIC |
| `ClientTerminalSpawn` | class | `class ClientTerminalSpawn` | Open a new pseudo-terminal for interactive shell use. | PUBLIC |
| `ClientTerminalWrite` | class | `class ClientTerminalWrite` | Write stdin bytes to an open terminal session. | PUBLIC |
| `ClientTerminalResize` | class | `class ClientTerminalResize` | Resize the pty of an open terminal session to match the rendered grid. | PUBLIC |
| `ClientTerminalKill` | class | `class ClientTerminalKill` | Tear down an open terminal session and its child process. | PUBLIC |
| `ClientTerminalListShells` | class | `class ClientTerminalListShells` | List the shells available for :class:`ClientTerminalSpawn` to start. | PUBLIC |
| `ClientBackgroundShellsList` | class | `class ClientBackgroundShellsList` | Query running harness background shells for one session (execution dock). | PUBLIC |
| `ClientRetry` | class | `class ClientRetry` | Re-run a turn from an earlier message instead of appending a new one. | PUBLIC |
| `ClientSwitchBranch` | class | `class ClientSwitchBranch` | Switch a session to a different conversation branch. | PUBLIC |
| `ClientRollbackBranch` | class | `class ClientRollbackBranch` | Cut a branch back to an earlier message. | PUBLIC |
| `ClientGetUsageStats` | class | `class ClientGetUsageStats` | Request aggregate usage counters across sessions and models. | PUBLIC |
| `ClientReplayGetSession` | class | `class ClientReplayGetSession` | Request a session's recorded telemetry for replay / scrubbing. | PUBLIC |
| `ClientAutomationListJobs` | class | `class ClientAutomationListJobs` | Request the scheduled automation jobs. | PUBLIC |
| `ClientAutomationCreateJob` | class | `class ClientAutomationCreateJob` | Register a scheduled automation job. | PUBLIC |
| `ClientAutomationCancelJob` | class | `class ClientAutomationCancelJob` | Stop a scheduled job from firing again. | PUBLIC |
| `ClientAutomationGetHistory` | class | `class ClientAutomationGetHistory` | Request the execution history of the automation jobs. | PUBLIC |
| `ClientAutomationToggleJob` | class | `class ClientAutomationToggleJob` | Enable or disable a job without deleting it. | PUBLIC |
| `ClientAutomationUpdateJob` | class | `class ClientAutomationUpdateJob` | Replace a job's definition. | PUBLIC |
| `ClientAutomationDeleteJob` | class | `class ClientAutomationDeleteJob` | Delete a scheduled job and its history. | PUBLIC |
| `ClientAutomationDeleteExecution` | class | `class ClientAutomationDeleteExecution` | Drop one execution record from a job's history. | PUBLIC |
| `ClientAutomationRenameExecution` | class | `class ClientAutomationRenameExecution` | Rename an execution record so a history entry is easier to recognise. | PUBLIC |
| `parse_client_message` | function | `def parse_client_message(raw: str \| bytes, *, require_encryption: bool=False) -> ClientMessage \| None` | Decode one inbound frame into its ``Client*`` dataclass. | PUBLIC |
| `encode_server_message` | function | `def encode_server_message(msg_type: ServerMessageType, **kwargs: Any) -> str` | Serialise one server frame, always encrypted. | PUBLIC |
| `encode_text_delta` | function | `def encode_text_delta(text: str) -> str` | Emit one chunk of the assistant's streamed reply text. | PUBLIC |
| `encode_thinking_delta` | function | `def encode_thinking_delta(text: str) -> str` | Emit one chunk of the model's reasoning trace. | PUBLIC |
| `encode_tool_call_start` | function | `def encode_tool_call_start(name: str, call_id: str) -> str` | Announce that a tool call is beginning. | PUBLIC |
| `encode_tool_call_delta` | function | `def encode_tool_call_delta(call_id: str, key: str, value: str) -> str` | Stream one argument of a tool call as it is assembled. | PUBLIC |
| `encode_tool_call_end` | function | `def encode_tool_call_end(call_id: str) -> str` | Mark the end of a streamed tool call. | PUBLIC |
| `encode_tool_progress` | function | `def encode_tool_progress(call_id: str, tool_name: str, status: str) -> str` | Report intermediate progress for a long-running tool call. | PUBLIC |
| `encode_tool_result` | function | `def encode_tool_result(call_id: str, content: str, is_error: bool=False, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> str` | Deliver the final output of a tool call. | PUBLIC |
| `encode_permission_request` | function | `def encode_permission_request(tool_name: str, reason: str) -> str` | Ask the user to authorise a tool call before it runs. | PUBLIC |
| `encode_finish` | function | `def encode_finish(reason: str, usage: dict[str, Any] \| None=None, error: str \| None=None) -> str` | Signal that a turn has completed. | PUBLIC |
| `encode_pong` | function | `def encode_pong() -> str` | Reply to a :class:`ClientPing`. | PUBLIC |
| `encode_library_tree` | function | `def encode_library_tree(nodes: list[dict[str, Any]]) -> str` | Push the full knowledge-library tree to the client. | PUBLIC |
| `encode_library_content` | function | `def encode_library_content(id: str, content: str) -> str` | Answer a library content read with the leaf node's stored body. | PUBLIC |
| `encode_library_error` | function | `def encode_library_error(message: str) -> str` | Report a knowledge-library operation failure. | PUBLIC |
| `encode_error` | function | `def encode_error(message: str, code: str='internal') -> str` | Report a handler-level error to the client. | PUBLIC |
| `encode_session_ready` | function | `def encode_session_ready(session_id: str, messages: list[dict[str, Any]] \| None=None, request_id: str='') -> str` | Announce that a session is available and deliver its current transcript. | PUBLIC |
| `encode_configured` | function | `def encode_configured(config: dict[str, Any]) -> str` | Report the resulting configuration after a :class:`ClientConfigure`. | PUBLIC |
| `encode_firmiana_message` | function | `def encode_firmiana_message(*, session_id: str, text: str, kind: str, evidence: dict[str, Any] \| None=None, ts: float \| None=None) -> str` | Push one proactive Firmiana message (server-initiated; `kind` ∈ `uncertainty_check`/`memory_followup`/`watch_update`/`task_result`/`conversation`/`system`; `evidence`/`ts` omitted when `None`). | PUBLIC |
| `encode_telemetry` | function | `def encode_telemetry(data: dict[str, Any]) -> str` | Forward a structured telemetry event for the replay view. | PUBLIC |
| `encode_plan_update` | function | `def encode_plan_update(plan_items: list[dict[str, Any]]) -> str` | Push a refresh of the agent's current work plan. | PUBLIC |
| `encode_agent_state` | function | `def encode_agent_state(state: dict[str, Any]) -> str` | Push the agent's state snapshot after a state-changing event. | PUBLIC |
| `encode_spec_update` | function | `def encode_spec_update(spec: dict[str, Any] \| None, status: str='', feedback: str='') -> str` | Encode a spec update event for the frontend. | PUBLIC |
| `encode_review` | function | `def encode_review(review: dict[str, Any] \| None, status: str='review', feedback: str='') -> str` | Encode a spec review event for the frontend. | PUBLIC |
| `encode_models_list` | function | `def encode_models_list(models: list[str]) -> str` | Reply to a :class:`ClientListModels` request with the known models. | PUBLIC |
| `encode_sessions_list` | function | `def encode_sessions_list(sessions: list[dict[str, Any]]) -> str` | Reply with the visible session list. | PUBLIC |
| `encode_archived_sessions_list` | function | `def encode_archived_sessions_list(sessions: list[dict[str, Any]]) -> str` | Reply with the archived session list for the archive manager view. | PUBLIC |
| `encode_config_data` | function | `def encode_config_data(config: dict[str, Any]) -> str` | Reply to a :class:`ClientGetConfig` request with the effective config. | PUBLIC |
| `encode_models_updated` | function | `def encode_models_updated(models: list[dict[str, Any]], active_model_index: int) -> str` | Broadcast the refreshed model table and the active selection. | PUBLIC |
| `encode_models_fetched` | function | `def encode_models_fetched(models: list[str]) -> str` | Report the models discovered by a backend probe. | PUBLIC |
| `encode_skills_updated` | function | `def encode_skills_updated(enabled_skills: list[str], available_skills: list[dict[str, Any]]) -> str` | Broadcast the resulting skill state after an enable/disable change. | PUBLIC |
| `encode_skills_list` | function | `def encode_skills_list(skills: list[dict[str, Any]]) -> str` | Reply with the installed skill catalogue. | PUBLIC |
| `encode_skill_installed` | function | `def encode_skill_installed(name: str, available_skills: list[dict[str, Any]]) -> str` | Report a successful skill install and the resulting catalogue. | PUBLIC |
| `encode_skill_install_error` | function | `def encode_skill_install_error(name: str, message: str) -> str` | Report a failed skill install. | PUBLIC |
| `encode_skill_uninstalled` | function | `def encode_skill_uninstalled(name: str, available_skills: list[dict[str, Any]]) -> str` | Report a successful skill uninstall and the resulting catalogue. | PUBLIC |
| `encode_agent_updated` | function | `def encode_agent_updated(config: dict[str, Any]) -> str` | Broadcast the refreshed base agent configuration. | PUBLIC |
| `encode_search_results` | function | `def encode_search_results(results: list[dict[str, Any]]) -> str` | Reply to a :class:`ClientSearch` request. | PUBLIC |
| `encode_rollback_log` | function | `def encode_rollback_log(session_id: str, commits: list[dict[str, Any]]) -> str` | Reply with the rollback checkpoints available in a session. | PUBLIC |
| `encode_rollback_checkout` | function | `def encode_rollback_checkout(session_id: str, commit_hash: str, messages: list[dict[str, Any]], turn_count: int, plan_items: list[dict[str, Any]] \| None=None, artifacts: list[dict[str, Any]] \| None=None, references: list[dict[str, Any]] \| None=None) -> str` | Deliver the session state as it stood at a rollback checkpoint. | PUBLIC |
| `encode_messages_updated` | function | `def encode_messages_updated(messages: list[dict[str, Any]], session_id: str, commit_hash: str='') -> str` | Broadcast a refreshed transcript after an edit or delete. | PUBLIC |
| `encode_session_deleted` | function | `def encode_session_deleted(session_id: str) -> str` | Broadcast that a session was deleted, so other renderers drop it. | PUBLIC |
| `encode_session_exported` | function | `def encode_session_exported(session_id: str, markdown: str, filename: str) -> str` | Deliver a single session's markdown export inline. | PUBLIC |
| `encode_sessions_exported_zip` | function | `def encode_sessions_exported_zip(zip_base64: str, filename: str) -> str` | Deliver a multi-session export as a base64-encoded archive. | PUBLIC |
| `encode_data_exported_zip` | function | `def encode_data_exported_zip(zip_path: str, filename: str, request_id: str='') -> str` | Report that a full data-directory export is ready on disk. | PUBLIC |
| `encode_data_export_progress` | function | `def encode_data_export_progress(done: int, total: int, percent: int, file: str='') -> str` | Report progress of a data-directory export. | PUBLIC |
| `encode_data_import_progress` | function | `def encode_data_import_progress(done: int, total: int, percent: int, file: str='') -> str` | Report progress of a data-directory import. | PUBLIC |
| `encode_data_import_done` | function | `def encode_data_import_done(files: int, restored: int, skipped: int, overwritten: int=0, kept: int=0) -> str` | Report the outcome of a data-directory import. | PUBLIC |
| `encode_session_renamed` | function | `def encode_session_renamed(session_id: str, new_name: str) -> str` | Broadcast a session rename to every connection watching it. | PUBLIC |
| `encode_agents_list` | function | `def encode_agents_list(agents: list[dict[str, Any]], active_index: int) -> str` | Reply with the agent table and which agent is currently selected. | PUBLIC |
| `encode_agents_updated` | function | `def encode_agents_updated(agents: list[dict[str, Any]], active_index: int) -> str` | Broadcast an agent table change so all renderers reindex together. | PUBLIC |
| `encode_artifacts_update` | function | `def encode_artifacts_update(artifacts: list[dict[str, Any]]) -> str` | Push the current artifact list for the session. | PUBLIC |
| `encode_assistant_boundary` | function | `def encode_assistant_boundary() -> str` | Mark where one assistant message ends and the next begins. | PUBLIC |
| `ClientFirmianaStatus` | class | `class ClientFirmianaStatus` | Request the Firmiana self-evolution status snapshot. | PUBLIC |
| `ClientFirmianaVeto` | class | `class ClientFirmianaVeto` | Apply the user's veto over one self-evolution decision. | PUBLIC |
| `ClientFirmianaAuthorize` | class | `class ClientFirmianaAuthorize` | Grant or revoke one Firmiana capability scope. | PUBLIC |
| `ClientFirmianaWake` | class | `class ClientFirmianaWake` | Wake Firmiana: organize memory and queue a reflection pass. | PUBLIC |
| `ClientFirmianaProfile` | class | `class ClientFirmianaProfile` | Update Firmiana's conversation style and proactivity (display name is fixed). | PUBLIC |
| `ClientFirmianaTask` | class | `class ClientFirmianaTask` | List or pause/resume/cancel Firmiana-origin scheduled tasks. | PUBLIC |
| `ClientFirmianaWatch` | class | `class ClientFirmianaWatch` | List templates/watchers or add/remove/check Firmiana content subscriptions from the desktop panel (`op` default `list`; optional `watcher_id`, `template_id`, `kind`, `target`, `category`, `name`, `params`, `interval`, `notify_policy`, `limit`). | PUBLIC |
| `ClientFirmianaGoal` | class | `class ClientFirmianaGoal` | Mutate Firmiana's long-running goals from the desktop panel. | PUBLIC |
| `ClientMessageFeedback` | class | `class ClientMessageFeedback` | Record a thumbs-up/down rating for one assistant turn. | PUBLIC |
| `encode_firmiana_status` | function | `def encode_firmiana_status(status: dict[str, Any], error: str='') -> str` | Answer an ``firmiana_status`` request with the self-evolution snapshot. | PUBLIC |
| `encode_firmiana_veto` | function | `def encode_firmiana_veto(result: dict[str, Any], error: str='') -> str` | Answer an ``firmiana_veto`` request with the veto outcome. | PUBLIC |
| `encode_firmiana_authorize` | function | `def encode_firmiana_authorize(result: dict[str, Any], error: str='') -> str` | Answer a ``firmiana_authorize`` request with the updated grant ledger. | PUBLIC |
| `encode_firmiana_wake` | function | `def encode_firmiana_wake(result: dict[str, Any], error: str='') -> str` | Answer a ``firmiana_wake`` request with the maintenance report. | PUBLIC |
| `encode_firmiana_profile` | function | `def encode_firmiana_profile(result: dict[str, Any], error: str='') -> str` | Answer a ``firmiana_profile`` update with the stored behavior profile. | PUBLIC |
| `encode_firmiana_goal` | function | `def encode_firmiana_goal(result: dict[str, Any], error: str='') -> str` | Answer a ``firmiana_goal`` request with the goal ledger outcome. | PUBLIC |
| `encode_firmiana_watch` | function | `def encode_firmiana_watch(result: dict[str, Any], error: str='') -> str` | Answer a ``firmiana_watch`` list/templates/manage request with the watch outcome and refreshed watchers/updates. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_parse_client_encrypted`, `_make_message`

## Module constants

| Name | Value |
|---|---|
| `PROTOCOL_VERSION` | `1` |

## Classes

### `ClientSteer`

Visibility: **PUBLIC** · Inject an instruction into a turn that is already running.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'steer'` |
| `session_id` | `str \| None` | `None` |
| `prompt` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSteer` | Build a :class:`ClientSteer` from decoded wire JSON. | PUBLIC |

### `ClientSpecApprove`

Visibility: **PUBLIC** · Approve the spec currently on the table.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'spec_approve'` |
| `session_id` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSpecApprove` | Build a :class:`ClientSpecApprove` from decoded wire JSON. | PUBLIC |

### `ClientSpecReject`

Visibility: **PUBLIC** · Reject the spec on the table and send it back for revision.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'spec_reject'` |
| `session_id` | `str \| None` | `None` |
| `feedback` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSpecReject` | Build a :class:`ClientSpecReject` from decoded wire JSON. | PUBLIC |

### `ClientRun`

Visibility: **PUBLIC** · Submit a prompt to the agent; the primary user action.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'run'` |
| `prompt` | `str` | `''` |
| `system_prompt` | `str \| None` | `None` |
| `session_id` | `str \| None` | `None` |
| `specialty` | `str` | `'general'` |
| `attachments` | `list[dict[str, Any]] \| None` | `None` |
| `mode` | `str \| None` | `None` |
| `mode_prompt` | `str \| None` | `None` |
| `synthetic` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRun` | Build a :class:`ClientRun` from decoded wire JSON. | PUBLIC |

### `ClientQueueList`

Visibility: **PUBLIC** · Request one conversation's queued prompts (queue panel refresh).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'queue_list'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientQueueList` | Build a :class:`ClientQueueList` from decoded wire JSON. | PUBLIC |

### `ClientQueuePop`

Visibility: **PUBLIC** · Pop the head of one conversation's queue and run it immediately.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'queue_pop'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientQueuePop` | Build a :class:`ClientQueuePop` from decoded wire JSON. | PUBLIC |

### `ClientQueueRemove`

Visibility: **PUBLIC** · Delete one queued prompt by index.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'queue_remove'` |
| `session_id` | `str` | `''` |
| `index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientQueueRemove` | Build a :class:`ClientQueueRemove` from decoded wire JSON. | PUBLIC |

### `ClientQueueMove`

Visibility: **PUBLIC** · Reorder one queued prompt (drag-and-drop support).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'queue_move'` |
| `session_id` | `str` | `''` |
| `from_index` | `int` | `0` |
| `to_index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientQueueMove` | Build a :class:`ClientQueueMove` from decoded wire JSON. | PUBLIC |

### `ClientQueueSteer`

Visibility: **PUBLIC** · Turn a queued prompt into a mid-run steer instruction.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'queue_steer'` |
| `session_id` | `str` | `''` |
| `index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientQueueSteer` | Build a :class:`ClientQueueSteer` from decoded wire JSON. | PUBLIC |

### `ClientRespondPermission`

Visibility: **PUBLIC** · Answer a permission request the agent raised while running a tool.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'respond_permission'` |
| `tool_name` | `str` | `''` |
| `decision` | `bool` | `False` |
| `remember` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRespondPermission` | Build a :class:`ClientRespondPermission` from decoded wire JSON. | PUBLIC |

### `ClientPluginConfirm`

Visibility: **PUBLIC** · User decision on a pending third-party plugin (dynamic authorisation).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_confirm'` |
| `name` | `str` | `''` |
| `approved` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginConfirm` | Build a :class:`ClientPluginConfirm` from decoded wire JSON. | PUBLIC |

### `ClientSetMode`

Visibility: **PUBLIC** · Set or clear the persistent slash-command mode (goal/spec).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'set_mode'` |
| `session_id` | `str \| None` | `None` |
| `mode` | `str` | `''` |
| `prompt` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetMode` | Build a :class:`ClientSetMode` from decoded wire JSON. | PUBLIC |

### `ClientSetModeRunState`

Visibility: **PUBLIC** · Pause or resume the goal/spec mode's drive state machine.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'mode_run_state'` |
| `session_id` | `str \| None` | `None` |
| `paused` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetModeRunState` | Build a :class:`ClientSetModeRunState` from decoded wire JSON. | PUBLIC |

### `ClientExportData`

Visibility: **PUBLIC** · Request a full plaintext zip of the entire data directory.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'export_data'` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientExportData` | Build a :class:`ClientExportData` from decoded wire JSON. | PUBLIC |

### `ClientImportData`

Visibility: **PUBLIC** · Import a plaintext backup zip into this machine's data directory.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'import_data'` |
| `zip_path` | `str` | `''` |
| `mode` | `str` | `'overwrite'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientImportData` | Build a :class:`ClientImportData` from decoded wire JSON. | PUBLIC |

### `ClientDataCenterSurvey`

Visibility: **PUBLIC** · Request the data-center survey (per-category / per-module statistics).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'datacenter_survey'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDataCenterSurvey` | Build a :class:`ClientDataCenterSurvey` from decoded wire JSON. | PUBLIC |

### `ClientDataCenterModule`

Visibility: **PUBLIC** · Request one data-center module's records for its inspection table.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'datacenter_module'` |
| `module_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDataCenterModule` | Build a :class:`ClientDataCenterModule` from decoded wire JSON. | PUBLIC |

### `ClientDataCenterSession`

Visibility: **PUBLIC** · Request one session's read-only conversation trace.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'datacenter_session'` |
| `session_id` | `str` | `''` |
| `turn` | `int \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDataCenterSession` | Build a :class:`ClientDataCenterSession` from decoded wire JSON. | PUBLIC |

### `ClientSetCdpUrl`

Visibility: **PUBLIC** · Point the session's browser tools at a running DevTools instance.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'browser_cdp_url'` |
| `url` | `str` | `''` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetCdpUrl` | Build a :class:`ClientSetCdpUrl` from decoded wire JSON. | PUBLIC |

### `ClientSetCommand`

Visibility: **PUBLIC** · Set or clear the persistent slash *command* (a sticky prompt injection).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'set_command'` |
| `session_id` | `str \| None` | `None` |
| `name` | `str` | `''` |
| `prompt` | `str` | `''` |
| `icon` | `str` | `''` |
| `title` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetCommand` | Build a :class:`ClientSetCommand` from decoded wire JSON. | PUBLIC |

### `ClientRespondQuestion`

Visibility: **PUBLIC** · Answer a question an interactive tool asked on its behalf.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'respond_question'` |
| `tool_call_id` | `str` | `''` |
| `answers` | `str \| list[str]` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRespondQuestion` | Build a :class:`ClientRespondQuestion` from decoded wire JSON. | PUBLIC |

### `ClientEngineInstallResponse`

Visibility: **PUBLIC** · User decision for a pending runtime-engine install prompt.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'engine_install_response'` |
| `request_id` | `str` | `''` |
| `choice` | `str` | `'cancelled'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientEngineInstallResponse` | Build a :class:`ClientEngineInstallResponse` from decoded wire JSON. | PUBLIC |

### `ClientCancel`

Visibility: **PUBLIC** · Cancel the turn currently running in a session.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'cancel'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientCancel` | Build a :class:`ClientCancel` from decoded wire JSON. | PUBLIC |

### `ClientToolStop`

Visibility: **PUBLIC** · Stop a single running tool without cancelling the whole turn.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'tool_stop'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientToolStop` | Build a :class:`ClientToolStop` from decoded wire JSON. | PUBLIC |

### `ClientResume`

Visibility: **PUBLIC** · Resume a session that was suspended waiting for user input.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'resume'` |
| `session_id` | `str` | `''` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientResume` | Build a :class:`ClientResume` from decoded wire JSON. | PUBLIC |

### `ClientConfigure`

Visibility: **PUBLIC** · Push a settings update to the running server.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'configure'` |
| `config` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientConfigure` | Build a :class:`ClientConfigure` from decoded wire JSON. | PUBLIC |

### `ClientWechatScan`

Visibility: **PUBLIC** · Request the QR-code login flow for a scan-login platform adapter.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'wechat_scan'` |
| `adapter_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientWechatScan` | Build a :class:`ClientWechatScan` from decoded wire JSON. | PUBLIC |

### `ClientPing`

Visibility: **PUBLIC** · Application-level keepalive probe.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'ping'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientPing` | Build a :class:`ClientPing` from decoded wire JSON. | PUBLIC |

### `ClientListModels`

Visibility: **PUBLIC** · Request the configured model list.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_models'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListModels` | Build a :class:`ClientListModels` from decoded wire JSON. | PUBLIC |

### `ClientListSessions`

Visibility: **PUBLIC** · Request the session list for the current channel view.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_sessions'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListSessions` | Build a :class:`ClientListSessions` from decoded wire JSON. | PUBLIC |

### `ClientListAllSessions`

Visibility: **PUBLIC** · List sessions across ALL channels (normal + workspace), unfiltered.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_all_sessions'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListAllSessions` | Build a :class:`ClientListAllSessions` from decoded wire JSON. | PUBLIC |

### `ClientNewSession`

Visibility: **PUBLIC** · Create an empty session without running anything in it.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'new_session'` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientNewSession` | Build a :class:`ClientNewSession` from decoded wire JSON. | PUBLIC |

### `ClientGetConfig`

Visibility: **PUBLIC** · Request the effective runtime configuration.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_config'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetConfig` | Build a :class:`ClientGetConfig` from decoded wire JSON. | PUBLIC |

### `ClientDeleteSshHost`

Visibility: **PUBLIC** · Remove a literal local `~/.ssh/config` Host alias.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_ssh_host'` |
| `alias` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteSshHost` | Build a :class:`ClientDeleteSshHost` from decoded wire JSON. | PUBLIC |

### `ClientGetGatewayStatus`

Visibility: **PUBLIC** · Ask for the current connector/gateway status snapshot.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_gateway_status'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetGatewayStatus` | Build a :class:`ClientGetGatewayStatus` from decoded wire JSON. | PUBLIC |

### `ClientGetSessionFilesDir`

Visibility: **PUBLIC** · Ask for ONE session's files directory, nothing else.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_session_files_dir'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetSessionFilesDir` | Build a :class:`ClientGetSessionFilesDir` from decoded wire JSON. | PUBLIC |

### `ClientGetTeam`

Visibility: **PUBLIC** · Ask for one session's persistent Team record.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_team'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetTeam` | Build a :class:`ClientGetTeam` from decoded wire JSON. | PUBLIC |

### `ClientUpdateProviders`

Visibility: **PUBLIC** · Replace the model provider list wholesale.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'update_providers'` |
| `providers` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `active_model_index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUpdateProviders` | Build a :class:`ClientUpdateProviders` from decoded wire JSON. | PUBLIC |

### `ClientSetActiveModel`

Visibility: **PUBLIC** · Switch which model the next run uses, by flattened index.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'set_active_model'` |
| `model_index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetActiveModel` | Build a :class:`ClientSetActiveModel` from decoded wire JSON. | PUBLIC |

### `ClientDeleteModel`

Visibility: **PUBLIC** · Remove a model from the flattened provider table by index.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_model'` |
| `model_index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteModel` | Build a :class:`ClientDeleteModel` from decoded wire JSON. | PUBLIC |

### `ClientFetchModels`

Visibility: **PUBLIC** · Probe a model backend for its advertised model list.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'fetch_models'` |
| `backend_type` | `str` | `''` |
| `api_key` | `str` | `''` |
| `base_url` | `str` | `''` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientFetchModels` | Build a :class:`ClientFetchModels` from decoded wire JSON. | PUBLIC |

### `ClientUninstallSkill`

Visibility: **PUBLIC** · Remove a user-installed skill by name.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'uninstall_skill'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUninstallSkill` | Build a :class:`ClientUninstallSkill` from decoded wire JSON. | PUBLIC |

### `ClientUpdateSkill`

Visibility: **PUBLIC** · Replace the contents of an installed skill by name.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'update_skill'` |
| `name` | `str` | `''` |
| `content` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUpdateSkill` | Build a :class:`ClientUpdateSkill` from decoded wire JSON. | PUBLIC |

### `ClientGetSkillDetail`

Visibility: **PUBLIC** · Read one skill's own description and ``SKILL.md`` body by name.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_skill_detail'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetSkillDetail` | Build a :class:`ClientGetSkillDetail` from decoded wire JSON. | PUBLIC |

### `ClientGetSkillFile`

Visibility: **PUBLIC** · Read one file that lives inside a skill's own directory.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_skill_file'` |
| `name` | `str` | `''` |
| `path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetSkillFile` | Build a :class:`ClientGetSkillFile` from decoded wire JSON. | PUBLIC |

### `ClientGetPluginReadme`

Visibility: **PUBLIC** · Read an installed plugin package's own README (its "About" sheet).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_plugin_readme'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetPluginReadme` | Build a :class:`ClientGetPluginReadme` from decoded wire JSON. | PUBLIC |

### `ClientUpdateSkills`

Visibility: **PUBLIC** · Enable or disable skills for the agent.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'update_skills'` |
| `enabled_skills` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUpdateSkills` | Build a :class:`ClientUpdateSkills` from decoded wire JSON. | PUBLIC |

### `ClientInstallSkill`

Visibility: **PUBLIC** · Install a skill from inline content or from a file path.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'install_skill'` |
| `name` | `str` | `''` |
| `content` | `str` | `''` |
| `file_path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientInstallSkill` | Build a :class:`ClientInstallSkill` from decoded wire JSON. | PUBLIC |

### `ClientPluginInstall`

Visibility: **PUBLIC** · Install a plugin package (base64 zip) into the user plugins directory.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_install'` |
| `data_b64` | `str` | `''` |
| `filename` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginInstall` | Build a :class:`ClientPluginInstall` from decoded wire JSON. | PUBLIC |

### `ClientPluginUninstall`

Visibility: **PUBLIC** · Uninstall an installed plugin by name (removes its directory).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_uninstall'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginUninstall` | Build a :class:`ClientPluginUninstall` from decoded wire JSON. | PUBLIC |

### `ClientPluginEnable`

Visibility: **PUBLIC** · Enable an installed plugin (persisted in installed.json; activates it live).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_enable'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginEnable` | Build a :class:`ClientPluginEnable` from decoded wire JSON. | PUBLIC |

### `ClientPluginDisable`

Visibility: **PUBLIC** · Disable an installed plugin and deactivate it immediately (persisted in installed.json).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_disable'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginDisable` | Build a :class:`ClientPluginDisable` from decoded wire JSON. | PUBLIC |

### `ClientPluginSystemGetSettings`

Visibility: **PUBLIC** · Request the global plugin-system settings (auto-activation switch), persisted in `plugins/state/system.json`. Replies `plugin_system_settings` / `plugin_system_settings_error`.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_system_get_settings'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginSystemGetSettings` | Build a :class:`ClientPluginSystemGetSettings` from decoded wire JSON. | PUBLIC |

### `ClientPluginSystemSetAutoActivate`

Visibility: **PUBLIC** · Set the global plugin-system auto-activation switch (one switch for all plugins; built-ins always stay active). Replies `plugin_system_settings` / `plugin_system_settings_error`.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_system_set_auto_activate'` |
| `auto_activate` | `bool` | `True` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginSystemSetAutoActivate` | Build a :class:`ClientPluginSystemSetAutoActivate` from decoded wire JSON. | PUBLIC |

### `ClientMarketInstall`

Visibility: **PUBLIC** · Install a discovered plugin by name through the market.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'market_install'` |
| `name` | `str` | `''` |
| `version` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientMarketInstall` | Build a :class:`ClientMarketInstall` from decoded wire JSON. | PUBLIC |

### `ClientPluginInstallConnector`

Visibility: **PUBLIC** · Install a connector *as a plugin* (unified plugin pipeline); `connector_kind` selects `im` or `mcp` and `config` carries the subtype-specific payload.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_install_connector'` |
| `connector_kind` | `str` | `''` |
| `name` | `str` | `''` |
| `config` | `dict[str, Any]` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginInstallConnector` | Build a :class:`ClientPluginInstallConnector` from decoded wire JSON. | PUBLIC |

### `ClientPluginInstallAgent`

Visibility: **PUBLIC** · Install a sub-agent *as a plugin* (unified plugin pipeline).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_install_agent'` |
| `agent` | `dict[str, Any]` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__post_init__` | `def __post_init__() -> None` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginInstallAgent` | Build a :class:`ClientPluginInstallAgent` from decoded wire JSON. | PUBLIC |

### `ClientPluginConfigGet`

Visibility: **PUBLIC** · Read one plugin-config value (``plugin_config/<plugin>/<key>``).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_config_get'` |
| `key` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginConfigGet` |  | PUBLIC |

### `ClientPluginConfigSet`

Visibility: **PUBLIC** · Write one plugin-config value (``plugin_config/<plugin>/<key>``).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'plugin_config_set'` |
| `key` | `str` | `''` |
| `value` | `Any` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientPluginConfigSet` |  | PUBLIC |

### `ClientUpdateAgent`

Visibility: **PUBLIC** · Update the base agent configuration.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'update_agent'` |
| `system_prompt` | `str \| None` | `None` (absent = unchanged; `""` clears) |
| `specialty` | `str \| None` | `None` (absent = unchanged) |
| `permission_mode` | `str \| None` | `None` (absent = unchanged) |
| `max_turns` | `int \| None` | `None` (absent = unchanged; `0` = unlimited) |
| `sandbox_posture` | `str \| None` | `None` (absent = unchanged; parsed strictly against `SandboxPosture`) |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUpdateAgent` | Build a :class:`ClientUpdateAgent` from decoded wire JSON. | PUBLIC |

### `ClientSearch`

Visibility: **PUBLIC** · Search conversation history across sessions.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'search'` |
| `query` | `str` | `''` |
| `seq` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSearch` | Build a :class:`ClientSearch` from decoded wire JSON. | PUBLIC |

### `ClientRollbackLog`

Visibility: **PUBLIC** · Request the list of rollback checkpoints available in a session.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'rollback_log'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRollbackLog` | Build a :class:`ClientRollbackLog` from decoded wire JSON. | PUBLIC |

### `ClientRollbackCheckout`

Visibility: **PUBLIC** · Move a session back to a recorded checkpoint.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'rollback_checkout'` |
| `session_id` | `str` | `''` |
| `commit_hash` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRollbackCheckout` | Build a :class:`ClientRollbackCheckout` from decoded wire JSON. | PUBLIC |

### `ClientValidateModel`

Visibility: **PUBLIC** · Probe whether a candidate model configuration is usable.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'validate_model'` |
| `backend_type` | `str` | `''` |
| `api_key` | `str` | `''` |
| `base_url` | `str` | `''` |
| `model_id` | `str` | `''` |
| `max_tokens` | `int` | `4096` |
| `name` | `str` | `''` |
| `model_index` | `int` | `-1` |
| `multimodal` | `bool` | `False` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |
| `probe_connectivity` | `bool` | `True` |
| `probe_context_window` | `bool` | `True` |
| `probe_reasoning` | `bool` | `False` |
| `thinking_config` | `dict[str, Any] \| None` | `field(default_factory=lambda: {'type': 'enabled', 'enabled': True})` |
| `request_id` | `str` | `''` |
| `temperature` | `float \| None` | `None` |
| `top_p` | `float \| None` | `None` |
| `top_k` | `int \| None` | `None` |
| `protocol` | `str` | `''` |
| `capabilities` | `list[str] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientValidateModel` | Build a :class:`ClientValidateModel` from decoded wire JSON. | PUBLIC |

### `ClientEditMessage`

Visibility: **PUBLIC** · Replace the content of an earlier message in a session.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'edit_message'` |
| `message_index` | `int` | `0` |
| `new_content` | `str` | `''` |
| `session_id` | `str` | `''` |
| `message_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientEditMessage` | Build a :class:`ClientEditMessage` from decoded wire JSON. | PUBLIC |

### `ClientDeleteMessage`

Visibility: **PUBLIC** · Remove one message from a session by index.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_message'` |
| `message_index` | `int` | `0` |
| `session_id` | `str` | `''` |
| `message_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteMessage` | Build a :class:`ClientDeleteMessage` from decoded wire JSON. | PUBLIC |

### `ClientDeleteSession`

Visibility: **PUBLIC** · Delete a session and its on-disk state.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_session'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteSession` | Build a :class:`ClientDeleteSession` from decoded wire JSON. | PUBLIC |

### `ClientClearAllSessions`

Visibility: **PUBLIC** · Delete every session in every store (settings → storage danger zone).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'clear_all_sessions'` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientClearAllSessions` | Build a :class:`ClientClearAllSessions` from decoded wire JSON. | PUBLIC |

### `ClientExportSession`

Visibility: **PUBLIC** · Render one session to markdown for sharing or archiving.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'export_session'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientExportSession` | Build a :class:`ClientExportSession` from decoded wire JSON. | PUBLIC |

### `ClientExportSessionsBatch`

Visibility: **PUBLIC** · Render several sessions to a single archive in one round trip.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'export_sessions_batch'` |
| `session_ids` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientExportSessionsBatch` | Build a :class:`ClientExportSessionsBatch` from decoded wire JSON. | PUBLIC |

### `ClientRenameSession`

Visibility: **PUBLIC** · Rename a session; the new title is stored in the session metadata.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'rename_session'` |
| `session_id` | `str` | `''` |
| `new_name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRenameSession` | Build a :class:`ClientRenameSession` from decoded wire JSON. | PUBLIC |

### `ClientArchiveSession`

Visibility: **PUBLIC** · Archive a session: hide it from the normal sidebar (data untouched).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'archive_session'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientArchiveSession` | Build a :class:`ClientArchiveSession` from decoded wire JSON. | PUBLIC |

### `ClientUnarchiveSession`

Visibility: **PUBLIC** · Restore an archived session back into the normal session lists.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'unarchive_session'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUnarchiveSession` | Build a :class:`ClientUnarchiveSession` from decoded wire JSON. | PUBLIC |

### `ClientListArchivedSessions`

Visibility: **PUBLIC** · Request the list of archived sessions for the archive manager view.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_archived_sessions'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListArchivedSessions` | Build a :class:`ClientListArchivedSessions` from decoded wire JSON. | PUBLIC |

### `ClientAgentCreate`

Visibility: **PUBLIC** · Register a new named agent (persona) in the agent table.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'agent_create'` |
| `agent` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAgentCreate` | Build a :class:`ClientAgentCreate` from decoded wire JSON. | PUBLIC |

### `ClientAgentDelete`

Visibility: **PUBLIC** · Delete a named agent by its position in the agent table.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'agent_delete'` |
| `index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAgentDelete` | Build a :class:`ClientAgentDelete` from decoded wire JSON. | PUBLIC |

### `ClientAgentUpdate`

Visibility: **PUBLIC** · Replace the definition of a named agent at ``index``.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'agent_update'` |
| `index` | `int` | `0` |
| `agent` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAgentUpdate` | Build a :class:`ClientAgentUpdate` from decoded wire JSON. | PUBLIC |

### `ClientAgentList`

Visibility: **PUBLIC** · Request the current agent table.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'agent_list'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientAgentList` | Build a :class:`ClientAgentList` from decoded wire JSON. | PUBLIC |

### `ClientAgentSetActive`

Visibility: **PUBLIC** · Select which agent the next run uses.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'agent_set_active'` |
| `index` | `int` | `-1` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAgentSetActive` | Build a :class:`ClientAgentSetActive` from decoded wire JSON. | PUBLIC |

### `ClientOpenWorkspace`

Visibility: **PUBLIC** · Register a directory as the active workspace for this connection.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'open_workspace'` |
| `path` | `str` | `''` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientOpenWorkspace` | Build a :class:`ClientOpenWorkspace` from decoded wire JSON. | PUBLIC |

### `ClientListWorkspaces`

Visibility: **PUBLIC** · Request the list of known workspaces.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_workspaces'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListWorkspaces` | Build a :class:`ClientListWorkspaces` from decoded wire JSON. | PUBLIC |

### `ClientRemoveWorkspace`

Visibility: **PUBLIC** · Forget a workspace from the registry.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'remove_workspace'` |
| `path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRemoveWorkspace` | Build a :class:`ClientRemoveWorkspace` from decoded wire JSON. | PUBLIC |

### `ClientCloseWorkspace`

Visibility: **PUBLIC** · Leave the active workspace without removing it from the registry.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'close_workspace'` |
| `request_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientCloseWorkspace` | Build a :class:`ClientCloseWorkspace` from decoded wire JSON. | PUBLIC |

### `ClientUploadWorkspaceIcon`

Visibility: **PUBLIC** · Attach an icon to a workspace entry.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'upload_workspace_icon'` |
| `path` | `str` | `''` |
| `icon_data` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUploadWorkspaceIcon` | Build a :class:`ClientUploadWorkspaceIcon` from decoded wire JSON. | PUBLIC |

### `ClientRenameWorkspace`

Visibility: **PUBLIC** · Set a display name for a registered workspace.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'rename_workspace'` |
| `path` | `str` | `''` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRenameWorkspace` | Build a :class:`ClientRenameWorkspace` from decoded wire JSON. | PUBLIC |

### `ClientGetWorkspaceConfig`

Visibility: **PUBLIC** · Request a workspace's configuration overlay.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_workspace_config'` |
| `path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetWorkspaceConfig` | Build a :class:`ClientGetWorkspaceConfig` from decoded wire JSON. | PUBLIC |

### `ClientSaveWorkspaceConfig`

Visibility: **PUBLIC** · Replace a workspace's configuration overlay.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'save_workspace_config'` |
| `path` | `str` | `''` |
| `name` | `str` | `''` |
| `config` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSaveWorkspaceConfig` | Build a :class:`ClientSaveWorkspaceConfig` from decoded wire JSON. | PUBLIC |

### `ClientGetGitignore`

Visibility: **PUBLIC** · Request ``.encre/.gitignore`` for the active workspace.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_gitignore'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetGitignore` | Build a :class:`ClientGetGitignore` from decoded wire JSON. | PUBLIC |

### `ClientSetGitignore`

Visibility: **PUBLIC** · Replace the content of the workspace's ``.encre/.gitignore``.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'set_gitignore'` |
| `content` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSetGitignore` | Build a :class:`ClientSetGitignore` from decoded wire JSON. | PUBLIC |

### `ClientLibraryList`

Visibility: **PUBLIC** · Request the full knowledge-library tree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_list'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientLibraryList` | Build a :class:`ClientLibraryList` from decoded wire JSON. | PUBLIC |

### `ClientLibraryCreateNode`

Visibility: **PUBLIC** · Create a node in the knowledge-library tree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_create_node'` |
| `parent_id` | `str` | `''` |
| `node_type` | `str` | `'doc'` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryCreateNode` | Build a :class:`ClientLibraryCreateNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryAddFile`

Visibility: **PUBLIC** · Import a local file into the library as a markdown/attachment leaf.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_add_file'` |
| `parent_id` | `str` | `''` |
| `name` | `str` | `''` |
| `file_path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryAddFile` | Build a :class:`ClientLibraryAddFile` from decoded wire JSON. | PUBLIC |

### `ClientLibraryAddClip`

Visibility: **PUBLIC** · Add a web clip (URL) to the library; the body is crawled async.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_add_clip'` |
| `parent_id` | `str` | `''` |
| `name` | `str` | `''` |
| `url` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryAddClip` | Build a :class:`ClientLibraryAddClip` from decoded wire JSON. | PUBLIC |

### `ClientLibraryMoveNode`

Visibility: **PUBLIC** · Move a library tree node (with its subtree) under a new parent.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_move_node'` |
| `id` | `str` | `''` |
| `parent_id` | `str` | `''` |
| `index` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryMoveNode` | Build a :class:`ClientLibraryMoveNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryRenameNode`

Visibility: **PUBLIC** · Rename a library tree node.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_rename_node'` |
| `id` | `str` | `''` |
| `name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryRenameNode` | Build a :class:`ClientLibraryRenameNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryDeleteNode`

Visibility: **PUBLIC** · Delete a library tree node together with its whole subtree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_delete_node'` |
| `id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryDeleteNode` | Build a :class:`ClientLibraryDeleteNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryRestoreNode`

Visibility: **PUBLIC** · Restore a recycled library node and its subtree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_restore_node'` |
| `id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryRestoreNode` | Build a :class:`ClientLibraryRestoreNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryPurgeNode`

Visibility: **PUBLIC** · Permanently delete one recycled library node and its subtree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_purge_node'` |
| `id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryPurgeNode` | Build a :class:`ClientLibraryPurgeNode` from decoded wire JSON. | PUBLIC |

### `ClientLibraryEmptyTrash`

Visibility: **PUBLIC** · Permanently delete every recycled library node.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_empty_trash'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientLibraryEmptyTrash` | Build a :class:`ClientLibraryEmptyTrash` from decoded wire JSON. | PUBLIC |

### `ClientLibrarySetFavorite`

Visibility: **PUBLIC** · Mark or unmark a library node as a favorite.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_set_favorite'` |
| `id` | `str` | `''` |
| `favorite` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibrarySetFavorite` | Build a :class:`ClientLibrarySetFavorite` from decoded wire JSON. | PUBLIC |

### `ClientLibraryGetContent`

Visibility: **PUBLIC** · Request the stored content of a library leaf node.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_get_content'` |
| `id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibraryGetContent` | Build a :class:`ClientLibraryGetContent` from decoded wire JSON. | PUBLIC |

### `ClientLibrarySaveContent`

Visibility: **PUBLIC** · Persist edited content back to a library leaf node.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'library_save_content'` |
| `id` | `str` | `''` |
| `content` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientLibrarySaveContent` | Build a :class:`ClientLibrarySaveContent` from decoded wire JSON. | PUBLIC |

### `ClientDocumentEdit`

Visibility: **PUBLIC** · Ask the server to run one Office plugin tool (`document` /
`spreadsheet` / `presentation`) against a file on disk.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'document_edit'` |
| `request_id` | `str` | `''` |
| `tool` | `str` | `''` |
| `action` | `str` | `''` |
| `file_path` | `str` | `''` |
| `params` | `dict[str, Any]` | `{}` |
| `prompt` | `str` | `''` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDocumentEdit` | Build a :class:`ClientDocumentEdit` from decoded wire JSON. | PUBLIC |

### `ClientGetMemoryList`

Visibility: **PUBLIC** · Request the memory tree for the session.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_memory_list'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetMemoryList` | Build a :class:`ClientGetMemoryList` from decoded wire JSON. | PUBLIC |

### `ClientGetProfile`

Visibility: **PUBLIC** · Request the identity/profile document that describes the user to the agent.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_profile'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetProfile` | Build a :class:`ClientGetProfile` from decoded wire JSON. | PUBLIC |

### `ClientGetMemoryDetail`

Visibility: **PUBLIC** · Read one memory entry by its path in the memory tree.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_memory_detail'` |
| `path` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientGetMemoryDetail` | Build a :class:`ClientGetMemoryDetail` from decoded wire JSON. | PUBLIC |

### `ClientGetMemoryGraph`

Visibility: **PUBLIC** · Request the whole memory graph (nodes + typed edges) for the

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_memory_graph'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetMemoryGraph` | Build a :class:`ClientGetMemoryGraph` from decoded wire JSON. | PUBLIC |

### `ClientListGlobalRules`

Visibility: **PUBLIC** · Request the global rules that apply to every workspace.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_global_rules'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientListGlobalRules` | Build a :class:`ClientListGlobalRules` from decoded wire JSON. | PUBLIC |

### `ClientListModeHooks`

Visibility: **PUBLIC** · Request every mode-scoped hook entry (general / automation).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'list_mode_hooks'` |
| `scope` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientListModeHooks` | Build a :class:`ClientListModeHooks` from decoded wire JSON. | PUBLIC |

### `ClientSaveModeHook`

Visibility: **PUBLIC** · Create or update one mode-scoped hook entry.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'save_mode_hook'` |
| `scope` | `str` | `'general'` |
| `hook` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSaveModeHook` | Build a :class:`ClientSaveModeHook` from decoded wire JSON. | PUBLIC |

### `ClientDeleteModeHook`

Visibility: **PUBLIC** · Delete one mode-scoped hook entry by id.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_mode_hook'` |
| `scope` | `str` | `'general'` |
| `hook_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteModeHook` | Build a :class:`ClientDeleteModeHook` from decoded wire JSON. | PUBLIC |

### `ClientSaveWorkspaceHook`

Visibility: **PUBLIC** · Create or update one hook inside a single workspace's bucket.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'save_workspace_hook'` |
| `workspace` | `str` | `''` |
| `hook` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSaveWorkspaceHook` | Build a :class:`ClientSaveWorkspaceHook` from decoded wire JSON. | PUBLIC |

### `ClientDeleteWorkspaceHook`

Visibility: **PUBLIC** · Delete one hook from a single workspace's bucket by id.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'delete_workspace_hook'` |
| `workspace` | `str` | `''` |
| `hook_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientDeleteWorkspaceHook` | Build a :class:`ClientDeleteWorkspaceHook` from decoded wire JSON. | PUBLIC |

### `ClientUpdateWorkspaceHooks`

Visibility: **PUBLIC** · Add, enable/disable or remove a whole workspace hook bucket.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'update_workspace_hooks'` |
| `workspace` | `str` | `''` |
| `enabled` | `bool` | `True` |
| `remove` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientUpdateWorkspaceHooks` | Build a :class:`ClientUpdateWorkspaceHooks` from decoded wire JSON. | PUBLIC |

### `ClientTerminalSpawn`

Visibility: **PUBLIC** · Open a new pseudo-terminal for interactive shell use.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'terminal_spawn'` |
| `shell` | `str` | `''` |
| `shell_args` | `list[str] \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientTerminalSpawn` | Build a :class:`ClientTerminalSpawn` from decoded wire JSON. | PUBLIC |

### `ClientTerminalWrite`

Visibility: **PUBLIC** · Write stdin bytes to an open terminal session.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'terminal_write'` |
| `id` | `int` | `0` |
| `data` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientTerminalWrite` | Build a :class:`ClientTerminalWrite` from decoded wire JSON. | PUBLIC |

### `ClientTerminalResize`

Visibility: **PUBLIC** · Resize the pty of an open terminal session to match the rendered grid.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'terminal_resize'` |
| `id` | `int` | `0` |
| `cols` | `int` | `80` |
| `rows` | `int` | `24` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientTerminalResize` | Build a :class:`ClientTerminalResize` from decoded wire JSON. | PUBLIC |

### `ClientTerminalKill`

Visibility: **PUBLIC** · Tear down an open terminal session and its child process.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'terminal_kill'` |
| `id` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientTerminalKill` | Build a :class:`ClientTerminalKill` from decoded wire JSON. | PUBLIC |

### `ClientTerminalListShells`

Visibility: **PUBLIC** · List the shells available for :class:`ClientTerminalSpawn` to start.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'terminal_list_shells'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientTerminalListShells` | Build a :class:`ClientTerminalListShells` from decoded wire JSON. | PUBLIC |

### `ClientBackgroundShellsList`

Visibility: **PUBLIC** · Query running harness background shells for one session (execution dock).

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'background_shells_list'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientBackgroundShellsList` | Build a :class:`ClientBackgroundShellsList` from decoded wire JSON. | PUBLIC |

### `ClientRetry`

Visibility: **PUBLIC** · Re-run a turn from an earlier message instead of appending a new one.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'retry'` |
| `user_message_index` | `int` | `0` |
| `session_id` | `str` | `''` |
| `mode` | `str` | `'normal'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRetry` | Build a :class:`ClientRetry` from decoded wire JSON. | PUBLIC |

### `ClientSwitchBranch`

Visibility: **PUBLIC** · Switch a session to a different conversation branch.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'switch_branch'` |
| `branch_id` | `str` | `''` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientSwitchBranch` | Build a :class:`ClientSwitchBranch` from decoded wire JSON. | PUBLIC |

### `ClientRollbackBranch`

Visibility: **PUBLIC** · Cut a branch back to an earlier message.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'rollback'` |
| `branch_id` | `str` | `''` |
| `message_id` | `str` | `''` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientRollbackBranch` | Build a :class:`ClientRollbackBranch` from decoded wire JSON. | PUBLIC |

### `ClientGetUsageStats`

Visibility: **PUBLIC** · Request aggregate usage counters across sessions and models.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'get_usage_stats'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientGetUsageStats` | Build a :class:`ClientGetUsageStats` from decoded wire JSON. | PUBLIC |

### `ClientReplayGetSession`

Visibility: **PUBLIC** · Request a session's recorded telemetry for replay / scrubbing.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'replay_get_session'` |
| `session_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientReplayGetSession` | Build a :class:`ClientReplayGetSession` from decoded wire JSON. | PUBLIC |

### `ClientAutomationListJobs`

Visibility: **PUBLIC** · Request the scheduled automation jobs.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_list_jobs'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientAutomationListJobs` | Build a :class:`ClientAutomationListJobs` from decoded wire JSON. | PUBLIC |

### `ClientAutomationCreateJob`

Visibility: **PUBLIC** · Register a scheduled automation job.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_create_job'` |
| `name` | `str` | `''` |
| `prompt` | `str` | `''` |
| `cron` | `str` | `''` |
| `tag` | `str` | `''` |
| `model_index` | `int` | `-1` |
| `workspace` | `str` | `''` |
| `permission_mode` | `str` | `''` |
| `push_gateways` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationCreateJob` | Build a :class:`ClientAutomationCreateJob` from decoded wire JSON. | PUBLIC |

### `ClientAutomationCancelJob`

Visibility: **PUBLIC** · Stop a scheduled job from firing again.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_cancel_job'` |
| `job_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationCancelJob` | Build a :class:`ClientAutomationCancelJob` from decoded wire JSON. | PUBLIC |

### `ClientAutomationGetHistory`

Visibility: **PUBLIC** · Request the execution history of the automation jobs.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_get_history'` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(_d: dict[str, Any]) -> ClientAutomationGetHistory` | Build a :class:`ClientAutomationGetHistory` from decoded wire JSON. | PUBLIC |

### `ClientAutomationToggleJob`

Visibility: **PUBLIC** · Enable or disable a job without deleting it.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_toggle_job'` |
| `job_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationToggleJob` | Build a :class:`ClientAutomationToggleJob` from decoded wire JSON. | PUBLIC |

### `ClientAutomationUpdateJob`

Visibility: **PUBLIC** · Replace a job's definition.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_update_job'` |
| `job_id` | `str` | `''` |
| `name` | `str` | `''` |
| `prompt` | `str` | `''` |
| `cron` | `str` | `''` |
| `tag` | `str` | `''` |
| `model_index` | `int` | `-1` |
| `workspace` | `str` | `''` |
| `permission_mode` | `str` | `''` |
| `push_gateways` | `list[str]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationUpdateJob` | Build a :class:`ClientAutomationUpdateJob` from decoded wire JSON. | PUBLIC |

### `ClientAutomationDeleteJob`

Visibility: **PUBLIC** · Delete a scheduled job and its history.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_delete_job'` |
| `job_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationDeleteJob` | Build a :class:`ClientAutomationDeleteJob` from decoded wire JSON. | PUBLIC |

### `ClientAutomationDeleteExecution`

Visibility: **PUBLIC** · Drop one execution record from a job's history.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_delete_execution'` |
| `entry_id` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationDeleteExecution` | Build a :class:`ClientAutomationDeleteExecution` from decoded wire JSON. | PUBLIC |

### `ClientAutomationRenameExecution`

Visibility: **PUBLIC** · Rename an execution record so a history entry is easier to recognise.

| Field | Type | Default |
|---|---|---|
| `type` | `str` | `'automation_rename_execution'` |
| `entry_id` | `str` | `''` |
| `new_name` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> ClientAutomationRenameExecution` | Build a :class:`ClientAutomationRenameExecution` from decoded wire JSON. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `serialize_server_message` | `def serialize_server_message(msg_type: str, **kwargs: Any) -> str` | Serialise one server frame to plaintext JSON. | PUBLIC |
| `encode_server_encrypted` | `def encode_server_encrypted(msg_type: str, **kwargs: Any) -> str` | Serialise and AES-256-GCM-encrypt one server frame. | PUBLIC |
| `parse_client_message` | `def parse_client_message(raw: str \| bytes, *, require_encryption: bool=False) -> ClientMessage \| None` | Decode one inbound frame into its ``Client*`` dataclass. | PUBLIC |
| `encode_server_message` | `def encode_server_message(msg_type: ServerMessageType, **kwargs: Any) -> str` | Serialise one server frame, always encrypted. | PUBLIC |
| `encode_text_delta` | `def encode_text_delta(text: str) -> str` | Emit one chunk of the assistant's streamed reply text. | PUBLIC |
| `encode_thinking_delta` | `def encode_thinking_delta(text: str) -> str` | Emit one chunk of the model's reasoning trace. | PUBLIC |
| `encode_tool_call_start` | `def encode_tool_call_start(name: str, call_id: str) -> str` | Announce that a tool call is beginning. | PUBLIC |
| `encode_tool_call_delta` | `def encode_tool_call_delta(call_id: str, key: str, value: str) -> str` | Stream one argument of a tool call as it is assembled. | PUBLIC |
| `encode_tool_call_end` | `def encode_tool_call_end(call_id: str) -> str` | Mark the end of a streamed tool call. | PUBLIC |
| `encode_tool_progress` | `def encode_tool_progress(call_id: str, tool_name: str, status: str) -> str` | Report intermediate progress for a long-running tool call. | PUBLIC |
| `encode_tool_result` | `def encode_tool_result(call_id: str, content: str, is_error: bool=False, sub_agent_messages: list[dict[str, Any]] \| None=None, sub_agent_session_id: str \| None=None) -> str` | Deliver the final output of a tool call. | PUBLIC |
| `encode_permission_request` | `def encode_permission_request(tool_name: str, reason: str) -> str` | Ask the user to authorise a tool call before it runs. | PUBLIC |
| `encode_finish` | `def encode_finish(reason: str, usage: dict[str, Any] \| None=None, error: str \| None=None) -> str` | Signal that a turn has completed. | PUBLIC |
| `encode_pong` | `def encode_pong() -> str` | Reply to a :class:`ClientPing`. | PUBLIC |
| `encode_library_tree` | `def encode_library_tree(nodes: list[dict[str, Any]]) -> str` | Push the full knowledge-library tree to the client. | PUBLIC |
| `encode_library_content` | `def encode_library_content(id: str, content: str) -> str` | Answer a library content read with the leaf node's stored body. | PUBLIC |
| `encode_library_error` | `def encode_library_error(message: str) -> str` | Report a knowledge-library operation failure. | PUBLIC |
| `encode_error` | `def encode_error(message: str, code: str='internal') -> str` | Report a handler-level error to the client. | PUBLIC |
| `encode_session_ready` | `def encode_session_ready(session_id: str, messages: list[dict[str, Any]] \| None=None, request_id: str='') -> str` | Announce that a session is available and deliver its current transcript. | PUBLIC |
| `encode_configured` | `def encode_configured(config: dict[str, Any]) -> str` | Report the resulting configuration after a :class:`ClientConfigure`. | PUBLIC |
| `encode_firmiana_message` | `def encode_firmiana_message(*, session_id: str, text: str, kind: str, evidence: dict[str, Any] \| None=None, ts: float \| None=None) -> str` | Push one proactive Firmiana message (server-initiated). | PUBLIC |
| `encode_telemetry` | `def encode_telemetry(data: dict[str, Any]) -> str` | Forward a structured telemetry event for the replay view. | PUBLIC |
| `encode_plan_update` | `def encode_plan_update(plan_items: list[dict[str, Any]]) -> str` | Push a refresh of the agent's current work plan. | PUBLIC |
| `encode_agent_state` | `def encode_agent_state(state: dict[str, Any]) -> str` | Push the agent's state snapshot after a state-changing event. | PUBLIC |
| `encode_spec_update` | `def encode_spec_update(spec: dict[str, Any] \| None, status: str='', feedback: str='') -> str` | Encode a spec update event for the frontend. | PUBLIC |
| `encode_review` | `def encode_review(review: dict[str, Any] \| None, status: str='review', feedback: str='') -> str` | Encode a spec review event for the frontend. | PUBLIC |
| `encode_models_list` | `def encode_models_list(models: list[str]) -> str` | Reply to a :class:`ClientListModels` request with the known models. | PUBLIC |
| `encode_sessions_list` | `def encode_sessions_list(sessions: list[dict[str, Any]]) -> str` | Reply with the visible session list. | PUBLIC |
| `encode_archived_sessions_list` | `def encode_archived_sessions_list(sessions: list[dict[str, Any]]) -> str` | Reply with the archived session list for the archive manager view. | PUBLIC |
| `encode_config_data` | `def encode_config_data(config: dict[str, Any]) -> str` | Reply to a :class:`ClientGetConfig` request with the effective config. | PUBLIC |
| `encode_models_updated` | `def encode_models_updated(models: list[dict[str, Any]], active_model_index: int) -> str` | Broadcast the refreshed model table and the active selection. | PUBLIC |
| `encode_models_fetched` | `def encode_models_fetched(models: list[str]) -> str` | Report the models discovered by a backend probe. | PUBLIC |
| `encode_skills_updated` | `def encode_skills_updated(enabled_skills: list[str], available_skills: list[dict[str, Any]]) -> str` | Broadcast the resulting skill state after an enable/disable change. | PUBLIC |
| `encode_skills_list` | `def encode_skills_list(skills: list[dict[str, Any]]) -> str` | Reply with the installed skill catalogue. | PUBLIC |
| `encode_skill_installed` | `def encode_skill_installed(name: str, available_skills: list[dict[str, Any]]) -> str` | Report a successful skill install and the resulting catalogue. | PUBLIC |
| `encode_skill_install_error` | `def encode_skill_install_error(name: str, message: str) -> str` | Report a failed skill install. | PUBLIC |
| `encode_skill_uninstalled` | `def encode_skill_uninstalled(name: str, available_skills: list[dict[str, Any]]) -> str` | Report a successful skill uninstall and the resulting catalogue. | PUBLIC |
| `encode_agent_updated` | `def encode_agent_updated(config: dict[str, Any]) -> str` | Broadcast the refreshed base agent configuration. | PUBLIC |
| `encode_search_results` | `def encode_search_results(results: list[dict[str, Any]]) -> str` | Reply to a :class:`ClientSearch` request. | PUBLIC |
| `encode_rollback_log` | `def encode_rollback_log(session_id: str, commits: list[dict[str, Any]]) -> str` | Reply with the rollback checkpoints available in a session. | PUBLIC |
| `encode_rollback_checkout` | `def encode_rollback_checkout(session_id: str, commit_hash: str, messages: list[dict[str, Any]], turn_count: int, plan_items: list[dict[str, Any]] \| None=None, artifacts: list[dict[str, Any]] \| None=None, references: list[dict[str, Any]] \| None=None) -> str` | Deliver the session state as it stood at a rollback checkpoint. | PUBLIC |
| `encode_messages_updated` | `def encode_messages_updated(messages: list[dict[str, Any]], session_id: str, commit_hash: str='') -> str` | Broadcast a refreshed transcript after an edit or delete. | PUBLIC |
| `encode_session_deleted` | `def encode_session_deleted(session_id: str) -> str` | Broadcast that a session was deleted, so other renderers drop it. | PUBLIC |
| `encode_session_exported` | `def encode_session_exported(session_id: str, markdown: str, filename: str) -> str` | Deliver a single session's markdown export inline. | PUBLIC |
| `encode_sessions_exported_zip` | `def encode_sessions_exported_zip(zip_base64: str, filename: str) -> str` | Deliver a multi-session export as a base64-encoded archive. | PUBLIC |
| `encode_data_exported_zip` | `def encode_data_exported_zip(zip_path: str, filename: str, request_id: str='') -> str` | Report that a full data-directory export is ready on disk. | PUBLIC |
| `encode_data_export_progress` | `def encode_data_export_progress(done: int, total: int, percent: int, file: str='') -> str` | Report progress of a data-directory export. | PUBLIC |
| `encode_data_import_progress` | `def encode_data_import_progress(done: int, total: int, percent: int, file: str='') -> str` | Report progress of a data-directory import. | PUBLIC |
| `encode_data_import_done` | `def encode_data_import_done(files: int, restored: int, skipped: int, overwritten: int=0, kept: int=0) -> str` | Report the outcome of a data-directory import. | PUBLIC |
| `encode_session_renamed` | `def encode_session_renamed(session_id: str, new_name: str) -> str` | Broadcast a session rename to every connection watching it. | PUBLIC |
| `encode_agents_list` | `def encode_agents_list(agents: list[dict[str, Any]], active_index: int) -> str` | Reply with the agent table and which agent is currently selected. | PUBLIC |
| `encode_agents_updated` | `def encode_agents_updated(agents: list[dict[str, Any]], active_index: int) -> str` | Broadcast an agent table change so all renderers reindex together. | PUBLIC |
| `encode_artifacts_update` | `def encode_artifacts_update(artifacts: list[dict[str, Any]]) -> str` | Push the current artifact list for the session. | PUBLIC |
| `encode_assistant_boundary` | `def encode_assistant_boundary() -> str` | Mark where one assistant message ends and the next begins. | PUBLIC |

## Plugin-only rules (sync)

- Removed client messages: `list_project_rules`, `save_global_rule`, `delete_global_rule`, `get_global_rule_content`; removed server frames: `project_rules_list`, `global_rule_saved`, `global_rule_deleted`, `global_rule_content`.

<!-- sandbox-cli-grants -->
## `plugin_configure` frame

- `ClientMessageType` includes `"plugin_configure"`.
- `ClientPluginConfigure` dataclass: `type="plugin_configure"`, `name: str`, `kind: str`, `key: str`, `enabled: bool`; `from_dict` uses `bool(d.get("enabled", True))`; registered in the client message map.

## Error and notification frames

- Every `error` frame carries `scope` (`request` default, `turn` for agent turn failures,
  `internal` for unexpected server faults). `serialize_server_message` injects `scope="request"`
  when an error frame omits it.
- `encode_error(message, code, *, scope="request", category="", retryable=False, details=None,
  request_id="", session_id="", operation="")` builds the canonical error payload. Internal faults
  send a generic `Internal error (request_id=...)` message; the traceback stays in the server log.
- `encode_notification(*, level="info", title="", message="", source="", session_id="",
  request_id="", details=None)` emits the only server frame allowed to enter the desktop
  notification panel. `level` is one of `info | success | warning | error`. Error frames never
  auto-notify the user.
