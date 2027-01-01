# `desktop/renderer/src/core/stream.ts`

| Field | Value |
|---|---|
| Size | 4220 lines |
| Source | [stream.ts](../../../../desktop/renderer/src/core/stream.ts) |

`handleEvent` forwards server frame `plugin_auth_required` as DOM event `encre-plugin-auth-required` (`detail: {name, display_name, stage, message}`), consumed by `features/plugin_auth.ts` to open the shared login card.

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
| `getSessionLoadPhase` | function | `export function getSessionLoadPhase(sid: string = state.getState().sessionId): SessionLoadPhase {` | PUBLIC |
| `onSessionLoadChange` | function | `export function onSessionLoadChange(cb: () => void): void {` | PUBLIC |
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

`resyncActiveSession`, `handlePluginConfirmQueue`, `handleDataBegin`, `handleDataShard`, `handleDataEnd`, `resolveActiveModelIndex`, `applyConfigSnapshot`, `normalizePermissionPolicies`, `normalizePolicyValue`, `markArrived`, `_adoptWireVersion`, `_flushFirmianaPendingText`, `_hasSessionId`, `_pluginStatesSignature`, `_shouldRejectSessionScopedEvent`, `_isSessionBoundStreamEvent`, `_requiresExplicitSessionId`, `_ensureAssistantMessage`, `_eventSessionId`, `_planePriority`, `_scheduleColdDrain`, `_drainColdPlanes`, `_hasOtherActiveAgentCall`, `_syncSubAgentView`, `_syncSessionEntry`, `_markResumePending`

## Unbound new-chat run adoption and deletion recovery

`code === "busy"` frames without an `operation` are prompt-queue notices and stay silent; any operation-tagged busy frame (`delete_message`, `edit_message`, …) is surfaced as an error and triggers authoritative resync like other operation-level failures.

Before `_shouldRejectSessionScopedEvent` runs in `handleEvent`, any session-bound stream frame (`_isSessionBoundStreamEvent`, e.g. `run_started` / text / `finish`) arriving for a non-empty `session_id` while the UI is on the empty `""` slot **and locally running** is adopted via `state.adoptSessionId(sid)` + `state.setSessionState("running", sid)`. This keeps a server-resolved first run painting into the active transcript instead of being dropped as background traffic; idle empty chats never adopt. In the `session_deleted` handler, after requesting the automation history refresh, `_requestFreshSessionIfUnbound()` sends a `new_session` with a fresh `request_id` whenever the viewed slot is unbound and no other session request is in flight, so post-delete empty chats are bound to a real backend-announced session. Backed by `_touch_active_session()` in protocol handlers: automation CRUD/history only touches the resident session and never mints a hidden persisted session.

## Sidebar live sync

`_syncSessionEntry` counts only real user messages for `message_count`/preview. Existing rows preserve their count when a partial snapshot has no user turns; a previously unseen session with zero real user messages is never inserted into the sidebar, and deleted-session tombstones are never re-added by late stream events. `sessions_all` always replaces the sidebar list for the current mode (even when authoritative slice is empty) so stale/deleted rows cannot linger.

## Session loading phase (single source of truth)

`_pendingResumes` is the only resume handshake state, mutated only through `_markResumePending(sid, pending)`. `getSessionLoadPhase(sid)` is the single derived query consumed by both App and Chat: `"ready"` (no pending resume), `"loading"` (pending and no cached transcript snapshot), or `"refreshing"` (pending but a cached snapshot exists, or the freshly loaded transcript is waiting to be painted). `setRequestedSessionId` writes the pending entry and `onSessionLoadChange(cb)` notifies App whenever the set changes; Chat and App share this one query with no duplicate predicates. Firmiana (`firmiana-main`) is deliberately never marked pending: it opens through the normal `resumeSession` flow and adopts the authoritative `session_ready` snapshot without the pending transcript overlay.

