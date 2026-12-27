# `desktop/renderer/src/chat/media-viewer.ts`

| Field | Value |
|---|---|
| Size | 528 lines |
| Source | [media-viewer.ts](../../../../desktop/renderer/src/chat/media-viewer.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `MediaData` | interface | `export interface MediaData {` | PUBLIC |
| `stopAllMedia` | function | `export function stopAllMedia(): void {` | PUBLIC |
| `MediaViewer` | class | `export class MediaViewer {` | PUBLIC |

`MediaData` fields: `type`, `src`, `controls`, `toolbar`, `openPreview`, `persistent`.

`MediaViewer` members: `el`, `persistent` (getter), `destroyed` (getter), `destroy()`.

## Lifetime contract

`stopAllMedia()` only destroys transcript-owned viewers; it runs on every chat
rebuild, including theme/skin switches. Viewers mounted outside the transcript
(sidebar file-preview tabs in `session/session_inner.ts`, notification centre in
`ui/notifications.ts`) pass `persistent: true` and own their lifetime. Owners
that cache instances must check `destroyed` and rebuild instead of reusing a
torn-down viewer (its blob URL is revoked and its host element emptied).

## INTERNAL — non-exported functions

`resolveUrl`, `dataUrlFromBase64`
