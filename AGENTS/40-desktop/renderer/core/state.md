# `desktop/renderer/src/core/state.ts`


| Field | Value |

|---|---|

| Size | 3314 lines |

| Source | [state.ts](../../../../desktop/renderer/src/core/state.ts) |


## Unbound new-chat adoption

`adoptSessionId(id)` binds the active empty `""` snapshot to the backend session id a first run resolved to: when the `""` snapshot holds optimistic messages / running state and the target snapshot is empty, they move to `id`, the `""` slot is reset, and `setSessionId(id)` emits. A no-op once a non-empty session id is already active. Used by `stream.ts` when the first frame of a locally-started run arrives under a server-resolved id.

## Compaction notice placement

`restoreMessages` / `appendCompactNotice` preserve the backend placement fields
`anchorId`, `anchorMessageId`, `anchorSegmentIndex` on `Message` notice records;
`addCompactStartingEvent` carries the same intra-message fields for the live
indicator. Restored tool-result entries record `ToolCallState.resultMessageId`
so an inline notice anchored to a tool result can still be located inside the
assistant message that owns it. During a running-session reload a live streaming
assistant that matches a committed assistant (including one whose turn merged
post-compact continuation into the same message) folds into that committed
message instead of being re-inserted after the notice.

## History visibility and optimistic deletion

`allSessions` is the single canonical dual-channel session store: `setAllSessions` replaces/merges it, `setSessionsList(sessions, channel)` replaces one channel's slice and the visible sidebar list in one pass, and `getChannelSessions(channel)` returns a channel's canonical rows for mode-switch seeding and tray projection. `_filterVisibleSessions` is the one visibility contract hiding zero-message shells (`message_count <= 0`), external-channel rows, autonomy self-runs, invalid channels, and renderer-deleted tombstones. `publishTraySessions` derives the tray payload from `allSessions` + `workspaces` through `buildTraySessionData` whenever `update()` touches `allSessions`/`sessionsList`/`workspaces`, publishing one `traySessionsPublish` IPC snapshot — there is no separate tray cache. `markSessionDeleted` records a bounded deleted-session tombstone and calls `removeSessionById`, which filters the session from `sessionsList`, `allSessions`, and `automationHistory`, updates the list/all-session signatures so stale pushes cannot resurrect it, evicts its session scope, clears any pending rollback edit, and the update hook republishes the tray. `isSessionDeleted` exposes the tombstone filter to stream row sync. `realUserMessages` ignores synthetic user messages.

## Exports


| Symbol | Kind | Declaration | Visibility |

|---|---|---|---|
| `getMutationRev` | function | `export function getMutationRev(): number {` | PUBLIC |
| `notifyStateRefresh` | function | `export function notifyStateRefresh(): void {` | PUBLIC |

| `getState` | function | `export function getState(): Readonly<AppState> {` | PUBLIC |

| `subscribe` | function | `export function subscribe(fn: Listener, keys?: KeyList): () => void {` | PUBLIC |

| `batch` | function | `export function batch<T>(fn: () => T): T {` | PUBLIC |

| `setConnected` | function | `export function setConnected(v: boolean): void {` | PUBLIC |

| `setSessionId` | function | `export function setSessionId(id: string): void {` | PUBLIC |

| `adoptSessionId` | function | `export function adoptSessionId(id: string): void` | PUBLIC |

| `setActiveModelIndex` | function | `export function setActiveModelIndex(idx: number): void {` | PUBLIC |

| `markModelIndexSynced` | function | `export function markModelIndexSynced(sessionId?: string): void {` | PUBLIC |

| `recordSessionModel` | function | `export function recordSessionModel(idx: number): void {` | PUBLIC |

| `realUserMessages` | function | `export function realUserMessages(messages: readonly Message[]): Message[] {` | PUBLIC |

| `addMessage` | function | `export function addMessage(msg: Message, sessionId = state.sessionId): void {` | PUBLIC |

| `toolCallMatchesId` | function | `export function toolCallMatchesId(tc: ToolCallState, id: string \| undefined): boolean {` | PUBLIC |

