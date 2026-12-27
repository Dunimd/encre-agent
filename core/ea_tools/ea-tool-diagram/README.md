# Diagram

Renders text-based diagrams into images (Mermaid, Graphviz, PlantUML).

## What it does

A single `diagram` tool that converts textual diagram DSLs into rendered images and returns the image path plus diagnostics:

- **generate** — render the DSL source into a PNG/SVG image (flowcharts, sequence diagrams, architecture, UML).
- **save_source** — save the DSL source for later rendering.

Pick `diagram_type` to match the source syntax: `mermaid`, `graphviz`/DOT, or `plantuml`.

## How to use

The agent calls `diagram` with `action`, `diagram_type`, the DSL `source` text, and an optional `output_path` (`width` and `theme` apply to Mermaid only). Use it to visualize flowcharts, sequence diagrams, architecture, or UML from DSL text instead of hand-drawing images.

## Configuration

None required. Mermaid renders through `mmdc` when installed and otherwise falls back to the public `https://mermaid.ink` service (the plugin's resource grants allow that host); Graphviz and PlantUML require the local `dot` / `plantuml` binaries.

## Requirements

Bundled with Encre Agent; no CLI bootstrap. `dot` and `plantuml` must be installed for Graphviz/PlantUML; Mermaid works without a local CLI via `mermaid.ink`.
