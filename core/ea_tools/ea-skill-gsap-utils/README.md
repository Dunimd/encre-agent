# GSAP Utils

Official GSAP skill for `gsap.utils` — `clamp`, `mapRange`, `normalize`, `interpolate`, `random`, `snap`, `toArray`, `wrap`, and `pipe`.

## What it does

The skill covers the math and collection helpers in `gsap.utils`: constraining values (`clamp`), mapping one range to another (`mapRange`), normalizing to 0–1 (`normalize`), interpolating between values (`interpolate`), randomized values (`random`), snapping to increments or arrays (`snap`), shuffling (`shuffle`), distributing values across targets (`distribute`), unit parsing (`getUnit`, `unitize`, `splitColor`), array conversion (`toArray`), scoped selectors (`selector`), wrapping values (`wrap`, `wrapYoyo`), and composing functions (`pipe`). Most helpers return a reusable function when the value argument is omitted (e.g. `gsap.utils.clamp(0, 100)(150) // 100`).

## How to use

Trigger it when writing or reviewing code that uses `gsap.utils` for math, array/collection handling, unit parsing, or value mapping in animations (mapping scroll to a value, randomizing, snapping to a grid, or normalizing inputs). Use the curried form for values you compute later.

## Configuration

None required; GSAP installed.

## Requirements

Bundled with Encre Agent; GSAP must be available.