| `mergeSubAgentMessages` | function | `export function mergeSubAgentMessages(existing: Message[] \| undefined, incoming: Message[]): Message[] {` | PUBLIC |

| `restoreMessages` | function | `export function restoreMessages(rawMessages: Array<{ role: string; content: string \| Array<{ type: string; text: string }>; tool_…` | PUBLIC |

| `snapshotMatchesLiveTail` | function | `export function snapshotMatchesLiveTail(` | PUBLIC |

| `loadSessionMessages` | function | `export function loadSessionMessages(` | PUBLIC |

| `prependSessionMessages` | function | `export function prependSessionMessages(` | PUBLIC |

| `rememberRollbackEditTarget` | function | `export function rememberRollbackEditTarget(message: Message, userIdx: number): void {` | PUBLIC |

| `clearPendingRollbackEdit` | function | `export function clearPendingRollbackEdit(): void {` | PUBLIC |

| `hasPendingRollbackEdit` | function | `export function hasPendingRollbackEdit(sessionId?: string): boolean {` | PUBLIC |

| `applyPendingRollbackEdit` | function | `export function applyPendingRollbackEdit<T extends { role?: string; content?: string \| Array<{ type: string; text: string }>; id?…` | PUBLIC |

| `clearMessages` | function | `export function clearMessages(sessionId = state.sessionId): void {` | PUBLIC |

| `beginThinking` | function | `export function beginThinking(): void {` | PUBLIC |

| `finishThinking` | function | `export function finishThinking(): void {` | PUBLIC |

| `addUserMessage` | function | `export function addUserMessage(content: string, mode?: string, fileRefs?: { name: string; size: number; icon: string; path?: strin…` | PUBLIC |

| `startAssistantMessage` | function | `export function startAssistantMessage(sessionId = state.sessionId): Message {` | PUBLIC |

| `recordSegment` | function | `export function recordSegment(kind: TimelineSegment["kind"], toolId?: string, sessionId = state.sessionId): void {` | PUBLIC |

| `getLastAssistantMessage` | function | `export function getLastAssistantMessage(sessionId = state.sessionId): Message \| undefined {` | PUBLIC |

| `appendContent` | function | `export function appendContent(content: string): void {` | PUBLIC |

| `appendTextDelta` | function | `export function appendTextDelta(text: string, sessionId = state.sessionId): void {` | PUBLIC |

| `appendThinkingDelta` | function | `export function appendThinkingDelta(text: string, sessionId = state.sessionId): void {` | PUBLIC |
| `appendFirmianaTextBlock` | function | `export function appendFirmianaTextBlock(text: string, sessionId = state.sessionId): void {` | PUBLIC |
| `beginQueuedTurn` | function | `export function beginQueuedTurn(prompt: string, mode?: string): void {` | PUBLIC |

| `appendThinking` | function | `export function appendThinking(text: string): void {` | PUBLIC |

| `cacheHitRateFromUsage` | function | `export function cacheHitRateFromUsage(u: Record<string, unknown> \| null \| undefined): number \| undefined {` | PUBLIC — computes the latest-turn cache hit rate; uses `input_tokens_total` when present and repairs legacy Anthropic-style / double-counted OpenAI-style payloads. |
| `finishAssistantMessage` | function | `export function finishAssistantMessage(tokenUsage?: TurnTokenUsage, session…` | PUBLIC |

| `addToolCall` | function | `export function addToolCall(tc: ToolCallState, sessionId = state.sessionId): void {` | PUBLIC |

| `updateToolCall` | function | `export function updateToolCall(` | PUBLIC |

## Display sanitization and sub-agent breadcrumbs

`restoreMessages()` and `loadSessionMessages()` pass every restored tool result
through `stripToolResultEnvelopes()` before storing it, so model-facing
`<untrusted_tool_result>` / `[encre.safety]` fences never enter UI state
regardless of which view renders the tool call later. Sub-agent breadcrumb
entries carry an optional `taskIndex?: number` (`SubAgentBreadcrumbEntry`), so
navigating back to a multi-task agent card restores the exact focused task
instead of flattening all tasks into one transcript.

