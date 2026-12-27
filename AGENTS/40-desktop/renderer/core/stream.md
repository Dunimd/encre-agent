# `desktop/renderer/src/core/stream.ts`

| Field | Value |
|---|---|
| Size | 3968 lines |
| Source | [stream.ts](../../../../desktop/renderer/src/core/stream.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `onWechatScanResult` | function | `export function onWechatScanResult(cb: (event: WechatScanResultEvent) => void): void {` | PUBLIC |
| `onAutomationJobs` | function | `export function onAutomationJobs(cb: (jobs: any[]) => void): void {` | PUBLIC |
| `onAutomationHistory` | function | `export function onAutomationHistory(cb: (history: any[]) => void): void {` | PUBLIC |
| `onAutomationJobCreated` | function | `export function onAutomationJobCreated(cb: (job: any) => void): void {` | PUBLIC |
| `onAutomationJobUpdated` | function | `export function onAutomationJobUpdated(cb: () => void): void {` | PUBLIC |
| `onAutomationShowResult` | function | `export function onAutomationShowResult(cb: (data: any) => void): void {` | PUBLIC |
| `onAutomationJobCancelled` | function | `export function onAutomationJobCancelled(cb: (jobId: string) => void): void {` | PUBLIC |
| `onAutomationStreamEvent` | function | `export function onAutomationStreamEvent(cb: (event: import("./types.js").AutomationStreamEvent) => void): void {` | PUBLIC |
| `setRequestedSessionId` | function | `export function setRequestedSessionId(sid: string, requestId = ""): void {` | PUBLIC |
| `isResumePending` | function | `export function isResumePending(sid: string): boolean {` | PUBLIC |
| `refreshAllData` | function | `export function refreshAllData(): void {` | PUBLIC |
| `pullBootData` | function | `export function pullBootData(): void {` | PUBLIC |
| `init` | function | `export function init(c: Chat, t: Tools, p: Permissions, s?: Settings): void {` | PUBLIC |
| `waitForModelValidation` | function | `export function waitForModelValidation(modelId: string, requestId?: string): Promise<any> {` | PUBLIC |
| `waitForModelsFetched` | function | `export function waitForModelsFetched(): Promise<string[]> {` | PUBLIC |
| `sessionsArrived` | function | `export function sessionsArrived(): boolean {` | PUBLIC |
| `holdNonCriticalPlanes` | function | `export function holdNonCriticalPlanes(): void {` | PUBLIC |
| `releaseNonCriticalPlanes` | function | `export function releaseNonCriticalPlanes(): void {` | PUBLIC |
| `handleEvent` | function | `export function handleEvent(event: ServerEvent): void {` | PUBLIC |
| `downloadMarkdownFile` | function | `export function downloadMarkdownFile(markdown: string, filename: string): void {` | PUBLIC |

## INTERNAL — non-exported functions

`resyncActiveSession`, `handlePluginConfirmQueue`, `handleDataBegin`, `handleDataShard`, `handleDataEnd`, `resolveActiveModelIndex`, `applyConfigSnapshot`, `normalizePermissionPolicies`, `normalizePolicyValue`, `markArrived`, `_adoptWireVersion`, `_flushFirmianaPendingText`, `_hasSessionId`, `_pluginStatesSignature`, `_shouldRejectSessionScopedEvent`, `_isSessionBoundStreamEvent`, `_requiresExplicitSessionId`, `_ensureAssistantMessage`, `_eventSessionId`, `_planePriority`, `_scheduleColdDrain`, `_drainColdPlanes`, `_hasOtherActiveAgentCall`, `_syncSubAgentView`, `_syncSessionEntry`

## Sub-agent stream updates

`_syncSubAgentView()` re-anchors the focused sub-agent view to the latest tool
call and resolves its task selection with `resolveSubAgentTaskIndex()`: an
explicit task selection is preserved and a multi-task run defaults to its first
task. It also keeps the matching breadcrumb entry's label and `taskIndex` in
sync (preserving the parent session recorded at open time), and adds a missing
breadcrumb entry if a view somehow has none. `tool_result` is passed through
`stripToolResultEnvelopes()` before being stored. `session_ready` honors
`window.__pendingSubAgentBreadcrumb` to reopen the exact `(toolCallId, taskIndex)`
after resuming the parent session from a session-backed sub-agent. It accepts
`channel === "sub_agent"` frames only when they answer the pending breadcrumb
open for that exact child session id; any stray sub-agent transcript frame is
rejected before touching session state and the current root session is
re-requested if needed, so a raw child transcript can never replace the main
session page. A completed (`state !== "running"`) child reply is attached
in-place to the pending tool call and `subAgentView` (`state.restoreMessages`)
without changing `sessionId` or the root transcript; only a still-running child
uses the session-backed stream path.

## Sub-agent auto-open batches

With `sub_agent_auto_open_view` enabled (default), `tool_call_start` auto-opens
only the first `agent` call of a concurrent batch: `_hasOtherActiveAgentCall()`
returns true for later siblings, so they never replace the first view. The
auto-opened view is pushed onto the mandatory breadcrumb stack first (same
`pushSubAgentBreadcrumb` path as a manual open, with `subAgentCrumbName()` and the
first task index), so every sub-agent view — automatic or manual — lives in the
session-bar breadcrumb. The auto-opened view stays on that first call until every
active agent call in the batch has finished; only then does `tool_result` clear
`_subAgentAutoOpenId` and return to the main transcript, and it does so only
when the active session is still the root session recorded in
`_subAgentAutoOpenRootSid`. If the UI has moved into a session-backed child, the
breadcrumb/view is left intact so the child transcript can never surface as the
main page. When the parent later launches a new batch, its first call auto-opens
again. A user-selected view, an
explicit return to the main transcript (`__subAgentAutoOpenDismissed`), or a
disabled setting is never overridden.

## Settings snapshot restoration

`applyConfigSnapshot()` merges `cfg.ui_settings` wholesale into `state.settings`; it no
longer owns a hand-maintained `_generalKeys` allowlist or a special `startup_session_mode`
branch. The backend builds this bag from the single `config_store.PANEL_SETTING_KEYS` set
using the process-global default config (not the requested session's potentially stale
snapshot) and also includes every key in the `plugin_config` group. Consequently, full
`config_data` frames and incremental `config_patch` frames restore first-party and plugin
settings through the same path. A missing or non-object `ui_settings` value is a no-op,
and `null` entries are skipped.

## Firmiana frames

Firmiana (`firmiana-main`) is an ordinary conversation, so `handleEvent()` applies the
same session-scope filters as any other session: no Firmiana-specific drop exists.
`firmiana_message` is the proactive push from the backend; it is appended through
`state.addMessage(msg, event.session_id)`, i.e. it renders as a normal
assistant bubble and only lands live while its own conversation is open.
Every `session_ready` also re-derives `setFirmianaMode(nextSid === FIRMIANA_SESSION_ID)`,
so the messenger presentation follows whichever session the user landed on.

Answers in that conversation are not streamed: `text_delta` only accumulates
into `_firmianaPendingText` and `state.appendTextDelta` runs once per completed
block. `_flushFirmianaPendingText()` is called at every segment boundary —
`thinking_delta`, `tool_call_start`, `finish`, `error`, `run_started` and
`queued_run_started` — so each assistant block appears whole, in order, and
never grows token by token. Every other session keeps the ordinary delta path.

## Boot placeholder and session commit

The backend sends a **boot placeholder** `session_ready` immediately on connect so the UI can paint chrome before any history loads; it carries no `messages` key and no `request_id`, and is followed by a real `session_ready` (with `messages`) for the session it resumes. The handler therefore commits the session (`state.setSessionId`) only when the event has `messages` (a real load) or `request_id` (a user-requested reply). Committing the placeholder instead made the real resumed session — a different sid — look like a stray sid and get rejected, discarding the loaded history.

Plugin lifecycle and market-catalogue frames compute one signature per event and
pass it to their stores and DOM listeners. An unchanged lifecycle snapshot does
not reset the plugin UI; only a non-cached, genuinely changed snapshot does.
A changed `plugin_changed` snapshot requests `get_config` with the currently
displayed `session_id`, so plugin-contributed skills/sub-agents and their config
panels refresh together through the normal `config_data` path.

## Plugin-only rules/contributions (sync)

- No longer sends `list_project_rules`; no `project_rules_list` / `global_rule_saved` / `global_rule_deleted` / `global_rule_content` frames are applied.
- MCP server normalization keeps the original field set (`type`, `url`, `command`, `args`, `cwd`, `env`, `disabled`); built-in Exa search is internal to `web_search` and does not appear in `mcp_servers`.
- Connector install replies (`plugin_installed_connector`, `plugin_install_connector_error`) ride the same lifecycle DOM events as other plugin installs (`encre-plugin-lifecycle-ok` / `-error`).


Workflow and team `agent` calls are the exception to breadcrumb auto-open: with `sub_agent_auto_open_view` enabled the first call of a batch opens the right-hand Workflow/Team sidebar tab (`__openOrchestrationSidebar(id)`) instead of pushing a breadcrumb entry.
