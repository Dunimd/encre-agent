# `desktop/renderer/src/features/easter-egg-space.ts`

| Field | Value |
|---|---|
| Size | 3284 lines |
| Source | [easter-egg-space.ts](../../../../desktop/renderer/src/features/easter-egg-space.ts) |

## Summary

Three-canvas renderer for the ESD easter egg. `SpaceStage` owns the 2D sky
canvas, the WebGL layer and the 2D FX overlay, loads space textures from
`renderer/assets/space/` (credits in `assets/space/CREDITS.md`) and draws one
`SpaceFrame` per call:

- **3D camera**: every playing-frame layer goes through an oblique perspective
  projector (`makeProjector`) driven by `SpaceFrame.camYaw` / `camPitch`
  (yaw then pitch rotation plus distant-eye perspective, so near-side bodies
  scale up and paint last). The anchor point and its screen position come from
  `SpaceFrame.focusX/focusY` and `screenOffsetX/screenOffsetY`, letting the
  controller switch between ship-follow and Sun-pivot orbit views; the exported
  `projectWorldPoint` mirrors the same projection for anchoring. Orbit ellipses
  and moon rings are sampled as 3D
  polylines, belts/tails/particles/labels/probes project through the same
  camera, sphere and ring models are pre-multiplied by the camera matrix, and
  `drawGL` depth-sorts visible bodies. Ship heading is mapped to screen space
  before drawing its sprite at its projected position. `worldToScreenDir` /
  `screenDirToWorld` are exported for the controller's HUD arrow and
  screen-relative thrust input.
- **Sky (2D)**: ESO Milky Way panorama is downscaled once via
  `createImageBitmap` to an immutable 1536×768 bitmap (`skyBitmap`; falls back
  to the decoded `skyImg` on a rejected call or a 1.4 s grace timer) and painted
  into a cached `bgCanvas` only when its framing (zoom, parallax or slow ship
  drift) changes visibly; every other frame simply blits the cached backdrop and
  draws the cheap dynamic layers — twinkling near stars, asteroid and Kuiper
  belt dots (extra angular-rate multipliers `ASTEROID_BELT_TIME_SCALE` and
  `KUIPER_BELT_TIME_SCALE` keep the tiny dots drifting visibly), projected
  orbit paths for planets and parented moons, Halley's tail, ripples, collision
  particles, the breadcrumb trail behind the ship (`updateShipPath` /
  `drawShipPath`), the dashed real-time flight forecast ahead of it
  (`drawForecast`) and the single-nozzle exhaust trail. `SpaceFrame.forecast`
  carries the world-space forecast polyline computed in `easter-egg.ts`;
  `drawForecast` strokes it on the sky canvas with the theme accent at 0.5
  alpha, `setLineDash([3, 5])` and a slow dash drift, so it reads as a live
  prediction rather than a static orbit. While `SpaceFrame.homeOrbit` is true,
  trail points (`ShipTrailPoint`) are stored Earth-relative (`rel: true`) and
  drawn against Earth's live position, so the closed satellite loop stays
  centred on Earth instead of smearing with Earth's heliocentric motion;
  world-space approach points and Earth-relative hold points mix seamlessly
  (the jump guard converts the last point to world space), and `drawShipPath`
  projects each point through a shared `project` helper. Each trail sample
  records its own total fade time (`life`, 22 s near Earth or during the hold,
  7 s in open-space cruise) and fade profile (`near`) at creation; expired
  samples are retired only when their own lifetime reaches zero, and every
  segment takes its fade curve from its older endpoint, so there is no
  chunk-banding, no popped tail and no way for a previously dissolved old
  segment to brighten again after the near/far Earth test flips. Halley's
  orbit uses the same static stroke hierarchy as every other
  heliocentric body (selected / discovered / undiscovered); the former flowing
  dashed `setLineDash` special case was removed, leaving only `drawHalleyTail`
  comet-specific. No decorative gravity rings are drawn; gravity is simulated in
  `easter-egg.ts`. Collision ripples/particles and the exhaust trail are capped
  in screen space so high zoom never produces giant white blobs. All canvas
  accents (selected orbit, exhaust bloom, probe glints, ripples) are tinted from
  the theme accent pair and can be hot-swapped with `setAccent(accentHex,
  accent2Hex)`. The backdrop is self-healing against random black-sky failures:
  `loadSky` has a 6 s watchdog (`skyWatchdog`) and on error/timeout queues
  retries forever with exponential backoff (`scheduleSkyRetry`,
  `550 ms × 1.55^attempt`, capped at 8 s); `ensureSkyLoaded` resumes loading
  when the page regains focus/visibility (`pageshow`, `focus`,
  `visibilitychange` → `onPageResume`). Every 2 s (`bgRefreshAt`) `drawSky`
  forces a re-seed and calls `repairSkySource`, which uses `skySourceIsBroken`:
  an 8×8 canvas probe that detects a closed/blank `ImageBitmap` or an
  unloaded/zero-size `<img>` (a closed bitmap is dropped and the decoded
  `<img>` or a fresh load takes over; a `SecurityError` on readback from a
  tainted file-origin image is treated as healthy). `contextlost` on the sky
  canvas sets `skyCtxLost` and `rebuildSkyCanvas` swaps in a fresh cloned canvas
  (with fresh 2D context and DPR transform) so frames are never painted into a
  dead surface; `contextlost` on the detached backdrop sets `bgCtxLost`,
  `isBgContextAlive` combines that flag with `ctx.isContextLost()`, and
  `rebuildBgCanvas` creates a replacement cache canvas on demand; `paintSkyBg`
  wraps its `drawImage` loop in try/catch and drops a failing bitmap. While any
  of this is in flight `paintFallbackSky` renders a procedural emergency sky: a
  seeded 540-star parallax/twinkle field (`fallbackStars`) over a diagonal
  galactic band and core glow, so the canvas never degrades to an empty black
  frame.