`loadSessionMessages(raw, sid, opts)` accepts `{ userIndexOffset?, silent? }`: the offset keeps per-user storage keys aligned during tail-first opens, and `silent` lets `prependSessionMessages` transform one history page without an intermediate emit. A resumed live-stream overlay message (`is_live_stream`) restores as `isStreaming: true` so subsequent deltas keep painting into the same bubble. `prependSessionMessages(raw, sid, { userIndexOffset })` preserves the live snapshot's artifacts/compact events/retry notice and token usage, splices the transformed page in front, then syncs and emits once (viewport anchoring is handled by the Chat incremental prepend path, not state).

| `setSessionState` | function | `export function setSessionState(state_val: string, sessionId = state.sessionId): void {` | PUBLIC |

| `setActiveToolId` | function | `export function setActiveToolId(id: string \| null): void {` | PUBLIC |

| `setSubAgentView` | function | `export function setSubAgentView(tc: import("./types.js").ToolCallState \| null): void {` | PUBLIC |

| `getSubAgentBreadcrumb` | function | `export function getSubAgentBreadcrumb(): SubAgentBreadcrumbEntry[] {` | PUBLIC |

| `pushSubAgentBreadcrumb` | function | `export function pushSubAgentBreadcrumb(entry: SubAgentBreadcrumbEntry): void {` | PUBLIC |

| `popSubAgentBreadcrumb` | function | `export function popSubAgentBreadcrumb(): SubAgentBreadcrumbEntry \| null {` | PUBLIC |

| `clearSubAgentBreadcrumb` | function | `export function clearSubAgentBreadcrumb(): void {` | PUBLIC |

| `resetToSubAgentBreadcrumbIndex` | function | `export function resetToSubAgentBreadcrumbIndex(index: number): SubAgentBreadcrumbEntry \| null {` | PUBLIC |

| `setSettings` | function | `export function setSettings(settings: Record<string, unknown>): void {` | PUBLIC |

| `setSearchFilter` | function | `export function setSearchFilter(f: SearchFilter): void {` | PUBLIC |

| `isEnabled` | function | `export function isEnabled(value: unknown): boolean {` | PUBLIC |

| `setPermissionPolicies` | function | `export function setPermissionPolicies(policies: import("./types.js").PermissionPolicies): void {` | PUBLIC |

| `openRoutedLink` | function | `export async function openRoutedLink(rawUrl: string, label?: string): Promise<boolean> {` | PUBLIC |

| `setTheme` | function | `export function setTheme(theme: "dark" \| "light"): void {` | PUBLIC |

| `setThemePreference` | function | `export function setThemePreference(pref: "system" \| "dark" \| "light"): void {` | PUBLIC |
| `THEME_SKINS` | constant | `export const THEME_SKINS = ["ink", "song", "indigo", "zhu"] as const;` | PUBLIC |
| `LEGACY_SKIN_MAP` | constant | `export const LEGACY_SKIN_MAP: Record<string, string>` — pre-V6 skin ids (`spring`/`autumn`/`sunset`/`honey`→`zhu`, `winter`→`indigo`, `grass`→`song`) mapped to their replacement; consumed wherever a persisted skin id is read (stream.ts backend restore; index.html and main.ts keep their own inline copies). | PUBLIC |
| `setThemeSkin` | function | `export function setThemeSkin(skin: string): void {` | PUBLIC |

| `generateId` | function | `export function generateId(): string {` | PUBLIC |

| `findToolCall` | function | `export function findToolCall(id: string, sessionId = state.sessionId): ToolCallState \| null {` | PUBLIC |

| `setTelemetry` | function | `export function setTelemetry(data: TelemetryData, sessionId = state.sessionId): void {` | PUBLIC |

| `setUsageStats` | function | `export function setUsageStats(data: UsageStatsData \| null): void {` | PUBLIC |

| `setTokenUsage` | function | `export function setTokenUsage(data: TokenUsage, sessionId = state.sessionId): void {` | PUBLIC |

| `addAttachments` | function | `export function addAttachments(items: AttachmentMeta[]): void {` | PUBLIC |

| `clearAttachments` | function | `export function clearAttachments(): void {` | PUBLIC |

| `removeAttachment` | function | `export function removeAttachment(path: string): void {` | PUBLIC |

