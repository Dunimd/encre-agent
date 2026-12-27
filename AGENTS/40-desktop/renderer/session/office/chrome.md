# `desktop/renderer/src/session/office/chrome.ts`

| Field | Value |
|---|---|
| Size | 903 lines |
| Source | [chrome.ts](../../../../../desktop/renderer/src/session/office/chrome.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `OfficeShellBridge` | interface | slice of `window.electronAPI` used by the Office apps | PUBLIC |
| `shellBridge` | function | `export function shellBridge(): OfficeShellBridge \| null` | PUBLIC |
| `bytesToBase64` | function | `export function bytesToBase64(bytes: Uint8Array): string` | PUBLIC |
| `el` | function | `export function el<K extends keyof HTMLElementTagNameMap>(tag, className?, text?)` | PUBLIC |
| `iconBtn` | function | `export function iconBtn(icon, title, className = "si-office-tbtn"): HTMLButtonElement` | PUBLIC |
| `closeActivePopover` | function | `export function closeActivePopover(): void` | PUBLIC |
| `openPopover` | function | `export function openPopover(anchor, build: (close) => HTMLElement, className?): () => void` | PUBLIC |
| `APP_ICON` | const | `export const APP_ICON: Record<"word" \| "excel" \| "ppt", string>` | PUBLIC |
| `QuickActionsController` | interface | `el`, `setDirty`, `setEditable`, `bind`, `setHistory`, `refresh` | PUBLIC |
| `buildQuickActions` | function | `export function buildQuickActions(opts?: { hasReveal?: boolean }): QuickActionsController` | PUBLIC |
| `RibbonBig`/`RibbonSmall`/`RibbonSelect`/`RibbonColor`/`RibbonMenu` | interfaces | ribbon control specs | PUBLIC |
| `RibbonRow`/`RibbonColumn`/`RibbonGroupSpec`/`RibbonPageSpec` | interfaces | ribbon layout specs | PUBLIC |
| `RibbonController` | interface | `el`, `select(id)`, `activeId()`, `refresh()`, `toggleCollapse()` | PUBLIC |
| `buildRibbon` | function | `export function buildRibbon(pages: RibbonPageSpec[], appRoot: HTMLElement, trailing?: HTMLElement): RibbonController` | PUBLIC |
| `FindImpl` / `TextFinder` | interfaces | `search/step/clear` (+ `position()` for the n/total cursor) | PUBLIC |
| `FindBarController` | interface | `bar`, `open`, `close`, `setCount(current, total)`, `isOpen` | PUBLIC |
| `buildFindBar` | function | `export function buildFindBar(onSearch, onStep, onClear): FindBarController` | PUBLIC |
| `createTextFinder` | function | `export function createTextFinder(root, opts?: { exclude?: string }): TextFinder` | PUBLIC |
| `StatusBarController` / `StatusAction` | interfaces | `el`, `setStats`, `setSelection`, `setLabel`, `bind(onDelta, onFit)`, `addAction(icon, title, onClick)` returning `{ el, setActive(active) }` | PUBLIC |
| `buildStatusBar` | function | `export function buildStatusBar(pager?: HTMLElement): StatusBarController` | PUBLIC |
| `ZOOM_MIN` / `ZOOM_MAX` | const | `30` / `300` | PUBLIC |
| `clampZoom` | function | `export function clampZoom(pct: number): number` | PUBLIC |
| `fitPctFor` | function | `export function fitPctFor(el: HTMLElement, currentZoom: number): number` | PUBLIC |
| `OfficeAppEnv` | interface | contract every editor receives from `office_viewer.ts` | PUBLIC |
| `OfficeAppHandle` | interface | `{ destroy(): void }` | PUBLIC |
| `clearHighlights` | function (re-export) | clears the CSS Highlight ranges used by find | PUBLIC |
| `Dialog` | class (re-export) | re-export of `ui/dialog.ts` (`confirmIn` / `promptIn`) | PUBLIC |

## Notes

- `openPopover` keeps at most one floating panel; outside pointer-down, Escape, resize and
  scroll dismiss it, and it is clamped inside the viewport. Its surface is the shared dynamic
  glass (`.si-office-popover` is listed in `ui/glass.ts` `GLASS_TARGETS`).
- `RibbonSelect` and `RibbonMenu` are built on the app's shared dropdown
  (`renderDropdownImpl(..., "ribbon")` + `bindDropdownImpl`) through the internal
  `buildRibbonDropdown` helper: same `.settings-dropdown` markup, open/close, placement and
  glass menu as every other dropdown; `refresh()` syncs the trigger label and selected row
  without firing `onChange`. The menu is viewport-fixed (`.si-office-rdd .settings-dropdown`)
  so the horizontally scrolling ribbon page never clips it; `placeDropdown`'s paint band
  treats fixed menus as bounded by the window.
- There is no document title bar (the session tab strip owns the file name).
  `buildQuickActions` renders undo / redo / save / reveal and is passed to `buildRibbon` as
  its `trailing` element so it docks at the right end of the tab row; the save button shows an
  accent dot while dirty and undo/redo follow the `setHistory(canUndo, canRedo)` predicates.
- `buildRibbon` uses the project `.tab-bar` / `.tab` control for the page tabs (forced
  `flex: 0 0 auto`, left-aligned compact) and a collapsible command area
  (`.si-office-rpages`); `refresh()` re-evaluates every control's `active()` / `disabled()` /
  `value()`, `select(id)` auto-expands when collapsed.
- `RibbonRow` accepts any non-big control (`RibbonSmall`, `RibbonSelect`, `RibbonColor`,
  `RibbonMenu`) so selects, compact colour pickers and icon buttons can share one inline row.
  `RibbonColor.compact` drops the visible text label and renders the icon + swatch bar +
  caret only (the tooltip/aria-label keeps the localized command name).
- `createTextFinder` highlights hits non-destructively with the CSS Custom Highlight API
  (`::highlight(si-office-find-all)` / `::highlight(si-office-find-current)`) so the
  document DOM is never mutated.
- `OfficeAppEnv` members: `app`, `root`, `content`, `side`, `quick`, `status`, `findbar`,
  `pager`, `ext`, `fileName`, `filePath?`, `bytes`, `buffer`, `setDirty`, `toast`,
  `installRibbon(pages)`, `bindFind(impl)`, `setHistory(canUndo, canRedo)`.
- `shellBridge()` reads `window.electronAPI` lazily and tolerates its absence (saving then
  reports failure instead of throwing); `writeFileBase64` is the binary save channel
  (`desktop/main.ts`), `readFileBase64` reads the bytes when a tab is first opened, `revealPath`
  shows the file in the OS file manager, `writeFile` is the existing text writer.
- All labels are i18n keys under `sessionInner.office.*`; icons go through `lucideIcon`.