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
 * Firmiana settings header scene: a generative dot-matrix snow range rendered
 * as inline SVG.
 *
 * Every dot sits on one strict square lattice (`CELL` px) and its radius is
 * driven by a smooth halftone density field in normalised banner coordinates
 * (`u = x / w`, `v = y / h`), so the same composition holds at any window
 * width and at the 132px compact height:
 *
 * - sky: a whisper of dust dots over the whole banner plus a small halftone
 *   winter sun at the upper right;
 * - far range: a soft, low dotted ridge for depth;
 * - near range: four snow peaks with concave flanks (`k * |du|^p`), lit from
 *   the left — a snow face in small dots above a jagged snowline, heavy rock
 *   dots below it, and a base that dissolves into mist before the overlapping
 *   identity row (the ::after gradient finishes the fade).
 *
 * The lattice is generated against the host's live CSS box, so dots stay
 * pixel-aligned at any width; the fill is `currentColor` (the scene section
 * already paints `--accent`), so skin and light/dark switches need no redraw.
 * Static — regenerated only when the host resizes.
 */
const SVG_NS = "http://www.w3.org/2000/svg";
const TAU = Math.PI * 2;

/** Dot pitch in CSS px — one strict lattice for the whole texture. */
const CELL = 8;
/** Radius of a dust dot where density is zero. */
const DOT_MIN = 0.55;
/** Radius of a rock-shade dot where density is full. */
const DOT_MAX = 2.55;
/** <1 widens the mid-tone halo of the mountains. */
const DOT_GAMMA = 0.85;

/** Snow face tones (lit slope / shaded slope) — visible snow-grain texture. */
const SNOW_LIT = 0.24;
const SNOW_SHADE = 0.27;

interface Peak {
  /** Summit position in normalised banner coordinates. */
  u: number;
  v: number;
  /** Concave flank: v = v_summit + k * |u - u_summit|^p. */
  k: number;
  p: number;
  /** Snow cap: depth (v units) at the summit and half-width (u units). */
  capH?: number;
  capW?: number;
}

/** Depth layer — small, soft dots behind the main range. */
const FAR_PEAKS: Peak[] = [
  { u: 0.08, v: 0.48, k: 1.45, p: 0.85 },
  { u: 0.24, v: 0.44, k: 1.45, p: 0.85 },
  { u: 0.4, v: 0.45, k: 1.45, p: 0.85 },
  { u: 0.58, v: 0.43, k: 1.45, p: 0.85 },
  { u: 0.74, v: 0.45, k: 1.45, p: 0.85 },
  { u: 0.9, v: 0.48, k: 1.45, p: 0.85 },
];

/** Balanced snow range: flanking peaks support both halves around the central hero. */
const NEAR_PEAKS: Peak[] = [
  { u: 0.15, v: 0.24, k: 1.86, p: 0.9, capH: 0.13, capW: 0.082 },
  { u: 0.38, v: 0.075, k: 1.92, p: 0.88, capH: 0.21, capW: 0.11 },
  { u: 0.62, v: 0.17, k: 1.9, p: 0.9, capH: 0.165, capW: 0.095 },
  { u: 0.84, v: 0.27, k: 1.94, p: 0.92, capH: 0.11, capW: 0.072 },
];

function gauss(t: number): number {
  return Math.exp(-t * t);
}

function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

/** Jagged snow depth at `u` for one peak, in v units (0 outside its cap). */
function snowDepth(u: number, p: Peak): number {
  if (!p.capH || !p.capW) return 0;
  const du = Math.abs(u - p.u);
  if (du >= p.capW) return 0;
  return p.capH * Math.pow(1 - du / p.capW, 0.72) * (1 + 0.1 * Math.sin(u * 487 + p.u * 15));
}

/**
 * Halftone density contributed by one mountain layer at (u, v).
 * `tone` is the rock weight, `bottom`/`mist` dissolve the base, and `snow`
 * turns on the negative-space snow caps.
 */
function rangeDensity(
  u: number,
  v: number,
  peaks: Peak[],
  tone: number,
  bottom: number,
  mist: number,
  snow: boolean,
): number {
  let top = Infinity;
  let near = peaks[0];
  for (const p of peaks) {
    const t = p.v + p.k * Math.pow(Math.abs(u - p.u), p.p);
    if (t < top) {
      top = t;
      near = p;
    }
  }
  const b = v - top;
  if (b <= 0) return 0;
  const fade = clamp01((bottom - v) / mist);
  if (fade <= 0) return 0;
  const lit = u < near.u;

  if (snow) {
    let cap = 0;
    for (const p of peaks) cap = Math.max(cap, snowDepth(u, p));
    const toneSnow = lit ? SNOW_LIT : SNOW_SHADE;
    const snowD = b < 0.008 ? 0.34 : toneSnow * (0.9 + 0.1 * clamp01(b / Math.max(cap, 1e-6)));
    // Continuous smoothstep blend across the snowline -> rock (no dark jump ring).
    const tRaw = clamp01((b - cap) / 0.052);
    const t = tRaw * tRaw * (3 - 2 * tRaw);
    const deep = clamp01((b - cap) / 0.12);
    // Whiter snow-mist near the base, deeper tone higher up the slope.
    const heightTone = 0.45 + 0.55 * clamp01((bottom - v) / (mist * 0.9));
    const rockD = tone * (lit ? 0.97 : 1.0) * (0.62 + 0.38 * deep) * heightTone;
    return (snowD * (1 - t) + rockD * t) * fade;
  }
  const deep = clamp01(b / 0.035);
  return tone * (0.64 + 0.36 * deep) * fade;
}

