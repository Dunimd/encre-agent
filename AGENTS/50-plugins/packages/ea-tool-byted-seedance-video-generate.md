# `ea-tool-byted-seedance-video-generate`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_seedance_video_generate.plugin:create_plugin` |
| Module dir | `ea_tool_byted_seedance_video_generate` |
| Source | [ea-tool-byted-seedance-video-generate/](../../../core/ea_tools/ea-tool-byted-seedance-video-generate) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-seedance-video-generate` -> `skills/byted-seedance-video-generate/SKILL.md`

## Requirements

- Python: `httpx` (bundled skill script), declared in `pyproject.toml`.
- Auth: `ARK_API_KEY`, `MODEL_VIDEO_API_KEY` or `MODEL_AGENT_API_KEY`; optional `ARK_BASE_URL` / `MODEL_VIDEO_API_BASE` and `MODEL_VIDEO_NAME`.
- No external CLI binary, so the plugin declares no `requires_bins`/`bootstrap`.
