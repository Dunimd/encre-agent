# `desktop/renderer/src/ui/drag.ts`

| Field | Value |
|---|---|
| Size | 1023 lines |
| Source | [drag.ts](../../../../desktop/renderer/src/ui/drag.ts) |
| Styles | [255-drag-system.css](../../../../desktop/renderer/styles/255-drag-system.css) |

## Overview

One shared drag-and-drop system for the whole renderer. Every draggable
surface (tabs, dock rows, model/hook rows, pool cycle rows, Assist tiles,
library nodes, file-tree entries, plugin cards) uses the same visual grammar:

- `.ea-drag-source` — in-place item dimmed while its ghost is in flight.
- `.ea-drag-ghost` / `.ea-drag-ghost__context` / `.ea-drag-ghost__item` —
  upright, exact-size clone that follows the pointer via `transform` only;
  ancestor classes are mirrored through `display: contents` hosts so
  container-scoped styles (tabs, tiles, plugin cards) stay faithful; row
  ghosts add internal padding while keeping the cloned content at its
  original size so controls never touch the rounded edge; HTML5 drags
  suppress the native browser snapshot with a transparent `setDragImage`.
- `.ea-drop-marker` — shared 2px accent insertion line (horizontal or
  vertical), reusing the tab strip / dock list "exact slot" cue for sortable
  lists and tab strips. No capsule or end caps; layered above the floating
  ghost so the slot line stays visible when the card overlaps the gap.
- `.ea-drop-target` — shared plate for drop zones (folders, Assist cells,
  page dots, plugin dropzones).
- `.ea-resize-sash` — shared resizable-divider grammar: an invisible lane
  plus a forgiving 10px-each-side geometric hit band around the divider
  line (occlusion-guarded via `document.elementFromPoint`: points landing on a
  floating `.settings-dropdown`, `.context-menu`, `.encre-dialog-overlay` or
  menu overlay never activate the sash or start a drag through it),
  **no resting hairline/border**, and a 2px accent capsule with faded
  ends centred on the pointer's Y (`.ea-resize-sash--edge` pins it to a
  panel's inline-start edge). `.hot` / `html.ea-resize-hot` expose the
  hover band for handles and cursor; row-axis sashes (`axis: "y"`, marked
  `data-axis="y"`) rotate the capsule horizontally, track the pointer's X via
  `--ea-resize-x` and use `html.ea-resize-hot--y` + a `row-resize` cursor.
  `showDragOverlay` / `hideDragOverlay`
  own the full-window shield used by tab reorder and resizing over
  `<webview>`.
- `.ea-resizing` / `.ea-drag-live` / `body.ea-dragging` — resize feedback,
  directly-moved plugin cards, and global cursor/selection lock.

Pointer drags (tabs) and HTML5 drags (rows / tiles / trees) share the same
ghost, marker and settle animation. Finishing flies the ghost onto the target
rect and fades it while reflowed siblings run a WAAPI FLIP; cancelling flies it
back to the source rect. WAAPI completion has a timeout fallback so the ghost
never leaks when the compositor is throttled. All motion collapses under
`prefers-reduced-motion` and the runtime `motion-off` level.

`runListReorder` uses a direction-aware row threshold: dragging upward over a
row inserts above it, dragging downward inserts below it. Its dragover/drop
hit zone extends 32px above and below the list so dropping above the first row
or below the last row still lands in the first/last slot.

