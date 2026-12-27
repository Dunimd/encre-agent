# `ea-tool-beautiful-mermaid`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_beautiful_mermaid.plugin:create_plugin` |
| Module dir | `ea_tool_beautiful_mermaid` |
| Source | [ea-tool-beautiful-mermaid/](../../../core/ea_tools/ea-tool-beautiful-mermaid) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `beautiful-mermaid` -> `skills/beautiful-mermaid/SKILL.md`
  - `references/mermaid-syntax.md` — Mermaid syntax quick reference.
  - `scripts/render.ts` — render Mermaid to `<output>.svg` with 13 themes via the `beautiful-mermaid` npm package (run with `npx tsx` / `bun` / `deno`; Node required, installs the npm package on first use).
  - `scripts/create-html.ts` — wrap an SVG in a padded HTML page for high-resolution PNG capture.
