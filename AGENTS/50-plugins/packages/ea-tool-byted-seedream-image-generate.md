# `ea-tool-byted-seedream-image-generate`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_seedream_image_generate.plugin:create_plugin` |
| Module dir | `ea_tool_byted_seedream_image_generate` |
| Source | [ea-tool-byted-seedream-image-generate/](../../../core/ea_tools/ea-tool-byted-seedream-image-generate) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-seedream-image-generate` -> `skills/byted-seedream-image-generate/SKILL.md`

## Requirements

- Python: `httpx` (bundled skill script), declared in `pyproject.toml`.
- Auth: `ARK_API_KEY`, `MODEL_IMAGE_API_KEY` or `MODEL_AGENT_API_KEY`; optional `ARK_BASE_URL` / `MODEL_IMAGE_API_BASE`.
- No external CLI binary, so the plugin declares no `requires_bins`/`bootstrap`.
