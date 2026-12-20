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
 * Encre Agent easter egg — an Android-style two-stage space toy.
 *
 * Stage 1 shows a floating Encre badge over a real Milky Way panorama that
 * parallaxes with the pointer. Holding the badge fills the ring and launches
 * a small space-exploration game set in the real Solar System: the Sun, eight
 * planets, the Moon, Ceres, Pluto, Halley's Comet and Voyager 1 move along
 * their real Keplerian orbits (semi-major axis, eccentricity, perihelion,
 * period, J2000 mean longitude) with an asteroid belt and Kuiper belt.
 *
 * Celestial bodies are rendered in real time on WebGL from real image maps
 * (NASA / Solar System Scope textures) as lit, spinning spheres with ring
 * meshes for Saturn and Uranus, layered clouds for Earth, a shader plasma
 * exhaust and a faceted ship model. The panorama and orbits live on 2D
 * canvases around that layer (see {@link SpaceStage}).
 *
 * Drag (or WASD / arrows) to thrust, scroll or +/- to zoom, Tab or the target
 * readout to open the body picker (every body ordered outward from the Sun),
 * and click the bearing arrow itself to toggle the gravity-compensated
 * autopilot, which routes around blocking bodies through tangent-arc waypoints
 * followed by a smooth pure-pursuit curve; impacts are inelastic (the craft
 * settles on the surface instead of bouncing back). Velocity-Verlet integration
 * and exact inverse-square gravity from every natural body keep combined-field
 * trajectories smooth. Minimal monospace HUD telemetry reports the nearest
 * body, AU position, live velocity and zoom; the glass controls borrow the
 * app's glass-blur tokens and the active theme accent colour while pinning
 * their surfaces to a dark palette independent of the host theme.
 *
 * Hidden extras: Apollo 11 on the Moon, Halley's comet tail, Voyager 1 and its
 * Golden Record, and an unknown craft that occasionally drifts past.
 *
 * The single public entry point {@link mountEasterEgg} injects all markup and
 * scoped styles, runs the animation loop, and returns a cleanup function that
 * tears down every listener, observer, frame and DOM node it created.
 */

import { appMarkHtml } from "../ui/icons.js";
import { getLocale, type Locale } from "./i18n.js";
import {
  eggStringsFor,
  type EggClassLabel,
  type EggKindLabel,
} from "./easter-egg-i18n.js";
import { SpaceStage, projectWorldPoint, screenDirToWorld, worldToScreenDir } from "./easter-egg-space.js";

const TAU = Math.PI * 2;
const DEG = Math.PI / 180;
const STYLE_ID = "ea-easter-egg-style";
const HOLD_MS = 1000;
const LAUNCH_MS = 900;
/** Completion finale: quotes are paced from the live autopilot ETA home
 *  (3.2–8 s each), never skipped by click, and the last one outlasts arrival. */
const FINALE_QUOTE_MIN_MS = 3200;
const FINALE_QUOTE_MAX_MS = 8000;
const FINALE_FADE_MS = 380;
const CONTROL_RADIUS = 56;
const AU_PX = 60;
/** Sun gravitational parameter in world px³/s² (surface gravity × radius²). */
const SUN_MU = 150 * 11.5 * 11.5;
/** Visual-scale surface gravity for planets, moons, dwarfs and comets. Real
 *  mass ratios make Earth's pull ~650× weaker than the Sun even at its drawn
 *  surface (1 AU is only 60 px), so local wells would be invisible. A shared
 *  arcade-scale surface gravity of 96 px/s² gives Earth a ~13.5 px Hill sphere
 *  at its drawn orbit — wide enough that the 11.5 px home orbit and moon
 *  encounters feel a clear local field while the Sun still dominates open
 *  interplanetary space. */
const LOCAL_SURFACE_GRAVITY = 96;
/** Kepler anchor: a 1 AU orbit around the Sun matches Earth's catalog year. */
const EARTH_YEAR_DAYS = 365.256363;
/** Real solar mass, solar GM and AU used to calibrate physical HUD units. */
const SUN_MASS_KG = 1.989e30;
const GM_SUN_SI = 1.32712440018e20;
const AU_METERS = 149597870700;
/**
 * At 1 AU = 60 px, calibrating SUN_MU to the real solar GM maps one wall-clock
 * simulation second to ~1.522e6 physical seconds (17.62 days). Every HUD
 * velocity/acceleration is converted through these two factors so it describes
 * the same gravity the ship actually feels and stays comparable to real values:
 * Earth's circular speed comes out at 29.78 km/s and solar pull at 1 AU at
 * 5.93e-3 m/s².
 */
const REAL_SECONDS_PER_SIM_SECOND = Math.sqrt(
  (SUN_MU * Math.pow(AU_METERS / AU_PX, 3)) / GM_SUN_SI,
);
const KM_S_PER_PX_S = AU_METERS / 1000 / AU_PX / REAL_SECONDS_PER_SIM_SECOND;
const M_S2_PER_PX_S2 = AU_METERS / AU_PX / (REAL_SECONDS_PER_SIM_SECOND * REAL_SECONDS_PER_SIM_SECOND);

/** Extract kilograms from a body's display mass string ("1.989e30 kg"). */
function parseMassKg(label: string): number {
  const match = /^([0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?)/i.exec(label.trim());
  return match ? Number(match[1]) : 0;
}
const DEFAULT_ZOOM = 2.6;
// 0.12× keeps Halley's 35 AU aphelion and the Kuiper belt inside a typical
// viewport from the inner solar system, so the full orbit can be watched.
const MIN_ZOOM = 0.12;
// Free camera can pan this far from the Sun in world px (240 AU), enough to
// drag out to Voyager 1 at ~167 AU without hitting a screen-space clamp.
const FREE_CAM_WORLD_LIMIT = 240 * AU_PX;
const MAX_ZOOM = 8;
const GAME_DAYS_PER_SECOND = 3;
// Inner planets (Mercury–Mars) orbit at real speed (29 s–229 s per revolution).
// Anything slower than 300 s per orbit is time-compressed with a power curve so
// outer planets, comets, asteroids, Kuiper dwarfs and Voyager all visibly move —
// their orbit shapes and period ordering stay intact. Voyager's outward drift
// gets a flat visual multiplier for the same reason.
const ORBIT_VISUAL_CUTOFF_SEC = 300;
const ORBIT_VISUAL_SQUASH = 0.42;
const VOYAGER_VISUAL_TIME = 5;
// Halley spends most of its 75-year period crawling near aphelion; boost its
// visual clock on top of the slow-orbit compression so the inbound fall is
// clearly visible from the overview map.
const HALLEY_VISUAL_BOOST = 16;
// Real space has no drag: coasting preserves momentum and the Sun's gravity
// bends the trajectory into real ellipses, slingshots and escape arcs.
const SHIP_DAMPING = 0;
/** Manual cruise speed reference in world px/s (1 AU = 60 px), zoom-independent. */
const SHIP_MAX_WORLD = 75;
const SHIP_ACCEL_WORLD = 155;
/** Screen-space top speed and acceleration at the default zoom. */
const SHIP_MAX_SCREEN = SHIP_MAX_WORLD * DEFAULT_ZOOM;
const SHIP_ACCEL_SCREEN = SHIP_ACCEL_WORLD * DEFAULT_ZOOM;
/** Hard ceiling after gravitational slingshots for manual flight. */
const SHIP_SPEED_CEIL = SHIP_MAX_WORLD * 2.8;
/** Autopilot flies with the same inertial physics as the ship: a bounded
 *  acceleration (no fixed cruise speed), a braking margin for the dynamic
 *  closing-speed profile, and a velocity-tracking time constant. */
const AUTO_THRUST = SHIP_ACCEL_WORLD * 1.25;
const AUTO_BRAKE = AUTO_THRUST * 0.72;
const AUTO_RESPONSE = 0.55;
const SHIP_CLEARANCE = 1.2;
/** Completion homecoming parks the ship in a temporary orbit around Earth. */
const HOME_ORBIT_PX = 11.5;
const HOME_ORBIT_OMEGA = 0.95;
/** Completion homecoming traces a closed heart around Earth. The classic
 *  algebraic heart is arc-length parameterised (table below) so the ship
 *  glides at constant visual speed from the bottom cusp around both lobes and
 *  back; with the long-lived near-Earth trail the outline closes into a heart
 *  before it fades. */
const HEART_SCALE = 0.82;
const HEART_Y_OFFSET = 2.5 * HEART_SCALE;
const HEART_TABLE_STEPS = 720;
const heartTable: Array<{ t: number; s: number }> = [];
let heartLength = 0;
function heartRaw(t: number): { x: number; y: number } {
  const sn = Math.sin(t);
  const cs = Math.cos(t);
  const x = 16 * sn * sn * sn;
  const y = 13 * cs - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t);
  // World +y points down on screen (Sun sits above Earth), so flip the heart
  // vertically: cusp at the bottom, two lobes on top, centred on Earth.
  return { x: x * HEART_SCALE, y: -y * HEART_SCALE - HEART_Y_OFFSET };
}
(function buildHeartOrbitTable(): void {
  let px = 0;
  let py = 0;
  let acc = 0;
  for (let i = 0; i <= HEART_TABLE_STEPS; i++) {
    const t = (i / HEART_TABLE_STEPS) * Math.PI * 2;
    const p = heartRaw(t);
    if (i > 0) acc += Math.hypot(p.x - px, p.y - py);
    heartTable.push({ t, s: acc });
    px = p.x;
    py = p.y;
  }
  heartLength = acc;
})();
function heartPointAtPhase(phase: number): { x: number; y: number } {
  const tau = Math.PI * 2;
  let a = phase % tau;
  if (a < 0) a += tau;
  const target = (a / tau) * heartLength;
  let lo = 0;
  let hi = HEART_TABLE_STEPS;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (heartTable[mid].s < target) lo = mid;
    else hi = mid;
  }
  const s0 = heartTable[lo];
  const s1 = heartTable[hi];
  const span = s1.s - s0.s;
  const f = span > 1e-9 ? (target - s0.s) / span : 0;
  return heartRaw(s0.t + (s1.t - s0.t) * f);
}
function heartOrbitPoint(phase: number): { x: number; y: number; vx: number; vy: number } {
  const tau = Math.PI * 2;
  const p = heartPointAtPhase(phase);
  const q = heartPointAtPhase(phase + 0.02);
  const tx = q.x - p.x;
  const ty = q.y - p.y;
  const tl = Math.hypot(tx, ty) || 1;
  const speed = (heartLength * HOME_ORBIT_OMEGA) / tau;
  return { x: p.x, y: p.y, vx: (tx / tl) * speed, vy: (ty / tl) * speed };
}
/** Distance from an intermediate waypoint at which autopilot advances to the next. */
const AUTO_WAYPOINT_CAPTURE = 2.2;
/** Pure-pursuit carrot distance along the planned polyline; larger values cut
 *  corners into smooth arcs instead of pivoting at each waypoint. */
const AUTO_LOOKAHEAD = 6;
const HOME_ZOOM = 5.4;
/** Extra collision tolerance for targets whose rendered body is bigger than their numeric radius. */
function collisionReach(body: Body): number {
  return body.kind === "probe" ? 6 : body.kind === "comet" ? 4.6 : 0;
}
const J2000_MS = Date.UTC(2000, 0, 1, 12, 0, 0);
const DEFAULT_ACCENT = "#c59a6b";

const MOVE_KEYS = new Set([
  "w", "a", "s", "d",
  "arrowup", "arrowdown", "arrowleft", "arrowright",
]);

type Phase = "badge" | "launching" | "playing";
type BodyKind = "star" | "planet" | "dwarf" | "moon" | "comet" | "probe";

interface Body {
  id: string;
  name: string;
  code: string;
  kind: BodyKind;
  kindLabel: string;
  cls: string;
  radiusDisp: string;
  mass: string;
  /** World-px gravitational parameter μ = SUN_MU × (real mass / Sun mass). */
  mu?: number;
  orbitDisp: string;
  radius: number;
  aAU: number;
  e: number;
  periodDays: number;
  L0: number;
  peri: number;
  epochDays?: number;
  parent?: string;
  moonOrbitPx?: number;
  escapeBaseAU?: number;
  escapeRate?: number;
  escapeAngleDeg?: number;
  color: string;
  light: string;
  taglineEn: string;
  taglineZh: string;
  discoveryEn?: string;
  discoveryZh?: string;
  /** Localized copy assigned once at mount from `easter-egg-i18n.ts`. */
  tagline?: string;
  discovery?: string;
  discovered: boolean;
  lastBump: number;
  wx: number;
  wy: number;
  /** Previous-frame world position for velocity tracking and swept collisions. */
  prevWx?: number;
  prevWy?: number;
  /** Visual world velocity/acceleration derived from consecutive positions. */
  velWx?: number;
  velWy?: number;
  accWx?: number;
  accWy?: number;
  hasKinematics?: boolean;
  /** Radius of the co-moving local frame (Hill-sphere-like zone) around this
   *  body. Inside it the Sun's uniform pull is cancelled in the ship's
   *  dynamics, leaving the body's own gravity plus tidal terms from every
   *  other attractor; outside it the normal heliocentric sum applies. */
  frameRadius?: number;
  rAU: number;
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  size: number;
  color: string;
}

interface Ripple {
  x: number;
  y: number;
  age: number;
  maxAge: number;
  maxRadius: number;
  color: string;
}

/** Convert the localized HUD/body vocabulary to Traditional Chinese. */
function toHant(text: string): string {
  return text
    .replace(/太阳/g, "太陽")
    .replace(/谷神星/g, "穀神星")
    .replace(/号/g, "號")
    .replace(/卫/g, "衛")
    .replace(/鸟神星/g, "鳥神星")
    .replace(/阋神星/g, "鬩神星")
    .replace(/恒星/g, "恆星")
    .replace(/类/g, "類")
    .replace(/气/g, "氣")
    .replace(/态/g, "態")
    .replace(/带/g, "帶")
    .replace(/际/g, "際")
    .replace(/测/g, "測")
    .replace(/离/g, "離")
    .replace(/盘/g, "盤")
    .replace(/周期/g, "週期")
    .replace(/轨道/g, "軌道")
    .replace(/半径/g, "半徑")
    .replace(/质量/g, "質量")
    .replace(/天体/g, "天體")
    .replace(/缩放/g, "縮放")
    .replace(/切换/g, "切換")
    .replace(/自动/g, "自動")
    .replace(/驾驶/g, "駕駛")
    .replace(/银河/g, "銀河")
    .replace(/亿/g, "億")
    .replace(/万/g, "萬")
    .replace(/单位/g, "單位")
    .replace(/小时/g, "小時");
}

