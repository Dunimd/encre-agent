# `desktop/renderer/src/session/office_viewer.ts`

| Field | Value |
|---|---|
| Size | 320 lines |
| Source | [office_viewer.ts](../../../../desktop/renderer/src/session/office_viewer.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `OfficeViewerOptions` | interface | `export interface OfficeViewerOptions {` | PUBLIC |
| `OfficeViewerHandle` | interface | `export interface OfficeViewerHandle {` | PUBLIC |
| `mountOfficeViewer` | function | `export async function mountOfficeViewer(host: HTMLElement, opts: OfficeViewerOptions): Promise<OfficeViewerHandle> {` | PUBLIC |

`OfficeViewerOptions`: `ext` (lowercased `doc|docx|xls|xlsx|ppt|pptx`), `buffer`, `fileName`,
optional `filePath` (absent ⇒ the editors stay read-only: there is nothing truthful to save to
or reveal), and `onDirtyChange?: (dirty: boolean) => void` (fires only when the unsaved state
flips, so the session tab shows its dot and `closeTab` guards closing exactly like an unsaved
code tab). The viewer is mounted once; editors apply all edits (including structural package
ops) in place and save silently, so there is no reload callback.

`OfficeViewerHandle`: `root`, `destroy()`.

## INTERNAL — non-exported functions

`appForExt` (`doc/docx → word`, `xls/xlsx → excel`, else `ppt`)

## INTERNAL — types

`FeedEntry`.

## Notes

- **Shell layout** (`root` = `.si-office-app[data-app=word|excel|ppt]`, a flex column inside
  the host container that `session_inner.ts:setupOfficePanel` creates): ribbon (tab row with
  the quick actions at its right end, inserted by the app through
  `env.installRibbon(pages)`) → `.si-office-body` (`.si-office-side` collapsible rail +
  `.si-office-content` editor area) → find bar → status bar. There is **no document title
  bar**: the session tab strip already shows the file name, matching Office 2026 where the
  command band starts directly at the tabs. All chrome comes from `office/chrome.ts`.
- **Quick actions** (`buildQuickActions({ hasReveal: !!filePath })` in `office/chrome.ts`):
  undo / redo / save / reveal-in-folder, docked at the right end of the ribbon tab row before
  the collapse chevron. Save shows an accent dot while the document is dirty; undo/redo
  availability comes from each app's `env.setHistory` predicates. `env.quick` exposes
  `setDirty`, `setEditable`, `bind`, `setHistory`, `refresh`.
- **Status bar** (`buildStatusBar(pager)`): the Slides prev/next pager
  (`.si-office-ppt-nav` + `.si-office-ppt-counter`, hidden for Word/Excel) sits first, then the
  stats / selection readouts, then `.si-office-statusright` holding `.si-office-statusactions`
  (editors append actions through `status.addAction(icon, title, onClick)` — Slides puts the
  Slide Show toggle there) and the zoom group. Zoom maths (`clampZoom`, `fitPctFor`) and
  the bound callbacks live in `office/chrome.ts`; each editor applies the scale it needs.
- **Find bar** (`buildFindBar(onQuery, onStep, onClear)`): the app binds a `FindImpl` (Word /
  Slides use `createTextFinder` with Highlight API ranges; Excel scans cells). The wrapper writes
  the `n / total` readout through `findbar.setCount(current, total)`; empty query or no hits
  resets it to `0 / 0`.
- **`OfficeAppEnv`** (built once per mount, see `office/chrome.ts`): `app`, `root`, `content`,
  `side`, `quick`, `status`, `findbar`, `pager`, `ext`, `fileName`, `filePath`, `bytes`,
  `buffer`, `setDirty`, `toast`, `installRibbon`, `bindFind`, `setHistory`. `setDirty` toggles
  the quick save dot and only then forwards a change to `opts.onDirtyChange`.
- **Editors**: `word.ts` (`mountWord`, mammoth read + `docx_writer.ts` OOXML write),
  `excel.ts` (`mountExcel`, SheetJS read + `formula.ts` + in-package `xlsx_writer.ts` write),
  `pptx.ts` (`mountPptx`, `@jvmr/pptx-to-html` read + in-package `pptx_text.ts` /
  `pptx_slides.ts` writes; structural slide ops rebuild the deck in place and save silently).
  Mount failure destroys the shell (removing the root and listeners) and rethrows.
- **Activity rail** (`feed` map + `renderFeed` + `ensureFeedRail`): mirrors the agent's
  `document` / `spreadsheet` / `presentation` tool calls from `office-tool-event` (`stream.ts`),
  filtered to the opened file for events that carry a `file_path`. Labels use
  `sessionInner.office.{activity, activityEmpty, feedQueued, feedRunning, feedDone,
  feedFailed}`. The first entry adds `feed-open outline-open` to the root and `has-feed` to the
  side.
- **CSS**: all `.si-office-*` rules live in `desktop/renderer/styles/180-editor-review.css`
  (quick actions, ribbon tab row with compact left-aligned tabs and app-colour active
  underline, ribbon rows/columns/popovers/table picker, paper/Excel grid/Slide stage, find-bar
  `::highlight(si-office-find-all|current)`, read-only note, hidden attribute override).
- **i18n**: every label is a key under `sessionInner.office.*` in all 11 locales.