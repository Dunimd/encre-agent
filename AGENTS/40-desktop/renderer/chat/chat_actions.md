# `desktop/renderer/src/chat/chat_actions.ts`

| Field | Value |
|---|---|
| Size | 1039 lines |
| Source | [chat_actions.ts](../../../../desktop/renderer/src/chat/chat_actions.ts) |

## Assistant feedback buttons

`.assistant-feedback-btn` (thumbs up / down) sends `message_feedback` for the
turn's assistant message through `sendMessageFeedback`, updates the message's
local `feedback` field, and marks the chosen button active; a repeated click on
the same rating is ignored.

## Firmiana status bar

Firmiana is an ordinary conversation, but it is not a run monitor: when
`isFirmianaMode()` is true `_updateStatusBarImpl()` forces the "not running" branch,
so the randomized "code bubbling" status line is never mounted or shown there.

## Status bar positioning

`syncStatusBarPositionImpl` re-pins the bar to the transcript bottom. The
streaming path (`incrementalTextUpdateImpl`) calls it once per content tick, and
`startStatusBarFollowImpl` runs a throttled `requestAnimationFrame` loop (~120 ms)
for layout changes between ticks (media, fonts, resize) so the bar does not force
a layout read every frame. `lastTextLineBottom` walks backwards from the end of
the last block (bounded to 64 text candidates) and only accepts a line whose
rect intersects every clipping ancestor (`clippedOutAncestor`): folded card
bodies stay in the DOM at `height: 0`, so their hidden text would otherwise pin
the bar under the unopened card's expanded footprint.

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

`userMessagePreview`, `isVisibleTurn`, `countVisibleTurnsFromUserOrdinal`, `resolveLocalFileTarget`, `clippedOutAncestor`, `lastTextLineBottom`, `transcriptBottom`, `handleDelegateClickImpl`, `toggleItemImpl`, `performRetryImpl`, `autoScrollImpl`, `toggleWelcomeImpl`, `scrollToBottomImpl`, `scrollToBottomAfterMediaImpl`, `syncScrollButtonImpl`, `resetScrollButtonImpl`, `mountStatusBarImpl`, `syncStatusBarPositionImpl`, `startStatusBarFollowImpl`, `_updateStatusBarImpl`
