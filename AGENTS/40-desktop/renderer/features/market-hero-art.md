# `desktop/renderer/src/features/market-hero-art.ts`

| Field | Value |
|---|---|
| Size | 133 lines |
| Source | [market-hero-art.ts](../../../../desktop/renderer/src/features/market-hero-art.ts) |

## Purpose

Builds the plugin market hero backdrop (`<svg class="market-hero-backdrop">`) as a static inline SVG dot matrix — the same mottling technique as the Firmiana header scene, applied to the store's existing hollow/solid checkerboard. `Market.renderHero()` embeds the returned string verbatim; there is no canvas, no `ResizeObserver`, and no per-resize work.

The composition is kept cell-for-cell from the rounded-square mosaic the hero shipped before:

- viewBox `0 0 1000 120`, `preserveAspectRatio="xMaxYMid slice"`, `<g class="market-hero-mosaic" transform="translate(630 10) rotate(-11)">`;
- cells sit on a `CELL_PITCH = 58` checkerboard with a `CELL_SIZE = 44` footprint;
- `CELL_GRID` holds the exact cell map row by row — `L` hollow ("one white"), `F` solid ("one filled"), `.` empty slot (18 `L` + 13 `F` cells).

Each cell is drawn as a `DOTS_PER_CELL = 5` → 5×5 matrix of `<circle>` dots at `DOT_PITCH = 8.8` inside its 44px box (centred on the cell centre):

- hollow cell (`L`): only the border dots of the matrix (12 dots), `DOT_RADIUS_HOLLOW = 2.9` → reads as a ring of dots around an empty centre (`g.market-hero-tile.is-line`, CSS `opacity: .20`);
- solid cell (`F`): the whole matrix (21 dots), `DOT_RADIUS_SOLID = 2.2` → reads as a block of dots (`g.market-hero-tile.is-fill`, CSS `opacity: .07`);
- `TRIM_CORNERS = true` drops the four outer corner dots of every matrix so the cell keeps the rounded-corner silhouette of the old `rx="11"` tiles.

Colour comes from CSS: `.market-hero-tile circle { fill: currentColor }` and the hero paints `--accent`, so every skin (ink / song / indigo / zhu) and light/dark switch repaints with no regeneration. The left fade is the CSS mask on `.market-hero-backdrop` (transparent 42% → opaque 72% in `240-market.css`); the bottom melt is `.market-hero::after`.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderMarketHeroBackdrop` | function | `export function renderMarketHeroBackdrop(): string {` | PUBLIC |

## Editing guide

- Reshape the cluster: edit `CELL_GRID` strings (`L` hollow / `F` solid / `.` empty). Row 0 is the top row, column 0 the leftmost cell (local mosaic coordinates before the `translate/rotate`).
- Change the pattern density: `DOTS_PER_CELL` (5), `DOT_PITCH` (8.8), `DOT_RADIUS_HOLLOW` (2.9), `DOT_RADIUS_SOLID` (2.2), `TRIM_CORNERS`.
- Move / tilt / shrink the cluster: `MOSAIC_X`, `MOSAIC_Y`, `MOSAIC_TILT`, `CELL_PITCH`, `CELL_SIZE`.
- Change the tone weights: `.market-hero-tile.is-line` / `.is-fill` opacity in `desktop/renderer/styles/240-market.css` (not in this module).