# `desktop/renderer/src/chat/chat_render_engine.ts`

| Field | Value |
|---|---|
| Size | 1796 lines |
| Source | [chat_render_engine.ts](../../../../desktop/renderer/src/chat/chat_render_engine.ts) |

## Error-card delete action

A turn containing an `error_card` (or `hasError`) still gets the action row and adds `.msg-delete-error-btn` (trash icon, `data-message-id` = server id) when the assistant message has a server id; the click confirms and deletes only that broken assistant message via `chat_actions`. `turnHasError` resets with the rest of the turn state in `closeTurn`.

## Empty-transcript states

`renderImpl` never owns or reports a loader. It asks the one canonical query `getSessionLoadPhase(state.sessionId) === "loading"` (only when not in `subAgentView`): while true it clears `#message-list` and the transcript caches so the outgoing conversation/notices cannot sit behind the incoming session's app-level `#content-loading` overlay. Cached snapshots and just-loaded transcripts (`"refreshing"`) render normally; a session with no messages shows the welcome screen. App owns the overlay lifecycle exclusively, so a session/view switch can never paint the outgoing conversation under the incoming session id or Firmiana's messenger skin.

## Firmiana turn actions

Firmiana is an ordinary conversation: `buildTimelineHTMLImpl()` emits the assistant
copy/retry/branch action row for it exactly as for any other session. Every
completed turn's action row also carries thumbs-up and thumbs-down buttons
(`.assistant-feedback-btn`) bound to the turn's assistant message id and its
local `feedback` state.

## Sub-agent view fallback

When a sub-agent view has no `subAgentMessages` and falls back to the tool result text
(or renders its error branch), it first runs the text through
`stripToolResultEnvelopes` from `core/tool_result_display.ts`. Model-facing
`<untrusted_tool_result>` and `[encre.safety]` fences are therefore never shown to the
user; an empty stripped result falls through to the normal "no sub-agent output" state.

Workflow and team sub-agents no longer open in the breadcrumb view: clicking their
ordinary agent strip (or the summary References entry) opens the right-hand sidebar
orchestration tab instead. The legacy breadcrumb branch still renders
`renderSubAgentOrchestrationImpl()` from `chat_review_cards.ts` as a fallback so those
modes never dump raw result text or merged task transcripts.

## Multi-task sub-agent focus

The legacy split-pane grid is gone. A multi-task `agent` run always renders one
focused task transcript: `resolveSubAgentTaskIndex()` keeps an explicit task
selection and defaults to the first task when none was picked, then
`selectSubAgentTaskMessages()` returns only that task's body. Clicking another
task strip reopens the same view with its own `taskIndex`; sibling tasks are
never flattened into one serially rendered column. `buildDelegatedPromptBubbleImpl`
also falls back to the selected task's `prompt` from `params.tasks` before the
first snapshot lands.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `noteBodyScroll` | function | `export function noteBodyScroll(target: EventTarget \| null): void {` | PUBLIC |
| `pinBodyTail` | function | `export function pinBodyTail(el: HTMLElement \| null): void {` | PUBLIC |
| `pinBodyTails` | function | `export function pinBodyTails(root: ParentNode): void {` | PUBLIC |
| `requestRenderImpl` | function | `export function requestRenderImpl(this: Chat): void {` | PUBLIC |
| `renderForceImpl` | function | `export function renderForceImpl(this: Chat): void {` | PUBLIC |
| `renderImpl` | function | `export function renderImpl(this: Chat): void {` | PUBLIC |
| `buildDelegatedPromptBubbleImpl` | function | `export function buildDelegatedPromptBubbleImpl(this: Chat, tc: ToolCallState): string {` | PUBLIC |
| `renderSubAgentIntoImpl` | function | `export function renderSubAgentIntoImpl(this: Chat, container: HTMLElement, messages: Message[], isRunning: boolean): void {` | PUBLIC |
| `computeExpandedImpl` | function | `export function computeExpandedImpl(this: Chat, kind: string, id: string, autoExpand: boolean, thinkingActive: boolean): boolean {` | PUBLIC |
| `activeThinkingIdImpl` | function | `export function activeThinkingIdImpl(this: Chat, timeline: TimelineItem[], isRunning: boolean): string \| null {` | PUBLIC |
| `applyAutoExpandImpl` | function | `export function applyAutoExpandImpl(this: Chat, timeline: TimelineItem[], autoExpand: boolean, isRunning = false): void {` | PUBLIC |
| `buildTimelineHTMLImpl` | function | `export function buildTimelineHTMLImpl(this: Chat, timeline: TimelineItem[], allMsgs?: Message[], treatAsSubAgent = false, deferAllMarkdown = false): string {` | PUBLIC |
| `patchToolItemImpl` | function | `export function patchToolItemImpl(this: Chat, tcId: string): boolean {` | PUBLIC |
| `refreshToolCardsImpl` | function | `export function refreshToolCardsImpl(this: Chat): void {` | PUBLIC |
| `appendTimelineTailImpl` | function | `export function appendTimelineTailImpl(this: Chat, timeline: TimelineItem[], prevCount: number): boolean {` | PUBLIC |
| `prependTimelineHistoryImpl` | function | `export function prependTimelineHistoryImpl(this: Chat, timeline: TimelineItem[], boundary: number, allMsgs?: Message[]): boolean {` | PUBLIC |
| `fullRenderImpl` | function | `export function fullRenderImpl(this: Chat, timeline: TimelineItem[], allMsgs?: Message[]): void {` | PUBLIC |
| `updateScrollIndicatorImpl` | function | `export function updateScrollIndicatorImpl(this: Chat): void {` | PUBLIC |
| `incrementalTextUpdateImpl` | function | `export function incrementalTextUpdateImpl(this: Chat, timeline: TimelineItem[]): void {` | PUBLIC |

