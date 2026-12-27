# `desktop/renderer/src/session/review_view.ts`

| Field | Value |
|---|---|
| Size | 309 lines |
| Source | [review_view.ts](../../../../desktop/renderer/src/session/review_view.ts) |

Review panel body ("底板"): the file tree, the diff board and their row model.
Built with imperative DOM nodes (`createElement` + `textContent`) instead of
HTML strings so a diff line can never be mis-parsed as markup.

Layout contract (styles live in `styles/180-editor-review.css`, the
`.si-review-body` / `.rv-*` section):

- `.si-review-diff` is the ONE scroll container of the diff board (both axes).
  It is also a container-query container (`container-type: inline-size`) so
  the sticky file bar sizes itself to one viewport (`width: 100cqw`).
- Each file renders as `.rv-file` (`max-content` + `min-width: 100%`); every
  `.rv-row` (`min-width: 100%`) paints its add/del tint up to the widest line.
  `.rv-file-head` and `.rv-ln` are `position: sticky; left: 0` against the
  pane, so the file bar and line-number gutter stay put while scrolling.
- Split view renders two `.rv-split-side.diff-split-scroll-side` columns
  (`data-side` / `data-split-group`) so `setupSplitViewScrollSync` keeps them
  aligned. Horizontal/vertical wheel over the board is routed by
  `SessionInner.setupReviewPanel` (`routeWheel`), which also moves both split
  sides.
- State classes on the pane: `rv-wrap` (auto-wrap), `rv-split` (two columns),
  `rv-collapsed` (bodies folded).

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `ReviewBadge` | type | `export type ReviewBadge = "U" \| "S" \| "M";` | PUBLIC |
| `ReviewTreeEntry` | interface | `export interface ReviewTreeEntry {` | PUBLIC |
| `ReviewDiffOptions` | interface | `export interface ReviewDiffOptions {` | PUBLIC |
| `buildReviewTreeEl` | function | `export function buildReviewTreeEl(entries: ReviewTreeEntry[], activePath?: string): HTMLElement {` | PUBLIC |
| `mountReviewDiff` | function | `export function mountReviewDiff(host: HTMLElement, diffText: string, opts: ReviewDiffOptions = {}): boolean {` | PUBLIC |

## INTERNAL — non-exported symbols

`BADGE_TONE`, `make`, `iconImg`, `rowEl`, `noticeRowEl`, `fileHeadEl`,
`buildInlineBody`, `buildSplitColumns`