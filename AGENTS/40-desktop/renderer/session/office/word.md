# `desktop/renderer/src/session/office/word.ts`

| Field | Value |
|---|---|
| Size | 1183 lines |
| Source | [word.ts](../../../../../desktop/renderer/src/session/office/word.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `extractDocModel` | function | `export function extractDocModel(page: HTMLElement): { blocks: DocBlock[]; margins: DocMargins }` | PUBLIC |
| `mountWord` | function | `export async function mountWord(env: OfficeAppEnv): Promise<OfficeAppHandle>` | PUBLIC |

## Notes

- **Reading**: `.docx` goes through mammoth's semantic HTML into a paginated paper
  (`.si-office-paper`, 794×1123 px, margins via `.margins-normal|narrow|wide`). Legacy `.doc`
  opens read-only (no Save, `.si-office-readonly-note`).
- **WYSIWYG editing**: the rendered page itself is `contenteditable`; every ribbon command
  acts on the live DOM (`document.execCommand` with string args plus direct DOM insertion for
  tables/links/hr/styles):
  - Home — clipboard group (Paste via `execCommand("paste")` with `navigator.clipboard.readText`
    fallback, Cut, Copy), font family / size, grow / shrink font one step along the size list,
    bold, italic, underline, strike, subscript, superscript, font
    colour, highlight, clear formatting, bullets, numbering, indent / outdent, alignment,
    line spacing, styles (Normal / Heading 1–3), Find.
  - Insert — table (size picker popover), hyperlink (link popover), horizontal line.
  - Layout — page margins Normal / Narrow / Wide.
  - View — outline toggle (`ribbon.refresh()` on outline state), reading/editing toggle,
    zoom group + fit width.
- **Outline**: headings (h1–h3) listed in `.si-office-side`; the outline toggle expands the
  rail; clicking a heading scrolls to it.
- **Find**: `createTextFinder(content)` highlights with the CSS Highlight API; the find bar
  shows `position()` (`n / total`) on every step.
- **History**: undo / redo stack (snapshots of the page HTML + selection) drives both the
  title-bar buttons via `env.setHistory` and the ribbon Undo/Redo; `setEditable(false)`
  hides Save for read-only openings.
- **Saving** (`() => { void save(); }` bound to `env.quick` via `env.quick.bind`): `extractDocModel(page)` turns
  the live DOM into the neutral `DocModel` + `DocMargins`, `buildDocx(model, meta)` emits the
  `.docx` bytes, and `shellBridge().writeFileBase64(filePath, bytesToBase64(bytes))` overwrites
  the opened file; then `env.bytes`/`buffer` are replaced, dirty cleared, success/failure
  toasted.
- Title bar `reveal` calls `shellBridge().revealPath(filePath)`.