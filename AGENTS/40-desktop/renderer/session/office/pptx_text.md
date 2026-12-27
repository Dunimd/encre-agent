# `desktop/renderer/src/session/office/pptx_text.ts`

| Field | Value |
|---|---|
| Size | 429 lines |
| Source | [pptx_text.ts](../../../../../desktop/renderer/src/session/office/pptx_text.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `SlideParagraph` | interface | `{ text: string; editable: boolean; format?: ParagraphFormat }` | PUBLIC |
| `SlideTextEdit` | interface | `{ slide: number; paragraph: number; text: string }` | PUBLIC |
| `ParagraphFormat` | interface | `{ typeface?, sz?, bold?, italic?, underline?, strike?, color?, highlight?, align?, list?, lineSpacing?, clear? }` | PUBLIC |
| `SlideFormatEdit` | interface | `{ slide: number; paragraph: number; format: ParagraphFormat }` | PUBLIC |
| `listSlidePaths` | function | `export async function listSlidePaths(bytes: Uint8Array): Promise<string[]>` | PUBLIC |
| `slideParagraphs` | function | `export function slideParagraphs(slideXml: string): SlideParagraph[]` | PUBLIC |
| `readSlideParagraphs` | function | `export async function readSlideParagraphs(bytes: Uint8Array): Promise<SlideParagraph[][]>` | PUBLIC |
| `readParagraphFormat` | function | `export function readParagraphFormat(p: Element): ParagraphFormat` | PUBLIC |
| `applyPptxTextEdits` | function | `export async function applyPptxTextEdits(bytes: Uint8Array, edits: SlideTextEdit[]): Promise<Uint8Array>` | PUBLIC |
| `applyPptxFormatEdits` | function | `export async function applyPptxFormatEdits(bytes: Uint8Array, edits: SlideFormatEdit[]): Promise<Uint8Array>` | PUBLIC |

## Notes

- `listSlidePaths` resolves slides in presentation order from `ppt/presentation.xml` and its
  relationships (`r:id` → `ppt/slides/slideN.xml`).
- `slideParagraphs` extracts each `<a:p>` paragraph's joined `<a:t>` text. A paragraph is
  editable only when it contains plain runs — no soft break (`<a:br/>`) and no field
  (`<a:fld>`) — so a rewrite can never drop slide numbers or dates.
- `applyPptxTextEdits` opens the original package with JSZip and rewrites only the `<a:t>` runs
  of the edited paragraphs (first run receives the text, remaining runs are emptied), copying
  every other part untouched. Pure logic, Node-testable
  (`D:\encre\tmp\js\pptx_text_run.mjs`).
- `readParagraphFormat` extracts direct paragraph formatting from the first run `a:rPr`
  (`b`, `i`, `u`, `strike`, `sz`, `latin`/`ea` typeface, `solidFill`, `highlight`) and `a:pPr`
  (`algn`, `buChar`/`buAutoNum`, `lnSpc`), used to seed the Home ribbon's toggle states.
- `applyPptxFormatEdits` applies `ParagraphFormat` patches to paragraphs of the original
  package: `align` (`l`/`ctr`/`r`/`just`), `list` (`bullet`/`number`/null → `a:buChar` /
  `a:buAutoNum` / `a:buNone`), `lineSpacing` (percent → `a:lnSpc/a:spcPct`), run attributes
  (`sz`, `b`, `i`, `u="sng"`, `strike="sngStrike"`), `a:solidFill`/`a:highlight` colours and
  `a:latin`/`a:ea` typefaces. `clear: true` resets the paragraph/run direct formatting first and
  still applies any other fields in the same patch. Verified by `tmp/js/pptx_format_run.mjs`.## Full Ribbon extensions

- `ParagraphFormat` adds `baseline` (superscript / subscript) and `indent` (EMU `marL`).
- `applyParagraphHyperlinks(bytes, edits)` — writes `a:hlinkClick` + relationship, clears
  the hyperlink when the URL is empty.