- **GL (WebGL)**: real-time lit spheres with per-body textures and body looks
  (obliquity, spin, exposure, atmosphere rim, Earth cloud layer), ring meshes
  for Saturn and Uranus (camera-rotated, front/back split preserved), solar/
  planet glow quads and tiny-body dots. Pre-rendered
  images are uploaded as textures; a procedural fallback path draws flat discs
  if WebGL or textures are unavailable. Context creation uses `antialias: false`
  and `powerPreference: "default"`; `webglcontextlost` / `webglcontextrestored`
  are handled (the stage falls back to 2D while lost, then rebuilds programs,
  buffers, placeholder and cached textures on restore).
- **FX (2D)**: target ring, labels and flags, Voyager 1 (drawn as a rotated
  billboard from the real transparent NASA spacecraft render
  `assets/space/voyager1.png` — loaded by `loadVoyager`; width scales with the
  projected body radius and clamps to 14–108 px, with a tiny gold point only
  until the asset decodes), occasional UFO, a 2D vector spacecraft sprite
  (`drawShipSprite`) whose size scales with zoom (`shipVisualScale`)
  (24 px at the 2.6× reference, power 0.72 below reference with a 0.14 floor,
  capped at 1.12×; at the bottom of that scale it cross-fades into
  `drawShipPoint` across the `SHIP_POINT_SCALE = 0.22` ..
  `SHIP_POINT_SCALE + SHIP_POINT_BLEND = 0.32` band, roughly 0.30×–0.50×
  zoom, reaching the pure point at the 0.12× overview. `drawShipSprite` maps
  that scale through a smoothstep `rocketMix`, draws `drawShipPoint` beneath
  it with `presence = 1 − rocketMix` (its soft accent halo, white core and
  thrust tick grow 0.68×→1× as they fade in) and fades the rocket with
  `globalAlpha = alpha × rocketMix`, so the shrinking ship condenses into the
  compact bright core + halo + short exhaust tick instead of snapping in one
  frame and never rivals planets at min zoom), compact single-nozzle flame at normal
  zoom, warp streaks and the
  virtual joystick.

