---
name: gsap-utils
description: Official GSAP skill for gsap.utils — clamp, mapRange, normalize, interpolate, random, snap, toArray, wrap, pipe, distribute, selector. Use when the user asks about gsap.utils, clamp, mapRange, random, snap, toArray, wrap, or helper utilities in GSAP.
---

# gsap.utils

## When to Use This Skill

Apply when writing or reviewing code that uses **gsap.utils** for math, array/collection handling, unit parsing, or value mapping in animations (e.g. mapping scroll to a value, randomizing, snapping to a grid, or normalizing inputs).

**Related skills:** Use with **gsap-core**, **gsap-timeline**, and **gsap-scrolltrigger** when building animations; CustomEase and other easing utilities are in **gsap-plugins**.

## Overview

**gsap.utils** provides pure helpers; no need to register. Use them in tween vars (e.g. function-based values), in ScrollTrigger or Observer callbacks, or in any JS that drives GSAP. All live on **gsap.utils** (e.g. `gsap.utils.clamp()`).

**Omitting the value: function form.** Many utils accept the value to transform as the **last** argument. If you omit that argument, the util returns a **function** that accepts the value later. Use the function form when you clamp, map, normalize, or snap many values with the same config (e.g. in a mousemove handler or tween callback). **Exception: random()** — pass **true** as the last argument to get a reusable function; do not omit the value.

```javascript
gsap.utils.clamp(0, 100, 150); // 100
let c = gsap.utils.clamp(0, 100);
c(150); // 100
c(-10); // 0
```

## Clamping and Ranges

### clamp(min, max, value?)

Constrains a value between min and max. Omit **value** to get `clamp(min, max)(value)`.

```javascript
gsap.utils.clamp(0, 100, -10); // 0
```

### mapRange(inMin, inMax, outMin, outMax, value?)

Maps a value from one range to another (e.g. scroll position or 0–1 progress to an animation range). Omit **value** to get a function.

```javascript
gsap.utils.mapRange(0, 100, 0, 500, 50); // 250
gsap.utils.mapRange(0, 1, 0, 360, 0.5);  // 180 (progress to degrees)
let mapFn = gsap.utils.mapRange(0, 100, 0, 500);
mapFn(50); // 250
```

### normalize(min, max, value?)

Returns a value normalized to 0–1 for the given range. Omit **value** to get a function.

```javascript
gsap.utils.normalize(0, 100, 50);   // 0.5
let normFn = gsap.utils.normalize(0, 100);
normFn(50); // 0.5
```

### interpolate(start, end, progress?)

Interpolates between two values at a progress of 0–1. Handles numbers, colors, and objects with matching keys. Omit **progress** to get a function.

```javascript
gsap.utils.interpolate(0, 100, 0.5);               // 50
gsap.utils.interpolate("#ff0000", "#0000ff", 0.5); // mid color
gsap.utils.interpolate({ x: 0, y: 0 }, { x: 100, y: 50 }, 0.5); // { x: 50, y: 25 }
let lerp = gsap.utils.interpolate(0, 100);
lerp(0.5); // 50
```

## Random and Snap

### random(minimum, maximum[, snapIncrement, returnFunction]) / random(array[, returnFunction])

Returns a random number in the range **minimum**–**maximum**, or a random element from an **array**. Optional **snapIncrement** snaps the result to the nearest multiple. To get a reusable function, pass **true** as the last argument — the returned function takes no args and returns a new value each time.

```javascript
gsap.utils.random(-100, 100);        // e.g. 42.7
gsap.utils.random(0, 500, 5);        // 0–500, snapped to nearest 5
let randomFn = gsap.utils.random(-200, 500, 10, true);
randomFn();                          // random value in range, snapped to 10
gsap.utils.random(["red", "blue", "green"]); // pick one element
let randomFromArray = gsap.utils.random([0, 100, 200], true);
```

**String form in tween vars:** use `"random(-100, 100)"`, `"random(-100, 100, 5)"`, or `"random([0, 100, 200])"`; GSAP evaluates it per target.

```javascript
gsap.to(".box", { x: "random(-100, 100, 5)", duration: 1 });
gsap.to(".item", { backgroundColor: "random([red, blue, green])" });
```

### snap(snapTo, value?)

Snaps a value to the nearest multiple of **snapTo**, or to the nearest value in an array of allowed values. Omit **value** to get a function.

```javascript
gsap.utils.snap(10, 23);             // 20
gsap.utils.snap(0.25, 0.7);          // 0.75
gsap.utils.snap([0, 100, 200], 150); // 100 or 200
let snapFn = gsap.utils.snap(10);
snapFn(23); // 20
```

Use in tweens for grid or step-based animation: `gsap.to(".x", { x: 200, snap: { x: 20 } });`

### shuffle(array)

Returns a new array with the same elements in random order.