`session_ready` clears the pending marker only **after** the resolved transcript is ready for paint, so the whole-content overlay can never uncover a blank frame: empty sessions clear before `chat.renderForce()` paints the welcome screen; restored transcripts with ≤20 messages `renderForce()` synchronously then clear; larger transcripts schedule `requestRender()` (the scheduler's rAF) and clear in a follow-up `requestAnimationFrame`, after that paint has committed. Failed resumes clear the marker and force a render so the cleared tape becomes the welcome screen instead of staying blank.

## History backfill pages

Tail-first opens keep the recent tail in `session_ready` and stream older history over `session:<sid>:history-backfill` in newest-page-first pages (`meta.page`, `meta.pages`, `meta.user_index_offset`). `handleDataShard` accumulates only the current page's shards; `handleDataEnd` queues each completed page and `_scheduleBackfillDrain` applies **one page per animation frame** through `state.prependSessionMessages(items, sid, { userIndexOffset })`, then calls `chat.render()` so `renderImpl`'s incremental prepend fast path inserts just that page's nodes above the already-painted transcript (the same incremental-insertion approach as the plugin market grid). Queued pages are dropped on session switches via `_resetBackfill` (also called from `setRequestedSessionId` and `session_ready`); the last page triggers `chat.beginMarkdownUpgrade()` so older blocks upgrade to markdown in idle slices without blocking the open. `state.prependSessionMessages` transforms each page silently (no intermediate emit / summary-plane reset), splices it in front of the cached snapshot with its absolute user ordinal, and emits once; the Chat incremental prepend fast path owns viewport anchoring (no state-level scroll microtask). The old wait-for-whole-topic-then-prepend-and-rerender path is gone.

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

## Plugin auth frames

`plugin_auth_loaded`, `plugin_auth_saved`, `plugin_auth_cleared` and
`plugin_auth_error` are re-dispatched as a single DOM event
`encre-plugin-auth` (`detail: { type, name, status, message }`). The pending
request map stays in `features/plugin_auth.ts`, so the stream layer resolves
credential saves/clears and masked status reads without importing UI code.

## Firmiana frames

`firmiana_watch` (server reply and desktop `firmiana_watch` request pairing) is
forwarded by `handleEvent` to `encre-firmiana-watch`; `firmiana_goal` and
`firmiana_task` follow the same dispatch path.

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


`tool_call_delta` events arrive before `tool_call_start`, leaving the raw JSON under `params.arguments`; `tool_call_start` parses that before rendering or auto-open, so workflow/team mode is known immediately. Orchestration calls render no Agent strip and never auto-open a breadcrumb or sidebar. Auto-open is reserved for ordinary sub-agents and remains gated by `sub_agent_auto_open_view` plus one call per batch. If streamed params later reveal orchestration mode, the provisional Agent strip is removed with `renderForce`. `team_state` replies and live Team pushes are forwarded as the `encre:team-state` DOM event for the session-inner Team roster. A `session_ready` that matches `window.__pendingTeamMemberView` is handed to that sidebar callback and never touches main-state session/breadcrumb; ordinary sub-agent resumes keep the breadcrumb-only path. `setRequestedSessionId(sid, requestId, markPending)` accepts `markPending=false` for sidebar-only transcript loads so they register the request without triggering the whole-content loading overlay.

## `agent_tasks` frame

`case "agent_tasks"` re-dispatches the snapshot as the `encre:agent-tasks` DOM event consumed by `features/agents.ts`.

## Notification and error routing

- Explicit `notification` frames (`NotificationEvent`: `level`, `title`, `message`, `source`,
  optional `session_id`/`request_id`/`details`) are the only frames that call
  `state.addNotification`. `qa_notification` is removed.
- `error` frames never auto-notify. `scope === "internal"` (and `handler_error` / `parse_error` /
  `unhandled`) are logged to the console and ignored by the UI; `scope === "turn"` attaches to the
  active assistant message; request-scoped failures keep the existing special paths
  (`busy`, `no_session`, `api_error`, data export/import, resync codes) without entering the bell
  panel.
