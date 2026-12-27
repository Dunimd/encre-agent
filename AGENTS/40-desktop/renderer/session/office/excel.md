# `desktop/renderer/src/session/office/excel.ts`

| Field | Value |
|---|---|
| Size | 1464 lines |
| Source | [excel.ts](../../../../../desktop/renderer/src/session/office/excel.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `mountExcel` | function | `export async function mountExcel(env: OfficeAppEnv): Promise<OfficeAppHandle>` | PUBLIC |

## Notes

- **Model**: SheetJS parses the workbook (`.xlsx`; legacy `.xls` opens read-only with a
  `.si-office-readonly-note`). Each sheet keeps a `Map<addr, raw>` of user-entered raw values
  (numbers, strings, formulas as typed); `recalcSheet` (`formula.ts`) evaluates every formula
  cell per recalc pass.
- **Grid**: real `<table>` surface with column/row headers, selection (click, drag,
  Shift-click extend, header click for column/row, Ctrl+A for the used range), active cell
  outline, `.sel` range shading, name box showing the range address, status-bar selection
  statistics (`Sum` · `Average` · `Count` via `status.setSelection`).
- **Editing**: in-cell editor on double-click, F2 or typing directly; Enter / Tab commit and
  move, Esc cancels, Delete clears the selection; the formula bar is bound to the active
  cell; typing `=` starts a formula and invalid results show as `.err` (`#DIV/0!` etc.).
- **Commands**: AutoSum (Σ) over contiguous numbers above / left like Excel; undo / redo
  stacks; find across cells (`FindImpl` over cell text, marks hits and steps through them);
  sheet tabs with New / Rename / Delete (validated via `Dialog.promptIn`/`confirmIn`, empty
  trailing sheet handling), CSV export (download), number formatting via `formatNumber`,
  zoom group + fit-width (`clampZoom`, `fitPctFor`, `status.setLabel`).
- **Save** (title-bar Save, disabled when read-only): collects dirty cells as `CellWrite`
  entries plus sheet management ops (`renames` / `remove` / `add`, normalised once) into
  `applyWorkbookEdits(originalBytes, { sheets, manage })` (`xlsx_writer.ts`), then writes
  the bytes over `env.filePath` through `shellBridge().writeFileBase64` (base64 via
  `bytesToBase64`), updates `env.bytes`/`env.buffer`, clears dirty, toasts success/failure.
- **Batch commands**: sort the selection ascending / descending by the active column (numbers
  numerically, text with numeric collation, blanks last); insert / delete the row band or
  column band of the selection top-left (values shift through the same cell path, each
  changed cell is recorded in the undo stack and written to the file); freeze top row (view
  only, `.si-office-page.freeze-top`). Formulas move as written (references are not rewritten).
- **Ribbon**: `home` (undo/redo, AutoSum, Clear Contents, Find; sheet add / rename / delete;
  sort ascending / descending, insert row above, delete row, insert column left, delete
  column; export CSV) and `view` (freeze top row; zoom out / in / fit width). `env.setHistory`
  keeps the quick undo/redo state in sync; `env.bindFind` wires the find bar. Editing is
  enabled only when `env.ext === "xlsx"`, `env.filePath` exists and the bridge exposes
  `writeFileBase64`.
- No CSV read/edit path: the viewer only mounts the Excel app for `xls|xlsx`
  (`appForExt`), and `_officeExts` in `session_inner.ts` excludes `.csv`.