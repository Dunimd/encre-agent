# `desktop/renderer/src/chat/chat_tool_display.ts`

| Field | Value |
|---|---|
| Size | 567 lines |
| Source | [chat_tool_display.ts](../../../../desktop/renderer/src/chat/chat_tool_display.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `compactText` | function | `export function compactText(value: unknown, max = 88): string {` | PUBLIC |
| `toolFilePath` | function | `export function toolFilePath(tc: ToolCallState): string {` | PUBLIC |
| `toolFileLinkTarget` | function | `export function toolFileLinkTarget(tc: ToolCallState): string {` | PUBLIC — full path for clickable file-read summary strips (`card="item"`, `result="file"`) |
| `compactPath` | function | `export function compactPath(p: string, max = 88): string {` | PUBLIC |
| `extractJsonSummary` | function | `export function extractJsonSummary(result: string): string \| null {` | PUBLIC |
| `toolRunningPercent` | function | `export function toolRunningPercent(tc: ToolCallState): string {` | PUBLIC |
| `firstParam` | function | `export function firstParam(tc: ToolCallState, keys: string[]): string { for (const key of keys) {` | PUBLIC |
| `getToolSummary` | function | `export function getToolSummary(tc: ToolCallState): string {` | PUBLIC |
| `getToolInlineSummary` | function | `export function getToolInlineSummary(tc: ToolCallState): string {` | PUBLIC |
| `getAgentName` | function | `export function getAgentName(tc: ToolCallState): string {` | PUBLIC |
| `formatAgentLabel` | function | `export function formatAgentLabel(rawName: string): string {` | PUBLIC |
| `subAgentCrumbName` | function | `export function subAgentCrumbName(tc: ToolCallState, taskIndex?: number): string {` | PUBLIC |
| `parseOption` | function | `export function parseOption(raw: string): { label: string; desc: string } {` | PUBLIC |
| `getToolBodyText` | function | `export function getToolBodyText(tc: ToolCallState): string {` | PUBLIC |
| `renderDiff` | function | `export function renderDiff(result: string): string {` | PUBLIC |
| `getThinkingSummary` | function | `export function getThinkingSummary(text: string, elapsed?: number): string {` | PUBLIC |
| `createLucideIcons` | function | `export function createLucideIcons(root: HTMLElement): void {` | PUBLIC |
| `saveVideoPlayback` | function | `export function saveVideoPlayback(scope?: HTMLElement): Array<{id: string; t: number; p: boolean}> {` | PUBLIC |
| `restoreVideoPlayback` | function | `export function restoreVideoPlayback(states: Array<{id: string; t: number; p: boolean}>, scope?: HTMLElement): void {` | PUBLIC |
| `flashCopyButton` | function | `export function flashCopyButton(btn: HTMLElement): void {` | PUBLIC |

## INTERNAL — non-exported functions

`toolTargetUrl`, `parsedArguments`, `normalizeDisplayPath`, `displayPathKey`, `displayFilePath`


File tool summaries (`result="file"`) display a relative path when the target is inside the active workspace in work mode, or inside the current session files directory in other modes; targets outside that root keep the full path (and clickable read links still carry the full path via `toolFileLinkTarget`). The file summary is derived from the call arguments before any result-state branch, so collapsed/compacted results never blank it.


`isOrchestrationToolCall(tc)` identifies an `agent` call whose mode is `workflow` or `team`; those calls stay ordinary agent strips in the transcript and route their detail to the sidebar.
