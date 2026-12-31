# `desktop/renderer/src/session/office/pptx_slides.ts`

| Field | Value |
|---|---|
| Size | 1055 lines |
| Source | [pptx_slides.ts](../../../../../desktop/renderer/src/session/office/pptx_slides.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `addBlankSlide` | function | `export async function addBlankSlide(bytes: Uint8Array, afterIndex: number): Promise<Uint8Array>` | PUBLIC |
| `deleteSlide` | function | `export async function deleteSlide(bytes: Uint8Array, index: number): Promise<Uint8Array>` | PUBLIC |
| `duplicateSlide` | function | `export async function duplicateSlide(bytes: Uint8Array, index: number): Promise<Uint8Array>` | PUBLIC |
| `moveSlide` | function | `export async function moveSlide(bytes: Uint8Array, from: number, to: number): Promise<Uint8Array>` | PUBLIC |
| `addTextBox` | function | `export async function addTextBox(bytes: Uint8Array, slideIndex: number, text: string): Promise<Uint8Array>` | PUBLIC |
| `addShape` | function | `export async function addShape(bytes: Uint8Array, slideIndex: number, prst: string, color?: string): Promise<Uint8Array>` | PUBLIC |
| `readSectionList` | function | `export function readSectionList(presDoc: Document): DeckSection[]` | PUBLIC |
| `writeSectionList` | function | `export function writeSectionList(presDoc: Document, sections: DeckSection[]): void` | PUBLIC |

Types: `DeckSection` (`name`, zero-based `start`).

## Notes

- Structural PresentationML edits with JSZip: opens the original package and touches only
  `ppt/presentation.xml` (+ its rels), `[Content_Types].xml`, and the affected slide part.
  Theme, masters, layouts, media are copied through untouched.
- Internal helpers `nextIds` (next free slide part number, presentation `rId`, `p:sldId` id)
  and `registerSlidePart` (presentation relationship + content-type override + `p:sldId`
  inserted after the anchor) are shared by `addBlankSlide` and `duplicateSlide`.
- `addBlankSlide` writes a minimal empty `ppt/slides/slideN.xml` (`p:spTree` with no shapes),
  a `.rels` pointing at the same `slideLayout` the anchor slide uses, registers the part and
  inserts the `p:sldId` right after `afterIndex` (or at the end when out of range).
- `deleteSlide` removes the `p:sldId` entry, its relationship, the slide part, its rels part
  and the content-type override; the last slide cannot be deleted.
- `duplicateSlide` copies the slide XML into the next free `ppt/slides/slideN.xml`, copies its
  rels minus the `notesSlide` link (a notes part belongs to one slide), then registers the
  part right after the source.
- `moveSlide` reorders the `p:sldId` elements only.
- Sections live in standard PowerPoint `p14:sectionLst` (`p:ext uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"`),
  storing slide numeric ids per section. `readSectionList` maps them back to current slide indexes;
  `writeSectionList` rewrites the section list and removes it when empty. `addBlankSlide` /
  `duplicateSlide` / `deleteSlide` / `moveSlide` adjust section boundaries in the same package edit,
  dropping a section when its last slide is removed.
- `addTextBox` appends a `<p:sp>` text box shape (positioned from the deck's `p:sldSz`,
  centred, 24 pt text, one `<a:p>` per input line) before any `extLst` in the slide's
  `p:spTree`; the paragraph is then editable in place like any other slide text.
- `addShape` appends a preset shape `<p:sp>` (`prst` = `rect`, `roundRect`, `ellipse`,
  `triangle`, `rightArrow`, `line`), centred on the slide. Solid shapes get a `p:spPr` with
  `a:prstGeom` + `a:solidFill` (`color`, default `4472C4`); `line` uses a 2 pt `a:ln` stroke
  instead of a fill. Shapes share `nextShapeId` / `insertSpFragment` with `addTextBox`, so ids
  stay unique per slide.
- Verified against `tmp/data/docedit-test/sample.pptx` (`tmp/js/pptx_slides_run.mjs` and
  `tmp/js/pptx_format_run.mjs`) for addBlankSlide → addTextBox → addShape → duplicate → delete,
  plus XML well-formedness of every part.## Full Ribbon helpers

- Re-exports XML helpers (`parseXml`, `serializeXml`, `normalizePart`, `openDeck`,
  `commitDeck`, `insertSpFragment`, …) so `pptx_deck.ts` and `pptx.ts` share one OOXML path.
- `listSlideLayouts` / `setSlideLayout` — enumerate slide layouts and apply one to a slide.
- `addTable(bytes, slide, rows, cols, data?)` — real `p:graphicFrame` table.
- `addPicture(bytes, slide, dataUrl, opts)` — real `p:pic` with embedded media + rel.
- `resetSlide(bytes, slide)` — blank layout reset.
- `reorderShapeAtIndex(bytes, slide, shapeIndex, op)` — z-order move (`front` / `back` /
  `forward` / `backward`) of the top-level shape at `shapeIndex` (spTree order).
- `reorderShapeAtParagraph(bytes, slide, paragraph, op)` — resolves the owning shape via
  `readSlideShapes` and delegates to `reorderShapeAtIndex`.
- `readSlideShapes(bytes, slide)` — top-level shape list (`SlideShapeInfo`: `index`, `kind`,
  `name`, EMU geometry `x/y/cx/cy`, `paraStart`/`paraCount` over `<a:p>` in document order).
- `readAllSlideShapes(bytes, count?)` — same data for every slide with one `openDeck` /
  `readSlides` pass (the old per-slide loop re-inflated the package once per slide).
- `setShapeGeometry(bytes, slide, shapeIndex, { x?, y?, cx?, cy? })` — writes `a:off` /
  `a:ext` of the shape's xfrm (creating the xfrm when a placeholder inherits layout geometry).
