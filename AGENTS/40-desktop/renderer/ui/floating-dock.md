# `desktop/renderer/src/ui/floating-dock.ts`

| Field | Value |
|---|---|
| Size | 662 lines |
| Source | [floating-dock.ts](../../../../desktop/renderer/src/ui/floating-dock.ts) |
| Styles | [030-session-layout.css](../../../../desktop/renderer/styles/030-session-layout.css), [255-drag-system.css](../../../../desktop/renderer/styles/255-drag-system.css) |

## Overview

Reusable floating dock that lifts one existing content element out of its
layout flow into a resizable overlay anchored to the bottom of a positioned
host on either inline side. The real node is reused in place (never cloned or
reparented) so live state — scroll position, inputs, observers — stays intact.
An optional launcher element drags horizontally along the bottom edge and
snaps to the matching side.

- Geometry is written to the content element as `--ea-float-start`,
  `--ea-float-end`, `--ea-float-bottom`, `--ea-float-w`, `--ea-float-h`,
  `--ea-float-max-w` and `--ea-float-max-h`; the shared `.ea-floating-dock`
  rules consume them, with `data-ea-float-side="end"` mirroring the overlay
  to the inline-end edge. The live bounds derive from the host's rect: width
  is clamped by `maxWidth`, `maxWidthRatio` and the horizontal insets; height
  is clamped by `minHeight` and the host height minus the vertical insets.
  Switching sides while open plays the shared `playReflowEntries` FLIP scene.
- Width and height resize through the shared `.ea-resize-sash` /
  `bindResizeSash` system: a side-edge `x` sash and a top-edge `y` sash
  (rendered as `.ea-floating-dock__sash--inline-end` /
  `--block-start`; the x sash mirrors to the inline-start edge for
  end-docked panels and flips its drag direction through the getter form of
  `ResizeSashOptions.invert`), persisted in the unified `encre-layout:` store
  via `readLayoutSize` / `writeLayoutSize`. `defaultHeight` may be a fixed
  number or a function of the live maximum height (default 62%). Width,
  height, side and key getters are resolved on every read/write so one dock
  instance can follow session-scoped storage (`FloatingDockLayoutKey` accepts
  a string or getter; `refreshLayout()` re-reads them after a scope switch).
  `open()` also re-reads the persisted width/height/side for the active scope
  before applying geometry, so every reopen restores the latest saved layout.
- `setSide(side, { animate, persist })` updates `data-ea-float-side` on the
  content/launcher, persists the side through `writeLayoutString`, and
  repositions the launcher. `launcher` drag reuses the shared drag shield,
  `body.ea-dragging` lock and `.ea-drag-live` cursor, follows the pointer
  horizontally inside the launcher's positioned parent with edge insets
  (`launcherInset` surfaced as `--ea-float-launcher-inset`). The launcher's
  horizontal offset is written as the independent CSS `translate` property
  (so the shared `.ea-pop` entrance keyframe's `transform` never overrides
  it), tracked internally in `launcherOffset`; a drag suppresses the
  generated click and snaps to the nearest side with the shared
  `--motion-toggle` translate step; RTL hosts use a computed direction
  multiplier so logical start/end stays correct.
- `open()` adds `.ea-floating-dock` + the shared `.ea-pop` entrance class;
  `close()` removes them, adds `.ea-floating-dock--closing` + `.ea-pop-exit`
  and delegates timing/cleanup to the shared `runExitMotion` (`ui/animate.ts`),
  clearing classes/geometry and flushing `onSettled` waiters afterwards; a
  second `close({ onSettled })` during an in-flight exit queues onto it.
  `open()`/`reset()` cancel the exit silently without firing stale waiters.
  `reset()` drops the overlay synchronously without motion (teardown path);
  `isActive()` covers both open and closing states. `fit()` re-clamps to live
  host bounds and a `ResizeObserver` on the host invokes it automatically and
  keeps a visible launcher pinned to its current side.
  `.ea-floating-dock-host` marks the host and supplies `position: relative`
  when it was static.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `FloatingDockSide` | type | `export type FloatingDockSide = "start" \| "end";` | PUBLIC |
| `FloatingDockLayoutKey` | type | `export type FloatingDockLayoutKey = string \| (() => string);` | PUBLIC |
| `FloatingDockInsets` | interface | `export interface FloatingDockInsets {` | PUBLIC |
| `FloatingDockOptions` | interface | `export interface FloatingDockOptions {` | PUBLIC |
| `FloatingDock` | class | `export class FloatingDock {` | PUBLIC |

## INTERNAL — non-exported members

Constants `DOCK_CLASS`, `CLOSING_CLASS`, `HOST_CLASS`, `MOTION_IN_CLASS`, `MOTION_OUT_CLASS`, `LAUNCHER_X_VAR`, `LAUNCHER_DIR_VAR`, `LAUNCHER_INSET_VAR`, `LAUNCHER_DRAG_THRESHOLD`, `GEOMETRY_VARS`; helper `clamp`.
