/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Shared type definitions for the renderer.
 *
 * The single source of truth for every TypeScript type used across the
 * renderer: the server→client {@link ServerEvent} union, the client→server
 * {@link ClientMessage} union, the global {@link AppState}, message/tool-call
 * shapes, settings/config payloads, and all entity records (sessions,
 * workspaces, models, MCP, skills, memories, notifications, …).
 */

import type { PluginContribution } from "../features/plugin_contributions.js";
import type { ModuleRows, SessionTracePayload, SurveyPayload } from "../features/datacenter/types.js";

export type ServerEvent =
  | TextDelta
  | ThinkingDelta
  | DocumentEditResult
  | ToolCallStart
  | ToolCallDelta
  | ToolCallEnd
  | QuestionRequestEvent
  | ToolProgress
  | ToolResult
  | FinishEvent
  | PongEvent
  | ErrorEvent
  | SessionReady
  | DataBegin
  | DataShard
  | DataEnd
  | ConfiguredEvent
  | TelemetryEvent
  | PlanUpdate
  | ArtifactsUpdate
  | AssistantBoundaryEvent
  | CompactStartingEvent
  | CompactFailedEvent
  | CompactEvent
  | RetryNoticeEvent
  | PromptCacheReportEvent
  | SystemMessageEvent
  | SlashCommandResultEvent
  | ModelsList
  | SessionsList
  | SessionsAll
  | ArchivedSessionsList
  | ConfigData
  | ConfigPatch
  | SessionFilesDirEvent
  | TeamStateEvent
  | AgentTasksEvent
  | ModelsUpdated
  | ModelsFetched
  | ModelValidated
  | ModelValidationError
  | SkillsUpdated
  | SkillsList
  | SkillDetail
  | SkillFile
  | PluginReadme
  | SkillInstalled
  | SkillInstallError
  | SkillUninstalled
  | AgentUpdated
  | AgentStateEvent
  | SearchResults
  | RollbackLogEvent
  | RollbackCheckoutEvent
  | MessagesUpdated
  | SessionDeleted
  | SessionExported
  | SessionsExportedZip
  | DataExportedZip
  | DataExportProgress
  | DataImportProgress
  | DataImportDone
  | DataCenterSurveyEvent
  | DataCenterRowsEvent
  | DataCenterTraceEvent
  | FirmianaStatusEvent
  | FirmianaVetoEvent
  | FirmianaAuthorizeEvent
  | FirmianaWakeEvent
  | FirmianaProfileEvent
  | FirmianaGoalEvent
  | FirmianaTaskEvent
  | FirmianaWatchEvent
  | SessionRenamed
  | WorkspaceOpened
  | WorkspacesList
  | WorkspaceRemoved
  | WorkspaceConfigResponse
  | WorkspaceClosed
  | MemoryList
  | MemoryGraph
  | MemoryDetailEvent
  | EvolutionEventFrame
  | FirmianaMessageFrame
  | GlobalRulesList
  | ModeHooksList
  | ProfileMessage
  | GitignoreContentEvent
  | LibraryTreeEvent
  | LibraryContentEvent
  | LibraryErrorEvent
  | PermissionRequest
  | EngineInstallRequestEvent
  | EngineInstallProgressEvent
  | EngineInstallResponseAck
  | BranchUpdated
  | BranchSwitched
  | BranchRolledBack
  | UsageStatsEvent
  | GatewayStatusEvent
  | QueuedSubmitsEvent
  | QueuedRunStartedEvent
  | BackgroundShellsEvent
  | RunStartedEvent
  | WechatScanResultEvent
  | AutomationJobsList
  | AutomationJobHistory
  | AutomationJobCreated
  | AutomationJobCancelled
  | AutomationJobUpdate
  | AutomationJobToggled
  | AutomationJobUpdated
  | AutomationJobDeleted
  | AutomationExecutionDeleted
  | AutomationExecutionRenamed
  | AutomationStreamEvent
  | WorkflowStarted
  | WorkflowTask
  | WorkflowCompleted
  | ContextUsageEvent
  | ReferencesUpdateEvent
  | SpecUpdateEvent
  | ReviewEvent
  | ModeChanged
   | CommandChanged
   | PluginChanged
   | PluginInstalled
   | PluginInstalledConnector
   | PluginInstallError
   | PluginInstallConnectorError
   | PluginUninstalled
   | PluginUninstallError
   | PluginConfigLoaded
   | PluginConfigSaved
   | ServerPluginAuthLoaded
   | ServerPluginAuthSaved
   | ServerPluginAuthCleared
  | ServerPluginAuthLoginState
   | ServerPluginAuthError
   | ServerPluginAuthRequired
   | MarketInstalled
   | MarketInstallError
   | MarketCatalog
   | PluginEnabled
   | PluginEnableError
   | PluginDisabled
   | PluginDisableError
   | PluginSystemSettingsEvent
   | PluginSystemSettingsError
   | PluginUiSync
   | PluginConfirmRequest
   | PluginUiResult
   | ServerMessageFeedback
    | NotificationEvent;

export interface NotificationEvent {
  type: "notification";
  level: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
  source: string;
  session_id?: string;
  request_id?: string;
  details?: Record<string, unknown>;
}

/** One queued prompt as mirrored from the backend submit queue. */
export interface QueuedPromptItem {
  prompt?: string;
  system_prompt?: string | null;
  mode?: string | null;
  mode_prompt?: string | null;
  attachments?: unknown[] | null;
  specialty?: string;
  metadata?: { mode?: string | null } | null;
}

/** Server → client: one conversation's current queue state (full snapshot). */
export interface QueuedSubmitsEvent {
  type: "queued_submits";
  session_id: string;
  items: QueuedPromptItem[];
}

/** Server → client: a drained queue entry started running. */
export interface QueuedRunStartedEvent {
  type: "queued_run_started";
  session_id: string;
  prompt: string;
  mode?: string | null;
}

/** One running background shell spawned by the terminal tool. */
export interface BackgroundShellInfo {
  id: string;
  command: string;
  cwd?: string;
  session_id?: string;
  terminal?: string;
  running: boolean;
  started_at?: number;
  finished_at?: number | null;
  exit_code?: number | null;
}

/** Client → server: request running background shells for one session. */
export interface ClientBackgroundShellsList {
  type: "background_shells_list";
  session_id: string;
}

/** Server → client: full snapshot of running background shells. */
export interface BackgroundShellsEvent {
  type: "background_shells";
  session_id: string;
  shells: BackgroundShellInfo[];
}

/** Server → client: a run just staged the user message; its server id follows. */
export interface RunStartedEvent {
  type: "run_started";
  session_id: string;
  user_message_id: string;
}

export interface WorkflowStarted {
  type: "workflow_started";
  workflow_id: string;
  goal: string;
  total_tasks: number;
  task_ids: string[];
  session_id?: string;
}

export interface WorkflowTask {
  type: "workflow_task";
  workflow_id: string;
  task_id: string;
  task_name: string;
  status: string;
  session_id?: string;
}

export interface WorkflowCompleted {
  type: "workflow_completed";
  workflow_id: string;
  goal: string;
  success: boolean;
  completed_count: number;
  failed_count: number;
  skipped_count: number;
  total_duration: number;
  session_id?: string;
}

export interface SearchResultEntry {
  kind: string;
  session_id?: string;
  role?: string;
  snippet: string;
  preview?: string;
  path?: string;
  line?: number;
  name?: string;
  icon?: string;
  workspace_id?: string;
}

/** Keys for the user-configurable search filter (Settings → Search Filter). */
export type SearchFilterKey =
  | "session"
  | "memory"
  | "global_rule"
  | "skill"
  | "workspace"
  | "workspace_file"
  | "model"
  | "mcp_server"
  | "sub_agent"
  | "document"
  | "notification"
  | "settings"
  | "action"
  | "slash_command"
  | "custom_command"
  | "tool"
  | "automation"
  | "workflow";

export type SearchFilter = Record<SearchFilterKey, boolean>;

/** All search-filter keys enabled by default. */
export function defaultSearchFilter(): SearchFilter {
  return {
    session: true,
    memory: true,
    global_rule: true,
    skill: true,
    workspace: true,
    workspace_file: true,
    model: true,
    mcp_server: true,
    sub_agent: true,
    document: true,
    notification: true,
    settings: true,
    action: true,
    slash_command: true,
    custom_command: true,
    tool: true,
    automation: true,
    workflow: true,
  };
}

export interface SearchResults {
  type: "search_results";
  results: SearchResultEntry[];
  /** Echo of the client's `ClientSearch.seq`; undefined for servers that predate it. */
  seq?: number;
}

/** A streaming delta of assistant text content. */
export interface TextDelta {
  type: "text_delta";
  text: string;
  session_id?: string;
}

export interface ThinkingDelta {
  type: "thinking_delta";
  text: string;
  session_id?: string;
}

export interface ToolCallStart {
  type: "tool_call_start";
  name: string;
  id: string;
  session_id?: string;
}

/** A streaming delta for an in-flight tool call (partial JSON arguments). */
export interface ToolCallDelta {
  type: "tool_call_delta";
  id: string;
  key: string;
  value: string;
  session_id?: string;
}

export interface ToolCallEnd {
  type: "tool_call_end";
  id: string;
  session_id?: string;
}

/** Backend-parsed ask payload for the question tool. Fires right before the
 * tool blocks on the user's answer — tool_call_end for this call only lands
 * AFTER the answer, so the form must render from this event instead. */
export interface QuestionRequestEvent {
  type: "question_request";
  tool_call_id: string;
  questions: Array<{ question: string; details?: string; options?: string[] }>;
  session_id?: string;
}

export interface ToolProgress {
  type: "tool_progress";
  id: string;
  tool_name: string;
  status: string;
  session_id?: string;
  /** Incremental output chunk (e.g. streaming terminal stdout). */
  content?: string;
  sub_agent_messages?: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string; segments?: Array<{kind: string; text?: string; tool_id?: string}>; created_at?: number; mode?: string }>;
  sub_agent_session_id?: string;
}

export interface ToolResult {
  type: "tool_result";
  id: string;
  content: string;
  is_error: boolean;
  error_code?: string;
  error_category?: string;
  session_id?: string;
  sub_agent_messages?: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string; segments?: Array<{kind: string; text?: string; tool_id?: string}>; created_at?: number; mode?: string }>;
  sub_agent_session_id?: string;
}

export interface FinishEvent {
  type: "finish";
  reason: string;
  usage?: Record<string, unknown>;
  assistant_message_id?: string;
  error?: string;
  error_code?: string;
  error_category?: string;
  session_id?: string;
}

/** Reply to one `document_edit` command from the Office viewer.  `result` is
 *  the plugin tool's own output (e.g. "Written 3 rows to ...", or an
 *  "Error: ..." string when `ok` is false). */
export interface DocumentEditResult {
  type: "document_edit_result";
  request_id: string;
  ok: boolean;
  tool: string;
  action: string;
  result: string;
  error?: string;
}

export interface PongEvent {
  type: "pong";
}

export interface ErrorEvent {
  type: "error";
  message: string;
  code: string;
  scope?: "request" | "turn" | "internal";
  category?: string;
  retryable?: boolean;
  retry_after?: number;
  details?: Record<string, unknown>;
  request_id?: string;
  operation?: string;
  session_id?: string;
}

export interface SessionReady {
  type: "session_ready";
  session_id: string;
  request_id?: string;
  /** Wire protocol revision the backend speaks (see encre.events.wire).
   *  Old backends omit this key; treat absent as legacy v1. */
  protocol_version?: number;
  messages?: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>;
  plan_items?: PlanItem[];
  artifacts?: ArtifactItem[];
  references?: ReferenceItem[];
  branches?: BranchMeta[];
  active_branch_id?: string;
  state?: SessionState;
  /** Persisted slash-command mode replayed with the open (goal/spec/""). */
  mode?: string;
  paused?: boolean;
  drive?: SlashDriveConfig | null;
  /** True when the transcript is longer than the tail shipped here; the rest
   *  follows in newest-first ``session:<sid>:history-backfill`` pages right
   *  behind. */
  has_earlier_history?: boolean;
  /** Absolute count of user messages BEFORE this tail, so per-user-message
   *  storage keys (fr:<sid>:<idx>) keep their full-list numbering. */
  earlier_user_count?: number;
  /** Persisted/recomputed context composition carried by every real open
   *  (resume, startup auto-resume, workspace open, new session). Hydrates the
   *  sidebar gauge and the context detail panel before the next turn. */
  context_usage?: {
    context_tokens?: number;
    context_window?: number;
    session_id?: string;
    breakdown?: ContextUsageBreakdown | null;
  } | null;
  /** Latest persisted prompt-cache diagnostics for this session. */
  prompt_cache?: PromptCacheReportEvent | null;
}

/**
 * Generic sharded bulk-data channel, shared by every large backend payload
 * (session history, memory graph, file listings, ...). ``data_begin`` carries
 * only small metadata, the items arrive in ordered ``data_shard`` frames,
 * ``data_end`` completes the topic. The renderer routes topics by
 * "<kind>:<scope>:<what>".
 */
export interface DataBegin {
  type: "data_begin";
  topic: string;
  meta?: Record<string, unknown>;
  total_shards?: number;
  total_items?: number;
}

export interface DataShard {
  type: "data_shard";
  topic: string;
  seq: number;
  items?: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>;
}

export interface DataEnd {
  type: "data_end";
  topic: string;
}

export interface ConfiguredEvent {
  type: "configured";
  config: Record<string, unknown>;
}

export interface TelemetryEvent {
  type: "telemetry";
  data: TelemetryData;
  session_id?: string | null;
}

export interface TelemetryData {
  session_duration_s: number;
  total_turns: number;
  total_tool_calls: number;
  successful_tool_calls: number;
  failed_tool_calls: number;
  avg_tool_latency_ms: number;
  avg_turn_latency_ms: number;
  total_events: number;
  compactions: number;
  tool_usage: Record<string, number>;
  total_retries: number;
  retry_by_error: Record<string, number>;
}

