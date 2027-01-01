# `desktop/renderer/src/chat/chat_actions.ts`

| Field | Value |
|---|---|
| Size | 1004 lines |
| Source | [chat_actions.ts](../../../../desktop/renderer/src/chat/chat_actions.ts) |

## User/error message deletion

`.msg-delete-btn` on a user bubble confirms and truncates the user turn optimistically (`truncateToUserMessage`) before sending `delete_message`; a server refusal (`busy` with `operation=delete_message` / `delete_error`) is surfaced and triggers an authoritative resync. `.msg-delete-error-btn` on an execution-error card sends `delete_message` with that error assistant message's server id and removes only that card optimistically.

## Assistant feedback buttons

`.assistant-feedback-btn` (thumbs up / down) sends `message_feedback` for the
turn's assistant message through `sendMessageFeedback`, updates the message's
local `feedback` field, and marks the chosen button active; a repeated click on
the same rating is ignored.

## Firmiana status bar

Firmiana is an ordinary conversation, but it is not a run monitor: when
`isFirmianaMode()` is true `_updateStatusBarImpl()` forces the "not running" branch,
so the randomized "code bubbling" status line is never mounted or shown there.

## Session-level time toggle

Clicking `.ai-time` (agent header) or `.firmiana-time-sep` (Firmiana divider)
calls `toggleTimeExpanded(getState().sessionId)` and patches every matching time
label in the transcript scope (`#message-list, .chat-view`), so one click flips
all time labels in the session — never a single element in isolation.

## Status bar positioning

`syncStatusBarPositionImpl` re-pins the bar to the content bottom using the shared
`ui/content-layout.ts` contract (`contentBottomInScroll`). The streaming path
(`incrementalTextUpdateImpl`) calls it once per content tick, and
`startStatusBarFollowImpl` runs a throttled `requestAnimationFrame` loop (~120 ms)
for layout changes between ticks (media, fonts, resize) so the bar does not force
a layout read every frame. Measurement ignores UI chrome (header/time, action rows,
copy buttons, icon swaps) and paint-only hover states (`visibility: hidden`,
`opacity: 0`); folded card bodies are skipped by the layout clipping test.
The resolved `translateY` is quantised to two decimals before comparing with
`bar.style.transform`, avoiding pointless per-tick writes caused by CSSOM's
6-significant-digit number serialisation.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `handleDelegateClickImpl` | function | `export function handleDelegateClickImpl(this: Chat, e: MouseEvent): void {` | PUBLIC |
| `toggleItemImpl` | function | `export function toggleItemImpl(this: Chat, id: string, el: HTMLElement): void {` | PUBLIC |
| `performRetryImpl` | function | `export function performRetryImpl(this: Chat, msgId: string, mode: string): void {` | PUBLIC |
| `autoScrollImpl` | function | `export function autoScrollImpl(this: Chat): void {` | PUBLIC |
| `toggleWelcomeImpl` | function | `export function toggleWelcomeImpl(this: Chat, show: boolean): void {` | PUBLIC |
| `scrollToBottomImpl` | function | `export function scrollToBottomImpl(this: Chat): void {` | PUBLIC |
| `scrollToBottomAfterMediaImpl` | function | `export function scrollToBottomAfterMediaImpl(this: Chat, force = false): void {` | PUBLIC |
| `syncScrollButtonImpl` | function | `export function syncScrollButtonImpl(this: Chat): void {` | PUBLIC |
| `resetScrollButtonImpl` | function | `export function resetScrollButtonImpl(this: Chat): void {` | PUBLIC |
| `mountStatusBarImpl` | function | `export function mountStatusBarImpl(this: Chat): void {` | PUBLIC |
| `syncStatusBarPositionImpl` | function | `export function syncStatusBarPositionImpl(this: Chat): void {` | PUBLIC |
| `startStatusBarFollowImpl` | function | `export function startStatusBarFollowImpl(this: Chat): void {` | PUBLIC |
| `_updateStatusBarImpl` | function | `export function _updateStatusBarImpl(this: Chat, running: boolean): void {` | PUBLIC |

## INTERNAL — non-exported functions

`userMessagePreview`, `isVisibleTurn`, `countVisibleTurnsFromUserOrdinal`, `resolveLocalFileTarget`, `handleDelegateClickImpl`, `toggleItemImpl`, `performRetryImpl`, `autoScrollImpl`, `toggleWelcomeImpl`, `scrollToBottomImpl`, `scrollToBottomAfterMediaImpl`, `syncScrollButtonImpl`, `resetScrollButtonImpl`, `mountStatusBarImpl`, `syncStatusBarPositionImpl`, `startStatusBarFollowImpl`, `_updateStatusBarImpl`
