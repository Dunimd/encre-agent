---
name: algorithmic-art
description: Creating algorithmic art using p5.js with seeded randomness and interactive parameter exploration. Use when users request creating art using code, generative art, algorithmic art, flow fields, or particle systems. Create original algorithmic art rather than copying existing artists' work to avoid copyright violations.
---

# Algorithmic Art

Build original generative art in two stages:

1. **Algorithmic philosophy** — write a named computational aesthetic movement to a `.md` file.
2. **Implementation** — express that philosophy as p5.js code and one self-contained interactive `.html` viewer built from `templates/viewer.html` (this skill directory).

The bundled files:

- `templates/viewer.html` — the required starting point for the HTML artifact (layout, styling, seed controls, parameter sidebar; comments mark the fixed vs. editable parts).
- `references/excerpt.md` — the rest of the implementation guide (artifact requirements, sidebar spec, variations, resources). Read it before building the HTML.
- `templates/generator_template.js` — p5.js structure and best-practice reference only; embed the algorithm inline in the HTML, do not ship a separate `.js`.

## Stage 1 — Algorithmic Philosophy

Write a manifesto for a generative art movement, not a layout spec or static image description. It should express how the idea lives through computational processes, emergent behavior, noise and seeded randomness, particles/flows/fields/forces, parametric variation, and controlled chaos.

- **Name the movement** (1–2 words): "Organic Turbulence", "Quantum Harmonics", "Emergent Stillness".
- **Articulate it in 4–6 concise paragraphs** covering those dimensions without repeating points.
- **Emphasize craftsmanship** — the final algorithm should read as meticulously tuned, refined over countless iterations, master-level implementation. State this in varied ways; do not paste the same sentence.
- **Leave creative room** — specify direction, not a fixed pattern; the implementation pass interprets it.
- **Keep it generic** — do not name the user's specific subject; the philosophy should be reusable.

### Deduce the conceptual seed

Before coding, identify the subtle conceptual thread in the user's request. It should be a niche reference embedded in parameters, behavior, and emergence — never literal. Someone familiar with the subject should feel it; everyone else sees a masterful generative composition.

Output the philosophy as a Markdown file (for example `philosophy.md`) using `file_write`.

## Stage 2 — p5.js Implementation

Read `templates/viewer.html` first with `file_read`, then read `references/excerpt.md`. Use the template as the literal starting point:

- **Keep fixed**: layout structure, sidebar organization, template colors/fonts, seed controls (display, Prev/Next, Random, Jump), action buttons (Regenerate, Reset, Download PNG).
- **Replace editable parts**: the p5.js algorithm, the parameter object, the Parameters section controls, and optional Colors section.
- Do not create the HTML from scratch, invent new chrome, or use dark themes/system fonts.

### Technical requirements

- **Seeded randomness** — always call `randomSeed(seed)` and `noiseSeed(seed)` so the same seed reproduces the same output.
- **Parameters** — one `params` object holding every tunable value (counts, scales, probabilities, ratios, angles, thresholds, palette), wired to UI controls.
- **Algorithm** — let the philosophy dictate the mechanism (e.g. organic emergence → accumulating growth constrained by rules; mathematical beauty → geometric ratios and harmonics; controlled chaos → bounded randomness and phase transitions). No pattern menu.
- **Canvas** — standard p5.js `setup()` / `draw()`, static (`noLoop`) or animated as the work demands.
- **Craftsmanship** — balanced composition, intentional palette, clear hierarchy, smooth performance, exact reproducibility.

### Output

1. The algorithmic philosophy `.md` file.
2. One self-contained HTML artifact (p5.js from CDN, algorithm, parameters, controls, and UI inline) that opens directly in any browser. The philosophy `.md` and the HTML are the deliverables; no separate `.js` file.

## Principles and Pitfalls

- **Process over product** — the beauty emerges from executing the algorithm; each seed is a unique run.
- **Original work only** — never copy an existing artist's composition.
- **Avoid**: static images with a bit of randomness, copying the last example, unseeded `random()`, parameter controls disconnected from `params`, rebuilding the template UI, or outputting an empty philosophy file.
