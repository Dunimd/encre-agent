# `desktop/renderer/src/app.ts`

| Field | Value |
|---|---|
| Size | 6719 lines |
| Source | [app.ts](../../../desktop/renderer/src/app.ts) |

## Slash command execution

Slash commands are never blocked by desktop-only hints.  UI-bound commands run
through the same real renderer actions as clicking the corresponding controls:
`/model` (no args) opens the composer model selector on the next animation
frame (so a click picking `/model` in the More list finishes bubbling before
the selector opens; otherwise that same click reaches the selector's document
outside-click handler and immediately hides the menu), `/model <id|name>` sends
`set_active_model`, `/sessions` and `/resume` (no args) open the shared More panel
on its `sessions` sub-page (clicking a row calls `resumeSession()`), `/resume <id>` calls `resumeSession()`,
`/status` opens the existing summary panel on the next
animation frame (same reason as `/model`: a click in the More list must finish
bubbling before `openSummaryPanel()`, otherwise the panel's document
outside-click handler closes it at once), `/new` and `/clear`
start a fresh session, `/stop` calls `cancel()`, and `/approve`/`/deny` answer
the pending permission request.  `/compact` is sent as a `slash_command`
WebSocket frame to the shared server executor; `/steer` and `/init` keep the
prompt/command-chip flow.  `slash_command_result` error frames are appended as
system messages while a successful `/compact` result is suppressed (the inline `compact_notice` strip row comes from the `compact` stream event via `appendCompactNotice`; model-switch notices are retired end-to-end and neither recorded, projected nor rendered).  Clicking `/compact` only sends
the command: the backend enters its real `COMPACTING` loop state and then emits
`compact_starting` (with `notice_id`/`anchor_id`), which renders the in-progress
strip row; `compact` flips that same line to the completed notice, while
`compact_failed` and failed `slash_command_result` clear it.  Automatic and
reactive compaction emit the exact same events, so threshold-triggered compaction
is shown identically.  No optimistic local line is fabricated on click. `approve`/`deny` also dismiss
the permission card and resume running state.  The More panel's `slash`,
`modes`, resource, `sessions` pages cache their last rendered HTML (`__lastHtml`)
so unchanged repaints never rebuild hovered rows/icons. Floating surfaces take
their material declaratively from the Fluent CSS rules in
`styles/000-foundation.css` (declarative CSS material rules).

## Sidebar view exclusivity

The sidebar's content-slot views are mutually exclusive: a task conversation (including Firmiana), the automation page, the plugin market, and Settings. Every entry point goes through one contract:

- `leaveSettings(action)` is the single navigation gate: when Settings is open it calls `settings.close()`; a synchronous `true` runs `action` immediately, `false` cancels navigation (dirty prompt canceled), and a pending promise runs `action` only after it resolves `true`. It is exposed as `window.__appLeaveSettings` and used by every non-Settings view/session/workspace entry point (sidebar handlers, tray switches, mode switch, session rows, search results, ViewManager, keybinds, workspace open), so no caller can race Settings teardown or leave `#app.settings-mode`/`.panel-editor` behind.
- `window.__appOpenWorkspace(path)` sends `open_workspace` only through `leaveSettings`; `window.__appResumeSession(sid, { workspace? })` guards Settings first and restores the row's workspace pointer when switching sessions.

- `setAppSidebarCollapsed(collapsed)` is the single writer of `#app.sidebar-collapsed` (toolbar/keybind go through `toggleAppSidebar()`, responsive breakpoints and the inner sidebar call the setter/window hook); it animates `#sidebar` through the shared `animateWidthPanelState` controller, driving both `--panel-content-opacity` and `--panel-content-shift` from the live rendered width each frame so the pinned sidebar content slides in/out from the left while fading, with no independent CSS opacity transition. `cleanupContentArea()` uses `Tools.hidePanel(true)` instead of mutating `#detail-panel` directly.