| `setPlanItems` | function | `export function setPlanItems(items: PlanItem[], sessionId = state.sessionId): void {` | PUBLIC |

| `setGoalModeActive` | function | `export function setGoalModeActive(active: boolean, sessionId = state.sessionId): void {` | PUBLIC |

| `updatePlanItem` | function | `export function updatePlanItem(id: string, patch: Partial<PlanItem>): void {` | PUBLIC |

| `setArtifacts` | function | `export function setArtifacts(artifacts: import("./types.js").ArtifactItem[], sessionId = state.sessionId): void {` | PUBLIC |

| `appendArtifacts` | function | `export function appendArtifacts(newArtifacts: import("./types.js").ArtifactItem[], sessionId = state.sessionId): void {` | PUBLIC |

| `setReferences` | function | `export function setReferences(references: import("./types.js").ReferenceItem[], sessionId = state.sessionId): void {` | PUBLIC |

| `appendReferences` | function | `export function appendReferences(newRefs: import("./types.js").ReferenceItem[], sessionId = state.sessionId): void {` | PUBLIC |

| `addCompactStartingEvent` | function | `export function addCompactStartingEvent(` | PUBLIC |

| `clearCompactStartingEvents` | function | `export function clearCompactStartingEvents(noticeId = "", sessionId = state.sessionId): void {` | PUBLIC |

| `appendCompactNotice` | function | `export function appendCompactNotice(` | PUBLIC |

| `setRetryNotice` | function | `export function setRetryNotice(info: import("./types.js").RetryNoticeInfo, sessionId = state.sessionId): void {` | PUBLIC |

| `clearRetryNotice` | function | `export function clearRetryNotice(sessionId = state.sessionId): void {` | PUBLIC |

| `addCompactEvent` | function | `export function addCompactEvent(evt: import("./types.js").CompactInfo, sessionId = state.sessionId): void {` | PUBLIC |

| `setAgentState` | function | `export function setAgentState(agentState: import("./types.js").AgentStateSnapshot, sessionId = state.sessionId): void {` | PUBLIC |

| `clearCompactEvents` | function | `export function clearCompactEvents(): void {` | PUBLIC |

| `addSystemMessage` | function | `export function addSystemMessage(info: { content: string; kind: string; sessionId: string }): void {` | PUBLIC |

| `updateSpec` | function | `export function updateSpec(spec: any, sessionId?: string): void {` | PUBLIC |

| `updateReview` | function | `export function updateReview(data: import("./types.js").ReviewData \| null, sessionId?: string): void {` | PUBLIC |

| `resetChat` | function | `export function resetChat(): void {` | PUBLIC |

| `addNotification` | function | `export function addNotification(item: NotificationItem): void {` | PUBLIC |

| `showToast` | function | `export function showToast(` | PUBLIC |

| `markNotificationsRead` | function | `export function markNotificationsRead(): void {` | PUBLIC |

| `markOneNotificationRead` | function | `export function markOneNotificationRead(id: string): void {` | PUBLIC |

| `dismissNotification` | function | `export function dismissNotification(id: string): void {` | PUBLIC |

| `clearAllNotifications` | function | `export function clearAllNotifications(): void {` | PUBLIC |

| `getUnreadCount` | function | `export function getUnreadCount(): number {` | PUBLIC |

| `initNotificationPersistence` | function | `export async function initNotificationPersistence(onLoaded?: () => void): Promise<void> {` | PUBLIC |

| `setAvailableModels` | function | `export function setAvailableModels(models: string[]): void {` | PUBLIC |

| `setInputMode` | function | `export function setInputMode(mode: string): void {` | PUBLIC |

| `restoreInputModeChip` | function | `export function restoreInputModeChip(mode: string): void {` | PUBLIC |

| `restoreInputCommandChip` | function | `export function restoreInputCommandChip(name: string): void {` | PUBLIC |

| `setAllSessions` | function | `export function setAllSessions(` | PUBLIC |

| `getChannelSessions` | function | `export function getChannelSessions(channel: "normal" \| "workspace"): import("./types.js").SessionEntryData[] {` | PUBLIC |

| `setSessionsList` | function | `export function setSessionsList(` | PUBLIC |