`bindResizeSash` owns every divider drag: document-level geometric hit
testing (works on both sides of the divider line and across clipped panel
edges, skipping hidden/offscreen sashes), pointer-following `--ea-resize-y`
(column divider) or `--ea-resize-x` (row divider), live clamping between
`min` and `max`, the drag shield, cursor/selection lock, and listener cleanup.
`ResizeSashOptions.axis` selects `x` (default) or `y`; `invert` accepts a
boolean or getter: `false` makes positive-axis drag grow the size instead of
shrinking it, `true`/omitted drags toward the inline/block start to grow, and a
getter lets a mirrored sash flip direction without rebinding (used by
end-docked floating panels). The drag takes pointer capture, commits the
dragged size on pointerup, and also commits a changed size on
pointercancel/blur so a lost pointerup never discards the persisted size.
`layoutStorageKey(surface, scope)` is the single key builder for the unified
`encre-layout:` store (empty scope = global chrome, `ws:<path>` = workspace,
`session:<sid>` = session). `readLayoutSize` / `writeLayoutSize` persist panel
sizes there and migrate/remove a legacy key or legacy key list on first read;
`readLayoutString` / `writeLayoutString` persist non-numeric layout choices
(dock side, open flags) in the same store. Callers supply the scope key
(global chrome, workspace/session context, or always-session scope).

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DragVisualOptions` | interface | `export interface DragVisualOptions {` | PUBLIC |
| `DropIndicatorRect` | interface | `export interface DropIndicatorRect {` | PUBLIC |
| `ListReorderOptions` | interface | `export interface ListReorderOptions {` | PUBLIC |
| `beginPointerDragVisual` | function | `export function beginPointerDragVisual(` | PUBLIC |
| `beginHtml5DragVisual` | function | `export function beginHtml5DragVisual(event: DragEvent, source: HTMLElement, opts: DragVisualOptions = {}): void {` | PUBLIC |
| `moveDragVisual` | function | `export function moveDragVisual(clientX: number, clientY: number): void {` | PUBLIC |
| `setDropIndicator` | function | `export function setDropIndicator(rect: DropIndicatorRect \| null): void {` | PUBLIC |
| `finishDragVisual` | function | `export function finishDragVisual(settleRect: DOMRect \| null = null): void {` | PUBLIC |
| `cancelDragVisual` | function | `export function cancelDragVisual(): void {` | PUBLIC |
| `isDragVisualActive` | function | `export function isDragVisualActive(): boolean {` | PUBLIC |
| `captureReflow` | function | `export function captureReflow(elements: Iterable<HTMLElement>): Map<HTMLElement, DOMRect> {` | PUBLIC |
| `playReflowEntries` | function | `export function playReflowEntries(entries: Iterable<ReflowEntry>): void {` | PUBLIC |
| `playReflow` | function | `export function playReflow(oldRects: Map<HTMLElement, DOMRect>): void {` | PUBLIC |
| `runListReorder` | function | `export function runListReorder(container: HTMLElement, options: ListReorderOptions): void {` | PUBLIC |
| `showDragOverlay` | function | `export function showDragOverlay(): void {` | PUBLIC |
| `hideDragOverlay` | function | `export function hideDragOverlay(): void {` | PUBLIC |
| `readLayoutSize` | function | `export function readLayoutSize(` | PUBLIC |
| `writeLayoutSize` | function | `export function writeLayoutSize(storageKey: string, size: number, legacyKey?: string \| string[]): void {` | PUBLIC |
| `layoutStorageKey` | function | `export function layoutStorageKey(surface: string, scope = ""): string {` | PUBLIC |
| `LAYOUT_STORAGE_PREFIX` | const | `export const LAYOUT_STORAGE_PREFIX = "encre-layout:";` | PUBLIC |
| `readLayoutString` | function | `export function readLayoutString(storageKey: string, fallback: string): string {` | PUBLIC |
| `writeLayoutString` | function | `export function writeLayoutString(storageKey: string, value: string): void {` | PUBLIC |
| `ResizeSashOptions` | interface | `export interface ResizeSashOptions {` | PUBLIC |
| `bindResizeSash` | function | `export function bindResizeSash(handle: HTMLElement, opts: ResizeSashOptions): () => void {` | PUBLIC |

## INTERNAL — non-exported functions

`reducedMotion`, `settleDuration`, `settleEasing`, `copyFormValues`, `buildGhost`, `setWrapperPosition`, `suppressNativeDragImage`, `removeSourceDim`, `scrollParentOf`, `bindGlobalDragCleanup`, `wrapWithAncestorContext`, `ensureDragOverlay`, `clampSashSize`, `setHotResizeSash`