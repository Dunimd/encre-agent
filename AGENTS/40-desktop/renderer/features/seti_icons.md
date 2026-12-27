# `desktop/renderer/src/features/seti_icons.ts`

| Field | Value |
|---|---|
| Size | 1077 lines |
| Source | [seti_icons.ts](../../../../desktop/renderer/src/features/seti_icons.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `SetiIcon` | interface | `export interface SetiIcon {` | PUBLIC |
| `SETI_PATHS` | const | `export const SETI_PATHS: Record<string, string> = {` | PUBLIC |
| `SETI_ICONS` | const | `export const SETI_ICONS: Record<string, SetiIcon> = {` | PUBLIC |
| `SETI_DEFAULT_ICON` | const | `export const SETI_DEFAULT_ICON = "_default";` | PUBLIC |
| `SETI_FILE_NAMES` | const | `export const SETI_FILE_NAMES: Record<string, string> = {` | PUBLIC |
| `SETI_FILE_EXTS` | const | `export const SETI_FILE_EXTS: Record<string, string> = {` | PUBLIC |
| `SETI_LIGHT_FILE_NAMES` | const | `export const SETI_LIGHT_FILE_NAMES: Record<string, string> = {` | PUBLIC |
| `SETI_LIGHT_FILE_EXTS` | const | `export const SETI_LIGHT_FILE_EXTS: Record<string, string> = {` | PUBLIC |
| `SETI_FOLDER_GLYPHS` | const | `export const SETI_FOLDER_GLYPHS: Record<string, string> = {` | PUBLIC |

## Notes

- This module holds **glyph data only**: `SETI_PATHS` + `SETI_ICONS` are single-outline
  glyphs flattened from the Seti font that ships with Visual Studio Code (one fill colour
  per theme), and the four lookup tables map file names / extensions onto those ids.
  `features/files.ts:getFileIcon` is the one resolver every surface calls.
- The Microsoft 365 file types are **not** here. Their full-colour artwork is the official
  Microsoft Fabric brand-icons `product/*` app tile, stored as one plain SVG file per app in
  `desktop/renderer/assets/file-icons/` (`word.svg`, `excel.svg`, `powerpoint.svg`,
  `onenote.svg`, `outlook.svg`, `access.svg`, `visio.svg`, `project.svg`, `office.svg`).
  `features/files.ts` owns the `_office_*` id → file mapping and paints them as
  `<img src="assets/file-icons/<stem>.svg">`. Do not recolour or re-cut this art: it is
  Microsoft trademarked.
- Only the extension table knows about Office: `SETI_FILE_EXTS` maps `doc/docx/…/odt` →
  `_office_word`, `xls/xlsx/…/ods` → `_office_excel`, `ppt/pptx/…/odp` →
  `_office_powerpoint`, and so on for OneNote, Outlook, Access, Visio, Project and
  Publisher. Those nine ids never appear in `SETI_ICONS`. `_office_publisher` (`.pub`) uses
  the generic Office tile because Microsoft ships no Publisher app tile. `csv` is not an
  Office document and keeps the Seti `_csv` glyph.
- The Seti font has **no PowerPoint glyph** (its codepoint run goes `_windows` → `_zip`),
  which is why `.ppt`/`.pptx` used to fall back to the generic page.
- Regenerate with `python tmp/js/gen_seti.py`; do not edit the file by hand. Everything that
  paints a file icon (file tree, tab strip, office viewer top bar, browser download list,
  rule rows) resolves through `features/files.ts:getFileIcon`.
- The generator enforces four table invariants, so a regeneration can never reintroduce
  them: (1) **one shape, one icon** — the Seti theme ships near-duplicate ids for the same
  glyph in different hues (`_json`/`_json_1`, `_db`/`_db_1`, `_html`/`_html_1..3`); every
  same-glyph group collapses onto its busiest id and the extension / file-name tables are
  remapped, and a survivor carrying a `_1` suffix is renamed back to its plain base name.
  (2) **Windows 11 mark** — `paths.win11` replaces the Windows 10 tilted panes for
  `_windows` (`.bat`, `.cmd`). (3) **database formats unified** — `db`, `dbf`, `sqlite`,
  `sqlite3`, `sql`, `soql`, `dsql` all resolve to the one `_db` icon. (4) **no dead
  entries** — icon ids no table references (except `_default`) and glyph paths no icon uses
  are deleted, so the file holds 148 icons over 150 glyph paths, not the theme's raw 191.
