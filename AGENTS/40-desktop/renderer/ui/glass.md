# `desktop/renderer/src/ui/glass.ts`

| Field | Value |
|---|---|
| Size | 728 lines |
| Source | [glass.ts](../../../../desktop/renderer/src/ui/glass.ts) |

Runtime glass material for every floating surface. All panes share ONE canonical
material per theme: the skin tint composited over the page plate. `paint` resolves
that canonical colour once per pass (`canonicalMaterial`, raising tint coverage until
`--text-primary` keeps `MIN_GLASS_CONTRAST`), samples each surface's real local
backdrop (`sampleBackdrop`, `document.elementsFromPoint`, 3×2 points, glass layers
skipped), and publishes via `fitMaterial` the rgba colour that lands the pane on the
canonical colour over that backdrop (coverage rises only when the local underlay is
too far from the target for the tint alpha to reproduce it). This keeps a dropdown
over the composer and a dock panel over chat the same shade instead of drifting with
their local underlay. CSS consumes only the published `--g-surface` through the
`[data-glass="chrome|panel|sheet"]` rules in `styles.css`; text and border colours are
left to the skin, so the material never repaints the cascade. A target with no
measurable backdrop falls back to the page colour instead of leaving `--g-surface`
unset. A refresh pass resolves skin tokens, the page colour and each layer colour once
(`PassCache`), is time-sliced across frames with a frame budget (`PASS_BUDGET_MS`),
skips surfaces outside the viewport, and skips a surface whose published material is
unchanged (`published` WeakMap).