export interface UsageStatsSessionEntry {
  session_id: string;
  model: string;
  /** "active" = currently configured, "deleted" = no longer in config,
   *  "unknown" = session had no recorded model. */
  model_status?: "active" | "deleted" | "unknown";
  channel?: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  turns: number;
  tool_calls: number;
  first_active: number;
  /** Timestamp of the session's most recent activity. Falls back to
   *  `first_active` when the backend does not provide a value. */
  last_active?: number;
}

export interface UsageStatsDailyEntry {
  /** Local calendar day key in YYYY-MM-DD form. */
  date: string;
  /** Configured display name, raw id for removed models, or "" when the
   *  recorded turn had no model id. */
  model: string;
  model_status?: "active" | "deleted" | "unknown";
  channel: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  turns: number;
}

export interface UsageStatsData {
  total_sessions: number;
  total_tokens: number;
  total_input_tokens: number;
  total_output_tokens: number;
  /** Prompt tokens served from the provider's cache (aggregated). */
  total_cache_hit_tokens: number;
  /** `total_cache_hit_tokens / total_input_tokens`, clamped to [0, 1]. */
  cache_hit_rate: number;
  total_tool_calls: number;
  tool_call_breakdown: Record<string, number>;
  model_breakdown: Record<string, {
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    turns: number;
  }>;
  /** Per-turn daily aggregation by model + channel (real usage dates). */
  daily_usage?: UsageStatsDailyEntry[];
  sessions: UsageStatsSessionEntry[];
}

export interface UsageStatsEvent {
  type: "usage_stats";
  stats: UsageStatsData;
}

export interface GatewayStatusEvent {
  type: "gateway_status";
  status: GatewayStatusData;
}

/** Response from a platform QR code scan request.
 *  Contains the QR code URL for the frontend to display. Credentials are
 *  platform-specific: WeChat (iLink) returns ilink credentials, QQ Bot
 *  returns app_id/app_secret from the official bind-task flow. */
export interface WechatScanResultEvent {
  type: "wechat_scan_result";
  qrcode_url: string;
  success: boolean;
  message: string;
  scan_confirmed?: boolean;
  /** QR was scanned but confirmation is still pending on the phone — stop
   *  the countdown and keep waiting. */
  scan_detected?: boolean;
  /** QR expired server-side (QQ bind task) — show the refresh overlay. */
  qr_expired?: boolean;
  credentials?: {
    ilink_bot_id?: string;
    bot_token?: string;
    baseurl?: string;
    ilink_user_id?: string;
    app_id?: string;
    app_secret?: string;
    user_openid?: string;
    bot_id?: string;
    secret?: string;
  };
}

export interface AutomationJobsList {
  type: "automation_jobs_list";
  jobs: any[];
}

export interface AutomationJobHistory {
  type: "automation_job_history";
  history: any[];
}

export interface AutomationJobCreated {
  type: "automation_job_created";
}

export interface AutomationJobCancelled {
  type: "automation_job_cancelled";
  job_id: string;
}

export interface AutomationJobUpdate {
  type: "automation_job_update";
  history?: any[];
}

export interface AutomationJobToggled {
  type: "automation_job_toggled";
}

export interface AutomationJobUpdated {
  type: "automation_job_updated";
}

export interface AutomationJobDeleted {
  type: "automation_job_deleted";
}

export interface AutomationExecutionDeleted {
  type: "automation_execution_deleted";
  entry_id: string;
}

export interface AutomationExecutionRenamed {
  type: "automation_execution_renamed";
  entry_id: string;
  new_name: string;
}

export interface AutomationStreamEvent {
  type: "automation_stream_event";
  job_id: string;
  event_type: string;
  event_data: Record<string, unknown>;
}

// ── Client → Server message types ─────────────────────────────────────────

/** The client→server message union sent over the WebSocket. */
export type ClientMessage =
  | ClientRun
  | ClientQueueList  | ClientQueuePop
  | ClientQueueRemove
  | ClientQueueMove
  | ClientQueueSteer
  | ClientBackgroundShellsList
  | ClientCancel
  | ClientResume
  | ClientConfigure
  | ClientPing
  | ClientListModels
  | ClientListSessions
  | ClientListAllSessions
  | ClientNewSession
  | ClientGetConfig
  | ClientDeleteSshHost
  | ClientGetGatewayStatus
  | ClientGetTeam
  | ClientGetAgentTasks
  | ClientUpdateProviders
  | ClientSetActiveModel
  | ClientDeleteModel
  | ClientFetchModels
  | ClientValidateModel
  | ClientUpdateSkills
  | ClientInstallSkill
  | ClientUninstallSkill
  | ClientGetSkillDetail
  | ClientGetSkillFile
  | ClientGetPluginReadme
  | ClientUpdateSkill
  | ClientUpdateAgent
  | ClientPluginConfigGet
  | ClientPluginConfigSet
  | ClientPluginAuthGet
  | ClientPluginAuthSave
  | ClientPluginAuthClear
  | ClientPluginAuthLoginStart
  | ClientPluginAuthLoginPoll
  | ClientPluginAuthLoginCancel
  | ClientSearch
  | ClientRollbackLog
  | ClientRollbackCheckout
  | ClientEditMessage
  | ClientDeleteMessage
  | ClientDeleteSession
  | ClientClearAllSessions
  | ClientExportSession
  | ClientExportSessionsBatch
  | ClientExportData
  | ClientImportData
  | ClientDocumentEdit
  | ClientDataCenterSurvey
  | ClientDataCenterModule
  | ClientDataCenterSession
  | ClientFirmianaStatus
  | ClientFirmianaVeto
  | ClientFirmianaAuthorize
  | ClientFirmianaWake
  | ClientFirmianaProfile
  | ClientFirmianaGoal
  | ClientFirmianaTask
  | ClientFirmianaWatch
  | ClientMessageFeedback
  | ClientRenameSession
  | ClientArchiveSession
  | ClientUnarchiveSession
  | ClientListArchivedSessions
  | ClientListWorkspaces
  | ClientOpenWorkspace
  | ClientCloseWorkspace
  | ClientRemoveWorkspace
  | ClientUploadWorkspaceIcon
  | ClientRenameWorkspace
  | ClientGetWorkspaceConfig
  | ClientSaveWorkspaceConfig
  | ClientGetMemoryList
  | ClientGetMemoryDetail
  | ClientListGlobalRules
  | ClientListModeHooks
  | ClientSaveModeHook
  | ClientDeleteModeHook
  | ClientSaveWorkspaceHook
  | ClientDeleteWorkspaceHook
  | ClientUpdateWorkspaceHooks
  | ClientGetProfile
  | ClientRespondPermission
  | ClientRespondTakeover
  | ClientPluginConfirm
  | ClientPluginConfigure
 
 
  | ClientRespondQuestion
  | ClientSetMode
  | ClientSetModeRunState
  | ClientSetCdpUrl
  | ClientRetry
  | ClientSwitchBranch
  | ClientRollback
  | ClientGetUsageStats
  | ClientWechatScan
  | ClientAutomationListJobs
  | ClientAutomationGetHistory
  | ClientAutomationUpdateJob
  | ClientAutomationCreateJob
  | ClientAutomationDeleteJob
  | ClientAutomationDeleteExecution
  | ClientAutomationRenameExecution
  | ClientAutomationToggleJob
  | ClientSteer
  | ClientSlashCommand
  | PluginUiAction
  | PluginInstallAction
  | PluginInstallConnectorAction
  | PluginInstallAgentAction
  | PluginUninstallAction
  | PluginEnableAction
  | PluginDisableAction
  | PluginSystemGetSettingsAction
  | PluginSystemSetAutoActivateAction
  | MarketInstallAction;

export interface ClientSteer {
  type: "steer";
  session_id?: string;
  prompt: string;
}

export interface ClientSlashCommand {
  type: "slash_command";
  command: string;
  args?: string;
  session_id?: string;
  request_id?: string;
}

/**
 * Client → server: the user clicked a plugin-contributed UI element (context
 * menu item, search mode, ...).  Dispatched through the unified plugin WS
 * handler surface, so the plugin receives it exactly like any custom message.
 */
export interface PluginUiAction {
  type: "plugin_ui_action";
  /** Contribution kind: context_menu | search_mode | settings | theme. */
  kind: string;
  /** Contributing plugin id. */
  plugin: string;
  /** Action id declared in the contribution spec. */
  action: string;
  /** UI context (e.g. the right-clicked session id, the search query). */
  payload?: Record<string, unknown>;
}

/** Client → server: install a plugin package (base64 zip). */
export interface PluginInstallAction {
  type: "plugin_install";
  data_b64: string;
  filename: string;
}

/** Canonical connector subtypes: IM adapters and MCP servers share the
 *  connector kind (`provides_connectors`) while keeping their own config. */
export type ConnectorKind = "im" | "mcp";

/** One connector descriptor declared by a plugin manifest. */
export interface ConnectorDescriptor {
  kind: ConnectorKind;
  name: string;
  [key: string]: unknown;
}

/** Declarative plugin capability lists keyed by surface.  Connectors carry
 *  `{kind, name}` descriptors; other surfaces are plain name lists. */
export interface PluginProvides {
  connectors?: ConnectorDescriptor[];
  [surface: string]: string[] | ConnectorDescriptor[] | undefined;
}

/** Client → server: install a connector *as a plugin* — the backend
 *  generates a connector package declaring `provides_connectors` with the
 *  selected subtype (`im` or `mcp`). */
export interface PluginInstallConnectorAction {
  type: "plugin_install_connector";
  connector_kind: ConnectorKind;
  name: string;
  config: Record<string, unknown>;
}

/** Client → server: install a sub-agent *as a plugin* — the backend
 *  generates a manifest package declaring `contributes.agents`. */
export interface PluginInstallAgentAction {
  type: "plugin_install_agent";
  agent: Record<string, unknown>;
}

/** Client → server: uninstall an installed plugin by name. */
export interface PluginUninstallAction {
  type: "plugin_uninstall";
  name: string;
}

/** Client → server: toggle whether an installed plugin's contributions are
 *  exposed (persisted by the backend in the installed.json ledger; never
 *  changes activation state). */
export interface PluginEnableAction {
  type: "plugin_enable";
  name: string;
}

export interface PluginDisableAction {
  type: "plugin_disable";
  name: string;
}

/** Client → server: request global plugin-system settings. */
export interface PluginSystemGetSettingsAction {
  type: "plugin_system_get_settings";
}

/** Client → server: set the global auto-activation switch (all plugins). */
export interface PluginSystemSetAutoActivateAction {
  type: "plugin_system_set_auto_activate";
  auto_activate: boolean;
}

/** Client → server: install a catalogue plugin by name (market one-click
 *  install).  The backend writes the ledger entry and runs the plugin
 *  through the dynamic-authorisation activation path — no zip payload. */
export interface MarketInstallAction {
  type: "market_install";
  name: string;
  /** Optional exact release from the index's version history; empty
   *  installs the index's newest pinned version. */
  version?: string;
}

/**
 * Server → client: result of a plugin UI action (or any plugin-pushed UI
 * event).  The renderer re-dispatches it as an `encre-plugin-ui-result` DOM
 * event; plugins and UI surfaces subscribe via `onPluginUiResult`.
 */
export interface PluginUiResult {
  type: "plugin_ui_result";
  kind: string;
  plugin: string;
  action: string;
  /** Echo of the request id when the action carried one. */
  request_id?: string;
  ok: boolean;
  data?: unknown;
}

export interface ClientGetUsageStats {
  type: "get_usage_stats";
}

export interface ClientWechatScan {
  type: "wechat_scan";
  adapter_id: string;
}

export interface ClientAutomationListJobs {
  type: "automation_list_jobs";
}

export interface ClientAutomationGetHistory {
  type: "automation_get_history";
}

export interface ClientAutomationUpdateJob {
  type: "automation_update_job";
  job_id: string;
  name: string;
  prompt: string;
  cron: string;
  tag: string;
  model_index: number;
}

export interface ClientAutomationCreateJob {
  type: "automation_create_job";
  name: string;
  prompt: string;
  cron: string;
  tag: string;
  model_index: number;
}

export interface ClientAutomationDeleteJob {
  type: "automation_delete_job";
  job_id: string;
}

export interface ClientAutomationDeleteExecution {
  type: "automation_delete_execution";
  entry_id: string;
}

export interface ClientAutomationRenameExecution {
  type: "automation_rename_execution";
  entry_id: string;
  new_name: string;
}

export interface ClientAutomationToggleJob {
  type: "automation_toggle_job";
  job_id: string;
}

export interface ClientRun {
  type: "run";
  prompt: string;
  system_prompt?: string;
  session_id?: string;
  specialty?: string;
  attachments?: AttachmentMeta[];
  mode?: string;
  mode_prompt?: string;
}

/** Client → server: request one conversation's queue snapshot. */
export interface ClientQueueList {
  type: "queue_list";
  session_id: string;
}

/** Client → server: pop the head of one conversation's queue and run it. */
export interface ClientQueuePop {
  type: "queue_pop";
  session_id: string;
}

/** Client → server: delete one queued prompt by index. */
export interface ClientQueueRemove {
  type: "queue_remove";
  session_id: string;
  index: number;
}

/** Client → server: reorder one queued prompt (drag-and-drop). */
export interface ClientQueueMove {
  type: "queue_move";
  session_id: string;
  from_index: number;
  to_index: number;
}

/** Client → server: pop one queued prompt and inject it as a mid-run steer. */
export interface ClientQueueSteer {
  type: "queue_steer";
  session_id: string;
  index: number;
}

export interface ClientCancel {
  type: "cancel";
  session_id: string;
}

export interface ClientResume {
  type: "resume";
  session_id: string;
  request_id?: string;
}

export interface ClientConfigure {
  type: "configure";
  config: Record<string, unknown>;
}

export interface ClientPing {
  type: "ping";
}

export interface ClientListModels {
  type: "list_models";
}

export interface ClientListSessions {
  type: "list_sessions";
}

export interface ClientListAllSessions {
  type: "list_all_sessions";
}

export interface ClientNewSession {
  type: "new_session";
  request_id?: string;
}

export interface ClientGetConfig {
  type: "get_config";
  /** Explicit target session: the backend resolves the config snapshot (and
   *  the per-session files directory) for THIS session instead of the
   *  connection-bound one, so a panel asking about a viewed session always
   *  gets that session's data even when the socket binding has drifted. */
  session_id?: string;
}

