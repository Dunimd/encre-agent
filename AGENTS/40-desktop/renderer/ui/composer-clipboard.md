# `desktop/renderer/src/ui/composer-clipboard.ts`

| Field | Value |
|---|---|
| Size | 183 lines |
| Source | [composer-clipboard.ts](../../../../desktop/renderer/src/ui/composer-clipboard.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `COMPOSER_CLIPBOARD_MIME` | const | `export const COMPOSER_CLIPBOARD_MIME = "application/x-encre-composer-chips";` | PUBLIC |
| `COMPOSER_CHIP_SELECTOR` | const | `export const COMPOSER_CHIP_SELECTOR = ".command-chip, .mode-chip, [data-attach]";` | PUBLIC |
| `ClipboardChipRecord` | interface | `export interface ClipboardChipRecord {` | PUBLIC |
| `ComposerClipboardSegment` | type | `export type ComposerClipboardSegment =` | PUBLIC |
| `SerializedComposerSelection` | interface | `export interface SerializedComposerSelection {` | PUBLIC |
| `serializeComposerSelection` | function | `export function serializeComposerSelection(input: HTMLElement, rawRange: Range, resolveAttachment?: (path: string) => Record<string, string> \| undefined): SerializedComposerSelection \| null {` | PUBLIC |
| `parseComposerClipboard` | function | `export function parseComposerClipboard(raw: string): ComposerClipboardSegment[] \| null {` | PUBLIC |

## INTERNAL — non-exported functions

`escapeAttachName`, `pushText`, `chipRecord`, `tokenForChip`, `walkFragment`, `plainFromSegments`

The composer copy/cut path serializes the selected content into ordered `text` / `chip`
segments. Chips touched by the selection range are expanded to whole chips. The plain
text stream emits backend tokens (`<mode>…</mode>`, `<command>…</command>`,
`<attach n="…" />`), while the structured MIME payload lets the same app rebuild chips
on paste through the shared chip insertion pipeline.