- `resumeSession(sid, { prepared?, workspace? })` (also exposed as `window.__appResumeSession` for search results and session rows) first runs through `leaveSettings` when Settings is open, then calls `cleanupContentArea()` (which closes the automation page and plugin market synchronously via `closeAutomationPage(true)` / `market.close(true)` and clears the rendered transcript through `Chat.clearTranscript()`), sets the workspace pointer when requested, then sets the target session id before sending `resume`.
- `openAutomationPage()` / `toggleAutomationPage()` close the plugin market synchronously and leave any live/Firmiana session through `exitSessionForOverlay()` before opening the page.
- `toggleMarketPage()` closes the automation page synchronously and leaves the session before opening the market.
- `exitSessionForOverlay()` always leaves Firmiana (even when its transcript is empty and the welcome screen is showing); a fresh ordinary new-task view is left alone to avoid redundant `new_session` round-trips.
- `cleanupContentArea()` closes both overlay views synchronously (no exit fade), resets pending sub-agent view pointers, and clears `#message-list` via `Chat.clearTranscript()`, so the outgoing conversation can never remain painted beneath the next view or session. Its session-inner-sidebar teardown (and `closeSessionInnerSidebar()`) passes `preserveFullscreen: true` and omits `saveVisibility`, so the session's fullscreen state and its stored open/closed visibility (`encre-layout:sidebar-visible:<scope>`) survive in-session cleanup (only the session-menu close passes `saveVisibility: true` to persist the user's closed decision); `restoreSidebarVisibility()` still reconciles against the active session's own scoped flags on every session/mode switch, so the default/new-task state never inherits another session's fullscreen state and a closed session stays closed. Only the manual session-menu close exits fullscreen.
- Re-clicking the already-active task row calls `window.__appRevealChatView()`, which immediately closes the automation page / plugin market so a sidebar overlay covering the active conversation is dismissed even without a session switch.
- The automation auto-open path and command palette actions call `openAutomationPage()` instead of `automationPanel.show()`.

## Whole content-area session loading overlay

`#main-content` carries a single `#content-loading` overlay (absolute, inset 0, above the session bar, chat view, composer and summary panel) that mounts `EALoader.mountCentered()` while the active session is in the `"loading"` phase, so the unified ring fills the whole content slot instead of leaving blank space or per-panel loaders. `App.showContentLoading(sid)` / `hideContentLoading()` / `syncContentLoading()` are its only managers (with `_contentLoadingSid` recording which session the visible ring belongs to); `contentSlotIsChat()` keeps it off non-chat slots by delegating to the shared `core/scope.ts` `isChatContentVisible()` predicate (settings, child-mode, search/agents views, and the automation page / plugin market; the latter own their own slots).

`syncContentLoading()` subscribes to state (`sessionId`, `messages`) and to `stream.onSessionLoadChange()` and follows the canonical `getSessionLoadPhase(sessionId)`: `"loading"` shows the overlay for this sid; `"ready"` hides it; `"refreshing"` keeps the overlay only when it already belongs to this sid (a just-loaded transcript waiting for stream's post-paint pending clear) and hides it for cached revisits or a different session. There is no timer fallback and no Chat→App callback bridge: stream clears the pending marker after the DOM write (or in the animation frame after a large transcript's scheduled paint), which is what triggers the hide. SessionInner panels no longer render their own resume-pending `loadingCenter()` placeholders; the single overlay covers the entire content area while loading.

## Firmiana direct-send surface

`openFirmianaOverlay()` runs `cleanupContentArea()` (closing the automation page/plugin market synchronously and clearing the outgoing transcript), sets the `firmiana-mode` body class and
then opens `firmiana-main` through `resumeSession(FIRMIANA_SESSION_ID, { prepared: true })`, i.e. the ordinary session path
(the backend tags it `channel="firmiana"`, which keeps it out of the task list).
`closeFirmianaOverlay()` clears the profile and resets to the local new-task view
**and** requests one fresh backend session. Firmiana is an ordinary conversation:
`submit()` runs the standard path (user bubble, assistant placeholder,
`running` state, running UI) and sends the usual `run` payload with
`session_id = firmiana-main`. The sidebar entry only opens (a second click refocuses
the composer) and keeps `.active`, which shares the ordinary session-row
selection rule (`.ws-tree-session-item.active`); `updateSessionBarName()` pins
the bar label to `Firmiana`. `updatePlaceholder()` uses `input.firmianaPlaceholder` there
instead of the generic agent prompt.

## Encre menu motion

The app menu (`#encre-menu-dropdown`) enters and exits through the shared
`ea-motion-in` / `ea-motion-out` keyframes; `closeEncreMenu()` delegates to
`removeAnimated` (with a target-checked animationend plus token-based fallback) and
cleans up the notifications host + backdrop in its removal callback. Switching the
menu between its main list and the notifications sub-view uses `hideAnimated` /
`showAnimated` on `.encre-menu-main` / `.encre-menu-sub`, gated by the
`.encre-menu-view-switch` class so the initial open is not double-animated. While
closing, both the dropdown and backdrop are `pointer-events: none`.