export interface ClientDeleteSshHost {
  type: "delete_ssh_host";
  /** Literal Host alias to remove from the local OpenSSH config. */
  alias: string;
}

export interface ClientGetGatewayStatus {
  type: "get_gateway_status";
}

export interface ClientGetSessionFilesDir {
  type: "get_session_files_dir";
  /** The session whose files directory the caller wants. */
  session_id: string;
}

export interface ClientGetTeam {
  type: "get_team";
  /** The session whose persistent Team record the caller wants. */
  session_id: string;
}

export interface ClientGetAgentTasks {
  type: "get_agent_tasks";
}

export interface ClientUpdateProviders {
  type: "update_providers";
  providers: ProviderConfigMeta[];
  active_model_index: number;
}

export interface ClientSetActiveModel {
  type: "set_active_model";
  model_index: number;
}

export interface ClientDeleteModel {
  type: "delete_model";
  model_index: number;
}

export interface ClientFetchModels {
  type: "fetch_models";
  backend_type: string;
  api_key: string;
  base_url: string;
  /** Extra auth headers some gateways require (merged into the request). */
  headers?: Record<string, string>;
}

export interface ClientValidateModel {
  type: "validate_model";
  backend_type: string;
  api_key: string;
  base_url: string;
  model_id: string;
  max_tokens: number;
  name?: string;
  /** Index of the model being edited; omit or -1 to add a new model. */
  model_index?: number;
  multimodal?: boolean;
  /** Custom HTTP headers required by gateways (merged into every probe). */
  headers?: Record<string, string>;
  /** Run the live reasoning-level probe (capability toggle is on). */
  probe_reasoning?: boolean;
  thinking_config?: ThinkingConfigData;
  /** Correlation id echoed back on the validation reply. */
  request_id?: string;
  /** Per-model sampling overrides stamped onto the probe backends. */
  temperature?: number;
  top_p?: number;
  top_k?: number;
  /** OpenAI-family wire protocol selected for this model. */
  protocol?: string;
  /** Capability nodes the user selected for probing ([] probes none). */
  capabilities?: string[];
}

export interface ClientUpdateSkills {
  type: "update_skills";
  enabled_skills: string[];
}

export interface ClientInstallSkill {
  type: "install_skill";
  name: string;
  content: string;
  file_path: string;
}

export interface ClientUninstallSkill {
  type: "uninstall_skill";
  name: string;
}

/** Read one skill's own text by name (bundled skills are not in the boot
 *  catalogue, so the plugin market asks for them per skill). */
export interface ClientGetSkillDetail {
  type: "get_skill_detail";
  name: string;
}

/** Read an installed plugin package's own README (the market detail page's
 *  About tab).  Answered once with `plugin_readme`. */
export interface ClientGetPluginReadme {
  type: "get_plugin_readme";
  name: string;
}

/** Read one file inside a skill's own directory (its `references/…` docs,
 *  templates, scripts).  `SKILL.md` is only the entry point of the package. */
export interface ClientGetSkillFile {
  type: "get_skill_file";
  name: string;
  path: string;
}

export interface ClientPluginConfigGet {
  type: "plugin_config_get";
  key: string;
}

export interface ClientPluginConfigSet {
  type: "plugin_config_set";
  key: string;
  value?: unknown;
}

export interface ServerPluginConfigLoaded {
  type: "plugin_config_loaded";
  key: string;
  value?: unknown;
}

export interface ServerPluginConfigSaved {
  type: "plugin_config_saved";
  key: string;
}

export interface ClientPluginAuthGet {
  type: "plugin_auth_get";
  name: string;
  refresh?: boolean;
}

export interface ClientPluginAuthSave {
  type: "plugin_auth_save";
  name: string;
  values: Record<string, string>;
  method_id?: string;
}

export interface ClientPluginAuthClear {
  type: "plugin_auth_clear";
  name: string;
}

export interface ClientPluginAuthLoginStart {
  type: "plugin_auth_login_start";
  name: string;
  method_id?: string;
  options?: Record<string, string>;
}

export interface ClientPluginAuthLoginPoll {
  type: "plugin_auth_login_poll";
  name: string;
  session_id: string;
}

export interface ClientPluginAuthLoginCancel {
  type: "plugin_auth_login_cancel";
  name: string;
  session_id: string;
}

export interface ServerPluginAuthLoaded {
  type: "plugin_auth_loaded";
  name: string;
  status: PluginAuthStatus;
}

export interface ServerPluginAuthSaved {
  type: "plugin_auth_saved";
  name: string;
  status: PluginAuthStatus;
}

export interface ServerPluginAuthCleared {
  type: "plugin_auth_cleared";
  name: string;
  status: PluginAuthStatus;
}

export interface ServerPluginAuthLoginState {
  type: "plugin_auth_login_state";
  name: string;
  session: PluginAuthLoginSession;
}

export interface ServerPluginAuthError {
  type: "plugin_auth_error";
  name: string;
  message: string;
}

export interface ServerPluginAuthRequired {
  type: "plugin_auth_required";
  name: string;
  display_name?: string;
  stage?: string;
  message?: string;
}

export interface ClientUpdateAgent {
  type: "update_agent";
  system_prompt?: string;
  specialty?: string;
  permission_mode?: string;
  max_turns?: number;
  sandbox_posture?: string;
}

export interface ClientSearch {
  type: "search";
  query: string;
  /** Client-incremented sequence; echoed back so stale responses are droppable. */
  seq: number;
}

export interface ClientRollbackLog {
  type: "rollback_log";
  session_id?: string;
}

export interface ClientRollbackCheckout {
  type: "rollback_checkout";
  session_id?: string;
  commit_hash: string;
}

export interface ClientEditMessage {
  type: "edit_message";
  message_index: number;
  new_content: string;
  session_id?: string;
}

export interface ClientDeleteMessage {
  type: "delete_message";
  message_index: number;
  /** Server message id of the target; preferred over message_index. */
  message_id?: string;
  session_id?: string;
}

export interface ClientDeleteSession {
  type: "delete_session";
  session_id: string;
}

export interface ClientClearAllSessions {
  type: "clear_all_sessions";
  request_id?: string;
}

export interface ClientExportSession {
  type: "export_session";
  session_id: string;
}

export interface ClientExportSessionsBatch {
  type: "export_sessions_batch";
  session_ids: string[];
}

export interface ClientExportData {
  type: "export_data";
  request_id?: string;
}

export interface ClientImportData {
  type: "import_data";
  zip_path: string;
  mode?: "overwrite" | "replace" | "skip";
  request_id?: string;
}

/** Ask for the data-center survey: files/bytes per category and module,
 *  observed directly on the data root. Answered once with `datacenter_survey`. */
export interface ClientDataCenterSurvey {
  type: "datacenter_survey";
}

/** Ask for one data-center module's records (registry id: alphanumerics +
 *  underscore). Answered once with `datacenter_rows`. */
export interface ClientDataCenterModule {
  type: "datacenter_module";
  module_id: string;
}

/** Ask for one session's read-only conversation trace. Omitting `turn`
 *  requests the overview; a turn index requests that turn's full messages.
 *  Answered once with `datacenter_trace`. */
export interface ClientDataCenterSession {
  type: "datacenter_session";
  session_id: string;
  turn?: number;
}

export interface ClientRenameSession {
  type: "rename_session";
  session_id: string;
  new_name: string;
}

export interface ClientArchiveSession {
  type: "archive_session";
  session_id: string;
}

export interface ClientUnarchiveSession {
  type: "unarchive_session";
  session_id: string;
}

export interface ClientListArchivedSessions {
  type: "list_archived_sessions";
}

export interface ClientListWorkspaces {
  type: "list_workspaces";
}

export interface ClientOpenWorkspace {
  type: "open_workspace";
  path: string;
  request_id?: string;
}

export interface ClientCloseWorkspace {
  type: "close_workspace";
  path: string;
  request_id?: string;
}

export interface ClientRemoveWorkspace {
  type: "remove_workspace";
  path: string;
}

export interface ClientUploadWorkspaceIcon {
  type: "upload_workspace_icon";
  path: string;
  /** Full data URL of the picked image (data:image/...;base64,...). */
  icon_data: string;
}

export interface ClientRenameWorkspace {
  type: "rename_workspace";
  path: string;
  name: string;
}

/** Per-workspace config (mirrors the backend .encre/config.json).
 *  null/absent key = reuse the global config for that key (3-layer:
 *  global -> workspace -> runtime). */
export interface WorkspaceConfig {
  /** Model ids this workspace may use; null/absent = reuse the global set. */
  models?: string[] | null;
  /** Persisted enable toggle for the model selection, independent of `models`
   *  so "enabled but nothing picked yet" survives a reload. */
  models_enabled?: boolean | null;
  /** Model last chosen in this workspace. Stored as an identity (not a flat
   *  index) so it survives provider edits and restarts; every conversation
   *  in the workspace resolves it to the same model. */
  active_model?: { model_id: string; backend_type: string; base_url: string } | null;
  /** Project-level system prompt; null/absent = inherit the global one. */
  system_prompt?: string | null;
  /** Default permission mode for new sessions in this workspace. */
  permission_mode?: string | null;
  /** Default sandbox confinement level for new sessions in this workspace. */
  sandbox_posture?: string | null;
  /** App-language override applied to this workspace's sessions. */
  language?: string | null;
  permissions?: Record<string, unknown> | null;
  mcp?: Record<string, unknown> | null;
}

export interface ClientGetWorkspaceConfig {
  type: "get_workspace_config";
  path: string;
}

export interface ClientSaveWorkspaceConfig {
  type: "save_workspace_config";
  path: string;
  /** Initial display name, used only when this save registers a new workspace. */
  name?: string;
  config: WorkspaceConfig;
}

export interface WorkspaceConfigResponse {
  type: "workspace_config";
  path: string;
  config: WorkspaceConfig;
}

export interface ThinkingConfigData {
  type: "enabled" | "disabled" | "adaptive";
  enabled?: boolean;
  level?: string;
  selectable?: boolean;
  budget_tokens?: number;
  min_tokens?: number;
  max_tokens?: number;
  budget_ratio?: number;
}

export interface ModelConfigMeta {
  name: string;
  model_id: string;
  backend_type: string;
  /** OpenAI-family wire protocol: "openai-responses" (default) or
   *  "openai-chat".  Empty/omitted = the backend family default. */
  protocol?: string;
  api_key: string;
  base_url: string;
  max_tokens: number;
  context_window: number;
  enabled: boolean;
  multimodal: boolean;
  /** Recorded probe result: "supported" | "unsupported" | "unknown". */
  multimodal_support?: "supported" | "unsupported" | "unknown";
  /** Reasoning levels VERIFIED live against the endpoint.  Empty = none
   *  accepted (thinking on/off only or unsupported). */
  reasoning_levels?: string[];
  /** Verified per-model capability verdicts ("supported" / "unsupported").
   *  Runtime capability gating reads this model-specific map. */
  capabilities?: Record<string, string>;
  thinking_config?: ThinkingConfigData;
}

/** A model row defined under a provider (credentials come from the provider). */
export interface ProviderModelMeta {
  name: string;
  model_id: string;
  /** Omitted when the catalog/user did not specify an output budget. */
  max_tokens?: number;
  context_window?: number;
  enabled: boolean;
  multimodal: boolean;
  multimodal_support?: "supported" | "unsupported" | "unknown";
  reasoning_levels?: string[];
  /** Verified per-model capability verdicts ("supported" / "unsupported").
   *  Models under the same provider can differ, so this is stored separately
   *  from the provider-level summary and drives that model's runtime gates.
   *  Includes the probe's derived `multimodal_input_pdf/audio/video` verdicts
   *  alongside the selectable nodes. */
  capabilities?: Record<string, string>;
  thinking_config?: ThinkingConfigData;
  /** Per-model sampling overrides (model sub-page).  Omitted = backend defaults. */
  temperature?: number;
  top_p?: number;
  top_k?: number;
  /** Digest of the validation probe this model passed.  Empty/omitted = never
   *  validated; a matching digest on the next save skips the re-probe. */
  validated_key?: string;
}

/** One service provider: credentials plus all custom models under it. */
export interface ProviderConfigMeta {
  backend_type: string;
  /** User-defined display name (custom providers only; must be unique). */
  name?: string;
  api_key: string;
  base_url: string;
  /** Custom HTTP headers sent with every request (OpenCode options.headers). */
  headers?: Record<string, string>;
  /** Provider-level OpenAI-family wire protocol ("openai-responses" |
   *  "openai-chat"); empty = backend family default. Every model under the
   *  provider shares this setting. */
  protocol?: string;
  /** Provider-level capability summary: product capability nodes supported
   *  by at least one model or manually declared. Absent = legacy unconfigured. */
  capabilities?: Record<string, string>;
  /** Provider master switch.  When false every model under this provider is
   *  treated as unavailable, without altering the individual model flags. */
  enabled?: boolean;
  /** Provider-level sampling overrides, read by configs that predate the
   *  per-model fields; every current config sets sampling per model instead. */
  temperature?: number;
  top_p?: number;
  top_k?: number;
  models: ProviderModelMeta[];
}

export interface ContextUsageBreakdown {
  context_window: number;
  system_prompt_tokens: number;
  messages_tokens: number;
  tools_tokens: {
    total: number;
    builtin: number;
    mcp: number;
    plugin: number;
    subagents: number;
  };
  skills_tokens: number;
  total_tokens: number;
  free_tokens?: number | null;
}

export interface ContextUsageEvent {
  type: "context_usage";
  context_tokens: number;
  context_window: number;
  session_id?: string;
  breakdown?: ContextUsageBreakdown | null;
}

export interface PromptCacheReportEvent {
  type: "prompt_cache";
  session_id?: string;
  turn: number;
  model: string;
  prompt_tokens_total: number;
  cache_read_tokens: number;
  cache_creation_tokens: number;
  hit_rate: number;
  prefix_hash: string;
  first_changed_index: number;
  first_changed_label: string;
  first_changed_section: string;
  first_changed_block_index: number;
  changed_kind: string;
  tools_changed: boolean;
  cache_invalidated: boolean;
  cache_boundary_breached: boolean;
  stable_segments: number;
  segment_count: number;
  total_bytes: number;
  cache_read_source: string;
  cache_write_source: string;
  cumulative_hit_rate: number;
  cumulative_requests: number;
  cumulative_prompt_tokens_total: number;
  cumulative_cache_read_tokens: number;
  cumulative_cache_creation_tokens: number;
  source_fields: string[];
}