```javascript
gsap.utils.shuffle([1, 2, 3, 4]); // e.g. [3, 1, 4, 2]
```

### distribute(config)

**Returns a function** that assigns a value to each target based on its position in the array (or grid). GSAP calls it per target with `(index, target, targets)` when passed as a tween value; you can also call it manually.

| Property | Type | Description |
|----------|------|-------------|
| `base` | Number | Starting value. Default `0`. |
| `amount` | Number | Total to distribute across all targets (added to base). Use **each** instead for a fixed step. |
| `each` | Number | Amount to add between each target (added to base). Use **amount** instead to split a total. |
| `from` | Number \| String \| Array | Where distribution starts: index, `"start"`, `"center"`, `"edges"`, `"random"`, `"end"`, or ratios like `[0.25, 0.75]`. Default `0`. |
| `grid` | String \| Array | Use grid position instead of flat index: `[rows, columns]` or `"auto"`. |
| `axis` | String | For grid: limit to one axis (`"x"` or `"y"`). |
| `ease` | Ease | Distribute values along an ease curve (e.g. `"power1.inOut"`). Default `"none"`. |

```javascript
gsap.to(".class", { scale: gsap.utils.distribute({ base: 0.5, amount: 2.5, from: "center" }) });

const distributor = gsap.utils.distribute({ base: 50, amount: 100, from: "center", ease: "power1.inOut" });
const targets = gsap.utils.toArray(".box");
const valueForIndex2 = distributor(2, targets[2], targets);
```

## Units and Parsing

### getUnit(value) / unitize(value, unit)

- **getUnit** returns the unit string (`"100px"` → `"px"`, `"50%"` → `"%"`, `42` → `""`).
- **unitize** appends a unit to a number, or returns the value as-is if it already has one (`unitize(100, "px")` → `"100px"`; `unitize("2rem", "px")` → `"2rem"`).

### splitColor(color, returnHSL?)

Converts a color into `[red, green, blue]` (0–255), or `[red, green, blue, alpha]` when alpha is present. Pass **true** as the second argument to get `[hue, saturation, lightness]` (HSL/HSLA). Works with `rgb()`, `rgba()`, `hsl()`, `hsla()`, hex, and named colors.

```javascript
gsap.utils.splitColor("red");                    // [255, 0, 0]
gsap.utils.splitColor("#6fb936");                // [111, 185, 54]
gsap.utils.splitColor("rgba(204, 153, 51, 0.5)"); // [204, 153, 51, 0.5]
gsap.utils.splitColor("#6fb936", true);          // [94, 55, 47] (HSL)
```

## Arrays and Collections

### selector(scope)

Returns a scoped selector function that finds elements only within the given element (or ref). Accepts a DOM element or a ref (handles `.current`).

```javascript
const q = gsap.utils.selector(containerRef);
q(".box"); // array of .box elements inside container
gsap.to(q(".circle"), { x: 100 });
```

### toArray(value, scope?)

Converts a value to an array: selector string (scoped to element), NodeList, HTMLCollection, single element, or array.

```javascript
gsap.utils.toArray(".item");            // array of elements
gsap.utils.toArray(".item", container); // scoped to container
gsap.utils.toArray(nodeList);           // [ ... ] from NodeList
```

### pipe(...functions)

Composes functions: `pipe(f1, f2, f3)(value)` returns `f3(f2(f1(value)))`.

```javascript
const fn = gsap.utils.pipe(
  (v) => gsap.utils.normalize(0, 100, v),
  (v) => gsap.utils.snap(0.1, v)
);
fn(50); // normalized then snapped
```

### wrap(min, max, value?) / wrapYoyo(min, max, value?)

- **wrap** — wraps a value into the range min–max (inclusive min, exclusive max): `wrap(0, 360, 370)` → `10`, `wrap(0, 360, -10)` → `350`.
- **wrapYoyo** — wraps with a yoyo (bounces at the ends): `wrapYoyo(0, 100, 150)` → `50`.

Omit **value** to get a function: `let wrapFn = gsap.utils.wrap(0, 360); wrapFn(370); // 10`.

## Best Practices

- ✅ Omit the value argument to get a reusable function when the same range/config is used many times (e.g. scroll handler, tween callback).
- ✅ Use **snap** for grid-aligned or step-based values; use **toArray** when GSAP or your code needs a real array from a selector or NodeList.
- ✅ Use **gsap.utils.selector(scope)** in components so selectors are scoped to a container or ref.

## Do Not

- ❌ Assume **mapRange** / **normalize** handle units; they work on numbers. Use **getUnit** / **unitize** when units matter.
- ❌ Rely on undocumented behavior; stick to the documented API.

### Learn More

https://gsap.com/docs/v3/GSAP/UtilityMethods/
https://gsap.com/docs/v3/HelperFunctions
