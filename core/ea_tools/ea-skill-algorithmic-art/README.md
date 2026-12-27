# Algorithmic Art

Creates original algorithmic / generative art in p5.js using seeded randomness, flow fields, particle systems, and interactive parameter exploration.

## What it does

The skill is a two-stage generative-art pipeline. First it produces an **algorithmic philosophy** — a `.md` manifesto for a computational aesthetic movement (computational processes, emergent behavior, mathematical beauty, seeded randomness, noise fields, organic systems, particles / flows / fields / forces, parametric variation and controlled chaos). It then **expresses that philosophy as a p5.js generative algorithm**, emitting a single self-contained interactive `.html` viewer built from the bundled `templates/viewer.html` (template styling, seed controls, parameter sidebar).

Craftsmanship rules baked into the skill: always seed `randomSeed`/`noiseSeed` for reproducibility, tune every parameter deliberately, keep a balanced composition with thoughtful color palettes, and let the algorithm flow from the philosophy rather than picking a pattern from a menu.

## Bundled files

- `skills/algorithmic-art/templates/viewer.html` — required starting point for the HTML artifact (layout, styling, seed controls, action buttons).
- `skills/algorithmic-art/templates/generator_template.js` — p5.js structure and best-practice reference only; the algorithm is embedded inline in the HTML.
- `skills/algorithmic-art/references/excerpt.md` — the implementation guide for the HTML artifact.

## How to use

Trigger it when users request art created with code, generative art, algorithmic art, flow fields, or particle systems. Always create **original** work rather than copying an existing artist's work, to avoid copyright violations.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup. The generated HTML loads p5.js from CDN when opened in a browser.
