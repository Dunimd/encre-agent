# `ea-tool-bibigpt-skill`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_bibigpt_skill.plugin:create_plugin` |
| Module dir | `ea_tool_bibigpt_skill` |
| Source | [ea-tool-bibigpt-skill/](../../../core/ea_tools/ea-tool-bibigpt-skill) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `bibigpt-skill` -> `skills/bibigpt-skill/SKILL.md` (frontmatter `metadata.requires.bins: [bibi]`, `cliHelp: "bibi --help"`)

## Requirements

- `requires_bins = ["bibi"]`; activation bootstraps the BibiGPT CLI when missing (`winget install BibiGPT --source winget` on `win32`, `brew install --cask jimmylv/bibigpt/bibigpt` on `darwin`).
- Auth via `bibi auth login`, `bibi auth set-token <TOKEN>`, or `BIBI_API_TOKEN`.