| `setArchivedSessions` | function | `export function setArchivedSessions(sessions: import("./types.js").SessionEntryData[]): void {` | PUBLIC |

| `removeArchivedSessionById` | function | `export function removeArchivedSessionById(sessionId: string): void {` | PUBLIC |

| `removeSessionById` | function | `export function removeSessionById(sessionId: string): void {` | PUBLIC |
| `isSessionDeleted` | function | `export function isSessionDeleted(sessionId: string): boolean {` | PUBLIC |
| `markSessionDeleted` | function | `export function markSessionDeleted(sessionId: string): void {` | PUBLIC |

| `setAutomationHistory` | function | `export function setAutomationHistory(history: any[]): void {` | PUBLIC |

| `setAutomationJobs` | function | `export function setAutomationJobs(jobs: any[]): void {` | PUBLIC |

| `getAppliedSearchSeq` | function | `export function getAppliedSearchSeq(): number {` | PUBLIC |

| `setSearchResults` | function | `export function setSearchResults(results: import("./types.js").SearchResultEntry[]): void {` | PUBLIC |

| `applySearchResults` | function | `export function applySearchResults(seq: number, results: import("./types.js").SearchResultEntry[]): void {` | PUBLIC |

| `setModelConfigs` | function | `export function setModelConfigs(models: import("./types.js").ModelConfigMeta[], activeIndex: number): void {` | PUBLIC |

| `setProviders` | function | `export function setProviders(providers: import("./types.js").ProviderConfigMeta[]): void {` | PUBLIC |

| `locateModelInProviders` | function | `export function locateModelInProviders(flatIdx: number): { providerIdx: number; modelIdx: number } \| null {` | PUBLIC |

| `setSkillsList` | function | `export function setSkillsList(skills: import("./types.js").SkillInfo[]): void {` | PUBLIC |

| `setEnabledSkills` | function | `export function setEnabledSkills(skills: string[]): void {` | PUBLIC |

| `setMcpServers` | function | `export function setMcpServers(servers: import("./types.js").MCPServerConfig[]): void {` | PUBLIC |

| `setCustomCommands` | function | `export function setCustomCommands(commands: import("./types.js").CustomCommand[]): void {` | PUBLIC |

| `setQueuedPrompts` | function | `export function setQueuedPrompts(items: QueuedPrompt[]): void {` | PUBLIC |

| `clearQueuedPrompts` | function | `export function clearQueuedPrompts(): void {` | PUBLIC |

| `removeLastMessage` | function | `export function removeLastMessage(): void {` | PUBLIC |

| `truncateToUserMessage` | function | `export function truncateToUserMessage(userIdx: number): boolean {` | PUBLIC |

| `setSubAgents` | function | `export function setSubAgents(agents: import("./types.js").SubAgentConfig[]): void {` | PUBLIC |

| `setAgentConfig` | function | `export function setAgentConfig(config: {` | PUBLIC |

| `setWorkspaces` | function | `export function setWorkspaces(workspaces: import("./types.js").WorkspaceEntry[]): void {` | PUBLIC |

| `setActiveWorkspace` | function | `export function setActiveWorkspace(path: string): void {` | PUBLIC |

| `setSessionFilesDir` | function | `export function setSessionFilesDir(sessionId: string, dir: string): void {` | PUBLIC |

| `setWorkspaceConfig` | function | `export function setWorkspaceConfig(path: string, config: import("./types.js").WorkspaceConfig): void {` | PUBLIC |

| `setWorkspaceMode` | function | `export function setWorkspaceMode(mode: "workspace" \| "normal"): void {` | PUBLIC |

| `updateContextUsage` | function | `export function updateContextUsage(` | PUBLIC |

| `updatePromptCacheReport` | function | `export function updatePromptCacheReport(report: PromptCacheReportEvent \| null, sessionId?: string): void {` | PUBLIC |

| `setGitignoreContent` | function | `export function setGitignoreContent(content: string): void {` | PUBLIC |

| `setLibraryTree` | function | `export function setLibraryTree(nodes: import("./types.js").LibraryNode[]): void {` | PUBLIC |