export interface AgentStateSnapshot {
  task_stage: string;
  task_stage_history: Array<Record<string, unknown>>;
  working_set: Record<string, unknown>;
  turn_summaries: Array<Record<string, unknown>>;
  delegate_history: Array<Record<string, unknown>>;
  stuck_events: Array<Record<string, unknown>>;
  tool_semantics: Record<string, unknown>;
  mode?: "general" | "workspace" | "automation";
}

export interface AgentStateEvent {
  type: "agent_state";
  state: AgentStateSnapshot;
  session_id?: string;
}

export interface MCPServerConfig {
  /** Server name (used as key in mcpServers map). */
  name: string;
  /** Transport type: "stdio" or "http". */
  type: "stdio" | "http";
  /** Executable command (stdio only). */
  command?: string;
  /** Command arguments (stdio only). */
  args?: string[];
  /** Remote URL (http only). */
  url?: string;
  /** HTTP headers (http only). */
  headers?: Record<string, string>;
  /** Environment variables (stdio only). */
  env?: Record<string, string>;
  /** Working directory (stdio only). */
  cwd?: string;
  /** Request timeout in seconds (http only, default 60). */
  timeout?: number;
  /** Disabled flag (default false). */
  disabled?: boolean;
  /** Origin: "user" (default) or "model" (created by manage tool). */
  source?: string;
}

export interface SubAgentConfig {
  name: string;
  description: string;
  system_prompt: string;
  /** Execution model: flat index into `modelConfigs` (defaults to the active one). */
  model_index?: number;
  /** Permission mode: "default" (manual) | "auto" | "bypass" | "custom". */
  permission_mode?: string;
  hidden?: boolean;
  /** Origin: "user" (default) or "model" (created by manage tool). */
  source?: string;
}

export interface SkillInfo {
  name: string;
  description: string;
  aliases: string[];
  source: string;
  body: string;
  argument_hint: string;
  allowed_tools: string[] | null;
  when_to_use: string;
  context: string;
  model: string | null;
  disable_model_invocation: boolean;
  user_invocable: boolean;
  license: string;
  compatibility: string;
  metadata: Record<string, string>;
}

export interface ClientUpdateSkill {
  type: "update_skill";
  name: string;
  content: string;
}

export interface ModelsList {
  type: "models_list";
  models: string[];
}

export interface WorkspaceEntry {
  id: string;
  path: string;
  name: string;
  opened_at: number;
  created_at?: number;
  /** PNG data URL of the workspace icon (uploaded or generated). */
  icon_data?: string;
  session_count?: number;
}

export interface WorkspaceOpened {
  type: "workspace_opened";
  path: string;
  name: string;
  id?: string;
  workspaces: WorkspaceEntry[];
}

export interface WorkspacesList {
  type: "workspaces_list";
  workspaces: WorkspaceEntry[];
}

export interface WorkspaceRemoved {
  type: "workspace_removed";
  path: string;
  workspaces: WorkspaceEntry[];
}

/** Structured routing origin of a message (aligns with Hermes SessionSource).
 *
 *  Carried on sessions that originated from a platform adapter (Telegram,
 *  Discord, ...); undefined for desktop/normal sessions.  The frontend renders
 *  a platform badge from it when present.  Mirrors the wire shape of
 *  ``encre.gateway.session.SessionSource.to_dict()``.
 */
export interface SessionSource {
  platform: string;
  chat_id: string;
  chat_type: "dm" | "group" | "channel" | "thread" | "forum";
  chat_name?: string | null;
  user_id?: string | null;
  user_name?: string | null;
  thread_id?: string | null;
  chat_topic?: string | null;
  user_id_alt?: string;
  chat_id_alt?: string;
  scope_id?: string;
}

export type SessionState = "idle" | "running" | "awaiting_approval" | "permission" | "done";

export interface SessionEntryData {
  session_id: string;
  created_at: number;
  last_active: number;
  state: SessionState;
  preview?: string;
  name?: string;
  channel?: string;
  /** Structured platform origin of an adapter-sourced session. Undefined for
   *  desktop/normal sessions; populated for adapter-sourced sessions. Falls
   *  back to ``channel`` when absent. */
  source?: SessionSource;
  message_count?: number;
  metadata?: Record<string, unknown>;
}

export interface SessionsList {
  type: "sessions_list";
  sessions: SessionEntryData[];
  /** Snapshot mode, used to reject a response that arrived after a mode switch. */
  channel?: "normal" | "workspace";
}

export interface SessionsAll {
  type: "sessions_all";
  normal: SessionEntryData[];
  workspace: SessionEntryData[];
}

export interface ArchivedSessionsList {
  type: "archived_sessions_list";
  sessions: SessionEntryData[];
}

export interface ConfigData {
  type: "config_data";
  config: Record<string, unknown>;
}

/**
 * Incremental config update: the same payload shape as `ConfigData.config`,
 * but carrying ONLY the top-level fields that changed since the last
 * snapshot.  Applied through the same config applier as `config_data`, so
 * consumers never need to distinguish a full snapshot from a patch.
 */
export interface ConfigPatch {
  type: "config_patch";
  config: Record<string, unknown>;
}

/**
 * Reply to a dedicated `get_session_files_dir` request: the absolute
 * per-session files directory, addressed to the session the renderer asked
 * about — no config-snapshot layers in between that could drop it.
 */
export interface SessionFilesDirEvent {
  type: "session_files_dir";
  session_id: string;
  path: string;
}

/** One member in a session's persistent Team record. */
export interface TeamRecordMember {
  session_id?: string;
  role?: string;
  prompt?: string;
  status?: string;
  result?: string;
  created_at?: string;
  updated_at?: string;
}

/** The canonical persistent Team record owned by the Team runtime. */
export interface TeamRecord {
  id?: string;
  parent_session_id?: string;
  workspace?: string;
  leader_role?: string;
  leader_session_id?: string;
  started?: boolean;
  created_at?: string;
  updated_at?: string;
  last_task?: string;
  last_status?: string;
  members?: TeamRecordMember[];
}

/** Reply to a `get_team` request, keyed by the session asked about. */
export interface TeamStateEvent {
  type: "team_state";
  session_id: string;
  team: TeamRecord | null;
}

/** One live or persisted sub-agent execution in the task center. */
export interface AgentTaskAgent {
  session_id: string;
  name: string;
  role: string;
  status: string;
  parent_session_id: string;
  team_id: string;
  workspace: string;
  kind: "subagent" | "member" | "leader";
  updated_at?: string;
}

/** One shared Team task-board item in the task center. */
export interface AgentTaskItem {
  id: string;
  subject: string;
  description: string;
  status: string;
  assignee: string;
  created_by: string;
  blocked_by: string[];
  result: string;
  team_id: string;
  parent_session_id: string;
  workspace: string;
  created_at: string;
  updated_at: string;
}

/** Cross-session snapshot pushed by `get_agent_tasks`. */
export interface AgentTasksEvent {
  type: "agent_tasks";
  agents: AgentTaskAgent[];
  tasks: AgentTaskItem[];
}

export interface ModelsUpdated {
  type: "models_updated";
  models: ModelConfigMeta[];
  providers?: ProviderConfigMeta[];
  active_model_index: number;
}

export interface ModelsFetched {
  type: "models_fetched";
  models: string[];
}

export interface ModelValidated {
  type: "model_validated";
  backend_type?: string;
  model_id?: string;
  /** Recorded probe result: "supported" | "unsupported" | "unknown". */
  multimodal_support?: string;
  /** Reasoning levels verified live against the endpoint. */
  reasoning_levels?: string[];
  /** Verified per-endpoint capability map (incl. "reasoning"). */
  capabilities?: Record<string, string>;
  /** Context window resolved by the backend during validation. */
  context_window?: number;
}

export interface ModelValidationError {
  type: "model_validation_error";
  message: string;
}

export interface SkillsUpdated {
  type: "skills_updated";
  enabled_skills: string[];
  available_skills: SkillInfo[];
}

export interface SkillsList {
  type: "skills_list";
  skills: SkillInfo[];
}

/** Reply to `get_skill_detail`: the skill's own fields, or `error`. */
export interface SkillDetail {
  type: "skill_detail";
  name: string;
  description?: string;
  when_to_use?: string;
  argument_hint?: string;
  source?: string;
  license?: string;
  compatibility?: string;
  /** The skill's other files, relative to its directory — what `get_skill_file`
   *  reads.  Empty when the package ships nothing besides `SKILL.md`. */
  files?: string[];
  body?: string;
  error?: string;
}

/** Reply to `get_plugin_readme`: the package's root README text.  An empty
 *  body means the package ships none — the About tab shows a quiet note. */
export interface PluginReadme {
  type: "plugin_readme";
  name: string;
  body: string;
  error?: string;
}

/** Reply to `get_skill_file`: one file of a skill package, or `error`. */
export interface SkillFile {
  type: "skill_file";
  name: string;
  path: string;
  content?: string;
  error?: string;
}

export interface SkillInstalled {
  type: "skill_installed";
  name: string;
  available_skills: SkillInfo[];
}

export interface SkillInstallError {
  type: "skill_install_error";
  name: string;
  message: string;
}

export interface SkillUninstalled {
  type: "skill_uninstalled";
  name: string;
  available_skills: SkillInfo[];
}

export interface RollbackLogEvent {
  type: "rollback_log";
  session_id: string;
  commits: RollbackCommitEntry[];
}

export interface RollbackCommitEntry {
  hash: string;
  parent: string | null;
  timestamp: number;
  turn_count: number;
  message: string;
}

export interface RollbackCheckoutEvent {
  type: "rollback_checkout";
  session_id: string;
  commit_hash: string;
  messages: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>;
  turn_count: number;
  plan_items?: PlanItem[];
  artifacts?: any[];
  references?: ReferenceItem[];
  user_input?: string;
}

export interface MessagesUpdated {
  type: "messages_updated";
  session_id: string;
  commit_hash: string;
  messages: Array<{ role: string; content: string | Array<{ type: string; text: string }>; tool_calls?: any[]; reasoning_content?: string }>;
  plan_items?: PlanItem[];
  artifacts?: any[];
  references?: ReferenceItem[];
}

export interface SessionDeleted {
  type: "session_deleted";
  session_id: string;
}

export interface SessionExported {
  type: "session_exported";
  session_id: string;
  markdown: string;
  filename: string;
}

export interface SessionsExportedZip {
  type: "sessions_exported_zip";
  zip_base64: string;
  filename: string;
}

export interface DataExportedZip {
  type: "data_exported_zip";
  zip_path: string;
  filename: string;
  request_id?: string;
}

export interface DataExportProgress {
  type: "data_export_progress";
  done: number;
  total: number;
  percent: number;
  file?: string;
}

export interface DataImportProgress {
  type: "data_import_progress";
  done: number;
  total: number;
  percent: number;
  file?: string;
}

export interface DataImportDone {
  type: "data_import_done";
  files: number;
  restored: number;
  skipped: number;
  overwritten: number;
  kept: number;
}

/** Reply to `datacenter_survey`: the per-category/per-module statistics, or
 *  `null` survey + non-empty `error` when the scan failed. */
export interface DataCenterSurveyEvent {
  type: "datacenter_survey";
  survey: SurveyPayload | null;
  error: string;
}

/** Reply to `datacenter_module`: one module's records (`id` echoes the
 *  requested module), or `null` data + non-empty `error` on rejection. */
export interface DataCenterRowsEvent {
  type: "datacenter_rows";
  module_id: string;
  data: (ModuleRows & { id: string }) | null;
  error: string;
}

/** Reply to `datacenter_session`: one session's trace overview or turn
 *  detail, or `null` data + non-empty `error` on rejection. */
export interface DataCenterTraceEvent {
  type: "datacenter_trace";
  session_id: string;
  data: SessionTracePayload | null;
  error: string;
}

/** Ask for the Firmiana self-evolution status snapshot. Answered once with
 *  `firmiana_status`. */
export interface ClientFirmianaStatus {
  type: "firmiana_status";
}

/** Apply the user's veto over one self-evolution decision: `task_id`
 *  targets a pending/landed arbitration task, `entry_id` vetoes one memory
 *  node directly. Answered once with `firmiana_veto`. */
export interface ClientFirmianaVeto {
  type: "firmiana_veto";
  task_id?: string;
  entry_id?: string;
  reason?: string;
}

/** Grant or revoke one Firmiana capability scope (user authorization). */
export interface ClientFirmianaAuthorize {
  type: "firmiana_authorize";
  scope: string;
  granted: boolean;
  reason?: string;
}

/** Wake Firmiana: organize memory and queue a reflection pass. */
export interface ClientFirmianaWake {
  type: "firmiana_wake";
  reason?: string;
  source?: string;
  session_id?: string;
}

/** Update Firmiana's conversation style and proactivity. */
export interface ClientFirmianaProfile {
  type: "firmiana_profile";
  style?: string;
  proactivity?: string;
}

/** Mutate Firmiana's long-running goals / responsibilities from the desktop panel. */
export interface ClientFirmianaGoal {
  type: "firmiana_goal";
  op: string;
  goal_id?: string;
  title?: string;
  detail?: string;
  next_step?: string;
  progress?: number;
  due_at?: number | null;
  note?: string;
  status?: string;
}

/** List or control Firmiana's scheduled tasks from the desktop panel. */
export interface ClientFirmianaTask {
  type: "firmiana_task";
  op?: "list" | "pause" | "resume" | "cancel";
  job_id?: string;
}

/** Manage Firmiana's content subscriptions from the desktop panel. */
export interface ClientFirmianaWatch {
  type: "firmiana_watch";
  op?: "list" | "templates" | "add" | "remove" | "check" | "updates";
  watcher_id?: string;
  template_id?: string;
  kind?: string;
  target?: string;
  category?: string;
  name?: string;
  params?: Record<string, unknown>;
  interval?: number | string | null;
  notify_policy?: string;
  limit?: number | string | null;
}

