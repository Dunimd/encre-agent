# `desktop/renderer/src/features/easter-egg.ts`

| Field | Value |
|---|---|
| Size | 4849 lines |
| Source | [easter-egg.ts](../../../../desktop/renderer/src/features/easter-egg.ts) |

## Summary

Android-style two-stage easter egg for the ESD child window. Stage 1 is
deliberately bare: a single centered ignition emblem (a 124 px circular glass
button holding the Encre mark, wrapped by a thin 188 px hold-to-fill SVG ring)
floating directly over the dimmed ESO Milky Way panorama with pointer parallax.
A tiny pulsing hold hint (`copy.holdHint`) sits beneath it; there is no card,
heading block or extra chrome. Holding the emblem fills the ring, brightens the
halo via `--ee-hold` and switches the hint to `copy.ignition`; one second
launches a space-exploration game: the Sun, eight planets, major natural
satellites (Moon, Phobos, Deimos, Io, Europa, Ganymede, Callisto, Enceladus,
Titan, Miranda, Ariel, Titania, Oberon, Triton, Charon), Ceres, Pluto, asteroids
Vesta/Pallas/Hygiea and Kuiper dwarfs Haumea/Makemake/Eris, plus Halley's Comet and
Voyager 1 are evolved together by `updateBodyPositions(dt)` as a real **N-body**
system at the shared `GAME_DAYS_PER_SECOND = 3` clock — there is no visual time
compression. `initBodyDynamics()` seeds every heliocentric body from its real orbital
elements (Kepler equation at `epoch + simDays`) with the analytic velocity under
`SUN_MU`; Halley's elements are anchored to its real 1986 perihelion epoch (J2000
`L0 = 236.15`, `peri = 169.75`), placing it near its ~35 AU aphelion and falling
inbound in late 2026. Voyager 1 starts at `r = 167.4 AU`, `escapeAngleDeg = 205`
with radial `3.57 AU/yr` and tangential `0.55 AU/yr`, then decays and exits under
solar gravity. Every non-moon body advances with symplectic velocity Verlet using
the same Newtonian `gravityAt(wx, wy, body)` field (self skipped); moons are mounted
after their parent on a two-body circular orbit in `placeMoons(dt)` (`ω = dir ·
sqrt((μ_parent + μ_moon) / r³)` at the display `moonOrbitPx`, retrograde via
negative `periodDays`, `Body.moonAngle`) because display-scaled moon orbits cannot
survive direct solar tides. Earth's 120 s run stays between 0.9835–1.0163 AU and
sweeps 354.7°, and a free ship's heliocentric radius/angular momentum stay within
0.1 % over 120 s. Halley uses the same static heliocentric orbit stroke as
every other body (no animated dash); only its coma and tail are comet-specific. `MIN_ZOOM`
is 0.12 so the full aphelion and Kuiper belt fit an overview screen.
The 34 selectable/discoverable targets are presented in a freely selectable
target picker instead of being cycled one by one (`navBodies`). The list is
sorted radially from the Sun outward: `navOrderInfo` resolves each moon to its
parent's heliocentric semi-major axis and nests it directly after that parent,
ordered by `moonOrbitPx`, so the sequence reads Sun, Mercury, Venus, Earth,
Moon, Mars, Phobos, Deimos, Vesta, Ceres, Pallas, Hygiea, Jupiter and its moons,
Saturn and its moons, Halley, Uranus and its moons, Neptune, Pluto, Charon,
Haumea, Makemake, Eris, Voyager 1 — never planets first, then moons, then the
rest. The picker opens by clicking the bottom-right target readout or pressing
`Tab` (which toggles it rather than cycling), lists every target with a colored
dot, localized name and **live ship-to-target distance** (computed every HUD tick
from the ship's current position to each body by `updateTargetRowDistances` and
formatted with the same `fmtDistanceAU` helper as the bottom navigation readout,
so every row agrees with the selected-target distance as ship and bodies move;
the old heliocentric AU value is gone), and supports mouse selection as
well as spatial arrow-key navigation (`moveTargetFocus`), Home/End, Enter/Space
to close and Esc/outside-click to dismiss without firing thrusters. Selecting a
target updates navigation immediately and retargets a running autopilot. The
player pilots a
2D spacecraft (24 px at the ~2.6× zoom reference; `shipVisualScale` shrinks it
faster below reference and `drawShipSprite` cross-fades into the compact bright
point marker `drawShipPoint` across visual scale 0.22–0.32, roughly 0.50×→0.30×
zoom, growing the point's halo/core as the rocket fades instead of snapping, so
at `MIN_ZOOM` 0.12 it is a small luminous dot instead of a planet-sized rocket). It
is driven by screen-relative drag / WASD / arrows mapped through the 3D camera,
vacuum ballistic inertia (`SHIP_DAMPING = 0`, `SHIP_ACCEL_WORLD = 155`),
inverse-square gravity from every natural body (Sun, planets, dwarfs, all moons,
Halley; only man-made probes are skipped). Visible attitude is smoothed with a
`2.6 rad/s` slew limit and an `attitudeTarget`: manual thrust steers the nose
directly along the player's world thrust vector; coasting or autopilot flight
above `1.5 px/s` aims the nose along the actual velocity vector, so the rocket
no longer crabs sideways or flies backwards when the autopilot's transient
lateral / anti-gravity thrust command points away from its path; below that
speed it falls back to the thrust nozzle, and the scripted temporary Earth
orbit keeps its arrival attitude (no tangent spin). The Sun's gravitational parameter is fixed by real Kepler physics:
`SUN_MU = (2π / (EARTH_YEAR_DAYS / GAME_DAYS_PER_SECOND))² · AU_PX³` ≈ 575.255 px³/s², so Earth's 60 px orbit at 3 days/s has its real 365.256-day period. A single constant `G_WORLD = SUN_MU / SUN_MASS_KG` then gives **every** body `μ = G_WORLD × parseMassKg(body.mass)` from its catalogued real mass (Earth/Sun μ ratio = 3.0025e-6, matching the real mass ratio). There is no per-body surface-gravity tuning, no co-moving frame, no tidal scaling and no softening: `gravityAt(x, y, skip?, aheadSec = 0)` evaluates the pure Newtonian sum
`a = Σ μ_i · (r_i − r) / |r_i − r|³` over all bodies at the requested point (excluding `skip`, the body being integrated), and returns the dominant source by acceleration magnitude. Live integration calls it with `aheadSec = 0` (exact current body positions); the flight forecast passes `aheadSec > 0`, which advances every body along its current velocity for that look-ahead time inside the same function instead of duplicating the gravity formula. `gravityAtShip()` simply calls `gravityAt(ship.x, ship.y)`. It is the single gravity field used by ship integration, HUD and predictive flight code; autopilot reads the same sampled vector as feed-forward to compute the thrust needed (`cmdA = (desiredV − v)/τ − g`) while the physics step still applies gravity once. Flight integration is symplectic velocity Verlet (half-kick with starting gravity, drift, half-kick with gravity re-sampled at the predicted position). `REAL_SECONDS_PER_SIM_SECOND` is now exactly 259200 s (3 days); the HUD converts speeds with `KM_S_PER_PX_S` (≈9.61 km/s per px/s) and accelerations with `M_S2_PER_PX_S2` (≈0.0371 m/s² per px/s²), so readouts are physical equivalents: Earth's circular speed comes out at 29.78 km/s and solar pull at 1 AU at 5.93e-3 m/s². The `VEL` row shows `km/s` (`hud.kmPerSec`). The live `GRAV` readout (`#ee-grav`) shows physical `m/s²` (`fmtGravAccel` uses exponential notation below 0.001 and rounds ≥ 100 to an integer), e.g. `0.006 m/s² · SUN` near Earth; because planetary masses are real relative to the Sun at 1 AU = 60 px, the Sun remains the dominant attractor almost everywhere and small bodies cannot capture a coasting ship. The HUD `THR` row is real engine throttle: it shows 0 % only when autopilot is off and no input is applied (manual idle) or during the scripted temporary Earth-satellite orbit (`applyHomeOrbit`). Any genuine thrust is displayed instead of dead-banding to zero: integer percent at ≥ 1 %, one decimal under 1 % (e.g. `0.7%`), two decimals under 0.1 % (e.g. `0.08%`), and `<0.01%` for nonzero thrust below that; autopilot writes its live thrust fraction every frame (cruise, avoidance, braking, terminal and station-keeping corrections).
The top-left `ORBIT` row is no longer a copy of the nearest body's fixed orbit:
`computeShipOrbit` derives the ship's live osculating heliocentric orbit from
its position/velocity and `SUN_MU`, with a Kepler period anchored to
`EARTH_YEAR_DAYS`; `matchShipOrbit` switches the row to a catalog orbit when
the ship's current point lies on that body's orbital path (local radius within
6 % and `e < 0.3`, or its osculating elements match the orbit slot), showing
e.g. `Earth · 1.000 AU · 365.26 d` or `Mars · ...` (localized body name followed
by its orbit elements; the separate `orbitOf` builder was removed). Away from
every lane it shows `LIVE · <a> AU · <period>` (or just `copy.orbitEscape`
when energy ≥ 0), recalculated every HUD update; zh/zh-Hant localize units
while keeping the `·` separators, and ar/he use LRI/PDI isolates so numeric
segments stay intact in RTL. While the
post-finale temporary Earth-satellite hold is active (`homeState === "orbiting"`),
the ORBIT row shows the short `copy.earthSatellite` (e.g. `绕地球 · 临时`) instead; the
moment the player thrusts or enables autopilot the hold drops and the row
returns to its live orbit calculation. See
`easter-egg-i18n.md` for the complete 11-locale copy table. Launch places the ship in a clean prograde, near-circular
0.9 AU orbit ~120° ahead of Earth (`SUN_MU` circular velocity) so it visibly
orbits the Sun on its own; thrust, autopilot or collisions can leave, dive in or
slingshot. Collected body contact is an elastic-ish **bounce**, never a sticky landing: `handleCollision` lifts the ship 0.08 px outside the collision radius, reflects the incoming normal velocity with restitution (`0.55` star, `0.5` probe, `0.45` other bodies), keeps 84–90 % of tangential motion, and guarantees at least 5 px/s (7 px/s for the Sun) outward separation speed, so it immediately leaves the surface instead of remaining glued to it. A collision with the current autopilot target stops autopilot, while clipping an intermediate body only invalidates the route so it replans on the next frame. The temporary `homeState === "returning"` Earth capture still enters the finale Earth orbit via the nearest-phase handoff. Collision detection is swept: body positions are interpolated across each frame (`prevWx`/`prevWy`) against ship substeps so fast targets like boosted Halley cannot tunnel through, and `collisionReach` gives comets +4.6 world px of coma tolerance (probes keep +6). Autopilot has no separate `AUTO` button, label or keyboard shortcut: clicking
the 38 px circular **bearing-arrow button** (`#ee-nav-go`) in the bottom-right
navigation bar toggles it on/off, and its active state turns the arrow head
white with a lifted-accent trail and a soft accent glow (`navEl.is-auto`,
`navGo.is-on`, `aria-pressed`). It uses the same inertial physics as manual
flight instead of a fixed cruise speed: `AUTO_THRUST = SHIP_ACCEL_WORLD × 1.25`
(193.75 px/s²), `AUTO_BRAKE = AUTO_THRUST × 0.72` and a `0.55 s`
velocity-matching response. Autopilot computes the thrust acceleration needed for the desired net acceleration with feed-forward from the same gravity vector sampled in `update`: `cmdA = (desiredV − v) / AUTO_RESPONSE − g`. The shared integrator still adds gravity once (no second gravity model or double counting); the subtraction is purely the engine thrust command that lets the ship hold its trajectory or station against gravity. Under the older velocity-only law the command reached exactly zero whenever velocity matched the desired velocity, dropping `THR` to 0 % and letting gravity pull the ship off course; with feed-forward the engine keeps supplying the required anti-gravity thrust (e.g. a steady hold at a body). No autopilot acceleration deadband zeroes small commands — only manual pointer noise below 2 % is ignored when applying thrust. Each frame the desired velocity is the live target velocity plus the
pure-pursuit steering direction scaled by the closing-speed limit from `autoSpeedLimit(distance, targetSpeed)`: a binary-searched cap that accounts for both braking thrust and the time the attitude-limited nozzle needs to flip around (worst-case 180° at `π / ω(v)`), so the ship starts braking hundreds of pixels early and cannot overshoot while still turning. Cruise is capped at `AUTO_CRUISE = 0.9 · SHIP_MAX_WORLD` (67.5 px/s); gravity may still raise speed, in which case the limit bleeds it back down. `steerAutoThrust` turns the command into a load-limited thrust vector: heading slews at `ω = clamp(AUTO_THRUST · AUTO_TURN_LATERAL / max(speed, 16), 0.55, 3.0)` rad/s (lateral authority `AUTO_TURN_LATERAL = 0.5`, so turn radius is `v² / (0.5 · AUTO_THRUST)` and grows with speed), with a damped heading step and proportional throttle `clamp(cmdA / AUTO_THRUST, 0, 1) · max(align², AUTO_SLEW_THROTTLE_FLOOR)` (`AUTO_SLEW_THROTTLE_FLOOR = 0.02` retains a real nonzero fraction of the requested thrust during an attitude flip while never firing at full power sideways; tiny cruise/station-keeping thrust stays proportional and tiny). On ignition from slow drift (< 12 px/s) the heading aligns directly with the command (immediate nonzero thrust); at speed it starts from the current velocity vector and sweeps a wide arc. Verified over 12 autopilot routes (Earth/Moon/Mars/Jupiter/Saturn/Neptune/Pluto/Halley/Io/Titan/Triton/Voyager 1): every target was reached and HUD `THR` never read 0 % while autopilot was active.
Collision substeps scale as `ceil(moveDist / 0.8)` up to 240 so high-speed
autopilot runs and slingshots cannot tunnel through small moons or Voyager.
Obstacle routing is an explicit geometric path rather than reactive steering:
`buildAutoPath(aimX, aimY)` plans a tangent-and-arc polyline around blocking
bodies from the shared `autoObstacles()` set. Every non-target, non-moon body
is an obstacle disc of radius
`body.radius + SHIP_CLEARANCE + collisionReach(body) + margin` (`margin = 8`,
plus `STAR_EXTRA = 9` for the Sun), except bodies whose whole orbit sits inside
the Sun's safety disc (Mercury at this clearance) — routing around the Sun
already passes outside their collision radius, and treating them separately
would make the two safety circles overlap and flip-flop. Moons are skipped for
the same reason (their parents' discs and collision radii already cover them,
while their fast visual orbits made every replan change sides). When the
destination is a moon orbiting inside its parent's safety margin, the parent
disc is shrunk to a thin collision buffer (`reach + 1`..`dAim − 2.7`, only kept
if `dAim > capped + 2.2`) so the approach arcs around the parent instead of
diving through it. For each
earliest-hit blocker the planner evaluates both tangent-circle sides at
`R + 1.6` px, samples the arc every `0.34 rad`, adds a penalty for every
sampled segment that enters any other obstacle's safety disc, breaks near-ties
toward the side matching the previous `autoRouteSide` (or the ship's tangential
velocity on a head-on line), and emits waypoints tagged with the blocker's
`bodyId`; if the ship is already inside the inflated disc it inserts a radial
escape waypoint first. The resulting `autoPath` is re-planned against live body positions every 350 ms (`autoNextPlanAt`) and immediately when a body enters the next leg or the ship clips an obstacle; stale arcs around moving planets no longer accumulate into looped routes. Steering is a **pure-pursuit follower**,
`followAutoPath(aimX, aimY)`: it prunes waypoints within
`AUTO_WAYPOINT_CAPTURE = 2.2` px, projects the ship onto the real planned
segments (never an artificial ship→first-waypoint segment, which used to keep
the ship itself as the closest point), retires only waypoints the projection has
actually passed (`bestSeg + (t > 1e-4)`), and returns a carrot point
`clamp(AUTO_LOOKAHEAD + speed · 0.16, 6, 21)` px farther along the polyline
plus the steering unit vector toward that carrot (not merely the local tangent,
so an off-path ship converges back). It also samples upcoming corner turns
over the ship→projection leg plus the forward polyline, including the entry
corner into an obstacle arc, and caps speed via `autoSpeedLimit(along, vCorner)`
where `vCorner = √(AUTO_THRUST · AUTO_TURN_LATERAL · 0.72 · radius)` and
`radius` comes from the smaller adjacent chord and turn half-angle. Together
with the live-target `autoSpeedLimit(remaining, 0)` braking profile (margin
`0.8` while waypoints remain, `aimReach · 0.45` on final approach, `0.4` on
homecoming), turns and U-turns become wide load-limited arcs with no stop-and-
pivot corners, the autopilot trajectory follows the real slewed thrust vector,
and the visible nose aligns with the resulting velocity above `1.5 px/s`. When the
ship comes within one skin gap (`contactReach + 0.9`, excluding homecoming) of
the live target it counts as terminal contact: `handleCollision` stops
autopilot, bounces clear and runs discovery instead of letting a small planet
become a tight parking orbit. At the aim point a small station-keeping thrust
matches the target's velocity instead of leaving THR at zero.
`autoRouteBodyId` mirrors the current segment's body.
The mid-flight guard checks the current ship→next-waypoint (or aim) segment
against every non-target, non-moon body with
`radius + SHIP_CLEARANCE + collisionReach + 3.5` — deliberately including the
inner planets skipped by the Sun planner — and replans only on an intrusion.
`setAuto` and a target change clear the stored path so the next plan starts
from the current geometry. The old predictive `computeAutoAvoidance` steering
vector, its near-field bubble and periodic replanning were deleted.
Impacts plant flags and play
discovery toasts; flying
into Voyager 1 is now a real collision that discovers it and plays a Golden
Record Easter egg (first flyby gives the 55-language greeting toast, later
flybys cycle record facts). All stage copy, HUD labels, body names/taglines,
classification labels, discovery titles, completion-finale quotes and Voyager
facts come from `eggStringsFor(locale)` in `easter-egg-i18n.ts`, which covers
every renderer locale (`ar, de, en, es, he, ja, ko, pt, tr, zh, zh-Hant`) with
no English fallback; body fields (`name`, `cls`, `tagline`, `discovery`) are localized once at mount and reused by
labels, HUD, toast and gravity source names. Discovering the 34th and final
target triggers the completion finale (`triggerUniverseFinale`): it marks the
map complete, closes the target picker, hides any toast, starts the automatic
homecoming described below, and fades in `#ee-finale` as a transparent
full-window layer with **no card, scrim, kicker, counter, rule or progress
bar**. It contains only `#ee-finale-quote-wrap` with a large balanced white
`blockquote` (`#ee-finale-quote`, `copy.finaleQuotes`) — rendered directly over the starfield with
text-shadow for legibility. The author attribution element was removed from all
11 locale tables and from the DOM: the four localized entries form one
continuous passage across the four beats (connective openers and `\n` line
breaks preserved by `white-space: pre-line`, with no commas or full stops; the
last entry is the localized brand line “为了你 / For You / あなたのために …”
without a trailing period). Every beat — including the closing “For You” line —
uses the **same** typography, size, weight and colour (`.ee-finale-quote` only,
no `is-final` variant, no special scale/color animation); quotes switch with
pure opacity fades (no translate/scale slide).
There is no footer or key-hint row and no "star map complete" text anywhere:
the `finaleKicker` copy field was removed from `EggCopy` and all 11 locale
tables, and `#ee-near-bodies` only shows `visited / 34` (turning gold when
complete without appending a label). There are no ripple or spark bursts.
Quote timing is tied to the actual return flight rather than a fixed hold:
`estimateHomeEtaSec()` estimates the autopilot's remaining time to settle on
Earth's temporary orbit from the live Earth distance with a speed-capped
accelerate/cruise/brake profile — `gap = max(0, Earth distance − HOME_ORBIT_PX)`,
`accel = max(40, 0.78 · AUTO_THRUST)`, `brake = AUTO_BRAKE`,
`cruise = 0.82 · AUTO_CRUISE`, triangular profile
`sqrt(2 · gap · (1/accel + 1/brake)) + 0.5` below `dAcc + dBrake`, otherwise
`cruise/accel + cruise/brake + (gap − dAcc − dBrake)/cruise + 0.8`, and 0 when
already orbiting. `computeFinaleQuoteDurationMs(index)` recomputes each
quote's duration whenever that quote starts as
`clamp(live ETA ms / remaining quotes, FINALE_QUOTE_MIN_MS, FINALE_QUOTE_MAX_MS)`
with `FINALE_QUOTE_MIN_MS = 3200`, `FINALE_QUOTE_MAX_MS = 8000`,
`FINALE_FADE_MS = 380` and `FINALE_ARRIVAL_HOLD_MS = 1800`. Quotes cannot be
skipped by clicking or keys: there is no click handler, Space / Enter / → are
inert while the finale is on, `G` replays from the first quote and `Esc` hides
the overlay without leaving the game. `advanceFinaleQuote` / the update loop
crossfade to the next quote when the computed duration elapses. After the last
quote's duration elapses, the closing line is **never faded while
`homeState === "returning"`** — it stays on screen until Earth orbit is actually
reached, then lingers through the zoom-in for `FINALE_ARRIVAL_HOLD_MS` before
`hideFinale`. If arrival happens while earlier quotes remain, they finish in
orbit and the closing line fades normally at the end. Reduced-motion mode swaps
quotes instantly. If arrival happens while quotes remain, `arriveHome` sets
`pendingHomeToast` and `hideFinale` shows the homecoming toast after the overlay
closes so the two never overlap.

