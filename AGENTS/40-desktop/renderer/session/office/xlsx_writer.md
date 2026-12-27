# `desktop/renderer/src/session/office/xlsx_writer.ts`

| Field | Value |
|---|---|
| Size | 400 lines |
| Source | [xlsx_writer.ts](../../../../../desktop/renderer/src/session/office/xlsx_writer.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `CellWrite` | interface | `{ addr: string; t: "n" \| "inlineStr" \| "str" \| "b" \| "e" \| "empty"; v?: string; f?: string }` | PUBLIC |
| `SheetCellEdits` | interface | `{ name: string; cells: CellWrite[] }` | PUBLIC |
| `SheetManageOps` | interface | sheet management ops: `renames`, `remove`, `add` (normalised by the caller) | PUBLIC |
| `applyWorkbookEdits` | function | `export async function applyWorkbookEdits(bytes: Uint8Array, opts): Promise<Uint8Array>` | PUBLIC |

## Notes

- **In-place package surgery** with JSZip: opens the original `.xlsx` and edits only the parts
  that changed — individual `<c>` cells of touched worksheets (value, formula, cached result,
  cell type), `<dimension>`, row insertion when cells exceed the current `<sheetData>`, and for
  sheet management `xl/workbook.xml`, its relationships and `[Content_Types].xml`
  (add / rename / remove sheet entries and the matching worksheet parts).
- Everything else in the archive (styles, theme, charts, images, merged cells, shared strings,
  drawings) is copied through untouched, so a save from the Excel app never strips formatting
  the SheetJS community build cannot serialise.
- XML is parsed/serialised with `DOMParser` / `XMLSerializer`
  (`parseFromString(text, mime as DOMParserSupportedType)`); pure logic, Node-testable
  (`D:\encre\tmp\js\xlsx_writer_run.mjs`, `xlsx_writer_run2.mjs`).
- Formula cells write both `<f>` (without leading `=`) and the cached `<v>` result; cleared
  cells remove the `<c>` node entirely (`t: "empty"`).