/** One thumbs-up/down rating for an assistant turn, fed to self-evolution. */
/** Ask the server to run one Office plugin tool (`document`, `spreadsheet`,
 *  `presentation`) against a file on disk.  The viewer's editing commands are
 *  thin clients of those three tools; the server answers with
 *  `document_edit_result` echoing `request_id`. */
export interface ClientDocumentEdit {
  type: "document_edit";
  request_id: string;
  tool: "document" | "spreadsheet" | "presentation";
  action: string;
  file_path: string;
  params?: Record<string, unknown>;
  /** Optional prompt for the agent's live chat feed (the viewer's own edit
   *  buttons are otherwise invisible in the transcript). */
  session_id?: string;
  prompt?: string;
}

export interface ClientMessageFeedback {
  type: "message_feedback";
  session_id: string;
  message_id: string;
  rating: "up" | "down";
  prompt?: string;
  content?: string;
}

/** Server confirmation for one `message_feedback` rating.  `recorded` is the
 *  durable-ledger truth: the renderer reports success only when it is true,
 *  and reverts the optimistic button state when it is not. */
export interface ServerMessageFeedback {
  type: "message_feedback";
  ok?: boolean;
  error?: string;
  result?: {
    recorded?: boolean;
    queued?: boolean;
    task_id?: string;
    feedback_key?: string;
    message_id?: string;
    rating?: string;
    error?: string;
  } | null;
}

/** Read or change the Firmiana authorization package: `get` snapshots it,
/** One pending arbitration decision from the `firmiana_status` snapshot; its
 *  `task_id` is the handle an `firmiana_veto` aims at. */
export interface FirmianaPendingTask {
  task_id: string;
  kind: string;
  status: string;
  created_at: number;
  attempts: number;
  subject: Record<string, unknown>;
}

/** Reply to `firmiana_status`: the self-evolution snapshot (engine liveness,
 *  Firmiana governor heartbeat and work log, queued duties, pending arbitration
 *  tasks), or `null` status + non-empty `error` when the engine is not
 *  running. */
export interface FirmianaScopeState {
  scope: string;
  granted: boolean;
  description: string;
}

export interface FirmianaAuthoritySnapshot {
  scopes?: FirmianaScopeState[];
  grants?: Record<string, boolean>;
  audit?: Record<string, unknown>[];
}

/** Firmiana behavior profile (display name is fixed by the product). */
export interface FirmianaProfile {
  name: string;
  style: "balanced" | "concise" | "warm" | "direct";
  proactivity: "quiet" | "balanced" | "active";
  updated_at?: number;
}

/** One Firmiana-origin scheduled task. */
export interface FirmianaTask {
  id: string;
  name: string;
  prompt?: string;
  cron?: string;
  fire_at?: number | null;
  state?: string;
  suspended?: boolean;
  created_at?: number | null;
  last_fired?: number | null;
  last_result?: string;
  goal_id?: string;
  recurring?: boolean;
}

/** One actionable row of the "what needs me now" digest. */
export interface FirmianaBriefingItem {
  kind: string;
  priority?: number;
  title: string;
  detail?: string;
  goal_id?: string;
  job_id?: string;
  watcher_id?: string;
  url?: string;
  due_at?: number | null;
  ts?: number | string | null;
}

export interface FirmianaBriefing {
  generated_at?: number;
  items: FirmianaBriefingItem[];
  summary?: Record<string, number>;
  activity?: FirmianaActivityItem[];
}

/** One long-running goal / responsibility tracked by Firmiana. */
export interface FirmianaGoal {
  id: string;
  title: string;
  detail: string;
  status: "active" | "paused" | "done" | "dropped";
  progress: number;
  next_step: string;
  due_at: number | null;
  created_at: number;
  updated_at: number;
  last_note?: string;
  completed_at?: number;
  job_ids?: string[];
}

/** One entry in Firmiana's unified real-activity trail. */
export interface FirmianaActivityItem {
  ts: number;
  kind: string;
  title?: string;
  detail?: string;
  goal_id?: string;
  job_id?: string;
  metadata?: Record<string, unknown>;
}

/** One content subscription (watcher) owned by Firmiana's watch interface. */
export interface FirmianaWatch {
  id: string;
  kind: string;
  target: string;
  params?: Record<string, unknown>;
  name: string;
  interval?: number;
  notify_policy?: string;
  last_success?: number;
  last_error?: string;
  failures?: number;
  provider_available?: boolean;
  provider_source?: string;
  template_id?: string;
}

/** One recent detected change for a watched source. */
export interface FirmianaWatchUpdate {
  watcher_id: string;
  name: string;
  target: string;
  kind: string;
  at: number;
  summary: string;
}

/** One ready-made subscription template exposed by a watch provider. */
export interface FirmianaWatchTemplate {
  id: string;
  kind: string;
  label: string;
  description?: string;
  category?: string;
  target?: string;
  target_label?: string;
  params?: Record<string, unknown>;
  interval?: number;
  notify_policy?: string;
  tags?: string[];
}

export interface FirmianaStatusEvent {
  type: "firmiana_status";
  status: {
    engine?: Record<string, unknown>;
    governor?: {
      running?: boolean;
      live_loops?: number;
      tick_seconds?: number | null;
      today?: string;
      autonomy_runs_today?: number;
      runs?: FirmianaRunRecord[];
    } & Record<string, unknown>;
    authority?: FirmianaAuthoritySnapshot;
    pending_tasks?: FirmianaPendingTask[];
    control_requests?: Record<string, unknown>[];
    profile?: FirmianaProfile;
    goals?: FirmianaGoal[];
    goal_summary?: Record<string, number>;
    tasks?: FirmianaTask[];
    task_summary?: Record<string, number>;
    watches?: FirmianaWatch[];
    watch_updates?: FirmianaWatchUpdate[];
    briefing?: FirmianaBriefing;
    activity?: FirmianaActivityItem[];
  } | null;
  error: string;
}

export interface FirmianaWatchEvent {
  type: "firmiana_watch";
  result: {
    ok?: boolean;
    status?: string;
    watcher_id?: string;
    kind?: string;
    target?: string;
    name?: string;
    template_id?: string;
    notify_policy?: string;
    error?: string;
    watchers?: FirmianaWatch[];
    updates?: FirmianaWatchUpdate[];
    templates?: FirmianaWatchTemplate[];
    results?: Array<{ id: string; status: string; error?: string }>;
  } | null;
  error: string;
}

export interface FirmianaTaskEvent {
  type: "firmiana_task";
  result: {
    ok?: boolean;
    task?: FirmianaTask;
    tasks?: FirmianaTask[];
    summary?: Record<string, number>;
  } | null;
  error: string;
}

export interface FirmianaProfileEvent {
  type: "firmiana_profile";
  result: { ok?: boolean; profile?: FirmianaProfile } | null;
  error: string;
}

export interface FirmianaGoalEvent {
  type: "firmiana_goal";
  result: {
    ok?: boolean;
    goal?: FirmianaGoal;
    goals?: FirmianaGoal[];
    summary?: Record<string, number>;
  } | null;
  error: string;
}

export interface FirmianaAuthorizeEvent {
  type: "firmiana_authorize";
  result: {
    ok?: boolean;
    scope?: string;
    granted?: boolean;
    grants?: Record<string, boolean>;
    scopes?: FirmianaScopeState[];
    audit?: Record<string, unknown>[];
  } | null;
  error: string;
}

export interface FirmianaWakeEvent {
  type: "firmiana_wake";
  result: {
    ok?: boolean;
    woke?: boolean;
    reason?: string;
    source?: string;
    memory?: Record<string, unknown>;
    curated?: Record<string, unknown>;
    queued?: Record<string, unknown>;
    at?: number;
    error?: string;
  } | null;
  error: string;
}

/** One row of the Firmiana work log (what a self-run actually did). */
export interface FirmianaRunRecord {
  at?: number;
  kind?: string;
  reason?: string;
  status?: string;
  session_id?: string;
  skill_id?: string;
  maintenance?: Record<string, number>;
  arbitration?: Record<string, number>;
}

/** Reply to `firmiana_veto`: the veto outcome (ok/stage/restored/archived/
 *  detail), or `null` result + non-empty `error` on rejection. */
export interface FirmianaVetoEvent {
  type: "firmiana_veto";
  result: { ok?: boolean; stage?: string; restored?: string[]; archived?: string[]; detail?: string } | null;
  error: string;
}

export interface SessionRenamed {
  type: "session_renamed";
  session_id: string;
  new_name: string;
}

export interface AgentUpdated {
  type: "agent_updated";
  config: Record<string, unknown>;
}

export interface WorkspaceClosed {
  type: "workspace_closed";
}

export interface MemoryEntry {
  name: string;
  path: string;
  size: number;
  modified: number;
  preview: string;
  title?: string;
  tags?: string[];
  type?: string;
}

export interface MemoryList {
  type: "memory_list";
  entries: MemoryEntry[];
}

export interface ClientGetMemoryList {
  type: "get_memory_list";
}

export interface ClientGetMemoryDetail {
  type: "get_memory_detail";
  path: string;
}

/** One node of the memory relationship graph. */
export interface MemoryGraphNode {
  id: string;
  type: string;
  title: string;
  preview: string;
  confidence: number;
  uses: number;
  updated: number;
  weakened: boolean;
  skill_candidate: boolean;
}

/** One typed edge of the memory relationship graph. */
export interface MemoryGraphEdge {
  from: string;
  to: string;
  relation: string;
  weight: number;
}

export interface MemoryGraph {
  type: "memory_graph";
  graph: { nodes: MemoryGraphNode[]; edges: MemoryGraphEdge[] };
}

export interface ClientGetMemoryGraph {
  type: "get_memory_graph";
}

export interface ClientListGlobalRules {
  type: "list_global_rules";
}

export interface ClientListModeHooks {
  type: "list_mode_hooks";
  scope?: string;
}

export interface ClientSaveModeHook {
  type: "save_mode_hook";
  scope: string;
  hook: Partial<ModeHookEntry> & { command: string; event_type: string };
}

export interface ClientDeleteModeHook {
  type: "delete_mode_hook";
  scope: string;
  hook_id: string;
}

/** Save one hook inside a single workspace's bucket. */
export interface ClientSaveWorkspaceHook {
  type: "save_workspace_hook";
  workspace: string;
  hook: Partial<ModeHookEntry> & { command: string; event_type: string };
}

/** Delete one hook from a single workspace's bucket. */
export interface ClientDeleteWorkspaceHook {
  type: "delete_workspace_hook";
  workspace: string;
  hook_id: string;
}

/** Add, enable/disable or remove a whole workspace bucket. */
export interface ClientUpdateWorkspaceHooks {
  type: "update_workspace_hooks";
  workspace: string;
  enabled?: boolean;
  remove?: boolean;
}

export interface ClientGetProfile {
  type: "get_profile";
}

export interface MemoryDetailEvent {
  type: "memory_detail";
  path: string;
  content: string;
  error?: string;
}

// ── Self-evolution surface ──────────────────────────────────────────────────

/** One mirrored live evolution event (autonomy_run / arbitration_verdict /
 *  memory_candidate), pushed to every renderer.  The request/response plane
 *  for evolution data stays on the admin HTTP channel (/evolution/*), which
 *  the settings panel already uses -- WS carries only this live push. */
export interface EvolutionEventFrame {
  type: "evolution_event";
  kind: string;
  session_id: string;
  payload: Record<string, any> | null;
}

/** Bounded in-state log of recent evolution events (drives the live
 *  refresh of the work log editor while it is open). */
export interface EvolutionEventRecord {
  kind: string;
  session_id: string;
  payload: Record<string, any> | null;
  ts: number;
}

// ── Firmiana proactive surface ───────────────────────────────────────────────────

/** One proactive Firmiana message pushed by the backend from a background Firmiana
 *  session.  Flat JSON payload.  The frame is rendered exactly like an
 *  ordinary assistant message for its own conversation; ``session_id`` is that
 *  conversation, so the usual session-scope rules apply unchanged. */
export interface FirmianaMessageFrame {
  type: "firmiana_message";
  session_id: string;
  text: string;
  /** uncertainty_check | memory_followup | conversation | system */
  kind: string;
  evidence?: Record<string, any> | null;
  ts?: number;
}

export interface GlobalRulesList {
  type: "global_rules_list";
  rules: GlobalRuleEntry[];
}

export interface GlobalRuleEntry {
  name: string;
  path: string;
  size: number;
  modified: number;
  /** Plugin package that contributes this rule (rules are plugin-only). */
  plugin?: string;
  description?: string;
}

/** Hook scopes the settings page can manage.  ``idle`` is internal and
 *  deliberately absent — it reuses whatever ``general`` holds.  Every other
 *  mode owns its own bucket, workspace included. */
export type ModeHookScope = "general" | "workspace" | "automation";

/** Where a project hook lives on disk, so an edit rewrites that exact group. */
export interface ModeHookSource {
  file: string;
  event: string;
  matcher: string;
}

/** One editable hook entry in the unified, mode-scoped store. */
export interface ModeHookEntry {
  id: string;
  event_type: string;
  matcher: string;
  hook_type: string;
  command: string;
  timeout_ms: number;
  enabled: boolean;
  name: string;
  /** Present on workspace entries (they come from the project's own files). */
  source?: ModeHookSource;
  /** Edit only: the source the entry had before this edit, so it can be moved. */
  previous_source?: ModeHookSource;
  /** Edit only: the command the entry had before this edit, used to find it on disk. */
  previous_command?: string;
}

export interface ModeHooksList {
  type: "mode_hooks_list";
  scopes: string[];
  hooks: Record<string, ModeHookEntry[]>;
  /** Work-mode buckets: one row per configured workspace. */
  workspaces?: ModeHookWorkspace[];
}