function localizeOrbitZh(text: string): string {
  if (text === "GALACTIC · 230 Myr") return "银河系 2.3 亿年";
  return text
    .replace(/escaping/gi, "正在逃逸")
    .replace(/↺/g, " 逆行")
    .replace(/\bAU\b/g, "天文单位")
    .replace(/\bkm\b/g, "公里")
    .replace(/\by\b/g, "年")
    .replace(/\bd\b/g, "天")
    .replace(/\bh\b/g, "小时")
    .replace(/\s*·\s*/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function localizeUnitZh(text: string): string {
  return text
    .replace(/\bkm\b/g, "公里")
    .replace(/\bkg\b/g, "千克")
    .replace(/\bm\b/g, "米");
}

const STYLE_CSS = `
.ee-root {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  background: #02030a !important;
  color: #f4f7ff;
  color-scheme: dark;
  font-family: var(--font-sans);
  user-select: none;
  -webkit-user-select: none;
  isolation: isolate;
  --ee-accent: #c59a6b;
  --ee-accent-2: #e2c4a4;
  /* The easter egg is always a dark starfield instrument, independent of the
     host app's light/dark appearance: pin the liquid-glass tint dark so a
     light app theme cannot wash the floating surfaces out into pale grey. */
  --glass-tint: rgba(20, 24, 34, .58);
  --ee-glass-surface: color-mix(in srgb, rgba(20, 24, 34, .58) 42%, rgba(4, 7, 15, .56));
  --ee-hold: 0;
}
.ee-root *,
.ee-root *::before,
.ee-root *::after { box-sizing: border-box; }
.ee-sky,
.ee-gl,
.ee-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
  background: transparent;
}
/* The sky canvas owns the deep-space plate: even if its pixels are briefly
   evicted, the element itself stays opaque navy instead of exposing the host's
   (possibly white) light-theme page behind the stage. */
.ee-sky {
  background: #02030a;
}
/* A lost WebGL/2D context can composite as an opaque white quad in Chromium.
   Hide the surface until it is restored or rebuilt on a fresh canvas. */
.ee-sky.is-unavailable,
.ee-gl.is-unavailable,
.ee-canvas.is-unavailable {
  visibility: hidden;
  opacity: 0;
  pointer-events: none;
}
.ee-vignette {
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: radial-gradient(120% 100% at 50% 46%, rgba(2, 4, 10, 0) 50%, rgba(1, 2, 6, .52) 100%);
}
.ee-badge-layer {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 28px;
  padding: 24px;
  transition: opacity .42s ease, transform .55s cubic-bezier(.22, .8, .24, 1), filter .42s ease;
}
.ee-root.is-game .ee-badge-layer {
  opacity: 0;
  transform: scale(1.05);
  filter: blur(10px);
  pointer-events: none;
}
.ee-badge-wrap {
  position: relative;
  width: 188px;
  height: 188px;
  display: grid;
  place-items: center;
}
.ee-badge-wrap::before {
  content: "";
  position: absolute;
  inset: 14px;
  border-radius: 50%;
  background: radial-gradient(circle, color-mix(in srgb, var(--ee-accent) 30%, transparent) 0%, transparent 66%);
  filter: blur(20px);
  opacity: calc(.4 + var(--ee-hold) * .6);
  transition: opacity .18s linear;
  pointer-events: none;
}
.ee-badge {
  position: relative;
  width: 124px;
  height: 124px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  touch-action: none;
  outline: none;
  border: 0;
  background: var(--ee-glass-surface);
  color: #f7f9ff;
  -webkit-backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  box-shadow:
    0 20px 54px -20px rgba(0, 0, 0, .85),
    0 0 46px -16px color-mix(in srgb, var(--ee-accent) 64%, transparent);
  transition: transform .3s cubic-bezier(.2, .8, .2, 1), box-shadow .3s ease, background-color .3s ease;
}
.ee-badge:hover,
.ee-badge:focus-visible {
  box-shadow:
    0 20px 54px -20px rgba(0, 0, 0, .85),
    0 0 58px -14px color-mix(in srgb, var(--ee-accent-2) 58%, transparent);
}
.ee-badge:focus-visible {
  outline: none;
  box-shadow:
    0 20px 54px -20px rgba(0, 0, 0, .85),
    0 0 0 1px color-mix(in srgb, var(--ee-accent-2) 34%, transparent),
    0 0 58px -14px color-mix(in srgb, var(--ee-accent-2) 62%, transparent);
}
.ee-root.is-holding .ee-badge {
  transform: scale(.95);
  box-shadow:
    0 20px 54px -20px rgba(0, 0, 0, .85),
    0 0 54px -10px color-mix(in srgb, var(--ee-accent-2) 64%, transparent);
}
.ee-badge-mark {
  display: block;
  line-height: 0;
  color: #f5f8ff;
  pointer-events: none;
  filter: drop-shadow(0 6px 18px color-mix(in srgb, var(--ee-accent) 55%, transparent));
}
.ee-ring {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
  pointer-events: none;
  overflow: visible;
}
.ee-ring-base {
  fill: none;
  stroke: color-mix(in srgb, var(--ee-accent) 18%, rgba(255, 255, 255, .12));
  stroke-width: 1.6;
}
.ee-ring-progress {
  fill: none;
  stroke: var(--ee-accent-2);
  stroke-width: 3.6;
  stroke-linecap: round;
  filter: drop-shadow(0 0 5px color-mix(in srgb, var(--ee-accent-2) 70%, transparent));
}
.ee-hold-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  min-height: 16px;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: .22em;
  color: rgba(216, 228, 255, .5);
  text-align: center;
  text-shadow: 0 1px 10px rgba(0, 0, 0, .78);
  transition: color .3s ease;
}
.ee-hold-hint[dir="rtl"] {
  letter-spacing: 0;
}
.ee-hold-hint::before {
  content: "";
  width: 4px;
  height: 4px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--ee-accent-2);
  box-shadow: 0 0 9px var(--ee-accent-2);
  animation: ee-pulse 2.4s ease-in-out infinite;
}
.ee-root.is-holding .ee-hold-hint {
  color: color-mix(in srgb, var(--ee-accent-2) 72%, #fff);
}
.ee-root.is-holding .ee-hold-hint::before {
  background: #fff;
  animation-duration: .55s;
}
.ee-game-ui {
  position: absolute;
  inset: 0;
  z-index: 3;
  pointer-events: none;
  opacity: 0;
  transition: opacity .55s ease .18s;
}
.ee-root.is-game .ee-game-ui {
  opacity: 1;
}
.ee-hud {
  position: absolute;
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.62;
  letter-spacing: .045em;
  color: rgba(226, 234, 255, .62);
  text-shadow: 0 1px 8px rgba(0, 0, 0, .85);
  font-variant-numeric: tabular-nums;
}
.ee-hud .ee-dim {
  color: rgba(226, 234, 255, .32);
}
/* Shared HUD label/value hierarchy so the target readout (top-left) and
   ship telemetry (bottom-left) read as one instrument system. */
.ee-hud .ee-k {
  font-size: 9px;
  letter-spacing: .12em;
  color: rgba(226, 234, 255, .36);
  white-space: nowrap;
}
.ee-hud .ee-v {
  color: rgba(238, 244, 255, .82);
  letter-spacing: .025em;
}
/* Numeric/technical values stay LTR inside RTL locales so ranges, coordinates
   and mixed "value · source" text never reorder. */
.ee-hud .ee-val,
.ee-nav .ee-val {
  direction: ltr;
  unicode-bidi: isolate;
}
/* Orbit labels follow the UI direction in RTL locales (localized prefix sits
   next to the label) while keeping each numeric value intact. */
.ee-hud .ee-orbit-val {
  unicode-bidi: isolate;
}
/* Top-left target card-less readout: identity header + aligned spec table.
   The label column sizes itself to the active locale (CJK, German, Turkish…). */
.ee-hud-tl {
  top: 20px;
  inset-inline-start: 22px;
  width: min(380px, calc(100vw - 214px));
}
.ee-body-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 7px;
  margin-bottom: 7px;
}
.ee-hud .ee-body-kind {
  font-size: 9px;
  font-weight: 600;
  letter-spacing: .16em;
  color: color-mix(in srgb, var(--ee-accent-2) 72%, rgba(255, 255, 255, .5));
}
.ee-hud .ee-body-name {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: .07em;
  color: #f5f8ff;
}
.ee-hud .ee-body-code {
  font-size: 9px;
  letter-spacing: .08em;
}
.ee-spec {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 10px;
  row-gap: 1px;
  align-items: baseline;
}
.ee-spec .ee-row {
  display: contents;
}
.ee-spec .ee-v,
.ee-spec .ee-orbit-val {
  min-width: 0;
  max-width: 100%;
  justify-self: start;
}
/* Bottom-left ship telemetry: compact two-column instrument grid. */
.ee-hud-bl {
  bottom: 20px;
  inset-inline-start: 22px;
}
.ee-tele {
  display: grid;
  grid-template-columns: max-content max-content;
  column-gap: 20px;
  row-gap: 1px;
  align-items: baseline;
}
.ee-stat {
  display: grid;
  grid-template-columns: max-content max-content;
  column-gap: 8px;
  align-items: baseline;
  white-space: nowrap;
}
.ee-stat-wide {
  grid-column: 1 / -1;
}
/* Live 3D orientation gizmo + reset control, anchored in the top inline-end
   corner as one horizontal instrument cluster: the axes sit nearest the
   corner, and the reset pill is vertically centred just inside them (instead
   of dangling beneath at an uneven gap). X/Y lie in the ecliptic plane, Z is
   ecliptic north; projected through camYaw/camPitch every HUD tick. */
.ee-orient {
  position: absolute;
  top: 18px;
  inset-inline-end: 22px;
  display: flex;
  /* DOM order: axes then reset. row-reverse keeps the axes locked to the
     screen corner in both LTR and RTL while the reset pill sits neatly on
     the inner side, vertically centred with the gizmo. */
  flex-direction: row-reverse;
  align-items: center;
  justify-content: flex-start;
  gap: 9px;
  pointer-events: none;
}
.ee-axes {
  width: 80px;
  height: 80px;
  flex: 0 0 auto;
  opacity: .9;
  filter: drop-shadow(0 2px 9px rgba(0, 0, 0, .62));
}
.ee-axes svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}
.ee-axes-back {
  fill: none;
  stroke: none;
}
.ee-axes-normal {
  fill: none;
  stroke: var(--ee-accent-2);
  stroke-width: 1.2;
  opacity: .8;
}
.ee-axes-origin {
  fill: rgba(238, 245, 255, .85);
}
.ee-axis line {
  stroke: var(--axis-color);
  stroke-width: 1.7;
  stroke-linecap: round;
}
.ee-axis polygon {
  fill: var(--axis-color);
}
.ee-axis text {
  fill: var(--axis-color);
  font-family: var(--font-mono);
  font-size: 8px;
  font-weight: 600;
  letter-spacing: 0;
  text-anchor: middle;
  dominant-baseline: central;
  paint-order: stroke;
  stroke: rgba(2, 4, 10, .82);
  stroke-width: 2.2px;
  stroke-linejoin: round;
}
.ee-axis-x { --axis-color: var(--ee-accent); }
.ee-axis-y { --axis-color: var(--ee-accent-2); }
.ee-axis-z { --axis-color: color-mix(in srgb, var(--ee-accent) 48%, #f4f7ff); }
.ee-view-reset {
  margin: 0;
  padding-block: 6px;
  padding-inline: 10px 12px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 0;
  border-radius: 999px;
  background: var(--ee-glass-surface);
  -webkit-backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  color: rgba(240, 245, 255, .72);
  font-family: var(--font-mono);
  font-size: 8.5px;
  line-height: 1.3;
  letter-spacing: .12em;
  white-space: nowrap;
  cursor: pointer;
  pointer-events: auto;
  outline: none;
  text-shadow: 0 1px 6px rgba(0, 0, 0, .7);
  box-shadow: 0 12px 28px -20px rgba(0, 0, 0, .8);
  transition: color .22s ease, opacity .22s ease, transform .18s ease, box-shadow .22s ease;
  -webkit-tap-highlight-color: transparent;
}
.ee-view-reset svg {
  display: block;
  width: 11px;
  height: 11px;
  flex: 0 0 auto;
}
.ee-view-reset:hover {
  color: #f8fbff;
}
.ee-view-reset:active { transform: scale(.95); }
.ee-view-reset:focus-visible {
  outline: none;
  color: #f8fbff;
  box-shadow:
    0 12px 28px -20px rgba(0, 0, 0, .8),
    0 0 22px -6px color-mix(in srgb, var(--ee-accent-2) 58%, transparent);
}
.ee-view-reset.is-idle { opacity: .54; }
.ee-view-reset.is-idle:hover { opacity: .9; }
[dir="rtl"] .ee-view-reset { letter-spacing: 0; }
/* Navigation: a glass bar with two hit targets — the bearing arrow itself is
   the autopilot toggle, while the target readout opens the body picker. No
   separate AUTO label. */
.ee-nav {
  position: absolute;
  inset-inline-end: 22px;
  bottom: 18px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  pointer-events: none;
  color: rgba(226, 234, 255, .36);
  text-shadow: 0 1px 8px rgba(0, 0, 0, .85);
}
.ee-nav > * { pointer-events: auto; }
.ee-nav-bar {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 2px;
  padding-block: 5px;
  padding-inline: 5px 11px;
  border-radius: 24px;
  background: var(--ee-glass-surface);
  -webkit-backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  box-shadow: 0 18px 44px -26px rgba(0, 0, 0, .86);
}
.ee-nav-go,
.ee-nav-main,
.ee-nav-main * { cursor: pointer; }
.ee-nav-go,
.ee-nav-main {
  margin: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-shadow: inherit;
  outline: none;
  -webkit-tap-highlight-color: transparent;
}
.ee-nav-go {
  position: relative;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  padding: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  transition: color .22s ease;
}
.ee-nav-go::before {
  content: "";
  position: absolute;
  inset: 1px;
  border-radius: 50%;
  background: radial-gradient(circle,
    color-mix(in srgb, var(--ee-accent) 34%, transparent) 0%,
    color-mix(in srgb, var(--ee-accent) 10%, transparent) 46%,
    transparent 72%);
  opacity: 0;
  transform: scale(.72);
  transition: opacity .26s ease, transform .3s cubic-bezier(.22, .8, .24, 1);
  pointer-events: none;
}
.ee-nav-go:hover::before,
.ee-nav-go:focus-visible::before {
  opacity: 1;
  transform: scale(1);
}
.ee-nav.is-auto .ee-nav-go::before {
  opacity: 1;
  transform: scale(1);
  animation: ee-nav-breathe 2.6s ease-in-out infinite;
}
.ee-nav.is-auto .ee-nav-go:hover::before { animation: none; }
.ee-nav-go:active .ee-nav-bearing { transform: scale(.92); }
.ee-nav-main {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  min-height: 38px;
  padding-block: 0;
  padding-inline: 4px 2px;
  border-radius: 14px;
  transition: color .22s ease, opacity .22s ease;
}
.ee-nav-main:hover .ee-nav-target,
.ee-nav.is-open .ee-nav-target { color: #fff; }
.ee-nav-main:hover .ee-nav-chevron,
.ee-nav.is-open .ee-nav-chevron {
  color: rgba(238, 246, 255, .88);
  transform: translateY(1px);
}
/* Keyboard focus stays frameless: it brightens typography and arrow glow
   instead of drawing an outline box around the control. */
.ee-nav-main:focus-visible,
.ee-nav-go:focus-visible { outline: none; }
.ee-nav-main:focus-visible .ee-nav-target {
  color: #fff;
  text-shadow: 0 0 12px color-mix(in srgb, var(--ee-accent-2) 62%, transparent), 0 1px 8px rgba(0, 0, 0, .85);
}
.ee-nav-main:focus-visible .ee-nav-chevron { color: rgba(238, 246, 255, .88); }
.ee-nav-go:focus-visible .ee-nav-bearing {
  filter: drop-shadow(0 0 10px color-mix(in srgb, var(--ee-accent-2) 74%, transparent));
}
.ee-nav-bearing {
  position: relative;
  z-index: 1;
  display: block;
  width: 30px;
  height: 30px;
  flex: 0 0 auto;
  filter: drop-shadow(0 0 6px color-mix(in srgb, var(--ee-accent-2) 40%, transparent));
  transition: transform .2s ease, filter .25s ease;
}
.ee-nav-go:hover .ee-nav-bearing,
.ee-nav-go:focus-visible .ee-nav-bearing { transform: scale(1.07); }
.ee-nav.is-auto .ee-nav-bearing {
  filter: drop-shadow(0 0 10px color-mix(in srgb, var(--ee-accent-2) 82%, transparent))
    drop-shadow(0 0 2px color-mix(in srgb, var(--ee-accent-2) 70%, transparent));
}
.ee-nav-bearing svg { display: block; width: 100%; height: 100%; overflow: visible; }
.ee-nav-arrow-head { fill: color-mix(in srgb, var(--ee-accent-2) 88%, #fff); transition: fill .25s ease; }
.ee-nav-arrow-trail { fill: color-mix(in srgb, var(--ee-accent-2) 42%, transparent); transition: fill .25s ease; }
.ee-nav.is-auto .ee-nav-arrow-head { fill: #fff; }
.ee-nav.is-auto .ee-nav-arrow-trail { fill: color-mix(in srgb, var(--ee-accent) 78%, transparent); }
.ee-nav-label {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  min-width: 0;
  font-family: var(--font-mono);
  line-height: 1.2;
  text-align: start;
}
.ee-nav-target {
  max-width: 168px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: .09em;
  color: rgba(244, 248, 255, .94);
  transition: color .22s ease;
}
.ee-nav.is-auto .ee-nav-target { color: color-mix(in srgb, var(--ee-accent-2) 48%, #fff); }
.ee-nav-dist {
  font-size: 9px;
  letter-spacing: .06em;
  color: rgba(226, 234, 255, .46);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.ee-nav-chevron {
  display: block;
  width: 10px;
  height: 10px;
  flex: 0 0 auto;
  color: rgba(226, 234, 255, .38);
  transition: color .22s ease, transform .22s ease;
}
.ee-nav-chevron svg { display: block; width: 100%; height: 100%; }
.ee-targets {
  position: relative;
  z-index: 0;
  isolation: isolate;
  width: min(548px, calc(100vw - 40px));
  transform: translateY(8px) scale(.985);
  transform-origin: bottom right;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: opacity .22s ease, transform .28s cubic-bezier(.22, .8, .24, 1), visibility .22s ease;
}
[dir="rtl"] .ee-targets { transform-origin: bottom left; }
.ee-targets::before { display: none; }
.ee-nav.is-open .ee-targets {
  opacity: 1;
  visibility: visible;
  transform: none;
}
.ee-nav.is-open .ee-targets-list { pointer-events: auto; }
.ee-targets-list {
  --ee-target-rows: 17;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-template-rows: repeat(var(--ee-target-rows), 25px);
  grid-auto-flow: column;
  column-gap: 26px;
  max-height: min(58vh, 452px);
  padding-block: 13px;
  padding-inline: 14px 16px;
  border-radius: 20px;
  background: var(--ee-glass-surface);
  -webkit-backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  backdrop-filter: blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%));
  box-shadow: 0 24px 60px -32px rgba(0, 0, 0, .86);
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: none;
}
.ee-targets-list::-webkit-scrollbar { width: 0; height: 0; }
.ee-target-row {
  appearance: none;
  margin: 0;
  padding-block: 0;
  padding-inline: 6px;
  border: 0;
  border-radius: 8px;
  background: none;
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  color: rgba(232, 238, 250, .72);
  font-family: var(--font-mono);
  font-size: 10px;
  line-height: 1;
  letter-spacing: .04em;
  text-align: start;
  cursor: pointer;
  outline: none;
  text-shadow: 0 1px 8px rgba(0, 0, 0, .85);
  transition: color .16s ease, padding .18s ease, background-color .16s ease;
}
.ee-target-dot {
  width: 5px;
  height: 5px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--dot, #c4cbd9);
  opacity: .72;
  box-shadow: 0 0 5px color-mix(in srgb, var(--dot, #c4cbd9) 50%, transparent);
  transition: opacity .16s ease, box-shadow .16s ease;
}
.ee-target-name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ee-target-meta {
  flex: 0 0 auto;
  font-size: 8.5px;
  letter-spacing: .03em;
  color: rgba(232, 238, 250, .38);
  font-variant-numeric: tabular-nums;
  direction: ltr;
  unicode-bidi: isolate;
  white-space: nowrap;
  transition: color .16s ease;
}
.ee-target-row:hover,
.ee-target-row:focus-visible,
.ee-target-row.is-active {
  color: #f8fbff;
  padding-inline-start: 10px;
}
.ee-target-row:hover .ee-target-name,
.ee-target-row:focus-visible .ee-target-name,
.ee-target-row.is-active .ee-target-name {
  color: color-mix(in srgb, var(--ee-accent-2) 74%, #fff);
}
.ee-target-row:hover .ee-target-dot,
.ee-target-row:focus-visible .ee-target-dot,
.ee-target-row.is-active .ee-target-dot {
  opacity: 1;
  box-shadow: 0 0 9px var(--dot, #c4cbd9);
}
.ee-target-row:hover .ee-target-meta,
.ee-target-row:focus-visible .ee-target-meta,
.ee-target-row.is-active .ee-target-meta { color: rgba(232, 242, 255, .72); }
/* Single persistent controls legend, centered on the bottom edge between the
   telemetry and navigation clusters; lifts above them on narrower windows. */
.ee-hint {
  left: 50%;
  bottom: 20px;
  transform: translateX(-50%);
  width: max-content;
  max-width: min(720px, calc(100vw - 640px));
  text-align: center;
  font-size: 9px;
  line-height: 1.6;
  letter-spacing: .1em;
  color: rgba(226, 234, 255, .34);
  text-shadow: 0 1px 8px rgba(0, 0, 0, .85);
  pointer-events: none;
}
.ee-hint[dir="rtl"] {
  letter-spacing: 0;
}
/* Arabic/Hebrew must not receive tracking between joined glyphs. */
[dir="rtl"] .ee-hud,
[dir="rtl"] .ee-nav,
[dir="rtl"] .ee-hud .ee-v,
[dir="rtl"] .ee-hud .ee-k,
[dir="rtl"] .ee-hud .ee-body-kind,
[dir="rtl"] .ee-nav-target,
[dir="rtl"] .ee-nav-dist,
[dir="rtl"] .ee-target-row,
[dir="rtl"] .ee-target-name {
  letter-spacing: 0;
}
.ee-toast {
  position: absolute;
  left: 50%;
  bottom: 76px;
  transform: translate(-50%, 10px);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  max-width: 78%;
  padding: 0 20px;
  opacity: 0;
  text-align: center;
  text-shadow: 0 2px 14px rgba(0, 0, 0, .9);
  transition: opacity .35s ease, transform .35s ease;
}
.ee-toast.is-on {
  opacity: 1;
  transform: translate(-50%, 0);
}
.ee-toast-title {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: .18em;
  color: #fff;
  white-space: nowrap;
}
.ee-toast-sub {
  font-family: var(--font-sans);
  font-size: 11.5px;
  letter-spacing: .02em;
  color: rgba(222, 231, 255, .56);
}
.ee-toast.is-complete .ee-toast-title {
  color: #ffe6ad;
}
.ee-root.is-all-explored #ee-near-bodies {
  color: #ffe6ad;
  text-shadow: 0 0 12px rgba(255, 226, 164, .32);
}
/* Legacy veil kept inert: completion now flies home visibly under the quotes
   instead of fading through a black cover. */
.ee-veil {
  position: absolute;
  inset: 0;
  z-index: 5;
  background: #02040b;
  opacity: 0;
  pointer-events: none;
  transition: none;
}
.ee-finale {
  position: absolute;
  inset: 0;
  z-index: 4;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(24px, 8vh, 84px) clamp(24px, 8vw, 120px);
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: opacity .6s ease, visibility .6s ease;
}
.ee-finale.is-on {
  opacity: 1;
  visibility: visible;
  pointer-events: auto;
  cursor: default;
}
.ee-finale-quote-wrap {
  width: min(100%, 760px);
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: center;
  gap: 20px;
  min-height: 132px;
  transition: opacity .42s ease;
}
.ee-finale-quote-wrap.is-fading {
  opacity: 0;
}
.ee-finale-quote-wrap.is-entering {
  animation: ee-finale-quote-in .58s ease;
}
@keyframes ee-finale-quote-in {
  from { opacity: 0; }
  to { opacity: 1; }
}
.ee-finale-quote {
  width: 100%;
  margin: 0;
  font-family: var(--font-sans);
  font-size: clamp(20px, 2.2vw, 26px);
  font-weight: 400;
  line-height: 1.72;
  letter-spacing: .03em;
  text-align: center;
  color: #f4f7ff;
  text-shadow: 0 2px 22px rgba(0, 0, 0, .92), 0 0 2px rgba(0, 0, 0, .7);
  text-wrap: balance;
}
/* Closing line of the finale is always the brand promise "For You." — set
   apart typographically instead of carrying an author attribution. */
.ee-finale-quote-wrap.is-final .ee-finale-quote {
  font-size: clamp(34px, 4.6vw, 52px);
  font-weight: 500;
  line-height: 1.35;
  letter-spacing: .08em;
  color: #fff7e8;
  text-shadow:
    0 2px 26px rgba(0, 0, 0, .92),
    0 0 30px color-mix(in srgb, var(--ee-accent-2) 58%, transparent);
}
.ee-finale-quote-wrap.is-final.is-entering {
  animation: ee-finale-final-in .72s cubic-bezier(.22, .8, .24, 1);
}
@keyframes ee-finale-final-in {
  from { opacity: 0; transform: scale(.94); }
  to { opacity: 1; transform: scale(1); }
}
.ee-root.is-calm .ee-finale,
.ee-root.is-calm .ee-finale-quote-wrap,
.ee-root.is-calm .ee-veil {
  transition: none !important;
  animation: none !important;
}
.ee-root.is-playing {
  cursor: crosshair;
}
.ee-root.is-playing.is-thrusting,
.ee-root.is-playing.is-orbiting,
.ee-root.is-playing.is-panning {
  cursor: grabbing;
}
.ee-root.is-playing .ee-nav,
.ee-root.is-playing .ee-nav *,
.ee-root.is-playing .ee-view-reset,
.ee-root.is-playing .ee-view-reset * {
  cursor: pointer;
}
.ee-root.is-calm .ee-hold-hint::before,
.ee-root.is-calm .ee-nav.is-auto .ee-nav-go::before {
  animation: none !important;
}
@media (max-width: 960px) {
  .ee-hint {
    bottom: 84px;
    max-width: calc(100% - 44px);
  }
  .ee-toast {
    bottom: 138px;
  }
}
@media (max-width: 620px) {
  .ee-targets {
    width: min(562px, calc(100vw - 4px));
    margin-inline-end: -16px;
    padding-inline-start: 22px;
    padding-inline-end: 26px;
  }
  .ee-targets-list {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: none;
    grid-auto-flow: row;
    grid-auto-rows: 24px;
    max-height: min(46vh, 320px);
  }
}
@media (max-width: 560px) {
  .ee-nav { inset-inline-end: 16px; }
  .ee-nav-target { max-width: 112px; }
}
@media (max-height: 560px), (max-width: 520px) {
  .ee-badge-layer {
    gap: 20px;
    padding: 16px;
  }
  .ee-badge-wrap {
    width: 156px;
    height: 156px;
  }
  .ee-badge {
    width: 100px;
    height: 100px;
  }
  .ee-orient {
    top: 14px;
    inset-inline-end: 14px;
    gap: 6px;
  }
  .ee-axes {
    width: 62px;
    height: 62px;
  }
  .ee-view-reset {
    padding: 4px 8px;
    gap: 4px;
    font-size: 8px;
  }
  .ee-view-reset svg {
    width: 10px;
    height: 10px;
  }
}
@keyframes ee-pulse {
  0%, 100% { opacity: .35; transform: scale(.82); }
  50% { opacity: 1; transform: scale(1.12); }
}
@keyframes ee-nav-breathe {
  0%, 100% { opacity: .58; transform: scale(.9); }
  50% { opacity: 1; transform: scale(1.04); }
}
`;

function ensureStyle(): void {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = STYLE_CSS;
  document.head.appendChild(style);
}

function parseHex(raw: string): [number, number, number] | null {
  const match = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(raw.trim());
  if (!match) return null;
  let hex = match[1];
  if (hex.length === 3) {
    hex = hex.split("").map((c) => c + c).join("");
  }
  const value = parseInt(hex, 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function rgbToHex(rgb: [number, number, number]): string {
  const channel = (value: number): string => clamp(Math.round(value), 0, 255).toString(16).padStart(2, "0");
  return `#${channel(rgb[0])}${channel(rgb[1])}${channel(rgb[2])}`;
}

/** A lifted companion to the theme accent for arrows, glows and labels. */
function deriveAccent2Hex(rgb: [number, number, number]): string {
  return rgbToHex([
    rgb[0] + (255 - rgb[0]) * 0.4,
    rgb[1] + (255 - rgb[1]) * 0.4,
    rgb[2] + (255 - rgb[2]) * 0.4,
  ]);
}

function resolveThemeAccent(): { accent: string; accent2: string } {
  const raw = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
  const rgb = parseHex(raw) ?? parseHex(DEFAULT_ACCENT) ?? [197, 154, 107];
  return { accent: rgbToHex(rgb), accent2: deriveAccent2Hex(rgb) };
}

function mod(value: number, size: number): number {
  return ((value % size) + size) % size;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function solveKepler(meanAnomaly: number, e: number): number {
  let m = mod(meanAnomaly, TAU);
  let sign = 1;
  if (m > Math.PI) {
    m = TAU - m;
    sign = -1;
  }
  let lo = 0;
  let hi = Math.PI;
  let E = clamp(m + e * Math.sin(m), 0, Math.PI);
  for (let i = 0; i < 12; i++) {
    const f = E - e * Math.sin(E) - m;
    if (Math.abs(f) < 1e-8) break;
    if (f > 0) hi = E;
    else lo = E;
    const fp = 1 - e * Math.cos(E);
    let next = fp > 1e-6 ? E - f / fp : (lo + hi) / 2;
    if (next <= lo || next >= hi) next = (lo + hi) / 2;
    E = next;
  }
  return sign < 0 ? TAU - E : E;
}

/**
 * Mounts the Encre Agent easter egg into the given container.
 *
 * @param container - The element into which the stage is appended.
 * @returns A cleanup function that cancels the animation and detaches listeners.
 */
export function mountEasterEgg(container: HTMLElement): () => void {
  ensureStyle();

  const root = document.createElement("div");
  root.className = "ee-root is-badge";

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    || document.documentElement.classList.contains("motion-lite")
    || document.documentElement.classList.contains("motion-off");
  if (calm) root.classList.add("is-calm");

  const initialAccent = resolveThemeAccent();
  let accentHex = initialAccent.accent;
  let accent2Hex = initialAccent.accent2;
  const locale = getLocale();
  const isZh = locale === "zh" || locale === "zh-Hant";
  const isRtl = locale === "ar" || locale === "he";
  const eggStrings = eggStringsFor(locale);
  const copy = eggStrings.copy;
  const hud = eggStrings.hud;
  const daysSinceJ2000 = (Date.now() - J2000_MS) / 86400000;

  root.style.setProperty("--ee-accent", accentHex);
  root.style.setProperty("--ee-accent-2", accent2Hex);

  root.innerHTML = `
    <canvas class="ee-sky" aria-hidden="true"></canvas>
    <canvas class="ee-gl" aria-hidden="true"></canvas>
    <canvas class="ee-canvas" aria-hidden="true"></canvas>
    <div class="ee-vignette"></div>
    <div class="ee-badge-layer">
      <div class="ee-badge-wrap">
        <svg class="ee-ring" viewBox="0 0 260 260" aria-hidden="true">
          <circle class="ee-ring-base" cx="130" cy="130" r="122"></circle>
          <circle class="ee-ring-progress" cx="130" cy="130" r="122"></circle>
        </svg>
        <div class="ee-badge" role="button" tabindex="0" aria-label="Encre Agent" aria-describedby="ee-hold-hint">
          <span class="ee-badge-mark">${appMarkHtml(44)}</span>
        </div>
      </div>
      <div class="ee-hold-hint" id="ee-hold-hint" dir="${isRtl ? "rtl" : "ltr"}"></div>
    </div>
    <div class="ee-game-ui">
      <div class="ee-hud ee-hud-tl">
        <div class="ee-body-head">
          <span class="ee-body-kind" id="ee-near-kind">${hud.star}</span>
          <span class="ee-body-name" id="ee-near-name" dir="auto">${hud.sun}</span>
          <span class="ee-dim ee-val ee-body-code" id="ee-near-code" dir="ltr">(SOL-000)</span>
        </div>
        <div class="ee-spec">
          <div class="ee-row"><span class="ee-k">${hud.cls}</span><span class="ee-v" id="ee-near-class">G2V</span></div>
          <div class="ee-row"><span class="ee-k">${hud.radius}</span><span class="ee-v ee-val" id="ee-near-radius" dir="ltr">696340 km</span></div>
          <div class="ee-row"><span class="ee-k">${hud.mass}</span><span class="ee-v ee-val" id="ee-near-mass" dir="ltr">1.989e30 kg</span></div>
          <div class="ee-row"><span class="ee-k">${hud.orbit}</span><span class="ee-v ee-orbit-val" id="ee-near-orbit" dir="${isRtl ? "rtl" : "ltr"}">—</span></div>
          <div class="ee-row"><span class="ee-k">${hud.bodies}</span><span class="ee-v ee-val" id="ee-near-bodies" dir="ltr">0 / 34</span></div>
        </div>
      </div>
      <div class="ee-hud ee-hud-bl">
        <div class="ee-tele">
          <div class="ee-stat"><span class="ee-k">${hud.thr}</span><span class="ee-v ee-val" id="ee-thr" dir="ltr">0%</span></div>
          <div class="ee-stat"><span class="ee-k">${hud.zoom}</span><span class="ee-v ee-val" id="ee-zoom" dir="ltr">2.6×</span></div>
          <div class="ee-stat"><span class="ee-k">${hud.vel}</span><span class="ee-v ee-val" id="ee-vel" dir="ltr">0 ${hud.kmPerSec}</span></div>
          <div class="ee-stat"><span class="ee-k">${hud.grav}</span><span class="ee-v ee-val" id="ee-grav" dir="ltr">0.000 m/s²</span></div>
          <div class="ee-stat ee-stat-wide"><span class="ee-k">${hud.pos}</span><span class="ee-v ee-val" id="ee-pos" dir="ltr">&lt; +0.000, +0.000 &gt; ${hud.au}</span></div>
        </div>
      </div>
      <div class="ee-hud ee-hint" id="ee-hint" dir="auto"></div>
      <div class="ee-orient" id="ee-orient">
        <div class="ee-axes" id="ee-axes" aria-hidden="true">
          <svg viewBox="0 0 72 72">
            <circle class="ee-axes-back" cx="36" cy="36" r="30"></circle>
            <circle class="ee-axes-normal" id="ee-axes-normal" cx="36" cy="36" r="5.2" style="display:none"></circle>
            <g class="ee-axis ee-axis-x">
              <line id="ee-axis-x-line" x1="36" y1="36" x2="36" y2="36"></line>
              <polygon id="ee-axis-x-head" points=""></polygon>
              <text id="ee-axis-x-label" x="36" y="36">X</text>
            </g>
            <g class="ee-axis ee-axis-y">
              <line id="ee-axis-y-line" x1="36" y1="36" x2="36" y2="36"></line>
              <polygon id="ee-axis-y-head" points=""></polygon>
              <text id="ee-axis-y-label" x="36" y="36">Y</text>
            </g>
            <g class="ee-axis ee-axis-z">
              <line id="ee-axis-z-line" x1="36" y1="36" x2="36" y2="36"></line>
              <polygon id="ee-axis-z-head" points=""></polygon>
              <text id="ee-axis-z-label" x="36" y="36">Z</text>
            </g>
            <circle class="ee-axes-origin" cx="36" cy="36" r="1.7"></circle>
          </svg>
        </div>
        <button class="ee-view-reset" id="ee-view-reset" type="button" aria-label="${hud.resetView}" title="${hud.resetView}">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M2.1 2.6v3.8h3.8" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"></path>
            <path d="M2.9 9.7a5.3 5.3 0 1 0 1.2-5.3L2.1 6.4" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"></path>
          </svg>
          <span>${hud.resetView}</span>
        </button>
      </div>
      <div class="ee-nav" id="ee-nav">
        <div class="ee-targets" id="ee-targets" aria-hidden="true">
          <div class="ee-targets-list" id="ee-targets-list" role="listbox" aria-label="${hud.selectTarget}"></div>
        </div>
        <div class="ee-nav-bar">
          <button class="ee-nav-go" id="ee-nav-go" type="button" aria-label="${hud.autoNavigate}" aria-pressed="false" title="${hud.autoNavigate}">
            <span class="ee-nav-bearing" aria-hidden="true">
              <svg viewBox="0 0 32 32">
                <g id="ee-nav-arrow">
                  <path class="ee-nav-arrow-trail" d="M16 29.4 L12.3 17.2 L16 19.4 L19.7 17.2 Z"></path>
                  <path class="ee-nav-arrow-head" d="M16 2.6 L22.2 20.4 L16 17.1 L9.8 20.4 Z"></path>
                </g>
              </svg>
            </span>
          </button>
          <button class="ee-nav-main" id="ee-nav-trigger" type="button" aria-haspopup="listbox" aria-expanded="false" aria-controls="ee-targets-list" aria-label="${hud.selectTarget}" title="${hud.selectTarget}">
            <span class="ee-nav-label">
              <span class="ee-nav-target" id="ee-nav-target" dir="auto">${hud.sun}</span>
              <span class="ee-nav-dist" id="ee-nav-dist" dir="ltr">0.000 ${hud.au}</span>
            </span>
            <span class="ee-nav-chevron" aria-hidden="true">
              <svg viewBox="0 0 10 10"><path d="M2.2 3.8 L5 6.6 L7.8 3.8" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"></path></svg>
            </span>
          </button>
        </div>
      </div>
      <div class="ee-finale" id="ee-finale" aria-hidden="true">
        <div class="ee-finale-quote-wrap" id="ee-finale-quote-wrap" dir="${isRtl ? "rtl" : "ltr"}">
          <blockquote class="ee-finale-quote" id="ee-finale-quote" dir="auto"></blockquote>
        </div>
      </div>
      <div class="ee-toast" id="ee-toast">
        <div class="ee-toast-title" id="ee-toast-title" dir="auto"></div>
        <div class="ee-toast-sub" id="ee-toast-sub" dir="auto"></div>
      </div>
      <div class="ee-veil" aria-hidden="true"></div>
    </div>
  `;

  container.appendChild(root);

  function q<T extends Element>(selector: string): T {
    return root.querySelector(selector) as T;
  }

  const removeRoot = (): void => {
    root.remove();
    if (!document.querySelector(".ee-root")) document.getElementById(STYLE_ID)?.remove();
  };

  const skyCanvas = q<HTMLCanvasElement>(".ee-sky");
  const glCanvas = q<HTMLCanvasElement>(".ee-gl");
  const canvas = q<HTMLCanvasElement>(".ee-canvas");
  if (!skyCanvas.getContext("2d") || !canvas.getContext("2d")) {
    removeRoot();
    return () => {};
  }
  let stage: SpaceStage;
  try {
    stage = new SpaceStage(skyCanvas, glCanvas, canvas, accentHex, accent2Hex);
  } catch {
    removeRoot();
    return () => {};
  }
  // Keep the stage and controls on the live theme accent when the skin or
  // light/dark mode flips while the easter egg is mounted.
  const themeObserver = new MutationObserver(() => {
    const next = resolveThemeAccent();
    accentHex = next.accent;
    accent2Hex = next.accent2;
    root.style.setProperty("--ee-accent", accentHex);
    root.style.setProperty("--ee-accent-2", accent2Hex);
    stage.setAccent(accentHex, accent2Hex);
  });
  themeObserver.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme", "data-skin"],
  });

  const badgeEl = q<HTMLDivElement>(".ee-badge");
  const ringProgress = q<SVGCircleElement>(".ee-ring-progress");
  const holdHintEl = q<HTMLDivElement>(".ee-hold-hint");
  const hudHintEl = q<HTMLDivElement>("#ee-hint");
  const resetViewBtn = q<HTMLButtonElement>("#ee-view-reset");
  const navEl = q<HTMLDivElement>("#ee-nav");
  const navGo = q<HTMLButtonElement>("#ee-nav-go");
  const navTrigger = q<HTMLButtonElement>("#ee-nav-trigger");
  const navArrow = q<SVGGElement>("#ee-nav-arrow");
  const navTargetEl = q<HTMLSpanElement>("#ee-nav-target");
  const navDistEl = q<HTMLSpanElement>("#ee-nav-dist");
  const targetsEl = q<HTMLDivElement>("#ee-targets");
  const targetsListEl = q<HTMLDivElement>("#ee-targets-list");
  const targetRowEls = new Map<string, HTMLButtonElement>();
  const toastEl = q<HTMLDivElement>("#ee-toast");
  const toastTitleEl = q<HTMLDivElement>("#ee-toast-title");
  const toastSubEl = q<HTMLDivElement>("#ee-toast-sub");
  const finaleEl = q<HTMLDivElement>("#ee-finale");
  const finaleQuoteWrapEl = q<HTMLDivElement>("#ee-finale-quote-wrap");
  const finaleQuoteEl = q<HTMLElement>("#ee-finale-quote");
  const axesNormalEl = q<SVGCircleElement>("#ee-axes-normal");
  const axisRefs = (["x", "y", "z"] as const).map((key) => ({
    key,
    line: q<SVGLineElement>(`#ee-axis-${key}-line`),
    head: q<SVGPolygonElement>(`#ee-axis-${key}-head`),
    label: q<SVGTextElement>(`#ee-axis-${key}-label`),
  }));

  const nearKind = q<HTMLElement>("#ee-near-kind");
  const nearName = q<HTMLElement>("#ee-near-name");
  const nearCode = q<HTMLElement>("#ee-near-code");
  const nearClass = q<HTMLElement>("#ee-near-class");
  const nearRadius = q<HTMLElement>("#ee-near-radius");
  const nearMass = q<HTMLElement>("#ee-near-mass");
  const nearOrbit = q<HTMLElement>("#ee-near-orbit");
  const nearBodies = q<HTMLElement>("#ee-near-bodies");
  const thrEl = q<HTMLElement>("#ee-thr");
  const posEl = q<HTMLElement>("#ee-pos");
  const velEl = q<HTMLElement>("#ee-vel");
  const zoomEl = q<HTMLElement>("#ee-zoom");
  const gravEl = q<HTMLElement>("#ee-grav");

  const textCache = new WeakMap<HTMLElement, string>();
  function setText(node: HTMLElement, value: string): void {
    if (textCache.get(node) === value) return;
    textCache.set(node, value);
    node.textContent = value;
  }
  setText(holdHintEl, copy.holdHint);
  setText(hudHintEl, copy.hudHint);

  let disposed = false;

  const RING_C = 2 * Math.PI * 122;
  ringProgress.style.strokeDasharray = String(RING_C);
  ringProgress.style.strokeDashoffset = String(RING_C);

  const bodies: Body[] = [
    {
      id: "sun",
      name: "SUN",
      code: "SOL-000",
      kind: "star",
      kindLabel: "STAR",
      cls: "G2V",
      radiusDisp: "696340 km",
      mass: "1.989e30 kg",
      orbitDisp: "GALACTIC · 230 Myr",
      radius: 11.5,
      aAU: 0,
      e: 0,
      periodDays: 1,
      L0: 0,
      peri: 0,
      color: "#ffcf6e",
      light: "#fff8e6",
      taglineEn: "99.86% of the Solar System's mass.",
      taglineZh: "太阳系 99.86% 的质量都在这里",
      discoveryEn: "THE SUN",
      discoveryZh: "太阳",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "mercury",
      name: "MERCURY",
      code: "SOL-001",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "TERRESTRIAL",
      radiusDisp: "2439.7 km",
      mass: "3.301e23 kg",
      orbitDisp: "0.387 AU · 87.97 d",
      radius: 1.4,
      aAU: 0.38709893,
      e: 0.20563069,
      periodDays: 87.9691,
      L0: 252.25084,
      peri: 77.45645,
      color: "#a49c92",
      light: "#d6cec2",
      taglineEn: "Smallest planet — a year lasts just 88 days.",
      taglineZh: "最小的行星 一年只有 88 天",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "venus",
      name: "VENUS",
      code: "SOL-002",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "TERRESTRIAL",
      radiusDisp: "6051.8 km",
      mass: "4.867e24 kg",
      orbitDisp: "0.723 AU · 224.7 d",
      radius: 2.35,
      aAU: 0.72333199,
      e: 0.00677323,
      periodDays: 224.701,
      L0: 181.97973,
      peri: 131.53298,
      color: "#d9b47a",
      light: "#f6e6bb",
      taglineEn: "Hottest world — 464 °C beneath thick clouds.",
      taglineZh: "最炽热的行星 云层下约 464 摄氏度",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "earth",
      name: "EARTH",
      code: "SOL-003",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "TERRESTRIAL",
      radiusDisp: "6371 km",
      mass: "5.972e24 kg",
      orbitDisp: "1.000 AU · 365.26 d",
      radius: 2.65,
      aAU: 1.00000011,
      e: 0.01671022,
      periodDays: 365.256,
      L0: 100.46435,
      peri: 102.94719,
      color: "#2f78d0",
      light: "#7fc4ff",
      taglineEn: "You are here. Pale blue dot.",
      taglineZh: "你在这里 一颗暗淡的蓝点",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "moon",
      name: "MOON",
      code: "SOL-003a",
      kind: "moon",
      kindLabel: "SATELLITE",
      cls: "NATURAL SATELLITE",
      radiusDisp: "1737 km",
      mass: "7.342e22 kg",
      orbitDisp: "0.003 AU · 27.32 d",
      radius: 0.78,
      aAU: 0.00257,
      e: 0,
      periodDays: 27.3217,
      L0: 218,
      peri: 0,
      parent: "earth",
      moonOrbitPx: 7.5,
      color: "#b9bdc6",
      light: "#eef1f6",
      taglineEn: "Tranquility Base, 1969.",
      taglineZh: "静海基地 1969 年人类首次登月",
      discoveryEn: "MOON · APOLLO 11",
      discoveryZh: "月球 阿波罗 11 号",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "mars",
      name: "MARS",
      code: "SOL-004",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "TERRESTRIAL",
      radiusDisp: "3389.5 km",
      mass: "6.417e23 kg",
      orbitDisp: "1.524 AU · 686.98 d",
      radius: 1.9,
      aAU: 1.52366231,
      e: 0.09341233,
      periodDays: 686.98,
      L0: 355.45332,
      peri: 336.04084,
      color: "#a54a2d",
      light: "#e08a62",
      taglineEn: "The red planet, home to Olympus Mons.",
      taglineZh: "红色星球 拥有太阳系最高的奥林匹斯山",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "ceres",
      name: "CERES",
      code: "SOL-005",
      kind: "dwarf",
      kindLabel: "DWARF",
      cls: "DWARF PLANET",
      radiusDisp: "473 km",
      mass: "9.39e20 kg",
      orbitDisp: "2.77 AU · 4.60 y",
      radius: 0.85,
      aAU: 2.7675,
      e: 0.0758,
      periodDays: 1681.6,
      L0: 95.99,
      peri: 153.88,
      color: "#8d8073",
      light: "#c6b7a6",
      taglineEn: "The asteroid belt's largest resident.",
      taglineZh: "小行星带里最大的天体",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "jupiter",
      name: "JUPITER",
      code: "SOL-006",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "GAS GIANT",
      radiusDisp: "69911 km",
      mass: "1.898e27 kg",
      orbitDisp: "5.20 AU · 11.86 y",
      radius: 7.4,
      aAU: 5.20336301,
      e: 0.04839266,
      periodDays: 4332.589,
      L0: 34.40438,
      peri: 14.75385,
      color: "#c49a70",
      light: "#ecd9bd",
      taglineEn: "Great Red Spot — a storm older than 350 years.",
      taglineZh: "大红斑风暴已经刮了 350 多年",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "saturn",
      name: "SATURN",
      code: "SOL-007",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "GAS GIANT",
      radiusDisp: "58232 km",
      mass: "5.683e26 kg",
      orbitDisp: "9.54 AU · 29.46 y",
      radius: 6.2,
      aAU: 9.53707032,
      e: 0.0541506,
      periodDays: 10759.22,
      L0: 49.94432,
      peri: 92.43194,
      color: "#c9ab7a",
      light: "#f1e0b8",
      taglineEn: "Rings of ice and rock, 282,000 km wide.",
      taglineZh: "冰与岩石组成的星环 宽约 28.2 万公里",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "uranus",
      name: "URANUS",
      code: "SOL-008",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "ICE GIANT",
      radiusDisp: "25362 km",
      mass: "8.681e25 kg",
      orbitDisp: "19.19 AU · 84.01 y",
      radius: 4.1,
      aAU: 19.19126393,
      e: 0.04716771,
      periodDays: 30688.5,
      L0: 313.23218,
      peri: 170.96424,
      color: "#7fc4cf",
      light: "#cbf3f6",
      taglineEn: "Tipped on its side — it rolls around the Sun.",
      taglineZh: "自转轴几乎躺倒 像滚球一样绕太阳转",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "neptune",
      name: "NEPTUNE",
      code: "SOL-009",
      kind: "planet",
      kindLabel: "PLANET",
      cls: "ICE GIANT",
      radiusDisp: "24622 km",
      mass: "1.024e26 kg",
      orbitDisp: "30.07 AU · 164.8 y",
      radius: 4,
      aAU: 30.06896348,
      e: 0.00858587,
      periodDays: 60189,
      L0: 304.88003,
      peri: 44.97135,
      color: "#3f6fd6",
      light: "#8ab6ff",
      taglineEn: "Fastest winds in the Solar System — 2,100 km/h.",
      taglineZh: "太阳系最快的风 时速约 2100 公里",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "pluto",
      name: "PLUTO",
      code: "SOL-010",
      kind: "dwarf",
      kindLabel: "DWARF",
      cls: "DWARF PLANET",
      radiusDisp: "1188.3 km",
      mass: "1.303e22 kg",
      orbitDisp: "39.48 AU · 248 y",
      radius: 1.25,
      aAU: 39.48168677,
      e: 0.24880766,
      periodDays: 90560,
      L0: 238.92881,
      peri: 224.06676,
      color: "#b08a6a",
      light: "#e3c4a6",
      taglineEn: "Tombaugh Regio — the heart on the edge of the system.",
      taglineZh: "汤博区 太阳系边缘的心形冰原",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "halley",
      name: "1P/HALLEY",
      code: "1P",
      kind: "comet",
      kindLabel: "COMET",
      cls: "PERIODIC COMET",
      radiusDisp: "11 km",
      mass: "2.2e14 kg",
      orbitDisp: "17.83 AU · 75.3 y",
      radius: 0.95,
      aAU: 17.834,
      e: 0.96714,
      periodDays: 27510,
      // Mean longitude L0 = M(J2000) + longitude of perihelion, using the real
      // 1986 perihelion epoch: at J2000 M ≈ 66.4°, and by late 2026 Halley is
      // just past its 2023 aphelion (~35 AU), falling back toward the Sun.
      L0: 236.15,
      peri: 169.75,
      color: "#bfe9ff",
      light: "#f2fbff",
      taglineEn: "Next perihelion: July 2061.",
      taglineZh: "下次回归近日点 2061 年 7 月",
      discoveryEn: "1P/HALLEY",
      discoveryZh: "哈雷彗星",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 0,
    },
    {
      id: "voyager1",
      name: "VOYAGER 1",
      code: "VGR-1",
      kind: "probe",
      kindLabel: "PROBE",
      cls: "INTERSTELLAR PROBE",
      radiusDisp: "3.7 m",
      mass: "722 kg",
      orbitDisp: "167 AU · escaping",
      // Display/hitbox radius sized to the billboard sprite (main bus, dish and
      // booms) so the target ring, label and collision bubble frame it cleanly.
      radius: 5,
      aAU: 167.4,
      e: 0,
      periodDays: 1,
      L0: 0,
      peri: 0,
      escapeBaseAU: 167.4,
      escapeRate: 3.57,
      escapeAngleDeg: 205,
      color: "#ffd98a",
      light: "#fff3cf",
      taglineEn: "The Golden Record — still calling home.",
      taglineZh: "带着金色唱片 仍在向地球呼叫",
      discoveryEn: "VOYAGER 1 · GOLDEN RECORD",
      discoveryZh: "旅行者 1 号 金色唱片",
      discovered: false,
      lastBump: -10000,
      wx: 0,
      wy: 0,
      rAU: 167.4,
    },
  ];
  // Major moons, belt asteroids and Kuiper-belt dwarfs. Their orbits use
  // real periods/distances; parented moons are positioned around their planet
  // in the same compressed visual frame as the planets.
  const minor = (b: {
    id: string; name: string; code: string; kind: BodyKind; kindLabel: string; cls: string;
    radiusDisp: string; mass: string; orbitDisp: string; radius: number; color: string; light: string;
    taglineEn: string; taglineZh: string; periodDays: number; L0: number;
    aAU?: number; e?: number; peri?: number; parent?: string; moonOrbitPx?: number;
    discoveryEn?: string; discoveryZh?: string;
  }): Body => ({
    aAU: 0, e: 0, peri: 0,
    discovered: false, lastBump: -10000, wx: 0, wy: 0, rAU: 0,
    ...b,
  });
  bodies.splice(bodies.length - 2, 0, ...[
    {
      id: "phobos", name: "PHOBOS", code: "SOL-004a", kind: "moon", kindLabel: "SATELLITE",
      cls: "MARTIAN MOON", radiusDisp: "11.3 km", mass: "1.066e16 kg", orbitDisp: "9,376 km · 7.66 h",
      radius: 0.5, color: "#7d6a5f", light: "#c4ada0", parent: "mars", moonOrbitPx: 4.2,
      periodDays: 0.31891, L0: 40,
      taglineEn: "Spiralling inward — doomed in ~50 Myr.",
      taglineZh: "正在慢慢坠向火星 约 5000 万年后解体",
      },
    {
      id: "deimos", name: "DEIMOS", code: "SOL-004b", kind: "moon", kindLabel: "SATELLITE",
      cls: "MARTIAN MOON", radiusDisp: "6.2 km", mass: "1.476e15 kg", orbitDisp: "23,463 km · 1.26 d",
      radius: 0.44, color: "#8a7767", light: "#cbb6a4", parent: "mars", moonOrbitPx: 5.4,
      periodDays: 1.263, L0: 210,
      taglineEn: "Tiny, smooth and drifting away from Mars.",
      taglineZh: "又小又平滑 正慢慢远离火星",
      },
    {
      id: "vesta", name: "VESTA", code: "AST-004", kind: "dwarf", kindLabel: "ASTEROID",
      cls: "MAIN-BELT ASTEROID", radiusDisp: "262.7 km", mass: "2.59e20 kg", orbitDisp: "2.36 AU · 3.63 y",
      radius: 0.8, aAU: 2.3615, e: 0.0887, periodDays: 1325.75, L0: 307, peri: 150.8,
      color: "#8f877b", light: "#cfc5b4",
      taglineEn: "Second-largest asteroid — a protoplanet core.",
      taglineZh: "小行星带第二大天体 留着原行星核的痕迹",
      },
    {
      id: "pallas", name: "PALLAS", code: "AST-002", kind: "dwarf", kindLabel: "ASTEROID",
      cls: "MAIN-BELT ASTEROID", radiusDisp: "256 km", mass: "2.04e20 kg", orbitDisp: "2.77 AU · 4.62 y",
      radius: 0.72, aAU: 2.773, e: 0.231, periodDays: 1687, L0: 280, peri: 310.9,
      color: "#777d80", light: "#c2cbd0",
      taglineEn: "Highly inclined, water-rich and cratered.",
      taglineZh: "轨道倾斜很大 表面富含含水矿物",
      },
    {
      id: "hygiea", name: "HYGIEA", code: "AST-010", kind: "dwarf", kindLabel: "ASTEROID",
      cls: "MAIN-BELT ASTEROID", radiusDisp: "216.5 km", mass: "8.67e19 kg", orbitDisp: "3.14 AU · 5.56 y",
      radius: 0.68, aAU: 3.14, e: 0.112, periodDays: 2038, L0: 285, peri: 312.3,
      color: "#5f5f66", light: "#a9abb5",
      taglineEn: "Round enough to count as a dwarf planet candidate.",
      taglineZh: "外形近乎球形 是矮行星候选体",
      },
    {
      id: "io", name: "IO", code: "SOL-006a", kind: "moon", kindLabel: "SATELLITE",
      cls: "GALILEAN MOON", radiusDisp: "1821.6 km", mass: "8.932e22 kg", orbitDisp: "421,700 km · 1.77 d",
      radius: 1.15, color: "#d6b65a", light: "#fff0a8", parent: "jupiter", moonOrbitPx: 11.8,
      periodDays: 1.769, L0: 120, discoveryEn: "IO · VOLCANIC MOON", discoveryZh: "木卫一 火山世界",
      taglineEn: "Most volcanic world in the Solar System.",
      taglineZh: "太阳系火山活动最剧烈的天体",
      },
    {
      id: "europa", name: "EUROPA", code: "SOL-006b", kind: "moon", kindLabel: "SATELLITE",
      cls: "GALILEAN MOON", radiusDisp: "1560.8 km", mass: "4.800e22 kg", orbitDisp: "671,034 km · 3.55 d",
      radius: 1.05, color: "#cfdbe2", light: "#f2fbff", parent: "jupiter", moonOrbitPx: 15.0,
      periodDays: 3.551, L0: 250, discoveryEn: "EUROPA · OCEAN MOON", discoveryZh: "木卫二 冰下海洋",
      taglineEn: "A global ocean hides beneath its ice shell.",
      taglineZh: "冰壳之下藏着一片全球海洋",
      },
    {
      id: "ganymede", name: "GANYMEDE", code: "SOL-006c", kind: "moon", kindLabel: "SATELLITE",
      cls: "GALILEAN MOON", radiusDisp: "2634.1 km", mass: "1.482e23 kg", orbitDisp: "1,070,412 km · 7.15 d",
      radius: 1.45, color: "#9a8b7d", light: "#d6c8b8", parent: "jupiter", moonOrbitPx: 19.0,
      periodDays: 7.155, L0: 30, discoveryEn: "GANYMEDE · LARGEST MOON", discoveryZh: "木卫三 最大卫星",
      taglineEn: "Bigger than Mercury — and has its own magnetosphere.",
      taglineZh: "比水星还大 还有自己的磁场",
      },
    {
      id: "callisto", name: "CALLISTO", code: "SOL-006d", kind: "moon", kindLabel: "SATELLITE",
      cls: "GALILEAN MOON", radiusDisp: "2410.3 km", mass: "1.076e23 kg", orbitDisp: "1,882,700 km · 16.69 d",
      radius: 1.35, color: "#6f6259", light: "#b8a898", parent: "jupiter", moonOrbitPx: 24.2,
      periodDays: 16.689, L0: 170,
      taglineEn: "The most heavily cratered object known.",
      taglineZh: "已知撞击坑最密集的天体",
      },
    {
      id: "enceladus", name: "ENCELADUS", code: "SOL-007a", kind: "moon", kindLabel: "SATELLITE",
      cls: "SATURNIAN MOON", radiusDisp: "252.1 km", mass: "1.080e20 kg", orbitDisp: "237,948 km · 1.37 d",
      radius: 0.7, color: "#e6edf2", light: "#ffffff", parent: "saturn", moonOrbitPx: 9.6,
      periodDays: 1.370, L0: 85, discoveryEn: "ENCELADUS · ICE GEYSERS", discoveryZh: "土卫二 冰喷泉",
      taglineEn: "Geysers of water ice jet from its south pole.",
      taglineZh: "南极正喷出巨大的水冰羽流",
      },
    {
      id: "titan", name: "TITAN", code: "SOL-007b", kind: "moon", kindLabel: "SATELLITE",
      cls: "SATURNIAN MOON", radiusDisp: "2574.7 km", mass: "1.345e23 kg", orbitDisp: "1,221,870 km · 15.95 d",
      radius: 1.35, color: "#d39a55", light: "#ffd9a0", parent: "saturn", moonOrbitPx: 15.2,
      periodDays: 15.945, L0: 300, discoveryEn: "TITAN · THICK ATMOSPHERE", discoveryZh: "土卫六 浓厚大气",
      taglineEn: "Lakes of liquid methane beneath orange haze.",
      taglineZh: "橙色雾霭下流淌着液态甲烷湖泊",
      },
    {
      id: "miranda", name: "MIRANDA", code: "SOL-008a", kind: "moon", kindLabel: "SATELLITE",
      cls: "URANIAN MOON", radiusDisp: "235.8 km", mass: "6.59e19 kg", orbitDisp: "129,390 km · 1.41 d",
      radius: 0.58, color: "#9aa0a8", light: "#d4dbe4", parent: "uranus", moonOrbitPx: 7.0,
      periodDays: 1.413, L0: 20,
      taglineEn: "A patchwork moon with cliffs up to 20 km high.",
      taglineZh: "表面支离破碎 悬崖最高可达 20 公里",
      },
    {
      id: "ariel", name: "ARIEL", code: "SOL-008b", kind: "moon", kindLabel: "SATELLITE",
      cls: "URANIAN MOON", radiusDisp: "578.9 km", mass: "1.353e21 kg", orbitDisp: "191,020 km · 2.52 d",
      radius: 0.8, color: "#aab0b8", light: "#e0e6ee", parent: "uranus", moonOrbitPx: 8.8,
      periodDays: 2.520, L0: 140,
      taglineEn: "The brightest and youngest of Uranus's major moons.",
      taglineZh: "天王星大卫星里最明亮年轻的一颗",
      },
    {
      id: "titania", name: "TITANIA", code: "SOL-008c", kind: "moon", kindLabel: "SATELLITE",
      cls: "URANIAN MOON", radiusDisp: "788.4 km", mass: "3.527e21 kg", orbitDisp: "435,910 km · 8.71 d",
      radius: 1.0, color: "#938a83", light: "#cbc2ba", parent: "uranus", moonOrbitPx: 11.2,
      periodDays: 8.706, L0: 270,
      taglineEn: "Largest moon of Uranus, cut by huge canyons.",
      taglineZh: "天王星最大的卫星 遍布巨大峡谷",
      },
    {
      id: "oberon", name: "OBERON", code: "SOL-008d", kind: "moon", kindLabel: "SATELLITE",
      cls: "URANIAN MOON", radiusDisp: "761.4 km", mass: "3.014e21 kg", orbitDisp: "583,520 km · 13.46 d",
      radius: 0.95, color: "#7d746e", light: "#b9afa7", parent: "uranus", moonOrbitPx: 13.4,
      periodDays: 13.463, L0: 70,
      taglineEn: "Ancient, dark and pocked with bright craters.",
      taglineZh: "古老幽暗 撞击坑底部泛着亮色",
      },
    {
      id: "triton", name: "TRITON", code: "SOL-009a", kind: "moon", kindLabel: "SATELLITE",
      cls: "NEPTUNIAN MOON", radiusDisp: "1353.4 km", mass: "2.139e22 kg", orbitDisp: "354,759 km · 5.88 d ↺",
      radius: 1.2, color: "#b6a9ac", light: "#eadde0", parent: "neptune", moonOrbitPx: 9.8,
      periodDays: -5.877, L0: 190, discoveryEn: "TRITON · RETROGRADE MOON", discoveryZh: "海卫一 逆行卫星",
      taglineEn: "Orbits backwards — likely a captured Kuiper object.",
      taglineZh: "逆行公转 可能是被捕获的柯伊伯带天体",
      },
    {
      id: "charon", name: "CHARON", code: "SOL-010a", kind: "moon", kindLabel: "SATELLITE",
      cls: "PLUTONIAN MOON", radiusDisp: "606 km", mass: "1.586e21 kg", orbitDisp: "19,591 km · 6.39 d",
      radius: 0.72, color: "#9c9a98", light: "#d4d2cf", parent: "pluto", moonOrbitPx: 4.4,
      periodDays: 6.387, L0: 100,
      taglineEn: "Half Pluto's size — they are a double world.",
      taglineZh: "直径约为冥王星一半 是一对双天体",
      },
    {
      id: "haumea", name: "HAUMEA", code: "KBO-136108", kind: "dwarf", kindLabel: "DWARF",
      cls: "KUIPER-BELT DWARF", radiusDisp: "~780 km", mass: "4.006e21 kg", orbitDisp: "43.1 AU · 284 y",
      radius: 1.05, aAU: 43.13, e: 0.191, periodDays: 103660, L0: 248, peri: 239.0,
      color: "#b9c4cf", light: "#e2ecf5", discoveryEn: "HAUMEA · RINGED DWARF", discoveryZh: "妊神星 带环矮行星",
      taglineEn: "Spins in under 4 hours and has a thin ring.",
      taglineZh: "不到 4 小时自转一圈 还带着一条细环",
      },
    {
      id: "makemake", name: "MAKEMAKE", code: "KBO-136472", kind: "dwarf", kindLabel: "DWARF",
      cls: "KUIPER-BELT DWARF", radiusDisp: "~715 km", mass: "3.1e21 kg", orbitDisp: "45.4 AU · 306 y",
      radius: 1.05, aAU: 45.43, e: 0.159, periodDays: 112900, L0: 79, peri: 295.0,
      color: "#a97a63", light: "#e2b69b",
      taglineEn: "Second-brightest Kuiper-belt object after Pluto.",
      taglineZh: "柯伊伯带中仅次于冥王星的第二亮天体",
      },
    {
      id: "eris", name: "ERIS", code: "KBO-136199", kind: "dwarf", kindLabel: "DWARF",
      cls: "SCATTERED-DISC DWARF", radiusDisp: "1163 km", mass: "1.646e22 kg", orbitDisp: "67.8 AU · 558 y",
      radius: 1.35, aAU: 67.78, e: 0.4407, periodDays: 203830, L0: 358.0, peri: 187.4,
      color: "#b7c0ca", light: "#e4edf5", discoveryEn: "ERIS · EDGE OF THE KUIPER BELT", discoveryZh: "阋神星 柯伊伯带外缘",
      taglineEn: "More massive than Pluto — the reason it was reclassified.",
      taglineZh: "质量比冥王星还大 让冥王星被重新分类",
      },
  ].map((d) => minor(d as Parameters<typeof minor>[0])));
  // Localize body names, classifications, taglines, discovery titles and orbit
  // summaries from the complete per-locale table before HUD, toast and canvas
  // labels read them.
  {
    const tr = (text: string): string => (locale === "zh-Hant" ? toHant(text) : text);
    for (const body of bodies) {
      if (body.kind === "star") {
        body.mu = SUN_MU * (parseMassKg(body.mass) / SUN_MASS_KG);
      } else if (body.kind !== "probe") {
        body.mu = LOCAL_SURFACE_GRAVITY * body.radius * body.radius;
      }
      const id = body.id as keyof typeof eggStrings.names;
      body.name = eggStrings.names[id] ?? body.name;
      body.kindLabel = eggStrings.kinds[body.kindLabel as EggKindLabel] ?? body.kindLabel;
      body.cls = eggStrings.classes[body.cls as EggClassLabel] ?? body.cls;
      body.tagline = eggStrings.taglines[id] ?? body.taglineEn;
      body.discovery = eggStrings.discoveries[id] ?? body.discoveryEn;
      if (isZh) {
        body.radiusDisp = tr(localizeUnitZh(body.radiusDisp));
        body.mass = tr(localizeUnitZh(body.mass));
        body.orbitDisp = tr(localizeOrbitZh(body.orbitDisp));
      }
      if (body.id === "sun") body.orbitDisp = copy.sunOrbit;
      if (body.id === "voyager1") body.orbitDisp = copy.voyagerOrbit;
    }
  }
  const bodiesById = new Map<string, Body>(bodies.map((body) => [body.id, body]));
  // Local co-moving frame radii: planets and dwarfs cover their moon systems
  // (Earth additionally covers the 11.5 px homecoming orbit); moons use a
  // narrow sphere of influence so a flyby feels the moon itself rather than
  // dragging its parent planet's whole frame along.
  for (const body of bodies) {
    if (body.kind === "star" || body.kind === "probe" || !(body.mu && body.mu > 0)) continue;
    if (body.parent) {
      body.frameRadius = Math.max(body.radius * 2.6, (body.moonOrbitPx ?? 0) * 0.42);
    } else {
      let maxMoonOrbit = 0;
      for (const other of bodies) {
        if (other.parent === body.id) maxMoonOrbit = Math.max(maxMoonOrbit, other.moonOrbitPx ?? 0);
      }
      let frameR = Math.max(body.radius * 6, maxMoonOrbit + 4.5);
      if (body.id === "earth") frameR = Math.max(frameR, HOME_ORBIT_PX * 2.45);
      body.frameRadius = Math.min(frameR, 34);
    }
  }
  // Navigation targets are ordered radially from the Sun outward. Moons inherit
  // their parent's heliocentric distance and sit directly after that parent,
  // ordered by their own lunar orbit radius, so the picker reads like a journey
  // out of the Solar System instead of grouping bodies by kind.
  const bodyOrderIndex = new Map<Body, number>(bodies.map((body, index) => [body, index]));
  function navOrderInfo(body: Body): { au: number; depth: number } {
    let root = body;
    let depth = 0;
    while (root.parent && depth < 4) {
      const parent = bodiesById.get(root.parent);
      if (!parent) break;
      root = parent;
      depth += 1;
    }
    const au = root.aAU > 0 ? root.aAU : (root.rAU || 0);
    return { au, depth };
  }
  const navBodies: Body[] = [...bodies].sort((a, b) => {
    const ka = navOrderInfo(a);
    const kb = navOrderInfo(b);
    if (ka.au !== kb.au) return ka.au - kb.au;
    if (ka.depth !== kb.depth) return ka.depth - kb.depth;
    const ma = a.moonOrbitPx ?? -1;
    const mb = b.moonOrbitPx ?? -1;
    if (ma !== mb) return ma - mb;
    return (bodyOrderIndex.get(a) ?? 0) - (bodyOrderIndex.get(b) ?? 0);
  });
  const earthBody = bodiesById.get("earth") as Body;
  const moonBody = bodiesById.get("moon") as Body;

  let simDays = 0;
  let visited = 0;
  let allExplored = false;
  // Completion finale: a quiet, timed sequence of star-exploration quotes;
  // once every body is explored it can be replayed with G.
  let finaleOn = false;
  let finaleQuoteIndex = 0;
  let finaleQuoteStartedAt = 0;
  let finaleQuoteSwapAt = 0;
  let finaleQuoteDurationMs = FINALE_QUOTE_MIN_MS;
  let finaleQuoteSwapping = false;
  // Completion homecoming flies back under autopilot while the quotes play,
  // then parks the ship in a temporary prograde orbit around Earth until the
  // user thrusts away.
  let homeState: "idle" | "returning" | "orbiting" = "idle";
  let homeAngle = -0.55;
  let homeAttempted = false;
  let pendingHomeToast = false;
  let targetIndex = 0;
  let currentTarget: Body = navBodies[0];
  type AutoWaypoint = { x: number; y: number; bodyId: string };
  let targetPickerOpen = false;
  let autoOn = false;
  let autoRouteBodyId: string | null = null;
  let autoRouteSide = 1;
  let autoPath: AutoWaypoint[] = [];
  let autoPathReady = false;
  let zoom = DEFAULT_ZOOM;
  let zoomTarget = DEFAULT_ZOOM;
  // 3D orbital view: right-drag (or Shift+drag) yaws/pitches the ecliptic plane.
  let camYaw = 0;
  let camPitch = 0;
  let camDragging = false;
  let camPointerId = -1;
  let camLastX = 0;
  let camLastY = 0;
  // While orbiting the 3D view we pivot around the Sun (not the ship): the
  // camera anchor switches to world origin, keeping the Sun at a fixed screen
  // offset captured when the drag starts. Thrust / autopilot returns to ship-follow.
  const camOrbit = { sunFocus: false, ox: 0, oy: 0 };
  // Free world-space camera (Shift+right-drag or middle-drag): detaches from
  // both ship and Sun so the view can travel out to distant targets such as
  // Voyager 1, and rotates/zooms around whatever world point it is looking at.
  const camFree = { active: false, x: 0, y: 0 };
  let panDragging = false;
  let panPointerId = -1;
  let panLastX = 0;
  let panLastY = 0;
  let gravAccelMs2 = 0;
  let gravSourceName = "";

  function exitPanDrag(): void {
    panDragging = false;
    panPointerId = -1;
    root.classList.remove("is-panning");
  }

  function exitFreeCamera(): void {
    camFree.active = false;
    exitPanDrag();
  }

  function enterFreeCamera(): void {
    if (camFree.active) return;
    // Start from the world point currently under the viewport center so the
    // first pan drag does not make the scene jump.
    const anchorX = camOrbit.sunFocus ? 0 : ship.x;
    const anchorY = camOrbit.sunFocus ? 0 : ship.y;
    const offX = camOrbit.sunFocus ? camOrbit.ox : 0;
    const offY = camOrbit.sunFocus ? camOrbit.oy : 0;
    const [wdx, wdy] = screenDirToWorld(-offX, -offY, camYaw, camPitch);
    const z = Math.max(zoom, 0.01);
    camFree.x = clamp(anchorX + wdx / z, -FREE_CAM_WORLD_LIMIT, FREE_CAM_WORLD_LIMIT);
    camFree.y = clamp(anchorY + wdy / z, -FREE_CAM_WORLD_LIMIT, FREE_CAM_WORLD_LIMIT);
    camFree.active = true;
    camOrbit.sunFocus = false;
    camOrbit.ox = 0;
    camOrbit.oy = 0;
  }

  function exitSunOrbit(): void {
    if (!camOrbit.sunFocus) return;
    camOrbit.sunFocus = false;
    camOrbit.ox = 0;
    camOrbit.oy = 0;
  }

  function enterSunOrbit(): void {
    if (camOrbit.sunFocus || w < 2 || h < 2) return;
    // Preserve where the Sun currently sits on screen (clamped to the central
    // area so the pivot stays comfortable) and start rotating around it.
    const sunScreen = projectWorldPoint(0, 0, ship.x, ship.y, zoom, camYaw, camPitch, w, h);
    const maxOx = w * 0.32;
    const maxOy = h * 0.32;
    camOrbit.ox = clamp(sunScreen.x - w / 2, -maxOx, maxOx);
    camOrbit.oy = clamp(sunScreen.y - h / 2, -maxOy, maxOy);
    camOrbit.sunFocus = true;
  }

  /** Maps elapsed simulated days to a visually legible elapsed time for slow orbits. */
  function orbitElapsedDays(periodDays: number, elapsedDays: number): number {
    const realSec = Math.abs(periodDays) / GAME_DAYS_PER_SECOND;
    if (realSec <= ORBIT_VISUAL_CUTOFF_SEC) return elapsedDays;
    const visualSec = ORBIT_VISUAL_CUTOFF_SEC
      * Math.pow(realSec / ORBIT_VISUAL_CUTOFF_SEC, ORBIT_VISUAL_SQUASH);
    const elapsedSec = elapsedDays / GAME_DAYS_PER_SECOND;
    return (elapsedSec / visualSec) * Math.abs(periodDays);
  }

  // Voyager 1 integrated state (AU, rad, AU/yr). It escapes radially but still
// feels the Sun's inverse-square pull, so its speed decays and its path bends
// slowly instead of sliding along a fixed straight ray.
  const voyagerOrbit = { rAU: 167.4, angle: 205 * DEG, vr: 3.57, vt: 0.55 };
  const SUN_GM_AU_YR = 39.478;

  function updateBodyPositions(dt = 0): void {
    // Planets, dwarfs, asteroids and comets follow heliocentric Kepler orbits.
    for (const body of bodies) {
      if (body.id === "sun") continue;
      if (body.parent) continue;
      if (body.id === "voyager1") {
        const stepYears = (dt * GAME_DAYS_PER_SECOND * VOYAGER_VISUAL_TIME) / 365.25;
        if (stepYears > 0) {
          const r = Math.max(1, voyagerOrbit.rAU);
          voyagerOrbit.vr += (-SUN_GM_AU_YR / (r * r)) * stepYears;
          voyagerOrbit.angle += (voyagerOrbit.vt / r) * stepYears;
          voyagerOrbit.rAU = r + voyagerOrbit.vr * stepYears;
        }
        const rAU = voyagerOrbit.rAU;
        const angle = voyagerOrbit.angle;
        body.wx = Math.cos(angle) * rAU * AU_PX;
        body.wy = Math.sin(angle) * rAU * AU_PX;
        body.rAU = rAU;
        continue;
      }
      const visualDays = body.id === "halley" ? simDays * HALLEY_VISUAL_BOOST : simDays;
      const days = (body.epochDays ?? daysSinceJ2000) + orbitElapsedDays(body.periodDays, visualDays);
      const meanDeg = (body.L0 - body.peri) + (360 * days) / body.periodDays;
      const E = solveKepler(meanDeg * DEG, body.e);
      const xp = body.aAU * (Math.cos(E) - body.e);
      const yp = body.aAU * Math.sqrt(1 - body.e * body.e) * Math.sin(E);
      const peri = body.peri * DEG;
      const xAU = xp * Math.cos(peri) - yp * Math.sin(peri);
      const yAU = xp * Math.sin(peri) + yp * Math.cos(peri);
      body.wx = xAU * AU_PX;
      body.wy = yAU * AU_PX;
      body.rAU = Math.hypot(xAU, yAU);
    }
    // Natural satellites circle their parent in the visual frame.
    // Real inner moons orbit in hours — at 3 simulated days per second that
    // would whip them around several times per second. Use a compressed but
    // order-preserving visual period (seconds) so every moon reads as a calm,
    // legible orbit; retrograde moons (negative period) keep their direction.
    const elapsedSec = simDays / GAME_DAYS_PER_SECOND;
    for (const body of bodies) {
      if (!body.parent) continue;
      const parent = bodiesById.get(body.parent);
      if (!parent) continue;
      const realDays = Math.abs(body.periodDays);
      const visualPeriodSec = 5.5 + 2.4 * Math.sqrt(Math.max(0.2, realDays));
      const direction = body.periodDays < 0 ? -1 : 1;
      const angle = body.L0 * DEG + direction * (TAU * elapsedSec) / visualPeriodSec;
      const orbit = body.moonOrbitPx ?? 7.5;
      body.wx = parent.wx + Math.cos(angle) * orbit;
      body.wy = parent.wy + Math.sin(angle) * orbit;
      body.rAU = Math.hypot(body.wx, body.wy) / AU_PX;
    }
    // Track each body's visual velocity and acceleration (finite difference
    // from its previous-frame pose). These drive the non-inertial local frame
    // correction: near a planet the ship must inherit the planet's own
    // acceleration so its relative orbit is not torn apart by a uniform
    // solar pull that the slowly-drawn planet does not share.
    for (const body of bodies) {
      if (body.id === "sun") {
        body.prevWx = body.wx;
        body.prevWy = body.wy;
        body.hasKinematics = false;
        continue;
      }
      if (dt <= 1e-4 || body.prevWx === undefined || body.prevWy === undefined) {
        body.prevWx = body.wx;
        body.prevWy = body.wy;
        body.velWx = 0;
        body.velWy = 0;
        body.accWx = 0;
        body.accWy = 0;
        body.hasKinematics = false;
        continue;
      }
      const nvx = (body.wx - body.prevWx) / dt;
      const nvy = (body.wy - body.prevWy) / dt;
      if (body.hasKinematics) {
        const rawAx = clamp((nvx - (body.velWx ?? nvx)) / dt, -600, 600);
        const rawAy = clamp((nvy - (body.velWy ?? nvy)) / dt, -600, 600);
        // Light smoothing removes finite-difference jitter after frame-time
        // hiccups while tracking orbital acceleration within a few frames.
        body.accWx = (body.accWx ?? 0) + (rawAx - (body.accWx ?? 0)) * 0.35;
        body.accWy = (body.accWy ?? 0) + (rawAy - (body.accWy ?? 0)) * 0.35;
      } else {
        body.accWx = 0;
        body.accWy = 0;
      }
      body.velWx = nvx;
      body.velWy = nvy;
      body.hasKinematics = true;
    }
  }

  updateBodyPositions();

  const ship = { x: 0, y: 0, vx: 0, vy: 0, angle: 0 };
  {
    // Launch into a clean, near-circular prograde orbit just inside Earth's
    // lane (0.9 AU, ~120° ahead of Earth) so Earth's gravity well does not
    // capture the ship or torque it into a rogue Sun-grazing plunge, and the
    // orbit never crosses another planet. Thrust / autopilot can still leave
    // or dive inward.
    const earthAngle = Math.atan2(earthBody.wy, earthBody.wx);
    const earthR = Math.hypot(earthBody.wx, earthBody.wy);
    const orbitR = earthR * 0.9;
    const radial = earthAngle + 2.1;
    ship.x = Math.cos(radial) * orbitR;
    ship.y = Math.sin(radial) * orbitR;
    const vCirc = Math.sqrt(SUN_MU / Math.max(orbitR, 1));
    ship.vx = -Math.sin(radial) * vCirc;
    ship.vy = Math.cos(radial) * vCirc;
    ship.angle = Math.atan2(ship.vy, ship.vx);
  }

  const parallax = { x: 0, y: 0 };
  const parallaxTarget = { x: 0, y: 0 };

  const ctrl = {
    pointerActive: false,
    pointerId: -1,
    anchorX: 0,
    anchorY: 0,
    px: 0,
    py: 0,
    dirX: 0,
    dirY: 0,
    mag: 0,
    alpha: 0,
  };
  const keys = new Set<string>();
  let pointerHolding = false;
  let kbHolding = false;
  let holdVisual = false;
  let holdP = 0;
  let lastRingOffset = RING_C;
  let lastHoldValue = "0";

  let phase: Phase = "badge";
  let launchAt = 0;
  let launchProgress = 0;
  let playStartedAt = 0;
  let thr = 0;
  let toastOn = false;
  let toastUntil = 0;

  const ufo = {
    spawned: false,
    active: false,
    x: 0,
    y: 0,
    vx: 0,
    vy: 0,
    until: 0,
    baseY: 0,
    phase: 0,
  };

  const particles: Particle[] = [];
  const ripples: Ripple[] = [];

  let w = 0;
  let h = 0;
  let dpr = 1;
  let rootRect = root.getBoundingClientRect();

  function resize(): void {
    const rect = root.getBoundingClientRect();
    rootRect = rect;
    const nw = Math.max(0, Math.round(rect.width));
    const nh = Math.max(0, Math.round(rect.height));
    if (nw === 0 || nh === 0) return;
    // Cap the backing-store size: three full-window canvases at DPR 2 on a
    // large/4K window allocate hundreds of MB and can stall or crash the GPU
    // process. Scale DPR back on very large surfaces while keeping 2× on
    // ordinary windows.
    const rawDpr = Math.min(window.devicePixelRatio || 1, 2);
    const cap = Math.sqrt(4_000_000 / (nw * nh));
    const ndpr = Math.max(0.75, Math.min(rawDpr, cap));
    if (nw === w && nh === h && Math.abs(ndpr - dpr) < 0.001) return;
    w = nw;
    h = nh;
    dpr = ndpr;
    stage.resize(w, h, dpr);
  }

  function showToast(title: string, sub: string, complete: boolean, now: number, duration: number): void {
    toastTitleEl.textContent = title;
    toastSubEl.textContent = sub;
    toastSubEl.hidden = sub.length === 0;
    toastEl.classList.toggle("is-complete", complete);
    toastEl.classList.add("is-on");
    toastOn = true;
    toastUntil = now + duration;
  }

  function hideToast(): void {
    if (!toastOn) return;
    toastOn = false;
    toastEl.classList.remove("is-on");
  }

  /** Estimated seconds until the autopilot settles on Earth's temporary orbit:
   *  a bang-bang accel/brake estimate from the live radial gap to HOME_ORBIT_PX. */
  function estimateHomeEtaSec(): number {
    if (homeState === "orbiting") return 0;
    const earth = earthBody;
    const rd = Math.hypot(ship.x - earth.wx, ship.y - earth.wy);
    const gap = Math.max(0, Math.abs(rd - HOME_ORBIT_PX));
    if (gap < 0.9) return 0;
    const accel = Math.max(40, AUTO_THRUST * 0.78);
    return Math.sqrt(2 * gap * (1 / accel + 1 / AUTO_BRAKE)) + 0.5;
  }

  /** Each quote owns an equal slice of the live homecoming ETA, with a
   *  readable floor and a sane ceiling. Recomputed whenever a quote begins so
   *  the text keeps pace with the real ship trajectory. */
  function computeFinaleQuoteDurationMs(index: number): number {
    const remainingQuotes = Math.max(1, copy.finaleQuotes.length - index);
    const etaMs = estimateHomeEtaSec() * 1000;
    const slot = etaMs > 0 ? etaMs / remainingQuotes : FINALE_QUOTE_MIN_MS;
    return clamp(slot, FINALE_QUOTE_MIN_MS, FINALE_QUOTE_MAX_MS);
  }

  function setFinaleQuote(index: number, now: number): void {
    const quotes = copy.finaleQuotes;
    const clampedIndex = Math.max(0, Math.min(quotes.length - 1, index));
    const quote = quotes[clampedIndex];
    const isFinal = clampedIndex === quotes.length - 1;
    finaleQuoteIndex = clampedIndex;
    finaleQuoteEl.textContent = quote.text;
    finaleQuoteDurationMs = computeFinaleQuoteDurationMs(clampedIndex);
    finaleQuoteStartedAt = now;
    finaleQuoteSwapping = false;
    finaleQuoteWrapEl.classList.remove("is-fading", "is-entering");
    finaleQuoteWrapEl.classList.toggle("is-final", isFinal);
    if (!calm) {
      // Restart the entry animation for every new quotation.
      void finaleQuoteWrapEl.offsetWidth;
      finaleQuoteWrapEl.classList.add("is-entering");
    }
  }

  function hideFinale(now = performance.now()): void {
    if (!finaleOn) return;
    finaleOn = false;
    finaleQuoteSwapping = false;
    finaleEl.classList.remove("is-on");
    finaleEl.setAttribute("aria-hidden", "true");
    finaleQuoteWrapEl.classList.remove("is-fading", "is-entering", "is-final");
    if (pendingHomeToast && homeState === "orbiting" && phase === "playing") {
      pendingHomeToast = false;
      showToast(copy.homeTitle, copy.homeSub, true, now, 4600);
    }
  }

  function advanceFinaleQuote(now: number): void {
    if (!finaleOn || finaleQuoteSwapping) return;
    const next = finaleQuoteIndex + 1;
    if (next >= copy.finaleQuotes.length) {
      hideFinale(now);
      return;
    }
    if (calm) {
      setFinaleQuote(next, now);
      return;
    }
    finaleQuoteSwapping = true;
    finaleQuoteSwapAt = now + FINALE_FADE_MS;
    finaleQuoteWrapEl.classList.remove("is-entering");
    finaleQuoteWrapEl.classList.add("is-fading");
  }

  /** Starts the completion homecoming: reset the 3D frame, zoom out to the
   *  whole-system scale and let autopilot fly to Earth's temporary orbit while
   *  the quotes play. The zoom back in happens on arrival. */
  function startReturnHome(): void {
    if (phase !== "playing" || homeAttempted || homeState !== "idle") return;
    homeAttempted = true;
    setTargetPicker(false);
    clearControl();
    keys.clear();
    exitSunOrbit();
    exitFreeCamera();
    if (camDragging) {
      camDragging = false;
      camPointerId = -1;
      root.classList.remove("is-orbiting");
    }
    camYaw = 0;
    camPitch = 0;
    const earthIndex = navBodies.indexOf(earthBody);
    if (earthIndex >= 0) {
      targetIndex = earthIndex;
      currentTarget = earthBody;
      refreshTargetRows();
    }
    zoomTarget = MIN_ZOOM;
    setAuto(true);
    homeState = "returning";
    hideToast();
  }

  function triggerUniverseFinale(now: number): void {
    allExplored = true;
    setTargetPicker(false);
    root.classList.add("is-all-explored");
    hideToast();
    if (phase === "playing" && !homeAttempted && homeState === "idle") {
      startReturnHome();
    }
    finaleEl.classList.add("is-on");
    finaleEl.setAttribute("aria-hidden", "false");
    finaleOn = true;
    setFinaleQuote(0, now);
  }

  /** Drops the temporary Earth-satellite hold or cancels an in-flight
   *  homecoming; manual flight can immediately take over. */
  function leaveHomeOrbit(): void {
    if (homeState === "idle") return;
    homeState = "idle";
    pendingHomeToast = false;
    root.classList.remove("is-returning");
  }

  function applyHomeOrbit(dt: number): void {
    const earth = earthBody;
    const evx = dt > 1e-6 ? (earth.wx - (earth.prevWx ?? earth.wx)) / dt : 0;
    const evy = dt > 1e-6 ? (earth.wy - (earth.prevWy ?? earth.wy)) / dt : 0;
    if (dt > 0) homeAngle += HOME_ORBIT_OMEGA * dt;
    const hp = heartOrbitPoint(homeAngle);
    ship.x = earth.wx + hp.x;
    ship.y = earth.wy + hp.y;
    ship.vx = evx + hp.vx;
    ship.vy = evy + hp.vy;
    ship.angle = Math.atan2(hp.vy, hp.vx);
    thr = 0;
    ctrl.dirX = 0;
    ctrl.dirY = 0;
    ctrl.mag = 0;
  }

  function arriveHome(now: number): void {
    const earth = earthBody;
    homeState = "orbiting";
    setAuto(false);
    // Arc phase π is the heart's bottom cusp; starting there lets the inbound
    // approach trail join the closed heart outline at its tip.
    homeAngle = Math.PI;
    pendingHomeToast = finaleOn;
    root.classList.remove("is-returning");
    exitSunOrbit();
    exitFreeCamera();
    camYaw = 0;
    camPitch = 0;
    zoomTarget = clamp(HOME_ZOOM, MIN_ZOOM, MAX_ZOOM);
    if (calm) zoom = zoomTarget;
    targetIndex = Math.max(0, navBodies.indexOf(earth));
    currentTarget = earth;
    refreshTargetRows();
    // Keep the inbound approach trail: together with the temporary Earth
    // orbit it draws a slowly fading, closed heart-like loop around Earth.
    applyHomeOrbit(0);
    spawnRipple(earth.wx, earth.wy, accent2Hex, 16);
    if (!finaleOn) showToast(copy.homeTitle, copy.homeSub, true, now, 4600);
    updateHud();
  }

  function spawnRipple(x: number, y: number, color: string, maxRadius: number): void {
    ripples.push({ x, y, age: 0, maxAge: 0.72, maxRadius, color });
    if (ripples.length > 24) ripples.splice(0, ripples.length - 24);
  }

  function spawnBurst(x: number, y: number, color: string, light: string, count: number): void {
    // Keep impact sparks visually consistent on screen: scale spawn speed and
    // world size by zoom so high zoom never produces giant white bubbles.
    const zoomComp = DEFAULT_ZOOM / Math.max(zoom, 0.15);
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * TAU;
      const speed = (16 + Math.random() * 88) * zoomComp;
      const life = 0.42 + Math.random() * 0.46;
      particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        life,
        maxLife: life,
        size: (0.45 + Math.random() * 0.75) * zoomComp,
        color: i % 3 === 0 ? "#ffffff" : (i % 3 === 1 ? light : color),
      });
    }
    if (particles.length > 220) particles.splice(0, particles.length - 220);
  }

  function discover(body: Body, pos: { x: number; y: number }, now: number): void {
    body.discovered = true;
    visited += 1;
    spawnRipple(pos.x, pos.y, body.color, body.radius * 1.6 + 14);
    spawnBurst(pos.x, pos.y, body.color, body.light, body.kind === "star" ? 42 : 26);
    if (visited >= bodies.length && !allExplored) {
      triggerUniverseFinale(now);
      return;
    }
    const title = body.discovery ?? copy.landed(body.name);
    const sub = body.tagline ?? body.taglineEn;
    showToast(title, sub, false, now, 3000);
  }

  function setAuto(on: boolean): void {
    autoOn = on;
    autoRouteBodyId = null;
    autoRouteSide = 1;
    autoPath = [];
    autoPathReady = false;
    if (on) {
      leaveHomeOrbit();
      exitSunOrbit();
      exitFreeCamera();
    } else if (homeState === "returning") {
      leaveHomeOrbit();
    }
    navEl.classList.toggle("is-auto", on);
    navGo.classList.toggle("is-on", on);
    navGo.setAttribute("aria-pressed", on ? "true" : "false");
  }

  function fmtTargetAU(au: number): string {
    if (au >= 100) return au.toFixed(0);
    if (au >= 10) return au.toFixed(1);
    return au.toFixed(2);
  }

  function refreshTargetRows(): void {
    for (const [id, row] of targetRowEls) {
      const active = id === currentTarget.id;
      row.classList.toggle("is-active", active);
      row.setAttribute("aria-selected", active ? "true" : "false");
    }
    const activeRow = targetRowEls.get(currentTarget.id);
    if (activeRow) targetsListEl.setAttribute("aria-activedescendant", activeRow.id);
    else targetsListEl.removeAttribute("aria-activedescendant");
  }

  function buildTargetPickerRows(): void {
    const rows = Math.ceil(navBodies.length / 2);
    targetsListEl.style.setProperty("--ee-target-rows", String(rows));
    targetsListEl.replaceChildren();
    targetRowEls.clear();
    for (const body of navBodies) {
      const info = navOrderInfo(body);
      const row = document.createElement("button");
      row.type = "button";
      row.className = "ee-target-row";
      row.id = `ee-target-${body.id}`;
      row.dataset.targetId = body.id;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", "false");
      row.tabIndex = -1;
      const dot = document.createElement("span");
      dot.className = "ee-target-dot";
      dot.style.setProperty("--dot", body.color);
      dot.setAttribute("aria-hidden", "true");
      const name = document.createElement("span");
      name.className = "ee-target-name";
      name.dir = "auto";
      name.textContent = body.name;
      const meta = document.createElement("span");
      meta.className = "ee-target-meta";
      meta.textContent = info.au > 0 ? `${fmtTargetAU(info.au)} ${hud.au}` : "—";
      row.append(dot, name, meta);
      targetsListEl.appendChild(row);
      targetRowEls.set(body.id, row);
    }
    refreshTargetRows();
  }

  function selectTarget(body: Body): void {
    const index = navBodies.indexOf(body);
    if (index < 0) return;
    if (homeState === "returning" && body !== earthBody) leaveHomeOrbit();
    if (body !== currentTarget) {
      autoRouteBodyId = null;
      autoRouteSide = 1;
      autoPath = [];
      autoPathReady = false;
    }
    targetIndex = index;
    currentTarget = body;
    refreshTargetRows();
    updateHud();
  }

  function keepTargetRowVisible(row: HTMLButtonElement): void {
    const listBox = targetsListEl.getBoundingClientRect();
    const rowBox = row.getBoundingClientRect();
    if (rowBox.top < listBox.top) targetsListEl.scrollTop -= listBox.top - rowBox.top + 4;
    else if (rowBox.bottom > listBox.bottom) targetsListEl.scrollTop += rowBox.bottom - listBox.bottom + 4;
  }

  function setTargetPicker(open: boolean): void {
    if (targetPickerOpen === open) {
      if (open) refreshTargetRows();
      return;
    }
    targetPickerOpen = open;
    navEl.classList.toggle("is-open", open);
    targetsEl.classList.toggle("is-open", open);
    targetsEl.setAttribute("aria-hidden", open ? "false" : "true");
    navTrigger.setAttribute("aria-expanded", open ? "true" : "false");
    if (!open) return;
    refreshTargetRows();
    const activeRow = targetRowEls.get(currentTarget.id);
    if (!activeRow) return;
    // Wait one frame so the opening transition/layout has settled before
    // nudging the active row into view inside the scrolling target list.
    requestAnimationFrame(() => {
      if (!targetPickerOpen || !activeRow.isConnected) return;
      keepTargetRowVisible(activeRow);
    });
  }

  /** Move the selected target spatially inside the picker (arrows/Home/End). */
  function moveTargetFocus(direction: "up" | "down" | "left" | "right"): void {
    const currentRow = targetRowEls.get(currentTarget.id);
    if (!currentRow) return;
    const from = currentRow.getBoundingClientRect();
    let best: Body | null = null;
    let bestScore = Infinity;
    for (const body of navBodies) {
      if (body === currentTarget) continue;
      const row = targetRowEls.get(body.id);
      if (!row) continue;
      const rect = row.getBoundingClientRect();
      const dx = (rect.left + rect.right - from.left - from.right) / 2;
      const dy = (rect.top + rect.bottom - from.top - from.bottom) / 2;
      if (direction === "down" || direction === "up") {
        if (Math.abs(dx) > from.width * 0.35) continue;
        if (direction === "down" ? dy <= from.height * 0.5 : dy >= -from.height * 0.5) continue;
        const score = Math.abs(dy);
        if (score < bestScore) {
          bestScore = score;
          best = body;
        }
      } else {
        if (Math.abs(dy) > from.height * 0.45) continue;
        if (direction === "right" ? dx <= from.width * 0.35 : dx >= -from.width * 0.35) continue;
        const score = Math.abs(dx);
        if (score < bestScore) {
          bestScore = score;
          best = body;
        }
      }
    }
    if (best) {
      selectTarget(best);
      const row = targetRowEls.get(best.id);
      if (row) keepTargetRowVisible(row);
    }
  }

  function onTargetRowClick(e: MouseEvent): void {
    const row = (e.target as Element | null)?.closest<HTMLButtonElement>(".ee-target-row");
    if (!row) return;
    const body = bodiesById.get(row.dataset.targetId ?? "");
    if (!body) return;
    selectTarget(body);
    setTargetPicker(false);
    navTrigger.focus({ preventScroll: true });
  }

  buildTargetPickerRows();

  /** Restores the default top-down coordinate frame: no yaw/pitch and the
   *  ship-follow camera (leaves free-pan and Sun-pivot modes). */
  function resetView(): void {
    exitSunOrbit();
    exitFreeCamera();
    if (camDragging) {
      camDragging = false;
      camPointerId = -1;
      root.classList.remove("is-orbiting");
    }
    camYaw = 0;
    camPitch = 0;
    updateHud();
  }

  function fmtSignedAU(worldValue: number): string {
    const au = worldValue / AU_PX;
    const sign = au >= 0 ? "+" : "-";
    return `${sign}${Math.abs(au).toFixed(3)}`;
  }

  function fmtDistanceAU(worldDistance: number): string {
    const au = worldDistance / AU_PX;
    if (au >= 100) return `${au.toFixed(1)} ${hud.au}`;
    if (au >= 10) return `${au.toFixed(2)} ${hud.au}`;
    return `${au.toFixed(3)} ${hud.au}`;
  }

  /** Format a physical acceleration in m/s² without collapsing small values to 0.000. */
  function fmtGravAccel(value: number): string {
    if (!Number.isFinite(value) || value <= 0) return "0.000";
    if (value >= 100) return value.toFixed(0);
    return value >= 0.001 ? value.toFixed(3) : value.toExponential(2);
  }

  interface ShipOrbit {
    aAU: number;
    e: number;
    bound: boolean;
    periodDays: number;
  }

  /**
   * Osculating heliocentric orbit of the ship from its live position/velocity
   * and the same solar μ used by the gravity integrator. Bound orbits show the
   * semi-major axis and a Kepler period anchored so 1 AU equals Earth's year.
   */
  function computeShipOrbit(): ShipOrbit {
    const rx = ship.x;
    const ry = ship.y;
    const r = Math.hypot(rx, ry);
    const v2 = ship.vx * ship.vx + ship.vy * ship.vy;
    if (r < 1e-3) return { aAU: 0, e: 0, bound: true, periodDays: 0 };
    const mu = SUN_MU;
    const energy = v2 / 2 - mu / r;
    const h = rx * ship.vy - ry * ship.vx;
    const ex = (ship.vy * h) / mu - rx / r;
    const ey = (-ship.vx * h) / mu - ry / r;
    const e = Math.hypot(ex, ey);
    if (energy >= 0) {
      return { aAU: r / AU_PX, e: Math.max(e, 1), bound: false, periodDays: 0 };
    }
    const aPx = -mu / (2 * energy);
    const aAU = aPx / AU_PX;
    return {
      aAU,
      e,
      bound: true,
      periodDays: EARTH_YEAR_DAYS * Math.pow(Math.max(aAU, 1e-6), 1.5),
    };
  }

  /**
   * Match the ship's live position against catalog orbits. A body's orbit wins
   * while the ship is actually sitting on that orbital path (radial offset
   * inside 2.5 % of the orbit); otherwise an osculating-element match can still
   * identify an orbit the ship has entered. Anything else stays live.
   */
  function matchShipOrbit(orbit: ShipOrbit): Body | null {
    const theta = Math.atan2(ship.y, ship.x);
    const rAU = Math.hypot(ship.x, ship.y) / AU_PX;
    let onPath: Body | null = null;
    let bestPathScore = Infinity;
    let byElements: Body | null = null;
    let bestElementScore = Infinity;
    for (const body of bodies) {
      if (body.parent || body.kind === "star" || body.kind === "probe") continue;
      // 1) Spatial: distance from the current point to the body's orbit curve.
      // Highly eccentric lanes (Halley, Eris) cross the inner system at one
      // narrow angle and would false-positive, so they rely on element matches.
      if (body.e < 0.3) {
        const p = body.aAU * (1 - body.e * body.e);
        const denom = 1 + body.e * Math.cos(theta - body.peri * DEG);
        const pathRadius = denom > 1e-6 ? p / denom : body.aAU * (1 + body.e);
        const pathTol = Math.max(pathRadius * 0.06, 0.015);
        const pathScore = Math.abs(rAU - pathRadius) / pathTol;
        if (pathScore < 1 && pathScore < bestPathScore) {
          bestPathScore = pathScore;
          onPath = body;
        }
      }
      // 2) Elements: the ship's osculating ellipse has entered this orbit slot.
      if (!orbit.bound) continue;
      const aTol = Math.max(body.aAU * 0.018, 0.006);
      const eTol = 0.12 + body.e * 0.45;
      const score = Math.abs(orbit.aAU - body.aAU) / aTol + 0.35 * Math.abs(orbit.e - body.e) / eTol;
      if (score < 1 && score < bestElementScore) {
        bestElementScore = score;
        byElements = body;
      }
    }
    return onPath ?? byElements;
  }

  function formatLiveOrbit(orbit: ShipOrbit): string {
    if (!orbit.bound) return copy.orbitEscape;
    const period = orbit.periodDays >= EARTH_YEAR_DAYS * 2
      ? `${(orbit.periodDays / EARTH_YEAR_DAYS).toFixed(2)} y`
      : `${orbit.periodDays.toFixed(2)} d`;
    const raw = `${orbit.aAU.toFixed(3)} AU · ${period}`;
    if (isRtl) {
      const isolate = (text: string): string => `\u2066${text}\u2069`;
      return `${copy.orbitLive} · ${isolate(`${orbit.aAU.toFixed(3)} AU`)} · ${isolate(period)}`;
    }
    if (isZh) {
      const tr = (text: string): string => (locale === "zh-Hant" ? toHant(text) : text);
      return tr(localizeOrbitZh(`${copy.orbitLive} · ${raw}`));
    }
    return `${copy.orbitLive} · ${raw}`;
  }

  /** Projects the ecliptic X/Y/Z axes through the live camera into the
   *  top inline-end orientation gizmo. Z is ecliptic north; when the view is
   *  un-pitched (top-down) it collapses to a small target ring. */
  function updateAxes(): void {
    const origin = 36;
    const arm = 21;
    const cy = Math.cos(camYaw);
    const sy = Math.sin(camYaw);
    const cp = Math.cos(camPitch);
    const sp = Math.sin(camPitch);
    const proj: ReadonlyArray<readonly [number, number]> = [
      [cy, cp * sy],
      [-sy, cp * cy],
      [0, -sp],
    ];
    let zNormal = false;
    for (let i = 0; i < axisRefs.length; i++) {
      const ref = axisRefs[i];
      const px = proj[i][0] * arm;
      const py = proj[i][1] * arm;
      const len = Math.hypot(px, py);
      if (len < (i === 2 ? 3.2 : 1.5)) {
        ref.line.setAttribute("x2", String(origin));
        ref.line.setAttribute("y2", String(origin));
        ref.head.setAttribute("points", "");
        if (i === 2) {
          zNormal = true;
          ref.label.setAttribute("x", (origin + 9).toFixed(1));
          ref.label.setAttribute("y", (origin - 8.5).toFixed(1));
        }
        continue;
      }
      const ex = origin + px;
      const ey = origin + py;
      const ux = px / len;
      const uy = py / len;
      ref.line.setAttribute("x2", ex.toFixed(2));
      ref.line.setAttribute("y2", ey.toFixed(2));
      const hl = Math.min(5.6, Math.max(3.2, len * 0.34));
      const hw = 2.1;
      const bx = ex - ux * hl;
      const by = ey - uy * hl;
      ref.head.setAttribute(
        "points",
        `${ex.toFixed(2)},${ey.toFixed(2)} ${(bx - uy * hw).toFixed(2)},${(by + ux * hw).toFixed(2)} ${(bx + uy * hw).toFixed(2)},${(by - ux * hw).toFixed(2)}`,
      );
      ref.label.setAttribute("x", (ex + ux * 6.4).toFixed(2));
      ref.label.setAttribute("y", (ey + uy * 6.4).toFixed(2));
    }
    axesNormalEl.style.display = zNormal ? "" : "none";
  }

  function updateHud(): void {
    let nearest = bodies[0];
    let best = Infinity;
    for (const body of bodies) {
      const distance = Math.hypot(ship.x - body.wx, ship.y - body.wy);
      if (distance < best) {
        best = distance;
        nearest = body;
      }
    }
    const shipOrbit = computeShipOrbit();
    const matchedOrbit = matchShipOrbit(shipOrbit);
    const orbitDispText = isRtl
      ? matchedOrbit?.orbitDisp.split(" · ").map((part) => `\u2066${part}\u2069`).join(" · ")
      : matchedOrbit?.orbitDisp;
    const orbitText = homeState === "orbiting"
      ? copy.earthSatellite
      : matchedOrbit
        ? `${copy.orbitOf(matchedOrbit.name)} · ${orbitDispText}`
        : formatLiveOrbit(shipOrbit);
    setText(nearKind, nearest.kindLabel);
    setText(nearName, nearest.name);
    setText(nearCode, `(${nearest.code})`);
    setText(nearClass, nearest.cls);
    setText(nearRadius, nearest.radiusDisp);
    setText(nearMass, nearest.mass);
    setText(nearOrbit, orbitText);
    nearOrbit.setAttribute("dir", isRtl ? "rtl" : "ltr");
    setText(nearBodies, `${visited} / ${bodies.length}`);
    const thrPct = thr > 0.02 ? Math.max(1, Math.round(thr * 100)) : 0;
    setText(thrEl, `${thrPct}%`);
    setText(posEl, `< ${fmtSignedAU(ship.x)}, ${fmtSignedAU(ship.y)} > ${hud.au}`);
    setText(velEl, `${(Math.hypot(ship.vx, ship.vy) * KM_S_PER_PX_S).toFixed(1)} ${hud.kmPerSec}`);
    setText(zoomEl, zoom >= 1 ? `${zoom.toFixed(1)}×` : `${zoom.toFixed(2)}×`);
    setText(gravEl, `${fmtGravAccel(gravAccelMs2)} m/s²${gravSourceName ? ` · ${gravSourceName}` : ""}`);

    const shipDx = currentTarget.wx - ship.x;
    const shipDy = currentTarget.wy - ship.y;
    const shipDist = Math.hypot(shipDx, shipDy);
    setText(navTargetEl, currentTarget.name);
    setText(navDistEl, fmtDistanceAU(shipDist));
    // Bearing arrow points from the ship toward the selected body while flying;
    // in free-camera mode it points from the viewed world point instead, so it
    // guides the user's pan toward the target even when the ship is off-screen.
    const originX = camFree.active ? camFree.x : ship.x;
    const originY = camFree.active ? camFree.y : ship.y;
    const tdx = currentTarget.wx - originX;
    const tdy = currentTarget.wy - originY;
    const [sdx, sdy] = worldToScreenDir(tdx, tdy, camYaw, camPitch);
    const bearingDeg = (sdy === 0 && sdx === 0) ? 0 : (Math.atan2(sdx, -sdy) * 180) / Math.PI;
    const degStr = bearingDeg.toFixed(1);
    if (navArrow.dataset.rot !== degStr) {
      navArrow.dataset.rot = degStr;
      navArrow.setAttribute("transform", `rotate(${degStr} 16 16)`);
    }
    updateAxes();
    const yawNorm = Math.atan2(Math.sin(camYaw), Math.cos(camYaw));
    const defaultView = Math.abs(yawNorm) < 1e-3
      && Math.abs(camPitch) < 1e-3
      && !camFree.active
      && !camOrbit.sunFocus;
    resetViewBtn.classList.toggle("is-idle", defaultView);
  }

  function startLaunch(now: number): void {
    if (phase !== "badge") return;
    phase = "launching";
    launchAt = now;
    launchProgress = 0;
    pointerHolding = false;
    kbHolding = false;
    holdVisual = false;
    holdP = 0;
    setAuto(false);
    root.classList.remove("is-holding", "is-badge");
    root.classList.add("is-game");
    root.style.setProperty("--ee-hold", "0");
    lastHoldValue = "0";
    ringProgress.style.strokeDashoffset = String(RING_C);
    lastRingOffset = RING_C;
    setText(holdHintEl, copy.holdHint);
    try {
      if (typeof navigator.vibrate === "function") navigator.vibrate(12);
    } catch {
      /* vibration is optional */
    }
  }

  function clearControl(): void {
    ctrl.pointerActive = false;
    ctrl.pointerId = -1;
    ctrl.dirX = 0;
    ctrl.dirY = 0;
    ctrl.mag = 0;
    root.classList.remove("is-thrusting");
  }

  function returnToBadge(): void {
    if (phase === "badge") return;
    phase = "badge";
    setTargetPicker(false);
    clearControl();
    keys.clear();
    pointerHolding = false;
    kbHolding = false;
    holdP = 0;
    holdVisual = false;
    thr = 0;
    ctrl.alpha = 0;
    camDragging = false;
    camPointerId = -1;
    camYaw = 0;
    camPitch = 0;
    camOrbit.sunFocus = false;
    camOrbit.ox = 0;
    camOrbit.oy = 0;
    exitFreeCamera();
    homeState = "idle";
    homeAttempted = false;
    pendingHomeToast = false;
    root.classList.remove("is-returning");
    setAuto(false);
    root.classList.remove("is-game", "is-playing", "is-thrusting", "is-holding", "is-orbiting", "is-panning");
    root.classList.add("is-badge");
    root.style.setProperty("--ee-hold", "0");
    lastHoldValue = "0";
    ringProgress.style.strokeDashoffset = String(RING_C);
    lastRingOffset = RING_C;
    setText(holdHintEl, copy.holdHint);
    hideToast();
    hideFinale();
  }

  function updateEffects(dt: number): void {
    for (let i = particles.length - 1; i >= 0; i--) {
      const particle = particles[i];
      particle.life -= dt;
      if (particle.life <= 0) {
        particles.splice(i, 1);
        continue;
      }
      particle.x += particle.vx * dt;
      particle.y += particle.vy * dt;
      const drag = Math.exp(-1.8 * dt);
      particle.vx *= drag;
      particle.vy *= drag;
    }
    for (let i = ripples.length - 1; i >= 0; i--) {
      const ripple = ripples[i];
      ripple.age += dt;
      if (ripple.age >= ripple.maxAge) ripples.splice(i, 1);
    }
  }

  function spawnUfo(now: number): void {
    const angle = Math.random() * TAU;
    const screenDist = Math.min(w, h) * 0.37;
    const worldDist = screenDist / Math.max(zoom, 0.12);
    ufo.spawned = true;
    ufo.active = true;
    ufo.phase = Math.random() * TAU;
    ufo.x = ship.x + Math.cos(angle) * worldDist;
    ufo.y = ship.y + Math.sin(angle) * worldDist;
    ufo.vx = -Math.sin(angle) * (14 / Math.max(zoom, 0.3));
    ufo.vy = Math.cos(angle) * (14 / Math.max(zoom, 0.3));
    ufo.until = now + 46000;
  }

  function handleCollision(
    body: Body,
    now: number,
    bodyVx = 0,
    bodyVy = 0,
    bodyX = body.wx,
    bodyY = body.wy,
  ): void {
    if (body === earthBody && homeState === "returning") {
      arriveHome(now);
      return;
    }
    const dx = ship.x - bodyX;
    const dy = ship.y - bodyY;
    const distance = Math.hypot(dx, dy);
    const probeReach = collisionReach(body);
    const minDistance = body.radius + SHIP_CLEARANCE + probeReach;
    const nx = distance > 1e-4 ? dx / distance : Math.cos(ship.angle);
    const ny = distance > 1e-4 ? dy / distance : Math.sin(ship.angle);
    ship.x = bodyX + nx * minDistance;
    ship.y = bodyY + ny * minDistance;
    // Inelastic surface impact: cancel the inward normal velocity and bleed
    // off tangential slip relative to the moving body, then rest on the
    // surface with the body's velocity. No elastic reflection/kick backward —
    // hitting a world stops the craft on impact instead of firing it back.
    let rvx = ship.vx - bodyVx;
    let rvy = ship.vy - bodyVy;
    const normalVelocity = rvx * nx + rvy * ny;
    const impact = Math.max(0, -normalVelocity);
    if (normalVelocity < 0) {
      rvx -= normalVelocity * nx;
      rvy -= normalVelocity * ny;
    }
    const surfaceDamp = body.kind === "probe" ? 0.2 : 0.12;
    ship.vx = bodyVx + rvx * surfaceDamp;
    ship.vy = bodyVy + rvy * surfaceDamp;
    if (body.kind === "probe") {
      // Voyager 1 Easter egg: first flyby discovers the probe and plays the
      // Golden Record greeting; later rendezvous cycle through record facts.
      if (autoOn && body === currentTarget) setAuto(false);
      if (!body.discovered) {
        body.lastBump = now;
        discover(body, { x: body.wx, y: body.wy }, now);
        spawnRipple(body.wx, body.wy, "#ffd98a", 24);
        if (!allExplored) showToast(
          copy.voyagerTitle,
          copy.voyagerSub,
          true,
          now,
          5200,
        );
      } else if (now - body.lastBump > 1600) {
        body.lastBump = now;
        spawnRipple(body.wx, body.wy, "#ffd98a", 20);
        spawnBurst(body.wx, body.wy, "#ffd98a", "#fff3cf", 20);
        const facts = copy.voyagerFacts;
        const idx = Math.floor(now / 1600) % facts.length;
        showToast(
          copy.goldenToastTitle,
          facts[idx],
          false,
          now,
          3200,
        );
      }
      return;
    }
    if (autoOn && body === currentTarget) setAuto(false);
    if (!body.discovered) {
      body.lastBump = now;
      discover(body, { x: body.wx, y: body.wy }, now);
    } else if (now - body.lastBump > (body.id === "sun" ? 900 : 340)) {
      body.lastBump = now;
      spawnRipple(body.wx, body.wy, body.color, body.radius * 1.6 + 16 + Math.min(48, impact * 0.1));
      spawnBurst(
        body.wx + nx * body.radius,
        body.wy + ny * body.radius,
        body.color,
        body.light,
        Math.min(18, 5 + Math.round(impact / 60)),
      );
    }
  }

  function segmentPointDistance(ax: number, ay: number, bx: number, by: number, px: number, py: number): number {
    const abx = bx - ax;
    const aby = by - ay;
    const len2 = abx * abx + aby * aby;
    const t = len2 > 1e-8 ? clamp(((px - ax) * abx + (py - ay) * aby) / len2, 0, 1) : 0;
    return Math.hypot(px - (ax + abx * t), py - (ay + aby * t));
  }

  /** Total inverse-square pull from every natural body at the ship's current
   *  position, including local-frame dynamics. Far from planets this is simply
   *  the heliocentric sum. Inside a planet/moon co-moving frame (weighted
   *  blend at its frame radius) the uniform pull of all *other* bodies at that
   *  body's position is subtracted and the body's own visual acceleration is
   *  added instead: the ship then feels the body's gravity plus the tidal
   *  (differential) pull of the Sun and every other planet/moon, exactly as in
   *  that body's non-inertial rest frame. Autopilot subtracts this vector from
   *  its acceleration command so gravity bends neither planned transfers nor
   *  local orbits unpredictably. */
  function gravityAtShip(): { x: number; y: number; dominant: string } {
    const n = bodies.length;
    const pullX: number[] = new Array(n).fill(0);
    const pullY: number[] = new Array(n).fill(0);
    const frameW: number[] = new Array(n).fill(0);
    let gx = 0;
    let gy = 0;
    let wSum = 0;
    for (let i = 0; i < n; i++) {
      const body = bodies[i];
      const mu = body.mu ?? 0;
      if (!(mu > 0)) continue;
      const dx = body.wx - ship.x;
      const dy = body.wy - ship.y;
      const d2 = dx * dx + dy * dy;
      const d = Math.sqrt(d2);
      // Exact inverse-square pull outside the body (no softening).
      const accel = mu / Math.max(d2, 0.04);
      if (d > 1e-4) {
        const ax = (dx / d) * accel;
        const ay = (dy / d) * accel;
        pullX[i] = ax;
        pullY[i] = ay;
        gx += ax;
        gy += ay;
        if (body.frameRadius && body.frameRadius > 0) {
          const ratio = d / body.frameRadius;
          if (ratio < 1) {
            let w: number;
            if (ratio <= 0.68) {
              w = 1;
            } else {
              const t = (1 - ratio) / (1 - 0.68);
              w = t * t * (3 - 2 * t);
            }
            frameW[i] = w;
            wSum += w;
          }
        }
      }
    }

    if (wSum > 0) {
      const norm = wSum > 1 ? 1 / wSum : 1;
      const effX = pullX.slice();
      const effY = pullY.slice();
      const gxTotal = gx;
      const gyTotal = gy;
      for (let bi = 0; bi < n; bi++) {
        const w = frameW[bi] * norm;
        if (w <= 0) continue;
        const B = bodies[bi];
        let othersX = 0;
        let othersY = 0;
        for (let j = 0; j < n; j++) {
          if (j === bi) continue;
          const other = bodies[j];
          const mu = other.mu ?? 0;
          if (!(mu > 0)) continue;
          const dx = other.wx - B.wx;
          const dy = other.wy - B.wy;
          const d2 = dx * dx + dy * dy;
          const d = Math.sqrt(d2);
          if (d <= 1e-4) continue;
          const accel = mu / Math.max(d2, 0.04);
          const ax = (dx / d) * accel;
          const ay = (dy / d) * accel;
          othersX += ax;
          othersY += ay;
          // Remove the uniform pull of every other body from that body's
          // contribution to the ship's effective (local-frame) field.
          effX[j] -= w * ax;
          effY[j] -= w * ay;
        }
        // The scene's planets follow visual Kepler clocks much slower than
        // SUN_MU implies (e.g. Earth's visual centripetal acceleration is
        // ~0.17 px/s² while the Sun's raw pull at 1 AU is 5.5 px/s²). Tidal
        // gradients from other bodies are scaled by the same clock ratio
        // |a_B| / |g_others(B)| so a local orbit does not get torn apart by a
        // tide three orders of magnitude stronger than the planet's own
        // visible curvature, while every Sun/planet/moon still contributes
        // its proportional differential pull.
        const accMag = Math.hypot(B.accWx ?? 0, B.accWy ?? 0);
        const othersMag = Math.hypot(othersX, othersY);
        const tideScale = clamp(accMag / Math.max(othersMag, 0.05), 0.06, 1);
        const resX = gxTotal - pullX[bi] - othersX;
        const resY = gyTotal - pullY[bi] - othersY;
        // Blend toward the body's co-moving frame: add its visual
        // acceleration and subtract its share of the uniform field, leaving
        // the body's own gravity plus scaled tidal terms from all others.
        gx += w * ((B.accWx ?? 0) - othersX + (tideScale - 1) * resX);
        gy += w * ((B.accWy ?? 0) - othersY + (tideScale - 1) * resY);
      }
      // Dominant source in the local frame (ignores the cancelled uniform
      // solar term, so Earth/Moon/Jupiter win near their own wells).
      let strongest = -1;
      let dominant = "";
      for (let i = 0; i < n; i++) {
        const body = bodies[i];
        if (!((body.mu ?? 0) > 0)) continue;
        const mag2 = effX[i] * effX[i] + effY[i] * effY[i];
        if (mag2 > strongest) {
          strongest = mag2;
          dominant = body.name;
        }
      }
      return { x: gx, y: gy, dominant };
    }

    let strongest = -1;
    let dominant = "";
    for (let i = 0; i < n; i++) {
      const body = bodies[i];
      if (!((body.mu ?? 0) > 0)) continue;
      const mag2 = pullX[i] * pullX[i] + pullY[i] * pullY[i];
      if (mag2 > strongest) {
        strongest = mag2;
        dominant = body.name;
      }
    }
    return { x: gx, y: gy, dominant };
  }

  /** Obstacle discs used by both path planning and the mid-flight guard.
   *  Moons and bodies wholly inside the Sun's safety disc are skipped: they
   *  are covered by their parent/Sun clearance and treating them separately
   *  would make overlapping discs flip the route side every frame. */
  function autoObstacles(): { body: Body; safe: number }[] {
    const margin = 8;
    const STAR_EXTRA = 9;
    const sunBody = bodies[0];
    const sunSafe = sunBody.radius + SHIP_CLEARANCE + collisionReach(sunBody) + margin + STAR_EXTRA;
    const obstacles: { body: Body; safe: number }[] = [];
    for (const body of bodies) {
      if (body === currentTarget || body.parent) continue;
      if (body !== sunBody && Math.hypot(body.wx, body.wy) < sunSafe - 2) continue;
      const reach = body.radius + SHIP_CLEARANCE + collisionReach(body);
      obstacles.push({ body, safe: reach + margin + (body.kind === "star" ? STAR_EXTRA : 0) });
    }
    return obstacles;
  }

  /** Builds a waypoint path for the autopilot. It walks the corridor from the
   *  ship to the aim point and, whenever the earliest safety circle along a
   *  corridor is entered, replaces that leg with the two tangents and the
   *  connecting arc around the circle (sampled into short chords). Both sides
   *  of the circle are scored by path length plus penalties for grazing any
   *  other body, so a small moon or planet can never pull the detour across
   *  the Sun; a centred corridor keeps a sticky side so it cannot flip-flop.
   *  The returned waypoints are intermediate only — the final leg always aims
   *  at the live target position. */
  function buildAutoPath(
    aimX: number,
    aimY: number,
  ): AutoWaypoint[] {
    // Normally an obstacle overlapping the destination is ignored, since it
    // cannot be bypassed. For a moon target, its parent planet's safety disc
    // contains the destination while the collision disc does not: keep a thin
    // collision buffer so the final approach slides around the parent instead
    // of diving straight through it.
    const obstacles: { body: Body; safe: number }[] = [];
    for (const { body, safe } of autoObstacles()) {
      const dAim = Math.hypot(body.wx - aimX, body.wy - aimY);
      if (dAim >= safe + 4) {
        obstacles.push({ body, safe });
        continue;
      }
      const reach = body.radius + SHIP_CLEARANCE + collisionReach(body);
      const capped = Math.min(safe, Math.max(reach + 1, dAim - 2.7));
      if (dAim > capped + 2.2) obstacles.push({ body, safe: capped });
    }

    // Entry parameter (0..1) of segment A→B into a circle. Returns -1 when
    // the segment never enters the disc (or is already leaving it outward).
    const circleEntry = (ax: number, ay: number, bx: number, by: number, ox: number, oy: number, r: number): number => {
      const dx = bx - ax;
      const dy = by - ay;
      const len = Math.hypot(dx, dy);
      if (len < 1e-6) return -1;
      const ux = dx / len;
      const uy = dy / len;
      const fx = ax - ox;
      const fy = ay - oy;
      const a0 = fx * fx + fy * fy;
      if (a0 <= r * r) {
        const outwardSpeed = fx * ux + fy * uy;
        return outwardSpeed >= 0 ? -1 : 0;
      }
      const proj = -(fx * ux + fy * uy);
      const perp2 = a0 - proj * proj;
      if (perp2 >= r * r) return -1;
      const half = Math.sqrt(r * r - perp2);
      const tExit = (proj + half) / len;
      if (tExit <= 0) return -1;
      const tEnter = (proj - half) / len;
      if (tEnter >= 1) return -1;
      return Math.max(0, tEnter);
    };

    const path: AutoWaypoint[] = [];
    let cx = ship.x;
    let cy = ship.y;
    for (let iter = 0; iter < 9; iter++) {
      const dx = aimX - cx;
      const dy = aimY - cy;
      const segLen = Math.hypot(dx, dy);
      if (segLen < 1e-2) break;
      const ux = dx / segLen;
      const uy = dy / segLen;
      const n1x = -uy;
      const n1y = ux;
      let blocker: { body: Body; safe: number } | null = null;
      let bestEntry = Infinity;
      for (const ob of obstacles) {
        const entry = circleEntry(cx, cy, aimX, aimY, ob.body.wx, ob.body.wy, ob.safe);
        if (entry >= 0 && entry < bestEntry) {
          bestEntry = entry;
          blocker = ob;
        }
      }
      if (!blocker) break;
      const ox = blocker.body.wx;
      const oy = blocker.body.wy;
      const R = blocker.safe + 2;
      const rad = R + 1.6;
      const axOff = cx - ox;
      const ayOff = cy - oy;
      const distA = Math.hypot(axOff, ayOff);
      if (distA <= R + 0.25) {
        // Already touching/inside the safety disc: step radially outward
        // first so the ship leaves the boundary before wrapping around it.
        const nx = distA > 1e-3 ? axOff / distA : n1x * autoRouteSide;
        const ny = distA > 1e-3 ? ayOff / distA : n1y * autoRouteSide;
        const wx = ox + nx * (R + 3.2);
        const wy = oy + ny * (R + 3.2);
        path.push({ x: wx, y: wy, bodyId: blocker.body.id });
        autoRouteBodyId = blocker.body.id;
        cx = wx;
        cy = wy;
        continue;
      }
      const distB = Math.hypot(aimX - ox, aimY - oy);
      if (distB <= R + 0.25) continue;

      const tLen = clamp((ox - cx) * ux + (oy - cy) * uy, 0, segLen);
      const clx = cx + ux * tLen;
      const cly = cy + uy * tLen;
      const offx = ox - clx;
      const offy = oy - cly;
      const offDist = Math.hypot(offx, offy);
      let preferredAlign: number;
      if (offDist > 0.75) {
        preferredAlign = (-offx / offDist) * n1x + (-offy / offDist) * n1y >= 0 ? 1 : -1;
      } else if (autoRouteBodyId === blocker.body.id) {
        preferredAlign = autoRouteSide;
      } else {
        preferredAlign = ship.vx * n1x + ship.vy * n1y >= 0 ? 1 : -1;
      }

      const buildArc = (sideSign: number): { points: AutoWaypoint[]; score: number; align: number } | null => {
        const phiA = Math.atan2(ayOff, axOff);
        const phiB = Math.atan2(aimY - oy, aimX - ox);
        const dA = Math.acos(clamp(R / distA, -1, 1));
        const dB = Math.acos(clamp(R / distB, -1, 1));
        const aT = phiA + sideSign * dA;
        const bT = phiB - sideSign * dB;
        let delta = sideSign < 0 ? aT - bT : bT - aT;
        delta = ((delta % TAU) + TAU) % TAU;
        const segments = Math.max(1, Math.ceil(delta / 0.34));
        const points: AutoWaypoint[] = [];
        for (let k = 0; k <= segments; k++) {
          const ang = aT + sideSign * delta * (k / segments);
          points.push({
            x: ox + Math.cos(ang) * rad,
            y: oy + Math.sin(ang) * rad,
            bodyId: blocker.body.id,
          });
        }
        const first = points[0];
        const last = points[points.length - 1];
        let length = Math.hypot(first.x - cx, first.y - cy) + Math.hypot(aimX - last.x, aimY - last.y);
        for (let k = 1; k < points.length; k++) {
          length += Math.hypot(points[k].x - points[k - 1].x, points[k].y - points[k - 1].y);
        }
        let penalty = 0;
        const penalizeSegment = (sx: number, sy: number, ex: number, ey: number): void => {
          for (const other of obstacles) {
            if (other === blocker) continue;
            const oox = other.body.wx;
            const ooy = other.body.wy;
            const limit = other.safe + 2;
            const d = segmentPointDistance(sx, sy, ex, ey, oox, ooy);
            if (d < limit) penalty += 1500 + (limit - d) * 30;
          }
        };
        penalizeSegment(cx, cy, first.x, first.y);
        for (let k = 1; k < points.length; k++) {
          penalizeSegment(points[k - 1].x, points[k - 1].y, points[k].x, points[k].y);
        }
        penalizeSegment(last.x, last.y, aimX, aimY);
        const fit = (first.x - clx) * n1x + (first.y - cly) * n1y >= 0 ? 1 : -1;
        return { points, score: length + penalty, align: fit };
      };

      const candA = buildArc(1);
      const candB = buildArc(-1);
      let chosen = candA;
      if (!chosen) chosen = candB;
      else if (candB) {
        const diff = candB.score - chosen.score;
        if (diff < -1e-3) chosen = candB;
        else if (Math.abs(diff) <= 1e-3) {
          // Equal length: keep the preferred (or sticky) side.
          if (chosen.align !== preferredAlign && candB.align === preferredAlign) chosen = candB;
        }
      }
      if (!chosen) break;
      for (const point of chosen.points) path.push(point);
      autoRouteBodyId = blocker.body.id;
      // Keep the sticky side aligned with the side actually flown so a later
      // centred replan keeps going around the same way.
      const firstPoint = chosen.points[0];
      autoRouteSide = (firstPoint.x - clx) * n1x + (firstPoint.y - cly) * n1y >= 0 ? 1 : -1;
      const lastPoint = chosen.points[chosen.points.length - 1];
      cx = lastPoint.x;
      cy = lastPoint.y;
      if (path.length > 72) break;
    }
    return path;
  }

  /**
   * Pure-pursuit follower for the stored autopilot polyline. Instead of
   * braking to a stop at every waypoint, it finds the ship's nearest point on
   * the planned path, drops waypoints already behind it, and returns a carrot
   * point `AUTO_LOOKAHEAD` px ahead along the polyline together with the path
   * tangent, remaining path length and a corner speed limit. This turns
   * corners and U-turns into continuous curved arcs instead of stop-and-go
   * pivots at each vertex.
   */
  function followAutoPath(aimX: number, aimY: number): {
    x: number;
    y: number;
    sx: number;
    sy: number;
    remaining: number;
    bodyId: string | null;
    cornerSpeed: number;
  } {
    while (autoPath.length > 0) {
      const wp = autoPath[0];
      if (Math.hypot(wp.x - ship.x, wp.y - ship.y) <= AUTO_WAYPOINT_CAPTURE) autoPath.shift();
      else break;
    }
    const nodes: { x: number; y: number; bodyId: string }[] = [
      ...autoPath,
      { x: aimX, y: aimY, bodyId: "" },
    ];
    // Project only onto the real planned segments (not an artificial
    // ship→first-waypoint segment, otherwise the ship itself is always the
    // closest point and no waypoint is ever retired).
    let bestSeg = 0;
    let bestT = 0;
    let bestD = Infinity;
    if (nodes.length === 1) {
      bestSeg = 0;
      bestT = 0;
      bestD = Math.hypot(ship.x - nodes[0].x, ship.y - nodes[0].y);
    } else {
      for (let i = 0; i < nodes.length - 1; i++) {
        const a = nodes[i];
        const b = nodes[i + 1];
        const abx = b.x - a.x;
        const aby = b.y - a.y;
        const len2 = abx * abx + aby * aby;
        const t = len2 > 1e-8 ? clamp(((ship.x - a.x) * abx + (ship.y - a.y) * aby) / len2, 0, 1) : 0;
        const px = a.x + abx * t;
        const py = a.y + aby * t;
        const d = Math.hypot(ship.x - px, ship.y - py);
        if (d < bestD - 1e-4) {
          bestD = d;
          bestSeg = i;
          bestT = t;
        }
      }
    }
    const segA = nodes[bestSeg];
    const segB = nodes[Math.min(bestSeg + 1, nodes.length - 1)];
    const projX = nodes.length === 1 ? segA.x : segA.x + (segB.x - segA.x) * bestT;
    const projY = nodes.length === 1 ? segA.y : segA.y + (segB.y - segA.y) * bestT;
    // Retire waypoints only once the ship has actually reached/passed them:
    // when the nearest point is still the start of the segment (t≈0), that
    // waypoint is ahead and must stay; otherwise the path would peel off one
    // waypoint per frame while the ship is still far away.
    const dropCount = nodes.length === 1 ? 0 : Math.min(bestSeg + (bestT > 1e-4 ? 1 : 0), autoPath.length);
    if (dropCount > 0) autoPath.splice(0, dropCount);
    const tail = nodes.slice(dropCount);
    const shipToProj = Math.hypot(ship.x - projX, ship.y - projY);

    let remaining = shipToProj;
    let prevX = projX;
    let prevY = projY;
    for (const node of tail) {
      remaining += Math.hypot(node.x - prevX, node.y - prevY);
      prevX = node.x;
      prevY = node.y;
    }

    let lx = projX;
    let ly = projY;
    let tx = 0;
    let ty = 0;
    let walked = 0;
    prevX = projX;
    prevY = projY;
    for (let i = 0; i < tail.length; i++) {
      const node = tail[i];
      const dx = node.x - prevX;
      const dy = node.y - prevY;
      const segLen = Math.hypot(dx, dy);
      if (segLen > 1e-6) {
        const ux = dx / segLen;
        const uy = dy / segLen;
        if (walked + segLen >= AUTO_LOOKAHEAD || i === tail.length - 1) {
          const advance = Math.min(segLen, Math.max(0, AUTO_LOOKAHEAD - walked));
          lx = prevX + ux * advance;
          ly = prevY + uy * advance;
          tx = ux;
          ty = uy;
          if (walked + segLen >= AUTO_LOOKAHEAD) break;
        }
        walked += segLen;
      }
      prevX = node.x;
      prevY = node.y;
    }
    if (Math.hypot(tx, ty) < 1e-6) {
      const dx = aimX - projX;
      const dy = aimY - projY;
      const d = Math.hypot(dx, dy);
      tx = d > 1e-6 ? dx / d : 1;
      ty = d > 1e-6 ? dy / d : 0;
      lx = aimX;
      ly = aimY;
    }
    // Pure pursuit steers at the carrot point itself (not merely parallel to
    // the local tangent), so an off-path ship converges back onto the curve.
    let sx = lx - ship.x;
    let sy = ly - ship.y;
    const steerLen = Math.hypot(sx, sy);
    if (steerLen > 1e-4) {
      sx /= steerLen;
      sy /= steerLen;
    } else {
      sx = tx;
      sy = ty;
    }

    // Corner speed: sample the turn angle at the next few waypoints and cap
    // speed so the thrust-limited trajectory can actually trace the arc. The
    // ship→projection leg is included as a real incoming segment so the entry
    // corner into an obstacle arc is braked for too (it used to be skipped
    // when the projection landed exactly on a waypoint).
    const pts: { x: number; y: number }[] = [{ x: ship.x, y: ship.y }];
    const pushPoint = (px: number, py: number): void => {
      const last = pts[pts.length - 1];
      if (Math.hypot(px - last.x, py - last.y) > 0.6) pts.push({ x: px, y: py });
    };
    pushPoint(projX, projY);
    for (const node of tail) pushPoint(node.x, node.y);
    let cornerSpeed = Infinity;
    let along = 0;
    for (let i = 0; i < pts.length - 2; i++) {
      const a = pts[i];
      const b = pts[i + 1];
      const c = pts[i + 2];
      const inLen = Math.hypot(b.x - a.x, b.y - a.y);
      const outLen = Math.hypot(c.x - b.x, c.y - b.y);
      along += inLen;
      if (inLen < 1e-4 || outLen < 1e-4) continue;
      const u1x = (b.x - a.x) / inLen;
      const u1y = (b.y - a.y) / inLen;
      const u2x = (c.x - b.x) / outLen;
      const u2y = (c.y - b.y) / outLen;
      const cross = u1x * u2y - u1y * u2x;
      const dot = clamp(u1x * u2x + u1y * u2y, -1, 1);
      const turn = Math.atan2(Math.abs(cross), dot);
      if (turn < 0.04) continue;
      const chord = Math.min(inLen, outLen);
      const radius = Math.max(2, chord / (2 * Math.max(0.02, Math.sin(Math.min(Math.PI * 0.5, turn * 0.5)))));
      const vCorner = Math.sqrt(AUTO_THRUST * 0.32 * radius);
      const brakeBudget = Math.max(0, along - 2);
      cornerSpeed = Math.min(cornerSpeed, Math.sqrt(vCorner * vCorner + 2 * AUTO_BRAKE * 0.45 * brakeBudget));
    }

    autoRouteBodyId = autoPath.length > 0 ? autoPath[0].bodyId : null;
    return {
      x: lx,
      y: ly,
      sx,
      sy,
      remaining,
      bodyId: autoPath.length > 0 ? autoPath[0].bodyId : null,
      cornerSpeed,
    };
  }

  function update(dt: number, now: number): void {
    parallax.x += (parallaxTarget.x - parallax.x) * Math.min(1, dt * 5);
    parallax.y += (parallaxTarget.y - parallax.y) * Math.min(1, dt * 5);

    if (phase === "badge") {
      const wantHold = pointerHolding || kbHolding;
      if (wantHold !== holdVisual) {
        holdVisual = wantHold;
        root.classList.toggle("is-holding", wantHold);
        setText(holdHintEl, wantHold ? copy.ignition : copy.holdHint);
      }
      holdP = wantHold
        ? Math.min(1, holdP + dt / (HOLD_MS / 1000))
        : Math.max(0, holdP - dt * 4);
      const offset = RING_C * (1 - holdP);
      if (Math.abs(offset - lastRingOffset) > 0.02) {
        lastRingOffset = offset;
        ringProgress.style.strokeDashoffset = String(offset);
      }
      const holdValue = holdP.toFixed(3);
      if (holdValue !== lastHoldValue) {
        lastHoldValue = holdValue;
        root.style.setProperty("--ee-hold", holdValue);
      }
      if (holdP >= 1) startLaunch(now);
      return;
    }

    if (phase === "launching") {
      launchProgress = Math.min(1, (now - launchAt) / LAUNCH_MS);
      ctrl.alpha += (0 - ctrl.alpha) * Math.min(1, dt * 14);
      if (launchProgress >= 1) {
        phase = "playing";
        playStartedAt = now;
        root.classList.add("is-playing");
        updateHud();
      }
      return;
    }

    // Playing
    for (const body of bodies) {
      body.prevWx = body.wx;
      body.prevWy = body.wy;
    }
    simDays += dt * GAME_DAYS_PER_SECOND;
    updateBodyPositions(dt);
    zoom += (zoomTarget - zoom) * Math.min(1, dt * 9);

    // Inverse-square gravity from every natural body (Sun, planets, dwarfs,
    // moons, Halley) is sampled once here: it is applied to the ship after
    // thrust below, and autopilot subtracts the same vector from its command
    // as feed-forward so planned routes and real motion agree.
    const gravity = gravityAtShip();
    const gravX = gravity.x;
    const gravY = gravity.y;
    gravAccelMs2 = Math.hypot(gravX, gravY) * M_S2_PER_PX_S2;
    gravSourceName = gravity.dominant || (bodies[0]?.name ?? "");

    // The temporary Earth-satellite hold is never a cage: any thrust input
    // (or autopilot, handled in setAuto) drops it and resumes free flight.
    if (homeState !== "idle" && (ctrl.pointerActive || keys.size > 0)) {
      const wasReturning = homeState === "returning";
      leaveHomeOrbit();
      if (wasReturning && autoOn) setAuto(false);
    }
    if (homeState === "returning") {
      const earth = earthBody;
      const erx = ship.x - earth.wx;
      const ery = ship.y - earth.wy;
      const erd = Math.hypot(erx, ery);
      if (erd > 1e-4) {
        const evx = dt > 1e-6 ? (earth.wx - (earth.prevWx ?? earth.wx)) / dt : 0;
        const evy = dt > 1e-6 ? (earth.wy - (earth.prevWy ?? earth.wy)) / dt : 0;
        const radialSpeed = ((ship.vx - evx) * erx + (ship.vy - evy) * ery) / erd;
        if (Math.abs(erd - HOME_ORBIT_PX) <= 1.25 && Math.abs(radialSpeed) <= 28) {
          arriveHome(now);
        }
      }
    }

    // Target velocity drives autopilot pursuit (needed for fast inner-system
    // passes and Halley's highly eccentric, visually-boosted orbit).
    let targetVx = 0;
    let targetVy = 0;
    if (dt > 1e-6) {
      targetVx = (currentTarget.wx - (currentTarget.prevWx ?? currentTarget.wx)) / dt;
      targetVy = (currentTarget.wy - (currentTarget.prevWy ?? currentTarget.wy)) / dt;
    }

    let dirX = 0;
    let dirY = 0;
    let magnitude = 0;
    let desiredAngle: number | null = null;
    if (ctrl.pointerActive) {
      const dx = ctrl.px - ctrl.anchorX;
      const dy = ctrl.py - ctrl.anchorY;
      const distance = Math.hypot(dx, dy);
      magnitude = Math.min(1, distance / CONTROL_RADIUS);
      magnitude *= magnitude;
      if (distance > 0.001) {
        dirX = dx / distance;
        dirY = dy / distance;
      }
    } else if (keys.size > 0) {
      const kx = (keys.has("d") || keys.has("arrowright") ? 1 : 0) - (keys.has("a") || keys.has("arrowleft") ? 1 : 0);
      const ky = (keys.has("s") || keys.has("arrowdown") ? 1 : 0) - (keys.has("w") || keys.has("arrowup") ? 1 : 0);
      const length = Math.hypot(kx, ky);
      if (length > 0) {
        dirX = kx / length;
        dirY = ky / length;
        magnitude = 1;
      }
    } else if (autoOn) {
      const returningHome = homeState === "returning";
      let aimX = currentTarget.wx;
      let aimY = currentTarget.wy;
      let aimVx = targetVx;
      let aimVy = targetVy;
      let aimReach = currentTarget.radius + SHIP_CLEARANCE + collisionReach(currentTarget);
      if (returningHome) {
        const earth = earthBody;
        const erx = ship.x - earth.wx;
        const ery = ship.y - earth.wy;
        const erd = Math.hypot(erx, ery);
        if (erd > 1e-4) {
          aimX = earth.wx + (erx / erd) * HOME_ORBIT_PX;
          aimY = earth.wy + (ery / erd) * HOME_ORBIT_PX;
        } else {
          aimX = earth.wx + HOME_ORBIT_PX;
          aimY = earth.wy;
        }
        aimVx = targetVx;
        aimVy = targetVy;
        aimReach = 0;
      }
      // Route planner: walk a tangent-arc waypoint path around every blocking
      // body on the way to the current aim point. The path is kept while it
      // is being flown (replanning every frame would restart the same tangent
      // and stall the ship); it is rebuilt only when the next leg is blocked
      // by a body that moved onto it, or when all waypoints are consumed and
      // the straight line to the live target is blocked again. Target velocity
      // is still fed forward and closing speed is braking-limited.
      let needPlan = !autoPathReady;
      if (!needPlan) {
        const lookX = autoPath.length > 0 ? autoPath[0].x : aimX;
        const lookY = autoPath.length > 0 ? autoPath[0].y : aimY;
        if (Math.hypot(lookX - ship.x, lookY - ship.y) > 1e-3) {
          for (const body of bodies) {
            // Guard against every non-target, non-moon body — including inner
            // planets skipped by the planner's Sun clearance, so cutting a
            // corner can never silently collide with Mercury.
            if (body === currentTarget || body.parent) continue;
            const limit = body.radius + SHIP_CLEARANCE + collisionReach(body) + 3.5;
            if (segmentPointDistance(ship.x, ship.y, lookX, lookY, body.wx, body.wy) < limit) {
              needPlan = true;
              break;
            }
          }
        }
      }
      if (needPlan) {
        autoPath = buildAutoPath(aimX, aimY);
        autoPathReady = true;
        autoRouteBodyId = autoPath.length > 0 ? autoPath[0].bodyId : null;
      }
      // Pure-pursuit carrot: follow the stored polyline smoothly instead of
      // braking to a stop at every waypoint. The tangent points at a lookahead
      // point on the path, so bends and U-turns become continuous arcs.
      const follow = followAutoPath(aimX, aimY);
      const hasWaypoints = autoPath.length > 0;
      const pathRemaining = follow.remaining;
      if (pathRemaining > 1e-3) {
        const brakeMargin = hasWaypoints
          ? 0.8
          : returningHome
            ? 0.4
            : aimReach * 0.45;
        const remaining = Math.max(0, pathRemaining - brakeMargin);
        const brakeFactor = hasWaypoints ? 0.88 : 1;
        let plannedClosing = Math.sqrt(2 * AUTO_BRAKE * brakeFactor * remaining);
        if (hasWaypoints && follow.cornerSpeed < plannedClosing) {
          plannedClosing = Math.max(6, follow.cornerSpeed);
        }
        const desiredVx = aimVx + follow.sx * plannedClosing;
        const desiredVy = aimVy + follow.sy * plannedClosing;
        // Feed-forward gravity cancellation: the physics step below adds
        // gravity after thrust, so commanding (dv / response - gravity)
        // makes the realized acceleration follow the navigation error.
        const cmdAx = (desiredVx - ship.vx) / AUTO_RESPONSE - gravX;
        const cmdAy = (desiredVy - ship.vy) / AUTO_RESPONSE - gravY;
        const acc = Math.hypot(cmdAx, cmdAy);
        if (acc > 0.05) {
          dirX = cmdAx / acc;
          dirY = cmdAy / acc;
          magnitude = clamp(acc / AUTO_THRUST, 0.025, 1);
          // Point the craft along its real thrust vector (including gravity
          // compensation) so the exhaust and nose stay aligned in turns.
          desiredAngle = Math.atan2(cmdAy, cmdAx);
        }
      }
    }
    thr = magnitude;
    // Pointer / WASD input is in screen space; map it back through the 3D
    // camera so "right" always visually pushes right regardless of yaw/pitch.
    const inputDirX = dirX;
    const inputDirY = dirY;
    let thrustX = dirX;
    let thrustY = dirY;
    if (!autoOn && magnitude > 0.02) {
      const [wdx, wdy] = screenDirToWorld(inputDirX, inputDirY, camYaw, camPitch);
      const wl = Math.hypot(wdx, wdy) || 1;
      thrustX = wdx / wl;
      thrustY = wdy / wl;
      desiredAngle = Math.atan2(thrustY, thrustX);
    }
    ctrl.dirX = inputDirX;
    ctrl.dirY = inputDirY;
    ctrl.mag = magnitude;

    // Thrust is applied in world space; zoom never changes world acceleration.
    // Velocity Verlet integration: half-kick with gravity sampled at the
    // current position, drift, then half-kick with gravity re-sampled at the
    // predicted position. Symplectic and time-reversible, so orbits in the
    // combined pull of the Sun, planets and moons stay smooth and stable
    // instead of drifting under plain forward-Euler stepping.
    const thrustAccel = autoOn ? AUTO_THRUST : SHIP_ACCEL_WORLD;
    const thrustAx = magnitude > 0.02 ? thrustX * thrustAccel * magnitude : 0;
    const thrustAy = magnitude > 0.02 ? thrustY * thrustAccel * magnitude : 0;
    ship.vx += (thrustAx + gravX) * dt * 0.5;
    ship.vy += (thrustAy + gravY) * dt * 0.5;

    const drag = Math.exp(-SHIP_DAMPING * dt);
    ship.vx *= drag;
    ship.vy *= drag;

    const prevShipX = ship.x;
    const prevShipY = ship.y;
    const moveX = ship.vx * dt;
    const moveY = ship.vy * dt;
    ship.x = prevShipX + moveX;
    ship.y = prevShipY + moveY;

    const gravityAfter = gravityAtShip();
    ship.vx += (thrustAx + gravityAfter.x) * dt * 0.5;
    ship.vy += (thrustAy + gravityAfter.y) * dt * 0.5;

    const speed = Math.hypot(ship.vx, ship.vy);
    // Autopilot does not clip its velocity: thrust, target motion and gravity
    // determine the real-time speed. Manual flight keeps its slingshot ceiling.
    if (!autoOn && speed > SHIP_SPEED_CEIL) {
      const scale = SHIP_SPEED_CEIL / speed;
      ship.vx *= scale;
      ship.vy *= scale;
    }

    // Smooth, inertia-like heading: no instant flips when changing thrust,
    // braking or swinging past a target.
    if (desiredAngle === null && magnitude <= 0.02 && speed > 6) {
      desiredAngle = Math.atan2(ship.vy, ship.vx);
    }
    if (desiredAngle !== null) {
      let diff = desiredAngle - ship.angle;
      while (diff > Math.PI) diff -= TAU;
      while (diff < -Math.PI) diff += TAU;
      const maxStep = 4.8 * dt;
      const step = clamp(diff * Math.min(1, dt * 10), -maxStep, maxStep);
      ship.angle += step;
    }

    const moveDist = Math.hypot(moveX, moveY);
    // Adaptive substeps keep fast autopilot runs / slingshots from tunnelling
    // through small moons or Voyager in a single frame.
    const steps = Math.min(240, Math.max(1, Math.ceil(moveDist / 0.8)));
    for (let s = 0; s < steps; s++) {
      const frac = (s + 1) / steps;
      ship.x = prevShipX + moveX * frac;
      ship.y = prevShipY + moveY * frac;
      let hit = false;
      for (const body of bodies) {
        // Interpolate the body across this frame too, so fast bodies like a
        // boosted Halley cannot tunnel through the ship between frames.
        const bpx = body.prevWx ?? body.wx;
        const bpy = body.prevWy ?? body.wy;
        const bx = bpx + (body.wx - bpx) * frac;
        const by = bpy + (body.wy - bpy) * frac;
        const dx = ship.x - bx;
        const dy = ship.y - by;
        const limit = body.radius + SHIP_CLEARANCE + collisionReach(body);
        if (dx * dx + dy * dy < limit * limit) {
          const invDt = dt > 1e-6 ? 1 / dt : 0;
          handleCollision(body, now, (body.wx - bpx) * invDt, (body.wy - bpy) * invDt, bx, by);
          hit = true;
          break;
        }
      }
      if (hit) break;
    }

    // Temporary Earth-satellite orbit: keep the ship glued to a calm prograde
    // circle around Earth (outside the Moon's 7.5 px lane), carrying Earth's
    // heliocentric velocity so leaving the hold is seamless.
    if (homeState === "orbiting") applyHomeOrbit(dt);

    // Hidden flying saucer encounter.
    if (!ufo.spawned) {
      if (visited >= 2 || now - playStartedAt > 28000) {
        if (visited >= 2) spawnUfo(now);
        else if (now - playStartedAt > 28000) spawnUfo(now);
      }
    }
    if (ufo.active) {
      ufo.x += ufo.vx * dt;
      ufo.y += ufo.vy * dt;
      ufo.phase += dt * 1.9;
      const udx = ship.x - ufo.x;
      const udy = ship.y - ufo.y;
      if (Math.hypot(udx, udy) < 7.5) {
        ufo.active = false;
        showToast(copy.ufoTitle, copy.ufoSub, false, now, 3200);
        spawnRipple(ufo.x, ufo.y, "#8fffd0", 20);
        spawnBurst(ufo.x, ufo.y, "#8fffd0", "#ffffff", 30);
      } else if (now >= ufo.until) {
        ufo.active = false;
        spawnRipple(ufo.x, ufo.y, "#8fffd0", 14);
      }
    }

    updateEffects(dt);
    ctrl.alpha += ((ctrl.pointerActive ? 1 : 0) - ctrl.alpha) * Math.min(1, dt * 14);
    updateHud();
    if (toastOn && now >= toastUntil) hideToast();
    if (finaleOn) {
      if (finaleQuoteSwapping) {
        if (calm || now >= finaleQuoteSwapAt) {
          setFinaleQuote(finaleQuoteIndex + 1, now);
        }
      } else if (now - finaleQuoteStartedAt >= finaleQuoteDurationMs) {
        const next = finaleQuoteIndex + 1;
        if (next >= copy.finaleQuotes.length) {
          hideFinale(now);
        } else {
          advanceFinaleQuote(now);
        }
      }
    }
  }

  function render(now: number, dt: number): void {
    const shipAlpha = phase === "launching"
      ? clamp((launchProgress - 0.5) / 0.35, 0, 1)
      : 1;
    stage.render({
      phase,
      now,
      dt,
      zoom: phase === "badge" ? DEFAULT_ZOOM : zoom,
      simDays,
      parallaxX: parallax.x,
      parallaxY: parallax.y,
      holdP,
      calm,
      camYaw,
      camPitch,
      focusX: camFree.active ? camFree.x : (camOrbit.sunFocus ? 0 : ship.x),
      focusY: camFree.active ? camFree.y : (camOrbit.sunFocus ? 0 : ship.y),
      screenOffsetX: camFree.active ? 0 : (camOrbit.sunFocus ? camOrbit.ox : 0),
      screenOffsetY: camFree.active ? 0 : (camOrbit.sunFocus ? camOrbit.oy : 0),
      ship: {
        x: ship.x,
        y: ship.y,
        vx: ship.vx,
        vy: ship.vy,
        angle: ship.angle,
      },
      thr,
      shipAlpha,
      bodies,
      targetId: currentTarget.id,
      ufo: {
        active: ufo.active,
        x: ufo.x,
        y: ufo.y,
        phase: ufo.phase,
      },
      particles,
      ripples,
      ctrl: {
        pointerActive: ctrl.pointerActive,
        alpha: ctrl.alpha,
        anchorX: ctrl.anchorX,
        anchorY: ctrl.anchorY,
        dirX: ctrl.dirX,
        dirY: ctrl.dirY,
        mag: ctrl.mag,
      },
      launchAt,
      launchProgress,
    });
  }

  function onPointerMove(e: PointerEvent): void {
    const rect = root.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0 && phase !== "launching") {
      parallaxTarget.x = clamp(((e.clientX - rect.left) / rect.width - 0.5) * 2, -1, 1);
      parallaxTarget.y = clamp(((e.clientY - rect.top) / rect.height - 0.5) * 2, -1, 1);
    }
    if (phase === "badge") return;
    if (panDragging && e.pointerId === panPointerId) {
      const mdx = e.clientX - panLastX;
      const mdy = e.clientY - panLastY;
      panLastX = e.clientX;
      panLastY = e.clientY;
      // Pan the free camera in world space: dragging right pulls the camera
      // left along the rotated screen axes. Unclamped by viewport size, so
      // repeated drags at any zoom can reach Voyager 1 around 167 AU.
      const [wdx, wdy] = screenDirToWorld(-mdx, -mdy, camYaw, camPitch);
      const invZoom = 1 / Math.max(zoom, 0.01);
      camFree.x = clamp(camFree.x + wdx * invZoom, -FREE_CAM_WORLD_LIMIT, FREE_CAM_WORLD_LIMIT);
      camFree.y = clamp(camFree.y + wdy * invZoom, -FREE_CAM_WORLD_LIMIT, FREE_CAM_WORLD_LIMIT);
      return;
    }
    if (camDragging && e.pointerId === camPointerId) {
      const mdx = e.clientX - camLastX;
      const mdy = e.clientY - camLastY;
      camLastX = e.clientX;
      camLastY = e.clientY;
      camYaw -= mdx * 0.0075;
      camPitch = clamp(camPitch + mdy * 0.0065, -1.15, 1.15);
      return;
    }
    if (ctrl.pointerActive && e.pointerId === ctrl.pointerId) {
      rootRect = rect;
      ctrl.px = e.clientX - rect.left;
      ctrl.py = e.clientY - rect.top;
    }
  }

  function onPointerUp(e: PointerEvent): void {
    pointerHolding = false;
    if (camDragging && e.pointerId === camPointerId) {
      camDragging = false;
      camPointerId = -1;
      root.classList.remove("is-orbiting");
    }
    if (panDragging && e.pointerId === panPointerId) {
      panDragging = false;
      panPointerId = -1;
      root.classList.remove("is-panning");
    }
    if (ctrl.pointerActive && e.pointerId === ctrl.pointerId) clearControl();
  }

  function onPointerCancel(e: PointerEvent): void {
    pointerHolding = false;
    if (camDragging && e.pointerId === camPointerId) {
      camDragging = false;
      camPointerId = -1;
      root.classList.remove("is-orbiting");
    }
    if (panDragging && e.pointerId === panPointerId) {
      panDragging = false;
      panPointerId = -1;
      root.classList.remove("is-panning");
    }
    if (ctrl.pointerActive && e.pointerId === ctrl.pointerId) clearControl();
  }

  function onRootPointerDown(e: PointerEvent): void {
    if (phase !== "playing") return;
    if ((e.target as Element | null)?.closest(".ee-nav, .ee-orient")) return;
    if (targetPickerOpen) {
      // A click on open space just dismisses the target picker; it must not
      // also fire the maneuvering thrusters on the same press.
      setTargetPicker(false);
      return;
    }
    const mouse = e.pointerType === "mouse";
    // Middle-drag or Shift+right-drag moves a free world-space camera; plain
    // right-drag (or Shift+left-drag for trackpads) orbits around the Sun in
    // ship view, or around the current free-camera target once panned away.
    const wantPan = mouse && (e.button === 1 || (e.button === 2 && e.shiftKey));
    const wantOrbit = e.shiftKey && !wantPan ? true : (mouse && e.button === 2 && !e.shiftKey);
    if (wantPan) {
      e.preventDefault();
      enterFreeCamera();
      panDragging = true;
      panPointerId = e.pointerId;
      panLastX = e.clientX;
      panLastY = e.clientY;
      root.classList.add("is-panning");
      try {
        root.setPointerCapture(e.pointerId);
      } catch {
        /* pointer capture is optional */
      }
      return;
    }
    if (wantOrbit) {
      e.preventDefault();
      exitPanDrag();
      if (!camFree.active) enterSunOrbit();
      camDragging = true;
      camPointerId = e.pointerId;
      camLastX = e.clientX;
      camLastY = e.clientY;
      root.classList.add("is-orbiting");
      try {
        root.setPointerCapture(e.pointerId);
      } catch {
        /* pointer capture is optional */
      }
      return;
    }
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    leaveHomeOrbit();
    exitSunOrbit();
    exitFreeCamera();
    if (autoOn) setAuto(false);
    rootRect = root.getBoundingClientRect();
    ctrl.pointerActive = true;
    ctrl.pointerId = e.pointerId;
    ctrl.anchorX = e.clientX - rootRect.left;
    ctrl.anchorY = e.clientY - rootRect.top;
    ctrl.px = ctrl.anchorX;
    ctrl.py = ctrl.anchorY;
    ctrl.dirX = 0;
    ctrl.dirY = 0;
    ctrl.mag = 0;
    root.classList.add("is-thrusting");
    try {
      root.setPointerCapture(e.pointerId);
    } catch {
      /* pointer capture is optional */
    }
  }

  function onBadgePointerDown(e: PointerEvent): void {
    if (phase !== "badge") return;
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    pointerHolding = true;
    root.classList.add("is-holding");
    setText(holdHintEl, copy.ignition);
    try {
      badgeEl.setPointerCapture(e.pointerId);
    } catch {
      /* pointer capture is optional */
    }
  }

  function onWheel(e: WheelEvent): void {
    if (phase !== "playing") return;
    if (targetPickerOpen) {
      e.preventDefault();
      setTargetPicker(false);
      return;
    }
    e.preventDefault();
    zoomTarget = clamp(zoomTarget * Math.exp(-e.deltaY * 0.0014), MIN_ZOOM, MAX_ZOOM);
  }

  function onKeyDown(e: KeyboardEvent): void {
    if (e.key === "Escape") {
      if (finaleOn) {
        e.preventDefault();
        hideFinale(performance.now());
        return;
      }
      if (targetPickerOpen) {
        e.preventDefault();
        setTargetPicker(false);
        return;
      }
      if (phase === "playing") {
        e.preventDefault();
        returnToBadge();
      }
      return;
    }
    if (phase === "badge") {
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        kbHolding = true;
      }
      return;
    }
    if (phase !== "playing") return;
    const key = e.key.toLowerCase();
    if (finaleOn) {
      // Quotes own the screen for their ETA-derived duration; only the replay
      // shortcut and Esc dismissal remain. Clicking never skips them.
      if (key === "g") {
        if (!e.repeat) {
          e.preventDefault();
          triggerUniverseFinale(performance.now());
        }
      }
      return;
    }
    if (key === "tab") {
      e.preventDefault();
      if (!e.repeat) setTargetPicker(!targetPickerOpen);
      return;
    }
    if (targetPickerOpen) {
      const pickerMoves: Record<string, "up" | "down" | "left" | "right"> = {
        arrowup: "up",
        arrowdown: "down",
        arrowleft: "left",
        arrowright: "right",
      };
      const pickerMove = pickerMoves[key];
      if (pickerMove) {
        e.preventDefault();
        if (!e.repeat) moveTargetFocus(pickerMove);
        return;
      }
      if (key === "home" || key === "end") {
        e.preventDefault();
        if (!e.repeat) {
          const edge = key === "home" ? navBodies[0] : navBodies[navBodies.length - 1];
          selectTarget(edge);
          const edgeRow = targetRowEls.get(edge.id);
          if (edgeRow) keepTargetRowVisible(edgeRow);
        }
        return;
      }
      if (key === "enter" || key === " ") {
        e.preventDefault();
        if (!e.repeat) setTargetPicker(false);
        return;
      }
      if (key !== "shift" && key !== "alt" && key !== "control" && key !== "meta") {
        // Any other action key dismisses the picker and keeps its gameplay meaning.
        setTargetPicker(false);
      }
    }
    if (key === "g") {
      if (!e.repeat && allExplored) {
        e.preventDefault();
        triggerUniverseFinale(performance.now());
      }
      return;
    }
    if (e.key === "=" || e.key === "+") {
      zoomTarget = clamp(zoomTarget * 1.25, MIN_ZOOM, MAX_ZOOM);
      return;
    }
    if (e.key === "-" || e.key === "_") {
      zoomTarget = clamp(zoomTarget / 1.25, MIN_ZOOM, MAX_ZOOM);
      return;
    }
    if (MOVE_KEYS.has(key)) {
      e.preventDefault();
      leaveHomeOrbit();
      exitSunOrbit();
      exitFreeCamera();
      if (autoOn) setAuto(false);
      keys.add(key);
    }
  }

  function onKeyUp(e: KeyboardEvent): void {
    if (e.key === " " || e.key === "Enter") {
      kbHolding = false;
      return;
    }
    keys.delete(e.key.toLowerCase());
  }

  function onBlur(): void {
    pointerHolding = false;
    kbHolding = false;
    keys.clear();
    if (targetPickerOpen) setTargetPicker(false);
    if (camDragging) {
      camDragging = false;
      camPointerId = -1;
      root.classList.remove("is-orbiting");
    }
    exitPanDrag();
    if (ctrl.pointerActive) clearControl();
  }

  function onContextMenu(e: Event): void {
    e.preventDefault();
  }

  function stopNavPointer(e: Event): void {
    e.stopPropagation();
  }

  function onFinalePointerDown(e: Event): void {
    e.stopPropagation();
  }

  function onFinaleWheel(e: Event): void {
    e.stopPropagation();
  }

  badgeEl.addEventListener("pointerdown", onBadgePointerDown);
  root.addEventListener("pointerdown", onRootPointerDown);
  root.addEventListener("contextmenu", onContextMenu);
  root.addEventListener("wheel", onWheel, { passive: false });
  navEl.addEventListener("pointerdown", stopNavPointer);
  navEl.addEventListener("wheel", stopNavPointer, { passive: true });
  finaleEl.addEventListener("pointerdown", onFinalePointerDown);
  finaleEl.addEventListener("wheel", onFinaleWheel, { passive: true });
  navGo.addEventListener("click", () => {
    if (phase !== "playing") return;
    setTargetPicker(false);
    setAuto(!autoOn);
  });
  navTrigger.addEventListener("click", () => {
    if (phase === "playing") setTargetPicker(!targetPickerOpen);
  });
  targetsListEl.addEventListener("click", onTargetRowClick);
  resetViewBtn.addEventListener("click", () => {
    if (phase === "playing") resetView();
  });
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
  window.addEventListener("pointercancel", onPointerCancel);
  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("keyup", onKeyUp);
  window.addEventListener("blur", onBlur);

  // Coalesce ResizeObserver bursts (window drag, ESD animations) into at most
