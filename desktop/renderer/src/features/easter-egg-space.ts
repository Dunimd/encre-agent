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
 * Canvas + WebGL space renderer for the easter-egg feature.
 *
 * Three stacked canvases cooperate:
 *  - the bottom 2D canvas draws the real ESO Milky Way panorama (parallax,
 *    zoom response and slow drift), orbit ellipses, belts, comet tail and
 *    particle effects;
 *  - the middle WebGL canvas draws real-time textured spheres for the Sun and
 *    planets (NASA / Solar System Scope image maps, live axial tilt, spin,
 *    Sun-direction lighting, rim atmosphere, Earth clouds, Saturn/Uranus ring
 *    meshes), a faceted 3D ship model and shader-driven plasma exhaust;
 *  - the top 2D overlay draws labels, flags, target reticle, small probes,
 *    the launch warp and the thrust joystick.
 *
 * {@link SpaceStage} owns no animation loop and no game state: the easter-egg
 * controller passes a {@link SpaceFrame} snapshot every frame. If WebGL is
 * unavailable the stage falls back to simple shaded discs so the game stays
 * playable; texture assets live under `renderer/assets/space/`.
 */

const TAU = Math.PI * 2;
const DEG = Math.PI / 180;
const SKY_ZOOM_REF = 2.6;
/** Extra visual angular rates so procedural belt dots don't look frozen. */
const ASTEROID_BELT_TIME_SCALE = 4;
const KUIPER_BELT_TIME_SCALE = 32;
const MIN_ZOOM_REF = 0.15;
const LAUNCH_MS = 900;
const CONTROL_RADIUS = 56;
/** Screen-space length of the 2D rocket icon at the reference zoom (24 px). */
const SHIP_ICON_LEN = 24;
/** Floor of the zoom-driven icon scale and start of the hand-off to the
 *  compact bright marker. The rocket cross-fades into the point over the
 *  following `SHIP_POINT_BLEND` band instead of snapping at one threshold. */
const SHIP_POINT_SCALE = 0.22;
/** Width of the visual-scale band over which the rocket dissolves into the
 *  luminous point (about 0.50× → 0.30× zoom); both are drawn together inside
 *  this band so shrinking to the overview is continuous. */
const SHIP_POINT_BLEND = 0.10;
const GLOW_TEX_SIZE = 64;
const SKY_URL = "assets/space/milkyway.jpg";
const VOYAGER_URL = "assets/space/voyager1.png";

/** Keeps the ship legible without dwarfing zoomed-out views. Below the ~2.6×
 *  reference the icon shrinks faster than zoom (power 0.72, floor 0.14) and
 *  cross-fades into the bright point marker across the
 *  `SHIP_POINT_SCALE .. SHIP_POINT_SCALE + SHIP_POINT_BLEND` band; above
 *  reference it grows gently and caps at 1.12×. */
function shipVisualScale(zoom: number): number {
  return clamp(Math.pow(zoom / SKY_ZOOM_REF, 0.72), 0.14, 1.12);
}
const TEX_FILES: Record<string, string> = {
  sun: "sun.jpg",
  mercury: "mercury.jpg",
  venus: "venus.jpg",
  earth: "earth.jpg",
  clouds: "earth-clouds.jpg",
  moon: "moon.jpg",
  mars: "mars.jpg",
  ceres: "ceres.jpg",
  jupiter: "jupiter.jpg",
  saturn: "saturn.jpg",
  saturnRing: "saturn-ring.png",
  uranus: "uranus.jpg",
  neptune: "neptune.jpg",
  pluto: "pluto.jpg",
  halley: "halley.jpg",
};

export interface SpaceBody {
  id: string;
  name: string;
  kind: string;
  wx: number;
  wy: number;
  radius: number;
  rAU: number;
  color: string;
  light: string;
  discovered: boolean;
  aAU: number;
  e: number;
  peri: number;
  moonOrbitPx?: number;
  parent?: string;
}

export interface SpaceParticle {
  x: number;
  y: number;
  life: number;
  maxLife: number;
  size: number;
  color: string;
}

export interface SpaceRipple {
  x: number;
  y: number;
  age: number;
  maxAge: number;
  maxRadius: number;
  color: string;
}

export interface SpaceCtrl {
  pointerActive: boolean;
  alpha: number;
  anchorX: number;
  anchorY: number;
  dirX: number;
  dirY: number;
  mag: number;
}

export interface SpaceFrame {
  phase: "badge" | "launching" | "playing";
  now: number;
  dt: number;
  zoom: number;
  simDays: number;
  parallaxX: number;
  parallaxY: number;
  holdP: number;
  calm: boolean;
  camYaw: number;
  camPitch: number;
  /** World point kept at the camera anchor (ship for follow mode, Sun for orbit). */
  focusX: number;
  focusY: number;
  /** Screen-space offset of the camera anchor from the viewport centre. */
  screenOffsetX: number;
  screenOffsetY: number;
  ship: { x: number; y: number; vx: number; vy: number; angle: number };
  thr: number;
  shipAlpha: number;
  bodies: SpaceBody[];
  targetId: string;
  ufo: { active: boolean; x: number; y: number; phase: number };
  particles: SpaceParticle[];
  ripples: SpaceRipple[];
  ctrl: SpaceCtrl;
  launchAt: number;
  launchProgress: number;
  /** True while the ship is in the temporary Earth-satellite hold. The
   *  breadcrumb is then stored Earth-relative so the closed orbit loop stays
   *  centred on Earth instead of smearing with Earth's heliocentric motion. */
  homeOrbit: boolean;
  /** Real-time flight forecast in world space (oldest → newest, starting at
   *  the ship). Integrates the same gravity field with the current thrust
   *  held constant, so it switches between a coasting orbit and the arc the
   *  current control input is about to carve. Empty when unavailable. */
  forecast: Array<{ x: number; y: number }>;
}

interface ScreenPoint {
  x: number;
  y: number;
  z: number;
  s: number;
}

/**
 * Oblique perspective camera used for the 3D orbital view. The world plane is
 * rotated by yaw then pitched by `camPitch`, and projected with a distant
 * perspective eye so near-side bodies grow slightly and are drawn on top.
 * `s` is the local screen-pixels-per-world-unit scale (zoom × perspective).
 */
interface Projector {
  cx: number;
  cy: number;
  cyaw: number;
  syaw: number;
  cpitch: number;
  spitch: number;
  zoom: number;
  camDist: number;
  focusX: number;
  focusY: number;
  a(wx: number, wy: number, out: ScreenPoint): ScreenPoint;
  x(wx: number, wy: number): number;
  y(wx: number, wy: number): number;
  z(wx: number, wy: number): number;
  s(wx: number, wy: number): number;
  /** Screen-space angle (radians) of a world direction vector at the ship. */
  angleOf(wx: number, wy: number): number;
}

const CAM_DIST = 9000;

function makeProjector(f: SpaceFrame, w: number, h: number): Projector {
  const cyaw = Math.cos(f.camYaw);
  const syaw = Math.sin(f.camYaw);
  const cpitch = Math.cos(f.camPitch);
  const spitch = Math.sin(f.camPitch);
  const zoom = f.zoom;
  const focusX = f.focusX;
  const focusY = f.focusY;
  const cx = w / 2 + f.screenOffsetX;
  const cy = h / 2 + f.screenOffsetY;
  const scale = (z: number): number => zoom * (CAM_DIST / (CAM_DIST - z));
  return {
    cx,
    cy,
    cyaw,
    syaw,
    cpitch,
    spitch,
    zoom,
    camDist: CAM_DIST,
    focusX,
    focusY,
    a(wx, wy, out) {
      const dx = wx - focusX;
      const dy = wy - focusY;
      const x1 = cyaw * dx - syaw * dy;
      const y1 = syaw * dx + cyaw * dy;
      const y2 = cpitch * y1;
      const z2 = spitch * y1;
      const s = scale(z2);
      out.x = cx + x1 * s;
      out.y = cy + y2 * s;
      out.z = z2;
      out.s = s;
      return out;
    },
    x(wx, wy) {
      const dx = wx - focusX;
      const dy = wy - focusY;
      const y1 = syaw * dx + cyaw * dy;
      return cx + (cyaw * dx - syaw * dy) * scale(spitch * y1);
    },
    y(wx, wy) {
      const dx = wx - focusX;
      const dy = wy - focusY;
      const y1 = syaw * dx + cyaw * dy;
      return cy + cpitch * y1 * scale(spitch * y1);
    },
    z(wx, wy) {
      const dx = wx - focusX;
      const dy = wy - focusY;
      return spitch * (syaw * dx + cyaw * dy);
    },
    s(wx, wy) {
      const dx = wx - focusX;
      const dy = wy - focusY;
      return scale(spitch * (syaw * dx + cyaw * dy));
    },
    angleOf(wx, wy) {
      const x1 = cyaw * wx - syaw * wy;
      const y1 = syaw * wx + cyaw * wy;
      return Math.atan2(cpitch * y1, x1);
    },
  };
}

/** Projects one world point through the same camera used by `SpaceStage`. */
export function projectWorldPoint(
  wx: number,
  wy: number,
  focusX: number,
  focusY: number,
  zoom: number,
  camYaw: number,
  camPitch: number,
  w: number,
  h: number,
): { x: number; y: number; s: number } {
  const cyaw = Math.cos(camYaw);
  const syaw = Math.sin(camYaw);
  const cpitch = Math.cos(camPitch);
  const spitch = Math.sin(camPitch);
  const dx = wx - focusX;
  const dy = wy - focusY;
  const x1 = cyaw * dx - syaw * dy;
  const y1 = syaw * dx + cyaw * dy;
  const z = spitch * y1;
  const s = zoom * (CAM_DIST / (CAM_DIST - z));
  return { x: w / 2 + x1 * s, y: h / 2 + cpitch * y1 * s, s };
}

/** Projects a world-space direction into normalized screen-space direction. */
export function worldToScreenDir(
  dx: number,
  dy: number,
  camYaw: number,
  camPitch: number,
): [number, number] {
  const c = Math.cos(camYaw);
  const s = Math.sin(camYaw);
  const x1 = c * dx - s * dy;
  const y1 = s * dx + c * dy;
  return [x1, Math.cos(camPitch) * y1];
}

/** Maps a screen-space input direction (right/down) back to world space. */
export function screenDirToWorld(
  sx: number,
  sy: number,
  camYaw: number,
  camPitch: number,
): [number, number] {
  const c = Math.cos(camYaw);
  const s = Math.sin(camYaw);
  const cp = Math.max(0.25, Math.abs(Math.cos(camPitch)));
  const y1 = sy / cp;
  return [c * sx + s * y1, -s * sx + c * y1];
}

interface BodyLook {
  tex: string;
  tilt: number;
  incl: number;
  spin: number;
  phase: number;
  tint: [number, number, number];
  atmo: [number, number, number];
  rim: number;
  exposure: number;
  emissive?: boolean;
  cloud?: { speed: number; alpha: number; tint: [number, number, number] };
  ring?: {
    inner: number;
    outer: number;
    alpha: number;
    bright: number;
    tint: [number, number, number];
  };
}

const BODY_LOOKS: Record<string, BodyLook> = {
  sun: {
    tex: "sun", tilt: 0.14, incl: 0.16, spin: 0.028, phase: 0.4,
    tint: [1.18, 1.02, 0.9], atmo: [0, 0, 0], rim: 0, exposure: 1.18, emissive: true,
  },
  mercury: {
    tex: "mercury", tilt: 0.1, incl: 0.2, spin: 0.045, phase: 1.1,
    tint: [1.04, 1.01, 0.97], atmo: [0, 0, 0], rim: 0, exposure: 1.08,
  },
  venus: {
    tex: "venus", tilt: 0.32, incl: 0.22, spin: 0.03, phase: 2.2,
    tint: [1.08, 1.03, 0.95], atmo: [1.0, 0.8, 0.5], rim: 0.62, exposure: 1.05,
  },
  earth: {
    tex: "earth", tilt: 0.41, incl: 0.26, spin: 0.085, phase: 1.2,
    tint: [1.05, 1.08, 1.12], atmo: [0.36, 0.63, 1.0], rim: 1.05, exposure: 1.2,
    cloud: { speed: 0.112, alpha: 0.9, tint: [1.0, 1.0, 1.0] },
  },
  moon: {
    tex: "moon", tilt: 0.12, incl: 0.2, spin: 0.045, phase: 0.7,
    tint: [1.04, 1.04, 1.05], atmo: [0, 0, 0], rim: 0, exposure: 1.08,
  },
  mars: {
    tex: "mars", tilt: 0.44, incl: 0.22, spin: 0.075, phase: 3.1,
    tint: [1.05, 1.0, 0.95], atmo: [0.95, 0.56, 0.38], rim: 0.22, exposure: 1.05,
  },
  ceres: {
    tex: "ceres", tilt: 0.16, incl: 0.2, spin: 0.06, phase: 1.7,
    tint: [1.05, 1.01, 0.95], atmo: [0, 0, 0], rim: 0, exposure: 1.04,
  },
  jupiter: {
    tex: "jupiter", tilt: 0.055, incl: 0.24, spin: 0.11, phase: 0.2,
    tint: [1.05, 1.02, 0.97], atmo: [0.95, 0.83, 0.66], rim: 0.24, exposure: 1.03,
  },
  saturn: {
    tex: "saturn", tilt: 0.47, incl: 0.36, spin: 0.1, phase: 1.4,
    tint: [1.06, 1.02, 0.95], atmo: [0.95, 0.84, 0.64], rim: 0.22, exposure: 1.04,
    ring: { inner: 1.22, outer: 2.28, alpha: 0.94, bright: 1.06, tint: [1.0, 0.95, 0.86] },
  },
  uranus: {
    tex: "uranus", tilt: 1.22, incl: 0.3, spin: 0.065, phase: 0.9,
    tint: [1.03, 1.05, 1.06], atmo: [0.5, 0.88, 0.96], rim: 0.58, exposure: 1.04,
    ring: { inner: 1.56, outer: 1.98, alpha: 0.4, bright: 0.74, tint: [0.84, 0.95, 1.0] },
  },
  neptune: {
    tex: "neptune", tilt: 0.49, incl: 0.22, spin: 0.078, phase: 2.6,
    tint: [1.05, 1.07, 1.11], atmo: [0.25, 0.48, 1.0], rim: 0.88, exposure: 1.08,
  },
  pluto: {
    tex: "pluto", tilt: 0.6, incl: 0.2, spin: 0.035, phase: 0.5,
    tint: [1.06, 1.02, 0.95], atmo: [0, 0, 0], rim: 0, exposure: 1.1,
  },
  halley: {
    tex: "halley", tilt: 0.3, incl: 0.22, spin: 0.12, phase: 1.9,
    tint: [0.9, 0.98, 1.08], atmo: [0.55, 0.82, 1.0], rim: 0.45, exposure: 1.05,
  },
  phobos: {
    tex: "moon", tilt: 0.2, incl: 0.2, spin: 0.09, phase: 0.4,
    tint: [0.72, 0.62, 0.55], atmo: [0, 0, 0], rim: 0, exposure: 0.95,
  },
  deimos: {
    tex: "moon", tilt: 0.15, incl: 0.18, spin: 0.07, phase: 1.5,
    tint: [0.78, 0.68, 0.6], atmo: [0, 0, 0], rim: 0, exposure: 0.95,
  },
  vesta: {
    tex: "ceres", tilt: 0.18, incl: 0.2, spin: 0.08, phase: 0.3,
    tint: [1.0, 0.96, 0.9], atmo: [0, 0, 0], rim: 0, exposure: 1.05,
  },
  pallas: {
    tex: "ceres", tilt: 0.2, incl: 0.25, spin: 0.06, phase: 2.0,
    tint: [0.82, 0.86, 0.88], atmo: [0, 0, 0], rim: 0, exposure: 1.0,
  },
  hygiea: {
    tex: "ceres", tilt: 0.12, incl: 0.2, spin: 0.05, phase: 2.9,
    tint: [0.68, 0.68, 0.72], atmo: [0, 0, 0], rim: 0, exposure: 0.95,
  },
  io: {
    tex: "moon", tilt: 0.08, incl: 0.2, spin: 0.09, phase: 0.6,
    tint: [1.42, 1.02, 0.46], atmo: [1.0, 0.8, 0.4], rim: 0.16, exposure: 1.12,
  },
  europa: {
    tex: "moon", tilt: 0.1, incl: 0.22, spin: 0.06, phase: 1.7,
    tint: [1.18, 1.26, 1.34], atmo: [0, 0, 0], rim: 0, exposure: 1.16,
  },
  ganymede: {
    tex: "ceres", tilt: 0.12, incl: 0.2, spin: 0.05, phase: 2.4,
    tint: [0.96, 0.9, 0.84], atmo: [0, 0, 0], rim: 0, exposure: 1.08,
  },
  callisto: {
    tex: "ceres", tilt: 0.1, incl: 0.18, spin: 0.04, phase: 3.3,
    tint: [0.72, 0.62, 0.54], atmo: [0, 0, 0], rim: 0, exposure: 0.98,
  },
  enceladus: {
    tex: "moon", tilt: 0.14, incl: 0.2, spin: 0.05, phase: 1.1,
    tint: [1.28, 1.32, 1.38], atmo: [0, 0, 0], rim: 0, exposure: 1.2,
  },
  titan: {
    tex: "venus", tilt: 0.2, incl: 0.22, spin: 0.03, phase: 2.1,
    tint: [1.02, 0.83, 0.55], atmo: [1.0, 0.68, 0.35], rim: 0.45, exposure: 1.02,
  },
  miranda: {
    tex: "moon", tilt: 0.16, incl: 0.2, spin: 0.07, phase: 0.2,
    tint: [0.9, 0.94, 1.0], atmo: [0, 0, 0], rim: 0, exposure: 1.02,
  },
  ariel: {
    tex: "moon", tilt: 0.14, incl: 0.2, spin: 0.06, phase: 1.4,
    tint: [1.02, 1.05, 1.1], atmo: [0, 0, 0], rim: 0, exposure: 1.08,
  },
  titania: {
    tex: "moon", tilt: 0.12, incl: 0.22, spin: 0.05, phase: 2.6,
    tint: [0.88, 0.82, 0.77], atmo: [0, 0, 0], rim: 0, exposure: 1.02,
  },
  oberon: {
    tex: "moon", tilt: 0.1, incl: 0.2, spin: 0.04, phase: 3.4,
    tint: [0.72, 0.68, 0.65], atmo: [0, 0, 0], rim: 0, exposure: 0.96,
  },
  triton: {
    tex: "moon", tilt: 0.18, incl: 0.22, spin: 0.05, phase: 1.2,
    tint: [1.08, 0.96, 0.96], atmo: [0.8, 0.7, 0.75], rim: 0.14, exposure: 1.1,
  },
  charon: {
    tex: "moon", tilt: 0.1, incl: 0.2, spin: 0.05, phase: 0.8,
    tint: [0.9, 0.9, 0.9], atmo: [0, 0, 0], rim: 0, exposure: 1.03,
  },
  haumea: {
    tex: "pluto", tilt: 0.2, incl: 0.2, spin: 0.14, phase: 0.5,
    tint: [1.08, 1.16, 1.24], atmo: [0, 0, 0], rim: 0, exposure: 1.12,
  },
  makemake: {
    tex: "pluto", tilt: 0.22, incl: 0.22, spin: 0.1, phase: 1.6,
    tint: [1.08, 0.9, 0.76], atmo: [0, 0, 0], rim: 0, exposure: 1.05,
  },
  eris: {
    tex: "pluto", tilt: 0.16, incl: 0.2, spin: 0.06, phase: 2.5,
    tint: [1.14, 1.18, 1.22], atmo: [0, 0, 0], rim: 0, exposure: 1.12,
  },
};

