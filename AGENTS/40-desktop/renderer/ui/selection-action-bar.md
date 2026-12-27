# `desktop/renderer/src/ui/selection-action-bar.ts`

| Field | Value |
|---|---|
| Size | 566 lines |
| Source | [selection-action-bar.ts](../../../../desktop/renderer/src/ui/selection-action-bar.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `SelectionActionTarget` | interface | `export interface SelectionActionTarget {` | PUBLIC |
| `ComposerQuote` | interface | `export interface ComposerQuote { text; author; kind }` | PUBLIC |
| `installSelectionActionBar` | function | `export function installSelectionActionBar(): void {` | PUBLIC |
| `dismissSelectionActionBar` | function | `export function dismissSelectionActionBar(): void {` | PUBLIC |
| `showSelectionActionBarFor` | function | `export function showSelectionActionBarFor(src: SelectionActionTarget): void {` | PUBLIC |
| `getComposerQuote` | function | `export function getComposerQuote(): ComposerQuote \| null` | PUBLIC |
| `setComposerQuote` | function | `export function setComposerQuote(quote: ComposerQuote \| null): void` | PUBLIC |
| `quoteMessage` | function | `export function quoteMessage(text, author?, kind?): void` | PUBLIC |
| `quoteAuthorFor` | function | `export function quoteAuthorFor(root: Element \| null): string` | PUBLIC |

## Composer quote preview (reply / quote)

The selection strip's "add to conversation" and Firmiana's per-bubble "reply" are
the same system: both call `quoteMessage()` and show **one** preview row inside
`.input-wrapper`, immediately before `.input-row` (i.e. above the composer
text). The row is a gray vertical rule, `author: excerpt` (two-line clamp) and
an × close button — the WeChat reply layout, styled with the existing theme
tokens. It is a sibling of `#prompt-input`, so quoting never mutates the
user's draft, caret or undo stack.

`app.ts::submit()` reads `getComposerQuote()`, prepends the quoted text to the
outgoing prompt (prose as a single quoted block, code as a fence), uses that
same text for the local user bubble, then clears the preview. Switching
sessions also clears it via a `sessionId` subscription.

## Firmiana

In Firmiana mode the strip only renders the copy button: replying is a per-bubble
action there, so the "add to conversation" route is omitted to avoid a second,
duplicate way in. Both modes still share `quoteMessage()` and the preview UI.

## INTERNAL — non-exported functions

`onMouseDown`, `onMouseUp`, `onSelectionChange`, `onMouseMove`, `open`, `readDomSelection`, `findContentRoot`, `ensureBar`, `flashDone`, `beatButtons`, `restoreButton`, `resetBar`, `paint`, `copyText`, `addToConversation`, `anchorMessageRoot`, `installQuotePreview`, `paintQuotePreview`
