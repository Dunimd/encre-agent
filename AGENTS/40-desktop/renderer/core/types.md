# `desktop/renderer/src/core/types.ts`

| Field | Value |
|---|---|
| Size | 4085 lines |
| Source | [types.ts](../../../../desktop/renderer/src/core/types.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ServerEvent` | type | `export type ServerEvent =` | PUBLIC |
| `ServerPluginAuthRequired` | interface | `export interface ServerPluginAuthRequired {` | PUBLIC |
| `QaNotification` | interface | `export interface QaNotification {` | PUBLIC |
| `QueuedPromptItem` | interface | `export interface QueuedPromptItem {` | PUBLIC |
| `QueuedSubmitsEvent` | interface | `export interface QueuedSubmitsEvent {` | PUBLIC |
| `QueuedRunStartedEvent` | interface | `export interface QueuedRunStartedEvent {` | PUBLIC |
| `RunStartedEvent` | interface | `export interface RunStartedEvent {` | PUBLIC |
| `WorkflowStarted` | interface | `export interface WorkflowStarted {` | PUBLIC |
| `WorkflowTask` | interface | `export interface WorkflowTask {` | PUBLIC |
| `WorkflowCompleted` | interface | `export interface WorkflowCompleted {` | PUBLIC |
| `SearchResultEntry` | interface | `export interface SearchResultEntry {` | PUBLIC |
| `SearchFilterKey` | type | `export type SearchFilterKey =` | PUBLIC |
| `SearchFilter` | type | `export type SearchFilter = Record<SearchFilterKey, boolean>;` | PUBLIC |
| `defaultSearchFilter` | function | `export function defaultSearchFilter(): SearchFilter {` | PUBLIC |
| `SearchResults` | interface | `export interface SearchResults {` | PUBLIC |
| `TextDelta` | interface | `export interface TextDelta {` | PUBLIC |
| `ThinkingDelta` | interface | `export interface ThinkingDelta {` | PUBLIC |
| `ToolCallStart` | interface | `export interface ToolCallStart {` | PUBLIC |
| `ToolCallDelta` | interface | `export interface ToolCallDelta {` | PUBLIC |
| `ToolCallEnd` | interface | `export interface ToolCallEnd {` | PUBLIC |
| `QuestionRequestEvent` | interface | `export interface QuestionRequestEvent {` | PUBLIC |
| `ToolProgress` | interface | `export interface ToolProgress {` | PUBLIC |
| `ToolResult` | interface | `export interface ToolResult {` | PUBLIC |
| `FinishEvent` | interface | `export interface FinishEvent {` | PUBLIC |
| `PongEvent` | interface | `export interface PongEvent {` | PUBLIC |
| `ErrorEvent` | interface | `export interface ErrorEvent {` | PUBLIC |
| `SessionReady` | interface | `export interface SessionReady {` | PUBLIC |
| `DataBegin` | interface | `export interface DataBegin {` | PUBLIC |
| `DataShard` | interface | `export interface DataShard {` | PUBLIC |
| `DataEnd` | interface | `export interface DataEnd {` | PUBLIC |
| `ConfiguredEvent` | interface | `export interface ConfiguredEvent {` | PUBLIC |
| `TelemetryEvent` | interface | `export interface TelemetryEvent {` | PUBLIC |
| `TelemetryData` | interface | `export interface TelemetryData {` | PUBLIC |
| `UsageStatsDailyEntry` | interface | `export interface UsageStatsDailyEntry {` | PUBLIC |
| `UsageStatsSessionEntry` | interface | `export interface UsageStatsSessionEntry {` | PUBLIC |
| `UsageStatsData` | interface | `export interface UsageStatsData {` | PUBLIC |
| `UsageStatsEvent` | interface | `export interface UsageStatsEvent {` | PUBLIC |
| `GatewayStatusEvent` | interface | `export interface GatewayStatusEvent {` | PUBLIC |
| `WechatScanResultEvent` | interface | `export interface WechatScanResultEvent {` | PUBLIC |
| `AutomationJobsList` | interface | `export interface AutomationJobsList {` | PUBLIC |
| `AutomationJobHistory` | interface | `export interface AutomationJobHistory {` | PUBLIC |
| `AutomationJobCreated` | interface | `export interface AutomationJobCreated {` | PUBLIC |
| `AutomationJobCancelled` | interface | `export interface AutomationJobCancelled {` | PUBLIC |
| `AutomationJobUpdate` | interface | `export interface AutomationJobUpdate {` | PUBLIC |
| `AutomationJobToggled` | interface | `export interface AutomationJobToggled {` | PUBLIC |
| `AutomationJobUpdated` | interface | `export interface AutomationJobUpdated {` | PUBLIC |
| `AutomationJobDeleted` | interface | `export interface AutomationJobDeleted {` | PUBLIC |
| `AutomationExecutionDeleted` | interface | `export interface AutomationExecutionDeleted {` | PUBLIC |
| `AutomationExecutionRenamed` | interface | `export interface AutomationExecutionRenamed {` | PUBLIC |
| `AutomationStreamEvent` | interface | `export interface AutomationStreamEvent {` | PUBLIC |
| `ClientMessage` | type | `export type ClientMessage =` | PUBLIC |
| `ClientSteer` | interface | `export interface ClientSteer {` | PUBLIC |
| `PluginUiAction` | interface | `export interface PluginUiAction {` | PUBLIC |
| `ConnectorKind` | type | `export type ConnectorKind = "im" \| "mcp";` | PUBLIC |
| `ConnectorDescriptor` | interface | `export interface ConnectorDescriptor {` | PUBLIC |
| `PluginProvides` | interface | `export interface PluginProvides {` | PUBLIC |
| `PluginInstallAction` | interface | `export interface PluginInstallAction {` | PUBLIC |
| `PluginInstallConnectorAction` | interface | `export interface PluginInstallConnectorAction {` | PUBLIC |
| `PluginInstallAgentAction` | interface | `export interface PluginInstallAgentAction {` | PUBLIC |
| `PluginUninstallAction` | interface | `export interface PluginUninstallAction {` | PUBLIC |
| `PluginEnableAction` | interface | `export interface PluginEnableAction {` | PUBLIC |
| `PluginDisableAction` | interface | `export interface PluginDisableAction {` | PUBLIC |
| `MarketInstallAction` | interface | `export interface MarketInstallAction {` | PUBLIC |
| `PluginUiResult` | interface | `export interface PluginUiResult {` | PUBLIC |
| `ClientGetUsageStats` | interface | `export interface ClientGetUsageStats {` | PUBLIC |
| `ClientWechatScan` | interface | `export interface ClientWechatScan {` | PUBLIC |
| `ClientAutomationListJobs` | interface | `export interface ClientAutomationListJobs {` | PUBLIC |
| `ClientAutomationGetHistory` | interface | `export interface ClientAutomationGetHistory {` | PUBLIC |
| `ClientAutomationUpdateJob` | interface | `export interface ClientAutomationUpdateJob {` | PUBLIC |
| `ClientAutomationCreateJob` | interface | `export interface ClientAutomationCreateJob {` | PUBLIC |
| `ClientAutomationDeleteJob` | interface | `export interface ClientAutomationDeleteJob {` | PUBLIC |
| `ClientAutomationDeleteExecution` | interface | `export interface ClientAutomationDeleteExecution {` | PUBLIC |
| `ClientAutomationRenameExecution` | interface | `export interface ClientAutomationRenameExecution {` | PUBLIC |
| `ClientAutomationToggleJob` | interface | `export interface ClientAutomationToggleJob {` | PUBLIC |
| `ClientRun` | interface | `export interface ClientRun {` | PUBLIC |
| `ClientQueueList` | interface | `export interface ClientQueueList {` | PUBLIC |
| `ClientQueuePop` | interface | `export interface ClientQueuePop {` | PUBLIC |
| `ClientQueueRemove` | interface | `export interface ClientQueueRemove {` | PUBLIC |
| `ClientQueueMove` | interface | `export interface ClientQueueMove {` | PUBLIC |
| `ClientQueueSteer` | interface | `export interface ClientQueueSteer {` | PUBLIC |
| `ClientCancel` | interface | `export interface ClientCancel {` | PUBLIC |
| `ClientResume` | interface | `export interface ClientResume {` | PUBLIC |
| `ClientConfigure` | interface | `export interface ClientConfigure {` | PUBLIC |
| `ClientPing` | interface | `export interface ClientPing {` | PUBLIC |
| `ClientListModels` | interface | `export interface ClientListModels {` | PUBLIC |
| `ClientListSessions` | interface | `export interface ClientListSessions {` | PUBLIC |
| `ClientListAllSessions` | interface | `export interface ClientListAllSessions {` | PUBLIC |
| `ClientNewSession` | interface | `export interface ClientNewSession {` | PUBLIC |
| `ClientGetConfig` | interface | `export interface ClientGetConfig {` | PUBLIC |
| `ClientDeleteSshHost` | interface | `export interface ClientDeleteSshHost {` | PUBLIC |
| `ClientGetGatewayStatus` | interface | `export interface ClientGetGatewayStatus {` | PUBLIC |
| `ClientGetSessionFilesDir` | interface | `export interface ClientGetSessionFilesDir {` | PUBLIC |
| `ClientGetTeam` | interface | `export interface ClientGetTeam {` | PUBLIC |
| `ClientGetAgentTasks` | interface | `export interface ClientGetAgentTasks {` | PUBLIC |
| `AgentTasksEvent` | interface | `export interface AgentTasksEvent {` | PUBLIC |
| `AgentTaskAgent` | interface | `export interface AgentTaskAgent {` | PUBLIC |
| `AgentTaskItem` | interface | `export interface AgentTaskItem {` | PUBLIC |
| `ClientUpdateProviders` | interface | `export interface ClientUpdateProviders {` | PUBLIC |
| `ClientSetActiveModel` | interface | `export interface ClientSetActiveModel {` | PUBLIC |
| `ClientDeleteModel` | interface | `export interface ClientDeleteModel {` | PUBLIC |
| `ClientFetchModels` | interface | `export interface ClientFetchModels {` | PUBLIC |
| `ClientValidateModel` | interface | `export interface ClientValidateModel {` | PUBLIC |
| `ClientUpdateSkills` | interface | `export interface ClientUpdateSkills {` | PUBLIC |
| `ClientInstallSkill` | interface | `export interface ClientInstallSkill {` | PUBLIC |
| `ClientUninstallSkill` | interface | `export interface ClientUninstallSkill {` | PUBLIC |
| `ClientGetSkillDetail` | interface | `export interface ClientGetSkillDetail {` | PUBLIC |
| `ClientGetPluginReadme` | interface | `export interface ClientGetPluginReadme {` | PUBLIC |
| `ClientGetSkillFile` | interface | `export interface ClientGetSkillFile {` | PUBLIC |
| `ClientPluginConfigGet` | interface | `export interface ClientPluginConfigGet {` | PUBLIC |
| `ClientPluginConfigSet` | interface | `export interface ClientPluginConfigSet {` | PUBLIC |
| `ServerPluginConfigLoaded` | interface | `export interface ServerPluginConfigLoaded {` | PUBLIC |
| `ServerPluginConfigSaved` | interface | `export interface ServerPluginConfigSaved {` | PUBLIC |
| `ClientUpdateAgent` | interface | `export interface ClientUpdateAgent {` | PUBLIC |
| `ClientSearch` | interface | `export interface ClientSearch {` | PUBLIC |
| `ClientRollbackLog` | interface | `export interface ClientRollbackLog {` | PUBLIC |
| `ClientRollbackCheckout` | interface | `export interface ClientRollbackCheckout {` | PUBLIC |
| `ClientEditMessage` | interface | `export interface ClientEditMessage {` | PUBLIC |
| `ClientDeleteMessage` | interface | `export interface ClientDeleteMessage {` | PUBLIC |
| `ClientDeleteSession` | interface | `export interface ClientDeleteSession {` | PUBLIC |
| `ClientClearAllSessions` | interface | `export interface ClientClearAllSessions {` | PUBLIC |
| `ClientExportSession` | interface | `export interface ClientExportSession {` | PUBLIC |
| `ClientExportSessionsBatch` | interface | `export interface ClientExportSessionsBatch {` | PUBLIC |
| `ClientExportData` | interface | `export interface ClientExportData {` | PUBLIC |
| `ClientImportData` | interface | `export interface ClientImportData {` | PUBLIC |
| `ClientDataCenterSurvey` | interface | `export interface ClientDataCenterSurvey {` | PUBLIC |
| `ClientDataCenterModule` | interface | `export interface ClientDataCenterModule {` | PUBLIC |
| `ClientDataCenterSession` | interface | `export interface ClientDataCenterSession {` | PUBLIC |
| `ClientRenameSession` | interface | `export interface ClientRenameSession {` | PUBLIC |
| `ClientArchiveSession` | interface | `export interface ClientArchiveSession {` | PUBLIC |
| `ClientUnarchiveSession` | interface | `export interface ClientUnarchiveSession {` | PUBLIC |
| `ClientListArchivedSessions` | interface | `export interface ClientListArchivedSessions {` | PUBLIC |
| `ClientListWorkspaces` | interface | `export interface ClientListWorkspaces {` | PUBLIC |
| `ClientOpenWorkspace` | interface | `export interface ClientOpenWorkspace {` | PUBLIC |
| `ClientCloseWorkspace` | interface | `export interface ClientCloseWorkspace {` | PUBLIC |
| `ClientRemoveWorkspace` | interface | `export interface ClientRemoveWorkspace {` | PUBLIC |
| `ClientUploadWorkspaceIcon` | interface | `export interface ClientUploadWorkspaceIcon {` | PUBLIC |
| `ClientRenameWorkspace` | interface | `export interface ClientRenameWorkspace {` | PUBLIC |
| `WorkspaceConfig` | interface | `export interface WorkspaceConfig {` | PUBLIC |
| `ClientGetWorkspaceConfig` | interface | `export interface ClientGetWorkspaceConfig {` | PUBLIC |
| `ClientSaveWorkspaceConfig` | interface | `export interface ClientSaveWorkspaceConfig {` | PUBLIC |
| `WorkspaceConfigResponse` | interface | `export interface WorkspaceConfigResponse {` | PUBLIC |
| `ThinkingConfigData` | interface | `export interface ThinkingConfigData {` | PUBLIC |
| `ModelConfigMeta` | interface | `export interface ModelConfigMeta {` | PUBLIC |
| `ProviderModelMeta` | interface | `export interface ProviderModelMeta {` | PUBLIC |
| `ProviderConfigMeta` | interface | `export interface ProviderConfigMeta {` | PUBLIC |
| `ContextUsageBreakdown` | interface | `export interface ContextUsageBreakdown {` | PUBLIC |
| `ContextUsageEvent` | interface | `export interface ContextUsageEvent {` | PUBLIC |
| `AgentStateSnapshot` | interface | `export interface AgentStateSnapshot {` | PUBLIC |
| `AgentStateEvent` | interface | `export interface AgentStateEvent {` | PUBLIC |
| `MCPServerConfig` | interface | `export interface MCPServerConfig {` | PUBLIC |
| `SubAgentConfig` | interface | `export interface SubAgentConfig {` | PUBLIC |
| `SkillInfo` | interface | `export interface SkillInfo {` | PUBLIC |
| `ClientUpdateSkill` | interface | `export interface ClientUpdateSkill {` | PUBLIC |
| `ModelsList` | interface | `export interface ModelsList {` | PUBLIC |
| `WorkspaceEntry` | interface | `export interface WorkspaceEntry {` | PUBLIC |
| `WorkspaceOpened` | interface | `export interface WorkspaceOpened {` | PUBLIC |
| `WorkspacesList` | interface | `export interface WorkspacesList {` | PUBLIC |
| `WorkspaceRemoved` | interface | `export interface WorkspaceRemoved {` | PUBLIC |
| `SessionSource` | interface | `export interface SessionSource {` | PUBLIC |
| `SessionState` | type | `export type SessionState = "idle" \| "running" \| "awaiting_approval" \| "permission" \| "done";` | PUBLIC |
| `SessionEntryData` | interface | `export interface SessionEntryData {` | PUBLIC |
| `SessionsList` | interface | `export interface SessionsList {` | PUBLIC |
| `SessionsAll` | interface | `export interface SessionsAll {` | PUBLIC |
| `ArchivedSessionsList` | interface | `export interface ArchivedSessionsList {` | PUBLIC |
| `ConfigData` | interface | `export interface ConfigData {` | PUBLIC |
| `ConfigPatch` | interface | `export interface ConfigPatch {` | PUBLIC |
| `SessionFilesDirEvent` | interface | `export interface SessionFilesDirEvent {` | PUBLIC |
| `TeamRecord` | interface | `export interface TeamRecord {` | PUBLIC |
| `TeamRecordMember` | interface | `export interface TeamRecordMember {` | PUBLIC |
| `TeamStateEvent` | interface | `export interface TeamStateEvent {` | PUBLIC |
| `ModelsUpdated` | interface | `export interface ModelsUpdated {` | PUBLIC |
| `ModelsFetched` | interface | `export interface ModelsFetched {` | PUBLIC |
| `ModelValidated` | interface | `export interface ModelValidated {` | PUBLIC |
| `ModelValidationError` | interface | `export interface ModelValidationError {` | PUBLIC |
| `SkillsUpdated` | interface | `export interface SkillsUpdated {` | PUBLIC |
| `SkillsList` | interface | `export interface SkillsList {` | PUBLIC |
| `SkillDetail` | interface | `export interface SkillDetail {` | PUBLIC |
| `PluginReadme` | interface | `export interface PluginReadme {` | PUBLIC |
| `SkillFile` | interface | `export interface SkillFile {` | PUBLIC |
| `SkillInstalled` | interface | `export interface SkillInstalled {` | PUBLIC |
| `SkillInstallError` | interface | `export interface SkillInstallError {` | PUBLIC |
| `SkillUninstalled` | interface | `export interface SkillUninstalled {` | PUBLIC |
| `RollbackLogEvent` | interface | `export interface RollbackLogEvent {` | PUBLIC |
| `RollbackCommitEntry` | interface | `export interface RollbackCommitEntry {` | PUBLIC |
| `RollbackCheckoutEvent` | interface | `export interface RollbackCheckoutEvent {` | PUBLIC |
| `MessagesUpdated` | interface | `export interface MessagesUpdated {` | PUBLIC |
| `SessionDeleted` | interface | `export interface SessionDeleted {` | PUBLIC |
| `SessionExported` | interface | `export interface SessionExported {` | PUBLIC |
| `SessionsExportedZip` | interface | `export interface SessionsExportedZip {` | PUBLIC |
| `DataExportedZip` | interface | `export interface DataExportedZip {` | PUBLIC |
| `DataExportProgress` | interface | `export interface DataExportProgress {` | PUBLIC |
| `DataImportProgress` | interface | `export interface DataImportProgress {` | PUBLIC |
| `DataImportDone` | interface | `export interface DataImportDone {` | PUBLIC |
| `DataCenterSurveyEvent` | interface | `export interface DataCenterSurveyEvent {` | PUBLIC |
| `DataCenterRowsEvent` | interface | `export interface DataCenterRowsEvent {` | PUBLIC |
| `DataCenterTraceEvent` | interface | `export interface DataCenterTraceEvent {` | PUBLIC |
| `SessionRenamed` | interface | `export interface SessionRenamed {` | PUBLIC |
| `AgentUpdated` | interface | `export interface AgentUpdated {` | PUBLIC |
| `WorkspaceClosed` | interface | `export interface WorkspaceClosed {` | PUBLIC |
| `MemoryEntry` | interface | `export interface MemoryEntry {` | PUBLIC |
| `MemoryList` | interface | `export interface MemoryList {` | PUBLIC |
| `ClientGetMemoryList` | interface | `export interface ClientGetMemoryList {` | PUBLIC |
| `ClientGetMemoryDetail` | interface | `export interface ClientGetMemoryDetail {` | PUBLIC |
| `MemoryGraphNode` | interface | `export interface MemoryGraphNode {` | PUBLIC |
| `MemoryGraphEdge` | interface | `export interface MemoryGraphEdge {` | PUBLIC |
| `MemoryGraph` | interface | `export interface MemoryGraph {` | PUBLIC |
| `ClientGetMemoryGraph` | interface | `export interface ClientGetMemoryGraph {` | PUBLIC |
| `ClientListGlobalRules` | interface | `export interface ClientListGlobalRules {` | PUBLIC |
| `ClientListModeHooks` | interface | `export interface ClientListModeHooks {` | PUBLIC |
| `ClientSaveModeHook` | interface | `export interface ClientSaveModeHook {` | PUBLIC |
| `ClientDeleteModeHook` | interface | `export interface ClientDeleteModeHook {` | PUBLIC |
| `ClientSaveWorkspaceHook` | interface | `export interface ClientSaveWorkspaceHook {` | PUBLIC |
| `ClientDeleteWorkspaceHook` | interface | `export interface ClientDeleteWorkspaceHook {` | PUBLIC |
| `ClientUpdateWorkspaceHooks` | interface | `export interface ClientUpdateWorkspaceHooks {` | PUBLIC |
| `ClientGetProfile` | interface | `export interface ClientGetProfile {` | PUBLIC |
| `MemoryDetailEvent` | interface | `export interface MemoryDetailEvent {` | PUBLIC |
| `EvolutionEventFrame` | interface | `export interface EvolutionEventFrame {` | PUBLIC |
| `EvolutionEventRecord` | interface | `export interface EvolutionEventRecord {` | PUBLIC |
| `FirmianaPendingTask` | interface | `export interface FirmianaPendingTask {` | PUBLIC |
| `FirmianaStatusEvent` | interface | `export interface FirmianaStatusEvent {` | PUBLIC |
| `FirmianaRunRecord` | interface | `export interface FirmianaRunRecord {` | PUBLIC |
| `GlobalRulesList` | interface | `export interface GlobalRulesList {` | PUBLIC |
| `GlobalRuleEntry` | interface | `export interface GlobalRuleEntry {` | PUBLIC |
| `ModeHookScope` | type | `export type ModeHookScope = "general" \| "workspace" \| "automation";` | PUBLIC |
| `ModeHookSource` | interface | `export interface ModeHookSource {` | PUBLIC |
| `ModeHookEntry` | interface | `export interface ModeHookEntry {` | PUBLIC |
| `ModeHooksList` | interface | `export interface ModeHooksList {` | PUBLIC |
| `ModeHookWorkspace` | interface | `export interface ModeHookWorkspace {` | PUBLIC |
| `ProfileData` | interface | `export interface ProfileData {` | PUBLIC |
| `ProfileMessage` | interface | `export interface ProfileMessage {` | PUBLIC |
| `GitignoreContentEvent` | interface | `export interface GitignoreContentEvent {` | PUBLIC |
| `LibraryTreeEvent` | interface | `export interface LibraryTreeEvent {` | PUBLIC |
| `LibraryContentEvent` | interface | `export interface LibraryContentEvent {` | PUBLIC |
| `LibraryErrorEvent` | interface | `export interface LibraryErrorEvent {` | PUBLIC |
| `PermissionRequest` | interface | `export interface PermissionRequest {` | PUBLIC |
| `PermissionPolicy` | interface | `export interface PermissionPolicy {` | PUBLIC |
| `PermissionPolicies` | interface | `export interface PermissionPolicies {` | PUBLIC |
| `EngineInstallRequestEvent` | interface | `export interface EngineInstallRequestEvent {` | PUBLIC |
| `EngineInstallProgressEvent` | interface | `export interface EngineInstallProgressEvent {` | PUBLIC |
| `EngineInstallResponseAck` | interface | `export interface EngineInstallResponseAck {` | PUBLIC |
| `ReferencesUpdateEvent` | interface | `export interface ReferencesUpdateEvent {` | PUBLIC |
| `BranchMeta` | interface | `export interface BranchMeta {` | PUBLIC |
| `BranchUpdated` | interface | `export interface BranchUpdated {` | PUBLIC |
| `BranchRolledBack` | interface | `export interface BranchRolledBack {` | PUBLIC |
| `ClientGetProfile` | interface | `export interface ClientGetProfile {` | PUBLIC |
| `ClientRespondPermission` | interface | `export interface ClientRespondPermission {` | PUBLIC |
| `ClientPluginConfirm` | interface | `export interface ClientPluginConfirm {` | PUBLIC |
| `ClientPluginConfigure` | interface | `export interface ClientPluginConfigure {` | PUBLIC |
| `ClientRespondTakeover` | interface | `export interface ClientRespondTakeover {` | PUBLIC |
| `ClientRespondQuestion` | interface | `export interface ClientRespondQuestion {` | PUBLIC |
| `SlashDriveConfig` | interface | `export interface SlashDriveConfig {` | PUBLIC |
| `ClientSetMode` | interface | `export interface ClientSetMode {` | PUBLIC |
| `ClientSetModeRunState` | interface | `export interface ClientSetModeRunState {` | PUBLIC |
| `ClientSetCdpUrl` | interface | `export interface ClientSetCdpUrl {` | PUBLIC |
| `ClientRetry` | interface | `export interface ClientRetry {` | PUBLIC |
| `ClientSwitchBranch` | interface | `export interface ClientSwitchBranch {` | PUBLIC |
| `ClientRollback` | interface | `export interface ClientRollback {` | PUBLIC |
| `AttachmentMeta` | interface | `export interface AttachmentMeta {` | PUBLIC |
| `TimelineSegment` | interface | `export interface TimelineSegment {` | PUBLIC |
| `Message` | interface | `export interface Message {` | PUBLIC |
| `ToolCallState` | interface | `export interface ToolCallState {` | PUBLIC |
| `LibraryNode` | interface | `export interface LibraryNode {` | PUBLIC |
| `CustomCommand` | interface | `export interface CustomCommand {` | PUBLIC |
| `SessionSnapshot` | interface | `export interface SessionSnapshot {` | PUBLIC |
| `AppState` | interface | `export interface AppState {` | PUBLIC |
| `WorkflowTaskInfo` | interface | `export interface WorkflowTaskInfo {` | PUBLIC |
| `WorkflowState` | interface | `export interface WorkflowState {` | PUBLIC |
| `QueuedPrompt` | interface | `export interface QueuedPrompt {` | PUBLIC |
| `TokenUsage` | interface | `export interface TokenUsage {` | PUBLIC |
| `TurnTokenUsage` | interface | `export interface TurnTokenUsage extends TokenUsage {` | PUBLIC |
| `ArtifactItem` | interface | `export interface ArtifactItem {` | PUBLIC |
| `ReferenceItem` | interface | `export interface ReferenceItem {` | PUBLIC |
| `GatewayAdapterInfo` | interface | `export interface GatewayAdapterInfo {` | PUBLIC |
| `GatewayStatusData` | interface | `export interface GatewayStatusData {` | PUBLIC |
| `ToolsInfo` | interface | `export interface ToolsInfo {` | PUBLIC |
| `ProviderEntry` | interface | `export interface ProviderEntry {` | PUBLIC |
| `ModelCatalog` | interface | `export interface ModelCatalog {` | PUBLIC |
| `McpProviderEntry` | interface | `export interface McpProviderEntry {` | PUBLIC |
| `McpCatalog` | interface | `export interface McpCatalog {` | PUBLIC |
| `PlanItem` | interface | `export interface PlanItem {` | PUBLIC |
| `PlanUpdate` | interface | `export interface PlanUpdate {` | PUBLIC |
| `ModeChanged` | interface | `export interface ModeChanged {` | PUBLIC |
| `CommandChanged` | interface | `export interface CommandChanged {` | PUBLIC |
| `PluginUiProvider` | interface | `export interface PluginUiProvider {` | PUBLIC |
| `PluginToolUiCard` | type | `export type PluginToolUiCard = "strip" \| "item" \| "file" \| "agent" \| "question" \| "info" \| "peer" \| "hidden" \| "plugin-error";` | PUBLIC |
| `PluginToolUiBody` | type | `export type PluginToolUiBody = "pre" \| "terminal" \| "diff" \| "web-results" \| "web-fetched";` | PUBLIC |
| `PluginToolUiResult` | type | `export type PluginToolUiResult = "text" \| "json" \| "file" \| "match_count" \| "file_count" \| "discover" \| "url" \| "path";` | PUBLIC |
| `PluginToolUiMeta` | interface | `export interface PluginToolUiMeta {` | PUBLIC |
| `PluginToolMetaEntry` | interface | `export interface PluginToolMetaEntry {` | PUBLIC |
| `PluginUiSync` | interface | `export interface PluginUiSync {` | PUBLIC |
| `PluginStateEntry` | interface | `export interface PluginStateEntry {` | PUBLIC |
| `PluginChanged` | interface | `export interface PluginChanged {` | PUBLIC |
| `PluginConfigLoaded` | interface | `export interface PluginConfigLoaded {` | PUBLIC |
| `PluginConfigSaved` | interface | `export interface PluginConfigSaved {` | PUBLIC |
| `PluginInstalled` | interface | `export interface PluginInstalled {` | PUBLIC |
| `PluginInstallError` | interface | `export interface PluginInstallError {` | PUBLIC |
| `PluginInstalledConnector` | interface | `export interface PluginInstalledConnector {` | PUBLIC |
| `PluginInstallConnectorError` | interface | `export interface PluginInstallConnectorError {` | PUBLIC |
| `PluginUninstalled` | interface | `export interface PluginUninstalled {` | PUBLIC |
| `PluginUninstallError` | interface | `export interface PluginUninstallError {` | PUBLIC |
| `MarketInstalled` | interface | `export interface MarketInstalled {` | PUBLIC |
| `MarketInstallError` | interface | `export interface MarketInstallError {` | PUBLIC |
| `MarketCatalogEntry` | interface | `export interface MarketCatalogEntry {` | PUBLIC |
| `MarketCatalog` | interface | `export interface MarketCatalog {` | PUBLIC |
| `PluginEnabled` | interface | `export interface PluginEnabled {` | PUBLIC |
| `PluginEnableError` | interface | `export interface PluginEnableError {` | PUBLIC |
| `PluginDisabled` | interface | `export interface PluginDisabled {` | PUBLIC |
| `PluginDisableError` | interface | `export interface PluginDisableError {` | PUBLIC |
| `PluginAutoActivateSet` | interface | `export interface PluginAutoActivateSet {` | PUBLIC |
| `PluginAutoActivateError` | interface | `export interface PluginAutoActivateError {` | PUBLIC |
| `PluginSetAutoActivateAction` | interface | `export interface PluginSetAutoActivateAction {` | PUBLIC |
| `PluginPendingEntry` | interface | `export interface PluginPendingEntry {` | PUBLIC |
| `PluginConfirmRequest` | interface | `export interface PluginConfirmRequest {` | PUBLIC |
| `ArtifactsUpdate` | interface | `export interface ArtifactsUpdate {` | PUBLIC |
| `ReferencesUpdate` | interface | `export interface ReferencesUpdate {` | PUBLIC |
| `BranchSwitched` | interface | `export interface BranchSwitched {` | PUBLIC |
| `AssistantBoundaryEvent` | interface | `export interface AssistantBoundaryEvent {` | PUBLIC |
| `SystemMessageEvent` | interface | `export interface SystemMessageEvent {` | PUBLIC |
| `CompactStartingInfo` | interface | `export interface CompactStartingInfo {` | PUBLIC |
| `CompactNoticeInfo` | interface | `export interface CompactNoticeInfo {` | PUBLIC |
| `RetryNoticeEvent` | interface | `export interface RetryNoticeEvent {` | PUBLIC |
| `CompactStartingEvent` | interface | `export interface CompactStartingEvent {` | PUBLIC |
| `CompactFailedEvent` | interface | `export interface CompactFailedEvent {` | PUBLIC |
| `CompactEvent` | interface | `export interface CompactEvent {` | PUBLIC |
| `RetryNoticeInfo` | interface | `export interface RetryNoticeInfo {` | PUBLIC |
| `CompactInfo` | interface | `export interface CompactInfo {` | PUBLIC |
| `SystemMessageInfo` | interface | `export interface SystemMessageInfo {` | PUBLIC |
| `SpecSection` | interface | `export interface SpecSection {` | PUBLIC |
| `SpecData` | interface | `export interface SpecData {` | PUBLIC |
| `SpecUpdateEvent` | interface | `export interface SpecUpdateEvent {` | PUBLIC |
| `ReviewData` | interface | `export interface ReviewData {` | PUBLIC |
| `ReviewEvent` | interface | `export interface ReviewEvent {` | PUBLIC |
| `EditProposalData` | interface | `export interface EditProposalData {` | PUBLIC |
| `EditProposal` | interface | `export interface EditProposal {` | PUBLIC |
| `createEmptySessionSnapshot` | function | `export function createEmptySessionSnapshot(): SessionSnapshot {` | PUBLIC |
| `NotificationItem` | interface | `export interface NotificationItem {` | PUBLIC |
| `createEmptyState` | function | `export function createEmptyState(): AppState {` | PUBLIC |
| `DocumentEditResult` | interface | `export interface DocumentEditResult` | PUBLIC |
| `ClientFirmianaStatus` | interface | `export interface ClientFirmianaStatus` | PUBLIC |
| `ClientFirmianaVeto` | interface | `export interface ClientFirmianaVeto` | PUBLIC |
| `ClientFirmianaAuthorize` | interface | `export interface ClientFirmianaAuthorize` | PUBLIC |
| `ClientFirmianaWake` | interface | `export interface ClientFirmianaWake` | PUBLIC |
| `ClientDocumentEdit` | interface | `export interface ClientDocumentEdit` | PUBLIC |
| `ClientMessageFeedback` | interface | `export interface ClientMessageFeedback` | PUBLIC |
| `FirmianaScopeState` | interface | `export interface FirmianaScopeState` | PUBLIC |
| `FirmianaAuthoritySnapshot` | interface | `export interface FirmianaAuthoritySnapshot` | PUBLIC |
| `FirmianaAuthorizeEvent` | interface | `export interface FirmianaAuthorizeEvent` | PUBLIC |
| `FirmianaWakeEvent` | interface | `export interface FirmianaWakeEvent` | PUBLIC |
| `FirmianaVetoEvent` | interface | `export interface FirmianaVetoEvent` | PUBLIC |
| `FirmianaMessageFrame` | interface | `export interface FirmianaMessageFrame` | PUBLIC |

`FirmianaStatusEvent.status.governor` includes `running`, `live_loops`,
`tick_seconds` and the persisted `runs` work log; the Firmiana settings status
light uses `live_loops` together with `engine.proactive.in_flight` to distinguish
an execution-ready heartbeat from one waiting for a live session.

`PluginStateEntry` carries `requires_bins?: string[]` (external CLIs the plugin drives),
`auto_install_bins?: string[]` (the subset the plugin installs itself on activation), and
`bin_status?: Record<string, PluginBinStatus>` where `PluginBinStatus = { installed: boolean;
version?: string }` — the live probe result mirrored from the registry snapshot so CLI rows
show real version + green/red state.

`PluginStateEntry` carries an optional `hidden?: boolean` flag: internal plugins
(registered and active but not user-facing) are filtered out by every plugin
surface, e.g. the market panel's `items()`.

## Plugin-only rules/contributions (sync)

- Removed `ClientListProjectRules`, `ClientSaveGlobalRule`, `ClientDeleteGlobalRule`, `ClientGetGlobalRuleContent`, `ProjectRulesList`, `ProjectRuleEntry`, `GlobalRuleSaved`, `GlobalRuleDeleted`, `GlobalRuleContentEvent`; `GlobalRuleEntry` gained `plugin?` and `description?`; state lost `projectRules` / `viewingGlobalRule`.
- `MCPServerConfig.source` stays `"user"` / `"model"`; built-in Exa search is internal to `web_search` and never emitted into `mcp_servers`.

<!-- sandbox-cli-grants -->
## Plugin option snapshot type

- `PluginStateEntry` carries optional `options?: Record<string, Record<string, boolean>>` (kind → key → enabled), matching `PluginRegistry.snapshot_states`.
- `PluginStateEntry` also carries optional `auth?: PluginAuthDeclaration` and `auth_status?: PluginAuthStatus` mirroring the registry snapshot's declared auth contract and masked live state (`PluginAuthFieldStatus` never includes a saved secret value, only `has_value`).
- Plugin auth wire types: client `ClientPluginAuthGet { name, refresh? }` / `ClientPluginAuthSave { name, values }` / `ClientPluginAuthClear { name }`; server `ServerPluginAuthLoaded` / `ServerPluginAuthSaved` / `ServerPluginAuthCleared` (`name`, `status`) and `ServerPluginAuthError` (`name`, `message`). All are members of `ClientMessage` / `ServerMessage`.

## Compaction placement fields

`Message` notice records carry optional `anchorId`, `anchorMessageId`, and `anchorSegmentIndex`; `CompactStartingInfo` / `CompactStartingEvent` carry the same intra-message fields; `ToolCallState.resultMessageId` stores the persisted tool-result message id so a tool-anchored notice resolves inside its assistant message. All fields are optional/default-safe so restored legacy sessions and events keep working.

## Custom provider helper

`isCustomProviderBackend(backendType)` returns true for `openai_compatible`,
`anthropic_compatible`, and `google_compatible`; `ProviderEntry` exposes the matching
`custom?: boolean` catalog flag. Settings, model selector, pool dialog and provider
dialog all use this single helper for user-defined name / duplicate checks.

## Firmiana watch types

- `ClientFirmianaWatch` (`type: "firmiana_watch"`) requests `op=list | templates | add | remove | check | updates` with optional `watcher_id`, `template_id`, `kind`, `target`, `category`, `name`, `params`, `interval`, `notify_policy`, `limit`.
- `FirmianaWatch` is one watcher row (`id`, `kind`, `target`, `name`, `params`, `interval`, `notify_policy`, `template_id`, health/failure fields); `FirmianaWatchUpdate` is one recent change (`watcher_id`, `name`, `target`, `kind`, `at`, `summary`); `FirmianaWatchTemplate` is one ready-made template (`id`, `kind`, `label`, `description`, `category`, `target`, `target_label`, `params`, `interval`, `notify_policy`, `tags`).
- `FirmianaStatusEvent.status` carries optional `watches?: FirmianaWatch[]` and `watch_updates?: FirmianaWatchUpdate[]`; `FirmianaWatchEvent` (`{ result, error }`) is the reply frame for `firmiana_watch` and is part of `ServerEvent`. `ClientFirmianaWatch` is part of `ClientMessage`.

## Prompt cache report event

`PromptCacheReportEvent` (`type: "prompt_cache"`) mirrors `PromptCacheReported.to_payload()` fields for the renderer; it is part of `ServerEvent`, `SessionReady.prompt_cache`, `SessionSnapshot.promptCacheReport` and `AppState.promptCacheReport`.