The `data-glass` marker is set unconditionally: a surface that cannot be sampled yet
(still hidden, zero rect, no backdrop) still becomes glass through the skin's
`--glass-*` fallback and is upgraded on the next refresh. Sampling is rAF-throttled
with a **trailing edge** — an event arriving inside the limiter window arms a timer
instead of being dropped, because a dropped event leaves a rebuilt layer without
glass permanently — and driven by key-up, pointer-down, click, focus-in,
transition-end (ignoring transitions inside a glass pane's children) and
DOM/theme `MutationObserver`. Mutation triggers are filtered to surfaces that can
carry glass (including a glass target nested inside an inserted/removed wrapper):
a write inside the content paper — which is what streaming a token produces —
cannot move a floating material and is ignored. Newly inserted or removed glass
layers schedule an immediate pass instead of waiting on a rate-limit window, so a
just-opened menu paints on the next frame.
Visibility is tracked explicitly with `shownTargets`: a class / `aria-expanded` /
animation-class toggle on a pane that stays laid out is ignored, hidden → visible
drops its published entry and schedules one immediate fresh sample, and hidden
panes drop out of the set without painting. Because sampling skips glass layers,
opening or closing an upper glass layer never changes the backdrop of a lower
pane, so the lower pane short-circuits in `paint` and is not re-rendered when the
upper layer ends; repeated repaints during enter/exit animation classes are gone.
A `data-theme` / `data-skin` flip on the root takes a dedicated path: every published
material is invalidated (`invalidateMaterials` — the inline `--g-surface` is removed
so the CSS fallback `--glass-tint`, already the new theme's value, applies on the same
frame) and one unconditional, non-rate-limited pass resamples immediately. Without it
surfaces kept wearing the previous theme's sampled rgba until some unrelated event
happened to arm a pass — the "old theme, then snap" flash.
Within one theme, `collectTargets` puts
**unpublished surfaces first** (a freshly opened menu sits at the end of the DOM and
would otherwise be painted frames late — showing the fallback tint, then snapping to
the sampled material), and `paint` skips hidden / off-screen-out-of-view surfaces
(`isSurfaceVisible`) without publishing a stale material; `shownTargets` records
which panes are laid out so only a real hidden → visible transition invalidates.
Without a usable GPU the compositor probe sets `data-glass-tier="flat"`, which
reduces the blur radius instead of zeroing it.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `GlassKind` | type | `export type GlassKind = "chrome" \| "panel" \| "sheet";` | PUBLIC |
| `refreshGlass` | function | `export function refreshGlass(): void {` | PUBLIC |
| `initDynamicGlass` | function | `export function initDynamicGlass(): void {` | PUBLIC |

## INTERNAL — non-exported functions

`parseColor`, `compositeOver`, `relativeLuminance`, `contrastRatio`, `tokenColor`, `layerColor`, `pageColor`, `sampleBackdrop`, `isSurfaceVisible`, `invalidateMaterials`, `canonicalMaterial`, `fitMaterial`, `paint`, `collectTargets`, `runPass`, `schedule`, `scheduleLimited`, `glassSelectorValue`, `relatesToGlass`, `onMutations`, `hasHardwareCompositing`

## Constants

- `GLASS_TARGETS` — selector → material kind: `sheet` (modal SCRIMS — `.encre-dialog-overlay`,
  `.connector-auth-overlay`, `.toast-overlay`, `.panel-editor`; every dialog CARD itself is opaque: `surface-secondary`
  for confirm/prompt sheets, content paper for editor forms, summary, notification
  rail), `panel` (menus, dropdowns, anchored panels — `.encre-menu-sub` is
  deliberately absent: it is the scroll body inside the already-glass
  `.encre-menu-dropdown`, same rule as `.model-picker-list`; the shared date
  picker `.history-calendar-dropdown` from `ui/date_range.ts` is one of these anchored
  panels, mounted by the automation history filters and the run-log toolbar
  alike; `.si-office-popover` is the Office anchored menu/colour/table popover, so
  every Office popover uses the shared material too; `.agent-control-pill` is the shared
  agent-control status/request panel mounted by the browser host and the desktop
  computer-use overlay, floating over a webview or the app window so its tint is sampled
  from the host surface while the compositor blurs the real pixels), `chrome` (small floating
  controls — the media viewer toolbar and its volume bubble float over painted media,
  which the sampler cannot read, so their tint is the surface behind the media while the
  diffusion blurs the real pixels; `.si-editor-head-actions` and `.media-viewer-toolbar`
  share the hover-reveal rule in `styles/220-motion.css`). Data-center content
  cards (`.dc-cat`, `.dc-mod-row`) and connector settings cards
  (`.connector-card`, IM + MCP) are NOT glass targets — they are border-only
  rows with `background: transparent` over the page paper (a sampled glass
  slab on the white page read as a foreign blue-tinted box). The Firmiana settings scene sits on plain
  paper with no glass backing sheet.
  Every surface that visually
  floats above the content paper must be
  listed; an omission is what makes a UI read as "some controls have glass, some do
  not". Structural containers (`#app-shell`, `#header-bar`, `#sidebar`) are
  deliberately NOT glass: they are transparent containers sitting directly on the
  chassis, and a tint over the same chassis only produces a second shade — the visible
  band between the header bar and the content paper.
- ONE tint for every pane (`--glass-tint`: fallback light `rgba(250,250,250,.56)`, dark
  `rgba(67,67,67,.56)`; each skin overrides it with its own accent-tinted material). There are no `chrome` / `panel` / `sheet` density tiers any
  more — tiered densities were what made neighbouring panes come out a different shade.
  `kind` still records what a surface IS on the attribute, but it no longer selects a
  density.
- The material is exactly two properties: `backdrop-filter` diffusion and a translucent
  tint. No drop shadow, no inner shade, and **no specular `inset` hairline** — an inset
  edge line on every pane stacked into visible stripes across nested surfaces.
- Every glass target's own `background` / `box-shadow` was **replaced** in `styles.css`
  by the glass variables — the material is not layered on top of the legacy surface.
  There is no second, older background left underneath a pane.
- Interactive rows use one state recipe everywhere:
  `color-mix(in srgb, var(--text-primary) 8%, transparent)` on hover and `14%` when
  selected, so a highlight reads as part of the material rather than a grey patch.
- Editor dialogs (`.panel-editor-dialog`, `.toast-dialog.dialog-wide`) are **not** glass
  targets. The model editor and provider editor are reading surfaces and use
  `var(--paper-primary)`, the same paper as `#main-content`.
- `PSEUDO_TARGETS` — `.input-wrapper`, whose `::after` drop veil reuses the sampled
  material. These targets publish `--g-surface` but are **never** marked with
  `data-glass`: the marker applies the whole glass rule set, and on the composer that
  would replace its own border — including the focus ring — with the glass rim.
- `PASS_BUDGET_MS` — per-frame time budget for one refresh pass (`6`).
- `MIN_GLASS_CONTRAST` — minimum contrast ratio (`6`) between the painted glass
  composite and the theme's `--text-primary`; below it `paint` raises the raw
  `--glass-tint` alpha over the sampled backdrop until the ratio is met.
- `SAMPLE_COLS` / `SAMPLE_ROWS` — probe grid per axis (`3` × `2`); `SAMPLE_DEPTH`
  caps the composited slice of one hit-test stack (`8`).
- `SCROLL_GAP_MS` — minimum gap between passes driven by scroll / resize / wheel (`100`);
  structural mutations and show/hide transitions are not rate-limited and run on the
  next frame.
- `shownTargets` — `WeakSet` of glass surfaces that are currently laid out and have
  been painted; used by `onMutations` to distinguish real hidden → visible transitions
  from harmless class / animation-class / `aria-expanded` toggles on an already
  visible pane.
- `data-glass-tier="flat"` — set on the document root when the compositor probe
  (`hasHardwareCompositing`) finds no hardware GL; `styles.css` then **reduces**
  `--glass-blur` / `--glass-blur-overlay` (`16px` / `10px`) instead of removing the
  filter. Zeroing the radius turned the tint into a flat slab: with no diffusion the
  pane stopped reading as glass at all, which is worse than a slower CPU blur.