/** Halftone density in [0, 1] at banner-local (x, y). */
function densityAt(x: number, y: number, w: number, h: number): number {
  const u = x / w;
  const v = y / h;
  // Sky dust, thinner toward the top edge.
  let d = 0.03 * gauss((v - 0.174) / 0.267) * (0.62 + 0.38 * Math.cos(TAU * 0.8 * u + 1.1));

  d = Math.max(d, rangeDensity(u, v, FAR_PEAKS, 0.25, 0.62, 0.16, false));
  d = Math.max(d, rangeDensity(u, v, NEAR_PEAKS, 1.0, 0.75, 0.24, true));

  // Soft snow-mist veil reaching the identity row, gently modulated so it never
  // reads as ruler-straight rows, extending all the way to the bottom edge.
  const veilWave = 0.62 + 0.23 * Math.sin(TAU * 0.9 * u + 0.4) + 0.15 * Math.cos(TAU * 2.3 * u);
  const veil = 0.09 * veilWave * clamp01((v - 0.48) / 0.16);
  d = Math.max(d, veil);

  return Math.min(1, d) * clamp01((v - 0.0233) / 0.0465);
}

/**
 * Smooth vertical falloff from mid-banner down to the bottom edge (monotonic,
 * never a cut-out band) with only a gentle extra softening near the left
 * avatar/name and the right workbench arrow. Bottom dots stay faintly present.
 */
function softenFactor(x: number, y: number, w: number, h: number): number {
  const v = y / h;
  const t = clamp01((v - 0.52) / 0.48);
  const vertical = 1 - 0.62 * (t * t * (3 - 2 * t));

  const rowY = h - 16;
  const gLeft = Math.exp(-Math.pow((x - 112) / 130, 2) - Math.pow((y - rowY) / 38, 2));
  const gRight = Math.exp(-Math.pow((x - (w - 44)) / 72, 2) - Math.pow((y - rowY) / 36, 2));
  const localExtra = 1 - 0.24 * Math.min(1, Math.max(gLeft, gRight));
  return vertical * localExtra;
}

function fmt(value: number): string {
  return (Math.round(value * 10) / 10).toString();
}

/** Builds the whole dot-matrix texture for a `w` × `h` CSS-px banner box. */
function buildTexture(w: number, h: number): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "firmiana-scene-texture");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");

  const cols = Math.max(1, Math.round(w / CELL));
  const rows = Math.max(1, Math.round(h / CELL));
  const ox = (w - (cols - 1) * CELL) / 2;
  const oy = (h - (rows - 1) * CELL) / 2;

  for (let j = 0; j < rows; j++) {
    const y = oy + j * CELL;
    for (let i = 0; i < cols; i++) {
      const x = ox + i * CELL;
      const d = densityAt(x, y, w, h);
      if (d <= 0.002) continue;
      const r = (DOT_MIN + (DOT_MAX - DOT_MIN) * Math.pow(d, DOT_GAMMA)) * softenFactor(x, y, w, h);
      if (r < 0.18) continue;
      const dot = document.createElementNS(SVG_NS, "circle");
      dot.setAttribute("cx", fmt(x));
      dot.setAttribute("cy", fmt(y));
      dot.setAttribute("r", fmt(r));
      svg.appendChild(dot);
    }
  }
  return svg;
}

function draw(host: HTMLElement, svg: SVGSVGElement | null): SVGSVGElement | null {
  const rect = host.getBoundingClientRect();
  const w = Math.round(rect.width);
  const h = Math.round(rect.height);
  if (w <= 0 || h <= 0) return svg;
  const next = buildTexture(w, h);
  if (svg) svg.replaceWith(next);
  else host.appendChild(next);
  return next;
}

export function mountFirmianaScene(host: HTMLElement | null): void {
  if (!host) return;

  let svg: SVGSVGElement | null = draw(host, null);
  let disposed = false;

  const resizeObserver = new ResizeObserver(() => {
    if (disposed) return;
    if (!host.isConnected) {
      disposed = true;
      resizeObserver.disconnect();
      return;
    }
    svg = draw(host, svg);
  });
  resizeObserver.observe(host);
}