interface TrailParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  size: number;
  tint: number;
}

interface ShipTrailPoint {
  x: number;
  y: number;
  t: number;
  /** Total fade time captured when the sample was laid down. Keeping the
   *  lifetime on the point itself prevents a mode switch (e.g. approaching
   *  Earth) from resurrecting samples that had already dissolved. */
  life: number;
  near: boolean;
  rel?: boolean;
}

interface NearStar {
  u: number;
  v: number;
  size: number;
  alpha: number;
  phase: number;
  twinkle: number;
}

interface BeltDot {
  a: number;
  angle: number;
  periodDays: number;
  size: number;
  alpha: number;
}

interface WarpStreak {
  angle: number;
  offset: number;
  speed: number;
  length: number;
  alpha: number;
  tint: boolean;
}

interface SphereMesh {
  buffer: WebGLBuffer;
  indexBuffer: WebGLBuffer;
  count: number;
  stride: number;
}

interface RingMesh {
  buffer: WebGLBuffer;
  indexBuffer: WebGLBuffer;
  count: number;
}

interface SphereLocations {
  aPos: number;
  aNor: number;
  aUV: number;
  uModel: WebGLUniformLocation | null;
  uCenter: WebGLUniformLocation | null;
  uRadius: WebGLUniformLocation | null;
  uView: WebGLUniformLocation | null;
  uTex: WebGLUniformLocation | null;
  uLight: WebGLUniformLocation | null;
  uTint: WebGLUniformLocation | null;
  uAtmo: WebGLUniformLocation | null;
  uRim: WebGLUniformLocation | null;
  uEmissive: WebGLUniformLocation | null;
  uCloud: WebGLUniformLocation | null;
  uAlpha: WebGLUniformLocation | null;
  uExposure: WebGLUniformLocation | null;
  uSpinGlow: WebGLUniformLocation | null;
}

interface RingLocations {
  aPos: number;
  aUV: number;
  uModel: WebGLUniformLocation | null;
  uCenter: WebGLUniformLocation | null;
  uRadius: WebGLUniformLocation | null;
  uInner: WebGLUniformLocation | null;
  uOuter: WebGLUniformLocation | null;
  uView: WebGLUniformLocation | null;
  uTex: WebGLUniformLocation | null;
  uFront: WebGLUniformLocation | null;
  uTint: WebGLUniformLocation | null;
  uAlpha: WebGLUniformLocation | null;
  uBright: WebGLUniformLocation | null;
}

interface GlowLocations {
  aCorner: number;
  uCenter: WebGLUniformLocation | null;
  uSize: WebGLUniformLocation | null;
  uView: WebGLUniformLocation | null;
  uColor: WebGLUniformLocation | null;
  uAlpha: WebGLUniformLocation | null;
  uPower: WebGLUniformLocation | null;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function mod(value: number, size: number): number {
  return ((value % size) + size) % size;
}

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function parseHex(raw: string): [number, number, number] | null {
  const match = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(raw.trim());
  if (!match) return null;
  let hex = match[1];
  if (hex.length === 3) hex = hex.split("").map((c) => c + c).join("");
  const value = parseInt(hex, 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function hexToRgb01(hex: string): [number, number, number] {
  const rgb = parseHex(hex) ?? [255, 255, 255];
  return [rgb[0] / 255, rgb[1] / 255, rgb[2] / 255];
}

function rgbaFromHex(hex: string, alpha: number): string {
  const rgb = parseHex(hex) ?? [255, 255, 255];
  return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
}


function mat3Mul(a: number[], b: number[]): number[] {
  const out = new Array<number>(9);
  for (let c = 0; c < 3; c++) {
    for (let r = 0; r < 3; r++) {
      out[c * 3 + r] =
        a[0 * 3 + r] * b[c * 3 + 0] +
        a[1 * 3 + r] * b[c * 3 + 1] +
        a[2 * 3 + r] * b[c * 3 + 2];
    }
  }
  return out;
}

function rotX(a: number): number[] {
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [1, 0, 0, 0, c, s, 0, -s, c];
}

function rotY(a: number): number[] {
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [c, 0, -s, 0, 1, 0, s, 0, c];
}

function rotZ(a: number): number[] {
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [c, s, 0, -s, c, 0, 0, 0, 1];
}

function bodyModel(look: BodyLook, spin: number): number[] {
  return mat3Mul(rotZ(look.tilt), mat3Mul(rotX(look.incl), rotY(look.phase + spin)));
}

function compileShader(gl: WebGLRenderingContext, type: number, source: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function linkProgram(gl: WebGLRenderingContext, vsSource: string, fsSource: string): WebGLProgram | null {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vsSource);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSource);
  if (!vs || !fs) {
    if (vs) gl.deleteShader(vs);
    if (fs) gl.deleteShader(fs);
    return null;
  }
  const program = gl.createProgram();
  if (!program) {
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    return null;
  }
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }
  return program;
}

const SPHERE_VS = `
attribute vec3 aPos;
attribute vec3 aNor;
attribute vec2 aUV;
uniform mat3 uModel;
uniform vec2 uCenter;
uniform float uRadius;
uniform vec2 uView;
varying vec3 vN;
varying vec2 vUV;
void main() {
  vec3 p = uModel * aPos;
  vN = uModel * aNor;
  vUV = aUV;
  vec2 s = uCenter + p.xy * uRadius;
  gl_Position = vec4(s.x * 2.0 / uView.x - 1.0, 1.0 - s.y * 2.0 / uView.y, 0.0, 1.0);
}
`;

const SPHERE_FS = `
precision mediump float;
varying vec3 vN;
varying vec2 vUV;
uniform sampler2D uTex;
uniform vec3 uLight;
uniform vec3 uTint;
uniform vec3 uAtmo;
uniform float uRim;
uniform float uEmissive;
uniform float uCloud;
uniform float uAlpha;
uniform float uExposure;
uniform float uSpinGlow;
void main() {
  vec4 texel = texture2D(uTex, vUV);
  vec3 N = normalize(vN);
  vec3 V = vec3(0.0, 0.0, 1.0);
  if (uCloud > 0.5) {
    float lum = max(texel.r, max(texel.g, texel.b));
    float ndl = max(dot(N, uLight), 0.0);
    float a = smoothstep(0.05, 0.44, lum) * uAlpha * (0.12 + 0.88 * ndl);
    if (a < 0.004) discard;
    vec3 c = texel.rgb * uTint * (0.08 + 1.02 * ndl);
    gl_FragColor = vec4(c, a);
    return;
  }
  if (uEmissive > 0.5) {
    float ndv = clamp(dot(N, V), 0.0, 1.0);
    vec3 c = texel.rgb * uTint * uExposure * (0.92 + 0.16 * ndv);
    c += uSpinGlow * vec3(1.0, 0.72, 0.38) * pow(1.0 - ndv, 2.2);
    gl_FragColor = vec4(c, uAlpha);
    return;
  }
  float ndl = dot(N, uLight);
  float wrap = clamp((ndl + 0.1) / 1.1, 0.0, 1.0);
  float shade = 0.075 + 0.925 * wrap * (0.55 + 0.45 * wrap);
  vec3 col = texel.rgb * uTint * shade * uExposure;
  float rim = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 3.2);
  col += uAtmo * rim * uRim * (0.15 + 0.85 * wrap);
  gl_FragColor = vec4(col, uAlpha);
}
`;

const RING_VS = `
attribute vec3 aPos;
attribute vec2 aUV;
uniform mat3 uModel;
uniform vec2 uCenter;
uniform float uRadius;
uniform float uInner;
uniform float uOuter;
uniform vec2 uView;
varying vec2 vUV;
varying float vZ;
void main() {
  float rr = mix(uInner, uOuter, aUV.x);
  vec3 q = vec3(aPos.x * rr, 0.0, aPos.z * rr);
  vec3 p = uModel * q;
  vUV = aUV;
  vZ = p.z;
  vec2 s = uCenter + p.xy * uRadius;
  gl_Position = vec4(s.x * 2.0 / uView.x - 1.0, 1.0 - s.y * 2.0 / uView.y, 0.0, 1.0);
}
`;

const RING_FS = `
precision mediump float;
varying vec2 vUV;
varying float vZ;
uniform sampler2D uTex;
uniform float uFront;
uniform vec3 uTint;
uniform float uAlpha;
uniform float uBright;
void main() {
  if (uFront > 0.5) {
    if (vZ < 0.0) discard;
  } else {
    if (vZ > 0.0) discard;
  }
  vec4 t = texture2D(uTex, vec2(clamp(vUV.x, 0.002, 0.998), 0.5));
  float a = t.a * uAlpha;
  if (a < 0.004) discard;
  gl_FragColor = vec4(t.rgb * uTint * uBright, a);
}
`;

const GLOW_VS = `
attribute vec2 aCorner;
uniform vec2 uCenter;
uniform float uSize;
uniform vec2 uView;
varying vec2 vUv;
void main() {
  vec2 s = uCenter + aCorner * uSize;
  vUv = aCorner;
  gl_Position = vec4(s.x * 2.0 / uView.x - 1.0, 1.0 - s.y * 2.0 / uView.y, 0.0, 1.0);
}
`;

const GLOW_FS = `
precision mediump float;
varying vec2 vUv;
uniform vec3 uColor;
uniform float uAlpha;
uniform float uPower;
void main() {
  float d = length(vUv);
  float a = pow(max(0.0, 1.0 - d), uPower) * uAlpha;
  if (a < 0.002) discard;
  gl_FragColor = vec4(uColor * a, a);
}
`;

/**
 * Renderer for the easter-egg stage: owns three canvases, textures and meshes.
 */
export class SpaceStage {
  private skyCanvas: HTMLCanvasElement;
  private glCanvas: HTMLCanvasElement;
  private fxCanvas: HTMLCanvasElement;
  private skyCtx: CanvasRenderingContext2D;
  private fxCtx: CanvasRenderingContext2D;
  private accent: [number, number, number];
  private accent2: [number, number, number];
  private accentHex: string;
  private accent2Hex: string;

  private w = 0;
  private h = 0;
  private dpr = 1;
  private disposed = false;

  private gl: WebGLRenderingContext | null = null;
  private sphereProgram: WebGLProgram | null = null;
  private ringProgram: WebGLProgram | null = null;
  private glowProgram: WebGLProgram | null = null;
  private sphereLoc: SphereLocations | null = null;
  private ringLoc: RingLocations | null = null;
  private glowLoc: GlowLocations | null = null;
  private sphere: SphereMesh | null = null;
  private ring: RingMesh | null = null;
  private glowQuad: WebGLBuffer | null = null;
  private placeholderTex: WebGLTexture | null = null;
  private textures = new Map<string, WebGLTexture>();
  private pendingTextures = new Map<string, HTMLImageElement>();
  private texImages = new Map<string, HTMLImageElement>();
  private glReady = false;
  private glListenersAttached = false;
  /** A lost WebGL context can be composited as an opaque WHITE quad in
   *  Chromium/Electron. The canvas is hidden the moment it becomes unusable
   *  (2D fallback bodies take over on the fx canvas) and re-created fresh if
   *  the restore event does not arrive, so the stage can never flash white. */
  private glRebuildTimer: number | null = null;
  private glRebuildAttempts = 0;
  private setGlCanvasVisible(visible: boolean): void {
    this.glCanvas.classList.toggle("is-unavailable", !visible);
  }
  private clearGlRebuildTimer(): void {
    if (this.glRebuildTimer !== null) {
      window.clearTimeout(this.glRebuildTimer);
      this.glRebuildTimer = null;
    }
  }
  private handleGlUnavailable(): void {
    this.glReady = false;
    this.setGlCanvasVisible(false);
    this.scheduleGlRebuild();
  }
  private scheduleGlRebuild(): void {
    if (this.disposed || this.glRebuildTimer !== null) return;
    if (this.glRebuildAttempts >= 6) return;
    const delay = this.glRebuildAttempts === 0 ? 650 : 1800;
    this.glRebuildTimer = window.setTimeout(() => {
      this.glRebuildTimer = null;
      if (this.disposed) return;
      if (this.gl && !this.gl.isContextLost() && this.glReady && !this.glCanvas.classList.contains("is-unavailable")) return;
      this.rebuildGlCanvas();
    }, delay);
  }
  private rebuildGlCanvas(): void {
    if (this.disposed) return;
    this.glRebuildAttempts++;
    const old = this.glCanvas;
    const parent = old.parentElement;
    if (!parent) return;
    const fresh = old.cloneNode(false) as HTMLCanvasElement;
    fresh.classList.add("is-unavailable");
    try {
      old.replaceWith(fresh);
    } catch {
      return;
    }
    old.removeEventListener("webglcontextlost", this.onContextLost, false);
    old.removeEventListener("webglcontextrestored", this.onContextRestored, false);
    this.glCanvas = fresh;
    this.gl = null;
    this.resetGLState();
    fresh.width = Math.max(1, Math.round(this.w * this.dpr));
    fresh.height = Math.max(1, Math.round(this.h * this.dpr));
    fresh.addEventListener("webglcontextlost", this.onContextLost, false);
    fresh.addEventListener("webglcontextrestored", this.onContextRestored, false);
    this.initGL();
  }
  private ensureGlUsable(): boolean {
    if (!this.gl || !this.glReady) {
      this.setGlCanvasVisible(false);
      return false;
    }
    if (this.gl.isContextLost()) {
      this.handleGlUnavailable();
      return false;
    }
    return true;
  }
  private onContextLost = (event: Event): void => {
    event.preventDefault();
    this.handleGlUnavailable();
  };
  private onContextRestored = (): void => {
    if (this.disposed) return;
    this.clearGlRebuildTimer();
    this.glRebuildAttempts = 0;
    this.resetGLState();
    this.gl = null;
    this.initGL();
  };
  private fxCtxLost = false;
  private onFxContextLost = (event: Event): void => {
    event.preventDefault();
    this.fxCtxLost = true;
    this.fxCanvas.classList.add("is-unavailable");
    window.setTimeout(() => {
      if (!this.disposed) this.rebuildFxCanvas();
    }, 0);
  };
  private onFxContextRestored = (): void => {
    if (this.disposed) return;
    this.fxCtxLost = false;
    this.fxCanvas.classList.remove("is-unavailable");
  };
  private ensureFxUsable(): boolean {
    if (this.fxCtxLost) return false;
    const ctx = this.fxCtx as CanvasRenderingContext2D & { isContextLost?: () => boolean };
    if (typeof ctx.isContextLost === "function" && ctx.isContextLost()) {
      this.fxCtxLost = true;
      this.fxCanvas.classList.add("is-unavailable");
      window.setTimeout(() => {
        if (!this.disposed) this.rebuildFxCanvas();
      }, 0);
      return false;
    }
    return true;
  }
  private rebuildFxCanvas(): void {
    if (this.disposed) return;
    const old = this.fxCanvas;
    const parent = old.parentElement;
    if (!parent) {
      this.fxCtxLost = false;
      return;
    }
    const fresh = old.cloneNode(false) as HTMLCanvasElement;
    fresh.classList.remove("is-unavailable");
    try {
      old.replaceWith(fresh);
    } catch {
      return;
    }
    old.removeEventListener("contextlost", this.onFxContextLost, false);
    old.removeEventListener("contextrestored", this.onFxContextRestored, false);
    const ctx = fresh.getContext("2d");
    if (!ctx) {
      fresh.classList.add("is-unavailable");
      try { fresh.replaceWith(old); } catch { /* ignore */ }
      return;
    }
    fresh.width = Math.max(1, Math.round(this.w * this.dpr));
    fresh.height = Math.max(1, Math.round(this.h * this.dpr));
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    fresh.addEventListener("contextlost", this.onFxContextLost, false);
    fresh.addEventListener("contextrestored", this.onFxContextRestored, false);
    this.fxCanvas = fresh;
    this.fxCtx = ctx;
    this.fxCtxLost = false;
  }
  private onSkyContextLost = (event: Event): void => {
    event.preventDefault();
    this.skyCtxLost = true;
    this.skyCanvas.classList.add("is-unavailable");
    /* A 2D context that was lost with the GPU process is not always handed
       back. Swap in a fresh canvas element right away so the next frame can
       paint the sky again instead of drawing forever into a dead surface. */
    window.setTimeout(() => {
      if (!this.disposed) this.rebuildSkyCanvas();
    }, 0);
  };
  private onSkyContextRestored = (): void => {
    if (this.disposed) return;
    this.skyCtxLost = false;
    this.skyCanvas.classList.remove("is-unavailable");
    this.markSkyRepaint();
    if (!this.skyReady) this.ensureSkyLoaded();
  };
  private onPageResume = (): void => {
    if (this.disposed) return;
    this.recover();
  };
  private onVisibilityChange = (): void => {
    if (document.visibilityState === "visible") this.onPageResume();
  };
  private probeCanvas: HTMLCanvasElement;
  private probeCtx: CanvasRenderingContext2D | null;
  private onBgContextLost = (event: Event): void => {
    event.preventDefault();
    this.bgCtxLost = true;
    this.bgDirty = true;
    this.bgKey = "";
  };
  private onBgContextRestored = (): void => {
    this.bgCtxLost = false;
    this.bgDirty = true;
    this.bgKey = "";
  };
  private bgCtxLost = false;

