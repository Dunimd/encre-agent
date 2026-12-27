# `desktop/renderer/src/chat/chat_scroll_indicator.ts`

| Field | Value |
|---|---|
| Size | 229 lines |
| Source | [chat_scroll_indicator.ts](../../../../desktop/renderer/src/chat/chat_scroll_indicator.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ChatScrollIndicator` | class | `export class ChatScrollIndicator {` | PUBLIC |

`update()` returns early and keeps the rail hidden while `isFirmianaMode()` is true —
the Firmiana thread has no scroll machine.
