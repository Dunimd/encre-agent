# `desktop/renderer/src/chat/chat_item_render.ts`



| Field | Value |

|---|---|

| Size | 882 lines |

| Source | [chat_item_render.ts](../../../../desktop/renderer/src/chat/chat_item_render.ts) |



## Exports



| Symbol | Kind | Declaration | Visibility |

|---|---|---|---|

| `renderItemHTMLImpl` | function | `export function renderItemHTMLImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderAIHeaderImpl` | function | `export function renderAIHeaderImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderModeCardImpl` | function | `export function renderModeCardImpl(this: Chat, icon: string, label: string, summary?: string): string {` | PUBLIC |

| `renderUserItemImpl` | function | `export function renderUserItemImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderThinkingStripImpl` | function | `export function renderThinkingStripImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderToolCallImpl` | function | `export function renderToolCallImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderToolTimelineImpl` | function | `export function renderToolTimelineImpl(this: Chat, item: ToolTimelineGroup): string {` | PUBLIC |

| `renderInfoCardImpl` | function | `export function renderInfoCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |
| `renderPeerCardImpl` | function | `export function renderPeerCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |

| `renderFileCardImpl` | function | `export function renderFileCardImpl(this: Chat, tc: ToolCallState): string {` | PUBLIC |

| `renderTerminalCardImpl` | function | `export function renderTerminalCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |

| `renderExpandableStripImpl` | function | `export function renderExpandableStripImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |

| `renderToolItemSimpleImpl` | function | `export function renderToolItemSimpleImpl(this: Chat, tc: ToolCallState): string {` | PUBLIC |

| `renderAgentImpl` | function | `export function renderAgentImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |

| `renderQuestionCardImpl` | function | `export function renderQuestionCardImpl(this: Chat, tc: ToolCallState, itemId: string): string {` | PUBLIC |

| `_agentTaskDividersImpl` | function | `export function _agentTaskDividersImpl(this: Chat, tc: ToolCallState): Array<{ index: number; name: string; status?: string }> {` | PUBLIC |
- `_agentTaskDividersImpl` delegates to `subAgentTaskDividers()` in `chat/timeline.ts`; task strips pass each divider's persisted `task.index` to `window.__openSubAgentView`, so a multi-task `agent` card opens a focused task instead of the retired split-pane layout.

| `renderAssistantTextImpl` | function | `export function renderAssistantTextImpl(this: Chat, item: TimelineItem, raw = false): string {` | PUBLIC |

| `renderErrorCardImpl` | function | `export function renderErrorCardImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderWarningCardImpl` | function | `export function renderWarningCardImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderBranchSwitcherImpl` | function | `export function renderBranchSwitcherImpl(this: Chat, group?: { ids: string[]; activeIdx: number }): string {` | PUBLIC |

| `renderCompactStartingCardImpl` | function | `export function renderCompactStartingCardImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `pickRetryReason` | function | `export function pickRetryReason(message: string): string {` | PUBLIC |

| `renderRetryNoticeImpl` | function | `export function renderRetryNoticeImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderCompactCardImpl` | function | `export function renderCompactCardImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderCompactNoticeImpl` | function | `export function renderCompactNoticeImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |

| `renderSystemMessageImpl` | function | `export function renderSystemMessageImpl(this: Chat, item: TimelineItem): string {` | PUBLIC |



## INTERNAL — non-exported functions



`compactStrip`, `pickMessageField`, `firmianaReplyActionImpl`, `timeToggleHtml`, `renderAIHeaderImpl`, `renderModeCardImpl`, `splitLeadingQuote`, `renderUserItemImpl`, `renderThinkingStripImpl`, `renderToolCallImpl`, `renderToolTimelineImpl`, `renderInfoCardImpl`, `peerField`, `renderPeerCardImpl`, `renderFileCardImpl`, `renderTerminalCardImpl`, `renderExpandableStripImpl`, `renderToolItemSimpleImpl`, `renderAgentImpl`, `renderQuestionCardImpl`, `_agentTaskDividersImpl`, `renderAssistantTextImpl`, `renderErrorCardImpl`, `renderWarningCardImpl`, `renderBranchSwitcherImpl`, `renderCompactStartingCardImpl`, `pickRetryReason`, `renderRetryNoticeImpl`, `renderCompactCardImpl`, `renderCompactNoticeImpl`, `renderSystemMessageImpl`

Compaction rows (`compact`, live or completed) render through `compactStrip()` as a single non-expandable `.strip-item.compact-strip-item` bar matching the thinking strip (icon + caption, no chevron/body/click toggle). Completed rows use the same `fold-vertical` icon as the `/compact` slash command; live compaction uses the unified spinner in the icon slot. There is no parallel marker/notice rendering path: backend summaries and persisted notices both arrive as canonical `compact_notice` wire entries and normalize to frontend `notice` records mapped to the single `compact` timeline item. Legacy model-switch notices are no longer supported anywhere end-to-end.



## Execution segments



`renderToolTimelineImpl()` renders a `tool_timeline` group as

`.tool-timeline` → `.tool-timeline-head` (one row) + `.tool-timeline-body`.

It is deliberately **not** a `.strip-item`: the global fold rules are descendant

selectors (`.strip-item.expanded .strip-body`), so a nested segment forced every

step body open at full height while the collapse rule had already made it

transparent — the blank band. Owning a dedicated head/body pair keeps every step

inside on exactly the same card rules it gets elsewhere in the transcript.

`toggleItemImpl` drives it through the `.tool-timeline-head` click delegate, and

`.tool-timeline.anim > .tool-timeline-body` carries the click-gated fold

transition.



The head is a text-only sentence built from the counts of what actually ran —

`chat.timelineEdited` / `chat.timelineCommands` / `chat.timelineTools` joined by

`chat.timelineJoin` (e.g. "已编辑 3 个文件，执行 1 条命令"), followed by a small

chevron. There is no leading icon, no generic "N steps" wording and no failure

count — per-step state (including errors) stays on that step's own card.

Categories come from the backend UI declaration (`body: "diff"` = file edit,

`body: "terminal"` = command, everything else = tool), so this renderer still

knows no tool names. The summary row has no status dot; every tool step keeps its own declared glyph in its card icon slot, including while running and hovered. `data-tool-state` on the card preserves that distinction from session lights.

Its children are rendered through `this.renderItemHTML`, so every child keeps

its own `data-id` and stays patchable while the segment is folded.



## Firmiana rendering



`renderAIHeaderImpl()` returns no markup and `renderUserItemImpl()` replaces the

copy/rollback/delete row with `firmianaReplyActionImpl()` — a hover-only reply button

beside the bubble (`user`: left of it, assistant: right of it). `firmianaReplyActionImpl`

is re-exported on `Chat` as `firmianaReplyAction()` in `chat.ts`; item renderers must

call it through `this`, never as a free function. The answer text uses the shared

bubble style. When `item.timeLabel` is set, the time divider is emitted as a block

sibling *before* the `.user-item` wrapper, so it always occupies its own row.

The header `.ai-time` and the divider `.firmiana-time-sep` share one markup
helper `timeToggleHtml()` (same `data-short` / `data-full` / `aria-expanded`
contract, expanded text and class taken from `isTimeExpanded(getState().sessionId)`),
so both follow the session-level time toggle.



## Rendering performance



`renderTerminalCardImpl` and `renderExpandableStripImpl` emit a `data-result-len` attribute on their result body slot (`""` when there is no result). An incremental pass compares it against the current tool result length so it can skip rewriting an unchanged body, avoiding needless DOM churn on long transcripts.

