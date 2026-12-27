# Beautiful Mermaid

Writes clean Mermaid diagrams and renders them to PNG/SVG via the `diagram` tool.

## What it does

A focused Mermaid-authoring skill. Mermaid is the only no-install diagram dialect in Encre (Graphviz needs the `dot` binary, PlantUML needs the `plantuml` jar), so it's the go-to for diagrams. It covers:

- **Syntax guidance** — TD (top-down vertical) vs LR (left-to-right) layouts; quoting punctuation-heavy labels, e.g. `A["(optional step)"]`; `references/mermaid-syntax.md` holds the full syntax quick reference.
- **Rendering** — `diagram` tool `action=generate` with `output_path` to produce PNG/SVG.
- **Debugging** — if the tool returns "saved source" (meaning no image was produced), fix the DSL and retry; use `action=save_source` while shaping the diagram and generate once it is stable, keeping the `.mmd` source.
- **Local styled SVG** — bundled `scripts/render.ts` (Mermaid → SVG with 13 themes via the `beautiful-mermaid` npm package) and `scripts/create-html.ts` (SVG → padded HTML page for high-resolution PNG capture), both run with `npx tsx`.

## How to use

Trigger it when the user wants a diagram. Write the Mermaid source with clean layout, save it with `save_source`, then generate the image once the structure is stable. Use the bundled scripts only when you need a theme outside the `diagram` tool's set or an offline local render.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; rendering goes through the `diagram` tool (no separate Mermaid install needed). The optional bundled scripts require Node.js (`npx`/`npm`) and install the `beautiful-mermaid` npm package on first use.
