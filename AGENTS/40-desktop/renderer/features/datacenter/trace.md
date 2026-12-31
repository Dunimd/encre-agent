# `desktop/renderer/src/features/datacenter/trace.ts`

| Field | Value |
|---|---|
| Size | 931 lines |
| Source | [trace.ts](../../../../../desktop/renderer/src/features/datacenter/trace.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TracePageOptions` | interface | `export interface TracePageOptions {` | PUBLIC |
| `TracePage` | class | `export class TracePage {` | PUBLIC |

`TracePageOptions` fields: `provider`, `sid`, `categoryId`, `moduleId`,
`onBack()`, `onRoot()`, optional `hideCrumbs` (omit the data-center breadcrumb
bar when embedded, e.g. in the Firmiana Work Log dialog), optional `embedded`
(adds `dc-trace-page--embedded`: a strip with tighter padding and a detail panel
that overlays the list instead of squeezing it) and optional
`onTitle(name)` (receives the session display name once the overview loads).
`destroy()` sets an internal `destroyed` guard so in-flight `load()` / `refresh()`
responses never repaint a detached page or overwrite a newer view's title. The
overview payload carries only `name` + `events` (+ `error`); detail payloads
carry `turn` + `file` + `entries`, with no legacy per-turn summary list.

## Event strip

`renderStrip()` is a DeepSeek-Harness-style sequence strip over display
blocks (`foldEvents()`): three lanes with a left gutter labelled Input
(system + user messages) / Model (assistant messages) / Tool (tool calls and
any other message role), every block landing in exactly one lane. A run of
identical crash placeholders (`sameCrashPlaceholder`) folds into ONE display
block (`count > 1`, striped `.dc-strip-seg--fold`, tooltip suffix `× N`) —
the same units the stream list renders as `× N`, so 256 repeated crash rows
take one slot instead of flooding the strip and hiding the rest of the
session. Blocks sit in stream order, one fixed-width slot per block —
`left = slot * STRIP_SLOT_PITCH` (27px), `width = STRIP_SLOT_WIDTH` (25px),
`height: 10px`, row gap `6px` — not stretched across wall-clock time. The
track lives in a horizontally scrolling `.dc-strip-viewport`
(`.dc-strip-tracks` width = `count * pitch`); vertical wheel over it scrolls
horizontally via `onStripWheel()`. A 10px bottom padding on the viewport is
the rail for the global floating horizontal scrollbar thumb so it sits below
the Tool lane instead of covering its blocks. No ruler, grid, legend or idle gaps. Block
hues are semantic and shared with the stream's role pills: input blue, model
purple, tool orange, errors red, selected block outlined; tooltip shows
role/tool name plus duration via `tickLabel()`. The strip is still a range
selector — `onStripMouseDown()` maps pixels to block slots via
`pixelToSlot()` against `stripScale = {pitch, count}`, `drawDragOverlay()`
shades `.dc-strip-range` per lane while dragging, and `visibleBlocks()`
returns `blocks.slice(a, b + 1)` for the inclusive block range; a plain click
on empty track clears the range, a block click selects its first event.

## INTERNAL — non-exported functions

`roleLabel`, `sameCrashPlaceholder`, `TraceBlock` (interface), `foldEvents`, `rowClip`, `relOffset`, `exactStamp`, `tickLabel`, `STRIP_SLOT_PITCH` (constant), `STRIP_SLOT_WIDTH` (constant)

## Empty states

No-events, filtered-no-match, load-failure and detail-panel empty states all render the
project-standard `.si-empty-center` with the module's own icon (`emptyIcon()`, sessions →
`message-square`, workspaces → `monitor`); the stream column is flex so the empty state is
centred both axes, and no table/card frame is drawn.

## Pagination

The event stream list renders one page of `PAGE_SIZE` (50) display blocks from
`visibleBlocks()` and appends the shared `ui/pager.ts::pagerHtml` switcher inside
`.dc-trace-listwrap`; `listPage` is clamped to the page count and reset to 1 when
events are reloaded, the strip range changes, or the range is cleared. `onClick`
handles `[data-page]` via `pagerPages`, repaints the list and scrolls the wrapper to
the top.