| `setLibraryContent` | function | `export function setLibraryContent(content: { id: string; content: string } \| null): void {` | PUBLIC |

| `setGatewayStatus` | function | `export function setGatewayStatus(status: import("./types.js").GatewayStatusData \| null): void {` | PUBLIC |

| `setToolsInfo` | function | `export function setToolsInfo(info: import("./types.js").ToolsInfo): void {` | PUBLIC |

| `setModelCatalog` | function | `export function setModelCatalog(catalog: import("./types.js").ModelCatalog): void {` | PUBLIC |

| `setMcpCatalog` | function | `export function setMcpCatalog(catalog: import("./types.js").McpCatalog): void {` | PUBLIC |

| `setMemoryList` | function | `export function setMemoryList(entries: import("./types.js").MemoryEntry[]): void {` | PUBLIC |

| `setMemoryDetail` | function | `export function setMemoryDetail(detail: { path: string; content: string; error?: string } \| null): void {` | PUBLIC |

| `setMemoryGraph` | function | `export function setMemoryGraph(graph: { nodes: import("./types.js").MemoryGraphNode[]; edges: import("./types.js").MemoryGraphEdge…` | PUBLIC |

| `pushEvolutionEvent` | function | `export function pushEvolutionEvent(evt: import("./types.js").EvolutionEventRecord): void {` | PUBLIC |

| `setGlobalRulesList` | function | `export function setGlobalRulesList(rules: import("./types.js").GlobalRuleEntry[]): void {` | PUBLIC |


| `setModeHooksList` | function | `export function setModeHooksList(` | PUBLIC |

| `setModeHooksWorkspaces` | function | `export function setModeHooksWorkspaces(` | PUBLIC |


| `setProfile` | function | `export function setProfile(profile: import("./types.js").ProfileData \| null): void {` | PUBLIC |

| `setPendingPermission` | function | `export function setPendingPermission(` | PUBLIC |

| `setTempChat` | function | `export function setTempChat(v: boolean): void {` | PUBLIC |

| `markTempChatSession` | function | `export function markTempChatSession(sessionId: string): void {` | PUBLIC |

| `isTempChatSession` | function | `export function isTempChatSession(sessionId: string): boolean {` | PUBLIC |

| `markExternalChannelSession` | function | `export function markExternalChannelSession(sessionId: string): void {` | PUBLIC |

| `isExternalChannelSession` | function | `export function isExternalChannelSession(sessionId: string): boolean {` | PUBLIC |

| `switchBranch` | function | `export function switchBranch(branchId: string, sessionId = state.sessionId): void {` | PUBLIC |

| `setBranchState` | function | `export function setBranchState(` | PUBLIC |

| `setBranches` | function | `export function setBranches(branches: BranchMeta[], activeBranchId: string, sessionId = state.sessionId): void {` | PUBLIC |

| `removeBranchMessages` | function | `export function removeBranchMessages(removedIds: Set<string>, sessionId = state.sessionId): void {` | PUBLIC |

| `setWorkflowState` | function | `export function setWorkflowState(partial: {` | PUBLIC |

| `updateWorkflowTask` | function | `export function updateWorkflowTask(info: {` | PUBLIC |

| `hasCachedSessionMessages` | function | `export function hasCachedSessionMessages(sessionId?: string): boolean {` | PUBLIC |

## INTERNAL — non-exported functions


`loadSearchFilter`, `getSessionKey`, `getOrCreateSessionSnapshot`, `getSessionSnapshot`, `syncActiveSessionState`, `syncSessionState`, `preserveDoneStates`, `emit`, `update`, `isSessionLive`, `extractMessageText`, `splitParallelTaskGroups`, `restoreToolCalls`, `restoredToolError`, `indexToolCalls`, `findRestoredToolCall`, `lastRealUserTurn`, `resolveToolCall`, `scheduleNotificationSave`, `debouncePersist`, `persistNotifications`, `publishTraySessions`, `_scheduleFlush`, `_hash32`, `_sessionsSignature`

## Plugin-only rules/contributions (sync)

- `setProjectRulesList` and `setViewingGlobalRule` removed; `setGlobalRulesList` now stores plugin-contributed rules.
