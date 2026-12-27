# GSAP Plugins

Official GSAP skill for GSAP plugins — registration, ScrollToPlugin, ScrollSmoother, Flip, Draggable, Inertia, Observer, SplitText, ScrambleText, SVG and physics plugins, CustomEase, EasePack, CustomWiggle, CustomBounce, and GSDevTools.

## What it does

The skill is a single self-contained reference covering the full plugin surface and how to register it: ScrollToPlugin, ScrollSmoother, Flip, Draggable, InertiaPlugin, Observer, SplitText, ScrambleText, DrawSVGPlugin, MorphSVGPlugin, MotionPathPlugin, MotionPathHelper, CustomEase, EasePack, CustomWiggle, CustomBounce, Physics2DPlugin, PhysicsPropsPlugin, GSDevTools, and PixiPlugin. Every GSAP plugin is **free**, including for commercial use — no plugin requires a membership, license key, or auth token (this includes formerly Club-only plugins like SplitText and MorphSVG). Register each plugin once with `gsap.registerPlugin()` so GSAP (and bundlers) include it. ScrollTrigger has its own skill (`gsap-scrolltrigger`).

## How to use

Trigger it when using or reviewing code that uses GSAP plugins: registering plugins, scroll-to, flip/FLIP animations, draggable elements, SVG (DrawSVG, MorphSVG, MotionPath), text (SplitText, ScrambleText), physics, easing plugins (CustomEase, EasePack, CustomWiggle, CustomBounce), or GSDevTools. Consult the relevant section for the plugin's usage.

## Configuration

None required; all plugins ship inside the public `gsap` npm package (`npm install gsap`).

## Requirements

Bundled with Encre Agent; the project must have `gsap` installed.