  private skyImg: HTMLImageElement | null = null;
  private skyBitmap: ImageBitmap | null = null;
  private skyReady = false;
  private skyLoading = false;
  private skyLoadAttempt = 0;
  private skyRetryTimer: number | null = null;
  private skyWatchdog: number | null = null;
  private skyCtxLost = false;
  private voyagerImg: HTMLImageElement | null = null;
  private voyagerReady = false;
  private bgCanvas: HTMLCanvasElement;
  private bgCtx: CanvasRenderingContext2D | null = null;
  private bgDirty = true;
  private bgKey = "";
  /** Periodic cache re-seed so a dropped GPU/2D backing store can never leave
   *  the sky permanently black (the image source is re-blitted). */
  private bgRefreshAt = 0;
  private skyLayout = { ox: 0, oy: 0, dw: 1, dh: 1 };

  private glowSprite: HTMLCanvasElement;
  private nearStars: NearStar[] = [];
  private fallbackStars: NearStar[] = [];
  private asteroids: BeltDot[] = [];
  private kuiper: BeltDot[] = [];
  private warpStreaks: WarpStreak[] = [];
  private trail: TrailParticle[] = [];
  private trailAcc = 0;
  /** Ship breadcrumb trail showing how gravity bends the real trajectory.
   *  Every sample carries its own lifetime and fade profile, so long Earth
   *  loops linger smoothly while open-space cruise fades quickly, and an old
   *  segment can never brighten again after it has dissolved. Samples taken
   *  during the satellite hold carry `rel` and stay Earth-relative so repeated
   *  loops overlap into one softly heart-like silhouette. */
  private shipPath: ShipTrailPoint[] = [];
  private shipPathAcc = 0;

  constructor(
    skyCanvas: HTMLCanvasElement,
    glCanvas: HTMLCanvasElement,
    fxCanvas: HTMLCanvasElement,
    accentHex: string,
    accent2Hex: string,
  ) {
    this.skyCanvas = skyCanvas;
    this.glCanvas = glCanvas;
    this.fxCanvas = fxCanvas;
    const skyCtx = skyCanvas.getContext("2d");
    const fxCtx = fxCanvas.getContext("2d");
    if (!skyCtx) throw new Error("2d context unavailable");
    this.skyCtx = skyCtx;
    this.fxCtx = fxCtx ?? skyCtx;
    this.accentHex = accentHex;
    this.accent2Hex = accent2Hex;
    this.accent = hexToRgb01(accentHex);
    this.accent2 = hexToRgb01(accent2Hex);
    this.glowSprite = this.makeGlowSprite();
    this.bgCanvas = document.createElement("canvas");
    this.bgCtx = this.bgCanvas.getContext("2d");
    this.probeCanvas = document.createElement("canvas");
    this.probeCanvas.width = 8;
    this.probeCanvas.height = 8;
    this.probeCtx = this.probeCanvas.getContext("2d", { willReadFrequently: true });
    this.bgCanvas.addEventListener("contextlost", this.onBgContextLost, false);
    this.bgCanvas.addEventListener("contextrestored", this.onBgContextRestored, false);
    this.skyCanvas.addEventListener("contextlost", this.onSkyContextLost, false);
    this.skyCanvas.addEventListener("contextrestored", this.onSkyContextRestored, false);
    this.fxCanvas.addEventListener("contextlost", this.onFxContextLost, false);
    this.fxCanvas.addEventListener("contextrestored", this.onFxContextRestored, false);
    window.addEventListener("pageshow", this.onPageResume);
    window.addEventListener("focus", this.onPageResume);
    document.addEventListener("visibilitychange", this.onVisibilityChange);
    this.buildProceduralData();
    this.setGlCanvasVisible(false);
    this.glCanvas.addEventListener("webglcontextlost", this.onContextLost, false);
    this.glCanvas.addEventListener("webglcontextrestored", this.onContextRestored, false);
    this.glListenersAttached = true;
    this.initGL();
    this.loadSky();
    this.loadTextures();
    this.loadVoyager();
  }

  /** Re-validates every GPU-backed surface after a resume, GPU reset, or a
   *  caught frame error. Cheap when everything is healthy. */
  recover(): void {
    if (this.disposed) return;
    const skyCtx = this.skyCtx as CanvasRenderingContext2D & { isContextLost?: () => boolean };
    if (this.skyCtxLost || (typeof skyCtx.isContextLost === "function" && skyCtx.isContextLost())) {
      this.skyCtxLost = true;
      this.skyCanvas.classList.add("is-unavailable");
      this.rebuildSkyCanvas();
    } else if (this.skyCanvas.classList.contains("is-unavailable")) {
      this.skyCanvas.classList.remove("is-unavailable");
    }
    this.ensureFxUsable();
    if (!this.ensureGlUsable()) this.scheduleGlRebuild();
    if (!this.skyReady || this.skySourceIsBroken()) this.ensureSkyLoaded();
    this.markSkyRepaint();
  }

  private makeGlowSprite(): HTMLCanvasElement {
    const sprite = document.createElement("canvas");
    sprite.width = GLOW_TEX_SIZE;
    sprite.height = GLOW_TEX_SIZE;
    const c = sprite.getContext("2d");
    if (c) {
      const half = GLOW_TEX_SIZE / 2;
      const g = c.createRadialGradient(half, half, 0, half, half, half);
      g.addColorStop(0, "rgba(255,255,255,1)");
      g.addColorStop(0.22, "rgba(225,240,255,.72)");
      g.addColorStop(0.55, "rgba(170,215,255,.22)");
      g.addColorStop(1, "rgba(140,195,255,0)");
      c.fillStyle = g;
      c.fillRect(0, 0, GLOW_TEX_SIZE, GLOW_TEX_SIZE);
    }
    return sprite;
  }

  private buildProceduralData(): void {
    const rnd = mulberry32(0xa57e201d);
    for (let i = 0; i < 980; i++) {
      const a = 2.08 + Math.pow(rnd(), 0.9) * 1.26;
      this.asteroids.push({
        a,
        angle: rnd() * TAU,
        periodDays: 365.25 * Math.pow(a, 1.5),
        size: 0.32 + rnd() * 0.8,
        alpha: 0.12 + rnd() * 0.3,
      });
    }
    for (let i = 0; i < 900; i++) {
      const a = 30 + Math.pow(rnd(), 1.05) * 19.5;
      this.kuiper.push({
        a,
        angle: rnd() * TAU,
        periodDays: 365.25 * Math.pow(a, 1.5),
        size: 0.35 + rnd() * 0.75,
        alpha: 0.07 + rnd() * 0.2,
      });
    }
    const starRnd = mulberry32(0x51a7f00d);
    for (let i = 0; i < 34; i++) {
      this.nearStars.push({
        u: starRnd(),
        v: 0.14 + starRnd() * 0.72,
        size: 0.55 + Math.pow(starRnd(), 2.2) * 1.35,
        alpha: 0.2 + Math.pow(starRnd(), 1.8) * 0.55,
        phase: starRnd() * TAU,
        twinkle: 0.45 + starRnd() * 1.3,
      });
    }
    // Dense procedural field shown whenever the panorama bitmap is still
    // loading, failed, or a GPU cache eviction is being repaired — guarantees
    // the stage never degrades into an empty black rectangle.
    const fbRnd = mulberry32(0x2f6c1e5b);
    for (let i = 0; i < 540; i++) {
      const bright = Math.pow(fbRnd(), 3.1);
      this.fallbackStars.push({
        u: fbRnd(),
        v: fbRnd(),
        size: 0.42 + bright * 1.3,
        alpha: 0.16 + fbRnd() * 0.44 + bright * 0.24,
        phase: fbRnd() * TAU,
        twinkle: 0.35 + fbRnd() * 1.1,
      });
    }
    for (let i = 0; i < 90; i++) {
      this.warpStreaks.push({
        angle: Math.random() * TAU,
        offset: Math.random(),
        speed: 0.65 + Math.random() * 1.1,
        length: 0.35 + Math.random() * 0.95,
        alpha: 0.12 + Math.random() * 0.45,
        tint: Math.random() < 0.55,
      });
    }
  }

  private markSkyRepaint(): void {
    this.bgDirty = true;
    this.bgKey = "";
    this.bgRefreshAt = 0;
  }

  private isBgContextAlive(): boolean {
    if (this.bgCtxLost || !this.bgCtx) return false;
    const ctx = this.bgCtx as CanvasRenderingContext2D & { isContextLost?: () => boolean };
    if (typeof ctx.isContextLost === "function" && ctx.isContextLost()) return false;
    return true;
  }

  /** Rebuild the detached backdrop cache after a GPU process crash. */
  private rebuildBgCanvas(): void {
    if (this.disposed) return;
    const old = this.bgCanvas;
    old.removeEventListener("contextlost", this.onBgContextLost, false);
    old.removeEventListener("contextrestored", this.onBgContextRestored, false);
    const fresh = document.createElement("canvas");
    fresh.width = Math.max(1, Math.round(this.w * this.dpr));
    fresh.height = Math.max(1, Math.round(this.h * this.dpr));
    const ctx = fresh.getContext("2d");
    this.bgCanvas = fresh;
    this.bgCtx = ctx;
    this.bgCtxLost = !ctx;
    fresh.addEventListener("contextlost", this.onBgContextLost, false);
    fresh.addEventListener("contextrestored", this.onBgContextRestored, false);
    this.bgDirty = true;
    this.bgKey = "";
  }

  private clearSkyTimers(): void {
    if (this.skyRetryTimer !== null) {
      window.clearTimeout(this.skyRetryTimer);
      this.skyRetryTimer = null;
    }
    if (this.skyWatchdog !== null) {
      window.clearTimeout(this.skyWatchdog);
      this.skyWatchdog = null;
    }
  }

  /** True when the panorama source has no drawable pixels (lost/closed bitmap
   *  or an image whose decoded backing store was evicted). Tainted canvases
   *  throw on readback — treat that as healthy instead of discarding a good
   *  image. */
  private skySourceIsBroken(): boolean {
    const img = this.skyBitmap ?? this.skyImg;
    if (!img) return true;
    if (img instanceof HTMLImageElement) {
      if (!img.complete || img.naturalWidth === 0) return true;
    } else if (img.width === 0 || img.height === 0) {
      return true;
    }
    const c = this.probeCtx;
    if (!c) return false;
    try {
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.globalCompositeOperation = "source-over";
      c.globalAlpha = 1;
      c.clearRect(0, 0, 8, 8);
      c.drawImage(img, 0, 0, 8, 8);
    } catch {
      // Closed ImageBitmap / bad decode: there is nothing drawable left.
      return true;
    }
    let data: Uint8ClampedArray;
    try {
      data = c.getImageData(0, 0, 8, 8).data;
    } catch {
      // SecurityError on a tainted image (file:// builds): pixels can still
      // be drawn to screen fine, we just cannot read them back for probing.
      return false;
    }
    let peak = 0;
    let min = 255;
    for (let i = 0; i < data.length; i += 4) {
      const p = Math.max(data[i], data[i + 1], data[i + 2], data[i + 3]);
      peak = Math.max(peak, p);
      min = Math.min(min, data[i], data[i + 1], data[i + 2]);
    }
    // All-transparent/black OR a uniform white quad (a GPU-evicted bitmap can
    // decode as pure white) both mean the panorama cache is unusable.
    return peak <= 4 || min >= 225;
  }

  /** Drop or reload the panorama if its backing pixels vanished after a
   *  crash/GPU reset. */
  private repairSkySource(): void {
    if (!this.skyReady) {
      this.ensureSkyLoaded();
      return;
    }
    if (this.skyBitmap && this.skySourceIsBroken()) {
      this.skyBitmap.close();
      this.skyBitmap = null;
      this.markSkyRepaint();
    }
    const img = this.skyImg;
    if (!this.skyBitmap && (!img || img.complete === false || img.naturalWidth === 0)) {
      this.skyReady = false;
      this.ensureSkyLoaded();
      return;
    }
    if (!this.skyBitmap && img && this.skySourceIsBroken()) {
      this.skyReady = false;
      this.skyImg = null;
      this.markSkyRepaint();
      this.skyLoading = false;
      this.ensureSkyLoaded();
    }
  }

  private ensureSkyLoaded(): void {
    if (this.disposed || this.skyLoading) return;
    if (this.skyReady) {
      const img = this.skyBitmap ?? this.skyImg;
      if (img && !this.skySourceIsBroken()) return;
      this.skyReady = false;
    }
    this.loadSky();
  }

  private scheduleSkyRetry(): void {
    if (this.disposed || this.skyLoading || this.skyRetryTimer !== null) return;
    this.skyLoadAttempt++;
    const delay = Math.min(8000, 550 * Math.pow(1.55, Math.min(this.skyLoadAttempt - 1, 5)));
    this.skyRetryTimer = window.setTimeout(() => {
      this.skyRetryTimer = null;
      if (!this.disposed) this.loadSky();
    }, delay);
  }

