# `desktop/renderer/src/features/datacenter/trace.ts`

| Field | Value |
|---|---|
| Size | 864 lines |
| Source | [trace.ts](../../../../../desktop/renderer/src/features/datacenter/trace.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `TracePageOptions` | interface | `export interface TracePageOptions {` | PUBLIC |
| `TracePage` | class | `export class TracePage {` | PUBLIC |

`TracePageOptions` fields: `provider`, `sid`, `categoryId`, `moduleId`,
`onBack()`, `onRoot()`, optional `hideCrumbs` (omit the data-center breadcrumb
bar when embedded, e.g. in the Firmiana Work Log dialog), optional `embedded`
(adds `dc-trace-page--embedded`: thin role-labelled strip with a legend and a
detail panel that overlays the list instead of squeezing it) and optional
`onTitle(name)` (receives the session display name once the overview loads).
`destroy()` sets an internal `destroyed` guard so in-flight `load()` / `refresh()`
responses never repaint a detached page or overwrite a newer view's title.

## Duration strip

`renderStrip()` packs one block per event on a **stream-order** scale (not
wall-clock): each block's width is its own duration's share, an instant event
weighs the minimum unit. Blocks are absolutely positioned, and the air between
them is carved in the layout — half of a measured gap is added to `left`, the
whole gap is trimmed off `width` — so neighbours never read as one fused
ribbon. The gap is `clamp(2px, 40% of the average slot, 6px)`, measured from
the strip's own `clientWidth` (fallback 768px when it has no width yet); CSS
only keeps the `min-width: 3px` floor so a zero-duration event still shows a
dot. Rows are System / Assistant / User / Tool, one track per role present;
`--strip-gap` is not a CSS knob any more — do not reintroduce one without
removing the measurement.

## INTERNAL — non-exported functions

`roleLabel`, `sameCrashPlaceholder`, `rowClip`, `relOffset`, `exactStamp`, `tickLabel`, `durLabel`