/** One workspace as the work-mode list shows it: a bucket plus its files. */
export interface ModeHookWorkspace {
  /** Absolute workspace path — the bucket key. */
  path: string;
  /** Folder name, used as the row title. */
  name: string;
  /** Bucket master switch, like a provider's master switch. */
  enabled: boolean;
  /** Hooks configured in the app for this workspace. */
  hooks: ModeHookEntry[];
  /** Hooks the project declares in its own files (read-only here). */
  project_hooks?: ModeHookEntry[];
  /** The file new project hooks land in. */
  hook_file?: string;
  /** True for the project this connection currently has open. */
  current?: boolean;
  /** False when the row is the open project and has no stored bucket yet. */
  exists?: boolean;
}

export interface ProfileData {
  name: string;
  language_preference: string;
  timezone: string;
  expertise_level: string;
  domain: string;
  formality: string;
  detail_preference: string;
  tone: string;
  response_style: string;
  preferred_languages: string[];
  preferred_frameworks: string[];
  skill_levels: Record<string, string>;
  os: string;
  editor: string;
  testing_preference: string;
  learning_style: string;
  typical_session_length: string;
  common_goals: string[];
  error_tolerance: string;
  confidence: Record<string, number>;
  schema_version: number;
  last_updated: number;
  update_count: number;
  summary: string;
}

export interface ProfileMessage {
  type: "profile_data";
  profile: ProfileData;
}

export interface GitignoreContentEvent {
  type: "gitignore_content";
  path: string;
  content: string;
}

export interface LibraryTreeEvent {
  type: "library_tree";
  nodes: LibraryNode[];
}

export interface LibraryContentEvent {
  type: "library_content";
  id: string;
  content: string;
}

export interface LibraryErrorEvent {
  type: "library_error";
  message: string;
}

export interface PermissionRequest {
  type: "permission_request";
  tool_name: string;
  reason: string;
  /** True when the tool requested a one-shot sandbox escalation. */
  escalation?: boolean;
  /** The model's stated reason for the sandbox escalation. */
  justification?: string;
  session_id?: string;
}

export interface PermissionPolicy {
  value: "allow" | "deny" | "ask" | "default";
  source?: "user" | "project" | "session" | "cli" | "hook" | "default";
}

export interface PermissionPolicies {
  tools: Record<string, PermissionPolicy>;
  capabilities: Record<string, PermissionPolicy>;
}

export interface EngineInstallRequestEvent {
  type: "engine_install_request";
  request_id: string;
  engine: string;
  title: string;
  body: string;
  hint?: string;
  options?: Array<{
    id: string;
    label: string;
    description?: string;
    kind?: "primary" | "secondary" | "danger";
  }>;
}

export interface EngineInstallProgressEvent {
  type: "engine_install_progress";
  request_id: string;
  pct: number;
  message: string;
  sub_message?: string;
  indeterminate?: boolean;
  status?: "running" | "success" | "fail" | "cancelled";
  message_code?: string;
  message_args?: Record<string, string>;
  sub_message_code?: string;
  sub_message_args?: Record<string, string>;
}

export interface EngineInstallResponseAck {
  type: "engine_install_response_ack";
  request_id: string;
  choice: string;
  resolved: boolean;
}

export interface ReferencesUpdateEvent {
  type: "references_update";
  references: import("./types.js").ReferenceItem[];
  session_id?: string;
}

export interface BranchMeta {
  id: string;
  parent_branch_id: string | null;
  fork_point_message_id: string | null;
  created_at: number;
  messages_count: number;
  tokens: { input: number; output: number; total: number };
}

export interface BranchUpdated {
  type: "branch_updated";
  session_id: string;
  active_branch_id: string;
  branches: BranchMeta[];
  messages?: Message[];
}

export interface BranchRolledBack {
  type: "branch_rolled_back";
  session_id: string;
  branch_id: string;
  removed_message_ids: string[];
}

export interface ClientGetProfile {
  type: "get_profile";
}

export interface ClientRespondPermission {
  type: "respond_permission";
  tool_name: string;
  decision: boolean;
  /** When true, persist the approval for the rest of the session ("always allow"). */
  remember?: boolean;
}

/** User decision on a pending third-party plugin (dynamic authorisation). */
export interface ClientPluginConfirm {
  type: "plugin_confirm";
  name: string;
  approved: boolean;
}

/** Flip one capability switch of an installed plugin (settings page):
 *  ``kind`` — "skill" | "tool" | "mcp" | "surface" | "resource" | "ui";
 *  ``key`` — the skill/tool/connector name or the grant id. */
export interface ClientPluginConfigure {
  type: "plugin_configure";
  name: string;
  kind: string;
  key: string;
  enabled: boolean;
}

export interface ClientRespondTakeover {
  type: "respond_takeover";
  decision: boolean;
}

export interface ClientRespondQuestion {
  type: "respond_question";
  tool_call_id: string;
  /** One string for a single question, or one entry per question (ask order) for a batched ask. */
  answers: string | string[];
}

/** How a goal/spec mode is driven after the backend confirms it.
 *  "file" — the approved goal/spec checklist drives; the mode may end with
 *  its goal.  "auto" — every clean turn end re-sends `prompt` as a forced
 *  round; the loop never stops on its own until `max_rounds` rounds ran. */
export interface SlashDriveConfig {
  kind: "file" | "auto";
  prompt?: string;
  max_rounds?: number;
  rounds?: number;
}

export interface ClientSetMode {
  type: "set_mode";
  session_id?: string;
  mode: string; // "goal" | "spec" | ""
  /** Goal mode editor: overwrites the goal drive sentence when mode=goal. */
  prompt?: string;
}

/** Pause/resume the goal/spec drive state machine for one session.  A pause
 *  stops the turn already running (the backend cancels it and holds the
 *  queue) and keeps the backend from pushing the NEXT automatic round.
 *  Persisted with the session, so a session switch restores the exact run
 *  state. */
export interface ClientSetModeRunState {
  type: "mode_run_state";
  session_id?: string;
  paused: boolean;
}

export interface ClientSetCdpUrl {
  type: "browser_cdp_url";
  url: string;
  session_id?: string;
}

export interface ClientRetry {
  type: "retry";
  branch_id: string;
  user_message_index: number;
  mode?: "normal" | "detailed" | "concise";
  session_id?: string;
}

export interface ClientSwitchBranch {
  type: "switch_branch";
  branch_id: string;
  session_id: string;
}

export interface ClientRollback {
  type: "rollback";
  branch_id: string;
  message_id: string;
  /** Required in practice: the backend treats it as optional and silently
   *  binds an omitted one to the connection's LAST session, so with two
   *  sessions open the rollback lands in the wrong conversation. */
  session_id?: string;
}

// ── Attachment ────────────────────────────────────────────────────────────

/** An attachment (file/folder) attached to a composer message. */
export interface AttachmentMeta {
  name: string;
  path: string;
  content: string;
  mime_type: string;
  size: number;
  is_binary: boolean;
}

// ── App State ─────────────────────────────────────────────────────────────

export interface TimelineSegment {
  kind: "thinking" | "text" | "tool";
  toolId?: string;
  text?: string;  // accumulated text content for text segments
}

/** A single chat message (user or assistant) with its timeline segments. */
export interface Message {
  id: string;
  /** ``notice`` is a structural inline record (compaction); it is never a
   *  user turn boundary and never opens a new assistant round. */
  role: "user" | "assistant" | "system" | "notice";
  content: string;
  thinking?: string;
  thinkingElapsed?: number;  // duration in seconds
  isStreaming: boolean;
  toolCalls: ToolCallState[];
  segments: TimelineSegment[];
  timestamp: number;
  hasError?: boolean;
  /** Turn status card data — populated from backend events. */
  errorMessage?: string;
  errorCode?: string;
  errorCategory?: string;
  interruptedReason?: string;
  turnStatusText?: string;  // e.g. "task finished" from backend
  cancelledText?: string;   // set when user presses stop button (reason="cancelled")
  /** 1-based index of the REAL user turn this message belongs to.  A whole
   *  auto-driven run (goal/spec state machine) shares one turn: its later
   *  rounds are the same round continued, not new user input. */
  userTurn?: number;
  mode?: string;  // "goal" | "spec" | "terminal" | "task_divider" for user messages; "compact" for notice records
  /** Compact notice payload: before/after token + message counts. */
  compactStats?: { oldTokens: number; newTokens: number; oldCount: number; newCount: number };
  /** Compaction placement: server anchor message id plus the owning assistant
   *  message / canonical segment boundary when compaction consumed content
   *  inside one assistant message (post-tool compaction). */
  anchorId?: string;
  anchorMessageId?: string;
  anchorSegmentIndex?: number;
  taskIndex?: number;   // parallel sub-agent: 0-based task ordinal (task_divider only)
  taskName?: string;    // parallel sub-agent: task label / agent name (task_divider only)
  taskStatus?: string;  // parallel sub-agent: "running" | "done" | "error" (task_divider only)
  fileRefs?: { name: string; size: number; icon: string; path?: string; mime_type?: string }[];
  tokenUsage?: TurnTokenUsage;
  _index?: number;
  serverId?: string;  // server-side message ID (for retry matching)
  /** Local thumbs rating the user clicked for this assistant turn. */
  feedback?: "up" | "down";
  parentId?: string;
  /** Optimistic bubble the renderer already painted for a prompt that is still
   *  waiting in the backend queue (Firmiana shows a message the moment it is sent).
   *  `queued_run_started` adopts that bubble instead of adding a duplicate. */
  pendingEcho?: boolean;
}

/** The resolved state of a single tool call (status, params, result). */
export interface ToolCallState {
  id: string;
  /** Backend protocol id retained when renderer events use a synthetic client id. */
  backendId?: string;
  name: string;
  params: Record<string, unknown>;
  result?: string;
  /** Server id of the persisted tool-result message (`role: "tool"`). Used to
   *  place compaction notices that fired right after this tool result. */
  resultMessageId?: string;
  subAgentMessages?: Message[];
  subAgentSessionId?: string;
  isError?: boolean;
  errorCode?: string;
  errorCategory?: string;
  /** Epoch ms the failure was observed, so the fault card can show a stable
   *  "time of the incident" across re-renders and session reloads. */
  errorAt?: number;
  status: "pending" | "running" | "done";
  /** When a single agent tool call executed multiple parallel tasks, this
   *  indexes the task currently being viewed (0-based). Undefined means the
   *  whole combined run. */
  taskIndex?: number;
}

/** One node of the knowledge-library tree (space → folder → typed leaf).
 *  Structural nodes (space/folder) carry no content; leaves mirror the
 *  backend manifest fields for their backing body file. */
export interface LibraryNode {
  id: string;
  parent_id: string;
  type: "space" | "folder" | "doc" | "sheet" | "clip" | "md" | "attachment";
  name: string;
  order: number;
  created_at: number;
  updated_at?: number;
  favorite?: boolean;
  deleted_at?: number;
  status?: string;
  original_url?: string;
  original_path?: string;
  file_type?: string;
  size?: number;
}

export interface CustomCommand {
  name: string;
  title: string;
  description: string;
  icon: string;
  prompt?: string;
}

/** Per-session snapshot of all session-scoped state. */
export interface SessionSnapshot {
  messages: Message[];
  tokenUsage: TokenUsage | null;
  telemetry: TelemetryData | null;
  planItems: PlanItem[];
  goalModeActive: boolean;
  artifacts: ArtifactItem[];
  references: ReferenceItem[];
  compactEvents: CompactInfo[];
  compactStartingEvents: CompactStartingInfo[];
  /** Transient in-flight retry notice (null when none). */
  retryNotice: RetryNoticeInfo | null;
  systemMessages: SystemMessageInfo[];
  branches: BranchMeta[];
  activeBranchId: string;
  spec: SpecData | null;
  reviewCard: ReviewData | null;
  running: boolean;
  /** Precise session state mirroring the backend ("idle" | "running" |
   *  "awaiting_approval").  `running` is only the coarse boolean derived from
   *  it, so it cannot distinguish a permission wait from an active run. */
  sessionState: SessionState;
  agentState?: AgentStateSnapshot | null;
  /** Per-session model choice: the flat modelConfigs index this conversation
   *  last used.  Restored on session switch so each session keeps its own
   *  model instead of every conversation inheriting whatever was selected
   *  last.  Undefined = never switched in this session (inherits current). */
  activeModelIndex?: number;
  /** Per-session context usage gauge so background compaction results for a
   *  non-active session are retained and restored on switch. */
  contextTokens?: number;
  contextWindow?: number;
  contextUsageBreakdown?: ContextUsageBreakdown | null;
  /** Per-session latest prompt-cache diagnostic report. */
  promptCacheReport?: PromptCacheReportEvent | null;
}