// one canvas reallocation per animation frame.
  let resizeRaf = 0;
  const ro = new ResizeObserver(() => {
    if (resizeRaf) return;
    resizeRaf = requestAnimationFrame(() => {
      resizeRaf = 0;
      if (!disposed) resize();
    });
  });
  ro.observe(root);
  resize();
  updateHud();

  let lastFrame = performance.now();
  let rafId = 0;
  let lastFrameErrorLog = 0;
  function reportFrameError(stageName: string, err: unknown, now: number): void {
    if (now - lastFrameErrorLog > 4000) {
      lastFrameErrorLog = now;
      console.warn(`[easter-egg] ${stageName} frame error (recovering)`, err);
    }
  }
  function frame(now: number): void {
    if (disposed) return;
    const dt = Math.min(0.05, Math.max(0, (now - lastFrame) / 1000));
    lastFrame = now;
    // One bad frame must never kill the requestAnimationFrame loop (which
    // previously froze the whole easter egg until the page was reloaded).
    try {
      update(dt, now);
    } catch (err) {
      reportFrameError("update", err, now);
    }
    try {
      render(now, dt);
    } catch (err) {
      reportFrameError("render", err, now);
      try { stage.recover(); } catch { /* best-effort GPU surface recovery */ }
    }
    if (!disposed) rafId = requestAnimationFrame(frame);
  }
  rafId = requestAnimationFrame(frame);

  return () => {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(rafId);
    if (resizeRaf) cancelAnimationFrame(resizeRaf);
    themeObserver.disconnect();
    ro.disconnect();
    stage.dispose();
    badgeEl.removeEventListener("pointerdown", onBadgePointerDown);
    root.removeEventListener("pointerdown", onRootPointerDown);
    root.removeEventListener("contextmenu", onContextMenu);
    root.removeEventListener("wheel", onWheel);
    navEl.removeEventListener("pointerdown", stopNavPointer);
    navEl.removeEventListener("wheel", stopNavPointer);
    targetsListEl.removeEventListener("click", onTargetRowClick);
    finaleEl.removeEventListener("pointerdown", onFinalePointerDown);
    finaleEl.removeEventListener("wheel", onFinaleWheel);
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("pointercancel", onPointerCancel);
    window.removeEventListener("keydown", onKeyDown);
    window.removeEventListener("keyup", onKeyUp);
    window.removeEventListener("blur", onBlur);
    root.remove();
    if (!document.querySelector(".ee-root")) document.getElementById(STYLE_ID)?.remove();
  };
}
