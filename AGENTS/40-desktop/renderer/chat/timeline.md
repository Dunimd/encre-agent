# `desktop/renderer/src/chat/timeline.ts`

| Field | Value |
|---|---|
| Size | 893 lines |
| Source | [timeline.ts](../../../../desktop/renderer/src/chat/timeline.ts) |

## Compaction is in-turn

Frontend compaction records live in `Message` with the dedicated `notice` role
(normalized from backend `compact_notice`), never as `user`-role sentinels.
`buildTimeline()` maps them to the single `compact` item and skips notices when
deciding `ai_header` insertion, assistant-group end (deferred action row/status
cards) and branch/review anchors. Only a real `user` message opens a new round;
a compaction strip between two assistant messages keeps them in the same turn
with one header and one action row.

A completed `notice` (and the live `compact_starting` indicator) is inserted at
the recorded intra-message boundary `anchorMessageId` /
`anchorSegmentIndex` first, falling back to the anchor message or tool-result
item after it. Assistant items carry `segIndex` so post-tool compaction merges
(post-compact continuation appended into the same assistant message) still place
the strip between the pre-compact tool/output and the continuation instead of at
the bottom of the turn. Text folding never crosses a recorded boundary.

## Execution segments

`buildTimeline()` closes each run of consecutive `thinking` / `tool` items with
no assistant prose between them into one `ToolTimelineGroup` (`kind:
"tool_timeline"`, `id: "tl-<first item id>"`). The boundary is **assistant
text**, not a call count: ten tool calls across several model round-trips still
collapse to one segment. A run with a single tool call is left untouched.

The group is a presentation wrapper only — `items` keeps the original
`thinking` / `tool` items verbatim, so incremental patching, `data-id` lookups
and per-card toggles work unchanged. `editCount` / `commandCount` / `otherCount`
bucket the steps by the backend UI declaration (`body: "diff" | "terminal" |
other`) and drive the summary sentence; `finished` is true once anything closes
the segment (prose, a status card, the next user turn) or the turn is no longer
running, and decides whether the segment starts folded.

`ToolTimelineMode` has two real states (`folded | full`, `normalizeToolTimelineMode()`
maps every legacy value — `concise` / `standard` / `detailed` — to `folded`) and is
read from the `tool_timeline_mode` setting by `buildTimeline()` itself. `full`
returns the ungrouped list: that mode renders the steps exactly as they were
before segments existed, with no summary row. `folded` wraps a run of two or more
thinking/tool cards in one segment that is open while the turn runs and closed
once it finishes.

## Firmiana timeline

In Firmiana mode `buildTimeline()` filters `ai_header`, `thinking` and `tool` items
out and clears `showActions` on everything that remains, so the messenger view
shows only the conversation (errors and continuation cards stay). The `user`
item also carries an optional `timeLabel` — a WeChat-style divider when the gap
from the previous message is at least five minutes. The ordinary `ai_header`
uses the same time contract: `time` is `formatFirmianaTime()` (short form) and
`timeFull` is `formatFirmianaTimeFull()` (expanded form), shared with the
Firmiana divider and its session-level expanded toggle.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `BranchSwitcherGroup` | interface | `export interface BranchSwitcherGroup {` | PUBLIC |
| `subAgentTaskDividers` | function | `export function subAgentTaskDividers(msgs: Message[]): Array<{ index: number; name: string; status?: string }> {` | PUBLIC |
| `resolveSubAgentTaskIndex` | function | `export function resolveSubAgentTaskIndex(msgs: Message[], taskIndex?: number): number \| undefined {` | PUBLIC |
| `selectSubAgentTaskMessages` | function | `export function selectSubAgentTaskMessages(msgs: Message[], taskIndex?: number): Message[] {` | PUBLIC |
| `buildSubAgentTimeline` | function | `export function buildSubAgentTimeline(msgs: Message[], isRunning?: boolean): TimelineItem[] {` | PUBLIC |
| `ToolTimelineMode` | type | `export type ToolTimelineMode = "folded" \| "full";` | PUBLIC |
| `normalizeToolTimelineMode` | function | `export function normalizeToolTimelineMode(raw: unknown): ToolTimelineMode {` | PUBLIC |
| `ToolTimelineGroup` | interface | `export interface ToolTimelineGroup {` | PUBLIC |
| `TimelineItem` | type | `export type TimelineItem =` | PUBLIC |
| `buildTimeline` | function | `export function buildTimeline(msgs: Message[]): TimelineItem[] {` | PUBLIC |
| `_fmtTokens` | function | `export function _fmtTokens(n: number): string {` | PUBLIC |
| `buildRenderKey` | function | `export function buildRenderKey(timeline: TimelineItem[]): string {` | PUBLIC |
| `StatusQuote` | interface | `export interface StatusQuote {` | PUBLIC |
| `pickRandomQuote` | function | `export function pickRandomQuote(): StatusQuote {` | PUBLIC |

## INTERNAL — non-exported functions

`buildStatusCards`, `_compactInsertIndex`, `_advancePastCompact`, `groupSubAgentTasks`, `groupToolSegments`, `toolDividerKey`


There is no transcript `workflow` timeline item or live workflow card, and workflow/team `agent` tool calls are filtered out of tool timeline items entirely (no transcript strip at all); their live state lives only in the sidebar orchestration tab and summary panel.