## INTERNAL — non-exported functions

`isBodyAtBottom`, `syncRetryCountdown`, `closeTurn`, `findStreamingSplit`, `renderStreamingMarkdownImpl`, `flattenTimelineItems`, `TIMELINE_SEGMENT_EXPANDED`, `noteBodyScroll`, `pinBodyTail`, `pinBodyTails`, `_stopRetryCountdown`, `_paintRetryCountdown`, `requestRenderImpl`, `renderForceImpl`, `renderImpl`, `buildDelegatedPromptBubbleImpl`, `renderSubAgentIntoImpl`, `computeExpandedImpl`, `activeThinkingIdImpl`, `applyAutoExpandImpl`, `buildTimelineHTMLImpl`, `_replaceToolCard`, `patchToolItemImpl`, `refreshToolCardsImpl`, `appendTimelineTailImpl`, `prependTimelineHistoryImpl`, `fullRenderImpl`, `updateScrollIndicatorImpl`, `incrementalTextUpdateImpl`

## Execution segments

`tool_timeline` groups are a display wrapper, so every pass that addresses one
card walks `flattenTimelineItems(timeline)` (children first, group discarded)
instead of the top-level list: `incrementalTextUpdateImpl` and the
seed-incremental-sigs loop in `fullRenderImpl` keep patching cards by their own
`data-id`, expanded or not.

- `applyAutoExpandImpl` owns the segment fold state: a live segment
- `applyAutoExpandImpl` opens the thinking strip and every expandable tool card
  unless the user collapsed it by hand. A live segment (`finished === false`) is
  expanded so the user watches the steps; a finished one starts folded
  (`TIMELINE_SEGMENT_EXPANDED`). Step bodies inside a segment always start
  folded — the open segment shows one line per step, and a click opens that
  step. `full` emits no segment at all, so its steps keep the plain
  `auto_expand` behaviour.
- `activeThinkingIdImpl` recurses into the trailing segment so the streaming
  thought strip keeps its forced-expanded state.
- `appendTimelineTailImpl` first handles the "same item count" shape: a step
  landing inside the live segment rebuilds just that group node. The caller's
  fast-path gate accepts a non-prefix key when the count is unchanged. Both
  paths register the inserted/replaced nodes in `itemEls` and seed their
  `incrementalSigs` (thinking and tool items), so the next incremental pass
  updates the new cards instead of skipping absent ids. A tail that starts a
  new turn (`user` only; `ai_header` opens the assistant section and compact
  strips are inline in the owning turn) is
  rejected so `fullRender` builds the new `.turn` wrapper.
- `prependTimelineHistoryImpl` is the history-backfill fast path: when the
  previous render key is an exact suffix of the new one, only the new head
  items (`timeline.slice(0, boundary)`) are built and inserted before the first
  existing node. Existing turns/markdown/media/scroll nodes are untouched;
  new nodes are hydrated/indexed/seeded individually, existing
  `.user-item[data-user-idx]` ordinals shift by the head's real-user count, and
  `scrollTop` advances by the inserted height so the reader's anchor stays put.
  It calls `buildTimelineHTMLImpl(..., deferAllMarkdown=true)` so every
  historical head block starts in the cheap raw-text path and upgrades later in
  idle slices. Any structural mismatch falls back to `fullRender`.

## Rendering performance

- **`fullRenderImpl` seeds `incrementalSigs` after the swap** (phase `"seed-incremental-sigs"`) instead of clearing it. For every timeline item it stores exactly the signature `incrementalTextUpdateImpl` computes (thinking and tool items). Clearing the cache made the next incremental pass treat all items as stale and re-query/rewrite every tool card — on a resumed 434-message transcript that cost ~3 s of main-thread work right after paint. Only items whose state actually changes afterward now miss the cache.
- **`pinBodyTails` only measures expanded bodies** (`if (!el.closest(".expanded")) return;`). Measuring a collapsed card's hidden body forced a full-transcript layout (~728 ms on a long transcript) with no benefit, since a hidden body never scrolls.