  private rebuildSkyCanvas(): void {
    if (this.disposed) return;
    const old = this.skyCanvas;
    const parent = old.parentElement;
    if (!parent) {
      this.skyCtxLost = false;
      this.markSkyRepaint();
      return;
    }
    const fresh = old.cloneNode(false) as HTMLCanvasElement;
    fresh.classList.remove("is-unavailable");
    try {
      old.replaceWith(fresh);
    } catch {
      return;
    }
    old.removeEventListener("contextlost", this.onSkyContextLost, false);
    old.removeEventListener("contextrestored", this.onSkyContextRestored, false);
    const ctx = fresh.getContext("2d");
    if (!ctx) {
      // Extremely rare: put the old element back and try again next frame.
      try { fresh.replaceWith(old); } catch { /* ignore */ }
      return;
    }
    this.skyCanvas = fresh;
    this.skyCtx = ctx;
    fresh.addEventListener("contextlost", this.onSkyContextLost, false);
    fresh.addEventListener("contextrestored", this.onSkyContextRestored, false);
    const pxW = Math.max(1, Math.round(this.w * this.dpr));
    const pxH = Math.max(1, Math.round(this.h * this.dpr));
    fresh.width = pxW;
    fresh.height = pxH;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    this.skyCtxLost = false;
    this.markSkyRepaint();
  }

  private loadSky(): void {
    if (this.disposed || this.skyLoading) return;
    if (this.skyRetryTimer !== null) {
      window.clearTimeout(this.skyRetryTimer);
      this.skyRetryTimer = null;
    }
    this.skyLoading = true;
    const img = new Image();
    img.decoding = "async";
    let done = false;
    const clearBitmapTimer = { id: 0 };
    const fail = (): void => {
      if (done || this.disposed) return;
      done = true;
      this.skyLoading = false;
      if (this.skyWatchdog !== null) {
        window.clearTimeout(this.skyWatchdog);
        this.skyWatchdog = null;
      }
      if (clearBitmapTimer.id) window.clearTimeout(clearBitmapTimer.id);
      this.scheduleSkyRetry();
    };
    const finish = (bitmap: ImageBitmap | null): void => {
      if (this.disposed || done) {
        if (bitmap) bitmap.close();
        return;
      }
      done = true;
      this.skyLoading = false;
      this.skyLoadAttempt = 0;
      if (this.skyWatchdog !== null) {
        window.clearTimeout(this.skyWatchdog);
        this.skyWatchdog = null;
      }
      if (clearBitmapTimer.id) window.clearTimeout(clearBitmapTimer.id);
      if (this.skyBitmap && this.skyBitmap !== bitmap) this.skyBitmap.close();
      this.skyBitmap = bitmap;
      this.skyImg = img;
      this.skyReady = true;
      this.markSkyRepaint();
    };
    img.onload = () => {
      if (done || this.disposed) return;
      // Bake the panorama down to a modest immutable ImageBitmap once. If the
      // decoder hangs after a GPU crash, fall back to the decoded <img> after
      // a short grace period instead of waiting forever.
      if (typeof createImageBitmap === "function") {
        let bitmapSettled = false;
        clearBitmapTimer.id = window.setTimeout(() => {
          if (bitmapSettled || done) return;
          bitmapSettled = true;
          finish(null);
        }, 1400);
        try {
          createImageBitmap(img, { resizeWidth: 1536, resizeHeight: 768, resizeQuality: "medium" })
            .then((bitmap) => {
              if (bitmapSettled || done || this.disposed) {
                bitmap.close();
                return;
              }
              bitmapSettled = true;
              finish(bitmap);
            })
            .catch(() => {
              if (bitmapSettled) return;
              bitmapSettled = true;
              finish(null);
            });
          return;
        } catch {
          /* fall through to the plain image */
        }
      }
      finish(null);
    };
    img.onerror = () => fail();
    // Watchdog: a crash-restored renderer can leave an image request pending
    // without ever firing load/error. Retry with backoff until it succeeds.
    this.skyWatchdog = window.setTimeout(() => {
      this.skyWatchdog = null;
      if (!done) {
        try { img.src = ""; } catch { /* ignore */ }
        fail();
      }
    }, 6000);
    img.src = SKY_URL;
    if (!this.skyReady || !this.skyImg) this.skyImg = img;
  }

  /** Decodes the real NASA Voyager render used for the probe billboard. */
  private loadVoyager(): void {
    const img = new Image();
    img.decoding = "async";
    img.onload = () => {
      if (this.disposed) return;
      this.voyagerReady = true;
    };
    img.onerror = () => {
      this.voyagerReady = false;
    };
    img.src = VOYAGER_URL;
    this.voyagerImg = img;
  }

  private loadTextures(): void {
    for (const [key, file] of Object.entries(TEX_FILES)) {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => {
        if (this.disposed) return;
        this.texImages.set(key, img);
        if (!this.gl || !this.glReady) {
          this.pendingTextures.set(key, img);
          return;
        }
        this.uploadTexture(key, img);
      };
      img.onerror = () => {
        /* placeholder tint remains */
      };
      img.src = `assets/space/${file}`;
    }
  }

  private uploadTexture(key: string, img: HTMLImageElement): void {
    const gl = this.gl;
    if (!gl) return;
    const old = this.textures.get(key);
    if (old) gl.deleteTexture(old);
    const tex = gl.createTexture();
    if (!tex) return;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.generateMipmap(gl.TEXTURE_2D);
    this.textures.set(key, tex);
  }

  private initGL(): void {
    let gl: WebGLRenderingContext | null = null;
    try {
      // Antialiasing is off: at DPR 2 the MSAA buffers cost a lot of memory and
      // bandwidth for very little gain on tiny spheres (edges are already
      // supersampled). "default" avoids GPU switching / context-loss issues.
      gl = this.glCanvas.getContext("webgl", {
        alpha: true,
        antialias: false,
        depth: false,
        stencil: false,
        premultipliedAlpha: true,
        preserveDrawingBuffer: false,
        powerPreference: "default",
      }) as WebGLRenderingContext | null;
    } catch {
      gl = null;
    }
    if (!gl || gl.isContextLost()) {
      this.glReady = false;
      this.setGlCanvasVisible(false);
      this.scheduleGlRebuild();
      return;
    }
    this.gl = gl;

    this.sphereProgram = linkProgram(gl, SPHERE_VS, SPHERE_FS);
    this.ringProgram = linkProgram(gl, RING_VS, RING_FS);
    this.glowProgram = linkProgram(gl, GLOW_VS, GLOW_FS);
    if (!this.sphereProgram || !this.ringProgram || !this.glowProgram) {
      this.disposeGL();
      this.setGlCanvasVisible(false);
      this.scheduleGlRebuild();
      return;
    }

    this.sphereLoc = {
      aPos: gl.getAttribLocation(this.sphereProgram, "aPos"),
      aNor: gl.getAttribLocation(this.sphereProgram, "aNor"),
      aUV: gl.getAttribLocation(this.sphereProgram, "aUV"),
      uModel: gl.getUniformLocation(this.sphereProgram, "uModel"),
      uCenter: gl.getUniformLocation(this.sphereProgram, "uCenter"),
      uRadius: gl.getUniformLocation(this.sphereProgram, "uRadius"),
      uView: gl.getUniformLocation(this.sphereProgram, "uView"),
      uTex: gl.getUniformLocation(this.sphereProgram, "uTex"),
      uLight: gl.getUniformLocation(this.sphereProgram, "uLight"),
      uTint: gl.getUniformLocation(this.sphereProgram, "uTint"),
      uAtmo: gl.getUniformLocation(this.sphereProgram, "uAtmo"),
      uRim: gl.getUniformLocation(this.sphereProgram, "uRim"),
      uEmissive: gl.getUniformLocation(this.sphereProgram, "uEmissive"),
      uCloud: gl.getUniformLocation(this.sphereProgram, "uCloud"),
      uAlpha: gl.getUniformLocation(this.sphereProgram, "uAlpha"),
      uExposure: gl.getUniformLocation(this.sphereProgram, "uExposure"),
      uSpinGlow: gl.getUniformLocation(this.sphereProgram, "uSpinGlow"),
    };
    this.ringLoc = {
      aPos: gl.getAttribLocation(this.ringProgram, "aPos"),
      aUV: gl.getAttribLocation(this.ringProgram, "aUV"),
      uModel: gl.getUniformLocation(this.ringProgram, "uModel"),
      uCenter: gl.getUniformLocation(this.ringProgram, "uCenter"),
      uRadius: gl.getUniformLocation(this.ringProgram, "uRadius"),
      uInner: gl.getUniformLocation(this.ringProgram, "uInner"),
      uOuter: gl.getUniformLocation(this.ringProgram, "uOuter"),
      uView: gl.getUniformLocation(this.ringProgram, "uView"),
      uTex: gl.getUniformLocation(this.ringProgram, "uTex"),
      uFront: gl.getUniformLocation(this.ringProgram, "uFront"),
      uTint: gl.getUniformLocation(this.ringProgram, "uTint"),
      uAlpha: gl.getUniformLocation(this.ringProgram, "uAlpha"),
      uBright: gl.getUniformLocation(this.ringProgram, "uBright"),
    };
    this.glowLoc = {
      aCorner: gl.getAttribLocation(this.glowProgram, "aCorner"),
      uCenter: gl.getUniformLocation(this.glowProgram, "uCenter"),
      uSize: gl.getUniformLocation(this.glowProgram, "uSize"),
      uView: gl.getUniformLocation(this.glowProgram, "uView"),
      uColor: gl.getUniformLocation(this.glowProgram, "uColor"),
      uAlpha: gl.getUniformLocation(this.glowProgram, "uAlpha"),
      uPower: gl.getUniformLocation(this.glowProgram, "uPower"),
    };
    this.sphere = this.createSphereMesh(gl, 26, 44);
    this.ring = this.createRingMesh(gl, 160);
    this.glowQuad = this.createQuadBuffer(gl, [
      -1, -1, 1, -1, -1, 1, 1, 1,
    ]);

    const placeholder = gl.createTexture();
    if (placeholder) {
      gl.bindTexture(gl.TEXTURE_2D, placeholder);
      gl.texImage2D(
        gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE,
        new Uint8Array([255, 255, 255, 255]),
      );
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      this.placeholderTex = placeholder;
    }

    gl.disable(gl.DEPTH_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, 0);
    gl.viewport(0, 0, this.glCanvas.width, this.glCanvas.height);
    this.glReady = true;
    this.glRebuildAttempts = 0;
    this.setGlCanvasVisible(true);

    for (const [key, img] of this.pendingTextures) {
      this.uploadTexture(key, img);
    }
    this.pendingTextures.clear();
    // After a context restore the images are already decoded but their GPU
    // textures are gone — re-upload everything we have cached.
    for (const [key, img] of this.texImages) {
      if (!this.textures.has(key)) this.uploadTexture(key, img);
    }
  }

  /** Drops JS-side GL handles after a lost context (nothing left to delete). */
  private resetGLState(): void {
    this.textures.clear();
    this.placeholderTex = null;
    this.sphere = null;
    this.ring = null;
    this.glowQuad = null;
    this.sphereProgram = null;
    this.ringProgram = null;
    this.glowProgram = null;
    this.sphereLoc = null;
    this.ringLoc = null;
    this.glowLoc = null;
    this.glReady = false;
  }

  private disposeGL(): void {
    const gl = this.gl;
    if (gl && !gl.isContextLost()) {
      for (const tex of this.textures.values()) gl.deleteTexture(tex);
      if (this.placeholderTex) gl.deleteTexture(this.placeholderTex);
      if (this.sphere) {
        gl.deleteBuffer(this.sphere.buffer);
        gl.deleteBuffer(this.sphere.indexBuffer);
      }
      if (this.ring) {
        gl.deleteBuffer(this.ring.buffer);
        gl.deleteBuffer(this.ring.indexBuffer);
      }
      if (this.glowQuad) gl.deleteBuffer(this.glowQuad);
      for (const p of [this.sphereProgram, this.ringProgram, this.glowProgram]) {
        if (p) gl.deleteProgram(p);
      }
    }
    this.resetGLState();
  }

  private createQuadBuffer(gl: WebGLRenderingContext, verts: number[]): WebGLBuffer | null {
    const buffer = gl.createBuffer();
    if (!buffer) return null;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
    return buffer;
  }

  private createSphereMesh(gl: WebGLRenderingContext, latSeg: number, lonSeg: number): SphereMesh | null {
    const verts: number[] = [];
    const indices: number[] = [];
    for (let i = 0; i <= latSeg; i++) {
      const lat = Math.PI / 2 - (i / latSeg) * Math.PI;
      const cosLat = Math.cos(lat);
      const sinLat = Math.sin(lat);
      for (let j = 0; j <= lonSeg; j++) {
        const lon = (j / lonSeg) * TAU;
        const x = cosLat * Math.cos(lon);
        const y = -sinLat;
        const z = cosLat * Math.sin(lon);
        const u = 1 - j / lonSeg;
        const v = i / latSeg;
        verts.push(x, y, z, x, y, z, u, v);
      }
    }
    for (let i = 0; i < latSeg; i++) {
      for (let j = 0; j < lonSeg; j++) {
        const a = i * (lonSeg + 1) + j;
        const b = (i + 1) * (lonSeg + 1) + j;
        const c = i * (lonSeg + 1) + j + 1;
        const d = (i + 1) * (lonSeg + 1) + j + 1;
        indices.push(a, c, b, c, d, b);
      }
    }
    const buffer = gl.createBuffer();
    const indexBuffer = gl.createBuffer();
    if (!buffer || !indexBuffer) return null;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
    return { buffer, indexBuffer, count: indices.length, stride: 8 * 4 };
  }

  private createRingMesh(gl: WebGLRenderingContext, segments: number): RingMesh | null {
    const verts: number[] = [];
    const indices: number[] = [];
    for (let i = 0; i <= segments; i++) {
      const a = (i / segments) * TAU;
      const x = Math.cos(a);
      const z = Math.sin(a);
      verts.push(x, 0, z, 0, 0.5);
      verts.push(x, 0, z, 1, 0.5);
    }
    for (let i = 0; i < segments; i++) {
      const a = i * 2;
      const b = a + 1;
      const c = a + 2;
      const d = a + 3;
      indices.push(a, c, b, b, c, d);
    }
    const buffer = gl.createBuffer();
    const indexBuffer = gl.createBuffer();
    if (!buffer || !indexBuffer) return null;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
    return { buffer, indexBuffer, count: indices.length };
  }

  resize(width: number, height: number, dpr: number): void {
    const pxW = Math.max(1, Math.round(width * dpr));
    const pxH = Math.max(1, Math.round(height * dpr));
    if (this.w === width && this.h === height && this.dpr === dpr
      && this.skyCanvas.width === pxW && this.skyCanvas.height === pxH) {
      return;
    }
    this.w = width;
    this.h = height;
    this.dpr = dpr;
    if (this.skyCanvas.width !== pxW || this.skyCanvas.height !== pxH) {
      this.skyCanvas.width = pxW;
      this.skyCanvas.height = pxH;
    }
    if (this.fxCanvas.width !== pxW || this.fxCanvas.height !== pxH) {
      this.fxCanvas.width = pxW;
      this.fxCanvas.height = pxH;
    }
    if (this.glCanvas.width !== pxW || this.glCanvas.height !== pxH) {
      this.glCanvas.width = pxW;
      this.glCanvas.height = pxH;
      if (this.gl && !this.gl.isContextLost()) this.gl.viewport(0, 0, pxW, pxH);
    }
    if (!this.skyCtxLost) {
      try { this.skyCtx.setTransform(dpr, 0, 0, dpr, 0, 0); } catch { /* lost context rebuilt next frame */ }
    }
    if (!this.fxCtxLost) {
      try { this.fxCtx.setTransform(dpr, 0, 0, dpr, 0, 0); } catch { /* lost context rebuilt next frame */ }
    }
    this.bgCanvas.width = pxW;
    this.bgCanvas.height = pxH;
    this.bgDirty = true;
    this.bgKey = "";
    this.bgRefreshAt = 0;
  }

  dispose(): void {
    this.disposed = true;
    if (this.glListenersAttached) {
      this.glCanvas.removeEventListener("webglcontextlost", this.onContextLost, false);
      this.glCanvas.removeEventListener("webglcontextrestored", this.onContextRestored, false);
      this.glListenersAttached = false;
    }
    this.bgCanvas.removeEventListener("contextlost", this.onBgContextLost, false);
    this.bgCanvas.removeEventListener("contextrestored", this.onBgContextRestored, false);
    this.skyCanvas.removeEventListener("contextlost", this.onSkyContextLost, false);
    this.skyCanvas.removeEventListener("contextrestored", this.onSkyContextRestored, false);
    this.fxCanvas.removeEventListener("contextlost", this.onFxContextLost, false);
    this.fxCanvas.removeEventListener("contextrestored", this.onFxContextRestored, false);
    window.removeEventListener("pageshow", this.onPageResume);
    window.removeEventListener("focus", this.onPageResume);
    document.removeEventListener("visibilitychange", this.onVisibilityChange);
    this.clearSkyTimers();
    this.clearGlRebuildTimer();
    this.skyLoading = false;
    this.disposeGL();
    this.gl = null;
    this.skyImg = null;
    if (this.skyBitmap) {
      this.skyBitmap.close();
      this.skyBitmap = null;
    }
    this.skyReady = false;
    this.voyagerImg = null;
    this.voyagerReady = false;
    this.texImages.clear();
    this.pendingTextures.clear();
    this.trail = [];
    this.shipPath = [];
    this.shipPathAcc = 0;
  }

