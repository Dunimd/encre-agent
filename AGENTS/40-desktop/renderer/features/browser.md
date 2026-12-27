# `desktop/renderer/src/features/browser.ts`

| Field | Value |
|---|---|
| Size | 2256 lines |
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