/** The complete global application state held by the state store. */
export interface AppState {
  messages: Message[];
  attachments: AttachmentMeta[];
  sessionId: string;
  sessionStore: Record<string, SessionSnapshot>;
  connected: boolean;
  running: boolean;  // active session running state (derived from runningSessions)
  subAgentView: ToolCallState | null;
  subAgentBreadcrumb: Array<{sessionId: string; name: string; toolCallId: string; parentToolCallId: string | null; taskIndex?: number}>;
  settings: Record<string, unknown>;
  activeToolId: string | null;
  theme: "dark" | "light";
  themePreference: "system" | "dark" | "light";
  /** Active colour skin (ink / song / indigo / zhu). Mode (light/dark)
   *  stays on themePreference. */
  themeSkin: string;
  telemetry: TelemetryData | null;
  usageStats: UsageStatsData | null;
  tokenUsage: TokenUsage | null;
  planItems: PlanItem[];
  goalModeActive: boolean;
  notifications: NotificationItem[];
  availableModels: string[];
  sessionsList: SessionEntryData[];
  /** Archived sessions shown in the workspace manager's archive view. */
  archivedSessions: SessionEntryData[];
  /** Global session cache for search — NOT cleared on mode switches (unlike
   *  `sessionsList`, which is emptied when entering a workspace), so session
   *  search stays global across normal/workspace/automation modes. */
  allSessions: SessionEntryData[];
  modelConfigs: ModelConfigMeta[];
  activeModelIndex: number;
  /** Session id the current `activeModelIndex` belongs to. It lags behind
   *  `sessionId` until the backend replies with that session's own model;
   *  while it lags, the picker must not auto-fallback (that would push a
   *  guessed model onto a conversation that is still loading). */
  modelIndexSessionId: string;
  /** Provider-centric model configuration — canonical write shape. */
  providers: ProviderConfigMeta[];
  skillsList: SkillInfo[];
  enabledSkills: string[];
  mcpServers: MCPServerConfig[];
  subAgents: SubAgentConfig[];
  agentConfig: {
    system_prompt: string;
    specialty: string;
    permission_mode: string;
    max_turns: number;
    sandbox_posture: string;
  };
  searchResults: SearchResultEntry[];
  automationHistory: any[];
  /** Configured automation jobs — the single source for the automation panel
   *  (fed by the unified push, same as automationHistory). */
  automationJobs: any[];
  workspaces: WorkspaceEntry[];
  /** Per-workspace config cache, keyed by workspace path. */
  workspaceConfigs: Record<string, WorkspaceConfig>;
  activeWorkspace: string;
  /** Per-session files directories (sessions/<sid>/files), keyed by session
   *  id and tagged with the session each config snapshot was built from —
   *  the editor tree root in general mode. Keyed storage prevents one
   *  session's file list from leaking into another's view. */
  sessionFilesDirs: Record<string, string>;
  workspaceMode: "workspace" | "normal";
  gitignoreContent: string;
  libraryTree: LibraryNode[];
  /** Last library content read (node id → body), cleared on node switch. */
  libraryContent: { id: string; content: string } | null;
  gatewayStatus: GatewayStatusData | null;
  toolsInfo: ToolsInfo;
  modelCatalog: ModelCatalog;
  mcpCatalog: McpCatalog;
  artifacts: ArtifactItem[];
  references: ReferenceItem[];
  compactEvents: CompactInfo[];
  compactStartingEvents: CompactStartingInfo[];
  retryNotice: RetryNoticeInfo | null;
  systemMessages: SystemMessageInfo[];
  memoryList: MemoryEntry[];
  memoryGraph: { nodes: MemoryGraphNode[]; edges: MemoryGraphEdge[] } | null;
  memoryDetail: { path: string; content: string; error?: string } | null;
  /** Bounded live log of mirrored evolution events (autonomy runs,
   *  arbitration verdicts, new candidates). */
  evolutionEvents: EvolutionEventRecord[];
  globalRules: GlobalRuleEntry[];
  /** Unified, mode-scoped hook store as last received from the backend. */
  modeHooks: Record<string, ModeHookEntry[]>;
  /** Work-mode buckets: one row per configured workspace. */
  modeHooksWorkspaces: ModeHookWorkspace[];
  profile: ProfileData | null;
  inputMode: string;
  pendingPermission: string | null;
  permissionPolicies: PermissionPolicies;
  customCommands: CustomCommand[];
  branches: BranchMeta[];
  activeBranchId: string;
  pendingQueueCount: number;
  queuedPrompts: QueuedPrompt[];
  /** Running background shells spawned by the terminal tool (current session). */
  backgroundShells: BackgroundShellInfo[];
  runQueuePosition: number | null;
  workflowState: WorkflowState | null;
  searchFilter: SearchFilter;
  contextTokens: number;
  contextWindow: number;
  contextUsageBreakdown: ContextUsageBreakdown | null;
  promptCacheReport: PromptCacheReportEvent | null;
  agentState: AgentStateSnapshot | null;
  spec: SpecData | null;
  reviewCard: ReviewData | null;
}

export interface WorkflowTaskInfo {
  taskId: string;
  taskName: string;
  status: string;
}

export interface WorkflowState {
  workflowId: string;
  goal: string;
  totalTasks: number;
  taskIds: string[];
  active: boolean;
  tasks: WorkflowTaskInfo[];
  completedCount: number;
  failedCount: number;
  skippedCount: number;
  success?: boolean;
  totalDuration?: number;
}

export interface QueuedPrompt {
  text: string;
  mode?: string;
}

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

/** Token usage recorded on a single assistant turn message. */
export interface TurnTokenUsage extends TokenUsage {
  /** Prompt-cache hit rate (0..1) for this turn; absent when usage carried no cache figures. */
  cache_hit_rate?: number;
}

export interface ArtifactItem {
  path: string;
  name: string;
  ext: string;
  size: number;
  tool: string;
  created_at: number;
  diff_text?: string;
}

export interface ReferenceItem {
  tool: string;
  summary: string;
  icon: string;
  timestamp: number;
  branch_id?: string;
}

export interface GatewayAdapterInfo {
  name: string;
  platform: string;
  connected: boolean;
  status: "connected" | "error" | "disconnected";
  error?: string;
  /** Declarative connector-card spec from the adapter's ea-connector-*
   *  plugin (GatewayAdapterSpec.ui on the backend); empty for built-in
   *  infrastructure adapters. */
  ui?: {
    name?: string;
    desc?: string;
    docs?: string;
    qr?: boolean;
    fields?: {
      key: string;
      labelKey: string;
      type: "text" | "password" | "number" | "textarea";
      placeholderKey?: string;
    }[];
  };
}

export interface GatewayStatusData {
  running: boolean;
  adapters: GatewayAdapterInfo[];
  adapter_count: number;
}

export interface ToolsInfo {
  base: string[];
  unlocked: string[];
  active: string[];
  by_category: Record<string, string[]>;
  total_available: number;
}

// ── Model Catalog ─────────────────────────────────────────────────────────

export interface ProviderEntry {
  id: string;
  label: string;
  base_url: string;
  docs: string;
  auth: string;
  /** True when this provider uses a user-defined name + custom endpoint. */
  custom?: boolean;
  /** True when this provider uses an OpenAI-family protocol with selectable
   *  Chat Completions / Responses wire modes. */
  supports_protocols?: boolean;
  /** Default wire protocol for this provider ("openai-chat" | "openai-responses"). */
  default_protocol?: string;
}

/** Compatible-protocol providers carry a user-defined name and endpoint. */
export function isCustomProviderBackend(backendType: string): boolean {
  return backendType.endsWith("_compatible");
}

export interface ModelCatalog {
  providers: ProviderEntry[];
}

// ── MCP Catalog ──────────────────────────────────────────────────────────────

export interface McpProviderEntry {
  id: string;
  label: string;
  description: string;
  config: {
    type: "stdio" | "http";
    command?: string;
    args?: string[];
    url?: string;
    env?: Record<string, string>;
  };
  env_fields: Record<string, { label: string; secret?: boolean }>;
  docs: string;
}

export interface McpCatalog {
  providers: McpProviderEntry[];
}

// ── Plan ──────────────────────────────────────────────────────────────────

export interface PlanItem {
  id: string;
  text: string;
  status: "done" | "active" | "pending";
}

export interface PlanUpdate {
  type: "plan_update";
  plan_items: PlanItem[];
  session_id?: string;
}

export interface ModeChanged {
  type: "mode_changed";
  mode: string; // "goal" | "spec" | ""
  session_id?: string;
  /** The mode's drive configuration (file-driven default / forced auto). */
  drive?: SlashDriveConfig | null;
  /** Backend-persisted run state of the drive machine.  Replayed on every
   *  mode_changed (including session switches), so the dock never guesses. */
  paused?: boolean;
  /** Backend-authoritative elapsed ms of the MSM's persisted clock. */
  elapsed_ms?: number;
}

export interface CommandChanged {
  type: "command_changed";
  command: { name: string; prompt?: string; icon?: string; title?: string } | null;
  session_id?: string;
}

export interface PluginUiProvider {
  name: string;
  /** Owning plugin id.  Older servers omit this; the renderer falls back to
   *  `name`, but new servers always send it so two plugins may legally ship
   *  providers with the same display name without sharing a container. */
  plugin?: string;
  /** Stable provider id inside the owning plugin. */
  provider_id?: string;
  title: string;
  description: string;
  mount_point: string;
  entry_point: string;
  assets_url: string;
}

export type PluginToolUiCard = "strip" | "item" | "file" | "agent" | "question" | "info" | "peer" | "hidden" | "plugin-error";

export type PluginToolUiBody = "pre" | "terminal" | "diff" | "web-results" | "web-fetched";

export type PluginToolUiResult = "text" | "json" | "file" | "match_count" | "file_count" | "discover" | "url" | "path";

/**
 * One tool's UI declaration, sent from the backend. The renderer owns no tool
 * names: icon, label, card shape, result body and summary keys all come from
 * here (or from the six hardcoded file-mutation tools).
 */
export interface PluginToolUiMeta {
  icon?: string;
  label?: string;
  card?: PluginToolUiCard;
  body?: PluginToolUiBody;
  hidden?: boolean;
  /** When true the key matches tool names by prefix, not exactly. */
  prefix?: boolean;
  result?: PluginToolUiResult;
  /** Param keys lifted into the strip summary; first non-empty one wins. */
  keys?: string[];
  /** i18n key shown when no param is available yet. */
  hint?: string;
  /** Per-shell display names, resolved from the call's `terminal` argument. */
  terminal_labels?: Record<string, string>;
  /**
   * Clone another declared tool's card shape as the base, then apply this
   * meta's own fields on top. Lets a plugin reuse e.g. the terminal card by
   * declaring `extends: "terminal"` plus only an icon/label.
   */
  extends?: string;
  /** Strip-header actions to suppress, e.g. `["stop"]` for a terminal-shaped tool with no kill button. */
  hide?: string[];
  /** Free-form scalars forwarded to the body renderer (e.g. `maxLines`). */
  props?: Record<string, string | number | boolean>;
}

export interface PluginToolMetaEntry {
  name: string;
  meta: PluginToolUiMeta;
  source?: string;
}

export interface PluginUiSync {
  type: "plugin_ui_sync";
  providers: PluginUiProvider[];
  /** Built-in catalog merged with every plugin's `contributes.tools_meta`. */
  tool_meta?: PluginToolMetaEntry[];
  /** Declarative UI contributions (theme/settings/context_menu/search_mode). */
  contributions?: PluginContribution[];
}

/** Live status of one CLI executable a plugin drives. */
export interface PluginBinStatus {
  /** True when the executable resolves from PATH / plugin bin directories. */
  installed: boolean;
  /** Parsed version string from the developer's probe (empty if unknown). */
  version?: string;
}

/** One declarative credential field from a plugin manifest's `auth` block. */
export interface PluginAuthFieldDeclaration {
  key: string;
  label?: string;
  label_key?: string;
  type?: string;
  required?: boolean;
  secret?: boolean;
  placeholder?: string;
  placeholder_key?: string;
  description?: string;
  env?: string;
}

/** Declarative login/credential contract from a plugin manifest. */
export interface PluginAuthDeclaration {
  kind?: string;
  title?: string;
  description?: string;
  fields?: PluginAuthFieldDeclaration[];
  [key: string]: unknown;
}

/** One credential field with its masked live value (reply to
 *  `plugin_auth_get` / `plugin_auth_save`). Secret fields only carry
 *  `has_value`; non-secret fields echo their saved `value` for prefill. */
export interface PluginAuthFieldStatus {
  key: string;
  label: string;
  label_key?: string;
  type: string;
  required: boolean;
  secret: boolean;
  placeholder?: string;
  placeholder_key?: string;
  description?: string;
  env?: string;
  has_value: boolean;
  value?: string;
}

/** Masked live authentication status for a plugin that declares `auth`. */
export interface PluginAuthChoice {
  value: string;
  label: string;
  label_key?: string;
}

/** One selectable login method option (device flow parameters). */
export interface PluginAuthLoginOption {
  key: string;
  label: string;
  label_key?: string;
  type: "text" | "password" | "select";
  required: boolean;
  default?: string;
  value?: string;
  placeholder?: string;
  placeholder_key?: string;
  description?: string;
  description_key?: string;
  choices?: PluginAuthChoice[];
}

/** One declared login method: credential fields or an interactive device flow. */
export interface PluginAuthMethodStatus {
  id: string;
  kind: "fields" | "device";
  label?: string;
  label_key?: string;
  description?: string;
  description_key?: string;
  fields?: PluginAuthFieldStatus[];
  options?: PluginAuthLoginOption[];
  timeout?: number;
}

/** Live state of one backend interactive login session. */
export interface PluginAuthLoginSession {
  session_id: string;
  plugin: string;
  method_id: string;
  state: "starting" | "waiting" | "success" | "failed" | "cancelled";
  code?: string;
  url?: string;
  message?: string;
  error?: string;
  started_at?: string;
  updated_at?: string;
  status?: PluginAuthStatus;
}

export interface PluginAuthStatus {
  declared?: boolean;
  kind?: string;
  title?: string;
  description?: string;
  configured?: boolean;
  authenticated?: boolean | null;
  account?: string;
  error?: string;
  fields?: PluginAuthFieldStatus[];
  methods?: PluginAuthMethodStatus[];
  updated_at?: string;
  connector?: { kind?: string; name?: string };
  delegated?: boolean;
}

/** Lifecycle snapshot entry carried by `plugin_changed`. */
export interface PluginStateEntry {
  name: string;
  version: string;
  tier: string;
  source: string;
  /** discovered | activated | failed | lazy | pending */
  state: string;
  /** Authoritative enabled flag from the installed.json ledger (a plugin
   *  with no ledger record is always enabled). Controls contribution
   *  exposure only — it never changes activation state. */
  enabled: boolean;
  /** True when the plugin has an installed.json ledger entry (the market's
   *  "installed vs browsable" discriminator; absent records default false
   *  for bundled core plugins that were never user-installed). */
  installed?: boolean;
  /** The plugin's one-line description from its manifest. */
  description?: string;
  /** Short human-friendly name shown to users; blank falls back to `name`. */
  display_name?: string;
  /** Internal plugin: still registered and active, but never shown on a
   *  user-facing plugin surface (market, installed list, search). */
  hidden?: boolean;
  /** Manifest tags — the market derives its category chips from these. */
  tags?: string[];
  /** Declared permission strings shown before install. */
  permissions?: string[];
  /** Fail-closed engine grants (`file_read`, `network`, `process_spawn`, …)
   *  — what the plugin may actually touch once activated. */
  resources?: Record<string, unknown>;
  /** Renderer surfaces the plugin's data may reach (`providers`,
   *  `tool_meta`, `contributions`, `all`). */
  ui_permissions?: Record<string, unknown>;
  /** Free-form license identifier. */
  license?: string;
  /** Declarative capability lists keyed by surface (tools/skills/connectors/...). */
  provides?: PluginProvides;
  /** External CLIs the plugin drives; CLI-only packages surface them as their tools. */
  requires_bins?: string[];
  /** Subset of `requires_bins` the plugin installs itself on activation. */
  auto_install_bins?: string[];
  /** Live installation status + version per required CLI, keyed by bin name. */
  bin_status?: Record<string, PluginBinStatus>;
  /** Persisted capability switches from plugin settings (`plugin_configure`):
   *  `{kind: {key: boolean}}`; absent rows are allowed. */
  options?: Record<string, Record<string, boolean>>;
  /** Declarative login contract (`auth` block); absent when not declared. */
  auth?: PluginAuthDeclaration;
  /** Masked live login state for plugins that declare `auth`. */
  auth_status?: PluginAuthStatus;
  /** Author display name, when the plugin declares one. */
  author?: string;
  /** Co-creators (second author onwards) declared by the plugin. */
  co_authors?: string[];
  /** Author e-mail — the support channel the fault card prefers first. */
  email?: string;
  /** Official site. */
  homepage?: string;
  /** Source repository, for filing issues. */
  repository?: string;
  /** Self-service troubleshooting docs. */
  docs?: string;
  /** The plugin's own glyph: an icon file it ships (``assets/icon.svg``), a
   *  lucide icon name, or a single emoji.  Undeclared stays unrendered — the
   *  app never substitutes a glyph for a plugin. */
  icon?: string;
}