  /** Hot-swap the accent palette when the app theme/skin changes. */
  setAccent(accentHex: string, accent2Hex: string): void {
    this.accentHex = accentHex;
    this.accent2Hex = accent2Hex;
    this.accent = hexToRgb01(accentHex);
    this.accent2 = hexToRgb01(accent2Hex);
  }

  /** Clears the ship breadcrumb trail (used after a teleport or reset so an
   *  old route never bridges across the map). */
  resetShipPath(): void {
    this.shipPath.length = 0;
    this.shipPathAcc = 0;
  }

  render(f: SpaceFrame): void {
    if (this.disposed || this.w < 2 || this.h < 2) return;
    const badgeMode = f.phase === "badge";
    this.drawSky(f, badgeMode);
    const skyOk = !this.skyCtxLost;
    if (skyOk) this.updateShipPath(f);
    const fxOk = this.ensureFxUsable();
    if (badgeMode) {
      if (fxOk) this.clearFx();
      if (this.ensureGlUsable()) this.clearGL();
      return;
    }
    const proj = makeProjector(f, this.w, this.h);
    if (skyOk) {
      this.drawBelts(f, proj);
      this.drawOrbits(f, proj);
      this.drawShipPath(f, proj);
      this.drawForecast(f, proj);
      this.drawHalleyTail(f, proj);
      this.drawEffects(f, proj);
    }
    const drewGL = this.drawGL(f, proj);
    if (fxOk) {
      this.clearFx();
      if (!drewGL) {
        this.drawFallbackBodies(f, proj);
      } else {
        this.drawTinyDots(f, proj);
      }
      this.drawProbes(f, proj);
      this.drawTargetAndLabels(f, proj);
      this.drawShipSprite(f, proj.angleOf(Math.cos(f.ship.angle), Math.sin(f.ship.angle)), proj);
      if (f.phase === "launching") this.drawWarp(f);
      else this.drawControl(f);
    }
  }

  /** Dashed real-time forecast ahead of the ship. It is computed by the flight
   *  layer with the shared gravity field and current thrust, so it changes
   *  immediately when the input changes instead of being a canned ellipse. */
  private drawForecast(f: SpaceFrame, proj: Projector): void {
    if (f.phase !== "playing" || f.forecast.length < 2) return;
    const c = this.skyCtx;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    c.save();
    c.lineJoin = "round";
    c.lineCap = "round";
    c.setLineDash([3, 5]);
    c.lineDashOffset = -((f.now / 1000) * 7) % 8;
    c.strokeStyle = rgbaFromHex(this.accentHex, 0.5);
    c.lineWidth = 1.15;
    c.beginPath();
    for (let i = 0; i < f.forecast.length; i++) {
      const p = f.forecast[i];
      proj.a(p.x, p.y, pt);
      if (i === 0) c.moveTo(pt.x, pt.y);
      else c.lineTo(pt.x, pt.y);
    }
    c.stroke();
    c.restore();
  }

  private updateShipPath(f: SpaceFrame): void {
    if (f.phase !== "playing" || f.calm) {
      this.shipPath.length = 0;
      this.shipPathAcc = 0;
      return;
    }
    const earth = f.bodies.find((b) => b.id === "earth");
    const dEarth = earth ? Math.hypot(f.ship.x - earth.wx, f.ship.y - earth.wy) : Infinity;
    const nearEarth = f.homeOrbit || dEarth <= 36;
    // Retire samples using the lifetime they were born with. Tying expiry to a
    // live "near Earth" test used to change every old point's lifetime at once
    // and briefly bring faded trail segments back from the dead.
    while (this.shipPath.length > 0 && f.now - this.shipPath[0].t >= this.shipPath[0].life) {
      this.shipPath.shift();
    }
    this.shipPathAcc += f.dt;
    const last = this.shipPath[this.shipPath.length - 1];
    if (last) {
      // Compare in one frame: a hold point is Earth-relative, an approach
      // point is world-space, and the hand-off between them must not look
      // like a teleport when Earth has moved.
      const lastWx = last.rel && earth ? earth.wx + last.x : last.x;
      const lastWy = last.rel && earth ? earth.wy + last.y : last.y;
      const jump = Math.hypot(f.ship.x - lastWx, f.ship.y - lastWy);
      if (jump > 260) {
        this.shipPath.length = 0;
        this.shipPathAcc = 0;
      } else if (this.shipPathAcc < (nearEarth ? 0.05 : 0.075)) {
        return;
      }
    }
    this.shipPathAcc = 0;
    const life = nearEarth ? 22000 : 7000;
    if (f.homeOrbit && earth) {
      this.shipPath.push({
        x: f.ship.x - earth.wx,
        y: f.ship.y - earth.wy,
        t: f.now,
        life,
        near: nearEarth,
        rel: true,
      });
    } else {
      this.shipPath.push({ x: f.ship.x, y: f.ship.y, t: f.now, life, near: nearEarth });
    }
    const cap = nearEarth ? 480 : 140;
    if (this.shipPath.length > cap) this.shipPath.splice(0, this.shipPath.length - cap);
  }

  /** Draws the breadcrumb segment by segment. Each segment inherits the fade
   *  curve of its older endpoint, which reaches exactly zero at the same
   *  instant that endpoint is retired — no banding, no popping, no ghost
   *  segments. */
  private drawShipPath(f: SpaceFrame, proj: Projector): void {
    const n = this.shipPath.length;
    if (n < 2) return;
    const c = this.skyCtx;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    const earth = f.bodies.find((b) => b.id === "earth");
    const project = (p: { x: number; y: number; rel?: boolean }): ScreenPoint => {
      const wx = p.rel && earth ? earth.wx + p.x : p.x;
      const wy = p.rel && earth ? earth.wy + p.y : p.y;
      return proj.a(wx, wy, pt);
    };
    c.save();
    c.lineJoin = "round";
    c.lineCap = "round";
    c.strokeStyle = this.accent2Hex;
    let hasPrev = false;
    let prevX = 0;
    let prevY = 0;
    let prevPoint: ShipTrailPoint | null = null;
    for (let i = 0; i < n; i++) {
      const p = this.shipPath[i];
      if (f.now - p.t >= p.life) {
        hasPrev = false;
        prevPoint = null;
        continue;
      }
      const cur = project(p);
      if (hasPrev && prevPoint) {
        const age = clamp((f.now - prevPoint.t) / prevPoint.life, 0, 1);
        const fade = Math.pow(1 - age, prevPoint.near ? 1.45 : 1.65);
        const alpha = (prevPoint.near ? 0.72 : 0.46) * fade;
        if (alpha > 0.004) {
          c.globalAlpha = alpha;
          c.lineWidth = (prevPoint.near ? 1.75 : 1.15) * (0.78 + 0.22 * (1 - age));
          c.beginPath();
          c.moveTo(prevX, prevY);
          c.lineTo(cur.x, cur.y);
          c.stroke();
        }
      }
      prevX = cur.x;
      prevY = cur.y;
      hasPrev = true;
      prevPoint = p;
    }
    c.restore();
  }

  /** Paints the static Milky Way backdrop, but only when its framing changes.
   *  Returns true only when real pixels were written into the cache canvas. */
  private paintSkyBg(f: SpaceFrame, badgeMode: boolean, zf: number, px: number, py: number, driftX: number, driftY: number): boolean {
    if (!this.isBgContextAlive() || !this.bgCtx) {
      this.rebuildBgCanvas();
      if (!this.isBgContextAlive()) return false;
    }
    const b = this.bgCtx;
    const img = this.skyBitmap ?? this.skyImg;
    if (!b || !img) return false;
    const iw = img instanceof HTMLImageElement ? img.naturalWidth : img.width;
    const ih = img instanceof HTMLImageElement ? img.naturalHeight : img.height;
    if (!iw || !ih) return false;
    if (img instanceof HTMLImageElement && (!img.complete || img.naturalWidth === 0)) return false;
    b.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    b.globalCompositeOperation = "source-over";
    b.globalAlpha = 1;
    b.fillStyle = "#02030a";
    b.fillRect(0, 0, this.w, this.h);
    const cover = Math.max(this.w / iw, this.h / ih);
    const scale = cover * 1.22 * zf;
    const dw = iw * scale;
    const dh = ih * scale;
    let ox = this.w - dw * 0.57 - px + driftX;
    let oy = this.h / 2 - dh / 2 - py + driftY;
    if (dh >= this.h) oy = clamp(oy, this.h - dh, 0);
    else oy = (this.h - dh) / 2;
    this.skyLayout = { ox, oy, dw, dh };
    b.imageSmoothingEnabled = true;
    b.imageSmoothingQuality = "medium";
    // The panorama is deliberately dim: HUD, orbits and planets stay readable.
    b.globalAlpha = 0.72;
    const x0 = mod(ox, dw) - dw;
    try {
      for (let x = x0; x < this.w + 1; x += dw) {
        b.drawImage(img, x, oy, dw, dh);
      }
    } catch {
      if (this.skyBitmap === img) {
        this.skyBitmap.close();
        this.skyBitmap = null;
      }
      const fallbackImg = this.skyImg;
      this.skyReady = !!fallbackImg && fallbackImg.complete && fallbackImg.naturalWidth > 0;
      this.bgDirty = true;
      this.bgKey = "";
      if (!this.skyReady) this.ensureSkyLoaded();
      return false;
    }
    b.globalAlpha = 1;
    b.fillStyle = badgeMode ? "rgba(2, 4, 10, 0.42)" : "rgba(2, 4, 10, 0.52)";
    b.fillRect(0, 0, this.w, this.h);
    this.bgDirty = false;
    return true;
  }

  /** Procedural starfield used while the panorama is unavailable or being
   *  restored: parallax, zoom-aware drift and twinkle, no image dependency. */
  private paintFallbackSky(f: SpaceFrame, badgeMode: boolean, px: number, py: number, driftX: number, driftY: number): void {
    const c = this.skyCtx;
    const g = c.createLinearGradient(0, 0, this.w, this.h);
    g.addColorStop(0, "#03040b");
    g.addColorStop(0.5, "#070b18");
    g.addColorStop(1, "#02040a");
    c.fillStyle = g;
    c.fillRect(0, 0, this.w, this.h);
    // Quiet galactic band so the emergency sky still reads as deep space, not
    // a flat black rectangle, while the panorama is being restored.
    c.save();
    c.translate(this.w * 0.52, this.h * 0.5);
    c.rotate(-0.44);
    const band = c.createLinearGradient(0, -this.h * 0.3, 0, this.h * 0.3);
    band.addColorStop(0, "rgba(44,58,104,0)");
    band.addColorStop(0.32, "rgba(56,70,118,0.16)");
    band.addColorStop(0.5, "rgba(196,190,176,0.13)");
    band.addColorStop(0.68, "rgba(56,70,118,0.16)");
    band.addColorStop(1, "rgba(44,58,104,0)");
    c.fillStyle = band;
    c.fillRect(-this.w * 1.2, -this.h * 0.3, this.w * 2.4, this.h * 0.6);
    const core = c.createRadialGradient(0, 0, 0, 0, 0, this.w * 0.38);
    core.addColorStop(0, "rgba(236,228,210,0.14)");
    core.addColorStop(0.42, "rgba(136,150,194,0.07)");
    core.addColorStop(1, "rgba(0,0,0,0)");
    c.fillStyle = core;
    c.fillRect(-this.w * 1.2, -this.h, this.w * 2.4, this.h * 2);
    c.restore();
    const t = f.now / 1000;
    const shiftX = px * 0.55 + (badgeMode ? driftX * 0.4 : 0);
    const shiftY = py * 0.55 + (badgeMode ? driftY * 0.4 : 0);
    for (const star of this.fallbackStars) {
      const x = mod(star.u * this.w + shiftX, this.w);
      const y = mod(star.v * this.h + shiftY, this.h);
      const tw = f.calm ? 1 : 0.76 + 0.24 * Math.sin(t * star.twinkle + star.phase);
      const alpha = Math.min(1, star.alpha * tw);
      c.fillStyle = `rgba(226,236,255,${alpha.toFixed(3)})`;
      c.beginPath();
      c.arc(x, y, Math.max(0.4, star.size * 0.62), 0, TAU);
      c.fill();
      if (star.size > 1.4) {
        c.save();
        c.globalCompositeOperation = "lighter";
        c.globalAlpha = alpha * 0.22;
        c.drawImage(this.glowSprite, x - 7, y - 7, 14, 14);
        c.restore();
      }
    }
  }

  private drawSky(f: SpaceFrame, badgeMode: boolean): void {
    const c = this.skyCtx;
    const lostFn = (c as CanvasRenderingContext2D & { isContextLost?: () => boolean }).isContextLost;
    if (this.skyCtxLost || (typeof lostFn === "function" && lostFn.call(c))) {
      this.rebuildSkyCanvas();
      return;
    }
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    c.globalCompositeOperation = "source-over";
    c.globalAlpha = 1;

    const zRatio = badgeMode ? 1 : Math.pow(f.zoom / SKY_ZOOM_REF, 0.3);
    const zf = badgeMode ? 1 : clamp(zRatio, 0.9, 1.62);
    const parallaxScale = badgeMode ? 1 : 0.74 + 0.36 * zf;
    const px = f.parallaxX * (badgeMode ? 66 : 40) * parallaxScale;
    const py = f.parallaxY * (badgeMode ? 38 : 24) * parallaxScale;
    const driftX = badgeMode ? (f.calm ? 0 : (f.now / 1000) * 5.2) : -f.ship.x * 0.018;
    const driftY = badgeMode ? 0 : -f.ship.y * 0.018;

    // Re-seed the cached backdrop every ~2 s as a safety net against 2D
    // canvas backing-store eviction on Windows GPU pressure.
    if (this.bgRefreshAt === 0 || f.now >= this.bgRefreshAt) {
      this.bgDirty = true;
      this.bgRefreshAt = f.now + 2000;
      this.repairSkySource();
    }

    const img = this.skyBitmap ?? this.skyImg;
    const hasImg = img !== null && (img instanceof HTMLImageElement
      ? img.complete && img.naturalWidth > 0
      : img.width > 0 && img.height > 0);
    if (this.skyReady && hasImg && img) {
      // The expensive part (rescaling the panorama) only reruns when the
      // framing actually moved by a visible amount; every other frame simply
      // blits the cached backdrop 1:1 and draws the cheap dynamic layers.
      if (!this.isBgContextAlive()) {
        this.rebuildBgCanvas();
        this.bgDirty = true;
        this.bgKey = "";
      }
      const key = `${badgeMode ? 1 : 0}|${Math.round(zf * 500)}|${Math.round(px * 2)}|${Math.round(py * 2)}|${Math.round(driftX)}|${Math.round(driftY)}`;
      if (this.bgDirty || key !== this.bgKey) {
        const painted = this.paintSkyBg(f, badgeMode, zf, px, py, driftX, driftY);
        this.bgKey = painted ? key : "";
      }
      if (!this.bgDirty) {
        c.setTransform(1, 0, 0, 1, 0, 0);
        c.drawImage(this.bgCanvas, 0, 0);
        c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

        // A few twinkling foreground star glints anchored to the panorama, so
        // they parallax and scale exactly with the Milky Way image.
        const { ox, oy, dw, dh } = this.skyLayout;
        const t = f.now / 1000;
        for (const star of this.nearStars) {
          const sx = mod(ox + star.u * dw, dw);
          const drawX = sx < 0 ? sx + dw : sx;
          if (drawX < -8 || drawX > this.w + 8) continue;
          for (const shift of [0, -dw, dw]) {
            const x = drawX + shift;
            if (x < -8 || x > this.w + 8) continue;
            const sy = oy + star.v * dh;
            if (sy < -8 || sy > this.h + 8) continue;
            const tw = f.calm ? 1 : 0.74 + 0.26 * Math.sin(t * star.twinkle + star.phase);
            const alpha = Math.min(1, star.alpha * tw * (1 + f.holdP * 0.2));
            c.fillStyle = `rgba(232,240,255,${alpha})`;
            c.beginPath();
            c.arc(x, sy, Math.max(0.45, star.size * 0.55), 0, TAU);
            c.fill();
            if (star.size > 1.25) {
              c.save();
              c.globalCompositeOperation = "lighter";
              c.globalAlpha = alpha * 0.35;
              c.drawImage(this.glowSprite, x - 9, sy - 9, 18, 18);
              c.restore();
            }
          }
        }
        return;
      }
    }
    this.paintFallbackSky(f, badgeMode, px, py, driftX, driftY);
  }

