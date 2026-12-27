# `desktop/renderer/src/ui/drag.ts`

| Field | Value |
|---|---|
| Size | 731 lines |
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

## INTERNAL — non-exported functions

`reducedMotion`, `settleDuration`, `settleEasing`, `copyFormValues`, `buildGhost`, `setWrapperPosition`, `suppressNativeDragImage`, `removeSourceDim`, `scrollParentOf`, `bindGlobalDragCleanup`, `wrapWithAncestorContext`