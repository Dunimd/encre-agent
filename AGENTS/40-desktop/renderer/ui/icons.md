# `desktop/renderer/src/ui/icons.ts`

| Field | Value |
|---|---|
| Size | 115 lines |
| Source | [icons.ts](../../../../desktop/renderer/src/ui/icons.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLATFORM_ICON_BASE` | const | `export const PLATFORM_ICON_BASE = "assets/platforms";` | PUBLIC |
| `SEARCH_ENGINE_ICON_BASE` | const | `export const SEARCH_ENGINE_ICON_BASE = "assets/search-engines";` | PUBLIC |
| `platformIconSrc` | function | `export function platformIconSrc(id: string): string {` | PUBLIC |
| `searchEngineIconSrc` | function | `export function searchEngineIconSrc(id: string): string {` | PUBLIC |
| `assetIconHtml` | function | `export function assetIconHtml(src: string, size = 22, extraClass = "", extraStyle = ""): string {` | PUBLIC |
| `platformIconHtml` | function | `export function platformIconHtml(id: string, size = 22, extraClass = "", extraStyle = ""): string {` | PUBLIC |
| `appMarkHtml` | function | `export function appMarkHtml(size = 34): string {` | PUBLIC |
| `overlayGlyphSvg` | function | `export function overlayGlyphSvg(kind: "check" \| "refresh", size = 32): string {` | PUBLIC |
| `terminalIconDataUri` | function | `export function terminalIconDataUri(): string {` | PUBLIC |

## Notes

- The unified connector mark is **not** defined here: it is the
  `CONNECTOR_ICON` custom glyph in `ui/primitives.ts`, rendered through
  `lucideIcon("connector", ...)` on every connector surface (the old
  `mcpMarkHtml` helper was removed).
- File-type icons are **not** resolved here. Every surface that paints a file icon —
  file tree, tab strip, search results, review cards, the office viewer top bar and the
  browser download list — calls `features/files.ts:getFileIcon`. The lucide-based
  `fileTypeGlyph` resolver this module used to export was deleted with the browser
  download list migration, so one icon table now drives the whole app.
