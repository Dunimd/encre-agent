# `desktop/renderer/src/chat/tool_body.ts`

| Field | Value |
|---|---|
| Size | 478 lines |
| Source | [tool_body.ts](../../../../desktop/renderer/src/chat/tool_body.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TOOL_BODY_SLOT` | const | `export const TOOL_BODY_SLOT = "chat.tool.body";` | PUBLIC |
| `isCollapsedPlaceholder` | function | `export function isCollapsedPlaceholder(result: string): boolean {` | PUBLIC |
| `ToolBodyKind` | type | `export type ToolBodyKind =` | PUBLIC |
| `ToolBodyContext` | interface | `export interface ToolBodyContext {` | PUBLIC |
| `ToolBodySpec` | type | `export type ToolBodySpec = {` | PUBLIC |
| `registerToolBody` | function | `export function registerToolBody<T extends ToolBodySpec = ToolBodySpec>(spec: T): () => void {` | PUBLIC |
| `unregisterToolBody` | function | `export function unregisterToolBody(id: string): boolean {` | PUBLIC |
| `listToolBodies` | function | `export function listToolBodies(): ToolBodySpec[] {` | PUBLIC |
| `resolveToolBody` | function | `export function resolveToolBody(ctx: ToolBodyContext, kind: ToolBodyKind): ToolBodySpec \| null {` | PUBLIC |
| `renderToolBody` | function | `export function renderToolBody(ctx: ToolBodyContext, kind: ToolBodyKind): string {` | PUBLIC |
| `stripToolResultEnvelopes` (via `core/tool_result_display.ts`) | — | — | `renderToolBody` and `parseExecutionEnvelope` strip backend `<untrusted_tool_result>` / `[encre.safety]` wrappers before rendering or parsing tool output. |
| `diffFileName` | function | `export function diffFileName(result: string): string {` | PUBLIC |
| `renderDiffBody` | function | `export function renderDiffBody(result: string): string {` | PUBLIC |
| `ensureToolBodies` | function | `export function ensureToolBodies(): void {` | PUBLIC |
| `parseExecutionEnvelope` | function | `export function parseExecutionEnvelope(result: string): Record<string, unknown> \| null {` | PUBLIC |
| `renderTerminalBody` | function | `export function renderTerminalBody(result: string): string {` | PUBLIC |
| `isExecutionEnvelope` | function | `export function isExecutionEnvelope(result: string): boolean {` | PUBLIC |
| `renderPreBody` | function | `export function renderPreBody(result: string): string {` | PUBLIC |
| `renderWebResults` | function | `export function renderWebResults(result: string): string {` | PUBLIC |
| `splitMarkdownEntries` | function | `export function splitMarkdownEntries(text: string): { title: string; url: string; snippet: string }[] {` | PUBLIC |
| `renderWebEntry` | function | `export function renderWebEntry(num: number, title: string, url: string, snippet: string): string {` | PUBLIC |
| `renderWebFetchedContent` | function | `export function renderWebFetchedContent(result: string): string {` | PUBLIC |
| `_lineSimilarity` | function | `export function _lineSimilarity(a: string, b: string): number {` | PUBLIC |
