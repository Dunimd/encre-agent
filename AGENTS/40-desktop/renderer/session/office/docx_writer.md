# `desktop/renderer/src/session/office/docx_writer.ts`

| Field | Value |
|---|---|
| Size | 346 lines |
| Source | [docx_writer.ts](../../../../../desktop/renderer/src/session/office/docx_writer.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DocAlign` | type | `"left" \| "center" \| "right" \| "both"` | PUBLIC |
| `DocRun` | interface | inline run (`text`, `bold`, `italic`, `underline`, `strike`, `sub`, `sup`, `color`, `highlight`, `sizePx`, `font`, `href`) | PUBLIC |
| `DocStyle` | type | `"Normal" \| "Title" \| "Heading1" \| "Heading2" \| "Heading3" \| "ListBullet" \| "ListNumber"` | PUBLIC |
| `DocParagraph` | interface | paragraph (`style`, `align`, `runs`, list level) | PUBLIC |
| `DocTableCell` | interface | `{ blocks: DocBlock[] }` (cell content) | PUBLIC |
| `DocTable` | interface | `{ rows: DocTableCell[][] }` | PUBLIC |
| `DocBlock` | type | `DocParagraph \| DocTable` | PUBLIC |
| `DocMargins` | interface | page margins in px (twips conversion on write) | PUBLIC |
| `DocModel` | interface | `{ blocks: DocBlock[] }` | PUBLIC |
| `DocMeta` | interface | optional core properties (title / creator) | PUBLIC |
| `buildDocx` | function | `export async function buildDocx(model: DocModel, meta: DocMeta = {}): Promise<Uint8Array>` | PUBLIC |

## Notes

- Pure JSZip + string builder (no DOM dependency beyond the neutral `DocModel`), so it also
  runs in plain Node for tests (`D:\encre\tmp\js\docx_writer_run.mjs`).
- Emits `[Content_Types].xml`, `_rels/.rels`, `word/document.xml`, `word/styles.xml`,
  `word/numbering.xml`, `word/_rels/document.xml.rels` and core properties. Styles include
  Normal, Title, Heading 1–3 (with outline levels so Word's navigation pane and mammoth see
  the outline), List Bullet, List Number, Table Grid and Hyperlink.
- Page setup: A4 with configurable margins (`DocMargins`); px sizes are converted to half
  points; colours are hex RGB without `#`. Hyperlinks write external relationships.