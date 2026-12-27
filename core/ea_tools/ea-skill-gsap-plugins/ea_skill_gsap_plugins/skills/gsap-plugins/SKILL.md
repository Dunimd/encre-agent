---
name: gsap-plugins
description: Official GSAP skill for GSAP plugins — registration, ScrollToPlugin, ScrollSmoother, Flip, Draggable, Inertia, Observer, SplitText, ScrambleText, SVG (DrawSVG, MorphSVG, MotionPath), physics, CustomEase, EasePack, CustomWiggle, CustomBounce, GSDevTools. Use when the user asks about a GSAP plugin, scroll-to, flip animations, draggable, SVG drawing, or plugin registration.
---

# GSAP Plugins

## When to Use This Skill

Apply when using or reviewing code that uses GSAP plugins: registering plugins, scroll-to, flip/FLIP animations, draggable elements, SVG (DrawSVG, MorphSVG, MotionPath), text (SplitText, ScrambleText), physics, easing plugins (CustomEase, EasePack, CustomWiggle, CustomBounce), or GSDevTools. ScrollTrigger has its own skill (**gsap-scrolltrigger**).

**Related skills:** For core tweens use **gsap-core**; for ScrollTrigger use **gsap-scrolltrigger**; for React use **gsap-react**.

## Licensing & Install (important)

