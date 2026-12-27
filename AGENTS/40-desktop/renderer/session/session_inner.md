# `desktop/renderer/src/session/session_inner.ts`

| Field | Value |
|---|---|
| Size | 5992 lines |
| Source | [session_inner.ts](../../../../desktop/renderer/src/session/session_inner.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TabDef` | interface | `export interface TabDef {` | PUBLIC |
| `AssistTileCfg` | interface | `export interface AssistTileCfg {` | PUBLIC |
| `DEFAULT_TILE_IDS` | const | `export const DEFAULT_TILE_IDS: readonly string[] = ["terminal", "editor", "review", "browser"];` | PUBLIC |
| `isBuiltinTileDefaultLabel` | function | `export function isBuiltinTileDefaultLabel(id: string, label: string): boolean {` | PUBLIC |
| `isBuiltinTileDefaultIcon` | function | `export function isBuiltinTileDefaultIcon(id: string, icon: string): boolean {` | PUBLIC |
| `ASSIST_TILE_ICONS` | const | `export const ASSIST_TILE_ICONS: readonly string[] = [` | PUBLIC |
| `defaultHomeTiles` | function | `export function defaultHomeTiles(): AssistTileCfg[] {` | PUBLIC |
| `serializeAssistTiles` | function | `export function serializeAssistTiles(cfg: AssistTileCfg[]): string {` | PUBLIC |
| `parseAssistTiles` | function | `export function parseAssistTiles(raw: unknown): AssistTileCfg[] {` | PUBLIC |
| `PlacedTile` | interface | `export interface PlacedTile {` | PUBLIC |
| `layoutHomeTiles` | function | `export function layoutHomeTiles(tiles: AssistTileCfg[], opts?: { includeHidden?: boolean }): { placed: PlacedTile[]; pages: number…` | PUBLIC |
| `SessionInner` | class | `export class SessionInner {` | PUBLIC |

## INTERNAL — non-exported functions

`inChildWindow`, `terminalFontFamily`, `terminalCursorStyle`, `terminalCursorInactiveStyle`, `editorViewOptions`, `editorTabIndent`, `editorCursorStyle`, `editorCursorBlinking`, `terminalFontWeight`, `editorRenderWhitespace`, `reviewSettingsSig`, `tabLabel`, `termIcon`, `assistTileIcon`, `tabIcon`, `getTerminalAllText`, `dismissShellDropdown`, `_loadTabs`, `_saveTabs`, `_settingBool`, `_settingInt`, `_settingNum`, `_settingStr`

## Plugin-only rules/contributions (sync)

- `renderProjectRulesPanel` (project rules sidebar panel) removed.
- The file explorer's `fetchDir` delegates to the shared `fetchDirectoryEntries()` layer in `features/files.ts` (same main-process directory entry shape, sort order and in-flight dedupe; the workspace attachment browser streams the same entries progressively and sorts each batch with the same `sortDirectoryEntries` comparator).
- `setupOfficePanel` passes `onDirtyChange` into `mountOfficeViewer`; unsaved Office edits share `_dirtyTabs` with unsaved code tabs (tab dirty pencil icon via `_refreshTabClose`, close confirmation in `closeTab`, cleared on close / tab removal and on the initial office mount). `_doRenderTabs` marks `tab.type === "office"` dirty tabs the same way as `"code"`.

## Review panel body

- The review body (file tree + sash + diff board) is built by session/review_view.ts: uildReviewTreeEl renders the v-tree-* file tree (rows carry data-path; the panel's single delegated click handler matches .rv-tree-file), mountReviewDiff renders the v-file / v-row / v-ln / v-code board into .si-review-diff (the only scroll container).
- _reviewDiffCache / parseDiff / parseDiffFn / cachePut were removed with the HTML-string board; the tree cache (_reviewTreeCache, cachePutEl) now holds built HTMLElements.
- pplyContainerClasses toggles v-wrap / v-split / v-collapsed on .si-review-diff; outeWheel moves .rv-split-side columns in split view and the pane itself in inline view.


## Orchestration sidebar tab

`openOrchestrationTab(toolCallId?)` reveals the right sidebar and opens (or focuses) the `type: "orchestration"` tab. With a tool call id it shows that workflow/team run's automation-history-style task list; without one it shows the session index. Task rows open a task detail page in the same tab; failed task details use the sub-agent error state. Workflow state and message updates refresh the panel live, and the `workflow` icon plus `sessionInner.tabOrchestration` label are translated on locale change.
