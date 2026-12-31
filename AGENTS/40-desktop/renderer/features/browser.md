# `desktop/renderer/src/features/browser.ts`

| Field | Value |
|---|---|
| Size | 2299 lines |
| Source | [browser.ts](../../../../desktop/renderer/src/features/browser.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `activeBrowserView` | function | `export function activeBrowserView(): BrowserView \| null {` | PUBLIC |
| `browserSurfaceActive` | function | `export function browserSurfaceActive(): boolean {` | PUBLIC |
| `dispatchBrowserShortcut` | function | `export function dispatchBrowserShortcut(id: string): void {` | PUBLIC |
| `SearchEngine` | interface | `export interface SearchEngine {` | PUBLIC |
| `SEARCH_ENGINES` | const | `export const SEARCH_ENGINES: SearchEngine[] = [` | PUBLIC |
| `getDefaultSearchEngine` | function | `export function getDefaultSearchEngine(): SearchEngine {` | PUBLIC |
| `getDefaultHomepage` | function | `export function getDefaultHomepage(): string {` | PUBLIC |
| `browserZoomFactor` | function | `export function browserZoomFactor(): number {` | PUBLIC |
| `browserForceLightPage` | function | `export function browserForceLightPage(): boolean {` | PUBLIC |
| `buildSearchUrl` | function | `export function buildSearchUrl(input: string, engine?: SearchEngine): string {` | PUBLIC |
| `BrowserViewOptions` | interface | `export interface BrowserViewOptions {` | PUBLIC |
| `BrowserView` | class | `export class BrowserView {` | PUBLIC |

## INTERNAL — non-exported functions

`readSS`, `writeSS`, `removeSS`, `queue`, `isKeyField`, `detect`, `stash`, `confirmPending`, `checkNavigation`, `hookNetwork`, `isExplicitScheme`, `isLocalFilePath`, `pathTofileUrl`, `isHostLike`, `hostToUrl`, `toBrowserUrl`, `normalizeNavigationTarget`, `bindUnloadRequestFanout`, `applyAgentControlToAll`, `ensureAgentControlListener`, `onDocClick`, `search`

## Notes — download-list icons

- A download row paints `features/files.ts:getFileIcon(filename)` as a 14px `<img>` inside
  `.browser-dl-tile`. It used to call the lucide-based `ui/icons.ts:fileTypeGlyph`, which
  was a second, independent icon table (own extension lists, own colour classes); that
  resolver is gone, so a downloaded `.docx` and the same file in the tree now show the
  identical icon. The `.browser-dl-tile-*` colour rules in `styles/200-browser.css` were
  deleted with it.

## Notes — load-failure screen

- `did-fail-load` (main frame, `errorCode !== -3`) is the single error trigger; Electron
  leaves a failed guest on a blank internal document whose `getURL()` is still the
  requested URL, so the event (not a URL check) decides failure. `showError()` mounts the
  shared `.si-empty-center` with only an icon (`triangle-alert`) and one title line
  (`browserNav.failedToLoad`, localized via `data-i18n`) — no subtitle, no in-panel
  button; retrying is the nav bar's reload button.
- `_showedError` is the sole error-state flag: set by `did-fail-load`, cleared only by a
  new main-frame navigation (`did-start-navigation` / `navigate` / `goBack` / `goForward`
  → `hideStatus`). `dom-ready`, `did-finish-load` and `did-stop-loading` all fire on the
  blank error document, so they go through `_settleStatus()` (hides only when
  `_showedError` is false) to keep the panel mounted. History entries and bookmarking
  skip while `_showedError` is set.
- `reload()` always goes through `navigate()` (a fresh `loadURL`) for the target URL —
  `_failedUrl` when the error screen is up, otherwise `_pendingUrl` (last main-frame
  navigation target, also updated on `did-start-navigation` which syncs the URL input),
  falling back to `getUrl()` / the input. `webview.reload()` would restore the stale
  committed page (or nothing) after a stopped/failed navigation.
- The reload button (`.browser-reload-btn`) is Edge-style: `_setLoadingUi()` toggles
  `.is-loading` (glyphs `rotate-cw` ↔ `x`, tooltip `browserNav.reload` ↔ `browserNav.stop`)
  on main-frame `did-start-navigation` / `did-stop-loading` / `did-fail-load`; clicking it
  while loading calls `_stopLoading()` (`webview.stop()`), clicking again reloads the
  stopped target URL.
- `navigate()` uses `webview.loadURL()` (with the `src` attribute as fallback) because
  re-assigning `src` to the URL that just failed leaves the guest stuck loading without
  firing `did-fail-load` again.