  private drawBelts(f: SpaceFrame, proj: Projector): void {
    const c = this.skyCtx;
    const zoom = f.zoom;
    const viewR = Math.hypot(this.w, this.h) / 2 / zoom;
    const shipToSun = Math.hypot(f.ship.x, f.ship.y);
    if (Math.abs(shipToSun - 2.7 * 60) < viewR + 1.5 * 60 + 80) {
      for (const dot of this.asteroids) {
        const ang = dot.angle + (TAU * f.simDays * ASTEROID_BELT_TIME_SCALE) / dot.periodDays;
        const r = dot.a * 60;
        const wx = Math.cos(ang) * r;
        const wy = Math.sin(ang) * r;
        const x = proj.x(wx, wy);
        if (x < -2 || x > this.w + 2) continue;
        const y = proj.y(wx, wy);
        if (y < -2 || y > this.h + 2) continue;
        const size = clamp(dot.size * Math.max(zoom, 0.45), 0.55, 2.2);
        c.fillStyle = `rgba(196, 204, 220, ${dot.alpha})`;
        c.fillRect(x, y, size, size);
      }
    }
    if (Math.abs(shipToSun - 39 * 60) < viewR + 13 * 60 + 80) {
      for (const dot of this.kuiper) {
        const ang = dot.angle + (TAU * f.simDays * KUIPER_BELT_TIME_SCALE) / dot.periodDays;
        const r = dot.a * 60;
        const wx = Math.cos(ang) * r;
        const wy = Math.sin(ang) * r;
        const x = proj.x(wx, wy);
        if (x < -2 || x > this.w + 2) continue;
        const y = proj.y(wx, wy);
        if (y < -2 || y > this.h + 2) continue;
        const size = clamp(dot.size * Math.max(zoom, 0.45), 0.5, 1.8);
        c.fillStyle = `rgba(160, 196, 228, ${dot.alpha})`;
        c.fillRect(x, y, size, size);
      }
    }
  }

  private drawOrbits(f: SpaceFrame, proj: Projector): void {
    const c = this.skyCtx;
    const zoom = f.zoom;
    const halfDiag = Math.hypot(this.w, this.h) / 2;
    const SAMPLES = 96;
    const MOON_SAMPLES = 56;
    for (const body of f.bodies) {
      if (body.id === "sun" || body.id === "voyager1") continue;
      const selected = body.id === f.targetId;
      if (body.parent) {
        const parent = f.bodies.find((b) => b.id === body.parent);
        if (!parent) continue;
        const orbitPx = body.moonOrbitPx ?? 7.5;
        const er = orbitPx * zoom;
        if (er < 2) continue;
        const cx = proj.x(parent.wx, parent.wy);
        const cy = proj.y(parent.wx, parent.wy);
        const cull = er * 1.15 + 40;
        if (cx < -cull || cx > this.w + cull || cy < -cull || cy > this.h + cull) continue;
        c.strokeStyle = selected
          ? rgbaFromHex(this.accent2Hex, 0.5)
          : body.discovered
            ? rgbaFromHex(body.color, 0.2)
            : "rgba(180, 205, 250, .10)";
        c.lineWidth = selected ? 1.1 : 1;
        c.beginPath();
        for (let i = 0; i <= MOON_SAMPLES; i++) {
          // Only the far/near half is visible: draw the circle in segments so the
          // hidden portion disappears behind the parent instead of floating over it.
          const a = (i / MOON_SAMPLES) * TAU;
          const wx = parent.wx + Math.cos(a) * orbitPx;
          const wy = parent.wy + Math.sin(a) * orbitPx;
          const x = proj.x(wx, wy);
          const y = proj.y(wx, wy);
          if (i === 0) c.moveTo(x, y);
          else c.lineTo(x, y);
        }
        c.stroke();
        continue;
      }
      // Heliocentric ellipse sampled in eccentric-anomaly space so the
      // projected path stays exact under any yaw/pitch.
      const peri = body.peri * DEG;
      const cosP = Math.cos(peri);
      const sinP = Math.sin(peri);
      const aPx = body.aAU * 60;
      const bPx = aPx * Math.sqrt(Math.max(0, 1 - body.e * body.e));
      const cxW = -aPx * body.e * cosP;
      const cyW = -aPx * body.e * sinP;
      const cx = proj.x(cxW, cyW);
      const cy = proj.y(cxW, cyW);
      const aPxZoom = aPx * zoom;
      const dist = Math.hypot(cx - this.w / 2, cy - this.h / 2);
      if (Math.abs(dist - aPxZoom) > halfDiag + aPxZoom * body.e + 60) continue;
      if (body.e < 0.6 && aPxZoom - dist > halfDiag + 60) continue;
      c.beginPath();
      for (let i = 0; i <= SAMPLES; i++) {
        const E = (i / SAMPLES) * TAU;
        const xp = aPx * (Math.cos(E) - body.e);
        const yp = bPx * Math.sin(E);
        const wx = xp * cosP - yp * sinP;
        const wy = xp * sinP + yp * cosP;
        const x = proj.x(wx, wy);
        const y = proj.y(wx, wy);
        if (i === 0) c.moveTo(x, y);
        else c.lineTo(x, y);
      }
      if (selected) {
        c.strokeStyle = rgbaFromHex(this.accent2Hex, 0.42);
        c.lineWidth = 1.2;
      } else if (body.discovered) {
        c.strokeStyle = rgbaFromHex(body.color, 0.2);
        c.lineWidth = 1;
      } else {
        c.strokeStyle = "rgba(150, 178, 235, .09)";
        c.lineWidth = 1;
      }
      c.stroke();
    }
  }

  private drawHalleyTail(f: SpaceFrame, proj: Projector): void {
    const c = this.skyCtx;
    const body = f.bodies.find((b) => b.id === "halley");
    if (!body) return;
    const x = proj.x(body.wx, body.wy);
    const y = proj.y(body.wx, body.wy);
    if (x < -520 || x > this.w + 520 || y < -520 || y > this.h + 520) return;
    const rAU = Math.max(body.rAU, 0.35);
    const dist = Math.hypot(body.wx, body.wy);
    const awayX = dist > 1e-4 ? body.wx / dist : 1;
    const awayY = dist > 1e-4 ? body.wy / dist : 0;
    const localScale = proj.s(body.wx, body.wy);
    const tailLen = clamp(280 / rAU, 8, 460) * localScale;
    if (tailLen <= 6) return;
    const rs = Math.max(body.radius * localScale, 1.1);
    const angle = proj.angleOf(awayX, awayY);
    c.save();
    c.globalCompositeOperation = "lighter";
    const drawPlume = (offset: number, len: number, halfWidth: number, r: number, g: number, b: number, alpha: number): void => {
      const ex = x + Math.cos(angle + offset) * len;
      const ey = y + Math.sin(angle + offset) * len;
      const nx = -Math.sin(angle) * halfWidth;
      const ny = Math.cos(angle) * halfWidth;
      const grad = c.createLinearGradient(x, y, ex, ey);
      grad.addColorStop(0, `rgba(${r},${g},${b},${alpha})`);
      grad.addColorStop(0.3, `rgba(${r},${g},${b},${alpha * 0.55})`);
      grad.addColorStop(0.68, `rgba(${r},${g},${b},${alpha * 0.18})`);
      grad.addColorStop(1, `rgba(${r},${g},${b},0)`);
      c.fillStyle = grad;
      c.beginPath();
      c.moveTo(x + nx, y + ny);
      c.quadraticCurveTo(x + Math.cos(angle) * len * 0.45, y + Math.sin(angle) * len * 0.45, ex, ey);
      c.quadraticCurveTo(x + Math.cos(angle) * len * 0.45, y + Math.sin(angle) * len * 0.45, x - nx, y - ny);
      c.closePath();
      c.fill();
    };
    const baseW = Math.max(rs * 1.3, 2.4);
    drawPlume(0.085, tailLen * 0.86, baseW * 2.4, 255, 232, 196, 0.2);
    drawPlume(-0.018, tailLen, baseW * 1.15, 150, 214, 255, 0.34);
    drawPlume(-0.01, tailLen * 0.68, baseW * 0.46, 226, 246, 255, 0.38);
    c.restore();
  }

  private drawEffects(f: SpaceFrame, proj: Projector): void {
    const c = this.skyCtx;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    for (const ripple of f.ripples) {
      const k = Math.min(1, ripple.age / ripple.maxAge);
      const ease = 1 - Math.pow(1 - k, 3);
      proj.a(ripple.x, ripple.y, pt);
      // Keep collision rings readable at every zoom: grow on screen, capped so
      // a high-zoom impact never floods the viewport with a giant circle.
      const base = Math.min(ripple.maxRadius * pt.s, 36);
      const grow = Math.min(ripple.maxRadius * pt.s * 1.6, 210);
      const r = base * 0.35 + grow * ease;
      c.strokeStyle = rgbaFromHex(ripple.color, (1 - k) * 0.55);
      c.lineWidth = 1.1;
      c.beginPath();
      c.arc(pt.x, pt.y, Math.max(r, 0.5), 0, TAU);
      c.stroke();
    }
    for (const particle of f.particles) {
      const k = Math.max(0, particle.life / particle.maxLife);
      proj.a(particle.x, particle.y, pt);
      if (pt.x < -16 || pt.x > this.w + 16 || pt.y < -16 || pt.y > this.h + 16) continue;
      const d = Math.min(particle.size * (0.4 + k * 0.9) * Math.max(pt.s * 0.85, 0.55), 5.2);
      c.fillStyle = rgbaFromHex(particle.color, Math.min(1, k * 1.35) * 0.85);
      c.beginPath();
      c.arc(pt.x, pt.y, Math.max(d * 0.5, 0.45), 0, TAU);
      c.fill();
    }

    // Engine exhaust trail (soft additive glows in world space).
    const dt = Math.min(0.05, Math.max(0, f.dt));
    for (let i = this.trail.length - 1; i >= 0; i--) {
      const p = this.trail[i];
      p.life -= dt;
      if (p.life <= 0) {
        this.trail.splice(i, 1);
        continue;
      }
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vx *= Math.exp(-2.4 * dt);
      p.vy *= Math.exp(-2.4 * dt);
    }
    if (f.phase === "playing" && f.thr > 0.08) {
      this.trailAcc += dt * (20 + 58 * f.thr);
      const ca = Math.cos(f.ship.angle);
      const sa = Math.sin(f.ship.angle);
      const invZoom = 1 / Math.max(f.zoom, 0.08);
      const vis = shipVisualScale(f.zoom);
      const tail = SHIP_ICON_LEN * 0.44 * vis * invZoom;
      while (this.trailAcc >= 1) {
        this.trailAcc -= 1;
        const spread = (Math.random() - 0.5) * 1.5 * vis * invZoom;
        const px = f.ship.x - ca * tail - sa * spread;
        const py = f.ship.y - sa * tail + ca * spread;
        const drift = (3.5 + Math.random() * 8) * vis * invZoom;
        const life = 0.14 + Math.random() * 0.2;
        this.trail.push({
          x: px,
          y: py,
          vx: -ca * drift - f.ship.vx * 0.04 + (Math.random() - 0.5) * 2.4 * vis * invZoom,
          vy: -sa * drift - f.ship.vy * 0.04 + (Math.random() - 0.5) * 2.4 * vis * invZoom,
          life,
          maxLife: life,
          size: (0.9 + Math.random() * 1.5) * vis * invZoom,
          tint: Math.random(),
        });
        if (this.trail.length > 84) this.trail.splice(0, this.trail.length - 84);
      }
    }
    if (this.trail.length > 0) {
      c.save();
      c.globalCompositeOperation = "lighter";
      for (const p of this.trail) {
        const k = Math.max(0, p.life / p.maxLife);
        proj.a(p.x, p.y, pt);
        const sx = pt.x;
        const sy = pt.y;
        if (sx < -20 || sx > this.w + 20 || sy < -20 || sy > this.h + 20) continue;
        const d = Math.min(p.size * pt.s * (0.42 + 0.66 * k), 4.0);
        c.globalAlpha = Math.min(1, k * 1.05) * 0.24;
        c.drawImage(this.glowSprite, sx - d / 2, sy - d / 2, d, d);
      }
      c.restore();
    }
  }

  private clearGL(): void {
    const gl = this.gl;
    if (!gl || !this.glReady) return;
    if (gl.isContextLost()) {
      this.handleGlUnavailable();
      return;
    }
    gl.viewport(0, 0, this.glCanvas.width, this.glCanvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
  }

  private clearFx(): void {
    const c = this.fxCtx;
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    c.globalCompositeOperation = "source-over";
    c.globalAlpha = 1;
    c.clearRect(0, 0, this.w, this.h);
  }

  private setBlend(mode: "normal" | "additive"): void {
    const gl = this.gl;
    if (!gl) return;
    gl.enable(gl.BLEND);
    if (mode === "additive") {
      gl.blendFunc(gl.ONE, gl.ONE);
    } else {
      gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    }
  }

  private drawGlowQuad(cx: number, cy: number, size: number, color: [number, number, number], alpha: number, power: number): void {
    const gl = this.gl;
    const loc = this.glowLoc;
    if (!gl || !loc || !this.glowProgram || !this.glowQuad) return;
    gl.useProgram(this.glowProgram);
    this.setBlend("additive");
    gl.disable(gl.CULL_FACE);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.glowQuad);
    gl.enableVertexAttribArray(loc.aCorner);
    gl.vertexAttribPointer(loc.aCorner, 2, gl.FLOAT, false, 0, 0);
    gl.uniform2f(loc.uCenter, cx, cy);
    gl.uniform1f(loc.uSize, size);
    gl.uniform2f(loc.uView, this.w, this.h);
    gl.uniform3f(loc.uColor, color[0], color[1], color[2]);
    gl.uniform1f(loc.uAlpha, alpha);
    gl.uniform1f(loc.uPower, power);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.disableVertexAttribArray(loc.aCorner);
  }

  private bindSphereTexture(key: string, fallbackTint: [number, number, number]): boolean {
    const gl = this.gl;
    if (!gl) return false;
    const tex = this.textures.get(key);
    if (tex) {
      gl.bindTexture(gl.TEXTURE_2D, tex);
      return true;
    }
    if (this.placeholderTex) gl.bindTexture(gl.TEXTURE_2D, this.placeholderTex);
    return false;
  }

