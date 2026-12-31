/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Plugin market hero backdrop — the store's hollow/solid checkerboard drawn
 * as a dot matrix (same technique as the Firmiana header scene, but static).
 *
 * The composition is the one the hero always had: a rotated checkerboard of
 * 44px cells on a 58px pitch, anchored right of centre (`translate(630 10)
 * rotate(-11)` inside the 1000×120 viewBox), hollow and solid cells
 * alternating.  Only the mark changed: instead of one rounded-square outline
 * and one rounded-square fill, every cell is now a 5×5 matrix of dots inside
 * the same 44px footprint (dot pitch 8.8px):
 *
 * - hollow cell (`L`, "one white"): only the border dots of the matrix, so
 *   the cell reads as a ring of dots around an empty centre;
 * - solid cell (`F`, "one filled"): the whole matrix, so the cell reads as
 *   a block of dots;
 * - the four outer corner dots of the matrix are dropped in both tones so
 *   the cell keeps the soft, rounded-corner silhouette of the old tiles.
 *
 * The backdrop is one static inline SVG string — no resize observer, no
 * canvas.  The viewBox slices against the right edge and the CSS mask fades
 * the left side, so the same string works at every window width; dots fill
 * with `currentColor` (the hero paints `--accent`), so every skin and
 * light/dark switch repaints without regenerating anything.  Tone weights
 * live in CSS: `.market-hero-tile.is-line { opacity: .20 }` and
 * `.market-hero-tile.is-fill { opacity: .07 }`.
 */

/** Backdrop viewBox in user units — keep in sync with `.market-hero-backdrop`. */
const VIEW_W = 1000;
const VIEW_H = 120;

/** Mosaic anchor and tilt inside the viewBox (top-right cluster). */
const MOSAIC_X = 630;
const MOSAIC_Y = 10;
const MOSAIC_TILT = -11;

/** Checkerboard pitch and the box a single cell occupies. */
const CELL_PITCH = 58;
const CELL_SIZE = 44;

/**
 * Checkerboard cells, row by row, kept cell-for-cell from the rounded-square
 * mosaic the hero shipped before the dot matrix:
 *   `L` = hollow cell (ring of dots),
 *   `F` = solid cell (full block of dots),
 *   `.` = empty slot (add / remove marks here to reshape the cluster).
 */
const CELL_GRID = [
  "LFLFLFLFL.",
  "FLFLFLFLFL",
  "LFLFLFLFL.",
  ".L.L.L....",
];

/** Cell rendering: a 5×5 dot matrix filling the 44px cell footprint. */
const DOTS_PER_CELL = 5;
const DOT_PITCH = 8.8;
/** Dot radius in a hollow cell (border only, heavier so the ring reads). */
const DOT_RADIUS_HOLLOW = 2.9;
/** Dot radius in a solid cell (full matrix, lighter so the block stays quiet). */
const DOT_RADIUS_SOLID = 2.2;
/** Drop the four outer corner dots to keep the cell's rounded silhouette. */
const TRIM_CORNERS = true;

/** One coordinate / radius in the SVG — two decimals is plenty at this scale. */
function num(value: number): string {
  return String(Math.round(value * 100) / 100);
}

/** All dots of one cell whose top-left corner sits at (left, top). */
function cellDots(left: number, top: number, hollow: boolean): string {
  const reach = (DOTS_PER_CELL - 1) / 2;
  const centerX = left + CELL_SIZE / 2;
  const centerY = top + CELL_SIZE / 2;
  const radius = num(hollow ? DOT_RADIUS_HOLLOW : DOT_RADIUS_SOLID);
  let out = "";
  for (let j = -reach; j <= reach; j++) {
    for (let i = -reach; i <= reach; i++) {
      const onBorder = Math.max(Math.abs(i), Math.abs(j)) === reach;
      if (hollow && !onBorder) continue;
      if (TRIM_CORNERS && Math.abs(i) === reach && Math.abs(j) === reach) continue;
      const cx = num(centerX + i * DOT_PITCH);
      const cy = num(centerY + j * DOT_PITCH);
      out += `<circle cx="${cx}" cy="${cy}" r="${radius}"/>`;
    }
  }
  return out;
}

/** The whole hero backdrop: one static inline SVG with the dot-matrix mosaic. */
export function renderMarketHeroBackdrop(): string {
  let lineDots = "";
  let fillDots = "";
  for (let row = 0; row < CELL_GRID.length; row++) {
    const marks = CELL_GRID[row];
    for (let col = 0; col < marks.length; col++) {
      const mark = marks[col];
      if (mark !== "L" && mark !== "F") continue;
      const left = col * CELL_PITCH;
      const top = row * CELL_PITCH;
      if (mark === "L") lineDots += cellDots(left, top, true);
      else fillDots += cellDots(left, top, false);
    }
  }
  const transform = `translate(${MOSAIC_X} ${MOSAIC_Y}) rotate(${MOSAIC_TILT})`;
  return `<svg class="market-hero-backdrop" viewBox="0 0 ${VIEW_W} ${VIEW_H}" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">` +
    `<g class="market-hero-mosaic" transform="${transform}">` +
    `<g class="market-hero-tile is-line">${lineDots}</g>` +
    `<g class="market-hero-tile is-fill">${fillDots}</g>` +
    `</g></svg>`;
}