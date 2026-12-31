# `desktop/renderer/src/ui/animate.ts`

| Field | Value |
|---|---|
| Size | 381 lines |
| Source | [animate.ts](../../../../desktop/renderer/src/ui/animate.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `hideAnimated` | function | `export function hideAnimated(el: Element \| null \| undefined): void {` | PUBLIC |
| `showAnimated` | function | `export function showAnimated(el: Element \| null \| undefined): void {` | PUBLIC |
| `runExitMotion` | function | `export function runExitMotion(el: HTMLElement, cls: string, onSettled: () => void): () => void {` | PUBLIC |
| `removeAnimated` | function | `export function removeAnimated(` | PUBLIC |
| `hideViewAnimated` | function | `export function hideViewAnimated(el: Element \| null \| undefined, options?: { force?: boolean; immediate?: boolean; onHidden?: () => void }): void` | PUBLIC |

`hideViewAnimated` keeps the outgoing view painted through its opacity fade by default. `immediate: true` skips the fade (cancels any older `.view-leaving` sequence and applies `.hidden` synchronously) for content-slot hand-offs between mutually exclusive views; `force` lets a caller snap a view that is not logically open but still fading.
| `showViewAnimated` | function | `export function showViewAnimated(el: Element \| null \| undefined, removeHidden = true): void {` | PUBLIC |
| `CollapseAxis` | type | `export type CollapseAxis = "block" \| "inline";` | PUBLIC |
| `setCollapsed` | function | `export function setCollapsed(host: HTMLElement, collapsed: boolean, axis: CollapseAxis = "block"): void {` | PUBLIC |
| `WidthPanelChannel` | type | `export interface WidthPanelChannel {` | PUBLIC |
| `WidthPanelMotion` | type | `export interface WidthPanelMotion {` | PUBLIC |
| `readPanelExpandedWidth` | function | `export function readPanelExpandedWidth(panel: HTMLElement): number {` | PUBLIC |
| `animateWidthPanelState` | function | `export function animateWidthPanelState(panel: HTMLElement, mutate: () => void, motion: WidthPanelMotion): void {` | PUBLIC |

`animateWidthPanelState` is the single width-folding panel motion controller for `#sidebar`, `#detail-panel`, and `#session-inner-sidebar`: it seeds current channel values, applies one batched state mutation, then samples the panel's real rendered width every rAF and derives every numeric channel (`opacity`, custom CSS vars, optional `unit`) from that same progress. The width itself travels through the shared CSS transition; no panel runs an independent CSS opacity transition, so fade and slide always finish on the same frame. Inline values are removed when the destination width is reached, a newer call cancels the previous frame loop, and the optional `onSettled` callback runs only for the winning motion after cleanup. `readPanelExpandedWidth` reads the stylesheet's `--panel-expanded-w` token so expanded widths are not duplicated in JS.

Exit helpers (`hideAnimated`, `removeAnimated`) check `el.getAnimations()` after applying `.closing`: when no CSS animation is actually running (e.g. glass flyouts with `animation: none`), cleanup (`finish`) is scheduled via `queueMicrotask` before the next paint instead of waiting for the 360ms fallback timer or child `transitionend` events. In `220-motion.css`, `.context-menu.closing` / `.tab-add-dropdown.closing` / `.mention-dropdown.closing` no longer override `display` with `!important`, so `.hidden` hides glass menus immediately. All three exit paths (including `runExitMotion` for mounted overlay layers such as `FloatingDock`) share the internal `awaitExitMotion` listener/timer/microtask guard; `runExitMotion` applies a caller-supplied surface exit class (e.g. `.ea-pop-exit`), removes it and calls `onSettled` once, and returns a cancel handle that aborts cleanup silently.
