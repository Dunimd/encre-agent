# `desktop/renderer/src/chat/diff_render.ts`

| Field | Value |
|---|---|
| Size | 655 lines |
| Source | [diff_render.ts](../../../../desktop/renderer/src/chat/diff_render.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `expandDiffToFullFile` | function | `export function expandDiffToFullFile(diffText: string, fileContent: string, maxRows?: number): string` | PUBLIC |
| `DiffRenderOptions` | interface | `export interface DiffRenderOptions {` | PUBLIC |
| `renderDiffHtml` | function | `export function renderDiffHtml(` | PUBLIC |
| `unquoteGitPath` | function | `export function unquoteGitPath(raw: string): string` | PUBLIC |
| `DiffLine` | interface | `export interface DiffLine {` | PUBLIC |
| `parseDiff` | function | `export function parseDiff(diffText: string, maxLines?: number): {` | PUBLIC |
| `setupSplitViewScrollSync` | function | `export function setupSplitViewScrollSync(container: HTMLElement): void {` | PUBLIC |

## INTERNAL — non-exported functions

`isDiffMetaLine`, `visualWidth`, `clipLine`, `isWhitespaceOnly`, `contentWidthStyle`, `renderRow`, `renderSplitView`, `addRow`, `flushQueues`, `bindSync`