The homecoming is now an active autopilot flight that runs concurrently with
the quotes (`startReturnHome`, guarded by `homeAttempted` and
`homeState === "idle"`): it closes the picker, clears pointer/keyboard input,
exits Sun-pivot and free-camera modes, resets `camYaw`/`camPitch` to 0,
selects Earth in the navigation readout, sets `zoomTarget = MIN_ZOOM` so the
whole system pulls back into view, enables autopilot and sets
`homeState = "returning"`. While returning, autopilot aims at the point on
Earth's temporary orbit along the ship's current radial direction
(`Earth + radialDir · HOME_ORBIT_PX`), feeds forward Earth's heliocentric
velocity and uses `aimReach = 0`; Earth's moons are excluded from obstacle
routing so the capture is not deflected. Arrival triggers in `update` when the
ship's Earth-centric distance is within 1.25 px of `HOME_ORBIT_PX = 11.5` with
relative radial speed ≤ 28 px/s, or directly from `handleCollision` if the ship
touches Earth while returning. `arriveHome` sets `homeState = "orbiting"`,
turns autopilot off, captures the Earth-relative entry position and velocity
(`homeEntry`), picks the loop phase nearest the actual capture point
(`nearestHomeOrbitPhase`, 720-sample search) and records `homeArrivedAt`, resets
yaw/pitch to 0 and `zoomTarget = HOME_ZOOM = 5.4` (smooth zoom in; immediate in
calm mode), retargets Earth, **keeps** the inbound approach breadcrumb (no
`stage.resetShipPath()`), spawns an accent ripple and eases the ship onto the
closed temporary orbit around Earth. The orbit is a soft, slightly heart-like
loop rather than a literal heart: `HOME_LOOP_CONTROL` lists 12 mirror-symmetric
points (shallow top dimple, full upper lobes, gentle taper to a rounded bottom
tip) in multiples of `HOME_ORBIT_PX`, sampled through a closed Catmull-Rom
spline (`homeLoopRaw`) and arc-length parameterised in a 720-step table
(`homeOrbitPointAtPhase` / `homeOrbitState`, phase speed
`HOME_ORBIT_OMEGA = 0.95`, carrying Earth's heliocentric velocity). Arrival
never snaps to a fixed phase: `applyHomeOrbit` interpolates the capture point
onto the loop over `HOME_ENTRY_SEC = 0.85` with smoothstep position and the
exact derivative for velocity (`homeEntry.blend`), without changing the ship's
arrival attitude (it does not spin to follow the tangent). While
`homeState === "orbiting"`, `SpaceFrame.homeOrbit` makes `SpaceStage` store
breadcrumb points Earth-relative (`rel: true`) and draw them against Earth's
current position, so the closed loop stays centred on Earth instead of smearing
with Earth's heliocentric motion; the near-Earth trail lives 22 s and fades with
a slow curve so the soft heart-like outline stays connected before dissolving.
Each breadcrumb sample stores the lifetime it was born with and each trail
segment takes its fade curve from its older endpoint, so expiry reaches exactly
zero before removal and a faded segment can never reappear when the near-Earth
condition changes.
`copy.homeTitle` / `copy.homeSub` toast fires on arrival (after `hideFinale` if
the finale was still playing). The old eclipse veil (`beginHomecoming` /
`HOME_FADE_MS`) is gone. This remains explicitly a temporary classification,
never a cage: any pointer thrust, WASD/arrow key, autopilot toggle, selecting a
different target or leaving via input calls `leaveHomeOrbit()`, cancelling an
in-flight return (disabling autopilot if it was returning) or dropping the
orbit hold and restoring free flight with the current orbital velocity; the
HUD ORBIT row shows `copy.earthSatellite` only while the hold is active.
`homeAttempted` stays true so replaying the finale does not force another
return; `returnToBadge` clears the hold and resets `homeAttempted`. The bottom-right navigation readout's course arrow
points along the true projected screen bearing from the ship to the currently
selected target while flying (including rotated 3D views); in free-camera
mode it points from the free camera's world target instead, so it still guides
the pan toward a distant off-screen body. The readout distance remains the
ship-to-target distance; the target name and distance sit beside the arrow, with
no numeric index. `Esc` closes an open target picker first, otherwise returns to
the badge without losing discoveries.

The playing HUD is deliberately clean and mostly frameless: the telemetry and
spec readouts are typography, two-tone labels and thin SVG instrument marks
floating directly over the starfield, with no panels, cards, pills or
box-in-box containers behind text. Interactive controls reuse the app's single
liquid-glass material instead of inventing their own chrome:
`.ee-root` defines
`--ee-glass-surface: color-mix(in srgb, rgba(20, 24, 34, .58) 42%, rgba(4, 7, 15, .56))`
and local `--glass-tint: rgba(20, 24, 34, .58)` / `color-scheme: dark` pinned on
`.ee-root`, so the easter egg stays a dark starfield instrument even when the
host app is in light mode (previously the app's pale `--glass-tint` washed the
surfaces out into light grey). Every glass surface consumes
`blur(var(--glass-blur, 28px)) saturate(var(--glass-saturate, 180%))`
with no border or hairline — the round `.ee-badge`, the `.ee-nav-bar` capsule
and the 20 px `.ee-targets-list` panel. The controls still follow the active theme accent
rather than a hardcoded blue: `resolveThemeAccent()` reads the app's root
`--accent` (fallback `DEFAULT_ACCENT = #c59a6b`) and `deriveAccent2Hex` lifts
it 40 % toward white for the companion colour; a `MutationObserver` on
`<html>` watching `data-theme` / `data-skin` re-resolves both hex values,
writes `--ee-accent` / `--ee-accent-2` on `.ee-root` and calls
`stage.setAccent(...)`, so arrows, axis labels, focus marks and the nav active
glow all hot-swap with the theme while the surfaces stay dark. Four corner
anchors surround one bottom-centre controls legend.
Top-inline-start holds the target readout as a quiet museum label in the app
sans face: one compact inline head line combining a 15 px medium name with the
10 px theme-accent class (`G2V` is expanded to a localized “yellow dwarf · G2V”
label), then one inline facts line (`RADIUS` + grouped locale number, `MASS` +
`× 10ⁿ` superscript form), an `ORBIT` line, and a dim explored counter
(`explored` label + `visited / 34`). The old catalog code (`(SOL-003)`), stacked
24 px name/eyebrow, mono table and `.ee-spec` grid were removed; `formatMassDisp`
and `formatRadiusDisp` build the display strings in `updateHud`, and the block
is `min(340px, calc(100vw - 214px))` wide so it never collides with the
top-right instrument cluster. A real-time dashed **flight forecast**
(`computeTrajectoryForecast`, drawn by `SpaceStage.drawForecast`) leaves the
ship: it integrates symplectic velocity Verlet with the shared `gravityAt`
field, linearly propagated body positions and the current control acceleration
held constant — pure coasting when thrust is off, or the arc the current manual
input / autopilot thrust is carving while burning. It is skipped in
badge/launching/calm/temporary Earth-hold states, stops at the first predicted
impact, caps at 480 steps (24 s) or about 520 projected screen pixels at the
current zoom, and is recomputed every rendered frame from the live ship state. The `Body` catalog no longer carries `code`, `kindLabel`,
or inline `taglineEn/Zh` / `discoveryEn/Zh` fallbacks: `easter-egg-i18n.ts` is
the only description source. Top-inline-end holds
`.ee-orient` containing only the orientation gizmo (`.ee-axes`, 80 px, with
`.ee-axes-back` transparent so there is no plate or circle around it); there is
no standalone reset button or pill anymore. View reset is the **R** key, listed
at the end of the persistent bottom legend (`${copy.hudHint} · R ${hud.resetView}`,
localized in all 11 locales). Bottom-inline-start holds ship
telemetry in a compact two-column `.ee-tele` grid (THR / ZOOM, VEL / GRAV, then
a full-width POS row). Bottom-inline-end holds `.ee-nav`, aligned with the
telemetry row: the borderless, glass `.ee-nav-bar` capsule holds two hit
targets side by side. On the start side is the 38 px circular transparent
`#ee-nav-go` button containing the bearing arrow (a 30 px course-arrow SVG with
a filled head and translucent trail, no rings or ticks; its accessible
`label`/`title` is `copy.autoNavigate`) — clicking it directly toggles the
autopilot, and its active state brightens the arrow head to white, paints the
trail with the lifted accent and adds a breathing accent glow (disabled under
`.ee-root.is-calm`). Next to it is `#ee-nav-trigger`, which shows the selected
target's localized name over its live distance with a small chevron and opens
the target picker. There is no `AUTO` text, status dot or separate toggle
button anywhere in the bar. Keyboard focus never draws
an outline box around HUD controls; it instead brightens the label or arrow glow. The target picker (`#ee-targets`, `.ee-targets`) opens above
`.ee-nav-bar` as a transparency wrapper around the glass `.ee-targets-list`
(the old `.ee-targets::before` gradient wash is hidden, so there is no frame
inside a frame). The list is two columns of 17 rows at 25 px above 620 px width
and a single scrolling column at ≤ 620 px (no index readout); each row shows a
colored body dot, localized name and live ship-to-target AU distance (same
two-decimal/three-decimal `fmtDistanceAU` formatting as the bottom readout,
refreshed every frame by `updateTargetRowDistances`), and hover / active
states only indent the row slightly, brighten the text/dot and tint the name
with `--ee-accent-2` — no background wash, box or rule that would read as a
card inside the glass. The list stays scrollable at
`max-height: min(58vh, 452px)` and keeps the active target in view on open or
arrow navigation. One persistent monospace legend (`#ee-hint`, `.ee-hint`) sits
centred at `bottom: 20px` between those clusters; it lifts to `bottom: 84px`
(and the toast to `bottom: 138px`) at widths ≤ 960 px. In RTL locales (`ar`,
`he`) corner anchors mirror through `inset-inline-start` / `inset-inline-end`,
grid columns flow right-to-left and letter-spacing is zeroed on tracked
HUD/nav/picker labels. The legend fixes the R reset key plus localized
`hud.resetView` after `copy.hudHint` in every locale. The discovery toast sits above the legend
(`bottom: 76px` default). 

The playing view has a real 3D orbital camera: **right-drag** (or
Shift+left-drag) yaws and pitches the ecliptic plane (pitch clamped to ±1.15
rad) with perspective scaling; wheel zoom, `+`/`-` and the target readout are
unchanged. **Shift+right-drag or middle-drag** enters a free world-space
camera (`camFree`, limited to ±240 AU from the Sun) initialized from the world
point at the viewport center. Panning moves `camFree` along the rotated screen
axes scaled by `1 / zoom`, so it is not clamped to the viewport and can travel
out to Voyager 1 at ~167 AU; wheel zoom and right-drag rotation then pivot
around `camFree` instead of snapping back. Left-drag thrust, WASD, enabling
autopilot or returning to the badge exits the free camera and returns to
centered ship-follow. Right-drag while not in free-camera mode enters
Sun-pivot mode (`camOrbit`): the camera anchor switches from the ship to world
origin via `projectWorldPoint`, preserving the Sun's on-screen position
(offset clamped to ±32% of the viewport) so the solar system rotates around
the Sun while the ship visibly orbits it; left-drag thrust, WASD, enabling
autopilot or returning to the badge exits back to ship-follow. `SpaceStage`
projects every layer through that camera, and the controller converts
screen-space input back to world space via `screenDirToWorld` so "right"
always pushes or pans visually right. `camYaw` /
`camPitch` are reset when returning to the badge. A live 3D coordinate gizmo
(`#ee-axes`, 80 px SVG in the top inline-end `.ee-orient` horizontal cluster,
shrinking to 62 px in the compact media query, with `paint-order: stroke`
halos on its 8 px axis labels; clear of the controls legend and of the top-left
HUD) is refreshed
on every `updateHud()` by `updateAxes()`: X (theme accent, `--ee-accent`) and
Y (lifted accent, `--ee-accent-2`) are the ecliptic plane unit vectors
`(cos yaw, cos pitch · sin yaw)` and `(-sin yaw, cos pitch · cos yaw)`, and Z
(48 % accent mixed with pale white `#f4f7ff`, ecliptic north) projects to
`(0, -sin pitch)`, with arrows foreshortened by the real camera projection; in
the default top-down view Z collapses to a small ring around the origin so the
user can always read the 3D frame after orbiting the view. Pressing **R**
(`onKeyDown`, ignored with Ctrl/Meta/Alt) calls `resetView()`: it exits Sun-pivot
and free-camera modes, cancels any active orbit drag, sets `camYaw = 0` /
`camPitch = 0` and refreshes the HUD, leaving zoom, ship state and autopilot
untouched. Clicks inside `.ee-orient` or `.ee-nav` are excluded from the stage
pointer handler so
the controls never trigger thrust or camera drag; wheel events over `.ee-nav`
scroll the target list without zooming, and while the target picker is open an
outside click or wheel only dismisses it. Collision rings/sparks and
the ship exhaust trail are screen-clamped (and particle speeds are zoom-
compensated) so high zoom stays crisp instead of producing giant white blobs.
The stage also draws a real breadcrumb trail behind the ship (per-sample
lifetimes, smooth segment fade) and a dashed live flight forecast ahead of it,
so orbital arcs and slingshots stay legible without ghost trails or a static
canned orbit.

Rendering is delegated to `SpaceStage` (see `easter-egg-space.md`) across three
stacked canvases: `.ee-sky` (cached, dimmed 2D Milky Way backdrop / belts /
orbits / Halley tail / particles and exhaust), `.ee-gl` (WebGL textured spheres,
ring meshes and soft glows) and `.ee-canvas` (2D labels, flags, target ring,
small 2D ship sprite and exhaust flame, probes, warp streaks and virtual
joystick). Ship physics, gravity, autopilot, camera zoom and state
transitions stay in this module.

The mount caps backing-store DPR so three full-window canvases stay within a
fixed pixel budget, coalesces ResizeObserver bursts into one resize per animation
frame, and skips redundant resizes. All styles are injected once under
`<style id="ea-easter-egg-style">` and are scoped beneath `.ee-root`; the mount
function returns a cleanup that cancels the RAF loop (and any pending resize
frame), disconnects the ResizeObserver and the html theme/skin MutationObserver,
disposes `SpaceStage`, removes every window/root/nav listener (including the
target-list click handler and the nav wheel blocker), closes any open target
picker state, and drops the style when no instance remains.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `mountEasterEgg` | function | `export function mountEasterEgg(container: HTMLElement): () => void {` | PUBLIC |

## INTERNAL — non-exported functions

`ensureStyle`, `parseHex`, `parseMassKg`, `mod`, `clamp`, `solveKepler`, `homeLoopRaw`, `homeOrbitPointAtPhase`, `homeOrbitState`, `nearestHomeOrbitPhase`, `collisionReach`, `toHant`, `localizeOrbitZh`, `localizeUnitZh`, `rgbToHex`, `deriveAccent2Hex`, `resolveThemeAccent`, `q`, `setText`, `navOrderInfo`, `exitPanDrag`, `exitFreeCamera`, `enterFreeCamera`, `exitSunOrbit`, `enterSunOrbit`, `initBodyDynamics`, `placeMoons`, `updateBodyPositions`, `resize`, `showToast`, `hideToast`, `estimateHomeEtaSec`, `computeFinaleQuoteDurationMs`, `setFinaleQuote`, `hideFinale`, `advanceFinaleQuote`, `startReturnHome`, `triggerUniverseFinale`, `leaveHomeOrbit`, `applyHomeOrbit`, `arriveHome`, `spawnRipple`, `spawnBurst`, `discover`, `setAuto`, `updateTargetRowDistances`, `refreshTargetRows`, `buildTargetPickerRows`, `selectTarget`, `keepTargetRowVisible`, `setTargetPicker`, `moveTargetFocus`, `onTargetRowClick`, `resetView`, `fmtSignedAU`, `formatMassDisp`, `formatRadiusDisp`, `fmtDistanceAU`, `fmtGravAccel`, `computeShipOrbit`, `matchShipOrbit`, `formatLiveOrbit`, `updateAxes`, `updateHud`, `startLaunch`, `clearControl`, `returnToBadge`, `updateEffects`, `spawnUfo`, `handleCollision`, `segmentPointDistance`, `gravityAt`, `gravityAtShip`, `computeTrajectoryForecast`, `autoObstacles`, `buildAutoPath`, `autoSpeedLimit`, `followAutoPath`, `steerAutoThrust`, `update`, `render`, `onPointerMove`, `onPointerUp`, `onPointerCancel`, `onRootPointerDown`, `onBadgePointerDown`, `onWheel`, `onKeyDown`, `onKeyUp`, `onBlur`, `onContextMenu`, `stopNavPointer`, `onFinalePointerDown`, `onFinaleWheel`, `reportFrameError`, `frame`
`fmtGravAccel`, `formatMassDisp`, `formatRadiusDisp`, `computeShipOrbit`, `matchShipOrbit`, `formatLiveOrbit`,
`deriveAccent2Hex`, `resolveThemeAccent`,
`homeLoopRaw`, `homeOrbitPointAtPhase`, `homeOrbitState`, `nearestHomeOrbitPhase`,
`updateAxes`, `resetView`, `estimateHomeEtaSec`, `computeFinaleQuoteDurationMs`,
`leaveHomeOrbit`, `startReturnHome`, `applyHomeOrbit`,
`arriveHome`, `setFinaleQuote`, `advanceFinaleQuote`, `triggerUniverseFinale`,
`hideFinale`, `segmentPointDistance`, `gravityAt`, `gravityAtShip`, `computeTrajectoryForecast`, `autoObstacles`,
`buildAutoPath`, `followAutoPath`,
`navOrderInfo`, `refreshTargetRows`, `updateTargetRowDistances`,
`buildTargetPickerRows`, `selectTarget`, `keepTargetRowVisible`,
`setTargetPicker`, `moveTargetFocus`, `onTargetRowClick`



