# Theme Factory

Provides a curated set of 10 color-and-font themes as markdown specs for consistent visual design.

## What it does

Ten curated themes live in `themes/` as markdown specification files. Each spec gives a hex palette with named **color roles** (primary background, accent, secondary, text), a **header/body font pairing**, and a "Best Used For" note. For example, the *Ocean Depths* theme specifies Deep Navy `#1a2332` as the primary background, Teal `#2d8b8b` as the accent, Seafoam `#a8dadc` as the secondary, and Cream `#f1faee` as the text color.

A `theme-showcase.pdf` renders all ten themes side by side so the user can compare them visually before choosing.

## How to use

Show the showcase PDF as-is (`theme-showcase.pdf`, never edited), recommend one or two themes with a one-line reason, then **wait for the user's explicit choice** (a brand decision). Once chosen, read that theme's spec hex values and fonts verbatim from `themes/<kebab-name>.md`, apply the same color roles consistently on every page with no drift, and verify the palette landed with readable contrast. A custom theme can be built on the fly if the curated set doesn't fit; save it in the workspace (e.g. `themes/<kebab-name>.md`), not inside the installed skill directory.

## Configuration

None required. Styling is applied through the `presentation` / `document` tools or by writing CSS custom properties with `file_write`.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
