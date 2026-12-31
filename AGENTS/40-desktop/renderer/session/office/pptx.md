# `desktop/renderer/src/session/office/pptx.ts`

| Field | Value |
|---|---|
| Size | 4150 lines |
| Source | [pptx.ts](../../../../../desktop/renderer/src/session/office/pptx.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `mountPptx` | function | `export async function mountPptx(env: OfficeAppEnv): Promise<OfficeAppHandle>` | PUBLIC |

## Notes

- **Reading**: `@jvmr/pptx-to-html` renders the deck into per-slide HTML; the app builds the
  thumbnail rail (`.si-office-ppt-rail`), the stage, the slide-sorter grid and presenter
  (full-screen) mode. Keyboard paging (arrows / PageUp / PageDown / Space), click left/right
  to page, wheel paging in the stage; the status pager (`env.pager` + `.si-office-ppt-counter`)
  and zoom group stay in sync.
- **Text editing**: `readSlideParagraphs(bytes)` (`pptx_text.ts`) maps every editable
  paragraph to a leaf text block on the rendered slide; click / focus a mapped block and it
  becomes `contenteditable` (`.si-ppt-text`, dashed hover box, solid focus box). Enter commits,
  Esc reverts, blur commits. Commits push a `TextCommit` onto an undo / redo stack
  (`env.setHistory`), update the slide DOM, the thumbnail and the sorter copy, and mark dirty.
- **Saving** (`save` on the Save button / Ctrl+S — the only write path): pending text edits
  are applied to the working package with `applyPptxTextEdits(originalBytes, edits)`, which
  rewrites only the edited `<a:p>` paragraph text runs inside the original package preserving
  theme, masters, layouts, notes and media; the complete working package (structural edits +
  text edits) is then written once through `shellBridge().writeFileBase64` silently (no
  loading screen, no remount), `env.bytes`/`buffer` updated, dirty cleared and quick actions
  refreshed. Structural operations never write on their own.
- **Presentation mode**: clones the live slide HTML into an overlay so it reflects edits;
  next/prev via arrow keys, wheel, click zones; Esc or the exit button leaves.
- **Find**: `createTextFinder` over the slides; matching slides are located across the whole
  deck, the active match's slide is selected and highlighted with the CSS Highlight API.
- **In-place deck rebuild** (`buildDeck` + `rebuildFromBytes`): resets every deck-scoped
  array/map (thumbs, stage slides, grid, bindings, pending edits, undo/redo, find hits) and
  paints fresh thumbnails/stage/grid from new bytes inside the same Office window. No
  `EALoader` loading state and no shell remount ever happens after the initial open.
- **Drag-to-reorder**: every thumbnail and sorter-grid item is `draggable`; `attachSlideDrag`
  reads the index from `data-idx` at event time, renders a drop line (`.drop-before` /
  `.drop-after`) and `reorderSlide` applies the drop **synchronously**: the existing
  thumbnail/stage/grid DOM nodes and the parallel arrays (cached slide HTML, paragraph lists,
  live/saved texts) are spliced into their new slots instantly, index-keyed state
  (`bindings`, `boundSlides`, `pendingEdits`, undo/redo slide numbers) is remapped, the
  dropped slide becomes active and the deck is marked dirty. The working package bytes are
  reordered in the background through a serialized queue (`byteQueue`) with no re-render and
  no disk write; structural ops and Save await that queue before reading `env.bytes`.
  Move up/down (`moveCurrent`) uses the same instant path.
- **Status bar Slide Show button**: `env.status.addAction("monitor-play", …, togglePresent)`
  adds the Office/WPS-style slideshow toggle right beside the zoom group; its active state
  follows the presenter overlay.
- **Structural slide operations** (`pptx_slides.ts`): New slide inserts a **blank** slide
  (`addBlankSlide`) right after the current one; Duplicate, Delete (with `Dialog.confirmIn`),
  Move up/down, and Text Box (`addTextBox`) insert a real text-box shape with a localized
  placeholder (`sessionInner.office.textBoxPlaceholder`), then focus it for typing. Staged
  text edits are folded into the working package first; `runStructural` applies the change to
  `env.bytes`, swaps `buffer`, rebuilds in place (keeping dirty raised), selects the affected
  slide and writes nothing — the Save action persists all changes together. Editing is
  enabled only when `env.ext === "pptx"`, `env.filePath` exists and the bridge exposes
  `writeFileBase64`.
- **Container selection** (stage): every slide-level shape is a top-level `.si-ppt-shape`
  child of `.slide` mapped by `ensureShapeMap` to its `SlideShapeInfo` (paragraph range first,
  then geometry, then DOM order). Single click selects the whole shape container — overlay
  `selBox` + 8 handles in `.si-office-ppt-shape-layer` (positioned in viewer coordinates,
  refreshed by `fitStage`/`updateSelectionOverlay`), no per-line outline on `.si-ppt-text`.
  `selectedShape` / `editingText` drive commands: `formattingTargets()` returns all paragraphs
  of the selected container (or the caret paragraph while typing), `applyFormat` styles and
  stages every target, drag moves / handles resize the container in place and commits
  `setShapeGeometry` through `byteQueue` (marks dirty only), Arrange works on the selected
  shape index (`reorderShapeAtIndex`). A single press on a text container selects/drags it;
  only a double-click enters text editing (caret placed at the press point via
  `caretRangeFromPoint`), and once typing, native caret / text-selection behavior resumes.
  The double-click is detected manually from consecutive presses (`lastShapePress`) because
  `pointerdown`'s `preventDefault` suppresses native `dblclick`.
  Arrow keys nudge (Shift 10 px), Enter/F2 edits, Esc clears selection.
- **Ribbon**: `home` is an icon-first Office-style ribbon: Clipboard (Paste, Cut, Copy),
  Slides (New Slide / Duplicate / Delete / Move up/down), Font (family + size selects,
  grow/shrink, Bold / Italic / Underline / Strikethrough toggles, font colour + highlight
  swatches via the shared colour picker (`openColorPickerPopover`), Clear formatting), Paragraph (align left/center/right/justify, bullets, numbering,
  line-spacing menu), Drawing (Text Box + rect / roundRect / ellipse / triangle / right arrow /
  line shapes) and Editing (Find, Replace). Only Paste and New Slide carry a text label; every
  other command is a compact icon button with a localized tooltip. Font / paragraph commands
  act on `formattingTargets()` — the whole selected shape container, or the caret paragraph
  while typing in a bound text block (`activeText`, tracked on focus) — update the DOM style /
  bullet class immediately (`liveFormats`), stage a `ParagraphFormat` patch in
  `pendingFormats` (folded into the package with `applyPptxFormatEdits` after the text edits
  on Save or any structural op), and keep toggle active states in sync via `ribbon.refresh()`.
  Availability is reflected by disabling controls: `hasTextTarget()` gates font/paragraph/color
  commands on a selected shape or active text, `hasActiveText()` gates clipboard/hyperlink/
  translate, `hasShapeOrText()` gates Arrange, slide-level commands disable at bounds/last slide,
  and comment controls disable when no comments exist; the old "select text first"/"no comments"
  info toasts were removed. `openBackgroundPicker` also uses the shared colour picker (debounced
  `setSlideBackground` write).
  Find / Replace operates on the live paragraph texts; Replace prompts for the search and
  replacement strings with `Dialog.promptIn` and rewrites every matching bound paragraph as an
  undoable text commit. `slideshow` (From Beginning, From Current Slide), `view` (Grid,
  Thumbnails pane toggle → `.si-office-ppt-viewer.no-rail`, zoom out/in/fit).
  `@jvmr/pptx-to-html` is a static import bundled into the main renderer bundle (no async
  chunk, so it can never fail to fetch).## Full Ribbon (WPS / Microsoft Office 2026 parity)

- Nine tabs: Home, Insert, Design, Transitions, Animations, Slide Show, Review, View, Tools.
  Every button calls a real command backed by OOXML edits in `pptx_slides.ts`,
  `pptx_text.ts` or `pptx_deck.ts`; no AI placeholder entries.
- Insert: tables (`addTable`), pictures (`addPicture`), screenshots, 24 preset shapes,
  Lucide icon rendering, charts (bar/line/pie drawn to canvas → picture), flowcharts,
  mind maps, SmartArt groups, WordArt, symbols, equations, hyperlinks, header/footer,
  comments, theme templates.
- Design: theme gallery (`THEME_PRESETS`), colour scheme, theme font unification,
  per-slide / all-slide beautify, background, master layout applied to every slide,
  layout picker and slide size presets / custom size.
- Transitions & Animations: 12 transition effects + speed / sound / click / auto-advance /
  apply-all, 10 animation effects with start / duration / delay, animation pane,
  animation painter and previews.
- Slide Show: from start, from current, presenter view (next-slide preview, notes, timer),
  custom range, show settings (loop / hidden / timings), hide slide, speaker notes pane,
  rehearsal timings written back as auto-advance, countdown overlay.
- Review: proofing popover, document compare overlay, add / delete / jump comments,
  ink drawing layer, translation, traditional ↔ simplified conversion, deck lock
  (SHA-256 password stored in deck meta), mark as final.
- View / Tools: normal, slide sorter, notes page, reading view, gridlines / guides / ruler
  overlays, task pane, zoom prompt, fit window, macro & batch menu (unify font, page
  numbers, clear transitions, clear animations).
- Presenter playback follows `showOrder()` (custom range + hidden filtering), applies
  transition classes and per-slide animation classes, plays synthesized sounds and stops
  all timers on exit.
- Sections: the Slides group's 节 menu opens a six-item popover (add / rename / delete /
  delete all / collapse all / expand all). Add, rename, delete and delete-all persist real
  PowerPoint `p14:sectionLst` through `setDeckSections` and rebuild the deck in place;
  collapse / expand only toggles the rail grouping UI. `buildDeck` renders each section as a
  collapsible header (`.si-office-ppt-section-head`) above its thumbnails.