`resize(width, height, dpr)` keeps all three canvases and the cached backdrop in
sync, early-returns when nothing changed and avoids reallocating canvases whose
dimensions already match. `dispose()` removes the WebGL and 2D context
listeners (including the sky/backdrop `contextlost`/`contextrestored` handlers
and the `pageshow`/`focus`/`visibilitychange` resume listeners), clears the sky
retry timer and watchdog, closes the `skyBitmap` ImageBitmap, releases GL
resources, cached images, pending uploads and trail state.
`resetShipPath()` clears only the ship breadcrumb trail (`shipPath` /
`shipPathAcc`); the completion homecoming deliberately does **not** call it, so
the inbound approach trail joins the temporary Earth orbit. `SpaceFrame.homeOrbit`
controls whether new breadcrumb samples are stored world-space or
Earth-relative. `setAccent(accentHex, accent2Hex)` updates the stored accent colours,
RGB tuples and hex strings used by the 2D/GL layers on a live theme change. The
class is driven entirely by the `SpaceFrame` passed from `easter-egg.ts`; it
holds no game logic.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `SpaceBody` | interface | `export interface SpaceBody {` | PUBLIC |
| `SpaceParticle` | interface | `export interface SpaceParticle {` | PUBLIC |
| `SpaceRipple` | interface | `export interface SpaceRipple {` | PUBLIC |
| `SpaceCtrl` | interface | `export interface SpaceCtrl {` | PUBLIC |
| `SpaceFrame` | interface | `export interface SpaceFrame {` | PUBLIC |
| `SpaceStage` | class | `export class SpaceStage {` | PUBLIC |
| `worldToScreenDir` | function | `export function worldToScreenDir(dx, dy, camYaw, camPitch): [number, number]` | PUBLIC |
| `screenDirToWorld` | function | `export function screenDirToWorld(sx, sy, camYaw, camPitch): [number, number]` | PUBLIC |
| `projectWorldPoint` | function | `export function projectWorldPoint(wx, wy, focusX, focusY, zoom, camYaw, camPitch, w, h): { x: number; y: number; s: number }` | PUBLIC |

### `SpaceStage` public methods

| Method | Declaration | Visibility |
|---|---|---|
| `constructor` | `constructor(skyCanvas, glCanvas, fxCanvas, accentHex, accent2Hex)` | PUBLIC |
| `resize` | `resize(width: number, height: number, dpr: number): void` | PUBLIC |
| `render` | `render(f: SpaceFrame): void` | PUBLIC |
| `setAccent` | `setAccent(accentHex: string, accent2Hex: string): void` | PUBLIC |
| `resetShipPath` | `resetShipPath(): void` | PUBLIC |
| `dispose` | `dispose(): void` | PUBLIC |

## INTERNAL — non-exported helpers and data

`clamp`, `mod`, `mulberry32`, `parseHex`, `hexToRgb01`, `rgbaFromHex`,
`mat3Mul`, `rotX`, `rotY`, `rotZ`, `bodyModel`, `compileShader`,
`linkProgram`, `shipVisualScale`; interfaces/helpers `ScreenPoint`, `ShipTrailPoint`, `Projector`,
`CAM_DIST`, `makeProjector`; constants `SKY_ZOOM_REF`, `SHIP_ICON_LEN`, `SHIP_POINT_SCALE`, `SHIP_POINT_BLEND`, `GLOW_TEX_SIZE`,
`ASTEROID_BELT_TIME_SCALE`, `KUIPER_BELT_TIME_SCALE`, `SKY_URL`, `VOYAGER_URL`, `TEX_FILES`, `BODY_LOOKS`; GLSL sources `SPHERE_VS/FS`,
`RING_VS/FS`, `GLOW_VS/FS`; mesh builders `createSphereMesh`,
`createRingMesh`, `createQuadBuffer`, `makeGlowSprite`; cached backdrop helpers
`loadSky` (bakes `skyBitmap` with watchdog/timeout, exponential retry), `loadVoyager`, `paintSkyBg`, `paintFallbackSky`, `drawSky`, `markSkyRepaint`, `isBgContextAlive`, `rebuildBgCanvas`, `rebuildSkyCanvas`, `clearSkyTimers`, `skySourceIsBroken`, `repairSkySource`, `ensureSkyLoaded`, `scheduleSkyRetry`; texture helpers
`loadTextures`, `uploadTexture`, `bindSphereTexture`, `placeholderTex`,
`texImages` / `pendingTextures`; lifecycle `initGL`, `resetGLState`, `disposeGL`,
`onContextLost`, `onContextRestored`, `onSkyContextLost`, `onSkyContextRestored`,
`onBgContextLost`, `onBgContextRestored`, `onPageResume`, `onVisibilityChange`; draw passes `drawBelts`, `drawOrbits`,
`drawHalleyTail`, `drawEffects`, `drawGL`, `drawGlowQuad`, `drawSpherePass`,
`drawRingPass`, `drawFallbackBodies`, `drawTinyDots`, `updateShipPath`,
`drawShipPath`, `drawForecast`, `drawShipPoint`, `drawShipSprite`,
`shipBodyPath`, `drawProbes`, `fxDrawVoyager`, `fxDrawUfo`,
`drawTargetAndLabels`, `drawWarp`, `drawControl`.

