# `desktop/renderer/src/session/office/chrome.ts`

| Field | Value |
|---|---|
| Size | 1063 lines |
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
  Fluent Acrylic material (`.si-office-popover` is covered by the canonical selectors in `styles/000-foundation.css`).
- The ribbon root cancels `mousedown` default (except on real inputs/contenteditable), so
  pressing a ribbon command keeps the Office editor's caret and text selection instead of
  blurring it and dropping the edit session.
- `RibbonSelect` and `RibbonMenu` are built on the app's shared dropdown
  (`renderDropdownImpl(..., "ribbon")` + `bindDropdownImpl(..., holder)`) through the internal
  `buildRibbonDropdown` helper: same `.settings-dropdown` markup, open/close, placement and
  Fluent Acrylic menu as every other dropdown; `refresh()` syncs the trigger label and selected row
  without firing `onChange`. Binding passes the detached `holder` as the lookup root so the
  trigger/item listeners attach before the control is mounted. The menu is viewport-fixed
  (`.si-office-rdd .settings-dropdown`) so the horizontally scrolling ribbon page never clips it;
  `placeDropdown`'s paint band treats fixed menus as bounded by the window. Because the base
  dropdown carries `min-width: 100%`, the fixed ribbon menu resets `min-width: 0` and sizes to
  `max-content` (otherwise the fixed menu resolves 100% against the viewport and spans the
  whole window).
- Office accents follow the active Encre theme (`--office-app: var(--accent)` tints container
  outlines/handles, active tabs, ribbon toggles and primary actions), while all Office
  backgrounds stay on the session-sidebar paper colour (`--office-canvas` and the ribbon,
  rail, find bar, sheet bar and status bar use `var(--bg-primary)` — no per-app Word blue /
  Excel green / PPT orange brand colours, no themed chassis fill). Semantic error/success
  colours use `--error` / `--success`.
- There is no document title bar (the session tab strip owns the file name).
  `buildQuickActions` renders undo / redo / save / reveal and is passed to `buildRibbon` as
  its `trailing` element so it docks at the right end of the tab row; the save button shows an
  accent dot while dirty and undo/redo follow the `setHistory(canUndo, canRedo)` predicates.
- `buildRibbon` uses the project `.tab-bar` / `.tab` control for the page tabs, now centred in
  the tab row (the right-docked `.si-office-rtrail` holds quick actions + collapse, with
  symmetric row padding so the strip centres on the ribbon midpoint); tabs stay on one line
  and shrink with ellipsis instead of wrapping. Each page holds a `.si-office-rtrack`
  (`width:100%; flex-wrap:nowrap; justify-content:center`) with one row of `.si-office-rgroup`
  columns. A `ResizeObserver` on the ribbon calls `fitRibbon()`: it compares the active page's
  natural full width (`naturalPageWidth`) with the real available width and toggles
  `.is-compact`. In compact mode every group hides its full control row (kept laid out
  invisibly so popovers still anchor correctly) and shows one model-selector
  (`input-selector`) shared-dropdown face styled as the chevron-less vertical Office big
  command (real icon above label, e.g. "从当前页开始"). Its label/icon come from the group's primary real
  command (first big button, otherwise `RibbonGroupSpec.compactLabel ?? caption` plus
  `RibbonGroupSpec.icon`/first icon). Selecting any menu row clicks that group's real button
  — one representative command per group with every command still reachable, no wrapping
  into extra rows and no horizontal scrollbar. `refresh()` re-evaluates every
  control's `active()` / `disabled()` / `value()`, `select(id)` auto-expands when collapsed
  and re-runs `fitRibbon()` for the newly active page.
  `buildRibbon` also wraps the trailing quick actions and collapse button in `.si-office-rtrail`.
- `RibbonRow` accepts any non-big control (`RibbonSmall`, `RibbonSelect`, `RibbonColor`,
  `RibbonMenu`) so selects, compact colour pickers and icon buttons can share one inline row.
  `RibbonColor.compact` drops the visible text label and renders the icon + swatch bar +
  caret only (the tooltip/aria-label keeps the localized command name).
- `RibbonSelect`, `RibbonColor` and `RibbonMenu` accept `disabled?: () => boolean`; `refresh()`
  syncs the disabled state (`.is-disabled` / native `disabled`), so contextual Office commands
  grey out instead of notifying when unavailable.
- `openColorPickerPopover(anchor, { current, allowClear?, clearLabel?, onChange })` renders the
  app's shared colour picker (`ui/color-picker.ts`, HSV plane + hue strip + HEX/RGB) inside the
  Office popover; the shared trigger is hidden, the panel is embedded statically, and `onChange`
  yields an uppercase hex without `#` (or `""` from the clear button).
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