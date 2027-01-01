# `ea-tool-diagram`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_diagram.plugin:create_plugin` |
| Module dir | `ea_tool_diagram` |
| Source | [ea-tool-diagram/](../../../core/ea_tools/ea-tool-diagram) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DiagramPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_diagram_execute`, `_mermaid_ink_render`, `_handle_mermaid`, `_handle_graphviz`, `_handle_plantuml`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.
- Tool: `diagram` (`action`: `generate` / `save_source`; `diagram_type`: `mermaid`, `graphviz`, `plantuml`; `source`, `output_path`, `width`, `theme`).
- `resources`: network `mermaid.ink` / `plantuml.com`, `file_write` `**`, process spawn `dot` / `mmdc` / `plantuml`.

## Skills

- `tool-diagram` -> `skills/tool-diagram.md`
- `beautiful-mermaid` -> `skills/beautiful-mermaid/SKILL.md` (with `references/` and `scripts/`)

## Requirements

- No `requires_bins` / `bootstrap`: Mermaid renders via `mmdc` when present and otherwise falls back to the public `mermaid.ink` service; Graphviz (`dot`) and PlantUML (`plantuml`) must already be installed.
