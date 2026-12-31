# `desktop/renderer/src/session/review_view.ts`

| Field | Value |
|---|---|
| Size | 587 lines |
| Source | [review_view.ts](../../../../desktop/renderer/src/session/review_view.ts) |

Review panel body view layer: changed-file directory and Diff cards, rebuilt
from scratch with imperative DOM nodes (`createElement` + `textContent`) so
diff text can never be mis-parsed as markup.

Layout contract (styles live in `styles/180-editor-review.css`, the rebuilt
two-pane `.rv-*` block):

- `.si-review-diff` is the ONE vertical scroll container (`overflow-y: auto`,
  `overflow-x: hidden`, uniform `10px` padding on all four sides). Each card is
  `.rv-card` (`width: 100%`, `overflow: clip` so the shell is never a scroll
  container) with a static `.rv-card-head` bar.
- Standard inline body `.rv-inline` has NO `position: sticky`: a fixed left
  `.rv-gutter` column (`.rv-gnum` cells) sits beside `.rv-code-scroll`
  (`overflow-x: auto`, `overflow-y: hidden`) containing `.rv-code-inner` and
  `.rv-cline.rv-code` rows. Gutter cells and code lines are generated from the
  same `InlineRow[]` array and all have fixed `height: 20px`, so numbers and
  code can never drift vertically while code scrolls horizontally.
- Wrap mode renders `.rv-wrap-body` of `.rv-wrow` flex rows (static `.rv-wln`
  number + `.rv-wcode` wrapped code); no horizontal scrolling occurs there.
- Split view renders `.rv-split` with two `.rv-split-side.diff-split-scroll-side`
  columns (`data-side` / `data-split-group`, horizontal-only overflow) paired
  row-for-row for `setupSplitViewScrollSync`.
- Source-control pane `buildReviewTreeEl(entries, activePath?, options?)` renders
  the VS Code-style change list: entries carrying `section` ("staged" /
  "changes") are grouped into collapsible `.rv-sec` sections (`.rv-sec-head`
  with `data-section-toggle`, chevron, title, count and `.rv-sec-acts` header
  actions with one consistent icon grammar in every section: `staged` =
  `unstage-all` (minus) + `discard-all` (rotate-ccw), `changes` =
  `stage-all` (plus) + `discard-all` (rotate-ccw); rows use the same
  minus/plus + rotate-ccw pair via `.rv-row-act`; each `.rv-tree-file`
  row carries `data-path` + `data-section`, a status letter `.rv-tree-badge`
  (`U`/`S`/`M`/`A`/`D`/`R` with `.rv-badge--*` tones), a dim parent-dir
  .rv-tree-path` and hover actions `.rv-tree-acts` (`.rv-row-act` buttons with
  `data-act` = stage/unstage/discard + `data-path` + `data-section`). Row layout priority: the
  file name keeps its width (`flex: 0 1 auto`), the parent dir takes the
  remaining space (`flex: 1 1 0`) and is hidden in narrow panes by a container
  query on `.si-review-tree-scroll` (`max-width: 200px`), and tree view hides
  it everywhere (`.rv-tree-dir .rv-tree-path`) because the folder chain is
  already visible. The right slot `.rv-tree-tail` holds the badge (or, on
  `.rv-tree-file--acts` hover/focus, swaps the badge `display:none` for
  `.rv-tree-acts` as an ordinary in-flow flex item): the filename ellipsizes
  before the buttons and never overlaps them or needs an opaque cover.
  Tree/folder indentation is 8px per depth (folder base 6px, file base 16px).
  `.rv-sec-head` is a plain in-flow flex row (`position: static`, transparent
  background, no sticky/z-index overlay) inside the same `.si-review-tree-scroll`
  list container as its rows, with `.rv-sec-acts` revealed only on
  hover/focus. Every row sets `data-tooltip` (full path) for the shared custom
  tooltip. `options.viewAsTree`
  switches between the flat list and nested collapsible folders
  (`.rv-tree-dir` > `.rv-tree-folder` + nested `.rv-tree-nodes`, collapsed via
  `.rv-tree-dir--collapsed`); `options.collapsed` collapses whole sections
  (`.rv-sec--collapsed`). Entries without `section` (artifact view) render one
  plain list. Lucide placeholders are hydrated by the host's
  `hydrateLucide(root)`.
- Host state classes on `.si-review-diff`: `rv-wrap`, `rv-collapsed` (CSS folds
  `.rv-card-body`, `.rv-split` and `.rv-rename` when collapsed). `rv-split` is
  never added to the host — it belongs only to the inner `.rv-card > .rv-split`
  two-column wrapper (two `flex: 0 0 50%` `.rv-split-side` columns), keeping
  `.si-review-diff` a block vertical scroller and empty states centered.
  Branch switching lives in the toolbar (`SessionInner.setupReviewPanel`).

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ReviewBadge` | type | `export type ReviewBadge = "U" \| "S" \| "M" \| "A" \| "D" \| "R";` | PUBLIC |
| `ReviewSection` | type | `export type ReviewSection = "staged" \| "changes";` | PUBLIC |
| `ReviewRowAction` | type | `export type ReviewRowAction = "stage" \| "unstage" \| "discard";` | PUBLIC |
| `ReviewTreeEntry` | interface | `export interface ReviewTreeEntry {` | PUBLIC |
| `ReviewTreeOptions` | interface | `export interface ReviewTreeOptions {` | PUBLIC |
| `ReviewDiffOptions` | interface | `export interface ReviewDiffOptions {` | PUBLIC |
| `buildReviewTreeEl` | function | `export function buildReviewTreeEl(entries: ReviewTreeEntry[], activePath?: string, options?: ReviewTreeOptions): HTMLElement` | PUBLIC |
| `mountReviewDiff` | function | `export function mountReviewDiff(host: HTMLElement, diffText: string, opts: ReviewDiffOptions = {}): boolean` | PUBLIC |

## INTERNAL — non-exported symbols

`InlineRow`, `el`, `iconImg`, `lucidePlaceholder`, `BADGE_TONE`, `ROW_ACTION_ICON`,
`ROW_ACTION_LABEL`, `SECTION_ORDER`, `SECTION_TITLE_KEY`, `SECTION_ACTIONS`,
`rowActionBtn`, `fileRow`, `buildFlatList`, `DirNode`, `countTreeFiles`,
`buildTreeView`, `buildSection`, `toneClass`, `fillCode`, `pairWordSegments`, `cardHead`,
`buildInlineRows`, `buildStandardBody`, `buildWrapBody`, `buildSplitRow`,
`buildSplitBody`

Word-diff (`wordDiff`) pairs each contiguous deleted run with the immediately following
added run in `buildInlineRows`, computes token prefix/suffix spans via `pairWordSegments`
into `InlineRow.segs`, and `fillCode` wraps only changed token spans in `<del>`/`<ins>`;
context lines are never wrapped. Split rows pass `wordDiff: false` (split and word diff
are mutually exclusive toggles).
