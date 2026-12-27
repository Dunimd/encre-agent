# `desktop/renderer/src/chat/chat_review_cards.ts`

| Field | Value |
|---|---|
| Size | 513 lines |
| Source | [chat_review_cards.ts](../../../../desktop/renderer/src/chat/chat_review_cards.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderSpecCardImpl` | function | `export function renderSpecCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "spec_card" }>): string {` | PUBLIC |
| `renderReviewCardImpl` | function | `export function renderReviewCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "review_card" }>): string {` | PUBLIC |
| `OrchestrationRowModel` | interface | `export interface OrchestrationRowModel {` | PUBLIC |
| `OrchestrationModel` | interface | `export interface OrchestrationModel {` | PUBLIC |
| `buildOrchestrationModel` | function | `export function buildOrchestrationModel(tc: ToolCallState, isStreaming: boolean): OrchestrationModel {` | PUBLIC |
| `renderOrchestrationOverviewHtmlImpl` | function | `export function renderOrchestrationOverviewHtmlImpl(tc: ToolCallState, isStreaming: boolean, showIndexBack = false): string {` | PUBLIC |
| `renderOrchestrationTaskDetailHtmlImpl` | function | `export function renderOrchestrationTaskDetailHtmlImpl(tc: ToolCallState, isStreaming: boolean, taskIndex: number): string {` | PUBLIC |
| `renderOrchestrationIndexHtmlImpl` | function | `export function renderOrchestrationIndexHtmlImpl(calls: ToolCallState[]): string {` | PUBLIC |
| `renderSubAgentOrchestrationImpl` | function | `export function renderSubAgentOrchestrationImpl(tc: ToolCallState, isStreaming: boolean): string {` | PUBLIC |

## Workflow / team sidebar views

`buildOrchestrationModel` is the single model for an `agent` call with
`mode="workflow"` or `mode="team"`: it parses the plugin's plain-text result
(workflow `[x]/[!]/[>]` rows and team per-task rows / consensus), falls back to
the live workflow state while running, and produces localized row names,
status labels and friendly error text (`path outside writable roots: <path>` is
split into a short reason plus a path line).

The right-hand sidebar tab renders these helpers and nothing else in the
transcript: `renderOrchestrationIndexHtmlImpl` lists every workflow/team call in
the session, `renderOrchestrationOverviewHtmlImpl` shows one run as the flat
automation-history list (`history-date-title` + `history-timeline-item` rows),
and `renderOrchestrationTaskDetailHtmlImpl` shows one task's detail. Every task
row is clickable, including failed rows; a failed task detail reuses the
sub-agent error presentation (`emptyStateWithSub("ban", ...)`) with the full
raw error text escaped. There is no live workflow card in the transcript and no
summary card, progress segments, boxes or decorative chrome.

`renderSubAgentOrchestrationImpl` is a thin fallback that delegates to the
overview renderer for any legacy breadcrumb path. Raw result dumps and merged
child transcripts are never rendered for these modes.