export interface PluginChanged {
  type: "plugin_changed";
  /** Full lifecycle snapshot of every registered plugin after the change. */
  plugins: PluginStateEntry[];
}

/** One plugin-config value read back (reply to plugin_config_get). */
export interface PluginConfigLoaded {
  type: "plugin_config_loaded";
  key: string;
  value?: unknown;
}

/** Acknowledgement for a persisted plugin-config value. */
export interface PluginConfigSaved {
  type: "plugin_config_saved";
  key: string;
}

/** Install/uninstall results for the settings plugins panel. */
export interface PluginInstalled {
  type: "plugin_installed";
  name: string;
}

export interface PluginInstallError {
  type: "plugin_install_error";
  message: string;
}

export interface PluginInstalledConnector {
  type: "plugin_installed_connector";
  connector_kind: ConnectorKind;
  name: string;
}

export interface PluginInstallConnectorError {
  type: "plugin_install_connector_error";
  connector_kind: string;
  name: string;
  message: string;
}

export interface PluginUninstalled {
  type: "plugin_uninstalled";
  name: string;
}

export interface PluginUninstallError {
  type: "plugin_uninstall_error";
  name: string;
  message: string;
}

/** Market one-click install results (reply frames of `market_install`). */
export interface MarketInstalled {
  type: "market_installed";
  name: string;
}

export interface MarketInstallError {
  type: "market_install_error";
  name: string;
  message: string;
}

/** One central-repository (ea-cwh) catalogue entry. */
export interface MarketCatalogEntry {
  name: string;
  pypi_package: string;
  version: string;
  /** Short human-friendly name shown to users; blank falls back to `name`. */
  display_name?: string;
  description?: string;
  author?: string;
  co_authors?: string[];
  icon?: string;
  license?: string;
  homepage?: string;
  repository?: string;
  docs?: string;
  email?: string;
  tags?: string[];
  permissions?: string[];
  provides?: PluginProvides;
  /** Published version history, newest first — the market lists these so
   *  any past release can be installed through the same verified path. */
  releases?: Array<{
    version: string;
    artifacts?: Record<string, { sha256?: string; size?: number }>;
    published_at?: string;
  }>;
  /** Each bundled skill's front-matter name/description, so an UNINSTALLED
   *  plugin introduces its skills exactly as the installed copy does. */
  skill_details?: Array<{ name: string; description?: string }>;
  min_encre_version?: string;
  /** Distribution file name → digest/size metadata published by CI. */
  artifacts?: Record<string, { sha256?: string; size?: number }>;
  published_at?: string;
  yanked?: boolean;
}

/** Central-repository catalogue pushed by the backend
 *  (initial `market_catalog` frame on connect, then on index change). */
export interface MarketCatalog {
  type: "market_catalog";
  /** Where the payload came from: authoritative index, offline cache, or none. */
  source: "index" | "cache" | "none";
  index_version: string;
  generated_at: string;
  plugins: MarketCatalogEntry[];
}

/** Enable/disable results (reply frames of `plugin_enable`/`plugin_disable`). */
export interface PluginEnabled {
  type: "plugin_enabled";
  name: string;
}

export interface PluginEnableError {
  type: "plugin_enable_error";
  name: string;
  message: string;
}

export interface PluginDisabled {
  type: "plugin_disabled";
  name: string;
}

export interface PluginDisableError {
  type: "plugin_disable_error";
  name: string;
  message: string;
}

/** Global plugin-system settings (auto-activation switch). */
export interface PluginSystemSettingsEvent {
  type: "plugin_system_settings";
  auto_activate: boolean;
}

export interface PluginSystemSettingsError {
  type: "plugin_system_settings_error";
  message: string;
}

/** Third-party plugin awaiting the user's activation confirmation. */
export interface PluginPendingEntry {
  name: string;
  version: string;
  description: string;
  author: string;
  tier: string;
  source: string;
  /** Permission capabilities the plugin declares (shown in the dialog). */
  permissions: string[];
  /** local | process | remote */
  transport: string;
  state: string;
}

/** Server push: third-party plugins discovered but not yet approved. */
export interface PluginConfirmRequest {
  type: "plugin_confirm_request";
  plugins: PluginPendingEntry[];
}

export interface ArtifactsUpdate {
  type: "artifacts_update";
  artifacts: ArtifactItem[];
  session_id?: string;
}

export interface ReferencesUpdate {
  type: "references_update";
  references: ReferenceItem[];
  session_id?: string;
}

export interface BranchSwitched {
  type: "branch_switched";
  session_id: string;
  branch_id: string;
  messages: Message[];
  branches: BranchMeta[];
  artifacts?: ArtifactItem[];
  references?: ReferenceItem[];
  tokens: TokenUsage | null;
}

export interface AssistantBoundaryEvent {
  type: "assistant_boundary";
  session_id?: string;
}

export interface SystemMessageEvent {
  type: "system_message";
  content: string;
  kind: string;
  session_id: string;
}

export interface SlashCommandResultEvent {
  type: "slash_command_result";
  command: string;
  ok: boolean;
  message: string;
  kind?: string;
  session_id?: string;
}

export interface CompactStartingInfo {
  timestamp: number;
  /** Stable id shared with the completion event and the persisted notice. */
  noticeId: string;
  /** Server id of the message the compaction consumed; the indicator is
   *  anchored right after it so it flips in place when compaction ends. */
  anchorId: string;
  /** Owning assistant message + canonical segment boundary for intra-message
   *  compaction (post-tool compaction merged into the same assistant message). */
  anchorMessageId?: string;
  anchorSegmentIndex?: number;
}

/** Persisted record that the context was compacted (survives reload). */
export interface CompactNoticeInfo {
  id: string;
  oldTokens: number;
  newTokens: number;
  oldCount: number;
  newCount: number;
  timestamp: number;
  anchorId: string;
}

/**
 * Transient announcement that a failed model call is being retried.
 *
 * Emitted by the harness *before* each backoff wait, so the client can show a
 * live indicator during the (otherwise silent) stall.  It is dropped as soon
 * as the retried attempt produces output — see the clear-on-first-token rules
 * in `core/stream.ts`.
 */
export interface RetryNoticeEvent {
  type: "retry";
  scope: string;
  attempt: number;
  max_attempts: number;
  delay_ms: number;
  message: string;
  status_code: number;
  error_class: string;
  session_id?: string;
}

export interface CompactStartingEvent {
  type: "compact_starting";
  notice_id: string;
  anchor_id: string;
  anchor_message_id?: string;
  anchor_segment_index?: number;
  session_id?: string;
}

export interface CompactFailedEvent {
  type: "compact_failed";
  reason: string;
  notice_id: string;
  session_id?: string;
}

export interface CompactEvent {
  type: "compact";
  old_count: number;
  new_count: number;
  old_tokens: number;
  new_tokens: number;
  notice_id: string;
  messages?: unknown[];
  plan_items?: unknown[];
  artifacts?: unknown[];
  references?: unknown[];
  session_id?: string;
}

export interface RetryNoticeInfo {
  scope: string;
  attempt: number;
  maxAttempts: number;
  delayMs: number;
  message: string;
  statusCode: number;
  errorClass: string;
  timestamp: number;
}

export interface CompactInfo {
  old_count: number;
  new_count: number;
  old_tokens: number;
  new_tokens: number;
}

export interface SystemMessageInfo {
  content: string;
  kind: string;
  timestamp: number;
}

export interface SpecSection {
  title: string;
  content: string;
}

export interface SpecData {
  title: string;
  sections: SpecSection[];
  status: string;
  feedback: string;
  raw_text: string;
  metadata: Record<string, unknown>;
}

export interface SpecUpdateEvent {
  type: "spec_update";
  spec: SpecData | null;
  status: string;
  feedback?: string;
  session_id: string;
}

export interface ReviewData {
  review_id: string;
  content: string;
  file_path: string;  // primary artifact path
  dir_path: string;   // review storage directory
  mode: string;
  status: string;
  files?: { path: string; label: string }[];
  feedback?: string;
  /** Renderer-side id of the submit_review call that opened this card; the
   *  timeline anchors the card on it so it sits in the turn that asked. */
  call_id?: string;
}

export interface ReviewEvent {
  type: "review";
  review_id: string;
  content: string;
  file_path: string;
  mode: string;
  status: string;
  session_id?: string;
}

// ── Edit proposal (Codex-style inline diff / accept-reject) ─────────────

/**
 * Pending file edit surfaced by the agent loop.  Emitted by
 * `file_edit` with `dry_run=true`; the desktop renderer can display
 * an inline diff and write the file on accept.
 */
export interface EditProposalData {
  kind: "edit_proposal";
  tool_call_id: string;
  file_path: string;
  diff_text: string;
  original: string;
  proposed: string;
  added: number;
  removed: number;
  summary: string;
}

export interface EditProposal {
  type: "edit_proposal";
  tool_call_id: string;
  file_path: string;
  diff_text: string;
  original: string;
  proposed: string;
  added: number;
  removed: number;
  summary: string;
}

export function createEmptySessionSnapshot(): SessionSnapshot {
  return {
    messages: [],
    tokenUsage: null,
    telemetry: null,
    planItems: [],
    goalModeActive: false,
    artifacts: [],
    references: [],
    compactEvents: [],
    compactStartingEvents: [],
    retryNotice: null,
    systemMessages: [],
    branches: [],
    activeBranchId: "",
    spec: null,
    reviewCard: null,
    running: false,
    sessionState: "idle",
    agentState: null,
    contextTokens: 0,
    contextWindow: 0,
    contextUsageBreakdown: null,
    promptCacheReport: null,
  };
}

// ── Notification ──────────────────────────────────────────────────────────

/** A notification item shown in the bell panel / toasts. */
export interface NotificationItem {
  id: string;
  type: "error" | "success" | "info" | "warning";
  title: string;
  message: string;
  source?: string;
  timestamp: number;
  read: boolean;
  media?: { type: "image" | "video"; src: string };
}

// ── App State ─────────────────────────────────────────────────────────────

export function createEmptyState(): AppState {
  const sessionSnapshot = createEmptySessionSnapshot();
  return {
    messages: sessionSnapshot.messages,
    attachments: [],
    sessionId: "",
    sessionStore: {},
    connected: false,
    running: sessionSnapshot.running,
    subAgentView: null,
    subAgentBreadcrumb: [],
    settings: {},
    activeToolId: null,
    theme: "light",
    themePreference: "light",
    themeSkin: "ink",
    telemetry: null,
    usageStats: null,
    tokenUsage: sessionSnapshot.tokenUsage,
    planItems: sessionSnapshot.planItems,
    goalModeActive: sessionSnapshot.goalModeActive,
    notifications: [],
    availableModels: [],
    sessionsList: [],
    archivedSessions: [],
    allSessions: [],
    modelConfigs: [],
    activeModelIndex: 0,
    modelIndexSessionId: "",
    providers: [],
    skillsList: [],
    enabledSkills: [],
    mcpServers: [],
    subAgents: [],
    artifacts: sessionSnapshot.artifacts,
    references: sessionSnapshot.references,
    compactEvents: sessionSnapshot.compactEvents,
    compactStartingEvents: sessionSnapshot.compactStartingEvents,
    retryNotice: sessionSnapshot.retryNotice,
    systemMessages: sessionSnapshot.systemMessages || [],
    spec: null,
    reviewCard: null,
    memoryList: [],
    memoryGraph: null,
    memoryDetail: null,
    evolutionEvents: [],
    globalRules: [],
    modeHooks: {},
    modeHooksWorkspaces: [],
    profile: null,
    inputMode: "",
    pendingPermission: null,
    permissionPolicies: { tools: {}, capabilities: {} },
    customCommands: [],
    agentConfig: {
      system_prompt: "",
      specialty: "general",
      permission_mode: "default",
      max_turns: 0,
      sandbox_posture: "workspace-write",
    },
    searchResults: [],
    automationHistory: [],
    automationJobs: [],
    workspaces: [],
    workspaceConfigs: {},
    activeWorkspace: "",
    sessionFilesDirs: {},
    workspaceMode: "normal",
    gitignoreContent: "",
    libraryTree: [],
    libraryContent: null,
    gatewayStatus: null,
    toolsInfo: {
      base: [],
      unlocked: [],
      active: [],
      by_category: {},
      total_available: 0,
    },
    modelCatalog: { providers: [] },
    mcpCatalog: { providers: [] },
    branches: sessionSnapshot.branches,
    activeBranchId: sessionSnapshot.activeBranchId,
    pendingQueueCount: 0,
    queuedPrompts: [],
    backgroundShells: [],
    runQueuePosition: null,
    workflowState: null,
    searchFilter: defaultSearchFilter(),
    contextTokens: 0,
    contextWindow: 0,
    contextUsageBreakdown: null,
    promptCacheReport: null,
    agentState: null,
  };
}
