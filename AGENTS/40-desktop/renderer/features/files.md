# `desktop/renderer/src/features/files.ts`

| Field | Value |
|---|---|
| Size | 814 lines |
| Source | [files.ts](../../../../desktop/renderer/src/features/files.ts) |

The composer is the ONLY file drop surface. `composerHint` paints the shared
`dropHintHtml({ variant: "files", ... })` block from `ui/primitives.ts` (the
three folded cards artwork —black `image` tile over `file-text` + `folder`
ghost cards —plus `files.dropHint` title + `files.dropHintSub` subtitle)
inside the composer itself, the same visual system used by the market
add-plugin dropzone. The hint element is created after boot, so it calls
`safeCreateIcons(el)` after setting `innerHTML` to hydrate the lucide glyphs.
There is no window-wide overlay: dragging over the transcript/content area
shows nothing and a drop there attaches nothing (it is still `preventDefault`ed
so the browser never navigates to the file).

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ATTACH_PLACEHOLDER_RE` | const | `export const ATTACH_PLACEHOLDER_RE = /<attach\s+n="([^"]*)"(?:\s+c="\d+")?\s*\/>/g;` | PUBLIC |
| `encodeAttachName` | function | `export function encodeAttachName(name: string): string {` | PUBLIC |
| `decodeAttachName` | function | `export function decodeAttachName(raw: string): string {` | PUBLIC |
| `attachPlaceholder` | function | `export function attachPlaceholder(name: string): string {` | PUBLIC |
| `getFileIcon` | function | `export function getFileIcon(name: string): string {` | PUBLIC |
| `getFolderIcon` | function | `export function getFolderIcon(_name: string, open?: boolean): string {` | PUBLIC |
| `Files` | class | `export class Files {` | PUBLIC |
| `buildAttachChip` | function | `export function buildAttachChip(att: AttachmentMeta): HTMLSpanElement {` | PUBLIC |
| `restoreComposerWithChips` | function | `export function restoreComposerWithChips(` | PUBLIC |
| `sortDirectoryEntries` | function | `export function sortDirectoryEntries(entries: DirEntry[]): DirEntry[] {` | PUBLIC |
| `fetchDirectoryEntries` | function | `export async function fetchDirectoryEntries(dirPath: string): Promise<DirEntry[]> {` | PUBLIC |
| `ensureSessionFilesDir` | function | `export async function ensureSessionFilesDir(): Promise<string> {` | PUBLIC |
| `prepareFileAttachment` | function | `export async function prepareFileAttachment(sourcePath: string): Promise<PreparedAttachment> {` | PUBLIC |
| `attachFilePaths` | function | `export async function attachFilePaths(paths: string[]): Promise<{ attached: AttachmentMeta[]; tooLarge: boolean; failed: boolean }> {` | PUBLIC |
| `attachTextContent` | function | `export async function attachTextContent(name: string, content: string, mimeType = "text/plain"): Promise<AttachmentMeta \| null> {` | PUBLIC |

## INTERNAL —non-exported functions

`readBatch`, `baseNameOf`, `comparePath`, `pathWithin`, `sessionTmpDir`, `attachmentFromRecord`, `lightSurface`, `setiIconId`, `svgDataUri`, `glyphUri`, `officeIconUri`

## Notes —file icons

- `setiIconId` mirrors VS Code's Seti lookup exactly: exact file name first, then
  progressively longer dotted suffixes (`file.tar.gz` →`tar.gz` →`gz` →`_default`).
  A leading dot is tested once as the extension (`.gitignore` →`gitignore`) and ends the
  loop; dotfiles without a mapped extension (`.coverage`) fall back to `_default`.
- Two icon kinds, one resolver. `glyphUri` paints a single Seti outline in the theme
  colour and caches it in `iconUriCache` (`glyph|colour`, one data URI per icon per theme);
  `officeIconUri` returns the path of the matching Office tile
  (`assets/file-icons/<stem>.svg`, plain checked-in SVG files, no runtime assembly).
  `getFileIcon` tries the Office map first, then `SETI_ICONS`.
- `OFFICE_ICON_BASE` / `OFFICE_ICON_FILES` are the only place the `_office_*` ids meet
  their artwork; the tiles are Microsoft trademarked —never recolour or re-cut them.
- Glyph paths return a `data:image/svg+xml` URI, Office tiles return a renderer-relative
  asset path. Callers paint both as `<img src>`.
- Icon ids are one-per-shape: the generator collapses colour-only duplicates, so two files
  of the same kind can never render in two different hues.

## Attachment picker (sync)

- `fetchDirectoryEntries(dirPath)` / `sortDirectoryEntries(entries)` are the shared directory-listing layer: they call the `listDirectory` IPC, sort folders-first by name, coalesce concurrent requests in `_dirInflight`, and are consumed by the sidebar file explorer (`session_inner.ts` `fetchDir`). The workspace attachment browser instead consumes the main-process progressive stream (`window.electronAPI.listDirectoryStream`, entry shape shared with `listDirectory`) and applies the same `sortDirectoryEntries` comparator per streamed batch; `fetchDirectoryEntries` remains its one-shot fallback when streaming is unavailable.
- `Files.promptForAttachments()` opens the `pickAttachments` IPC and routes returned files/directories through `readPaths`; used by general-mode "Add files/folders" and the attach/upload keybinds.
- `Files.attachWorkspacePath(targetPath)` attaches a file or directory picked from the workspace browser through the shared `attachFilePaths` flow and enforces `MAX_SINGLE_SIZE` (returns `"too_large"` without attaching when exceeded).
- Attachment staging is the single ingest path for every caller: `prepareFileAttachment` resolves the active session files dir (`ensureSessionFilesDir`, cached from `session_ready` or requested via `get_session_files_dir`), keeps files already inside the session files dir or active workspace in place, and stages every other file/image into `<session files dir>/tmp/` through the `attachments:stage` IPC (same copy also backs clipboard `File` objects and editor-buffer text via `attachTextContent`). `attachFilePaths` batches it and registers the resulting `AttachmentMeta`s; there is no path-less/base64 attachment shape anymore.
