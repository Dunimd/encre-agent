# JSON Canvas

Creates and edits JSON Canvas (`.canvas`) files for mind maps, flowcharts, project boards, and Obsidian canvases.

## What it does

Implements the JSON Canvas Spec 1.0. A `.canvas` file has two top-level arrays, `nodes` and `edges`; array order determines z-index (first = bottom, last = top). Node attributes include `text`, `file`, `link`, and `group`; edge attributes define connections.

Key conventions:

- Text nodes use `\n` for line breaks (a literal `\\n` renders as backslash + n).
- Groups nest nodes visually.
- Colors and connections are expressed per the spec.
- Complete sample canvases (mind map, project board, research canvas, flowchart) live in `references/EXAMPLES.md`.

## How to use

Read or create the `.canvas` file with `file_read` / `file_write`, then add or update nodes, edges, and groups. Preserve array ordering to control stacking, and validate ids and edge references with `terminal` before finishing.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses the built-in `file_read`, `file_write`, and `terminal` tools — no extra CLI or setup.