  private drawSpherePass(
    centerX: number,
    centerY: number,
    radius: number,
    model: number[],
    light: [number, number, number],
    tint: [number, number, number],
    atmo: [number, number, number],
    rim: number,
    emissive: boolean,
    cloud: boolean,
    alpha: number,
    exposure: number,
    texKey: string,
  ): void {
    const gl = this.gl;
    const loc = this.sphereLoc;
    const mesh = this.sphere;
    if (!gl || !loc || !this.sphereProgram || !mesh) return;
    gl.useProgram(this.sphereProgram);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);
    gl.frontFace(gl.CCW);
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buffer);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.indexBuffer);
    const stride = mesh.stride;
    gl.enableVertexAttribArray(loc.aPos);
    gl.vertexAttribPointer(loc.aPos, 3, gl.FLOAT, false, stride, 0);
    gl.enableVertexAttribArray(loc.aNor);
    gl.vertexAttribPointer(loc.aNor, 3, gl.FLOAT, false, stride, 3 * 4);
    gl.enableVertexAttribArray(loc.aUV);
    gl.vertexAttribPointer(loc.aUV, 2, gl.FLOAT, false, stride, 6 * 4);
    gl.uniformMatrix3fv(loc.uModel, false, model);
    gl.uniform2f(loc.uCenter, centerX, centerY);
    gl.uniform1f(loc.uRadius, radius);
    gl.uniform2f(loc.uView, this.w, this.h);
    gl.uniform3f(loc.uLight, light[0], light[1], light[2]);
    gl.uniform3f(loc.uTint, tint[0], tint[1], tint[2]);
    gl.uniform3f(loc.uAtmo, atmo[0], atmo[1], atmo[2]);
    gl.uniform1f(loc.uRim, rim);
    gl.uniform1f(loc.uEmissive, emissive ? 1 : 0);
    gl.uniform1f(loc.uCloud, cloud ? 1 : 0);
    gl.uniform1f(loc.uAlpha, alpha);
    gl.uniform1f(loc.uExposure, exposure);
    gl.uniform1f(loc.uSpinGlow, emissive && !cloud ? 0.22 : 0);
    gl.uniform1i(loc.uTex, 0);
    const hasTex = this.bindSphereTexture(texKey, tint);
    if (!hasTex) gl.uniform3f(loc.uTint, tint[0], tint[1], tint[2]);
    gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_SHORT, 0);
    gl.disableVertexAttribArray(loc.aPos);
    gl.disableVertexAttribArray(loc.aNor);
    gl.disableVertexAttribArray(loc.aUV);
  }

  private drawRingPass(
    centerX: number,
    centerY: number,
    radius: number,
    model: number[],
    ring: NonNullable<BodyLook["ring"]>,
    front: boolean,
  ): void {
    const gl = this.gl;
    const loc = this.ringLoc;
    const mesh = this.ring;
    if (!gl || !loc || !this.ringProgram || !mesh) return;
    gl.useProgram(this.ringProgram);
    gl.disable(gl.CULL_FACE);
    this.setBlend("normal");
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buffer);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.indexBuffer);
    gl.enableVertexAttribArray(loc.aPos);
    gl.vertexAttribPointer(loc.aPos, 3, gl.FLOAT, false, 5 * 4, 0);
    gl.enableVertexAttribArray(loc.aUV);
    gl.vertexAttribPointer(loc.aUV, 2, gl.FLOAT, false, 5 * 4, 3 * 4);
    gl.uniformMatrix3fv(loc.uModel, false, model);
    gl.uniform2f(loc.uCenter, centerX, centerY);
    gl.uniform1f(loc.uRadius, radius);
    gl.uniform2f(loc.uView, this.w, this.h);
    gl.uniform1f(loc.uInner, ring.inner);
    gl.uniform1f(loc.uOuter, ring.outer);
    gl.uniform1f(loc.uFront, front ? 1 : 0);
    gl.uniform3f(loc.uTint, ring.tint[0], ring.tint[1], ring.tint[2]);
    gl.uniform1f(loc.uAlpha, ring.alpha);
    gl.uniform1f(loc.uBright, ring.bright);
    gl.uniform1i(loc.uTex, 0);
    if (this.gl && this.placeholderTex) {
      const tex = this.textures.get("saturnRing");
      gl.bindTexture(gl.TEXTURE_2D, tex ?? this.placeholderTex);
    }
    gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_SHORT, 0);
    gl.disableVertexAttribArray(loc.aPos);
    gl.disableVertexAttribArray(loc.aUV);
  }

  private drawGL(f: SpaceFrame, proj: Projector): boolean {
    const gl = this.gl;
    if (!gl || !this.glReady) return false;
    if (gl.isContextLost()) {
      this.handleGlUnavailable();
      return false;
    }
    this.clearGL();
    const sun = f.bodies.find((b) => b.id === "sun");
    const sunX = sun ? proj.x(sun.wx, sun.wy) : 0;
    const sunY = sun ? proj.y(sun.wx, sun.wy) : 0;
    const camMat = mat3Mul(rotX(f.camPitch), rotZ(f.camYaw));
    const visible: Array<{ body: SpaceBody; x: number; y: number; z: number; rs: number; s: number }> = [];
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };

    for (const body of f.bodies) {
      if (body.kind === "probe") continue;
      proj.a(body.wx, body.wy, pt);
      const local = pt.s;
      let rs = body.radius * local;
      if (body.id === "sun") rs = Math.max(rs, 1.25);
      else rs = Math.max(rs, 0.85);
      const bx = pt.x;
      const by = pt.y;
      let margin: number;
      if (body.id === "sun") margin = Math.max(rs * 5.5, 90);
      else if (body.id === "saturn" || body.id === "uranus") margin = rs * 3.4 + 24;
      else margin = Math.max(rs * 3, 28);
      if (bx < -margin || bx > this.w + margin || by < -margin || by > this.h + margin) continue;
      visible.push({ body, x: bx, y: by, z: pt.z, rs, s: local });
    }

    // Painter's order: far (negative camera Z) first, near side last.
    visible.sort((a, b) => a.z - b.z);

    // Soft ambient glows behind spheres.
    gl.useProgram(this.sphereProgram);
    for (const item of visible) {
      const { body, x, y, rs } = item;
      if (body.id === "sun") {
        this.drawGlowQuad(x, y, Math.max(rs * 6.2, 56), [1.0, 0.62, 0.28], 0.2, 2.0);
        this.drawGlowQuad(x, y, Math.max(rs * 3.0, 28), [1.0, 0.83, 0.54], 0.28, 2.4);
      } else if (body.id === "earth") {
        this.drawGlowQuad(x, y, Math.max(rs * 2.0, 10), [0.3, 0.56, 1.0], 0.12, 2.4);
      } else if (body.id === "venus") {
        this.drawGlowQuad(x, y, Math.max(rs * 1.9, 8), [1.0, 0.8, 0.5], 0.1, 2.4);
      } else if (body.id === "neptune") {
        this.drawGlowQuad(x, y, Math.max(rs * 1.9, 6), [0.25, 0.48, 1.0], 0.12, 2.4);
      } else if (body.id === "uranus") {
        this.drawGlowQuad(x, y, Math.max(rs * 1.8, 6), [0.5, 0.88, 0.96], 0.09, 2.4);
      }
    }

    // Opaque spheres.
    this.setBlend("normal");
    for (const item of visible) {
      const { body, x, y, rs } = item;
      const look = BODY_LOOKS[body.id] ?? BODY_LOOKS.ceres;
      let light: [number, number, number];
      if (body.id === "sun") {
        light = [0, 0, 1];
      } else {
        const dx = sunX - x;
        const dy = sunY - y;
        const len = Math.hypot(dx, dy) || 1;
        light = [dx / len, dy / len, 0.2];
        const l2 = Math.hypot(light[0], light[1], light[2]) || 1;
        light = [light[0] / l2, light[1] / l2, light[2] / l2];
      }
      const spin = f.calm ? 0 : (f.now / 1000) * look.spin;
      const model = mat3Mul(camMat, bodyModel(look, spin));
      const ringModel = mat3Mul(camMat, mat3Mul(rotZ(look.tilt), rotX(look.incl)));
      if (look.ring) {
        this.drawRingPass(x, y, rs, ringModel, look.ring, false);
      }
      this.drawSpherePass(
        x, y, rs, model, light, look.tint, look.atmo,
        look.rim, !!look.emissive, false, 1, look.exposure, look.tex,
      );
      if (look.cloud) {
        this.setBlend("normal");
        const cloudSpin = f.calm ? 0 : (f.now / 1000) * look.cloud.speed;
        const cloudModel = mat3Mul(camMat, bodyModel({ ...look, phase: look.phase + 0.25 }, cloudSpin));
        this.drawSpherePass(
          x, y, rs * 1.012, cloudModel, light, look.cloud.tint, [0, 0, 0],
          0, false, true, look.cloud.alpha, look.exposure, "clouds",
        );
      }
      if (look.ring) {
        this.drawRingPass(x, y, rs, ringModel, look.ring, true);
      }
    }
    if (gl.isContextLost()) {
      this.handleGlUnavailable();
      return false;
    }
    return true;
  }

  private shipBodyPath(c: CanvasRenderingContext2D, s: number): void {
    c.beginPath();
    c.moveTo(12.5 * s, 0);
    c.bezierCurveTo(10 * s, -1.35 * s, 6 * s, -3.15 * s, 1 * s, -3.3 * s);
    c.lineTo(-5.4 * s, -3.1 * s);
    c.lineTo(-8.6 * s, -2.15 * s);
    c.lineTo(-9.2 * s, -1.35 * s);
    c.lineTo(-9.2 * s, 1.35 * s);
    c.lineTo(-8.6 * s, 2.15 * s);
    c.lineTo(-5.4 * s, 3.1 * s);
    c.lineTo(1 * s, 3.3 * s);
    c.bezierCurveTo(6 * s, 3.15 * s, 10 * s, 1.35 * s, 12.5 * s, 0);
    c.closePath();
  }

  /** Overview/min-zoom representation: a crisp luminous star-like marker with
   *  a soft accent halo and (when thrusting) a short exhaust tick, instead of
   *  a 24 px rocket that would rival planets and moons. */
  private drawShipPoint(
    c: CanvasRenderingContext2D,
    x: number,
    y: number,
    screenAngle: number,
    thr: number,
    alpha: number,
    t: number,
    presence = 1,
  ): void {
    const mix = clamp(presence, 0, 1);
    if (mix <= 0.001) return;
    const pulse = 0.94 + 0.06 * Math.sin(t * 4.6);
    // The point grows into its final size as the rocket fades out, so the
    // hand-off reads as one object condensing into light, not two icons swapping.
    const grow = 0.68 + 0.32 * mix;
    c.save();
    c.globalAlpha = alpha * mix;
    c.globalCompositeOperation = "lighter";
    const glowR = 4.8 * pulse * grow;
    const glow = c.createRadialGradient(x, y, 0, x, y, glowR);
    glow.addColorStop(0, "rgba(255, 255, 255, .98)");
    glow.addColorStop(0.3, rgbaFromHex(this.accent2Hex, 0.56));
    glow.addColorStop(1, rgbaFromHex(this.accentHex, 0));
    c.fillStyle = glow;
    c.beginPath();
    c.arc(x, y, glowR, 0, TAU);
    c.fill();
    if (thr > 1e-4) {
      const ux = Math.cos(screenAngle);
      const uy = Math.sin(screenAngle);
      const len = (2.2 + 3.2 * Math.sqrt(clamp(thr, 0, 1))) * grow;
      const tail = c.createLinearGradient(x, y, x - ux * len, y - uy * len);
      tail.addColorStop(0, rgbaFromHex(this.accent2Hex, 0.78));
      tail.addColorStop(1, rgbaFromHex(this.accentHex, 0));
      c.strokeStyle = tail;
      c.lineWidth = 1.2;
      c.lineCap = "round";
      c.beginPath();
      c.moveTo(x - ux * 0.8, y - uy * 0.8);
      c.lineTo(x - ux * len, y - uy * len);
      c.stroke();
    }
    c.fillStyle = "rgba(255, 255, 255, .99)";
    c.beginPath();
    c.arc(x, y, (1.2 + 0.25 * clamp(thr, 0, 1)) * grow, 0, TAU);
    c.fill();
    c.restore();
  }

  /**
   * Crisp vector rocket icon + a single tapered plasma flame. At normal zoom
   * it keeps a constant screen size; at overview zoom it shrinks continuously
   * and cross-fades into the bright point marker above so it never outshines
   * nearby bodies and never pops between the two representations.
   */
  private drawShipSprite(f: SpaceFrame, screenAngle: number, proj: Projector): void {
    const alpha = clamp(f.shipAlpha, 0, 1);
    if (alpha < 0.01) return;
    const c = this.fxCtx;
    const cx = proj.x(f.ship.x, f.ship.y);
    const cy = proj.y(f.ship.x, f.ship.y);
    const thr = clamp(f.thr, 0, 1);
    const t = f.now / 1000;
    const visual = shipVisualScale(f.zoom);
    const handoff = clamp((visual - SHIP_POINT_SCALE) / SHIP_POINT_BLEND, 0, 1);
    const rocketMix = handoff * handoff * (3 - 2 * handoff);
    const pointMix = 1 - rocketMix;
    if (pointMix > 0.001) {
      this.drawShipPoint(c, cx, cy, screenAngle, thr, alpha, t, pointMix);
    }
    if (rocketMix <= 0.001) return;
    const persp = proj.s(f.ship.x, f.ship.y) / Math.max(f.zoom, 1e-6);
    const s = (SHIP_ICON_LEN / 24) * visual * persp;
    c.save();
    c.translate(cx, cy);
    c.rotate(screenAngle);
    c.globalAlpha = alpha * rocketMix;

    // --- Engine exhaust: compact single plasma cone, never a huge blob. ---
    const flick = 0.9 + 0.1 * Math.sin(t * 46) + 0.05 * Math.sin(t * 73 + 1.3);
    const flameLen = (1.5 + 9.4 * thr) * s * flick;
    const flameW = (1.25 + 0.55 * thr) * s;
    const nozX = -11.1 * s;
    c.save();
    c.globalCompositeOperation = "lighter";
    // Soft bloom around the nozzle (kept tight so it reads as a jet, not a ball).
    const bloomR = (2.8 + 3.8 * thr) * s;
    const bloom = c.createRadialGradient(nozX, 0, 0, nozX, 0, bloomR);
    bloom.addColorStop(0, `rgba(255, 250, 242, ${0.26 + 0.28 * thr})`);
    bloom.addColorStop(0.45, rgbaFromHex(this.accent2Hex, 0.10 + 0.13 * thr));
    bloom.addColorStop(1, rgbaFromHex(this.accentHex, 0));
    c.fillStyle = bloom;
    c.beginPath();
    c.arc(nozX, 0, bloomR, 0, TAU);
    c.fill();
    // Outer flame.
    const tailX = nozX - flameLen;
    const outer = c.createLinearGradient(nozX, 0, tailX, 0);
    outer.addColorStop(0, "rgba(255, 250, 242, 0.95)");
    outer.addColorStop(0.28, rgbaFromHex(this.accent2Hex, 0.74));
    outer.addColorStop(0.68, rgbaFromHex(this.accentHex, 0.28));
    outer.addColorStop(1, rgbaFromHex(this.accentHex, 0));
    c.fillStyle = outer;
    c.beginPath();
    c.moveTo(nozX, -flameW);
    c.quadraticCurveTo(nozX - flameLen * 0.34, -flameW * 0.72, tailX, 0);
    c.quadraticCurveTo(nozX - flameLen * 0.34, flameW * 0.72, nozX, flameW);
    c.closePath();
    c.fill();
    // Hot inner core.
    const coreLen = flameLen * 0.58;
    const core = c.createLinearGradient(nozX, 0, nozX - coreLen, 0);
    core.addColorStop(0, "rgba(255, 255, 255, 0.96)");
    core.addColorStop(0.55, "rgba(210, 242, 255, 0.62)");
    core.addColorStop(1, "rgba(160, 220, 255, 0)");
    c.fillStyle = core;
    c.beginPath();
    c.moveTo(nozX, -flameW * 0.48);
    c.quadraticCurveTo(nozX - coreLen * 0.35, -flameW * 0.32, nozX - coreLen, 0);
    c.quadraticCurveTo(nozX - coreLen * 0.35, flameW * 0.32, nozX, flameW * 0.48);
    c.closePath();
    c.fill();
    c.restore();

    // --- Swept tail fins (kept small so it reads as a rocket, not a plane). ---
    for (const side of [-1, 1]) {
      c.beginPath();
      c.moveTo(-2.6 * s, side * 2.55 * s);
      c.lineTo(-10.2 * s, side * 6.6 * s);
      c.lineTo(-10.0 * s, side * 2.35 * s);
      c.closePath();
      const fin = c.createLinearGradient(-3 * s, 0, -10 * s, side * 6 * s);
      fin.addColorStop(0, "#3d578c");
      fin.addColorStop(1, "#1c2b4f");
      c.fillStyle = fin;
      c.fill();
      c.strokeStyle = rgbaFromHex(this.accent2Hex, 0.5);
      c.lineWidth = 0.8;
      c.stroke();
    }

    // --- Engine bell / nozzle. ---
    const bell = c.createLinearGradient(0, -2.4 * s, 0, 2.4 * s);
    bell.addColorStop(0, "#3e4d69");
    bell.addColorStop(0.5, "#1d2638");
    bell.addColorStop(1, "#0d121e");
    c.fillStyle = bell;
    c.beginPath();
    c.moveTo(-8.6 * s, -2.0 * s);
    c.lineTo(-11.2 * s, -2.45 * s);
    c.lineTo(-11.2 * s, 2.45 * s);
    c.lineTo(-8.6 * s, 2.0 * s);
    c.closePath();
    c.fill();
    c.fillStyle = `rgba(150, 220, 255, ${0.35 + 0.5 * thr})`;
    c.fillRect(-11.2 * s, -1.15 * s, 1.15 * s, 2.3 * s);

    // --- Hull. ---
    this.shipBodyPath(c, s);
    const hull = c.createLinearGradient(0, -3.4 * s, 0, 3.4 * s);
    hull.addColorStop(0, "#f7fbff");
    hull.addColorStop(0.3, "#d9e6f7");
    hull.addColorStop(0.62, "#9db3d2");
    hull.addColorStop(1, "#5d7396");
    c.fillStyle = hull;
    c.fill();

    // Accent bands clipped to the hull.
    c.save();
    this.shipBodyPath(c, s);
    c.clip();
    c.fillStyle = rgbaFromHex(this.accent2Hex, 0.85);
    c.fillRect(5.9 * s, -4 * s, 1.15 * s, 8 * s);
    c.fillStyle = rgbaFromHex(this.accentHex, 0.9);
    c.fillRect(-7.5 * s, -4 * s, 1.6 * s, 8 * s);
    c.fillStyle = "rgba(25, 38, 62, .28)";
    c.fillRect(-12 * s, 2.3 * s, 24 * s, 2 * s);
    c.restore();

    // Cockpit window.
    c.fillStyle = "#15243b";
    c.beginPath();
    c.arc(3.4 * s, -0.15 * s, 1.62 * s, 0, TAU);
    c.fill();
    const lensGrad = c.createRadialGradient(3.0 * s, -0.55 * s, 0.15 * s, 3.4 * s, -0.15 * s, 1.3 * s);
    lensGrad.addColorStop(0, "#e8fbff");
    lensGrad.addColorStop(0.45, rgbaFromHex(this.accent2Hex, 0.95));
    lensGrad.addColorStop(1, "#1d4f8f");
    c.fillStyle = lensGrad;
    c.beginPath();
    c.arc(3.4 * s, -0.15 * s, 1.1 * s, 0, TAU);
    c.fill();
    c.strokeStyle = "rgba(255,255,255,.75)";
    c.lineWidth = 0.55;
    c.beginPath();
    c.arc(3.0 * s, -0.5 * s, 0.5 * s, Math.PI * 0.9, Math.PI * 1.55);
    c.stroke();

    // Nose highlight + crisp outline.
    c.strokeStyle = "rgba(255, 255, 255, .55)";
    c.lineWidth = 0.7;
    c.beginPath();
    c.moveTo(10.8 * s, -0.55 * s);
    c.quadraticCurveTo(6.2 * s, -2.15 * s, 1.0 * s, -2.3 * s);
    c.stroke();
    this.shipBodyPath(c, s);
    c.strokeStyle = "rgba(7, 13, 26, .62)";
    c.lineWidth = 0.85;
    c.stroke();

    c.restore();
  }

  private drawFallbackBodies(f: SpaceFrame, proj: Projector): void {
    const c = this.fxCtx;
    const sun = f.bodies.find((b) => b.id === "sun");
    const sunX = sun ? proj.x(sun.wx, sun.wy) : 0;
    const sunY = sun ? proj.y(sun.wx, sun.wy) : 0;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    for (const body of f.bodies) {
      if (body.id === "voyager1") continue;
      proj.a(body.wx, body.wy, pt);
      const rs = Math.max(body.radius * pt.s, body.id === "sun" ? 1.4 : 0.9);
      const bx = pt.x;
      const by = pt.y;
      const margin = Math.max(rs * 5, 50);
      if (bx < -margin || bx > this.w + margin || by < -margin || by > this.h + margin) continue;
      if (body.id === "sun") {
        this.fxGlow(bx, by, rs * 4, "#ffb955", 0.3);
      } else if (body.id !== "halley") {
        this.fxGlow(bx, by, rs * 1.7, body.light, 0.12);
      }
      const dx = sunX - bx;
      const dy = sunY - by;
      const dl = Math.hypot(dx, dy) || 1;
      const lx = (dx / dl) * rs * 0.42;
      const ly = (dy / dl) * rs * 0.42;
      const g = c.createRadialGradient(bx + lx, by + ly, rs * 0.08, bx, by, rs * 1.05);
      g.addColorStop(0, body.light);
      g.addColorStop(0.62, body.color);
      g.addColorStop(1, "rgba(4,7,16,.92)");
      c.fillStyle = g;
      c.beginPath();
      c.arc(bx, by, rs, 0, TAU);
      c.fill();
    }
  }

  private isGlSphereDrawn(bodyId: string, scale: number, x: number, y: number, body: SpaceBody): boolean {
    if (!this.glReady) return false;
    const rs = body.radius * scale;
    if (bodyId !== "sun" && bodyId !== "halley" && rs < 1.2) return false;
    const bx = x;
    const by = y;
    const margin = Math.max(rs * 3.5 + 20, 60);
    return bx > -margin && bx < this.w + margin && by > -margin && by < this.h + margin;
  }

  private drawTinyDots(f: SpaceFrame, proj: Projector): void {
    const c = this.fxCtx;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    for (const body of f.bodies) {
      if (body.id === "voyager1" || body.id === "sun" || body.kind === "probe") continue;
      proj.a(body.wx, body.wy, pt);
      const bx = pt.x;
      const by = pt.y;
      if (bx < -12 || bx > this.w + 12 || by < -12 || by > this.h + 12) continue;
      if (this.isGlSphereDrawn(body.id, pt.s, bx, by, body)) continue;
      const rs = Math.max(body.radius * pt.s, body.id === "halley" ? 1.1 : 0.85);
      const g = c.createRadialGradient(bx - rs * 0.25, by - rs * 0.25, 0, bx, by, rs * 1.2);
      g.addColorStop(0, body.light);
      g.addColorStop(0.6, body.color);
      g.addColorStop(1, "rgba(8,12,22,.25)");
      c.fillStyle = g;
      c.beginPath();
      c.arc(bx, by, rs, 0, TAU);
      c.fill();
    }
  }

  private drawProbes(f: SpaceFrame, proj: Projector): void {
    const voyager = f.bodies.find((b) => b.id === "voyager1");
    if (voyager) {
      const s = proj.s(voyager.wx, voyager.wy);
      const x = proj.x(voyager.wx, voyager.wy);
      const y = proj.y(voyager.wx, voyager.wy);
      if (x > -90 && x < this.w + 90 && y > -90 && y < this.h + 90) {
        this.fxDrawVoyager(x, y, Math.max(voyager.radius * s, 2.4));
      }
    }
    if (f.ufo.active) {
      const x = proj.x(f.ufo.x, f.ufo.y);
      const y = proj.y(f.ufo.x, f.ufo.y);
      if (x > -60 && x < this.w + 60 && y > -60 && y < this.h + 60) {
        this.fxDrawUfo(x, y, f.now, f.ufo.phase, f.zoom);
      }
    }
  }

  private fxGlow(x: number, y: number, r: number, color: string, alpha: number): void {
    if (r <= 0) return;
    const c = this.fxCtx;
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rgbaFromHex(color, alpha));
    g.addColorStop(0.42, rgbaFromHex(color, alpha * 0.36));
    g.addColorStop(1, rgbaFromHex(color, 0));
    c.fillStyle = g;
    c.beginPath();
    c.arc(x, y, r, 0, TAU);
    c.fill();
  }

  private fxDrawVoyager(x: number, y: number, r: number): void {
    const c = this.fxCtx;
    const img = this.voyagerImg;
    if (!this.voyagerReady || !img) {
      c.save();
      c.fillStyle = "rgba(255, 217, 138, .85)";
      c.beginPath();
      c.arc(x, y, 1.6, 0, TAU);
      c.fill();
      c.restore();
      return;
    }
    // Use the real NASA spacecraft render as a crisp billboard. The projected
    // radius stays tied to the body so zooming keeps it in scale with planets,
    // while the width is clamped so it never grows into a huge cutout.
    const width = clamp(r * 3.3, 14, 108);
    const height = width * (img.naturalHeight / img.naturalWidth);
    c.save();
    c.translate(x, y);
    c.rotate(-0.18);
    c.imageSmoothingEnabled = true;
    c.imageSmoothingQuality = "high";
    c.drawImage(img, -width / 2, -height / 2, width, height);
    c.restore();
  }
  private fxDrawUfo(x: number, y: number, now: number, phase: number, zoom: number): void {
    const c = this.fxCtx;
    const bob = Math.sin(phase) * 1.1;
    // Keep the saucer clearly smaller than any planet or the ship.
    const r = clamp(2.3 + Math.sqrt(zoom) * 0.62, 3.0, 5.4);
    const bx = x;
    const by = y + bob;
    const pulse = (Math.sin(now * 0.004) + 1) / 2;
    this.fxGlow(bx, by, r * 2.6, "#8fffd0", 0.16);
    c.fillStyle = `rgba(140, 255, 210, ${0.04 + pulse * 0.04})`;
    c.beginPath();
    c.moveTo(bx - r * 0.55, by + r * 0.2);
    c.lineTo(bx - r * 1.7, by + r * 3.2);
    c.lineTo(bx + r * 1.7, by + r * 3.2);
    c.lineTo(bx + r * 0.55, by + r * 0.2);
    c.closePath();
    c.fill();
    const bodyGrad = c.createLinearGradient(bx, by - r * 0.6, bx, by + r * 0.6);
    bodyGrad.addColorStop(0, "#e4edf8");
    bodyGrad.addColorStop(0.5, "#a4b5cd");
    bodyGrad.addColorStop(1, "#5b6a82");
    c.fillStyle = bodyGrad;
    c.beginPath();
    c.ellipse(bx, by, r * 1.5, r * 0.5, 0, 0, TAU);
    c.fill();
    c.strokeStyle = "rgba(235, 245, 255, .45)";
    c.lineWidth = Math.max(0.7, r * 0.08);
    c.stroke();
    c.fillStyle = "rgba(160, 246, 236, .82)";
    c.beginPath();
    c.ellipse(bx, by - r * 0.26, r * 0.56, r * 0.46, 0, Math.PI, TAU);
    c.fill();
    for (let i = 0; i < 3; i++) {
      const blink = Math.sin(now * 0.006 + i * 2.1) > 0;
      c.fillStyle = i % 2 === 0
        ? `rgba(255, 120, 120, ${blink ? 0.9 : 0.2})`
        : rgbaFromHex(this.accent2Hex, blink ? 0.85 : 0.18);
      c.beginPath();
      c.arc(bx + (i - 1) * r * 0.78, by + r * 0.22, Math.max(0.9, r * 0.12), 0, TAU);
      c.fill();
    }
  }

  private drawTargetAndLabels(f: SpaceFrame, proj: Projector): void {
    const c = this.fxCtx;
    const zoom = f.zoom;
    const pt: ScreenPoint = { x: 0, y: 0, z: 0, s: 0 };
    const target = f.bodies.find((b) => b.id === f.targetId) ?? f.bodies[0];
    if (target) {
      proj.a(target.wx, target.wy, pt);
      const trs = Math.max(target.radius * pt.s, 1.5);
      const tx = pt.x;
      const ty = pt.y;
      if (tx > -80 && tx < this.w + 80 && ty > -80 && ty < this.h + 80) {
        const rr = Math.max(trs + 9, 13);
        c.save();
        c.translate(tx, ty);
        c.rotate(f.now * 0.0006);
        c.strokeStyle = rgbaFromHex(this.accent2Hex, 0.8);
        c.lineWidth = 1.2;
        c.setLineDash([5, 5]);
        c.beginPath();
        c.arc(0, 0, rr, 0, TAU);
        c.stroke();
        c.setLineDash([]);
        c.restore();
      }
    }

    c.font = '9px "Cascadia Code", "Fira Code", "JetBrains Mono", monospace';
    c.textAlign = "center";
    c.textBaseline = "top";
    const candidates: Array<{ body: SpaceBody; bx: number; by: number; rs: number; selected: boolean; z: number }> = [];
    for (const body of f.bodies) {
      proj.a(body.wx, body.wy, pt);
      const rs = Math.max(body.radius * pt.s, 1.2);
      const bx = pt.x;
      const by = pt.y;
      const margin = Math.max(rs * 3, 50);
      if (bx < -margin || bx > this.w + margin || by < -margin || by > this.h + margin) continue;
      const selected = body.id === f.targetId;
      const showFlag = body.discovered && body.kind !== "star" && (zoom > 0.35 || selected);
      if (showFlag) {
        const fx = bx + rs * 0.66 + 1.5;
        const fy = by - rs - 1.5;
        c.strokeStyle = "rgba(240, 246, 255, .85)";
        c.lineWidth = 1.3;
        c.beginPath();
        c.moveTo(fx, fy);
        c.lineTo(fx, fy - 11);
        c.stroke();
        c.fillStyle = body.light;
        c.beginPath();
        c.moveTo(fx, fy - 11);
        c.lineTo(fx + 9, fy - 8.2);
        c.lineTo(fx, fy - 5.4);
        c.closePath();
        c.fill();
      }
      if (selected || body.discovered || (body.kind === "moon" ? zoom >= 4.2 : zoom >= 1.15)) {
        candidates.push({ body, bx, by, rs, selected, z: pt.z });
      }
    }
    candidates.sort((a, b) => {
      const rank = (item: { selected: boolean; body: SpaceBody }) => (item.selected ? 3 : item.body.discovered ? 2 : 1);
      const rdiff = rank(b) - rank(a);
      return rdiff !== 0 ? rdiff : a.z - b.z;
    });
    const placed: Array<{ x: number; y: number; halfW: number }> = [];
    for (const item of candidates) {
      const ly = item.by + Math.max(item.rs, 2) + 12;
      const halfW = c.measureText(item.body.name).width / 2 + 3;
      const overlaps = placed.some((p) => Math.abs(p.x - item.bx) < p.halfW + halfW + 5 && Math.abs(p.y - ly) < 12);
      if (overlaps && !item.selected) continue;
      placed.push({ x: item.bx, y: ly, halfW });
      c.fillStyle = item.selected ? "rgba(244, 249, 255, .92)" : "rgba(214, 228, 255, .52)";
      c.fillText(item.body.name, item.bx, ly);
    }
  }

  private drawWarp(f: SpaceFrame): void {
    const c = this.fxCtx;
    const t = Math.min(1, Math.max(0, (f.now - f.launchAt) / LAUNCH_MS));
    const envelope = Math.sin(t * Math.PI);
    const cx = this.w / 2;
    const cy = this.h / 2;
    const maxR = Math.hypot(this.w, this.h) * 0.62;
    c.save();
    c.globalCompositeOperation = "lighter";
    for (const streak of this.warpStreaks) {
      const travel = (streak.offset + t * (0.9 + streak.speed)) % 1;
      const r0 = travel * travel * maxR;
      const len = (36 + travel * 210) * streak.length * (0.4 + t * 1.1);
      const r1 = Math.min(maxR * 1.08, r0 + len);
      const alpha = streak.alpha * envelope;
      if (alpha < 0.01) continue;
      c.strokeStyle = streak.tint
        ? `rgba(176, 225, 255, ${alpha})`
        : `rgba(255, 255, 255, ${alpha})`;
      c.lineWidth = 1 + travel * 1.2;
      const ca = Math.cos(streak.angle);
      const sa = Math.sin(streak.angle);
      c.beginPath();
      c.moveTo(cx + ca * r0, cy + sa * r0);
      c.lineTo(cx + ca * r1, cy + sa * r1);
      c.stroke();
    }
    const flash = Math.max(0, 1 - t / 0.5);
    if (flash > 0) {
      const glow = c.createRadialGradient(cx, cy, 0, cx, cy, Math.max(this.w, this.h) * 0.55);
      glow.addColorStop(0, `rgba(255, 255, 255, ${0.34 * flash * flash})`);
      glow.addColorStop(0.4, rgbaFromHex(this.accent2Hex, 0.14 * flash * flash));
      glow.addColorStop(1, "rgba(255, 255, 255, 0)");
      c.fillStyle = glow;
      c.fillRect(0, 0, this.w, this.h);
    }
    c.restore();
  }

  private drawControl(f: SpaceFrame): void {
    if (f.ctrl.alpha < 0.01) return;
    const c = this.fxCtx;
    c.save();
    c.globalAlpha = f.ctrl.alpha;
    const ax = f.ctrl.anchorX;
    const ay = f.ctrl.anchorY;
    c.fillStyle = "rgba(255, 255, 255, .025)";
    c.strokeStyle = "rgba(214, 230, 255, .20)";
    c.lineWidth = 1;
    c.beginPath();
    c.arc(ax, ay, CONTROL_RADIUS, 0, TAU);
    c.fill();
    c.stroke();

    c.beginPath();
    for (let i = 0; i < 4; i++) {
      const angle = (i * Math.PI) / 2;
      const x0 = ax + Math.cos(angle) * (CONTROL_RADIUS - 4);
      const y0 = ay + Math.sin(angle) * (CONTROL_RADIUS - 4);
      const x1 = ax + Math.cos(angle) * (CONTROL_RADIUS + 1);
      const y1 = ay + Math.sin(angle) * (CONTROL_RADIUS + 1);
      c.moveTo(x0, y0);
      c.lineTo(x1, y1);
    }
    c.stroke();

    const kx = ax + f.ctrl.dirX * f.ctrl.mag * CONTROL_RADIUS;
    const ky = ay + f.ctrl.dirY * f.ctrl.mag * CONTROL_RADIUS;
    c.strokeStyle = rgbaFromHex(this.accent2Hex, 0.4);
    c.beginPath();
    c.moveTo(ax, ay);
    c.lineTo(kx, ky);
    c.stroke();

    c.fillStyle = rgbaFromHex(this.accent2Hex, 0.18);
    c.strokeStyle = rgbaFromHex(this.accent2Hex, 0.85);
    c.lineWidth = 1.4;
    c.beginPath();
    c.arc(kx, ky, 14, 0, TAU);
    c.fill();
    c.stroke();
    c.fillStyle = "rgba(255, 255, 255, .65)";
    c.beginPath();
    c.arc(kx, ky, 2.4, 0, TAU);
    c.fill();
    c.restore();
  }
}