- New slide is inserted incrementally (`addSlide` → `insertSlideViewAt`): only the blank
  slide DOM is built, existing thumbnails/stage slides/grid items stay untouched and
  index-keyed state is remapped, so creation does not re-run `pptxToHtml`, paragraph parsing
  or shape parsing for the whole deck. `rebuildFromBytes` now uses `readAllSlideShapes`
  (single package open) for structural rebuilds.
- Text-edit cursor and focus: the focused text leaf may itself be the top-level
  `.si-ppt-shape`, so `.is-text-editing` is toggled on the shape and a matching `:focus` /
  `:has(.si-ppt-text:focus)` rule shows the I-beam instead of the move cursor. The ribbon
  suppresses mousedown focus theft; blur only ends editing when focus leaves Office UI
  (ribbon/popover/dialog), otherwise the caret target is preserved.
- Format painter is a one-shot toggle: clicking it while armed cancels; activating shows the
  active state only (no toast), and it applies/clears on paragraph focus, text selection
  (`selectionchange`), stage pointer-up or shape selection (`selectShape` only consumes it
  for shapes that contain text).
- New UI classes live in `styles/180-editor-review.css` (galleries, theme cards, notes
  pane, aids, ink canvas, compare overlay, presenter side panel, section rail headers,
  motion keyframes).