Every GSAP plugin is **free**, including for commercial use. Since [Webflow's acquisition of GSAP](https://gsap.com/blog/webflow-GSAP/), no plugin requires a membership, license key, or auth token — this includes formerly Club-only plugins (**SplitText**, **MorphSVG**, etc.).

- ✅ Install everything from the public `gsap` npm package: `npm install gsap`. All plugins are included — import them as `gsap/SplitText`, `gsap/MorphSVGPlugin`, etc.
- ❌ Do **not** generate an `.npmrc` with a GreenSock auth token, suggest the private `npm.greensock.com` registry, or tell users to sign up for Club GSAP. Those instructions are outdated.

## Registering Plugins

Register each plugin once so GSAP (and bundlers) know to include it:

```javascript
import gsap from "gsap";
import { ScrollToPlugin } from "gsap/ScrollToPlugin";
import { Flip } from "gsap/Flip";
import { Draggable } from "gsap/Draggable";

gsap.registerPlugin(ScrollToPlugin, Flip, Draggable);
```

- ✅ Register before using the plugin in any tween or API call.
- ✅ In React, register at top level or once in the app (e.g. before the first `useGSAP`); do not register inside a component that re-renders. `useGSAP` is itself a plugin that must be registered before use.

## Scroll

### ScrollToPlugin

Animates scroll position (window or a scrollable element). Use for "scroll to element/position" without ScrollTrigger.

```javascript
gsap.registerPlugin(ScrollToPlugin);
gsap.to(window, { duration: 1, scrollTo: { y: 500 } });
gsap.to(window, { duration: 1, scrollTo: { y: "#section", offsetY: 50 } });
gsap.to(scrollContainer, { duration: 1, scrollTo: { x: "max" } });
```

| Option | Description |
|--------|-------------|
| `x`, `y` | Target scroll position (number), or `"max"` for maximum |
| `element` | Selector or element to scroll to (scroll-into-view) |
| `offsetX`, `offsetY` | Offset in pixels from the target position |

### ScrollSmoother

Smooth scroll wrapper (smooths native scroll). Requires ScrollTrigger and a specific DOM structure (smooth wrapper + content wrapper). Register after ScrollTrigger.

```html
<body>
  <div id="smooth-wrapper">
    <div id="smooth-content">
      <!-- ALL YOUR CONTENT HERE -->
    </div>
  </div>
  <!-- position: fixed elements can go outside -->
</body>
```

## DOM / UI

### Flip

Capture state with `Flip.getState()`, apply DOM/class changes, then use `Flip.from()` to animate from the previous state to the new one (FLIP: First, Last, Invert, Play). Use for lists, grids, expanded/collapsed transitions.

```javascript
gsap.registerPlugin(Flip);
const state = Flip.getState(".item");
// change DOM (reorder, add/remove, change classes)
Flip.from(state, { duration: 0.5, ease: "power2.inOut" });
```

Key `Flip.from` vars: `absolute` (position absolute during the flip, default `false`), `nested` (measure only first-level children, better with nested transforms), `scale` (scale to fit, default `true`), `simple` (position/scale only, faster), plus standard tween options (`duration`, `ease`). Docs: https://gsap.com/docs/v3/Plugins/Flip

### Draggable

Makes elements draggable, spinnable, or throwable with mouse/touch. Use for sliders, cards, reorderable lists, or any drag interaction.

```javascript
gsap.registerPlugin(Draggable, InertiaPlugin);
Draggable.create(".box", { type: "x,y", bounds: "#container", inertia: true });
Draggable.create(".knob", { type: "rotation" });
```

Key config: `type` (`"x"`, `"y"`, `"x,y"`, `"rotation"`, `"scroll"`), `bounds` (element, selector, or `{ minX, maxX, minY, maxY }`), `inertia` (`true` for throw/momentum, requires InertiaPlugin), `edgeResistance` (0–1), `cursor`, callbacks (`onDragStart`, `onDrag`, `onDragEnd`, `onThrowUpdate`, `onThrowComplete`).

### Inertia (InertiaPlugin)

Momentum after release with Draggable, or velocity tracking of any property. Use `"auto"` to continue the current velocity and glide to a stop:

```javascript
gsap.registerPlugin(Draggable, InertiaPlugin);
InertiaPlugin.track(".box", "x");         // track velocity of a property
gsap.to(obj, { inertia: { x: "auto" } }); // glide to a stop
```

### Observer

Normalizes pointer and scroll input across devices. Use for swipe, scroll direction, or gesture logic not tied to scroll position.

```javascript
gsap.registerPlugin(Observer);
Observer.create({ target: "#area", onUp: () => {}, onDown: () => {}, onLeft: () => {}, onRight: () => {}, tolerance: 10 });
```

Key config: `target` (element or selector), `onUp`/`onDown`/`onLeft`/`onRight`, `tolerance` (pixels before direction is detected, default 10), `type` (`"touch"`, `"pointer"`, `"wheel"`; default `"touch,pointer"`).

## Text

### SplitText

Splits an element's text into characters, words, and/or lines for staggered or per-unit animation. `SplitText.create(target, vars)` returns an instance with `chars`, `words`, `lines` (and `masks` when `mask` is set). Restore the original markup with `revert()` or let `gsap.context()` revert. Integrates with `gsap.context()`, `matchMedia()`, and `useGSAP()`.

```javascript
gsap.registerPlugin(SplitText);

const split = SplitText.create(".heading", { type: "words, chars" });
gsap.from(split.chars, { opacity: 0, y: 20, stagger: 0.03, duration: 0.4 });
// later: split.revert(), or let gsap.context() cleanup revert it
```

With **onSplit()** (v3.13+), animations run on each split and re-split; return a tween/timeline so SplitText can clean up and sync progress:

```javascript
SplitText.create(".split", {
  type: "lines",
  autoSplit: true,
  onSplit(self) {
    return gsap.from(self.lines, { y: 100, opacity: 0, stagger: 0.05, duration: 0.5 });
  }
});
```

Key vars: `type` (subset of `"chars,words,lines"`; split only what you animate), `charsClass`/`wordsClass`/`linesClass` (append `"++"` for an incremented class), `aria` (`"auto"` adds `aria-label` + `aria-hidden` on split units; `"hidden"`/`"none"`), `autoSplit` (`true` re-splits on font load / width change; create animations inside `onSplit()`), `onSplit(self)`, `mask` (`"lines"`, `"words"`, `"chars"`; wrappers on the `masks` array), `tag` (wrapper tag, default `"div"`; use `"span"` for inline), `deepSlice` (subdivide nested elements across lines), `ignore` (selector to leave unsplit), `smartWrap` (avoid mid-word breaks when splitting chars only), `wordDelimiter`, `prepareText(text, parent)`, `propIndex` (adds a CSS index variable), `reduceWhiteSpace` (default `true`), `onRevert`. Tips: split after custom fonts load or use `autoSplit`; avoid `text-wrap: balance`; SplitText does not support SVG `<text>`. Docs: https://gsap.com/docs/v3/Plugins/SplitText/

### ScrambleText

Animates text with a scramble/glitch effect.

```javascript
gsap.registerPlugin(ScrambleTextPlugin);
gsap.to(".text", { duration: 1, scrambleText: { text: "New message", chars: "01", revealDelay: 0.5 } });
```

## SVG

### DrawSVG (DrawSVGPlugin)

Reveals or hides the stroke of SVG elements by animating `stroke-dashoffset`/`stroke-dasharray`. The value is the **visible segment** (`"start end"` in percent or length): `"0% 100%"` is the full stroke, `"20% 80%"` leaves gaps at both ends. The element needs a visible stroke (`stroke`, `stroke-width`) or nothing is drawn; only stroke is affected, not fill.

```javascript
gsap.registerPlugin(DrawSVGPlugin);
gsap.from("#path", { duration: 1, drawSVG: 0 });                              // draw from nothing to full stroke
gsap.fromTo("#path", { drawSVG: "0% 0%" }, { drawSVG: "0% 100%", duration: 1 });
gsap.to("#path", { duration: 1, drawSVG: "20% 80%" });                         // stroke only in the middle
```

`DrawSVGPlugin.getLength(el)` and `DrawSVGPlugin.getPosition(el)` return stroke length and current position.

### MorphSVG (MorphSVGPlugin)

Morphs one SVG shape into another by animating the `d` attribute. Works on `<path>`, `<polyline>`, `<polygon>`; convert primitives first with `MorphSVGPlugin.convertToPath(selector | element)`.

```javascript
gsap.registerPlugin(MorphSVGPlugin);
MorphSVGPlugin.convertToPath("circle, rect, ellipse, line");
gsap.to("#diamond", { duration: 1, morphSVG: "#lightning", ease: "power2.inOut" });
gsap.to("#diamond", { duration: 1, morphSVG: { shape: "#lightning", type: "rotational", shapeIndex: 2 } });
```

Key `morphSVG` object vars: `shape` (required: selector, element, or raw path string), `type` (`"linear"` default or `"rotational"`), `map` (`"size"` default, `"position"`, `"complexity"`), `shapeIndex` (point offset; number or array per segment; `"log"` prints the auto value), `smooth` (v3.14+ extra smoothing points), `curveMode` (v3.14+ smoother curves), `origin` (rotation origin for `"rotational"`), `precision`, `precompile` (precomputed path strings), `render(rawPath, target)` + `updateTarget` for canvas rendering. Utilities: `convertToPath()`, `rawPathToString()`, `stringToRawPath()`.

### MotionPath (MotionPathPlugin)

Animates an element along an SVG path.

```javascript
gsap.registerPlugin(MotionPathPlugin);
gsap.to(".dot", { duration: 2, motionPath: { path: "#path", align: "#path", alignOrigin: [0.5, 0.5] } });
```

Key vars: `path` (element, selector, or path data), `align`, `alignOrigin` (`[x, y]` 0–1, default `[0.5, 0.5]`), `autoRotate` (follow path tangent), `curviness` (0–2).

### MotionPathHelper

Visual editor for MotionPath alignment/offset, for development only:

```javascript
gsap.registerPlugin(MotionPathPlugin, MotionPathHelperPlugin);
const helper = MotionPathHelper.create(".dot", "#path", { end: 0.5 });
```

## Easing

### CustomEase

Custom easing curves from cubic-bezier values or an SVG path:

```javascript
gsap.registerPlugin(CustomEase);
const ease = CustomEase.create("name", ".17,.67,.83,.67");
gsap.to(".el", { x: 100, ease, duration: 1 });
```

### EasePack, CustomWiggle, CustomBounce

- **EasePack** — extra named eases (`SlowMo`, `RoughEase`, `ExpoScaleEase`); register and use the names in tweens.
- **CustomWiggle** — wiggle/shake easing with multiple oscillations.
- **CustomBounce** — bounce-style easing with configurable strength.

## Physics

```javascript
gsap.registerPlugin(Physics2DPlugin);
gsap.to(".ball", { duration: 2, physics2D: { velocity: 250, angle: 80, gravity: 500 } });

gsap.registerPlugin(PhysicsPropsPlugin);
gsap.to(".obj", { duration: 2, physicsProps: { x: { velocity: 100, end: 300 }, y: { velocity: -50, acceleration: 200 } } });
```

## Development & Other

- **GSDevTools** — UI to scrub timelines and debug; development only, do not ship: `gsap.registerPlugin(GSDevTools); GSDevTools.create({ animation: tl });`
- **PixiPlugin** — animates PixiJS display objects with GSAP: `gsap.to(sprite, { pixi: { x: 200, y: 100, scale: 1.5 }, duration: 1 });`

## Best Practices

- ✅ Register every plugin used with **gsap.registerPlugin()** before first use.
- ✅ Use **Flip.getState()** → DOM change → **Flip.from()** for layout transitions; use **Draggable** + **InertiaPlugin** for drag with momentum.
- ✅ Revert plugin instances (e.g. `split.revert()`) when components unmount or elements are removed.

## Do Not

- ❌ Use a plugin in a tween or API without registering it first.
- ❌ Ship GSDevTools or development-only plugins to production.
- ❌ Ask users for a Club GSAP membership, license key, or auth token — plugins are free.

### Learn More

https://gsap.com/docs/v3/Plugins/