The main menu also starts with the local-account quick card built by
`buildMainMenuInnerHtml()` from `resolveLocalAccount(getState().settings)` —
avatar initials, display name, `本机用户 · <hostname>` secondary line, and a
chevron; long lines ellipsize with a full `title`. Clicking
`[data-action="account"]` closes the menu, hides the automation panel, opens
Settings, and switches to the `account` panel.

## Composer attachments

`submit()` sends binary attachments by absolute path only (payload cleared)
when a path exists, and keeps inline base64 for path-less clipboard pastes;
text attachments keep their body. It no longer filters media out based on the
model's `multimodal` flag — the backend decides with the probe result and
degrades to a file reference.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `refDedupeKey` | function | `export function refDedupeKey(r: { tool: string; summary: string }): string {` | PUBLIC |
| `truncateRefText` | function | `export function truncateRefText(text: string, max = 64): string {` | PUBLIC |
| `extractRefUrl` | function | `export function extractRefUrl(summary: string): string {` | PUBLIC |
| `stripRefTypePrefix` | function | `export function stripRefTypePrefix(tool: string, summary: string): string {` | PUBLIC |
| `updateRunningUI` | function | `export function updateRunningUI(running: boolean): void {` | PUBLIC |

## INTERNAL — non-exported functions

`showFatalBootError`, `normalizeUrlForDedup`

## Plugin-only rules/contributions (sync)

- More-menu sub-pages are plugin-only and consume the shared `pluginSkillsCatalog` / `pluginAgentsCatalog` helpers (built on `pluginProvides` + `pluginProviderReady`, or `pluginContributionReady` for connectors/rules), the same catalogues used by Settings, Search and resource-chip resolution; project rules pulling/subscription removed; rule chips read `globalRules` only.
- All slash commands use one command-chip representation (`.command-chip`), including `/goal` and `/spec`: their `SlashCommand.sessionMode` flag only marks them as mutually exclusive session-mode *effects*; they are inserted at chip #1 via `insertModeCommandChip`, other slash commands form chip group #2 via `insertSlashCommandChip`, resources insert at the remembered caret. Chat mode badges remain `.mode-chip` as session-state display, not composer command chips.
- Enter and the send button parse `/goal` / `/spec`, resource triggers and slash commands from the editable text only (`composerTriggerText`), stripping existing chip serializations (`<command>…</command>`, `<attach … />`) so a mode trigger still works after chips are already present; mode parsing runs even when command/resource chips exist, and `hasCommandChip()` excludes `[data-session-mode]` chips. Picking a mode row from More that is already the active mode returns false (does not swallow Enter). The slash sub-page lists every visible slash command (goal/spec included); the main More page keeps Goal/Spec quick shortcuts filtered by `sessionMode`. `/steer` is an ordinary additive command chip; its submit branch strips the `<command>steer</command>` token, sends `steer`, removes only steer chips and drafted text via `clearComposerTextKeepingChips()` so session-mode commands and other chips survive.

## Attachment picker (sync)

