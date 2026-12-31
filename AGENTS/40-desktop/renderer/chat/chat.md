# `desktop/renderer/src/chat/chat.ts`

| Field | Value |
|---|---|
| Size | 1298 lines |
| Source | [chat.ts](../../../../desktop/renderer/src/chat/chat.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Chat` | class | `export class Chat {` | PUBLIC |

`clearTranscript()` drops every rendered transcript artifact for the outgoing conversation: the `#message-list` DOM, `renderedKey`/timeline caches, incremental signatures, assistant HTML cache, expansion sets, streaming-markdown state and the live loader; `cleanupContentArea()` calls it on every session/view switch. Chat has no private loading predicate or app callback: `renderImpl` asks the canonical `getSessionLoadPhase(sessionId) === "loading"` only to decide whether to keep the tape blank behind the app-level overlay, while cached/`refreshing` snapshots render normally. Sessions already cached in `sessionStore` paint their transcript immediately when switched to (the sid-change subscriber calls `renderForce()` when messages exist) and the in-flight resume only refreshes the snapshot. `prependTimelineHistory(timeline, boundary, allMsgs)` delegates to `prependTimelineHistoryImpl` so history backfill inserts only the newly prepended head items in place without rebuilding existing turns. Sub-agent navigation is centralized in `_enterSubAgentView(tc, taskIndex)`: ordinary transcript strips call it through `window.__openSubAgentView` and resume session-backed sub-agents inside the conversation breadcrumb stack. Team members do not use this path; they render inside the right-hand Sub-agents tab.
