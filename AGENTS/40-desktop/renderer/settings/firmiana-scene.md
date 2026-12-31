# `desktop/renderer/src/settings/firmiana-scene.ts`

| Field | Value |
|---|---|
| Size | 251 lines |
| Source | [firmiana-scene.ts](../../../../desktop/renderer/src/settings/firmiana-scene.ts) |

## Purpose

Mounts the Firmiana settings header banner (`.firmiana-settings-scene`) as a generative dot-matrix snow range rendered as inline SVG (`<svg class="firmiana-scene-texture">`). Every dot sits on one strict square lattice (`CELL = 8` CSS px) and its radius (`DOT_MIN 0.55` dust → `DOT_MAX 2.55` rock shade, `DOT_GAMMA 0.85`, multiplied by `softenFactor`) is driven by a smooth halftone density field in normalised banner coordinates (`u = x / w`, `v = y / h`), so the same composition holds at any window width and at the 132px compact height:

- sky: faint dust dots only (`0.03` weight) — **no floating sun/blob ornament** (removed);
- far range (`FAR_PEAKS`, 6 peaks, tone `0.25`, `bottom 0.62`, `mist 0.16`): pale distant ridge spanning the full width for depth;
- near range (`NEAR_PEAKS`, 4 balanced peaks — left flank, central hero, right shoulder, right flank — tone `1.0`, `bottom 0.75`, `mist 0.24`): concave flanks (`v = v_summit + k·|u − u_summit|^p`) with balanced left/right mass (not one heavy blue side), gentle lit/shaded contrast (`lit` factor `0.97`), continuous snowline-to-rock `smoothstep` blend over `0.052` v units and a vertical tone gradient (`heightTone`). Snow face tones `SNOW_LIT 0.24` / `SNOW_SHADE 0.27`.
- lingering snow veil (`0.09 × veilWave`, `v = 0.48..0.64`) plus **monotonic vertical smoothstep fade** in `softenFactor` (`v = 0.52..1.0`, radius factor `1.0 → 0.38`) so lower snow layers lighten row-by-row without cut-out gaps, with mild `0.76×` extra softening around the bottom-left avatar/name and bottom-right workbench arrow. Points with `r < 0.18` are skipped.

`NEAR_PEAKS` table (`u`, `v`, `k`, `p`, `capH`, `capW`):

| Peak | u | v | k | p | capH | capW |
|---|---|---|---|---|---|---|
| Left flank | 0.15 | 0.24 | 1.86 | 0.9 | 0.13 | 0.082 |
| Central hero | 0.38 | 0.075 | 1.92 | 0.88 | 0.21 | 0.11 |
| Right shoulder | 0.62 | 0.17 | 1.9 | 0.9 | 0.165 | 0.095 |
| Right flank | 0.84 | 0.27 | 1.94 | 0.92 | 0.11 | 0.072 |

The SVG is generated against the host's live CSS box (`viewBox = 0 0 w h`, one `<circle>` per dot) and regenerated only when the host resizes (`ResizeObserver`, observer disconnects once the host leaves the DOM). Fill is `currentColor` — the scene section paints `--accent` — so skin and light/dark switches repaint with no redraw. Static, no animation loop.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `mountFirmianaScene` | function | `export function mountFirmianaScene(host: HTMLElement \| null): void {` | PUBLIC |