- General mode `+` → Add files/folders opens the OS picker immediately through `Files.promptForAttachments()` (`pickAttachments` IPC); no file/folder sub-menu or `res-attach` page is shown. Workspace mode keeps `renderWorkspaceAttachPage` / `loadWorkspaceAttachDirectory` for the active workspace (`state.activeWorkspace`, the location shown by the model indicator), listing real entries through the progressive `listDirectoryStream` bridge (`listDirectory:stream` / `listDirectory:cancel` IPC, same main-process entry shape and `sortDirectoryEntries` comparator as the sidebar file explorer), parent navigation (`attach-dir`), file attach (`attach-file`, size-limited with `mention.fileTooLarge` toast), and directory attach via the hover `+` (`attach-folder`). No separate path bar or current-folder action is rendered; hidden dotfiles are included; rows use `getFolderIcon`/`getFileIcon`.
- `loadWorkspaceAttachDirectory` paints the pinned parent row + loading hint immediately, then appends each streamed 64-entry batch as its own IPC task; each batch is sorted locally and converted through `lucide.createIcons({ root: batchWrapper })` (never `{ nodes }`, which the vendored lucide ignores and falls back to a document-wide scan). The parent row is a `.mention-attach-back` button labeled `../` with the same `getFolderIcon()` glyph as directory rows (no trailing chevron and no quick-attach `+`); its tooltip carries the workspace-relative parent path from `_workspacePathLabel(root, parent)`. Navigation/close cancels the stream through `cancelAttachStream()` and bumps `_attachSeq`; stale/hidden batches are dropped. A non-Electron/stale-preload fallback uses `fetchDirectoryEntries()` once. `repaintOpenResPage` ignores generic config/plugin state changes for `res-attach`; it only re-enters when the workspace root or mode changes, so WS replies no longer restart the listing.
- Directory rows are `.mention-dir-row` divs with a `.mention-dir-nav` button and a `.mention-dir-actions` cluster: chevron opens the directory, hover-revealed `+` attaches it (`220-motion.css` shared hover-reveal). `attach-dir`/`attach-file`/`attach-folder` call `e.stopPropagation()` before re-rendering or closing so replacing the list cannot trigger the document outside-click close.
- The `+` More panel (`#mention-dropdown`, classes `dock-panel more-panel`) is a panel-only dock registered in `setupDocks()` through `registerDock({ id: "more", panelOnly: true, panelElement, onPanelToggle })`; `pending-dock.ts` wraps its children in `.dock-panel-inner` and moves it into the dock layer, so it is no longer an absolutely anchored `.mention-dropdown` popup. Visibility and mutual exclusion with the queue/mode square docks live in `pending-dock.ts` (`setDockOpen("more", open)`); `onMorePanelToggle` syncs `#btn-mention.active`, `_slashActive` and cancels any in-flight attach stream. The button, slash detection, outside click, menu actions, `activateSlashCommand`, `cleanupContentArea` and `cancel` all close through `setMorePanelOpen(false)` (or `ownEphemeral(panel, () => setMorePanelOpen(false))`), never `showAnimated/hideAnimated`.
- The More panel is always floating (absolute above the dock layer, so it never pushes the composer/transcript), and `#mention-dropdown.more-panel` zeroes the legacy popup padding/margin and `ea-motion-in` animation so the dock owns its geometry. Its outer height is driven from `.dock-panel-inner`'s content height by `pending-dock.ts` (`ResizeObserver` + `syncDockPanelHeight`, adding padding + border chrome): opening/closing glides through the same `--motion-enter` height transition, while content-driven resizes of the already-open More panel snap without animating so sub-page switches, filters and streamed rows never play a collapse-and-reopen motion. `.dock-panel.hidden` stays laid out at height 0 with opacity 0/pointer-events none (overriding global `.hidden`), no popup keyframe. Main page order is three semantic groups separated by a divider only between groups: Goal/Spec modes → divider → Add files/folders + Slash Commands → divider → plugin resources (Sub-agents, Skills, Connectors, Rules, Library). The main and slash pages size to their content (no dead blank under the last row); `syncMoreHomeHeightCap` clears any previous inline `--mention-dd-h` before measuring the fully populated main page (`scrollHeight` + 2px border) and writes the resulting value (clamped at the fallback 360px) back to `--mention-dd-h`, so a collapsed cap cannot shrink the flex page/list and lock the panel to a tiny bar, so home and every sub-page share the exact same maximum height including border; `.dock-panel-inner` reserves the 2px border inside that cap. The workspace attach page (`res-attach`) holds the current inner height via a temporary `min-height` while its directory stream is loading and releases it only in `finish`, so entering the page or navigating folders keeps the card steady instead of collapsing and expanding as rows stream in. Only `.mention-list` scrolls. The workspace attach page resolves its host via `page.closest(".dock-panel")` and keeps its streamed directory logic. The main-menu attachment row uses the `file-plus-2` glyph and the `mention.addFilesFolders` label. The stateful hover highlight (`mention-active`) is cleared on `mouseleave` of the whole `#mention-dropdown`, so leaving the More surface removes the highlight. Typed-slash ownership is tracked separately from manual opening: clicking `+` sets `_moreManualOpen`, so ordinary text without a slash leaves the manually opened More panel in place, while any slash-typed flow clears the flag and deleting the slash (or typing `/` + whitespace) closes the panel again.
- Slash commands rendered on the More slash sub-page (`renderSlashDropdown`) are native `disabled` buttons when `isSlashCommandAvailable(cmd, slashRuntime())` is false (`stop` while idle, `steer` without a running turn, `approve`/`deny` without a pending `pendingPermission`, `compact` without idle user/assistant messages, and any command whose backend `availability` excludes the workspace mode). Disabled rows stay visible but muted/non-interactive (`.mention-dropdown-item:disabled`), are skipped by `visibleMentionRows` / arrow navigation / hover highlight / `activeMentionRow` / `commitMentionRow` / click handling, and `activateSlashCommand` rejects them for typed invocations. The open slash page repaints when `running`, `pendingPermission`, `messages`, `sessionId`, or `workspaceMode` changes, and the search overlay filters slash results through the same runtime gate.

## Additive chips and mode exclusivity (sync)

- Only commands carrying `sessionMode` (Goal and Spec) are mutually exclusive: `insertModeCommandChip` replaces the existing session-mode command chip, while `activateSlashCommand` never clears any other chip (command/resource/attachment) and inserts the new chip at its semantic position; `stripTypedSlashToken` removes only the typed `/command` text token without moving chips or surrounding text.
- Command/resource chips are removable individually. Resource chips dedupe only against the exact same resource id (`skill:foo`, `subagent:bar`, ...): multiple different skills/sub-agents/rules/connectors/docs coexist, while selecting an already inserted identical resource replaces that chip; different families, attachments, mode chips and slash commands coexist. Attachments dedupe by normalized path (same path never gets a second chip; different files/folders coexist). `insertCommandChip` replaces only the previous chip with the same resource command id; `deactivateCommandChip(target?)` removes the exact chip (including a detached range-deleted chip) and calls `syncActiveCommands()`, which combines every prompt-bearing chip (`skill:`, `subagent:`, custom slash command) into the backend's single `set_command` payload and clears it only when none remain. Local-only chips (`rule:`, `doc:`, `connector:`, promptless actions) stay purely in the composer. `resolveResourceCommand` resolves skill/sub-agent/rule/connector/doc picks under the same plugin eligibility gates as the picker and `resolveCommandChipMeta` reuses it for chip repair/restore.
- Connector rows in the More menu list enabled MCP servers from `mcpServers` (gated by `pluginContributionReady("connectors", name, "mcp")`; `disabled` servers excluded), emit `data-resource-kind="connector"` and add a connector chip; IM gateway adapters stay in Settings and never appear in this picker. `resolveResourceCommand`'s `connector` branch applies the same MCP gate, so a selected row always resolves to `connector:<name>`. The open sub-page repaints on `mcpServers` changes as well as `gatewayStatus`/`settings`/plugin lifecycle snapshots; the old `open-connector` deep-link action is removed.
- Goal/Spec command chips use `commandChipLabel()` from `ui/slash-commands.ts` (localized short labels — English `GOAL` / `SPEC`, never `Goal Mode`); sent mode badges and the dock use `modeChipLabel()` for session state. `insertModeCommandChip`, `repairChips`, `slash-commands-updated`, `restoreInputModeChip` and chat mode badges share these helpers.
- Submitting with only chips serializes every command/resource chip as `<command>id</command>` in DOM order instead of only the first one.
- Chip placement: session-mode command chips (goal/spec, still `.command-chip` with `data-session-mode`) are composer chip #1 (`insertModeCommandChip` inserts at `firstChild`, replacing the previous one); other slash commands are chip #2 group (`insertSlashCommandChip` places them right after the session-mode command chip and existing slash-command chips, before text/resource/attachment nodes); resource chips (`skill:` / `subagent:` / `rule:` / `doc:` / `connector:`) and attachments insert at the live/remembered caret (`insertChipAtCaret` / `insertChipsAtCaret` in `ui/chip.ts`), never at the head. Typed slash/resource invocations are consumed completely when a chip is inserted (`clearTypedMentionDraft`), preserving existing chips.
- `_collectText` serializes every command/resource chip inline as `<command>id</command>` at its exact composer position (attachments already use `<attach n="…" />`), and `chat_item_render`'s inline parser renders both kinds back in place in the sent user bubble (modeBadge first, then inline command chips and text in order); `restoreComposerWithChips` rebuilds command chips from their inline tags at the same positions on rollback edit.
- Composer chip text is non-selectable (`user-select: none` on the atomic non-editable chip): a click or drag starting on a chip never selects or copies its label, and the collapsed-caret guard (`settleCollapsedCaret`) relocates any caret Chromium parks inside a chip back into an adjacent text cell. Copy/cut over surrounding composer prose still goes through `handleComposerCopy` and `serializeComposerSelection` to carry structured chip records.
- Composer `input` events are never skipped by a stale programmatic flag: chip insertion/removal mutates the DOM directly and does not emit `input`, so removing the old `skipNextInput` guard is what lets a single `/` typed after an existing chip open More immediately. Closing a chip (×, Backspace/Delete, or attachment-state sync) routes through `removeChipWithSeparator` and restores the caret through `chipCaretNeighbors` / `restoreComposerCaretAfterClose`, parking it after a real separator space rather than on a chip edge.
